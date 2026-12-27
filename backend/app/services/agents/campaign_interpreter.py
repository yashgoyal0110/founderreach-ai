from __future__ import annotations

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.schemas.campaign import CampaignConfigSchema, InterpretCampaignResponse, RefinePromptResponse
from app.services.gemini_service import gemini_service


class _InterpreterPayload(BaseModel):
    suggested_name: str = Field(default="Targeted Outreach Campaign")
    config: CampaignConfigSchema
    needs_clarification: bool = False
    clarification_questions: list[str] = Field(default_factory=list)


class _RefinePromptPayload(BaseModel):
    refined_prompt: str
    improvements: list[str] = Field(default_factory=list)


def interpret_campaign_prompt(
    db: Session,
    *,
    prompt: str,
    workspace_id: str,
    user_id: str,
) -> InterpretCampaignResponse:
    system_instruction = (
        "You convert a user's natural-language outreach campaign instruction into a validated CampaignConfig.\n"
        "RULES:\n"
        "1. Extract target_roles, industries, technologies, geographies, company_stages, target_contacts, "
        "employment_types, remote_preference, experience_level, daily_outreach_limit, email_tone, email_length, "
        "custom_instructions, and exclusion_criteria strictly from what the user requested.\n"
        "2. Do NOT silently invent preferences the user did not mention. Use empty lists or sensible defaults "
        "(daily_outreach_limit=20, email_tone='professional', email_length='concise', "
        "target_contacts=['CTO','CEO','Founder','VP Engineering','Head of Engineering','Head of AI','Engineering Manager','Founding Engineer','Hiring Manager','Talent Acquisition'] if unspecified).\n"
        "3. Set needs_clarification=true ONLY if a missing detail materially prevents executing discovery (e.g., prompt is completely vague with no industry, role, or target).\n"
        "4. Generate a concise, clear suggested_name for the campaign."
    )
    payload, _ = gemini_service.generate_structured(
        db,
        agent_name="campaign_interpreter",
        operation_type="interpret",
        system_instruction=system_instruction,
        user_prompt=f"User campaign instruction:\n{prompt}",
        response_schema=_InterpreterPayload,
        workspace_id=workspace_id,
        user_id=user_id,
        temperature=0.1,
    )
    return InterpretCampaignResponse(
        original_prompt=prompt,
        suggested_name=payload.suggested_name[:240],
        config=payload.config,
        needs_clarification=payload.needs_clarification,
        clarification_questions=payload.clarification_questions,
    )


def refine_campaign_prompt(
    db: Session,
    *,
    prompt: str,
    candidate_profile: dict | None,
    workspace_id: str,
    user_id: str,
) -> RefinePromptResponse:
    """Refines a user's rough outreach instruction into a crisp, unambiguous prompt without inventing preferences."""
    system_instruction = (
        "You refine a user's rough startup outreach campaign prompt into a clear, specific, well-structured instruction.\n"
        "STRICT RULES:\n"
        "1. Preserve EVERY preference the user stated (roles, industries, technologies, geographies, stages, remote/relocation, decision-makers).\n"
        "2. Fix typos, vague phrasing, and structure it cleanly into 2-4 crisp sentences.\n"
        "3. NEVER invent random industries, random companies, random locations, or skills not present in the user's prompt or CandidateProfile.\n"
        "4. Keep the tone practical and direct, not hype or marketing fluff.\n"
        "5. Return 2-3 short, concrete notes in improvements explaining what you tightened."
    )
    profile_hint = ""
    if candidate_profile:
        skills = (candidate_profile.get("explicit_skills") or candidate_profile.get("skills") or [])[:12]
        if skills:
            profile_hint = f"\nCandidate explicit skills (reference ONLY if relevant to the user's prompt): {', '.join(skills)}"

    payload, _ = gemini_service.generate_structured(
        db,
        agent_name="campaign_prompt_refiner",
        operation_type="refine",
        system_instruction=system_instruction,
        user_prompt=f"User's rough prompt:\n{prompt.strip()}{profile_hint}",
        response_schema=_RefinePromptPayload,
        workspace_id=workspace_id,
        user_id=user_id,
        temperature=0.2,
    )
    return RefinePromptResponse(
        original_prompt=prompt,
        refined_prompt=payload.refined_prompt.strip(),
        improvements=payload.improvements[:5],
    )
