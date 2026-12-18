from __future__ import annotations

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.schemas.campaign import CampaignConfigSchema, InterpretCampaignResponse
from app.services.gemini_service import gemini_service


class _InterpreterPayload(BaseModel):
    suggested_name: str = Field(default="Targeted Outreach Campaign")
    config: CampaignConfigSchema
    needs_clarification: bool = False
    clarification_questions: list[str] = Field(default_factory=list)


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
        "(daily_outreach_limit=20, email_tone='professional', email_length='concise', target_contacts=['Founder','CTO'] if unspecified).\n"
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
