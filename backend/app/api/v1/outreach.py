from __future__ import annotations

import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context
from app.core.database import get_db
from app.models.delivery import EmailReply, Followup, SentEmail, SuppressionEntry
from app.models.email_integration import EmailIntegration
from app.schemas.ai import FollowupUpdateRequest, ReplyRecordRequest, SuppressionCreateRequest
from app.services.email_providers.base import EmailProviderError
from app.services.reply_service import record_reply_and_suppress_followups, sync_replies_for_integration

router = APIRouter(prefix="/outreach", tags=["outreach"])


@router.get("/sent")
def list_sent_emails(campaign_id: str | None = Query(default=None), ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    q = select(SentEmail).where(SentEmail.workspace_id == ctx.workspace.id)
    if campaign_id:
        q = q.where(SentEmail.campaign_id == campaign_id)
    return [
        {
            "id": s.id, "campaign_id": s.campaign_id, "email_draft_id": s.email_draft_id,
            "sender_email": s.sender_email, "recipient_email": s.recipient_email,
            "subject": s.subject, "body": s.body, "sequence_step": s.sequence_step,
            "provider": s.provider, "provider_message_id": s.provider_message_id,
            "provider_thread_id": s.provider_thread_id, "delivery_status": s.delivery_status,
            "error_message": s.error_message, "sent_at": s.sent_at,
        }
        for s in db.execute(q.order_by(SentEmail.sent_at.desc())).scalars().all()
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


@router.post("/replies/sync")
def sync_workspace_replies(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    integrations = db.execute(
        select(EmailIntegration).where(
            EmailIntegration.workspace_id == ctx.workspace.id,
            EmailIntegration.status == "connected",
            EmailIntegration.deleted_at.is_(None),
        )
    ).scalars().all()
    total_new = 0
    errors: list[str] = []
    for integ in integrations:
        try:
            total_new += sync_replies_for_integration(db, integ)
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
    return {"synced_integrations": len(integrations), "new_replies": total_new, "errors": errors}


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
