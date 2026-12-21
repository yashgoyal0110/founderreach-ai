from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import campaign_id_ctx, get_logger
from app.models.campaign import Campaign, CampaignConfigModel
from app.models.job import BackgroundJob
from app.models.research import Company, CompanyEvidence, CompanyResearch
from app.models.resume import CandidateProfileVersion
from app.services.agents.discovery_agent import discover_companies
from app.services.agents.research_agent import research_company
from app.services.campaign_stages import (
    append_job_log,
    is_campaign_stopped,
    run_contact_and_match_stages,
    run_draft_and_audit_stages,
)
from app.services.web_research import normalize_domain

logger = get_logger(__name__)


def serialize_campaign_config(cfg: CampaignConfigModel | None) -> dict:
    if cfg is None:
        return {}
    return {
        "target_roles": cfg.target_roles, "industries": cfg.industries, "technologies": cfg.technologies,
        "geographies": cfg.geographies, "company_stages": cfg.company_stages, "target_contacts": cfg.target_contacts,
        "employment_types": cfg.employment_types, "remote_preference": cfg.remote_preference,
        "experience_level": cfg.experience_level, "daily_outreach_limit": cfg.daily_outreach_limit,
        "email_tone": cfg.email_tone, "email_length": cfg.email_length,
        "custom_instructions": cfg.custom_instructions, "exclusion_criteria": cfg.exclusion_criteria,
    }


def _discover_and_research(db: Session, campaign: Campaign, job: BackgroundJob | None, profile: dict, cfg: dict) -> list[Company] | None:
    if is_campaign_stopped(db, campaign):
        return None
    campaign.status, campaign.progress_percent = "DISCOVERY", 10
    append_job_log(db, job, "DISCOVERY", "Discovering matching startups via Gemini Search grounding")
    db.commit()

    existing = db.execute(select(Company).where(Company.campaign_id == campaign.id, Company.deleted_at.is_(None))).scalars().all()
    domains = {c.normalized_domain for c in existing}
    needed = max(0, campaign.target_company_count - len(existing))
    if needed > 0:
        discovered, _ = discover_companies(
            db, campaign_config=cfg, candidate_profile=profile, target_count=needed,
            workspace_id=campaign.workspace_id, user_id=campaign.user_id, campaign_id=campaign.id, existing_domains=domains,
        )
        for item in discovered:
            dom = normalize_domain(item.website)
            if not dom or dom in domains:
                continue
            domains.add(dom)
            db.add(Company(
                workspace_id=campaign.workspace_id, user_id=campaign.user_id, campaign_id=campaign.id,
                name=item.name[:255], website=item.website[:512], normalized_domain=dom[:255],
                industry=item.industry[:200], stage=item.stage[:100] or "unknown",
                location=item.location[:200], description=item.description,
                discovery_source_url=item.discovery_source_url[:1024] if item.discovery_source_url else None,
                research_status="discovered",
            ))
        db.commit()

    companies = db.execute(select(Company).where(Company.campaign_id == campaign.id, Company.deleted_at.is_(None))).scalars().all()
    append_job_log(db, job, "DISCOVERY", f"Total companies in campaign: {len(companies)}")
    if is_campaign_stopped(db, campaign):
        return None
    campaign.status, campaign.progress_percent = "RESEARCH", 30
    append_job_log(db, job, "RESEARCH", "Researching companies and recording source URL evidence")
    db.commit()

    total_companies = max(1, len(companies))
    for idx, comp in enumerate(companies, start=1):
        if is_campaign_stopped(db, campaign):
            return None
        if comp.research_status == "researched":
            continue
        append_job_log(db, job, "RESEARCH", f"Researching company {idx}/{total_companies}: {comp.name}")
        db.commit()
        res, _ = research_company(
            db, company_name=comp.name, company_website=comp.website, campaign_config=cfg,
            workspace_id=campaign.workspace_id, user_id=campaign.user_id, campaign_id=campaign.id,
        )
        cr = db.execute(select(CompanyResearch).where(CompanyResearch.company_id == comp.id)).scalar_one_or_none() or CompanyResearch(workspace_id=campaign.workspace_id, company_id=comp.id)
        db.add(cr)
        cr.summary, cr.products, cr.technical_direction = res.summary, res.products, res.technical_direction
        cr.founding_team, cr.recent_developments = res.founding_team, res.recent_developments
        cr.careers_url, cr.hiring_signals, cr.engineering_challenges = res.careers_url or None, res.hiring_signals, res.engineering_challenges
        cr.verified_facts = [f.model_dump() for f in res.verified_facts]
        cr.unverified_claims = [f.model_dump() for f in res.unverified_claims]
        cr.unknown_fields = res.unknown_fields
        for ev in res.verified_facts + res.unverified_claims:
            if ev.source_url:
                db.add(CompanyEvidence(
                    workspace_id=campaign.workspace_id, company_id=comp.id,
                    source_url=ev.source_url[:1024], source_title=ev.source_title[:500],
                    extracted_claim=ev.extracted_claim, category=ev.category[:64], verification_status=ev.verification_status[:32],
                ))
        comp.research_status = "researched"
        if res.summary and not comp.description:
            comp.description = res.summary
        campaign.progress_percent = min(48, 30 + int((idx / total_companies) * 18))
        db.commit()
    return companies


def execute_campaign_pipeline(db: Session, campaign_id: str, job_id: str | None = None) -> dict:
    token = campaign_id_ctx.set(campaign_id)
    job = db.get(BackgroundJob, job_id) if job_id else None
    campaign = db.get(Campaign, campaign_id)
    if campaign is None:
        campaign_id_ctx.reset(token)
        return {"status": "not_found"}
    try:
        if job:
            job.status, job.started_at, job.attempts = "running", job.started_at or datetime.now(timezone.utc), job.attempts + 1
        campaign.started_at, campaign.error_message = campaign.started_at or datetime.now(timezone.utc), None
        db.commit()
        pv = db.get(CandidateProfileVersion, campaign.candidate_profile_version_id) if campaign.candidate_profile_version_id else None
        if pv is None:
            raise RuntimeError("Campaign has no locked candidate profile version. Upload a resume first.")
        profile, cfg = pv.profile_data or {}, serialize_campaign_config(campaign.config)
        companies = _discover_and_research(db, campaign, job, profile, cfg)
        if companies is None or not run_contact_and_match_stages(db, campaign, job, companies, profile, cfg):
            return {"status": campaign.status}
        return run_draft_and_audit_stages(db, campaign, job, companies, profile, cfg)
    except Exception as exc:
        logger.exception("Campaign pipeline error")
        db.rollback()
        if (c := db.get(Campaign, campaign_id)) and c.status not in ("PAUSED", "CANCELLED"):
            c.status, c.error_message = "FAILED", str(exc)[:1000]
        if job_id and (j := db.get(BackgroundJob, job_id)):
            j.status, j.error_message, j.finished_at = "failed", str(exc)[:1000], datetime.now(timezone.utc)
        db.commit()
        return {"status": "FAILED", "error": str(exc)}
    finally:
        campaign_id_ctx.reset(token)
