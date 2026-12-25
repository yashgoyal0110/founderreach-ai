from __future__ import annotations

from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.logging import campaign_id_ctx, get_logger
from app.core.rate_limit import rate_limiter
from app.models.campaign import Campaign, CampaignConfigModel
from app.models.job import BackgroundJob
from app.models.research import Company, CompanyEvidence, CompanyResearch
from app.models.resume import CandidateProfileVersion
from app.services.agents.discovery_agent import discover_companies
from app.services.agents.research_agent import research_company
from app.services.campaign_stages import (
    MIN_DRAFT_FIT_SCORE,
    append_job_log,
    is_campaign_stopped,
    process_company_contacts,
    process_company_draft,
    process_company_match,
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


def _discover_companies_stage(db: Session, campaign: Campaign, job: BackgroundJob | None, profile: dict, cfg: dict) -> list[Company] | None:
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
    db.commit()
    return companies


def _research_single_company(db: Session, campaign: Campaign, comp: Company, cfg: dict) -> None:
    if comp.research_status == "researched":
        return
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
    try:
        db.commit()
    except IntegrityError:
        db.rollback()


def execute_campaign_pipeline(db: Session, campaign_id: str, job_id: str | None = None) -> dict:
    import secrets

    token = campaign_id_ctx.set(campaign_id)
    lock_key = f"campaign_run:{campaign_id}"
    lock_token = f"{job_id or 'inline'}:{secrets.token_hex(8)}"
    acquired_lock = False
    job = db.get(BackgroundJob, job_id) if job_id else None
    campaign = db.get(Campaign, campaign_id)
    if campaign is None:
        campaign_id_ctx.reset(token)
        return {"status": "not_found"}
    try:
        # Never execute a stale/cancelled/completed job re-delivered from Redis
        if job and job.status in ("cancelled", "completed"):
            return {"status": f"skipped_{job.status}"}
        # Distributed lock guarantees strictly ONE worker runs a campaign even if the same job_id is re-delivered
        acquired_lock = rate_limiter.acquire_lock(lock_key, lock_token, ttl_seconds=180)
        if not acquired_lock:
            logger.info("Skipping duplicate concurrent execution for locked campaign", extra={"extra_data": {"campaign_id": campaign_id, "job_id": job_id}})
            return {"status": "skipped_locked"}
        # Also guard against another active job row in DB
        active_cutoff = datetime.now(timezone.utc) - timedelta(minutes=10)
        other_running = db.execute(
            select(BackgroundJob.id).where(
                BackgroundJob.campaign_id == campaign_id,
                BackgroundJob.status == "running",
                BackgroundJob.updated_at >= active_cutoff,
                BackgroundJob.id != (job.id if job else ""),
            )
        ).first()
        if other_running:
            if job:
                job.status = "cancelled"
                job.progress_message = "Skipped duplicate concurrent worker run"
                job.finished_at = datetime.now(timezone.utc)
                db.commit()
            return {"status": "skipped_duplicate_worker"}

        if job:
            job.status, job.started_at, job.attempts = "running", job.started_at or datetime.now(timezone.utc), job.attempts + 1
        campaign.started_at, campaign.error_message = campaign.started_at or datetime.now(timezone.utc), None
        db.commit()
        pv = db.get(CandidateProfileVersion, campaign.candidate_profile_version_id) if campaign.candidate_profile_version_id else None
        if pv is None:
            raise RuntimeError("Campaign has no locked candidate profile version. Upload a resume first.")
        profile, cfg = pv.profile_data or {}, serialize_campaign_config(campaign.config)
        companies = _discover_companies_stage(db, campaign, job, profile, cfg)
        if companies is None:
            return {"status": campaign.status}

        # Stream each company end-to-end (Research -> Contacts -> Match -> Draft) so contacts & drafts
        # appear immediately instead of waiting for all N companies to finish researching first.
        total_companies = max(1, len(companies))
        drafts_created = 0
        companies.sort(key=lambda c: 0 if c.research_status == "researched" else 1)

        for idx, comp in enumerate(companies, start=1):
            rate_limiter.refresh_lock(lock_key, lock_token, ttl_seconds=180)
            if is_campaign_stopped(db, campaign, job):
                return {"status": campaign.status}
            try:
                if comp.research_status != "researched":
                    campaign.status = "RESEARCH"
                    append_job_log(db, job, "RESEARCH", f"[{idx}/{total_companies}] Researching {comp.name}")
                    db.commit()
                    _research_single_company(db, campaign, comp, cfg)

                if is_campaign_stopped(db, campaign, job):
                    return {"status": campaign.status}
                campaign.status = "MATCHING"
                fit_score = process_company_match(db, campaign, comp, profile, cfg)
                if fit_score < MIN_DRAFT_FIT_SCORE:
                    append_job_log(
                        db, job, "MATCHING",
                        f"[{idx}/{total_companies}] Skipped contacts & draft for {comp.name} (fit {fit_score:.0f}/100 below {MIN_DRAFT_FIT_SCORE:.0f} threshold)",
                    )
                    campaign.progress_percent = min(98, 15 + int((idx / total_companies) * 83))
                    db.commit()
                    continue

                if is_campaign_stopped(db, campaign, job):
                    return {"status": campaign.status}
                campaign.status = "CONTACT_IDENTIFICATION"
                append_job_log(db, job, "CONTACT_IDENTIFICATION", f"[{idx}/{total_companies}] Finding contacts for {comp.name}")
                db.commit()
                contact_count = process_company_contacts(db, campaign, comp, cfg)

                if contact_count > 0:
                    if is_campaign_stopped(db, campaign, job):
                        return {"status": campaign.status}
                    campaign.status = "EMAIL_GENERATION"
                    append_job_log(db, job, "EMAIL_GENERATION", f"[{idx}/{total_companies}] Drafting outreach email for {comp.name}")
                    db.commit()
                    if process_company_draft(db, campaign, job, comp, profile, cfg):
                        drafts_created += 1

                campaign.progress_percent = min(98, 15 + int((idx / total_companies) * 83))
                db.commit()
            except Exception as comp_exc:
                logger.warning("Company pipeline step failed; continuing to next company", extra={"extra_data": {"company": comp.name, "error": str(comp_exc)[:250]}})
                db.rollback()
                campaign = db.get(Campaign, campaign_id) or campaign
                job = db.get(BackgroundJob, job_id) if job_id else None
                append_job_log(db, job, campaign.status, f"[{idx}/{total_companies}] Skipped {comp.name}: {str(comp_exc)[:140]}")
                campaign.progress_percent = min(98, 15 + int((idx / total_companies) * 83))
                db.commit()

        campaign.status, campaign.progress_percent = "AWAITING_APPROVAL", 100
        campaign.completed_at = datetime.now(timezone.utc)
        append_job_log(db, job, "AWAITING_APPROVAL", f"Pipeline complete. {drafts_created} new drafts ready for review.")
        if job:
            job.status, job.finished_at = "completed", datetime.now(timezone.utc)
        db.commit()
        return {"status": campaign.status, "drafts_created": drafts_created}
    except Exception as exc:
        logger.exception("Campaign pipeline error")
        db.rollback()
        j = db.get(BackgroundJob, job_id) if job_id else None
        is_superseded = j is not None and j.status == "cancelled"
        if not is_superseded:
            if (c := db.get(Campaign, campaign_id)) and c.status not in ("PAUSED", "CANCELLED"):
                c.status, c.error_message = "FAILED", str(exc)[:1000]
            if j is not None:
                j.status, j.error_message, j.finished_at = "failed", str(exc)[:1000], datetime.now(timezone.utc)
            db.commit()
        return {"status": "FAILED", "error": str(exc)}
    finally:
        if acquired_lock:
            rate_limiter.release_lock(lock_key, lock_token)
        campaign_id_ctx.reset(token)
