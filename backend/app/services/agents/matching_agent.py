from __future__ import annotations

import json
from sqlalchemy.orm import Session

from app.schemas.ai import CandidateMatchOutputSchema
from app.services.gemini_service import gemini_service


def evaluate_candidate_match(
    db: Session,
    *,
    candidate_profile: dict,
    company_name: str,
    company_research: dict,
    campaign_config: dict,
    workspace_id: str,
    user_id: str,
    campaign_id: str,
) -> CandidateMatchOutputSchema:
    """Agent 4: Evidence-backed candidate-to-company matching."""
    system_instruction = (
        "You are the Candidate Matching Agent. Compare CandidateProfile strictly against verified CompanyResearch.\n"
        "RULES:\n"
        "1. Base fit_score (0-100) strictly on explicit evidence: technical skill overlap, relevant projects, "
        "experience relevance, industry fit, seniority alignment, role suitability, and geography/remote compatibility.\n"
        "2. Every item in matching_skills, relevant_projects, and experience_evidence MUST exist in CandidateProfile.\n"
        "3. Clearly list concrete gaps where requirements or company stack exceed or differ from CandidateProfile.\n"
        "4. Never fabricate candidate skills or experience."
    )
    user_prompt = (
        f"Company: {company_name}\n"
        f"CompanyResearch:\n{json.dumps(company_research, indent=2)[:6000]}\n\n"
        f"CandidateProfile:\n{json.dumps(candidate_profile, indent=2)[:6000]}\n\n"
        f"CampaignConfig:\n{json.dumps(campaign_config, indent=2)[:2000]}"
    )

    result, _ = gemini_service.generate_structured(
        db,
        agent_name="candidate_matching_agent",
        operation_type="matching",
        system_instruction=system_instruction,
        user_prompt=user_prompt,
        response_schema=CandidateMatchOutputSchema,
        workspace_id=workspace_id,
        user_id=user_id,
        campaign_id=campaign_id,
        temperature=0.1,
    )
    return result
