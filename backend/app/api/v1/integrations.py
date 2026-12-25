from __future__ import annotations

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import create_oauth_state, encrypt_secret, verify_oauth_state
from app.models.email_integration import EmailIntegration
from app.schemas.email_integration import EmailIntegrationResponse, ProviderConfigStatus, SMTPConnectRequest
from app.services.audit_service import record_audit_log
from app.services.email_providers.base import EmailProviderError
from app.services.email_providers.gmail import build_gmail_authorize_url, exchange_gmail_code, is_gmail_configured
from app.services.email_providers.outlook import build_outlook_authorize_url, exchange_outlook_code, is_outlook_configured
from app.services.email_providers.smtp import infer_imap_host
from app.services.reply_service import sync_replies_for_integration

router = APIRouter(prefix="/integrations", tags=["integrations"])


def _to_resp(row: EmailIntegration) -> EmailIntegrationResponse:
    return EmailIntegrationResponse(
        id=row.id, provider=row.provider, email_address=row.email_address, display_name=row.display_name,
        status=row.status, is_default=row.is_default, scopes=row.scopes or [],
        token_expires_at=row.token_expires_at, last_synced_at=row.last_synced_at,
        last_error=row.last_error, created_at=row.created_at,
    )


@router.get("/providers/status", response_model=list[ProviderConfigStatus])
def provider_configuration_status(ctx: AuthContext = Depends(get_auth_context)):
    return [
        ProviderConfigStatus(
            provider="gmail",
            configured=is_gmail_configured(),
            missing_env_vars=[] if is_gmail_configured() else ["GOOGLE_OAUTH_CLIENT_ID", "GOOGLE_OAUTH_CLIENT_SECRET"],
            setup_instructions="Create Google OAuth 2.0 Web credentials and enable the Gmail API.",
        ),
        ProviderConfigStatus(
            provider="outlook",
            configured=is_outlook_configured(),
            missing_env_vars=[] if is_outlook_configured() else ["MICROSOFT_OAUTH_CLIENT_ID", "MICROSOFT_OAUTH_CLIENT_SECRET"],
            setup_instructions="Register an Azure AD / Entra app with Mail.Send and Mail.ReadWrite delegated permissions.",
        ),
        ProviderConfigStatus(
            provider="smtp",
            configured=True,
            missing_env_vars=[],
            setup_instructions="Connect any custom SMTP/IMAP mailbox using host, port, username, and app password.",
        ),
    ]


