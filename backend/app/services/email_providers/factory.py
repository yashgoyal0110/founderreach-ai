from __future__ import annotations

from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.core.security import decrypt_secret, encrypt_secret
from app.models.email_integration import EmailIntegration
from app.services.email_providers.base import BaseEmailProvider, EmailProviderError
from app.services.email_providers.gmail import GmailProvider, refresh_gmail_token
from app.services.email_providers.outlook import OutlookProvider, refresh_outlook_token
from app.services.email_providers.smtp import SMTPProvider


def get_email_provider_client(db: Session, integration: EmailIntegration) -> BaseEmailProvider:
    if integration.status in ("revoked",):
        raise EmailProviderError("Email integration has been revoked. Please reconnect.", is_auth_error=True)

    now = datetime.now(timezone.utc)

    if integration.provider == "gmail":
        access_token = decrypt_secret(integration.encrypted_access_token or "")
        refresh_token = decrypt_secret(integration.encrypted_refresh_token or "")
        expires_at = integration.token_expires_at
        if expires_at and expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)

        if (not access_token or (expires_at and expires_at <= now + timedelta(minutes=2))):
            if not refresh_token:
                integration.status = "expired"
                integration.last_error = "Access token expired and no refresh token is available."
                db.flush()
                raise EmailProviderError("Gmail token expired; please reconnect.", is_auth_error=True)
            try:
                refreshed = refresh_gmail_token(refresh_token)
                integration.encrypted_access_token = encrypt_secret(refreshed.access_token)
                integration.token_expires_at = refreshed.expires_at
                integration.status = "connected"
                integration.last_error = None
                db.flush()
                access_token = refreshed.access_token
            except EmailProviderError as exc:
                integration.status = "expired"
                integration.last_error = str(exc)
                db.flush()
                raise
        return GmailProvider(access_token)

    if integration.provider == "outlook":
        access_token = decrypt_secret(integration.encrypted_access_token or "")
        refresh_token = decrypt_secret(integration.encrypted_refresh_token or "")
        expires_at = integration.token_expires_at
        if expires_at and expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)

        if (not access_token or (expires_at and expires_at <= now + timedelta(minutes=2))):
            if not refresh_token:
                integration.status = "expired"
                integration.last_error = "Outlook token expired and no refresh token is available."
                db.flush()
                raise EmailProviderError("Outlook token expired; please reconnect.", is_auth_error=True)
            try:
                refreshed = refresh_outlook_token(refresh_token)
                integration.encrypted_access_token = encrypt_secret(refreshed.access_token)
                if refreshed.refresh_token:
                    integration.encrypted_refresh_token = encrypt_secret(refreshed.refresh_token)
                integration.token_expires_at = refreshed.expires_at
                integration.status = "connected"
                integration.last_error = None
                db.flush()
                access_token = refreshed.access_token
            except EmailProviderError as exc:
                integration.status = "expired"
                integration.last_error = str(exc)
                db.flush()
                raise
        return OutlookProvider(access_token)

    if integration.provider == "smtp":
        password = decrypt_secret(integration.encrypted_smtp_password or "")
        return SMTPProvider(
            host=integration.smtp_host or "",
            port=integration.smtp_port or 587,
            username=integration.smtp_username or integration.email_address,
            password=password,
            use_tls=integration.smtp_use_tls,
            imap_host=integration.imap_host,
            imap_port=integration.imap_port,
        )

    raise EmailProviderError(f"Unsupported email provider: {integration.provider}")
