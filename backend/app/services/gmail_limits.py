from __future__ import annotations

from datetime import datetime, timedelta, timezone
import secrets
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.rate_limit import rate_limiter
from app.models.delivery import SentEmail
from app.models.email_integration import EmailIntegration

PERSONAL_GMAIL_DOMAINS = {"gmail.com", "googlemail.com"}

SAFE_PERSONAL_GMAIL_24H_CAP = 45
SAFE_WORKSPACE_GMAIL_24H_CAP = 80
SAFE_HOURLY_SEND_CAP = 20
SAFE_PER_MINUTE_SEND_CAP = 5

BOUNCE_GUARD_MIN_BOUNCES_24H = 5
BOUNCE_GUARD_MAX_RATE = 0.10

IMAP_AUTO_SYNC_COOLDOWN_SECONDS = 90
IMAP_MANUAL_SYNC_COOLDOWN_SECONDS = 25
SMTP_QUOTA_COOLDOWN_SECONDS = 3600


def is_gmail_backed_integration(integration: EmailIntegration) -> bool:
    email_dom = (integration.email_address or "").strip().lower().split("@")[-1]
    smtp_host = (integration.smtp_host or "").strip().lower()
    return (
        integration.provider == "gmail"
        or email_dom in PERSONAL_GMAIL_DOMAINS
        or "gmail.com" in smtp_host
        or "googlemail.com" in smtp_host
    )


def is_personal_gmail_address(email: str) -> bool:
    dom = (email or "").strip().lower().split("@")[-1]
    return dom in PERSONAL_GMAIL_DOMAINS


def is_offline_test_host(host: str | None) -> bool:
    h = (host or "").strip().lower()
    return not h or h.endswith((".example.com", ".example", ".test")) or h == "localhost"


def effective_mailbox_24h_cap(integration: EmailIntegration, user_limit: int, campaign_limit: int | None = None) -> int:
    requested = min(user_limit, campaign_limit) if campaign_limit is not None else user_limit
    if is_personal_gmail_address(integration.email_address):
        return min(requested, SAFE_PERSONAL_GMAIL_24H_CAP)
    if is_gmail_backed_integration(integration):
        return min(requested, SAFE_WORKSPACE_GMAIL_24H_CAP)
    return requested


def count_mailbox_attempts_in_window(
    db: Session,
    *,
    workspace_id: str,
    sender_email: str,
    user_id: str | None = None,
    window: timedelta,
) -> tuple[int, int]:
    since = datetime.now(timezone.utc) - window
    sender_low = (sender_email or "").strip().lower()
    scope_cond = (
        or_(func.lower(SentEmail.sender_email) == sender_low, SentEmail.user_id == user_id)
        if user_id else (func.lower(SentEmail.sender_email) == sender_low)
    )
    total = int(
        db.execute(
            select(func.count(SentEmail.id)).where(
                SentEmail.workspace_id == workspace_id,
                scope_cond,
                SentEmail.delivery_status.in_(["sent", "bounced"]),
                SentEmail.sent_at >= since,
            )
        ).scalar()
        or 0
    )
    bounced = int(
        db.execute(
            select(func.count(SentEmail.id)).where(
                SentEmail.workspace_id == workspace_id,
                func.lower(SentEmail.sender_email) == sender_low,
                SentEmail.delivery_status == "bounced",
                SentEmail.sent_at >= since,
            )
        ).scalar()
        or 0
    )
    return total, bounced



def check_mailbox_send_safety(
    db: Session,
    *,
    workspace_id: str,
    user_id: str,
    integration: EmailIntegration,
    user_daily_limit: int,
    campaign_daily_limit: int | None,
    batch_size: int = 1,
    recipient_verification_status: str = "verified",
) -> None:
    sender = (integration.email_address or "").strip().lower()
    if rate_limiter.is_locked(f"smtp_quota_cd:{sender}"):
        raise ValueError(
            f"Mailbox {sender} is in a 60-minute safety cooldown after a Gmail temporary rate-limit response."
        )

    cap_24h = effective_mailbox_24h_cap(integration, user_daily_limit, campaign_daily_limit)
    used_24h, bounced_24h = count_mailbox_attempts_in_window(
        db, workspace_id=workspace_id, sender_email=sender, user_id=user_id, window=timedelta(hours=24),
    )
    if used_24h + batch_size > cap_24h:
        raise ValueError(f"Daily outreach limit reached ({used_24h}/{cap_24h} rolling 24h sends/bounces for {sender}).")

    used_1h, _ = count_mailbox_attempts_in_window(
        db, workspace_id=workspace_id, sender_email=sender, window=timedelta(hours=1),
    )
    if used_1h + batch_size > SAFE_HOURLY_SEND_CAP:
        raise ValueError(
            f"Hourly Gmail pacing limit reached ({used_1h}/{SAFE_HOURLY_SEND_CAP} in last hour for {sender}). Space sends out to protect account health."
        )

    used_1m, _ = count_mailbox_attempts_in_window(
        db, workspace_id=workspace_id, sender_email=sender, window=timedelta(minutes=1),
    )
    if used_1m + batch_size > SAFE_PER_MINUTE_SEND_CAP:
        raise ValueError(
            f"Per-minute burst limit reached ({used_1m}/{SAFE_PER_MINUTE_SEND_CAP} in last 60s for {sender}). Wait 60 seconds before sending again."
        )

    if (
        recipient_verification_status != "verified"
        and bounced_24h >= BOUNCE_GUARD_MIN_BOUNCES_24H
        and used_24h > 0
        and (bounced_24h / used_24h) >= BOUNCE_GUARD_MAX_RATE
    ):
        raise ValueError(
            f"Gmail bounce protection active: {sender} had {bounced_24h} hard bounces in the last 24h. Unverified/guessed addresses are paused to prevent a 24h Gmail suspension (verified emails can still be sent)."
        )


def trip_smtp_quota_cooldown(sender_email: str) -> None:
    sender = (sender_email or "").strip().lower()
    if sender:
        rate_limiter.acquire_lock(f"smtp_quota_cd:{sender}", "throttled", ttl_seconds=SMTP_QUOTA_COOLDOWN_SECONDS)


def acquire_imap_sync_slot(sender_email: str, *, manual: bool = False) -> tuple[bool, str]:
    sender = (sender_email or "").strip().lower()
    if not sender:
        return False, ""
    cd_key = f"imap_cd:{'manual' if manual else 'auto'}:{sender}"
    if rate_limiter.is_locked(cd_key):
        return False, ""
    token = secrets.token_hex(6)
    if not rate_limiter.acquire_lock(f"imap_conn:{sender}", token, ttl_seconds=60):
        return False, ""
    ttl = IMAP_MANUAL_SYNC_COOLDOWN_SECONDS if manual else IMAP_AUTO_SYNC_COOLDOWN_SECONDS
    rate_limiter.acquire_lock(cd_key, "1", ttl_seconds=ttl)
    return True, token


def release_imap_sync_slot(sender_email: str, token: str) -> None:
    sender = (sender_email or "").strip().lower()
    if sender and token:
        rate_limiter.release_lock(f"imap_conn:{sender}", token)
