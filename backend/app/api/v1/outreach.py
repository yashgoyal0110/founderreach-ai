from __future__ import annotations

from datetime import datetime, timedelta, timezone
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context
from app.core.database import get_db
from app.models.contact import Contact
from app.models.delivery import EmailReply, Followup, SentEmail, SuppressionEntry
from app.models.email_integration import EmailIntegration
from app.models.job import BackgroundJob
from app.models.research import Company
from app.schemas.ai import BulkFollowupJobRequest, FollowupUpdateRequest, ManualFollowupRequest, ReplyRecordRequest, SuppressionCreateRequest
from app.services.bounce_service import sync_bounces_for_integration
from app.services.email_providers.base import EmailProviderError
from app.services.followup_service import MAX_MANUAL_FOLLOWUPS, send_manual_followup_for_sent_email
from app.services.gmail_limits import (
    SAFE_HOURLY_SEND_CAP,
    SAFE_PER_MINUTE_SEND_CAP,
    acquire_imap_sync_slot,
    count_mailbox_attempts_in_window,
    effective_mailbox_24h_cap,
    is_offline_test_host,
    release_imap_sync_slot,
)
from app.services.reply_service import is_ooo_reply, record_reply_and_suppress_followups, sync_replies_for_integration
from app.services.sending_service import SendingGuardError
from app.workers.tasks import run_manual_bulk_followups_task

router = APIRouter(prefix="/outreach", tags=["outreach"])


def _compute_workspace_sent_meta(db: Session, ws_id: str, rows: list[SentEmail]) -> dict[str, dict]:
    reply_rows = db.execute(select(EmailReply).where(EmailReply.workspace_id == ws_id)).scalars().all()
    blocking_replies = [r for r in reply_rows if not (r.sentiment == "auto_reply" and is_ooo_reply(r.body_snippet, r.subject))]
    replied_sent_ids = {r.sent_email_id for r in blocking_replies}
    replied_senders = {(r.sender_email or "").strip().lower() for r in blocking_replies if r.sender_email}
    suppressed = {(e or "").strip().lower() for e in db.execute(select(SuppressionEntry.email).where(SuppressionEntry.workspace_id == ws_id)).scalars().all() if e}
    cids = {r.contact_id for r in rows if r.contact_id}
    c_map = {
        cid: (cn or "", comp or "")
        for cid, cn, comp in (
            db.execute(select(Contact.id, Contact.full_name, Company.name).outerjoin(Company, Contact.company_id == Company.id).where(Contact.id.in_(cids))).all()
            if cids else []
        )
    }
    fu_counts: dict[tuple[str | None, str], int] = {}
    latest_ts: dict[tuple[str | None, str], datetime] = {}
    for r in rows:
        if r.delivery_status != "sent":
            continue
        k = (r.campaign_id, r.recipient_email.strip().lower())
        if r.sequence_step >= 1:
            fu_counts[k] = fu_counts.get(k, 0) + 1
        if r.sent_at and (k not in latest_ts or r.sent_at > latest_ts[k]):
            latest_ts[k] = r.sent_at

    meta: dict[str, dict] = {}
    for r in rows:
        rec_low = r.recipient_email.strip().lower()
        k = (r.campaign_id, rec_low)
        has_reply = (r.id in replied_sent_ids) or (rec_low in replied_senders)
        is_sup = rec_low in suppressed
        f_cnt = fu_counts.get(k, 0)
        cname, comp_name = c_map.get(r.contact_id or "", ("", ""))
        can_fu = r.sequence_step == 0 and r.delivery_status == "sent" and not has_reply and not is_sup and f_cnt < MAX_MANUAL_FOLLOWUPS
        reason = (
            "Bounced" if r.delivery_status == "bounced"
            else "Replied" if has_reply
            else "Suppressed" if is_sup
            else f"Max {MAX_MANUAL_FOLLOWUPS} follow-ups sent" if f_cnt >= MAX_MANUAL_FOLLOWUPS
            else None
        )
        meta[r.id] = {
            "contact_name": cname, "company_name": comp_name, "has_reply": has_reply, "is_suppressed": is_sup,
            "followup_count": f_cnt, "last_activity_at": latest_ts.get(k, r.sent_at),
            "can_followup": can_fu, "followup_block_reason": reason if r.sequence_step == 0 else None,
        }
    return meta


