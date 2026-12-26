from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.auth import User
from app.models.campaign import Campaign
from app.models.contact import CandidateMatch, Contact, ContactEvidence
from app.models.draft import EmailDraft
from app.models.job import BackgroundJob
from app.models.research import Company, CompanyResearch
from app.services.agents.contact_agent import identify_decision_makers
from app.services.agents.matching_agent import evaluate_candidate_match
from app.services.contact_ranking import is_role_inbox, rank_contacts_for_outreach
from app.services.draft_pipeline import generate_and_audit_draft_for_contact
from app.services.sending_service import SendingGuardError, send_approved_draft

MIN_DRAFT_FIT_SCORE = 45.0


def append_job_log(db: Session, job: BackgroundJob | None, stage: str, message: str) -> None:
    if job is None:
        return
    now = datetime.now(timezone.utc)
    logs = list(job.logs or [])
    logs.append({"ts": now.isoformat(), "stage": stage, "message": message})
    job.logs = logs[-200:]
    job.stage = stage
    job.progress_message = message[:500]
    job.updated_at = now
    db.flush()


def is_campaign_stopped(db: Session, campaign: Campaign, job: BackgroundJob | None = None) -> bool:
    db.refresh(campaign)
    if campaign.status in ("PAUSED", "CANCELLED"):
        return True
    if job is not None:
        db.refresh(job)
        if job.status == "cancelled":
            return True
    return False


def process_company_contacts(
    db: Session, campaign: Campaign, comp: Company, config_dict: dict,
) -> int:
    existing_rows = db.execute(select(Contact).where(Contact.company_id == comp.id, Contact.deleted_at.is_(None))).scalars().all()
    if existing_rows:
        return len(existing_rows)
    cr = db.execute(select(CompanyResearch).where(CompanyResearch.company_id == comp.id)).scalar_one_or_none()
    contacts_out, _ = identify_decision_makers(
        db, company_name=comp.name, company_website=comp.website,
        company_research_summary=cr.summary if cr else comp.description,
        target_contacts=config_dict.get("target_contacts", []),
        workspace_id=campaign.workspace_id, user_id=campaign.user_id, campaign_id=campaign.id,
    )
    seen_names: set[str] = {
        c.full_name.strip().lower()
        for c in db.execute(select(Contact).where(Contact.company_id == comp.id, Contact.deleted_at.is_(None))).scalars().all()
    }
    created = 0
    for dm in contacts_out.contacts:
        norm_name = dm.full_name.strip().lower()
        if not norm_name or norm_name in seen_names:
            continue
        seen_names.add(norm_name)
        c = Contact(
            workspace_id=campaign.workspace_id, user_id=campaign.user_id,
            campaign_id=campaign.id, company_id=comp.id,
            full_name=dm.full_name[:200], role_title=dm.role_title[:200],
            linkedin_url=dm.linkedin_url[:1024] or None, public_profile_url=dm.public_profile_url[:1024] or None,
            email=dm.email.strip().lower()[:320] if dm.email else None,
            email_verification_status=dm.email_verification_status[:32],
            identity_verification_status=dm.identity_verification_status[:32],
        )
        db.add(c)
        db.flush()
        created += 1
        for ev in dm.evidence:
            db.add(ContactEvidence(
                workspace_id=campaign.workspace_id, contact_id=c.id,
                source_url=ev.source_url[:1024], source_title=ev.source_title[:500],
                extracted_claim=ev.extracted_claim, verification_status=ev.verification_status[:32],
            ))
    db.commit()
    return created


def process_company_match(
    db: Session, campaign: Campaign, comp: Company, candidate_profile: dict, config_dict: dict,
) -> float:
    existing = db.execute(
        select(CandidateMatch).where(CandidateMatch.campaign_id == campaign.id, CandidateMatch.company_id == comp.id)
    ).scalar_one_or_none()
    if existing is not None:
        return float(existing.fit_score)
    cr = db.execute(select(CompanyResearch).where(CompanyResearch.company_id == comp.id)).scalar_one_or_none()
    rd = {"summary": cr.summary, "products": cr.products, "technical_direction": cr.technical_direction, "hiring_signals": cr.hiring_signals, "engineering_challenges": cr.engineering_challenges} if cr else {"summary": comp.description}
    m = evaluate_candidate_match(
        db, candidate_profile=candidate_profile, company_name=comp.name, company_research=rd,
        campaign_config=config_dict, workspace_id=campaign.workspace_id, user_id=campaign.user_id, campaign_id=campaign.id,
    )
    db.add(CandidateMatch(
        workspace_id=campaign.workspace_id, campaign_id=campaign.id, company_id=comp.id,
        candidate_profile_version_id=campaign.candidate_profile_version_id,
        fit_score=m.fit_score, matching_skills=m.matching_skills, relevant_projects=m.relevant_projects,
        experience_evidence=m.experience_evidence, potential_contributions=m.potential_contributions,
        gaps=m.gaps, reasoning=m.reasoning,
    ))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
    return float(m.fit_score)


