from __future__ import annotations

import json
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.draft import EmailDraft
from app.schemas.ai import EmailAuditOutputSchema, GeneratedEmailSchema
from app.services.agents.deterministic_validator import (
    compute_email_content_hash,
    count_words,
    run_deterministic_email_checks,
)
from app.services.gemini_service import gemini_service
from app.services.settings_service import get_active_writing_policy

__all__ = [
    "audit_generated_email",
    "compute_email_content_hash",
    "count_words",
    "run_deterministic_email_checks",
]


def audit_generated_email(
    db: Session,
    *,
    draft: GeneratedEmailSchema,
    candidate_profile: dict,
    company_name: str,
    company_research: dict,
    verified_evidence: list[dict],
    decision_maker: dict,
    workspace_id: str,
    user_id: str,
    campaign_id: str,
    exclude_draft_id: str | None = None,
) -> tuple[bool, EmailAuditOutputSchema, dict[str, Any]]:
    """Agent 6: Hybrid Deterministic + LLM Quality Auditor."""
    policy = get_active_writing_policy(db)

    hash_query = select(EmailDraft.content_hash).where(
        EmailDraft.workspace_id == workspace_id,
        EmailDraft.deleted_at.is_(None),
    )
    if exclude_draft_id:
        hash_query = hash_query.where(EmailDraft.id != exclude_draft_id)
    existing_hashes = set(db.execute(hash_query).scalars().all())

    verified_urls = {
        str(ev.get("source_url", ""))
        for ev in verified_evidence
        if ev.get("verification_status") == "verified" and ev.get("source_url")
    }
    det = run_deterministic_email_checks(
        subject=draft.subject,
        body=draft.body,
        personalization_evidence=[e.model_dump() for e in draft.personalization_evidence],
        candidate_experience_references=draft.candidate_experience_references,
        verified_company_urls=verified_urls,
        contact_email_status=str(decision_maker.get("email_verification_status", "unknown")),
        existing_content_hashes=existing_hashes,
        policy=policy,
    )

    system_instruction = (
        "You are an independent, strict Email Quality Auditor.\n"
        "Verify: (1) company identity accuracy, (2) founder/contact identity accuracy, "
        "(3) every company-specific statement is backed by verified_evidence, "
        "(4) every candidate company/skill/project/experience claim exists in CandidateProfile, "
        "(5) natural, warm, non-monotonous 3-part structure with zero em dashes and zero AI cold-email clichés:\n"
        "  - Opening speaks directly to the recipient about verified company work (reject third-person press-release openings like \"<Company>'s work on X caught my attention\" / \"addresses a critical need\");\n"
        "  - Middle gives a clean, high-level overview of real companies/teams the candidate has worked at + what they built AND clearly mentions what role/opportunity they are looking for (reject overly niche low-level plumbing dumps or forced random micro-stats);\n"
        "  - Closing asks politely and naturally (not abruptly) for a brief chat/meet.\n"
        "Reject (approved=false) with clear suggested_changes if there is ANY unsupported factual claim, missing mention of what the candidate is looking for, monotonous hyper-niche jargon dump, or abrupt/robotic phrasing."
    )
    user_prompt = (
        f"Draft Subject: {draft.subject}\n"
        f"Draft Body:\n{draft.body}\n\n"
        f"Recipient: {json.dumps(decision_maker)}\n"
        f"Company: {company_name}\n"
        f"Verified Company Evidence:\n{json.dumps(verified_evidence[:12], indent=2)}\n\n"
        f"Candidate Profile:\n{json.dumps(candidate_profile, indent=2)[:5000]}\n\n"
        f"Deterministic Pre-Check Result:\n{json.dumps(det, indent=2)}"
    )

    llm_audit, _ = gemini_service.generate_structured(
        db,
        agent_name="email_quality_auditor",
        operation_type="audit",
        system_instruction=system_instruction,
        user_prompt=user_prompt,
        response_schema=EmailAuditOutputSchema,
        workspace_id=workspace_id,
        user_id=user_id,
        campaign_id=campaign_id,
        temperature=0.0,
    )

    thresholds_met = (
        llm_audit.accuracy_score >= float(policy.get("min_accuracy_score", 75.0))
        and llm_audit.personalization_score >= float(policy.get("min_personalization_score", 70.0))
        and llm_audit.style_score >= float(policy.get("min_style_score", 75.0))
    )
    final_approved = (
        det["passed"]
        and llm_audit.approved
        and len(llm_audit.unsupported_claims) == 0
        and len(llm_audit.policy_violations) == 0
        and thresholds_met
    )

    combined = {
        "deterministic": det,
        "llm_audit": llm_audit.model_dump(),
        "thresholds_met": thresholds_met,
        "final_approved": final_approved,
    }
    return final_approved, llm_audit, combined