@router.get("/sent")
def list_sent_emails(campaign_id: str | None = Query(default=None), ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    all_rows = db.execute(select(SentEmail).where(SentEmail.workspace_id == ctx.workspace.id).order_by(SentEmail.sent_at.desc())).scalars().all()
    meta_map = _compute_workspace_sent_meta(db, ctx.workspace.id, all_rows)
    return [
        {
            "id": s.id, "campaign_id": s.campaign_id, "email_draft_id": s.email_draft_id,
            "sender_email": s.sender_email, "recipient_email": s.recipient_email,
            "subject": s.subject, "body": s.body, "sequence_step": s.sequence_step,
            "provider": s.provider, "provider_message_id": s.provider_message_id,
            "provider_thread_id": s.provider_thread_id, "delivery_status": s.delivery_status,
            "error_message": s.error_message, "sent_at": s.sent_at,
            **meta_map.get(s.id, {}),
        }
        for s in all_rows if not campaign_id or s.campaign_id == campaign_id
    ]


@router.post("/sent/{sent_email_id}/followup")
def trigger_single_followup(
    sent_email_id: str,
    payload: ManualFollowupRequest | None = None,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    try:
        fu = send_manual_followup_for_sent_email(
            db, sent_email_id=sent_email_id, workspace_id=ctx.workspace.id,
            actor_user=ctx.user, custom_body=payload.body if payload else None,
        )
        db.commit()
        return {"status": "sent", "sent_email_id": fu.id, "step_number": fu.sequence_step, "recipient_email": fu.recipient_email, "subject": fu.subject}
    except SendingGuardError as exc:
        db.commit()
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/followups/start-all")
def start_bulk_followup_job(
    payload: BulkFollowupJobRequest | None = None,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    req = payload or BulkFollowupJobRequest()
    all_rows = db.execute(select(SentEmail).where(SentEmail.workspace_id == ctx.workspace.id).order_by(SentEmail.sent_at.asc())).scalars().all()
    meta_map = _compute_workspace_sent_meta(db, ctx.workspace.id, all_rows)
    cutoff = datetime.now(timezone.utc) - timedelta(days=req.min_days_since_last)

    eligible_ids: list[str] = []
    for s in all_rows:
        if req.campaign_id and s.campaign_id != req.campaign_id:
            continue
        m = meta_map.get(s.id)
        if not m or not m["can_followup"]:
            continue
        last_ts = m["last_activity_at"]
        if last_ts and req.min_days_since_last > 0:
            ts_utc = last_ts if last_ts.tzinfo else last_ts.replace(tzinfo=timezone.utc)
            if ts_utc > cutoff:
                continue
        eligible_ids.append(s.id)

    if not eligible_ids:
        return {"status": "no_eligible", "queued_count": 0, "job_id": None}

    job = BackgroundJob(
        workspace_id=ctx.workspace.id, campaign_id=req.campaign_id,
        job_type="manual_bulk_followup", stage="FOLLOWUP", status="queued",
        progress_message=f"Queued follow-up job for {len(eligible_ids)} email(s)",
        logs=[{"ts": datetime.now(timezone.utc).isoformat(), "stage": "FOLLOWUP", "message": f"Started manual follow-up job for {len(eligible_ids)} eligible email(s)"}],
    )
    db.add(job)
    db.flush()
    db.commit()
    try:
        task = run_manual_bulk_followups_task.delay(ctx.workspace.id, ctx.user.id, job.id, eligible_ids)
        job.celery_task_id = str(task.id)
        db.commit()
    except Exception:
        db.rollback()
    return {"status": "started", "job_id": job.id, "queued_count": len(eligible_ids)}


@router.get("/followups/jobs")
def list_bulk_followup_jobs(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    jobs = db.execute(
        select(BackgroundJob)
        .where(BackgroundJob.workspace_id == ctx.workspace.id, BackgroundJob.job_type == "manual_bulk_followup")
        .order_by(BackgroundJob.created_at.desc())
        .limit(10)
    ).scalars().all()
    return [
        {
            "id": j.id, "status": j.status, "stage": j.stage,
            "progress_message": j.progress_message, "error_message": j.error_message,
            "logs": j.logs or [], "created_at": j.created_at, "finished_at": j.finished_at,
        }
        for j in jobs
    ]


@router.get("/replies")
def list_replies(campaign_id: str | None = Query(default=None), ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    q = select(EmailReply).where(EmailReply.workspace_id == ctx.workspace.id)
    if campaign_id:
        q = q.where(EmailReply.campaign_id == campaign_id)
    return [
        {
            "id": r.id, "campaign_id": r.campaign_id, "sent_email_id": r.sent_email_id,
            "sender_email": r.sender_email, "subject": r.subject, "body_snippet": r.body_snippet,
            "sentiment": r.sentiment, "is_opt_out": r.is_opt_out, "received_at": r.received_at,
        }
        for r in db.execute(q.order_by(EmailReply.received_at.desc())).scalars().all()
    ]


@router.get("/mailbox-health")
def get_mailbox_health(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    from app.core.rate_limit import rate_limiter

    integrations = db.execute(
        select(EmailIntegration).where(
            EmailIntegration.workspace_id == ctx.workspace.id,
            EmailIntegration.status == "connected",
            EmailIntegration.deleted_at.is_(None),
        )
    ).scalars().all()
    out = []
    for integ in integrations:
        cap_24h = effective_mailbox_24h_cap(integ, ctx.user.daily_send_limit, None)
        used_24h, bounced_24h = count_mailbox_attempts_in_window(
            db, workspace_id=ctx.workspace.id, sender_email=integ.email_address, user_id=ctx.user.id, window=timedelta(hours=24),
        )
        used_1h, _ = count_mailbox_attempts_in_window(
            db, workspace_id=ctx.workspace.id, sender_email=integ.email_address, window=timedelta(hours=1),
        )
        in_cooldown = rate_limiter.is_locked(f"smtp_quota_cd:{integ.email_address.strip().lower()}")
        out.append({
            "email_address": integ.email_address,
            "provider": integ.provider,
            "used_24h": used_24h,
            "cap_24h": cap_24h,
            "bounced_24h": bounced_24h,
            "used_1h": used_1h,
            "cap_1h": SAFE_HOURLY_SEND_CAP,
            "cap_1m": SAFE_PER_MINUTE_SEND_CAP,
            "in_quota_cooldown": in_cooldown,
        })
    return out


@router.post("/replies/sync")
def sync_workspace_replies(
    auto: bool = Query(default=False),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    integrations = db.execute(
        select(EmailIntegration).where(
            EmailIntegration.workspace_id == ctx.workspace.id,
            EmailIntegration.status == "connected",
            EmailIntegration.deleted_at.is_(None),
        )
    ).scalars().all()
    total_new = 0
    total_bounces = 0
    skipped_cooldown = 0
    errors: list[str] = []
    for integ in integrations:
        slot_token = ""
        if integ.provider == "smtp" and not is_offline_test_host(integ.smtp_host):
            ok, slot_token = acquire_imap_sync_slot(integ.email_address, manual=not auto)
            if not ok:
                skipped_cooldown += 1
                continue
        try:
            total_bounces += sync_bounces_for_integration(db, integ)
            total_new += sync_replies_for_integration(db, integ, skip_bounce_scan=True)
            integ.last_error = None
            db.commit()
        except EmailProviderError as exc:
            db.rollback()
            err_msg = f"{integ.email_address}: {str(exc)}"
            errors.append(err_msg)
            row = db.get(EmailIntegration, integ.id)
            if row:
                row.last_error = str(exc)[:400]
                db.commit()
        finally:
            if slot_token:
                release_imap_sync_slot(integ.email_address, slot_token)
    return {
        "synced_integrations": len(integrations) - skipped_cooldown,
        "skipped_cooldown": skipped_cooldown,
        "new_replies": total_new,
        "new_bounces": total_bounces,
        "errors": errors,
    }


@router.post("/replies", status_code=status.HTTP_201_CREATED)
def record_reply(payload: ReplyRecordRequest, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    sent = db.execute(select(SentEmail).where(SentEmail.id == payload.sent_email_id, SentEmail.workspace_id == ctx.workspace.id)).scalar_one_or_none()
    if not sent:
        raise HTTPException(status_code=404, detail="Sent email not found.")
    reply = record_reply_and_suppress_followups(
        db, workspace_id=ctx.workspace.id, sent_email=sent,
        sender_email=payload.sender_email, subject=payload.subject, body_snippet=payload.body_snippet,
        provider_message_id=f"manual-{uuid.uuid4().hex}", sentiment=payload.sentiment, is_opt_out=payload.is_opt_out,
    )
    db.commit()
    return {"id": reply.id, "sentiment": reply.sentiment, "is_opt_out": reply.is_opt_out, "received_at": reply.received_at}


@router.get("/followups")
def list_followups(campaign_id: str | None = Query(default=None), ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    q = select(Followup).where(Followup.workspace_id == ctx.workspace.id)
    if campaign_id:
        q = q.where(Followup.campaign_id == campaign_id)
    return [
        {
            "id": f.id, "campaign_id": f.campaign_id, "sent_email_id": f.sent_email_id,
            "step_number": f.step_number, "subject": f.subject, "body": f.body,
            "scheduled_for": f.scheduled_for, "status": f.status, "sent_at": f.sent_at, "cancel_reason": f.cancel_reason,
        }
        for f in db.execute(q.order_by(Followup.scheduled_for.asc())).scalars().all()
    ]


@router.patch("/followups/{followup_id}")
def update_followup(followup_id: str, payload: FollowupUpdateRequest, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    fu = db.execute(select(Followup).where(Followup.id == followup_id, Followup.workspace_id == ctx.workspace.id)).scalar_one_or_none()
    if not fu:
        raise HTTPException(status_code=404, detail="Follow-up not found.")
    if fu.status != "scheduled":
        raise HTTPException(status_code=400, detail="Only scheduled follow-ups can be edited.")
    if payload.subject is not None:
        fu.subject = payload.subject.strip()
    if payload.body is not None:
        fu.body = payload.body.strip()
    if payload.scheduled_for is not None:
        fu.scheduled_for = payload.scheduled_for
    db.commit()
    return {"id": fu.id, "subject": fu.subject, "body": fu.body, "scheduled_for": fu.scheduled_for, "status": fu.status}


@router.post("/followups/{followup_id}/cancel")
def cancel_followup(followup_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    fu = db.execute(select(Followup).where(Followup.id == followup_id, Followup.workspace_id == ctx.workspace.id)).scalar_one_or_none()
    if not fu:
        raise HTTPException(status_code=404, detail="Follow-up not found.")
    fu.status, fu.cancel_reason = "cancelled_user", "Cancelled by user"
    db.commit()
    return {"id": fu.id, "status": fu.status}


@router.get("/suppression")
def list_suppression(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    rows = db.execute(select(SuppressionEntry).where(SuppressionEntry.workspace_id == ctx.workspace.id).order_by(SuppressionEntry.created_at.desc())).scalars().all()
    return [{"id": r.id, "email": r.email, "reason": r.reason, "source": r.source, "created_at": r.created_at} for r in rows]


@router.post("/suppression", status_code=status.HTTP_201_CREATED)
def add_suppression(payload: SuppressionCreateRequest, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    existing = db.execute(select(SuppressionEntry).where(SuppressionEntry.workspace_id == ctx.workspace.id, func.lower(SuppressionEntry.email) == email)).scalar_one_or_none()
    if existing:
        return {"id": existing.id, "email": existing.email, "reason": existing.reason}
    entry = SuppressionEntry(workspace_id=ctx.workspace.id, email=email, reason=payload.reason, source="manual")
    db.add(entry)
    db.commit()
    return {"id": entry.id, "email": entry.email, "reason": entry.reason}


@router.delete("/suppression/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_suppression(entry_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    entry = db.execute(select(SuppressionEntry).where(SuppressionEntry.id == entry_id, SuppressionEntry.workspace_id == ctx.workspace.id)).scalar_one_or_none()
    if not entry:
        raise HTTPException(status_code=404, detail="Suppression entry not found.")
    db.delete(entry)
    db.commit()
    return None