def process_company_draft(
    db: Session, campaign: Campaign, job: BackgroundJob | None,
    comp: Company, candidate_profile: dict, config_dict: dict,
) -> bool:
    # Enforce strictly at most ONE active email draft per company per campaign
    if db.execute(
        select(EmailDraft.id).where(
            EmailDraft.campaign_id == campaign.id,
            EmailDraft.company_id == comp.id,
            EmailDraft.deleted_at.is_(None),
        )
    ).first():
        return False
    contacts = db.execute(select(Contact).where(Contact.company_id == comp.id, Contact.deleted_at.is_(None))).scalars().all()
    if not contacts:
        return False
    ranked = rank_contacts_for_outreach(list(contacts), comp.website)
    primary = ranked[0]
    try:
        draft = generate_and_audit_draft_for_contact(
            db, campaign=campaign, company=comp, contact=primary,
            candidate_profile=candidate_profile, campaign_config=config_dict,
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        return False

    if (
        campaign.auto_send_authorized
        and draft.audit_passed
        and primary.email
        and primary.email_verification_status == "verified"
        and not is_role_inbox(primary.email)
    ):
        actor = db.get(User, campaign.user_id)
        if actor:
            try:
                send_approved_draft(db, draft=draft, actor_user=actor, allow_campaign_auto_send=True)
                db.commit()
            except SendingGuardError as exc:
                append_job_log(db, job, "SENDING", f"Auto-send skipped for {comp.name}: {str(exc)[:180]}")
                db.commit()
    return True


def run_contact_and_match_stages(
    db: Session, campaign: Campaign, job: BackgroundJob | None,
    companies: list[Company], candidate_profile: dict, config_dict: dict,
) -> bool:
    if is_campaign_stopped(db, campaign):
        return False
    campaign.status, campaign.progress_percent = "CONTACT_IDENTIFICATION", 50
    append_job_log(db, job, "CONTACT_IDENTIFICATION", "Identifying verifiable decision-makers")
    db.commit()

    total_companies = max(1, len(companies))
    for idx, comp in enumerate(companies, start=1):
        if is_campaign_stopped(db, campaign):
            return False
        if db.execute(select(Contact.id).where(Contact.company_id == comp.id, Contact.deleted_at.is_(None))).first():
            continue
        append_job_log(db, job, "CONTACT_IDENTIFICATION", f"Finding decision-makers {idx}/{total_companies}: {comp.name}")
        db.commit()
        cr = db.execute(select(CompanyResearch).where(CompanyResearch.company_id == comp.id)).scalar_one_or_none()
        contacts_out, _ = identify_decision_makers(
            db, company_name=comp.name, company_website=comp.website,
            company_research_summary=cr.summary if cr else comp.description,
            target_contacts=config_dict.get("target_contacts", []),
            workspace_id=campaign.workspace_id, user_id=campaign.user_id, campaign_id=campaign.id,
        )
        for dm in contacts_out.contacts:
            c = Contact(
                workspace_id=campaign.workspace_id, user_id=campaign.user_id,
                campaign_id=campaign.id, company_id=comp.id,
                full_name=dm.full_name[:200], role_title=dm.role_title[:200],
                linkedin_url=dm.linkedin_url[:1024] or None, public_profile_url=dm.public_profile_url[:1024] or None,
                email=dm.email.strip().lower()[:320] if dm.email else None,
                email_verification_status=dm.email_verification_status[:32],
                identity_verification_status=dm.identity_verification_status[:32],
            )
            db.add(c)
            db.flush()
            for ev in dm.evidence:
                db.add(ContactEvidence(
                    workspace_id=campaign.workspace_id, contact_id=c.id,
                    source_url=ev.source_url[:1024], source_title=ev.source_title[:500],
                    extracted_claim=ev.extracted_claim, verification_status=ev.verification_status[:32],
                ))
        campaign.progress_percent = min(66, 50 + int((idx / total_companies) * 16))
        db.commit()

    if is_campaign_stopped(db, campaign):
        return False
    campaign.status, campaign.progress_percent = "MATCHING", 68
    append_job_log(db, job, "MATCHING", "Scoring candidate fit against verified company research")
    db.commit()

    for idx, comp in enumerate(companies, start=1):
        if is_campaign_stopped(db, campaign):
            return False
        if db.execute(select(CandidateMatch.id).where(CandidateMatch.campaign_id == campaign.id, CandidateMatch.company_id == comp.id)).first():
            continue
        append_job_log(db, job, "MATCHING", f"Scoring candidate fit {idx}/{total_companies}: {comp.name}")
        db.commit()
        cr = db.execute(select(CompanyResearch).where(CompanyResearch.company_id == comp.id)).scalar_one_or_none()
        rd = {"summary": cr.summary, "products": cr.products, "technical_direction": cr.technical_direction, "hiring_signals": cr.hiring_signals, "engineering_challenges": cr.engineering_challenges} if cr else {"summary": comp.description}
        m = evaluate_candidate_match(
            db, candidate_profile=candidate_profile, company_name=comp.name, company_research=rd,
            campaign_config=config_dict, workspace_id=campaign.workspace_id, user_id=campaign.user_id, campaign_id=campaign.id,
        )
        db.add(CandidateMatch(
            workspace_id=campaign.workspace_id, campaign_id=campaign.id, company_id=comp.id,
            candidate_profile_version_id=campaign.candidate_profile_version_id,
            fit_score=m.fit_score, matching_skills=m.matching_skills, relevant_projects=m.relevant_projects,
            experience_evidence=m.experience_evidence, potential_contributions=m.potential_contributions,
            gaps=m.gaps, reasoning=m.reasoning,
        ))
        campaign.progress_percent = min(80, 68 + int((idx / total_companies) * 12))
        db.commit()
    return True


def run_draft_and_audit_stages(
    db: Session, campaign: Campaign, job: BackgroundJob | None,
    companies: list[Company], candidate_profile: dict, config_dict: dict,
) -> dict:
    if is_campaign_stopped(db, campaign):
        return {"status": campaign.status}
    campaign.status, campaign.progress_percent = "EMAIL_GENERATION", 82
    append_job_log(db, job, "EMAIL_GENERATION", "Generating and auditing personalized outreach drafts")
    db.commit()

    drafts_created = 0
    for comp in companies:
        if is_campaign_stopped(db, campaign):
            return {"status": campaign.status}
        contacts = db.execute(select(Contact).where(Contact.company_id == comp.id, Contact.deleted_at.is_(None))).scalars().all()
        if not contacts:
            continue
        primary = rank_contacts_for_outreach(list(contacts), comp.website)[0]
        if db.execute(select(EmailDraft.id).where(EmailDraft.campaign_id == campaign.id, EmailDraft.contact_id == primary.id, EmailDraft.deleted_at.is_(None))).first():
            continue
        campaign.status = "QUALITY_CHECK"
        db.flush()
        draft = generate_and_audit_draft_for_contact(
            db, campaign=campaign, company=comp, contact=primary,
            candidate_profile=candidate_profile, campaign_config=config_dict,
        )
        drafts_created += 1
        db.commit()

        if (
            campaign.auto_send_authorized
            and draft.audit_passed
            and primary.email
            and primary.email_verification_status == "verified"
            and not is_role_inbox(primary.email)
        ):
            actor = db.get(User, campaign.user_id)
            if actor:
                try:
                    campaign.status = "SENDING"
                    db.flush()
                    send_approved_draft(db, draft=draft, actor_user=actor, allow_campaign_auto_send=True)
                    db.commit()
                except SendingGuardError as exc:
                    append_job_log(db, job, "SENDING", f"Auto-send skipped for {comp.name}: {str(exc)[:180]}")
                    db.commit()

    campaign.status, campaign.progress_percent = "AWAITING_APPROVAL", 100
    campaign.completed_at = datetime.now(timezone.utc)
    append_job_log(db, job, "AWAITING_APPROVAL", f"Pipeline complete. {drafts_created} drafts ready for review.")
    if job:
        job.status, job.finished_at = "completed", datetime.now(timezone.utc)
    db.commit()
    return {"status": campaign.status, "drafts_created": drafts_created}
