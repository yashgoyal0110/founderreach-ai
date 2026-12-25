from __future__ import annotations

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context
from app.core.config import get_settings
from app.core.database import get_db
from app.models.campaign import Campaign, CampaignConfigModel
from app.models.contact import Contact, ContactEvidence
from app.models.delivery import EmailReply, SentEmail
from app.models.draft import EmailDraft
from app.models.email_integration import EmailIntegration
from app.models.job import BackgroundJob
from app.models.research import Company
from app.models.resume import CandidateProfile, CandidateProfileVersion, Resume
from app.schemas.campaign import (
    BackgroundJobResponse, CampaignConfigSchema, CampaignCreateRequest,
    CampaignResponse, CampaignUpdateRequest, InterpretCampaignRequest, InterpretCampaignResponse,
    RefinePromptRequest, RefinePromptResponse,
)
from app.services.agents.campaign_interpreter import interpret_campaign_prompt, refine_campaign_prompt
from app.services.agents.deterministic_validator import compute_email_content_hash, count_words
from app.services.agents.email_formatter import normalize_email_layout, replace_resume_link_in_body
from app.services.audit_service import record_audit_log
from app.services.email_enrichment import enrich_contact_email, scrape_public_emails_from_site
from app.services.gemini_service import GeminiNotConfiguredError, GeminiServiceError
from app.services.settings_service import get_research_runtime_config
from app.workers.tasks import run_campaign_pipeline_task

router = APIRouter(prefix="/campaigns", tags=["campaigns"])
ACTIVE_RUN_STATUSES = ("DISCOVERY", "RESEARCH", "CONTACT_IDENTIFICATION", "MATCHING", "EMAIL_GENERATION", "QUALITY_CHECK", "SENDING")


def _campaign_stats(db: Session, ws_id: str, cid: str) -> dict:
    return {
        "companies": int(db.execute(select(func.count(Company.id)).where(Company.workspace_id == ws_id, Company.campaign_id == cid, Company.deleted_at.is_(None))).scalar() or 0),
        "contacts": int(db.execute(select(func.count(Contact.id)).where(Contact.workspace_id == ws_id, Contact.campaign_id == cid, Contact.deleted_at.is_(None))).scalar() or 0),
        "drafts": int(db.execute(select(func.count(EmailDraft.id)).where(EmailDraft.workspace_id == ws_id, EmailDraft.campaign_id == cid, EmailDraft.deleted_at.is_(None))).scalar() or 0),
        "approved": int(db.execute(select(func.count(EmailDraft.id)).where(EmailDraft.workspace_id == ws_id, EmailDraft.campaign_id == cid, EmailDraft.status.in_(["APPROVED", "SENT"]))).scalar() or 0),
        "sent": int(db.execute(select(func.count(SentEmail.id)).where(SentEmail.workspace_id == ws_id, SentEmail.campaign_id == cid, SentEmail.delivery_status == "sent")).scalar() or 0),
        "replies": int(db.execute(select(func.count(EmailReply.id)).where(EmailReply.workspace_id == ws_id, EmailReply.campaign_id == cid)).scalar() or 0),
    }


def _to_campaign_resp(db: Session, c: Campaign) -> CampaignResponse:
    cfg = CampaignConfigSchema(
        target_roles=c.config.target_roles, industries=c.config.industries, technologies=c.config.technologies,
        geographies=c.config.geographies, company_stages=c.config.company_stages, target_contacts=c.config.target_contacts,
        employment_types=c.config.employment_types, remote_preference=c.config.remote_preference,
        experience_level=c.config.experience_level, daily_outreach_limit=c.config.daily_outreach_limit,
        email_tone=c.config.email_tone, email_length=c.config.email_length,
        custom_instructions=c.config.custom_instructions, exclusion_criteria=c.config.exclusion_criteria,
        clarification_questions=c.config.clarification_questions,
    ) if c.config else None
    return CampaignResponse(
        id=c.id, name=c.name, natural_language_prompt=c.natural_language_prompt,
        resume_id=c.resume_id, candidate_profile_version_id=c.candidate_profile_version_id,
        email_integration_id=c.email_integration_id, status=c.status, progress_percent=c.progress_percent,
        auto_send_authorized=c.auto_send_authorized, followups_enabled=c.followups_enabled,
        followup_delay_days=c.followup_delay_days, max_followups=c.max_followups,
        daily_limit=c.daily_limit, target_company_count=c.target_company_count,
        include_resume_link=c.include_resume_link, resume_link_url=c.resume_link_url,
        resume_link_params=c.resume_link_params,
        error_message=c.error_message, started_at=c.started_at, completed_at=c.completed_at,
        created_at=c.created_at, updated_at=c.updated_at, config=cfg, stats=_campaign_stats(db, c.workspace_id, c.id),
    )


