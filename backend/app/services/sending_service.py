from __future__ import annotations

from datetime import datetime, timedelta, timezone
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import sha256_hex
from app.models.auth import User
from app.models.campaign import Campaign
from app.models.contact import Contact
from app.models.delivery import Followup, SentEmail, SuppressionEntry
from app.models.draft import EmailApproval, EmailDraft
from app.models.email_integration import EmailIntegration
from app.services.agents.email_formatter import (
    ensure_resume_tracking_in_body,
    replace_resume_link_in_body,
    swap_email_salutation,
)
from app.services.audit_service import record_audit_log
from app.services.email_enrichment import check_domain_has_mx
from app.services.email_providers.base import EmailProviderError
from app.services.email_providers.factory import get_email_provider_client
from app.services.gmail_limits import check_mailbox_send_safety, trip_smtp_quota_cooldown


class SendingGuardError(RuntimeError):
    pass


def is_email_suppressed(db: Session, workspace_id: str, email: str) -> bool:
    row = db.execute(
        select(SuppressionEntry).where(
            SuppressionEntry.workspace_id == workspace_id,
            func.lower(SuppressionEntry.email) == email.strip().lower(),
        )
    ).scalar_one_or_none()
    return row is not None


def count_sent_today(db: Session, workspace_id: str, user_id: str) -> int:
    # Rolling 24-hour window (matching Gmail's rolling 24h reset) including both delivered and bounced sends
    rolling_24h = datetime.now(timezone.utc) - timedelta(hours=24)
    return int(
        db.execute(
            select(func.count(SentEmail.id)).where(
                SentEmail.workspace_id == workspace_id,
                SentEmail.user_id == user_id,
                SentEmail.delivery_status.in_(["sent", "bounced"]),
                SentEmail.sent_at >= rolling_24h,
            )
        ).scalar()
        or 0
    )


def schedule_followups_for_sent_email(db: Session, campaign: Campaign, sent: SentEmail) -> list[Followup]:
    if not campaign.followups_enabled or campaign.max_followups <= 0:
        return []
    created: list[Followup] = []
    for step in range(1, campaign.max_followups + 1):
        due_at = sent.sent_at + timedelta(days=campaign.followup_delay_days * step)
        subject = sent.subject if sent.subject.lower().startswith("re:") else f"Re: {sent.subject}"
        body = (
            "Following up briefly on my note below in case it got buried. "
            "Happy to share code samples or chat for 10 minutes if there is a fit."
            if step == 1
            else "Circling back one final time on my earlier email. "
            "If timing is not right now, I completely understand and will not follow up further."
        )
        fu = Followup(
            workspace_id=sent.workspace_id,
            user_id=sent.user_id,
            campaign_id=sent.campaign_id,
            sent_email_id=sent.id,
            step_number=step,
            subject=subject,
            body=body,
            scheduled_for=due_at,
            status="scheduled",
        )
        db.add(fu)
        created.append(fu)
    db.flush()
    return created


def _resolve_integration(db: Session, workspace_id: str, preferred_id: str | None) -> EmailIntegration:
    integration = None
    if preferred_id:
        integration = db.execute(
            select(EmailIntegration).where(
                EmailIntegration.id == preferred_id,
                EmailIntegration.workspace_id == workspace_id,
                EmailIntegration.deleted_at.is_(None),
            )
        ).scalar_one_or_none()
    if integration is None:
        integration = db.execute(
            select(EmailIntegration)
            .where(
                EmailIntegration.workspace_id == workspace_id,
                EmailIntegration.deleted_at.is_(None),
                EmailIntegration.status == "connected",
            )
            .order_by(EmailIntegration.is_default.desc(), EmailIntegration.created_at.desc())
        ).scalars().first()
    if integration is None:
        raise SendingGuardError("No connected email integration found. Connect Gmail, Outlook, or SMTP first.")
    return integration


