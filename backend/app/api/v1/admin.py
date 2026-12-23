from __future__ import annotations

from datetime import datetime, timezone
import re
import secrets
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require_super_admin
from app.core.database import get_db
from app.core.security import decrypt_secret, generate_user_login_token, hash_password
from app.models.auth import Membership, PasswordResetToken, User, Workspace
from app.models.campaign import Campaign
from app.models.delivery import SentEmail
from app.models.job import BackgroundJob
from app.models.platform import AIRequest, AIUsage, AuditLog, PromptVersion
from app.schemas.admin import (
    AdminChangePasswordRequest,
    AdminCreateUserRequest,
    AdminGeminiSettingsUpdate,
    AdminResearchSettingsUpdate,
    AdminUserStatusUpdate,
    AdminUserSummary,
    AdminWritingPolicyUpdate,
)
from app.services.audit_service import record_audit_log
from app.services.settings_service import (
    create_writing_policy_version,
    get_active_writing_policy,
    get_gemini_runtime_config,
    get_research_runtime_config,
    upsert_setting,
)

# Strictly Super Admin only. Never queries or exposes private resumes, OAuth tokens, or email contents.
router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/settings/gemini")
def get_gemini_settings(ctx: AuthContext = Depends(require_super_admin), db: Session = Depends(get_db)):
    cfg = dict(get_gemini_runtime_config(db))
    cfg.pop("api_key", None)  # NEVER expose secret API key to frontend clients
    return cfg


@router.put("/settings/gemini")
def update_gemini_settings(payload: AdminGeminiSettingsUpdate, ctx: AuthContext = Depends(require_super_admin), db: Session = Depends(get_db)):
    if payload.api_key is not None and payload.api_key.strip():
        upsert_setting(
            db, key="gemini_api_key", category="gemini", is_secret=True,
            secret_plaintext=payload.api_key.strip(), updated_by_user_id=ctx.user.id,
        )
    upsert_setting(
        db, key="gemini_config", category="gemini", is_secret=False,
        value_json={
            "default_model": payload.default_model,
            "generation_model": payload.generation_model or payload.default_model,
            "evaluation_model": payload.evaluation_model or payload.default_model,
            "research_model": payload.research_model or payload.fallback_model,
            "fallback_model": payload.fallback_model,
            "temperature": payload.temperature, "max_output_tokens": payload.max_output_tokens,
            "timeout_seconds": payload.timeout_seconds, "requests_per_minute_limit": payload.requests_per_minute_limit,
            "enable_search_grounding": payload.enable_search_grounding, "enable_url_context": payload.enable_url_context,
        },
        updated_by_user_id=ctx.user.id,
    )
    record_audit_log(db, action="admin.gemini_settings_updated", resource_type="system_setting", actor_user_id=ctx.user.id, details={"default_model": payload.default_model, "fallback_model": payload.fallback_model})
    db.commit()
    cfg = dict(get_gemini_runtime_config(db))
    cfg.pop("api_key", None)
    return cfg


@router.get("/settings/research")
def get_research_settings(ctx: AuthContext = Depends(require_super_admin), db: Session = Depends(get_db)):
    return get_research_runtime_config(db)


@router.put("/settings/research")
def update_research_settings(payload: AdminResearchSettingsUpdate, ctx: AuthContext = Depends(require_super_admin), db: Session = Depends(get_db)):
    upsert_setting(db, key="research_config", category="research", value_json=payload.model_dump(), updated_by_user_id=ctx.user.id)
    record_audit_log(db, action="admin.research_settings_updated", resource_type="system_setting", actor_user_id=ctx.user.id)
    db.commit()
    return get_research_runtime_config(db)


@router.get("/writing-policy")
def get_writing_policy(ctx: AuthContext = Depends(require_super_admin), db: Session = Depends(get_db)):
    active = get_active_writing_policy(db)
    history = db.execute(
        select(PromptVersion)
        .where(PromptVersion.policy_name == "global_email_writing_policy")
        .order_by(PromptVersion.version_number.desc())
        .limit(20)
    ).scalars().all()
    return {
        "active": active,
        "versions": [
            {"id": v.id, "version_number": v.version_number, "is_active": v.is_active, "change_notes": v.change_notes, "created_at": v.created_at}
            for v in history
        ],
    }


