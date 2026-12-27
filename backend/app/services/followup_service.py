from __future__ import annotations

from datetime import datetime, timedelta, timezone
import random
import time
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import sha256_hex
from app.models.auth import User
from app.models.campaign import Campaign
from app.models.contact import CandidateMatch, Contact
from app.models.delivery import EmailReply, Followup, SentEmail
from app.models.email_integration import EmailIntegration
from app.models.job import BackgroundJob
from app.models.research import Company
from app.services.agents.email_formatter import append_resume_tracking_param, format_salutation_for_contact
from app.services.audit_service import record_audit_log
from app.services.email_enrichment import check_domain_has_mx
from app.services.email_providers.base import EmailProviderError
from app.services.email_providers.factory import get_email_provider_client
from app.services.gmail_limits import check_mailbox_send_safety, is_offline_test_host, trip_smtp_quota_cooldown
from app.services.reply_service import is_ooo_reply, sync_replies_for_integration
from app.services.sending_service import SendingGuardError, _resolve_integration, count_sent_today, is_email_suppressed

MAX_MANUAL_FOLLOWUPS = 2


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

        replies_for_orig = db.execute(select(EmailReply).where(EmailReply.sent_email_id == orig.id)).scalars().all()
        if any(not (r.sentiment == "auto_reply" and is_ooo_reply(r.body_snippet, r.subject)) for r in replies_for_orig):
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


def _pick_secondary_proof_point(db: Session, orig: SentEmail, contact: Contact | None) -> str:
    if not contact or not contact.company_id:
        return ""
    match = db.execute(
        select(CandidateMatch).where(
            CandidateMatch.campaign_id == orig.campaign_id,
            CandidateMatch.company_id == contact.company_id,
        )
    ).scalar_one_or_none()
    if not match:
        return ""
    orig_low = (orig.body or "").lower()
    candidates = [*(match.relevant_projects or []), *(match.experience_evidence or [])]
    for item in candidates:
        cleaned = (item or "").strip().rstrip(".")
        if 15 <= len(cleaned) <= 140 and cleaned.lower()[:28] not in orig_low:
            return cleaned
    return ""


def build_manual_followup_content(
    db: Session, *, orig: SentEmail, campaign: Campaign | None, actor_user: User, next_step: int, custom_body: str | None = None,
) -> tuple[str, str]:
    subject = orig.subject if orig.subject.lower().startswith("re:") else f"Re: {orig.subject}"
    if custom_body and custom_body.strip():
        return subject[:300], custom_body.strip()
    contact = db.get(Contact, orig.contact_id) if orig.contact_id else None
    comp = db.get(Company, contact.company_id) if contact and contact.company_id else None
    salutation = format_salutation_for_contact(
        recipient_name=contact.full_name if contact else "",
        company_name=comp.name if comp else "",
        recipient_email=orig.recipient_email,
    )
    if next_step <= 1:
        proof = _pick_secondary_proof_point(db, orig, contact)
        if proof:
            middle = (
                f"Following up briefly on my note below — also wanted to share one relevant build from my recent work: {proof}. "
                "Happy to share code samples or hop on a quick 10-minute chat this week or as per your availability if useful."
            )
        else:
            middle = (
                "Following up briefly on my note below in case it got buried. "
                "Happy to share code samples or hop on a quick 10-minute chat this week or as per your availability if there is a fit on the engineering side."
            )
    else:
        middle = (
            "Bumping this one last time in case timing works better now. "
            "If your team isn't adding engineering help right now, no worries at all and I won't follow up further."
        )
    sign_lines = ["Best,", actor_user.full_name.strip() or "Thanks"]
    if campaign and campaign.include_resume_link and campaign.resume_link_url:
        sign_lines.append(f"Resume: {append_resume_tracking_param(campaign.resume_link_url, extra_params=campaign.resume_link_params)}")
    return subject[:300], f"{salutation}\n\n{middle}\n\n" + "\n".join(sign_lines)