def _enqueue_campaign(db: Session, campaign: Campaign, job_type: str = "campaign_pipeline") -> BackgroundJob:
    active = db.execute(select(func.count(Campaign.id)).where(Campaign.workspace_id == campaign.workspace_id, Campaign.status.in_(ACTIVE_RUN_STATUSES), Campaign.id != campaign.id)).scalar() or 0
    if int(active) >= get_settings().MAX_CONCURRENT_CAMPAIGNS_PER_USER:
        raise HTTPException(status_code=429, detail="Concurrent campaign limit reached.")
    # Mark any prior queued/running jobs for this same campaign as cancelled so two workers never race
    prior = db.execute(
        select(BackgroundJob).where(
            BackgroundJob.campaign_id == campaign.id,
            BackgroundJob.status.in_(["queued", "running"]),
        )
    ).scalars().all()
    now = datetime.now(timezone.utc)
    for pj in prior:
        pj.status = "cancelled"
        pj.progress_message = "Superseded by newer campaign run"
        pj.finished_at = now
    job = BackgroundJob(workspace_id=campaign.workspace_id, campaign_id=campaign.id, job_type=job_type, stage="DISCOVERY", status="queued", progress_message="Queued for background execution")
    db.add(job)
    db.flush()
    try:
        res = run_campaign_pipeline_task.delay(campaign.id, job.id)
        job.celery_task_id = res.id
    except Exception:
        job.progress_message = "Queued (waiting for Celery worker)"
    return job


