from __future__ import annotations

from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.delivery import EmailReply, Followup, SentEmail, SuppressionEntry
from app.models.email_integration import EmailIntegration
from app.services.bounce_service import sync_bounces_for_integration
from app.services.email_providers.factory import get_email_provider_client
from app.services.email_providers.smtp import SMTPProvider
from app.services.gmail_limits import acquire_imap_sync_slot, is_offline_test_host, release_imap_sync_slot
from app.services.sending_service import is_email_suppressed

OPT_OUT_KEYWORDS = (
    "unsubscribe",
    "remove me",
    "stop emailing",
    "do not contact",
    "opt out",
    "opt-out",
    "take me off",
)
OOO_KEYWORDS = (
    "out of office",
    "out of the office",
    "automatic reply",
    "auto-reply",
    "autoreply",
    "on vacation",
    "away from my email",
    "currently out of",
    "limited access to email",
)
TICKET_AUTO_ACK_KEYWORDS = (
    "thanks for contacting us",
    "thank you for contacting us",
    "our team will get back to you",
    "ticket has been created",
    "we received your request",
    "we have received your message",
)
NEGATIVE_NOT_HIRING_KEYWORDS = (
    "not hiring",
    "aren't hiring",
    "are not hiring",
    "no open roles",
    "no openings",
    "no current openings",
    "not looking to hire",
    "freeze on hiring",
    "not adding",
    "not recruiting",
)
POSITIVE_KEYWORDS = (
    "let's chat",
    "happy to chat",
    "love to talk",
    "schedule a call",
    "send your resume",
    "interested",
    "let's connect",
    "interview",
)


def is_ooo_reply(snippet: str, subject: str = "") -> bool:
    combined = f"{subject or ''} {snippet or ''}".lower()
    return any(k in combined for k in OOO_KEYWORDS)


def classify_reply(snippet: str, subject: str = "") -> tuple[str, bool]:
    low = f"{subject or ''} {snippet or ''}".lower()
    if any(k in low for k in OPT_OUT_KEYWORDS):
        return "opt_out", True
    if any(k in low for k in OOO_KEYWORDS) or any(k in low for k in TICKET_AUTO_ACK_KEYWORDS):
        return "auto_reply", False
    if any(k in low for k in NEGATIVE_NOT_HIRING_KEYWORDS):
        return "negative", False
    if any(k in low for k in POSITIVE_KEYWORDS):
        return "positive", False
    return "neutral", False


def cancel_pending_followups(db: Session, *, sent_email_id: str, status: str, reason: str) -> int:
    rows = db.execute(
        select(Followup).where(Followup.sent_email_id == sent_email_id, Followup.status == "scheduled")
    ).scalars().all()
    for fu in rows:
        fu.status = status
        fu.cancel_reason = reason
    db.flush()
    return len(rows)


def record_reply_and_suppress_followups(
    db: Session,
    *,
    workspace_id: str,
    sent_email: SentEmail,
    sender_email: str,
    subject: str,
    body_snippet: str,
    provider_message_id: str,
    provider_thread_id: str | None = None,
    sentiment: str | None = None,
    is_opt_out: bool | None = None,
    received_at: datetime | None = None,
) -> EmailReply:
    existing = db.execute(
        select(EmailReply).where(
            EmailReply.workspace_id == workspace_id,
            EmailReply.provider_message_id == provider_message_id,
        )
    ).scalar_one_or_none()
    if existing:
        return existing

    auto_sentiment, auto_opt_out = classify_reply(body_snippet, subject)
    final_sentiment = sentiment or auto_sentiment
    final_opt_out = auto_opt_out if is_opt_out is None else is_opt_out
    if final_sentiment == "opt_out":
        final_opt_out = True

    reply = EmailReply(
        workspace_id=workspace_id,
        campaign_id=sent_email.campaign_id,
        sent_email_id=sent_email.id,
        sender_email=sender_email.strip().lower(),
        subject=subject[:300],
        body_snippet=body_snippet[:2000],
        provider_message_id=provider_message_id,
        provider_thread_id=provider_thread_id or sent_email.provider_thread_id,
        sentiment=final_sentiment,
        is_opt_out=final_opt_out,
        received_at=received_at or datetime.now(timezone.utc),
    )
    db.add(reply)
    db.flush()

    if final_sentiment == "auto_reply" and is_ooo_reply(body_snippet, subject) and not final_opt_out:
        # Defer scheduled follow-ups by +5 days instead of cancelling when recipient is simply Out of Office
        pending = db.execute(
            select(Followup).where(Followup.sent_email_id == sent_email.id, Followup.status == "scheduled")
        ).scalars().all()
        base_dt = received_at or datetime.now(timezone.utc)
        if base_dt.tzinfo is None:
            base_dt = base_dt.replace(tzinfo=timezone.utc)
        for fu in pending:
            target_dt = base_dt + timedelta(days=5)
            sched = fu.scheduled_for if fu.scheduled_for.tzinfo else fu.scheduled_for.replace(tzinfo=timezone.utc)
            if sched < target_dt:
                fu.scheduled_for = target_dt
        db.flush()
    else:
        cancel_pending_followups(
            db,
            sent_email_id=sent_email.id,
            status="cancelled_opt_out" if final_opt_out else "cancelled_reply",
            reason="Recipient opted out" if final_opt_out else "Recipient replied",
        )

    if final_opt_out and not is_email_suppressed(db, workspace_id, sender_email):
        db.add(
            SuppressionEntry(
                workspace_id=workspace_id,
                email=sender_email.strip().lower(),
                reason="opt_out",
                source="reply_detection",
            )
        )
        db.flush()

    return reply