def send_manual_followup_for_sent_email(
    db: Session, *, sent_email_id: str, workspace_id: str, actor_user: User, custom_body: str | None = None,
) -> SentEmail:
    target = db.execute(select(SentEmail).where(SentEmail.id == sent_email_id, SentEmail.workspace_id == workspace_id)).scalar_one_or_none()
    if target is None or target.delivery_status != "sent":
        raise SendingGuardError("Original sent email not found or was not delivered.")
    rec_low = target.recipient_email.strip().lower()
    orig = (
        target if target.sequence_step == 0 else db.execute(
            select(SentEmail).where(
                SentEmail.workspace_id == workspace_id, SentEmail.campaign_id == target.campaign_id,
                func.lower(SentEmail.recipient_email) == rec_low, SentEmail.sequence_step == 0, SentEmail.delivery_status == "sent",
            ).order_by(SentEmail.sent_at.desc())
        ).scalars().first() or target
    )
    if is_email_suppressed(db, workspace_id, rec_low):
        raise SendingGuardError(f"Recipient {rec_low} is on the suppression list.")
    rec_dom = rec_low.split("@")[-1] if "@" in rec_low else ""
    if not rec_dom or not check_domain_has_mx(rec_dom):
        raise SendingGuardError(f"Domain '{rec_dom}' has no valid mail server (MX record); follow-up blocked.")
    replies = db.execute(
        select(EmailReply).where(
            EmailReply.workspace_id == workspace_id,
            (EmailReply.sent_email_id == orig.id) | (func.lower(EmailReply.sender_email) == rec_low),
        )
    ).scalars().all()
    if any(not (r.sentiment == "auto_reply" and is_ooo_reply(r.body_snippet, r.subject)) for r in replies):
        raise SendingGuardError(f"{rec_low} has already replied; follow-up skipped.")

    existing_fu = int(db.execute(
        select(func.count(SentEmail.id)).where(
            SentEmail.workspace_id == workspace_id, SentEmail.campaign_id == orig.campaign_id,
            func.lower(SentEmail.recipient_email) == rec_low, SentEmail.sequence_step >= 1, SentEmail.delivery_status == "sent",
        )
    ).scalar() or 0)
    next_step = existing_fu + 1
    if next_step > MAX_MANUAL_FOLLOWUPS:
        raise SendingGuardError(f"Maximum {MAX_MANUAL_FOLLOWUPS} follow-ups already sent to {rec_low}.")

    campaign = db.get(Campaign, orig.campaign_id) if orig.campaign_id else None
    integration = _resolve_integration(db, workspace_id, orig.email_integration_id or (campaign.email_integration_id if campaign else None))
    try:
        check_mailbox_send_safety(
            db,
            workspace_id=workspace_id,
            user_id=actor_user.id,
            integration=integration,
            user_daily_limit=actor_user.daily_send_limit,
            campaign_daily_limit=campaign.daily_limit if campaign else None,
            batch_size=1,
            recipient_verification_status="verified",
        )
    except ValueError as exc:
        raise SendingGuardError(str(exc)) from exc

    subject, body = build_manual_followup_content(db, orig=orig, campaign=campaign, actor_user=actor_user, next_step=next_step, custom_body=custom_body)
    now = datetime.now(timezone.utc)
    try:
        res = get_email_provider_client(db, integration).send_email(
            sender_email=integration.email_address, recipient_email=orig.recipient_email,
            subject=subject, body=body, thread_id=orig.provider_thread_id, in_reply_to_message_id=orig.provider_message_id,
        )
    except EmailProviderError as exc:
        if exc.is_quota_error:
            trip_smtp_quota_cooldown(integration.email_address)
            integration.last_error = str(exc)[:400]
        raise SendingGuardError(str(exc)) from exc

    sent = SentEmail(
        workspace_id=workspace_id, user_id=actor_user.id, campaign_id=orig.campaign_id, contact_id=orig.contact_id,
        email_integration_id=integration.id, sender_email=integration.email_address, recipient_email=orig.recipient_email,
        subject=subject, body=body, sequence_step=next_step, idempotency_key=sha256_hex(f"manual-fu:{workspace_id}:{orig.id}:{next_step}"),
        provider=integration.provider, provider_message_id=res.provider_message_id,
        provider_thread_id=res.provider_thread_id or orig.provider_thread_id, delivery_status="sent", sent_at=now,
    )
    db.add(sent)
    fu_row = db.execute(
        select(Followup).where(Followup.sent_email_id == orig.id, Followup.step_number == next_step)
    ).scalar_one_or_none()
    if fu_row is None:
        fu_row = Followup(
            workspace_id=workspace_id, user_id=actor_user.id, campaign_id=orig.campaign_id,
            sent_email_id=orig.id, step_number=next_step, subject=subject, body=body, scheduled_for=now,
        )
        db.add(fu_row)
    fu_row.subject = subject
    fu_row.body = body
    fu_row.sent_at = now
    fu_row.status = "sent"
    fu_row.cancel_reason = None
    record_audit_log(db, action="email.manual_followup_sent", resource_type="sent_email", resource_id=sent.id, workspace_id=workspace_id, actor_user_id=actor_user.id, details={"recipient": orig.recipient_email, "step_number": next_step})
    db.flush()
    return sent


