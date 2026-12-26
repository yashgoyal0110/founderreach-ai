from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.campaign import Campaign
from app.models.contact import CandidateMatch, Contact
from app.models.draft import EmailDraft
from app.models.research import Company, CompanyEvidence, CompanyResearch
from app.services.agents.deterministic_validator import compute_email_content_hash, count_words
from app.services.agents.email_auditor_agent import audit_generated_email
from app.services.agents.email_formatter import swap_email_salutation
from app.services.agents.email_writer_agent import generate_personalized_email
from app.services.contact_ranking import is_hiring_team_inbox
from app.services.settings_service import get_active_writing_policy


def generate_and_audit_draft_for_contact(
    db: Session,
    *,
    campaign: Campaign,
    company: Company,
    contact: Contact,
    candidate_profile: dict,
    campaign_config: dict,
    existing_draft: EmailDraft | None = None,
) -> EmailDraft:
    """Runs Agent 5 + Agent 6 with bounded retries (max 2-3); routes unresolved drafts to MANUAL_REVIEW."""
    policy = get_active_writing_policy(db)
    max_regens = max(1, min(int(policy.get("max_regeneration_attempts", 2)), 3))

    research = db.execute(select(CompanyResearch).where(CompanyResearch.company_id == company.id)).scalar_one_or_none()
    ev_rows = db.execute(select(CompanyEvidence).where(CompanyEvidence.company_id == company.id)).scalars().all()
    match_row = db.execute(
        select(CandidateMatch).where(CandidateMatch.campaign_id == campaign.id, CandidateMatch.company_id == company.id)
    ).scalar_one_or_none()

    verified_evidence = [
        {"source_url": e.source_url, "source_title": e.source_title, "extracted_claim": e.extracted_claim, "category": e.category, "verification_status": e.verification_status}
        for e in ev_rows if e.verification_status == "verified"
    ]
    research_dict = (
        {"summary": research.summary, "products": research.products, "technical_direction": research.technical_direction, "engineering_challenges": research.engineering_challenges}
        if research else {"summary": company.description}
    )
    match_dict = (
        {"fit_score": match_row.fit_score, "matching_skills": match_row.matching_skills, "relevant_projects": match_row.relevant_projects, "experience_evidence": match_row.experience_evidence, "potential_contributions": match_row.potential_contributions, "gaps": match_row.gaps}
        if match_row else {}
    )
    dm_dict = {
        "full_name": contact.full_name,
        "role_title": contact.role_title,
        "email": contact.email or "",
        "email_verification_status": contact.email_verification_status,
        "identity_verification_status": contact.identity_verification_status,
    }

    feedback: list[str] = []
    final_gen = None
    final_ok = False
    final_audit = None
    final_report: dict = {}
    attempts_used = 0

    for attempt in range(max_regens + 1):
        attempts_used = attempt
        gen = generate_personalized_email(
            db, candidate_profile=candidate_profile, company_name=company.name,
            company_research=research_dict, verified_evidence=verified_evidence,
            decision_maker=dm_dict, match_result=match_dict, campaign_config=campaign_config,
            workspace_id=campaign.workspace_id, user_id=campaign.user_id, campaign_id=campaign.id,
            regeneration_feedback=feedback or None,
            resume_link_url=campaign.resume_link_url if campaign.include_resume_link else None,
            resume_link_params=campaign.resume_link_params if campaign.include_resume_link else None,
            campaign_prompt=campaign.natural_language_prompt or "",
        )
        ok, llm_audit, combined = audit_generated_email(
            db, draft=gen, candidate_profile=candidate_profile, company_name=company.name,
            company_research=research_dict, verified_evidence=verified_evidence, decision_maker=dm_dict,
            workspace_id=campaign.workspace_id, user_id=campaign.user_id, campaign_id=campaign.id,
            exclude_draft_id=existing_draft.id if existing_draft else None,
        )
        final_gen, final_ok, final_audit, final_report = gen, ok, llm_audit, combined
        if ok:
            break
        feedback = (
            combined["deterministic"]["violations"]
            + llm_audit.unsupported_claims
            + llm_audit.policy_violations
            + llm_audit.suggested_changes
        )

    assert final_gen is not None and final_audit is not None
    source_urls = list(dict.fromkeys([e.source_url for e in final_gen.personalization_evidence if e.source_url] + [ev["source_url"] for ev in verified_evidence[:5]]))

    draft = existing_draft or EmailDraft(
        workspace_id=campaign.workspace_id, user_id=campaign.user_id,
        campaign_id=campaign.id, company_id=company.id, contact_id=contact.id,
        candidate_profile_version_id=campaign.candidate_profile_version_id,
    )
    draft.subject = final_gen.subject[:300]
    draft.body = (
        swap_email_salutation(final_gen.body, recipient_name=contact.full_name, company_name=company.name, recipient_email=contact.email)
        if is_hiring_team_inbox(contact.email)
        else final_gen.body
    )
    draft.content_hash = compute_email_content_hash(draft.subject, draft.body)
    draft.word_count = count_words(draft.body)
    draft.suggested_cta = final_gen.suggested_cta[:300]
    draft.personalization_evidence = [e.model_dump() for e in final_gen.personalization_evidence]
    draft.candidate_evidence_refs = list(final_gen.candidate_experience_references)
    draft.source_urls = source_urls
    draft.audit_passed = final_ok
    draft.accuracy_score = final_audit.accuracy_score
    draft.personalization_score = final_audit.personalization_score
    draft.relevance_score = final_audit.relevance_score
    draft.style_score = final_audit.style_score
    draft.audit_report = final_report
    draft.regeneration_count = (existing_draft.regeneration_count + attempts_used + 1) if existing_draft else attempts_used
    draft.status = "AWAITING_APPROVAL" if final_ok else "MANUAL_REVIEW"
    if existing_draft is None:
        db.add(draft)
    db.flush()
    return draft