@router.put("/writing-policy")
def update_writing_policy(payload: AdminWritingPolicyUpdate, ctx: AuthContext = Depends(require_super_admin), db: Session = Depends(get_db)):
    pv = create_writing_policy_version(
        db,
        system_prompt=payload.system_prompt,
        policy_config={
            "min_word_count": payload.min_word_count, "max_word_count": payload.max_word_count,
            "forbidden_phrases": payload.forbidden_phrases, "disallow_em_dash": payload.disallow_em_dash,
            "default_tone": payload.default_tone, "min_accuracy_score": payload.min_accuracy_score,
            "min_personalization_score": payload.min_personalization_score, "min_style_score": payload.min_style_score,
            "max_regeneration_attempts": payload.max_regeneration_attempts,
        },
        created_by_user_id=ctx.user.id,
        change_notes=payload.change_notes,
    )
    record_audit_log(db, action="admin.writing_policy_updated", resource_type="prompt_version", resource_id=pv.id, actor_user_id=ctx.user.id, details={"version": pv.version_number})
    db.commit()
    return get_active_writing_policy(db)


def _ensure_user_login_token(db: Session, user: User) -> str:
    if user.login_token_encrypted and user.login_token_hash:
        try:
            tok = decrypt_secret(user.login_token_encrypted)
            if tok:
                return tok
        except ValueError:
            pass
    raw, tok_hash, tok_enc = generate_user_login_token()
    user.login_token_hash = tok_hash
    user.login_token_encrypted = tok_enc
    db.flush()
    return raw


@router.post("/users", response_model=AdminUserSummary, status_code=status.HTTP_201_CREATED)
def create_user_by_admin(
    payload: AdminCreateUserRequest,
    ctx: AuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    email = payload.email.strip().lower()
    existing = db.execute(select(User).where(func.lower(User.email) == email)).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=409, detail="A user with this email already exists.")

    name = (payload.full_name or email.split("@")[0].replace(".", " ").title()).strip() or "Workspace User"
    raw_token, tok_hash, tok_enc = generate_user_login_token()
    user = User(
        email=email,
        full_name=name,
        password_hash=hash_password(payload.password),
        role=payload.role,
        is_active=True,
        is_verified=True,
        daily_send_limit=payload.daily_send_limit,
        login_token_hash=tok_hash,
        login_token_encrypted=tok_enc,
    )
    db.add(user)
    db.flush()

    ws_name = (payload.workspace_name or f"{name}'s Workspace").strip()
    slug_base = re.sub(r"[^a-z0-9]+", "-", ws_name.lower()).strip("-")[:60] or "workspace"
    ws = Workspace(name=ws_name, slug=f"{slug_base}-{secrets.token_hex(4)}", owner_user_id=user.id)
    db.add(ws)
    db.flush()
    db.add(Membership(user_id=user.id, workspace_id=ws.id, role="owner"))

    record_audit_log(
        db,
        action="admin.user_created",
        resource_type="user",
        resource_id=user.id,
        workspace_id=ws.id,
        actor_user_id=ctx.user.id,
        details={"email": email, "role": payload.role},
    )
    db.commit()
    return AdminUserSummary(
        id=user.id, email=user.email, full_name=user.full_name, role=user.role,
        is_active=user.is_active, daily_send_limit=user.daily_send_limit,
        campaign_count=0, sent_email_count=0, total_tokens_used=0,
        created_at=user.created_at, last_login_at=user.last_login_at,
        login_token=raw_token,
    )


@router.get("/users", response_model=list[AdminUserSummary])
def list_users_for_admin(ctx: AuthContext = Depends(require_super_admin), db: Session = Depends(get_db)):
    users = db.execute(select(User).where(User.deleted_at.is_(None)).order_by(User.created_at.desc())).scalars().all()
    out = []
    dirty = False
    for u in users:
        had_token = bool(u.login_token_hash and u.login_token_encrypted)
        login_tok = _ensure_user_login_token(db, u)
        if not had_token:
            dirty = True
        c_cnt = int(db.execute(select(func.count(Campaign.id)).where(Campaign.user_id == u.id, Campaign.deleted_at.is_(None))).scalar() or 0)
        s_cnt = int(db.execute(select(func.count(SentEmail.id)).where(SentEmail.user_id == u.id, SentEmail.delivery_status == "sent")).scalar() or 0)
        tok = int(
            db.execute(
                select(func.coalesce(func.sum(AIUsage.total_tokens), 0))
                .join(AIRequest, AIUsage.ai_request_id == AIRequest.id)
                .where(AIRequest.user_id == u.id)
            ).scalar() or 0
        )
        out.append(AdminUserSummary(
            id=u.id, email=u.email, full_name=u.full_name, role=u.role, is_active=u.is_active,
            daily_send_limit=u.daily_send_limit, campaign_count=c_cnt, sent_email_count=s_cnt,
            total_tokens_used=tok, created_at=u.created_at, last_login_at=u.last_login_at,
            login_token=login_tok,
        ))
    if dirty:
        db.commit()
    return out