def send_approved_draft(
    db: Session,
    *,
    draft: EmailDraft,
    actor_user: User,
    allow_campaign_auto_send: bool = False,
) -> SentEmail:
    campaign = db.execute(
        select(Campaign).where(Campaign.id == draft.campaign_id, Campaign.workspace_id == draft.workspace_id)
    ).scalar_one_or_none()
    if campaign is None:
        raise SendingGuardError("Associated campaign not found.")

    approval = db.execute(
        select(EmailApproval)
        .where(
            EmailApproval.workspace_id == draft.workspace_id,
            EmailApproval.email_draft_id == draft.id,
            EmailApproval.decision.in_(["approved", "auto_authorized"]),
        )
        .order_by(EmailApproval.decided_at.desc())
    ).scalars().first()
    if approval is None:
        if allow_campaign_auto_send and campaign.auto_send_authorized and draft.audit_passed:
            db.add(
                EmailApproval(
                    workspace_id=draft.workspace_id,
                    email_draft_id=draft.id,
                    approved_by_user_id=actor_user.id,
                    decision="auto_authorized",
                    notes="Campaign-level auto-send explicitly authorized by user",
                )
            )
            db.flush()
        else:
            raise SendingGuardError("Email cannot be sent without explicit user approval.")

    contact = db.execute(
        select(Contact).where(Contact.id == draft.contact_id, Contact.workspace_id == draft.workspace_id)
    ).scalar_one_or_none()
    if contact is None or not contact.email:
        raise SendingGuardError("Contact has no recipient email address.")
    recipient = contact.email.strip().lower()

    if is_email_suppressed(db, draft.workspace_id, recipient):
        draft.status = "SUPPRESSED"
        db.flush()
        raise SendingGuardError(f"Recipient {recipient} is on the workspace suppression list.")

    recip_domain = recipient.split("@")[-1] if "@" in recipient else ""
    if not recip_domain or not check_domain_has_mx(recip_domain):
        raise SendingGuardError(
            f"Domain '{recip_domain}' has no valid mail server (MX record); send blocked to protect your sender reputation."
        )

    dup = db.execute(
        select(SentEmail.id).where(
            SentEmail.workspace_id == draft.workspace_id,
            SentEmail.campaign_id == draft.campaign_id,
            func.lower(SentEmail.recipient_email) == recipient,
            SentEmail.sequence_step == 0,
            SentEmail.delivery_status == "sent",
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise SendingGuardError(f"Duplicate send prevented: email already sent to {recipient} in this campaign.")

    integration = _resolve_integration(db, draft.workspace_id, campaign.email_integration_id)
    try:
        check_mailbox_send_safety(
            db,
            workspace_id=draft.workspace_id,
            user_id=actor_user.id,
            integration=integration,
            user_daily_limit=actor_user.daily_send_limit,
            campaign_daily_limit=campaign.daily_limit,
            batch_size=1,
            recipient_verification_status=contact.email_verification_status,
        )
    except ValueError as exc:
        raise SendingGuardError(str(exc)) from exc
    if campaign.include_resume_link and campaign.resume_link_url:
        updated_body = ensure_resume_tracking_in_body(draft.body, campaign.resume_link_url, extra_params=campaign.resume_link_params)
        if updated_body != draft.body:
            draft.body = updated_body
    draft.status = "SENDING"
    db.flush()
    idem_key = sha256_hex(f"{draft.workspace_id}:{draft.campaign_id}:{recipient}:0")

    try:
        provider = get_email_provider_client(db, integration)
        res = provider.send_email(
            sender_email=integration.email_address,
            recipient_email=recipient,
            subject=draft.subject,
            body=draft.body,
        )
        sent = SentEmail(
            workspace_id=draft.workspace_id, user_id=actor_user.id, campaign_id=draft.campaign_id,
            email_draft_id=draft.id, contact_id=contact.id, email_integration_id=integration.id,
            sender_email=integration.email_address, recipient_email=recipient,
            subject=draft.subject, body=draft.body, sequence_step=0, idempotency_key=idem_key,
            provider=integration.provider, provider_message_id=res.provider_message_id,
            provider_thread_id=res.provider_thread_id, delivery_status="sent",
        )
        db.add(sent)
        draft.status = "SENT"
        db.flush()
        schedule_followups_for_sent_email(db, campaign, sent)
        record_audit_log(
            db, action="email.sent", resource_type="sent_email", resource_id=sent.id,
            workspace_id=draft.workspace_id, actor_user_id=actor_user.id,
            details={"provider": integration.provider, "campaign_id": draft.campaign_id},
        )
        return sent
    except EmailProviderError as exc:
        draft.status = "FAILED"
        if exc.is_auth_error:
            integration.status = "expired"
            integration.last_error = str(exc)
        elif exc.is_quota_error:
            trip_smtp_quota_cooldown(integration.email_address)
            integration.last_error = str(exc)[:400]
        db.add(
            SentEmail(
                workspace_id=draft.workspace_id, user_id=actor_user.id, campaign_id=draft.campaign_id,
                email_draft_id=draft.id, contact_id=contact.id, email_integration_id=integration.id,
                sender_email=integration.email_address, recipient_email=recipient,
                subject=draft.subject, body=draft.body, sequence_step=0,
                idempotency_key=f"fail-{idem_key}-{datetime.now(timezone.utc).timestamp()}",
                provider=integration.provider, delivery_status="failed", error_message=str(exc)[:500],
            )
        )
        db.flush()
        raise SendingGuardError(str(exc)) from exc
