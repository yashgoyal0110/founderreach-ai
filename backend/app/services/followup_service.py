from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import sha256_hex
from app.models.auth import User
from app.models.campaign import Campaign
from app.models.delivery import EmailReply, Followup, SentEmail
from app.models.email_integration import EmailIntegration
from app.services.email_providers.base import EmailProviderError
from app.services.email_providers.factory import get_email_provider_client
from app.services.sending_service import count_sent_today, is_email_suppressed


def process_due_followups_batch(db: Session) -> dict[str, int]:
    now = datetime.now(timezone.utc)
    due = db.execute(
        select(Followup).where(Followup.status == "scheduled", Followup.scheduled_for <= now).limit(50)
    ).scalars().all()

    sent_count = 0
    skipped = 0
    for fu in due:
        orig = db.get(SentEmail, fu.sent_email_id)
        campaign = db.get(Campaign, fu.campaign_id)
        user = db.get(User, fu.user_id)
        if not orig or not campaign or not user or not campaign.followups_enabled or campaign.status in ("PAUSED", "CANCELLED"):
            skipped += 1
            continue

        if db.execute(select(EmailReply.id).where(EmailReply.sent_email_id == orig.id)).scalar_one_or_none():
            fu.status = "cancelled_reply"
            fu.cancel_reason = "Reply received"
            skipped += 1
            continue

        if is_email_suppressed(db, fu.workspace_id, orig.recipient_email):
            fu.status = "cancelled_opt_out"
            fu.cancel_reason = "Recipient suppressed"
            skipped += 1
            continue

        if count_sent_today(db, fu.workspace_id, user.id) >= min(user.daily_send_limit, campaign.daily_limit):
            skipped += 1
            continue

        dup = db.execute(
            select(SentEmail.id).where(
                SentEmail.workspace_id == fu.workspace_id,
                SentEmail.campaign_id == fu.campaign_id,
                func.lower(SentEmail.recipient_email) == orig.recipient_email.lower(),
                SentEmail.sequence_step == fu.step_number,
                SentEmail.delivery_status == "sent",
            )
        ).scalar_one_or_none()
        if dup:
            fu.status = "sent"
            skipped += 1
            continue

        integration = db.get(EmailIntegration, orig.email_integration_id) if orig.email_integration_id else None
        if not integration or integration.status != "connected":
            skipped += 1
            continue

        try:
            provider = get_email_provider_client(db, integration)
            res = provider.send_email(
                sender_email=integration.email_address,
                recipient_email=orig.recipient_email,
                subject=fu.subject,
                body=fu.body,
                thread_id=orig.provider_thread_id,
                in_reply_to_message_id=orig.provider_message_id,
            )
            db.add(
                SentEmail(
                    workspace_id=fu.workspace_id,
                    user_id=fu.user_id,
                    campaign_id=fu.campaign_id,
                    contact_id=orig.contact_id,
                    email_integration_id=integration.id,
                    sender_email=integration.email_address,
                    recipient_email=orig.recipient_email,
                    subject=fu.subject,
                    body=fu.body,
                    sequence_step=fu.step_number,
                    idempotency_key=sha256_hex(f"{fu.workspace_id}:{fu.campaign_id}:{orig.recipient_email}:{fu.step_number}"),
                    provider=integration.provider,
                    provider_message_id=res.provider_message_id,
                    provider_thread_id=res.provider_thread_id or orig.provider_thread_id,
                    delivery_status="sent",
                )
            )
            fu.status = "sent"
            fu.sent_at = datetime.now(timezone.utc)
            sent_count += 1
        except EmailProviderError as exc:
            fu.status = "failed"
            fu.cancel_reason = str(exc)[:250]
            skipped += 1
        db.flush()

    return {"sent": sent_count, "skipped": skipped}