@router.patch("/users/{user_id}")
def update_user_status(user_id: str, payload: AdminUserStatusUpdate, ctx: AuthContext = Depends(require_super_admin), db: Session = Depends(get_db)):
    user = db.execute(select(User).where(User.id == user_id, User.deleted_at.is_(None))).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    if payload.is_active is not None:
        user.is_active = payload.is_active
    if payload.role is not None:
        user.role = payload.role
    if payload.daily_send_limit is not None:
        user.daily_send_limit = payload.daily_send_limit
    record_audit_log(db, action="admin.user_updated", resource_type="user", resource_id=user.id, actor_user_id=ctx.user.id, details=payload.model_dump(exclude_none=True))
    db.commit()
    return {"id": user.id, "email": user.email, "role": user.role, "is_active": user.is_active, "daily_send_limit": user.daily_send_limit}


@router.post("/users/{user_id}/password")
def change_user_password_by_admin(
    user_id: str,
    payload: AdminChangePasswordRequest,
    ctx: AuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    user = db.execute(select(User).where(User.id == user_id, User.deleted_at.is_(None))).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    user.password_hash = hash_password(payload.new_password)
    now = datetime.now(timezone.utc)
    open_resets = db.execute(
        select(PasswordResetToken).where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
    ).scalars().all()
    for token in open_resets:
        token.used_at = now

    record_audit_log(
        db,
        action="admin.user_password_changed",
        resource_type="user",
        resource_id=user.id,
        actor_user_id=ctx.user.id,
        details={"target_email": user.email, "self_change": user.id == ctx.user.id},
    )
    db.commit()
    return {"status": "password_updated", "id": user.id, "email": user.email}


@router.post("/users/{user_id}/rotate-token")
def rotate_user_login_token(
    user_id: str,
    ctx: AuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    user = db.execute(select(User).where(User.id == user_id, User.deleted_at.is_(None))).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    raw, tok_hash, tok_enc = generate_user_login_token()
    user.login_token_hash = tok_hash
    user.login_token_encrypted = tok_enc
    record_audit_log(
        db,
        action="admin.user_token_rotated",
        resource_type="user",
        resource_id=user.id,
        actor_user_id=ctx.user.id,
        details={"target_email": user.email},
    )
    db.commit()
    return {"status": "token_rotated", "id": user.id, "email": user.email, "login_token": raw}


@router.get("/metrics")
def platform_metrics(ctx: AuthContext = Depends(require_super_admin), db: Session = Depends(get_db)):
    total_users = int(db.execute(select(func.count(User.id)).where(User.deleted_at.is_(None))).scalar() or 0)
    total_campaigns = int(db.execute(select(func.count(Campaign.id)).where(Campaign.deleted_at.is_(None))).scalar() or 0)
    total_ai_calls = int(db.execute(select(func.count(AIRequest.id))).scalar() or 0)
    failed_ai_calls = int(db.execute(select(func.count(AIRequest.id)).where(AIRequest.status != "success")).scalar() or 0)
    total_tokens = int(db.execute(select(func.coalesce(func.sum(AIUsage.total_tokens), 0))).scalar() or 0)
    total_cost_usd = float(db.execute(select(func.coalesce(func.sum(AIUsage.estimated_cost_usd), 0.0))).scalar() or 0.0)
    jobs_running = int(db.execute(select(func.count(BackgroundJob.id)).where(BackgroundJob.status == "running")).scalar() or 0)
    jobs_failed = int(db.execute(select(func.count(BackgroundJob.id)).where(BackgroundJob.status == "failed")).scalar() or 0)
    recent_errors = db.execute(select(AIRequest).where(AIRequest.status != "success").order_by(AIRequest.created_at.desc()).limit(15)).scalars().all()
    recent_audits = db.execute(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(25)).scalars().all()
    return {
        "total_users": total_users, "total_campaigns": total_campaigns,
        "total_ai_calls": total_ai_calls, "failed_ai_calls": failed_ai_calls,
        "total_tokens": total_tokens, "estimated_cost_usd": round(total_cost_usd, 4),
        "jobs_running": jobs_running, "jobs_failed": jobs_failed,
        "recent_ai_errors": [
            {"id": e.id, "agent_name": e.agent_name, "model_name": e.model_name, "status": e.status, "error_category": e.error_category, "sanitized_error": e.sanitized_error, "created_at": e.created_at}
            for e in recent_errors
        ],
        "recent_audit_logs": [
            {"id": a.id, "action": a.action, "resource_type": a.resource_type, "resource_id": a.resource_id, "created_at": a.created_at}
            for a in recent_audits
        ],
    }


@router.get("/models")
def list_available_gemini_models(ctx: AuthContext = Depends(require_super_admin), db: Session = Depends(get_db)):
    cfg = get_gemini_runtime_config(db)
    recommended = ["deep-research-preview-04-2026", "deep-research-max-preview-04-2026", "gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.5-flash", "gemini-3.1-pro-preview", "gemini-2.5-flash", "gemini-2.5-pro"]
    if not cfg["api_key_configured"]:
        return {"models": recommended, "source": "defaults"}
    try:
        from google import genai
        client = genai.Client(api_key=cfg["api_key"])
        names = sorted({
            m.name.removeprefix("models/")
            for m in client.models.list()
            if ("gemini" in m.name.lower() or "deep-research" in m.name.lower())
            and not any(x in m.name.lower() for x in ("embedding", "tts", "image", "audio", "transcribe", "live", "computer-use"))
        })
        return {"models": names or recommended, "source": "google_api"}
    except Exception:
        return {"models": recommended, "source": "defaults"}


@router.post("/writing-policy/{version_id}/activate")
def activate_writing_policy_version(version_id: str, ctx: AuthContext = Depends(require_super_admin), db: Session = Depends(get_db)):
    target = db.execute(select(PromptVersion).where(PromptVersion.id == version_id)).scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Prompt version not found.")
    for pv in db.execute(select(PromptVersion).where(PromptVersion.policy_name == target.policy_name)).scalars().all():
        pv.is_active = pv.id == target.id
    record_audit_log(db, action="admin.writing_policy_rollback", resource_type="prompt_version", resource_id=target.id, actor_user_id=ctx.user.id, details={"version": target.version_number})
    db.commit()
    return get_active_writing_policy(db)


@router.get("/campaigns")
def list_all_campaigns_admin(ctx: AuthContext = Depends(require_super_admin), db: Session = Depends(get_db)):
    rows = db.execute(select(Campaign).where(Campaign.deleted_at.is_(None)).order_by(Campaign.created_at.desc()).limit(50)).scalars().all()
    out = []
    for c in rows:
        owner = db.get(User, c.user_id)
        out.append({
            "id": c.id, "name": c.name, "owner_email": owner.email if owner else "",
            "status": c.status, "progress_percent": c.progress_percent,
            "target_company_count": c.target_company_count, "daily_limit": c.daily_limit,
            "error_message": c.error_message, "created_at": c.created_at,
        })
    return out


@router.post("/campaigns/{campaign_id}/{action}")
def admin_control_campaign(campaign_id: str, action: str, ctx: AuthContext = Depends(require_super_admin), db: Session = Depends(get_db)):
    if action not in ("pause", "cancel", "resume"):
        raise HTTPException(status_code=400, detail="Unsupported action.")
    c = db.execute(select(Campaign).where(Campaign.id == campaign_id, Campaign.deleted_at.is_(None))).scalar_one_or_none()
    if not c:
        raise HTTPException(status_code=404, detail="Campaign not found.")
    if action == "pause":
        c.previous_status, c.status = c.status, "PAUSED"
    elif action == "cancel":
        c.status = "CANCELLED"
    elif action == "resume":
        c.status = c.previous_status or "DISCOVERY"
    record_audit_log(db, action=f"admin.campaign_{action}", resource_type="campaign", resource_id=c.id, actor_user_id=ctx.user.id)
    db.commit()
    return {"id": c.id, "status": c.status}


@router.get("/jobs")
def list_all_jobs_admin(ctx: AuthContext = Depends(require_super_admin), db: Session = Depends(get_db)):
    rows = db.execute(select(BackgroundJob).order_by(BackgroundJob.created_at.desc()).limit(40)).scalars().all()
    return [
        {"id": j.id, "campaign_id": j.campaign_id, "job_type": j.job_type, "stage": j.stage, "status": j.status, "attempts": j.attempts, "progress_message": j.progress_message, "error_message": j.error_message, "created_at": j.created_at}
        for j in rows
    ]


@router.post("/jobs/recover")
def trigger_job_recovery_admin(ctx: AuthContext = Depends(require_super_admin)):
    from app.workers.tasks import recover_stalled_jobs_task
    return recover_stalled_jobs_task(stale_minutes=20)


@router.get("/ai-requests")
def list_recent_ai_requests_admin(ctx: AuthContext = Depends(require_super_admin), db: Session = Depends(get_db)):
    rows = db.execute(select(AIRequest).order_by(AIRequest.created_at.desc()).limit(40)).scalars().all()
    return [
        {"id": r.id, "agent_name": r.agent_name, "model_name": r.model_name, "used_fallback": r.used_fallback, "used_search_grounding": r.used_search_grounding, "status": r.status, "latency_ms": r.latency_ms, "retry_count": r.retry_count, "error_category": r.error_category, "created_at": r.created_at}
        for r in rows
    ]