def sync_replies_for_integration(
    db: Session, integration: EmailIntegration, *, skip_bounce_scan: bool = False, manual: bool = False,
) -> int:
    use_slot = integration.provider == "smtp" and not is_offline_test_host(integration.smtp_host) and not skip_bounce_scan
    slot_token = ""
    if use_slot:
        ok, slot_token = acquire_imap_sync_slot(integration.email_address, manual=manual)
        if not ok:
            return 0
    try:
        if not skip_bounce_scan:
            sync_bounces_for_integration(db, integration)
        return _sync_replies_inner(db, integration)
    finally:
        if slot_token:
            release_imap_sync_slot(integration.email_address, slot_token)


def _sync_replies_inner(db: Session, integration: EmailIntegration) -> int:

    sent_rows = db.execute(
        select(SentEmail).where(
            SentEmail.workspace_id == integration.workspace_id,
            SentEmail.email_integration_id == integration.id,
            SentEmail.delivery_status == "sent",
            SentEmail.provider_thread_id.is_not(None),
        )
    ).scalars().all()
    if not sent_rows:
        return 0

    # Order newest-first so thread_map associates with the most recent outreach to that thread
    sent_rows.sort(key=lambda s: s.sent_at or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    thread_map: dict[str, SentEmail] = {}
    sent_lookup: list[dict] = []
    for s in sent_rows:
        if s.provider_thread_id and s.provider_thread_id not in thread_map:
            thread_map[s.provider_thread_id] = s
        sent_lookup.append({
            "recipient_email": s.recipient_email,
            "provider_thread_id": s.provider_thread_id,
            "subject": s.subject,
            "sent_at": s.sent_at,
        })

    provider = get_email_provider_client(db, integration)
    if isinstance(provider, SMTPProvider):
        # Scan from earliest sent date when no replies synced yet, otherwise incremental since last_synced_at
        has_any_reply = db.execute(select(EmailReply.id).where(EmailReply.workspace_id == integration.workspace_id).limit(1)).first() is not None
        eff_since = integration.last_synced_at if has_any_reply else None
        incoming = provider.fetch_replies(thread_ids=list(thread_map.keys()), since=eff_since, sent_lookup=sent_lookup)
    else:
        incoming = provider.fetch_replies(thread_ids=list(thread_map.keys()), since=integration.last_synced_at)

    new_count = 0
    for msg in incoming:
        if msg.sender_email.lower() == integration.email_address.lower():
            continue
        sent = thread_map.get(msg.provider_thread_id or "")
        if not sent:
            continue
        exists = db.execute(
            select(EmailReply.id).where(
                EmailReply.workspace_id == integration.workspace_id,
                EmailReply.provider_message_id == msg.provider_message_id,
            )
        ).scalar_one_or_none()
        if exists:
            continue
        record_reply_and_suppress_followups(
            db,
            workspace_id=integration.workspace_id,
            sent_email=sent,
            sender_email=msg.sender_email,
            subject=msg.subject,
            body_snippet=msg.body_snippet,
            provider_message_id=msg.provider_message_id,
            provider_thread_id=msg.provider_thread_id,
            received_at=msg.received_at,
        )
        new_count += 1

    integration.last_synced_at = datetime.now(timezone.utc)
    db.flush()
    return new_count
