from __future__ import annotations

from datetime import datetime, timedelta, timezone
from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.logging import get_logger
from app.core.rate_limit import rate_limiter
from app.models.auth import User
from app.models.campaign import Campaign
from app.models.draft import EmailDraft
from app.models.email_integration import EmailIntegration
from app.models.job import BackgroundJob
from app.services.campaign_engine import execute_campaign_pipeline
from app.services.followup_service import execute_manual_bulk_followup_job, process_due_followups_batch
from app.services.reply_service import sync_replies_for_integration
from app.services.sending_service import SendingGuardError, send_approved_draft
from app.workers.celery_app import celery_app

logger = get_logger(__name__)


@celery_app.task(bind=True, max_retries=2, default_retry_delay=30)
def run_campaign_pipeline_task(self, campaign_id: str, job_id: str | None = None) -> dict:
    db = SessionLocal()
    try:
        if job_id:
            job = db.get(BackgroundJob, job_id)
            if job:
                job.celery_task_id = self.request.id
                db.commit()
        return execute_campaign_pipeline(db, campaign_id=campaign_id, job_id=job_id)
    finally:
        db.close()


@celery_app.task(bind=True, max_retries=2, default_retry_delay=60)
def send_approved_draft_task(self, draft_id: str, user_id: str) -> dict:
    db = SessionLocal()
    try:
        draft = db.get(EmailDraft, draft_id)
        user = db.get(User, user_id)
        if not draft or not user:
            return {"status": "not_found"}
        sent = send_approved_draft(db, draft=draft, actor_user=user)
        db.commit()
        return {"status": "sent", "sent_email_id": sent.id, "provider_message_id": sent.provider_message_id}
    except SendingGuardError as exc:
        db.commit()
        return {"status": "blocked", "reason": str(exc)}
    finally:
        db.close()


@celery_app.task
def process_due_followups_task() -> dict:
    db = SessionLocal()
    try:
        summary = process_due_followups_batch(db)
        db.commit()
        return summary
    finally:
        db.close()


@celery_app.task(bind=True, max_retries=1, default_retry_delay=30)
def run_manual_bulk_followups_task(self, workspace_id: str, user_id: str, job_id: str, sent_email_ids: list[str]) -> dict:
    db = SessionLocal()
    try:
        job = db.get(BackgroundJob, job_id)
        if job:
            job.celery_task_id = self.request.id
            db.commit()
        return execute_manual_bulk_followup_job(
            db, workspace_id=workspace_id, user_id=user_id, job_id=job_id, sent_email_ids=sent_email_ids,
        )
    finally:
        db.close()


@celery_app.task
def poll_all_replies_task() -> dict:
    db = SessionLocal()
    total_new = 0
    try:
        integrations = db.execute(
            select(EmailIntegration).where(
                EmailIntegration.status == "connected",
                EmailIntegration.deleted_at.is_(None),
            )
        ).scalars().all()
        for integ in integrations:
            try:
                total_new += sync_replies_for_integration(db, integ)
                db.commit()
            except Exception as exc:
                db.rollback()
                logger.warning("Reply sync failed for integration", extra={"extra_data": {"integration_id": integ.id, "error": str(exc)[:200]}})
        return {"new_replies": total_new}
    finally:
        db.close()


@celery_app.task
def recover_stalled_jobs_task(stale_minutes: int = 30) -> dict:
    """Recovers interrupted background jobs stuck in running state beyond threshold."""
    db = SessionLocal()
    recovered = 0
    try:
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=stale_minutes)
        stalled = db.execute(
            select(BackgroundJob).where(
                BackgroundJob.status == "running",
                BackgroundJob.updated_at <= cutoff,
            )
        ).scalars().all()
        for job in stalled:
            camp = db.get(Campaign, job.campaign_id) if job.campaign_id else None
            if camp and camp.status in ("PAUSED", "CANCELLED", "AWAITING_APPROVAL", "COMPLETED"):
                job.status = "cancelled"
                job.progress_message = f"Stopped recovery because campaign is {camp.status}"
                job.finished_at = datetime.now(timezone.utc)
                continue
            if job.campaign_id and rate_limiter.is_locked(f"campaign_run:{job.campaign_id}"):
                continue
            if job.attempts < job.max_attempts and job.campaign_id:
                job.status = "queued"
                job.progress_message = "Auto-recovered stalled job and re-queued"
                db.flush()
                try:
                    run_campaign_pipeline_task.delay(job.campaign_id, job.id)
                except Exception:
                    pass
                recovered += 1
            else:
                job.status = "failed"
                job.error_message = "Job exceeded max recovery attempts after interruption"
                job.finished_at = datetime.now(timezone.utc)
        db.commit()
        return {"recovered": recovered}
    finally:
        db.close()
