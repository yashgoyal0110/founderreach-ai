from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context
from app.core.database import get_db
from app.models.campaign import Campaign
from app.models.contact import Contact
from app.models.delivery import EmailReply, Followup, SentEmail
from app.models.draft import EmailDraft
from app.models.research import Company

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/overview")
def analytics_overview(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ws = ctx.workspace.id
    total_campaigns = int(db.execute(select(func.count(Campaign.id)).where(Campaign.workspace_id == ws, Campaign.deleted_at.is_(None))).scalar() or 0)
    total_companies = int(db.execute(select(func.count(Company.id)).where(Company.workspace_id == ws, Company.deleted_at.is_(None))).scalar() or 0)
    total_leads = int(db.execute(select(func.count(Contact.id)).where(Contact.workspace_id == ws, Contact.deleted_at.is_(None))).scalar() or 0)
    emails_generated = int(db.execute(select(func.count(EmailDraft.id)).where(EmailDraft.workspace_id == ws, EmailDraft.deleted_at.is_(None))).scalar() or 0)
    emails_approved = int(db.execute(select(func.count(EmailDraft.id)).where(EmailDraft.workspace_id == ws, EmailDraft.status.in_(["APPROVED", "SENT"]))).scalar() or 0)
    emails_sent = int(db.execute(select(func.count(SentEmail.id)).where(SentEmail.workspace_id == ws, SentEmail.delivery_status == "sent")).scalar() or 0)
    delivery_failures = int(db.execute(select(func.count(SentEmail.id)).where(SentEmail.workspace_id == ws, SentEmail.delivery_status.in_(["failed", "bounced"]))).scalar() or 0)
    replies_received = int(db.execute(select(func.count(EmailReply.id)).where(EmailReply.workspace_id == ws, EmailReply.sentiment != "auto_reply")).scalar() or 0)
    positive_replies = int(db.execute(select(func.count(EmailReply.id)).where(EmailReply.workspace_id == ws, EmailReply.sentiment == "positive")).scalar() or 0)

    fu_scheduled = int(db.execute(select(func.count(Followup.id)).where(Followup.workspace_id == ws, Followup.status == "scheduled")).scalar() or 0)
    fu_sent = int(db.execute(select(func.count(Followup.id)).where(Followup.workspace_id == ws, Followup.status == "sent")).scalar() or 0)
    fu_cancelled = int(db.execute(select(func.count(Followup.id)).where(Followup.workspace_id == ws, Followup.status.like("cancelled%"))).scalar() or 0)

    campaigns = db.execute(select(Campaign).where(Campaign.workspace_id == ws, Campaign.deleted_at.is_(None)).order_by(Campaign.created_at.desc()).limit(20)).scalars().all()
    comparisons = []
    for c in campaigns:
        c_sent = int(db.execute(select(func.count(SentEmail.id)).where(SentEmail.workspace_id == ws, SentEmail.campaign_id == c.id, SentEmail.delivery_status == "sent")).scalar() or 0)
        c_rep = int(db.execute(select(func.count(EmailReply.id)).where(EmailReply.workspace_id == ws, EmailReply.campaign_id == c.id, EmailReply.sentiment != "auto_reply")).scalar() or 0)
        c_pos = int(db.execute(select(func.count(EmailReply.id)).where(EmailReply.workspace_id == ws, EmailReply.campaign_id == c.id, EmailReply.sentiment == "positive")).scalar() or 0)
        c_comp = int(db.execute(select(func.count(Company.id)).where(Company.workspace_id == ws, Company.campaign_id == c.id, Company.deleted_at.is_(None))).scalar() or 0)
        comparisons.append({
            "campaign_id": c.id, "name": c.name, "status": c.status,
            "companies": c_comp, "sent": c_sent, "replies": c_rep, "positive_replies": c_pos,
            "reply_rate_pct": round((c_rep / c_sent) * 100, 1) if c_sent > 0 else 0.0,
        })

    return {
        "total_campaigns": total_campaigns,
        "total_companies_discovered": total_companies,
        "total_leads_researched": total_leads,
        "emails_generated": emails_generated,
        "emails_approved": emails_approved,
        "emails_sent": emails_sent,
        "delivery_failures": delivery_failures,
        "replies_received": replies_received,
        "positive_replies": positive_replies,
        "reply_rate_pct": round((replies_received / emails_sent) * 100, 1) if emails_sent > 0 else 0.0,
        "positive_reply_rate_pct": round((positive_replies / emails_sent) * 100, 1) if emails_sent > 0 else 0.0,
        "followup_performance": {"scheduled": fu_scheduled, "sent": fu_sent, "cancelled": fu_cancelled},
        "campaign_comparisons": comparisons,
    }