@router.get("", response_model=list[EmailIntegrationResponse])
def list_integrations(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    rows = db.execute(
        select(EmailIntegration)
        .where(EmailIntegration.workspace_id == ctx.workspace.id, EmailIntegration.deleted_at.is_(None))
        .order_by(EmailIntegration.is_default.desc(), EmailIntegration.created_at.desc())
    ).scalars().all()
    return [_to_resp(r) for r in rows]


@router.get("/gmail/authorize")
def gmail_authorize(ctx: AuthContext = Depends(get_auth_context)):
    if not is_gmail_configured():
        raise HTTPException(status_code=503, detail="Gmail OAuth is not configured. Set GOOGLE_OAUTH_CLIENT_ID and GOOGLE_OAUTH_CLIENT_SECRET.")
    state = create_oauth_state(ctx.user.id, ctx.workspace.id, "gmail")
    return {"authorization_url": build_gmail_authorize_url(state)}


@router.get("/gmail/callback")
def gmail_callback(code: str = Query(...), state: str = Query(...), db: Session = Depends(get_db)):
    try:
        st = verify_oauth_state(state, "gmail")
        bundle, email_addr = exchange_gmail_code(code)
    except (ValueError, EmailProviderError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    ws_id, uid = st["wid"], st["uid"]
    row = db.execute(
        select(EmailIntegration).where(
            EmailIntegration.workspace_id == ws_id, EmailIntegration.provider == "gmail",
            EmailIntegration.email_address == email_addr.lower(),
        )
    ).scalar_one_or_none()
    if row is None:
        row = EmailIntegration(workspace_id=ws_id, user_id=uid, provider="gmail", email_address=email_addr.lower(), is_default=True)
        db.add(row)
    row.deleted_at = None
    row.status = "connected"
    row.encrypted_access_token = encrypt_secret(bundle.access_token)
    if bundle.refresh_token:
        row.encrypted_refresh_token = encrypt_secret(bundle.refresh_token)
    row.token_expires_at = bundle.expires_at
    row.scopes = bundle.scopes
    row.last_error = None
    record_audit_log(db, action="integration.connected", resource_type="email_integration", workspace_id=ws_id, actor_user_id=uid, details={"provider": "gmail"})
    db.commit()
    return RedirectResponse(url=f"{get_settings().FRONTEND_URL}/integrations?connected=gmail")


@router.get("/outlook/authorize")
def outlook_authorize(ctx: AuthContext = Depends(get_auth_context)):
    if not is_outlook_configured():
        raise HTTPException(status_code=503, detail="Outlook OAuth is not configured. Set MICROSOFT_OAUTH_CLIENT_ID and MICROSOFT_OAUTH_CLIENT_SECRET.")
    return {"authorization_url": build_outlook_authorize_url(create_oauth_state(ctx.user.id, ctx.workspace.id, "outlook"))}


@router.get("/outlook/callback")
def outlook_callback(code: str = Query(...), state: str = Query(...), db: Session = Depends(get_db)):
    try:
        st = verify_oauth_state(state, "outlook")
        bundle, email_addr = exchange_outlook_code(code)
    except (ValueError, EmailProviderError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    ws_id, uid = st["wid"], st["uid"]
    row = db.execute(select(EmailIntegration).where(EmailIntegration.workspace_id == ws_id, EmailIntegration.provider == "outlook", EmailIntegration.email_address == email_addr.lower())).scalar_one_or_none()
    if row is None:
        row = EmailIntegration(workspace_id=ws_id, user_id=uid, provider="outlook", email_address=email_addr.lower(), is_default=True)
        db.add(row)
    row.deleted_at, row.status, row.last_error = None, "connected", None
    row.encrypted_access_token = encrypt_secret(bundle.access_token)
    if bundle.refresh_token:
        row.encrypted_refresh_token = encrypt_secret(bundle.refresh_token)
    row.token_expires_at, row.scopes = bundle.expires_at, bundle.scopes
    record_audit_log(db, action="integration.connected", resource_type="email_integration", workspace_id=ws_id, actor_user_id=uid, details={"provider": "outlook"})
    db.commit()
    return RedirectResponse(url=f"{get_settings().FRONTEND_URL}/integrations?connected=outlook")


@router.post("/smtp", response_model=EmailIntegrationResponse, status_code=status.HTTP_201_CREATED)
def connect_smtp(payload: SMTPConnectRequest, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    email_addr = payload.email_address.strip().lower()
    if payload.is_default:
        for prev in db.execute(select(EmailIntegration).where(EmailIntegration.workspace_id == ctx.workspace.id, EmailIntegration.deleted_at.is_(None))).scalars().all():
            prev.is_default = False
    row = db.execute(select(EmailIntegration).where(EmailIntegration.workspace_id == ctx.workspace.id, EmailIntegration.provider == "smtp", EmailIntegration.email_address == email_addr)).scalar_one_or_none()
    if row is None:
        row = EmailIntegration(workspace_id=ctx.workspace.id, user_id=ctx.user.id, provider="smtp", email_address=email_addr)
        db.add(row)
    row.deleted_at, row.display_name, row.status, row.is_default = None, payload.display_name, "connected", payload.is_default
    row.smtp_host, row.smtp_port, row.smtp_username = payload.smtp_host, payload.smtp_port, payload.smtp_username
    row.encrypted_smtp_password = encrypt_secret(payload.smtp_password)
    row.smtp_use_tls, row.imap_host, row.imap_port, row.last_error = (
        payload.smtp_use_tls,
        infer_imap_host(payload.smtp_host, payload.imap_host),
        payload.imap_port or 993,
        None,
    )
    record_audit_log(db, action="integration.connected", resource_type="email_integration", workspace_id=ctx.workspace.id, actor_user_id=ctx.user.id, details={"provider": "smtp"})
    db.commit()
    return _to_resp(row)


@router.post("/{integration_id}/set-default", response_model=EmailIntegrationResponse)
def set_default_integration(integration_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    target = db.execute(select(EmailIntegration).where(EmailIntegration.id == integration_id, EmailIntegration.workspace_id == ctx.workspace.id, EmailIntegration.deleted_at.is_(None))).scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Integration not found.")
    for row in db.execute(select(EmailIntegration).where(EmailIntegration.workspace_id == ctx.workspace.id, EmailIntegration.deleted_at.is_(None))).scalars().all():
        row.is_default = row.id == target.id
    db.commit()
    return _to_resp(target)


@router.post("/{integration_id}/sync-replies")
def sync_integration_replies(integration_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    integ = db.execute(select(EmailIntegration).where(EmailIntegration.id == integration_id, EmailIntegration.workspace_id == ctx.workspace.id, EmailIntegration.deleted_at.is_(None))).scalar_one_or_none()
    if not integ:
        raise HTTPException(status_code=404, detail="Integration not found.")
    try:
        new_count = sync_replies_for_integration(db, integ)
        db.commit()
        return {"status": "synced", "new_replies": new_count}
    except EmailProviderError as exc:
        db.commit()
        raise HTTPException(status_code=502, detail=str(exc))


@router.delete("/{integration_id}", status_code=status.HTTP_204_NO_CONTENT)
def disconnect_integration(integration_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    integ = db.execute(select(EmailIntegration).where(EmailIntegration.id == integration_id, EmailIntegration.workspace_id == ctx.workspace.id, EmailIntegration.deleted_at.is_(None))).scalar_one_or_none()
    if not integ:
        raise HTTPException(status_code=404, detail="Integration not found.")
    integ.status, integ.encrypted_access_token, integ.encrypted_refresh_token, integ.encrypted_smtp_password = "revoked", None, None, None
    integ.deleted_at = datetime.now(timezone.utc)
    record_audit_log(db, action="integration.disconnected", resource_type="email_integration", resource_id=integ.id, workspace_id=ctx.workspace.id, actor_user_id=ctx.user.id)
    db.commit()
    return None