def execute_manual_bulk_followup_job(
    db: Session, *, workspace_id: str, user_id: str, job_id: str, sent_email_ids: list[str],
) -> dict[str, int]:
    job = db.get(BackgroundJob, job_id)
    user = db.get(User, user_id)
    if not user:
        if job:
            job.status, job.error_message, job.finished_at = "failed", "User not found", datetime.now(timezone.utc)
            db.commit()
        return {"sent": 0, "skipped": len(sent_email_ids)}

    now = datetime.now(timezone.utc)
    if job:
        job.status, job.started_at, job.attempts = "running", now, job.attempts + 1
        job.progress_message = f"Syncing inbox bounces/replies before sending {len(sent_email_ids)} follow-up(s)..."
        db.commit()

    # Best-effort sync of bounces & replies before executing bulk follow-ups so newly bounced/replied leads are skipped
    for integ in db.execute(
        select(EmailIntegration).where(
            EmailIntegration.workspace_id == workspace_id,
            EmailIntegration.status == "connected",
            EmailIntegration.deleted_at.is_(None),
        )
    ).scalars().all():
        try:
            sync_replies_for_integration(db, integ)
            db.commit()
        except Exception:
            db.rollback()
            job = db.get(BackgroundJob, job_id) if job_id else None
            user = db.get(User, user_id) or user

    has_real_smtp = any(
        not is_offline_test_host(i.smtp_host)
        for i in db.execute(
            select(EmailIntegration).where(
                EmailIntegration.workspace_id == workspace_id,
                EmailIntegration.status == "connected",
                EmailIntegration.deleted_at.is_(None),
            )
        ).scalars().all()
    )

    sent_cnt, skip_cnt, total = 0, 0, len(sent_email_ids)
    logs = list(job.logs or []) if job else []
    for idx, sid in enumerate(sent_email_ids, start=1):
        if sent_cnt > 0 and has_real_smtp:
            # Human-paced 12-16s interval keeps sends <= 4-5/min so Gmail never flags rapid SMTP bursts
            time.sleep(random.uniform(12.0, 16.0))
        try:
            fu = send_manual_followup_for_sent_email(db, sent_email_id=sid, workspace_id=workspace_id, actor_user=user)
            sent_cnt += 1
            msg = f"[{idx}/{total}] Sent follow-up #{fu.sequence_step} to {fu.recipient_email}"
        except SendingGuardError as exc:
            db.rollback()
            job = db.get(BackgroundJob, job_id) if job_id else None
            user = db.get(User, user_id) or user
            skip_cnt += 1
            msg = f"[{idx}/{total}] Skipped: {str(exc)[:140]}"
            low_err = str(exc).lower()
            if any(k in low_err for k in ("limit reached", "pacing limit", "burst limit", "cooldown")):
                logs.append({"ts": datetime.now(timezone.utc).isoformat(), "stage": "FOLLOWUP", "message": msg})
                skip_cnt += max(0, total - idx)
                break
        except Exception as exc:
            db.rollback()
            job = db.get(BackgroundJob, job_id) if job_id else None
            user = db.get(User, user_id) or user
            skip_cnt += 1
            msg = f"[{idx}/{total}] Error: {str(exc)[:140]}"

        logs.append({"ts": datetime.now(timezone.utc).isoformat(), "stage": "FOLLOWUP", "message": msg})
        if job:
            job.logs, job.progress_message, job.updated_at = logs[-200:], msg, datetime.now(timezone.utc)
        db.commit()

    summary = f"Follow-up job finished: {sent_cnt} sent, {skip_cnt} skipped."
    if job:
        logs.append({"ts": datetime.now(timezone.utc).isoformat(), "stage": "COMPLETED", "message": summary})
        job.logs, job.status, job.stage = logs[-200:], "completed", "COMPLETED"
        job.progress_message, job.finished_at = summary, datetime.now(timezone.utc)
        db.commit()
    return {"sent": sent_cnt, "skipped": skip_cnt}