@router.post("/interpret", response_model=InterpretCampaignResponse)
def interpret_prompt(payload: InterpretCampaignRequest, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    try:
        result = interpret_campaign_prompt(db, prompt=payload.prompt, workspace_id=ctx.workspace.id, user_id=ctx.user.id)
        db.commit()
        return result
    except GeminiNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except GeminiServiceError as exc:
        db.commit()
        raise HTTPException(status_code=502, detail=str(exc))


@router.post("/refine-prompt", response_model=RefinePromptResponse)
def refine_prompt_endpoint(payload: RefinePromptRequest, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    profile_data = None
    resume = None
    if payload.resume_id:
        resume = db.execute(select(Resume).where(Resume.id == payload.resume_id, Resume.workspace_id == ctx.workspace.id, Resume.deleted_at.is_(None))).scalar_one_or_none()
    if resume is None:
        resume = db.execute(select(Resume).where(Resume.workspace_id == ctx.workspace.id, Resume.deleted_at.is_(None)).order_by(Resume.is_active.desc(), Resume.version_number.desc())).scalars().first()
    if resume:
        prof = db.execute(select(CandidateProfile).where(CandidateProfile.resume_id == resume.id)).scalar_one_or_none()
        if prof:
            profile_data = prof.profile_data
    try:
        res = refine_campaign_prompt(db, prompt=payload.prompt, candidate_profile=profile_data, workspace_id=ctx.workspace.id, user_id=ctx.user.id)
        db.commit()
        return res
    except GeminiNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except GeminiServiceError as exc:
        db.commit()
        raise HTTPException(status_code=502, detail=str(exc))


@router.get("/limits")
def get_campaign_limits(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    research_cfg = get_research_runtime_config(db)
    return {
        "max_companies_per_campaign": research_cfg["max_companies_per_campaign"],
        "daily_search_quota": research_cfg["daily_search_quota"],
    }


@router.post("", response_model=CampaignResponse, status_code=status.HTTP_201_CREATED)
def create_campaign(payload: CampaignCreateRequest, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    max_companies = get_research_runtime_config(db)["max_companies_per_campaign"]
    if payload.target_company_count > max_companies:
        raise HTTPException(
            status_code=400,
            detail=f"target_company_count ({payload.target_company_count}) exceeds configured limit of {max_companies} companies per campaign. A Super Admin can increase this in Admin Console -> Models & Policy.",
        )
    if payload.resume_id:
        resume = db.execute(select(Resume).where(Resume.id == payload.resume_id, Resume.workspace_id == ctx.workspace.id, Resume.deleted_at.is_(None))).scalar_one_or_none()
        if not resume:
            raise HTTPException(status_code=404, detail="Selected resume not found.")
    else:
        resume = db.execute(select(Resume).where(Resume.workspace_id == ctx.workspace.id, Resume.deleted_at.is_(None)).order_by(Resume.is_active.desc(), Resume.version_number.desc())).scalars().first()

    prof_ver_id = None
    if resume:
        prof = db.execute(select(CandidateProfile).where(CandidateProfile.resume_id == resume.id)).scalar_one_or_none()
        if prof:
            lv = db.execute(select(CandidateProfileVersion).where(CandidateProfileVersion.candidate_profile_id == prof.id).order_by(CandidateProfileVersion.version_number.desc())).scalars().first()
            prof_ver_id = lv.id if lv else None

    if payload.email_integration_id:
        if not db.execute(select(EmailIntegration.id).where(EmailIntegration.id == payload.email_integration_id, EmailIntegration.workspace_id == ctx.workspace.id, EmailIntegration.deleted_at.is_(None))).scalar_one_or_none():
            raise HTTPException(status_code=404, detail="Selected email integration not found.")

    resume_url = (payload.resume_link_url or "").strip() or None
    if payload.include_resume_link:
        if not resume_url or not resume_url.startswith(("http://", "https://")):
            raise HTTPException(status_code=400, detail="Enter a valid http(s) resume URL when 'Include resume link' is enabled.")

    c = Campaign(
        workspace_id=ctx.workspace.id, user_id=ctx.user.id, name=payload.name.strip(),
        natural_language_prompt=payload.natural_language_prompt.strip(),
        resume_id=resume.id if resume else None, candidate_profile_version_id=prof_ver_id,
        email_integration_id=payload.email_integration_id, status="PENDING",
        auto_send_authorized=payload.auto_send_authorized, followups_enabled=payload.followups_enabled,
        followup_delay_days=payload.followup_delay_days, max_followups=payload.max_followups,
        daily_limit=payload.daily_limit, target_company_count=payload.target_company_count,
        include_resume_link=payload.include_resume_link, resume_link_url=resume_url,
        resume_link_params=(payload.resume_link_params or "").strip() or None,
    )
    db.add(c)
    db.flush()
    cfg = payload.config
    db.add(CampaignConfigModel(
        workspace_id=ctx.workspace.id, campaign_id=c.id,
        target_roles=cfg.target_roles, industries=cfg.industries, technologies=cfg.technologies,
        geographies=cfg.geographies, company_stages=cfg.company_stages, target_contacts=cfg.target_contacts,
        employment_types=cfg.employment_types, remote_preference=cfg.remote_preference,
        experience_level=cfg.experience_level, daily_outreach_limit=cfg.daily_outreach_limit,
        email_tone=cfg.email_tone, email_length=cfg.email_length,
        custom_instructions=cfg.custom_instructions, exclusion_criteria=cfg.exclusion_criteria,
        clarification_questions=cfg.clarification_questions,
    ))
    db.flush()
    if payload.launch_immediately:
        _enqueue_campaign(db, c)
    record_audit_log(db, action="campaign.create", resource_type="campaign", resource_id=c.id, workspace_id=ctx.workspace.id, actor_user_id=ctx.user.id)
    db.commit()
    db.refresh(c)
    return _to_campaign_resp(db, c)


@router.get("", response_model=list[CampaignResponse])
def list_campaigns(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    rows = db.execute(select(Campaign).where(Campaign.workspace_id == ctx.workspace.id, Campaign.deleted_at.is_(None)).order_by(Campaign.created_at.desc())).scalars().all()
    return [_to_campaign_resp(db, c) for c in rows]


@router.get("/{campaign_id}", response_model=CampaignResponse)
def get_campaign(campaign_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    c = db.execute(select(Campaign).where(Campaign.id == campaign_id, Campaign.workspace_id == ctx.workspace.id, Campaign.deleted_at.is_(None))).scalar_one_or_none()
    if not c:
        raise HTTPException(status_code=404, detail="Campaign not found.")
    return _to_campaign_resp(db, c)


@router.patch("/{campaign_id}", response_model=CampaignResponse)
def update_campaign(campaign_id: str, payload: CampaignUpdateRequest, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    c = db.execute(select(Campaign).where(Campaign.id == campaign_id, Campaign.workspace_id == ctx.workspace.id, Campaign.deleted_at.is_(None))).scalar_one_or_none()
    if not c:
        raise HTTPException(status_code=404, detail="Campaign not found.")
    if payload.target_company_count is not None:
        max_companies = get_research_runtime_config(db)["max_companies_per_campaign"]
        if payload.target_company_count > max_companies:
            raise HTTPException(
                status_code=400,
                detail=f"target_company_count ({payload.target_company_count}) exceeds configured limit of {max_companies} companies per campaign.",
            )
    for field in ("name", "natural_language_prompt", "email_integration_id", "auto_send_authorized", "followups_enabled", "followup_delay_days", "max_followups", "daily_limit", "target_company_count", "include_resume_link", "resume_link_url", "resume_link_params"):
        val = getattr(payload, field)
        if val is not None:
            if field in ("resume_link_url", "resume_link_params") and isinstance(val, str):
                val = val.strip() or None
            setattr(c, field, val)
    if payload.config and c.config:
        for k, v in payload.config.model_dump().items():
            setattr(c.config, k, v)
    if payload.apply_resume_link_to_unsent and c.include_resume_link and c.resume_link_url:
        unsent = db.execute(
            select(EmailDraft).where(
                EmailDraft.campaign_id == c.id,
                EmailDraft.workspace_id == ctx.workspace.id,
                EmailDraft.deleted_at.is_(None),
                EmailDraft.status.in_(["AWAITING_APPROVAL", "MANUAL_REVIEW", "APPROVED"]),
            )
        ).scalars().all()
        for d in unsent:
            new_body = replace_resume_link_in_body(d.body, c.resume_link_url, extra_params=c.resume_link_params)
            if new_body != d.body:
                d.body = new_body
                d.word_count = count_words(new_body)
                d.content_hash = compute_email_content_hash(d.subject, new_body)
    db.commit()
    return _to_campaign_resp(db, c)


@router.post("/{campaign_id}/launch", response_model=CampaignResponse)
def launch_campaign(campaign_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    c = db.execute(select(Campaign).where(Campaign.id == campaign_id, Campaign.workspace_id == ctx.workspace.id, Campaign.deleted_at.is_(None))).scalar_one_or_none()
    if not c:
        raise HTTPException(status_code=404, detail="Campaign not found.")
    if not c.candidate_profile_version_id:
        raise HTTPException(status_code=400, detail="Upload and select a resume before launching a campaign.")
    c.status, c.error_message = "DISCOVERY", None
    _enqueue_campaign(db, c)
    db.commit()
    return _to_campaign_resp(db, c)


@router.post("/{campaign_id}/pause", response_model=CampaignResponse)
def pause_campaign(campaign_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    c = db.execute(select(Campaign).where(Campaign.id == campaign_id, Campaign.workspace_id == ctx.workspace.id, Campaign.deleted_at.is_(None))).scalar_one_or_none()
    if not c:
        raise HTTPException(status_code=404, detail="Campaign not found.")
    c.previous_status, c.status = c.status, "PAUSED"
    db.commit()
    return _to_campaign_resp(db, c)


@router.post("/{campaign_id}/resume", response_model=CampaignResponse)
def resume_campaign(campaign_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    c = db.execute(select(Campaign).where(Campaign.id == campaign_id, Campaign.workspace_id == ctx.workspace.id, Campaign.deleted_at.is_(None))).scalar_one_or_none()
    if not c:
        raise HTTPException(status_code=404, detail="Campaign not found.")
    c.status = c.previous_status or "DISCOVERY"
    _enqueue_campaign(db, c, job_type="campaign_resume")
    db.commit()
    return _to_campaign_resp(db, c)


@router.post("/{campaign_id}/cancel", response_model=CampaignResponse)
def cancel_campaign(campaign_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    c = db.execute(select(Campaign).where(Campaign.id == campaign_id, Campaign.workspace_id == ctx.workspace.id, Campaign.deleted_at.is_(None))).scalar_one_or_none()
    if not c:
        raise HTTPException(status_code=404, detail="Campaign not found.")
    c.status, c.completed_at = "CANCELLED", datetime.now(timezone.utc)
    db.commit()
    return _to_campaign_resp(db, c)


@router.get("/{campaign_id}/jobs", response_model=list[BackgroundJobResponse])
def list_campaign_jobs(campaign_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    rows = db.execute(select(BackgroundJob).where(BackgroundJob.workspace_id == ctx.workspace.id, BackgroundJob.campaign_id == campaign_id).order_by(BackgroundJob.created_at.desc()).limit(25)).scalars().all()
    return [
        BackgroundJobResponse(
            id=j.id, campaign_id=j.campaign_id, job_type=j.job_type, stage=j.stage, status=j.status,
            attempts=j.attempts, max_attempts=j.max_attempts, progress_message=j.progress_message,
            logs=j.logs or [], error_message=j.error_message, started_at=j.started_at, finished_at=j.finished_at, created_at=j.created_at,
        ) for j in rows
    ]


@router.post("/{campaign_id}/enrich-and-format")
def enrich_campaign_contacts_and_reformat_drafts(
    campaign_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    c = db.execute(select(Campaign).where(Campaign.id == campaign_id, Campaign.workspace_id == ctx.workspace.id, Campaign.deleted_at.is_(None))).scalar_one_or_none()
    if not c:
        raise HTTPException(status_code=404, detail="Campaign not found.")

    companies = db.execute(select(Company).where(Company.campaign_id == c.id, Company.workspace_id == ctx.workspace.id, Company.deleted_at.is_(None))).scalars().all()
    emails_found = 0
    for comp in companies:
        contacts = db.execute(select(Contact).where(Contact.company_id == comp.id, Contact.workspace_id == ctx.workspace.id, Contact.deleted_at.is_(None))).scalars().all()
        missing = [ct for ct in contacts if not ct.email]
        if not missing:
            continue
        site_emails = scrape_public_emails_from_site(comp.website)
        for ct in missing:
            res = enrich_contact_email(
                db, full_name=ct.full_name, role_title=ct.role_title,
                company_name=comp.name, company_website=comp.website,
                site_emails=site_emails, workspace_id=ctx.workspace.id,
                user_id=ctx.user.id, campaign_id=c.id,
            )
            if res["email"]:
                ct.email = res["email"]
                ct.email_verification_status = res["status"]
                if res["source_url"]:
                    db.add(ContactEvidence(
                        workspace_id=ctx.workspace.id, contact_id=ct.id,
                        source_url=res["source_url"][:1024], source_title=res["source_title"][:500],
                        extracted_claim=res["claim"], verification_status=res["status"],
                    ))
                emails_found += 1
        db.commit()

    pv = db.get(CandidateProfileVersion, c.candidate_profile_version_id) if c.candidate_profile_version_id else None
    cand_name = (pv.profile_data or {}).get("name", "") if pv else ctx.user.full_name
    drafts = db.execute(select(EmailDraft).where(EmailDraft.campaign_id == c.id, EmailDraft.workspace_id == ctx.workspace.id, EmailDraft.deleted_at.is_(None))).scalars().all()
    reformatted = 0
    for d in drafts:
        if d.status == "SENT":
            continue
        ct = db.get(Contact, d.contact_id)
        new_body = normalize_email_layout(d.body, recipient_name=ct.full_name if ct else "", candidate_name=cand_name)
        if new_body != d.body:
            d.body = new_body
            d.word_count = count_words(new_body)
            d.content_hash = compute_email_content_hash(d.subject, new_body)
            reformatted += 1
    db.commit()
    return {"emails_found": emails_found, "drafts_reformatted": reformatted}
