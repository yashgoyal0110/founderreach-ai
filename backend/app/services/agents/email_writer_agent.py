from __future__ import annotations

import json
from sqlalchemy.orm import Session

from app.schemas.ai import GeneratedEmailSchema
from app.services.agents.email_formatter import assemble_formatted_email, sanitize_scheduling_phrases
from app.services.gemini_service import gemini_service
from app.services.settings_service import get_active_writing_policy


def generate_personalized_email(
    db: Session,
    *,
    candidate_profile: dict,
    company_name: str,
    company_research: dict,
    verified_evidence: list[dict],
    decision_maker: dict,
    match_result: dict,
    campaign_config: dict,
    workspace_id: str,
    user_id: str,
    campaign_id: str,
    regeneration_feedback: list[str] | None = None,
    resume_link_url: str | None = None,
    resume_link_params: str | None = None,
) -> GeneratedEmailSchema:
    """Agent 5: Generates a natural, evidence-backed outreach email obeying all global writing rules."""
    policy = get_active_writing_policy(db)
    forbidden = policy.get("forbidden_phrases", [])
    min_w = int(policy.get("min_word_count", 70))
    max_w = int(policy.get("max_word_count", 130))

    system_instruction = (
        f"{policy['system_prompt']}\n\n"
        "STRICT GLOBAL WRITING POLICY:\n"
        f"- Word count of email body MUST be between {min_w} and {max_w} words (aim for ~80-115 crisp, readable words).\n"
        "- NEVER use em dashes (—) or double hyphens (--).\n"
        f"- NEVER use any of these banned phrases: {', '.join(forbidden)}.\n"
        "- No fake compliments, no flattery, no exaggerated enthusiasm, no corporate buzzwords, no stiff cover-letter language.\n"
        "- Ground the opening in ONE specific verified detail from verified_evidence and cite its source_url in personalization_evidence.\n"
        "- Ground candidate references strictly in CandidateProfile experience, projects, or explicit skills, listing them in candidate_experience_references.\n"
        "- Never invent familiarity, company announcements, or candidate achievements.\n"
        "- For scheduling or asking for a call, NEVER say 'next week'. Always say 'this week' or 'as per your availability'.\n\n"
        "HOW TO MAKE EACH PARAGRAPH SOUND HUMAN & NON-MONOTONOUS (CRITICAL):\n"
        "- Paragraph 1 (Opening — 1 to 2 short sentences, direct & conversational):\n"
        "  * DO NOT open with a third-person statement about their company (BAD: \"NeuralSat's work on X caught my attention. Building Y presents distinct requirements.\" / BAD: \"Vera Money's approach to X addresses a critical need.\"). Founders already know what their company does!\n"
        "  * DO speak directly in first/second person ('I' / 'you') and connect naturally to WHY you are reaching out tied to one specific thing they build or ship (e.g., \"Saw you're building live match-feed commentary at ValkaAI and wanted to reach out about backend engineering.\" or \"I've been looking into how Overstand Labs ships software onsite right after PE closes, and wanted to reach out about joining on the engineering side.\"). Vary your sentence opening naturally.\n"
        "- Paragraph 2 (Relevant Builder Proof — 2 short, punchy sentences, NOT a resume laundry list):\n"
        "  * DO NOT start with \"My background is in...\", \"I am a software engineer focusing on...\", or \"As a backend engineer...\".\n"
        "  * DO NOT copy-paste dense resume bullet jargon or list every technology on the resume.\n"
        "  * Pick ONLY the 1 (or at most 2) concrete systems/projects from CandidateProfile that most directly connect to THIS company's actual product, and describe what you built in plain, active, engineer-to-engineer language plus how you could plug in and help their team (without saying stiff filler like \"I would welcome the opportunity to support...\").\n"
        "- Paragraph 3 (Closing CTA — 1 short, low-friction sentence):\n"
        "  * Keep it simple and natural (e.g., \"Open to a quick 10-minute chat this week or as per your availability?\" or \"Happy to send over code samples or hop on a quick call this week or as per your availability.\").\n\n"
        "REQUIRED JSON OUTPUT FIELDS:\n"
        "- salutation: clean greeting line (e.g. 'Hi Maya,').\n"
        "- body_paragraphs: list of the 3 concise paragraphs above.\n"
        "- closing: simple sign-off (e.g. 'Best,') and signature: candidate's full name from CandidateProfile.\n"
        "- body: full email with sections separated by blank lines (\\n\\n) and a newline between closing and signature.\n"
        "- subject: short, natural, lowercase-friendly founder subject line (3 to 7 words, no hype)."
    )

    feedback_block = ""
    if regeneration_feedback:
        feedback_block = (
            "\n\nPREVIOUS DRAFT WAS REJECTED BY QUALITY AUDITOR. FIX ALL ISSUES BELOW:\n"
            + "\n".join(f"- {fb}" for fb in regeneration_feedback)
        )

    user_prompt = (
        f"Company: {company_name}\n"
        f"Recipient Decision-Maker: {json.dumps(decision_maker)}\n"
        f"Verified Company Evidence (use ONLY facts from here):\n{json.dumps(verified_evidence[:10], indent=2)}\n\n"
        f"Company Research Summary:\n{json.dumps({'summary': company_research.get('summary', ''), 'products': company_research.get('products', []), 'technical_direction': company_research.get('technical_direction', ''), 'engineering_challenges': company_research.get('engineering_challenges', [])})}\n\n"
        f"Candidate Match Evidence:\n{json.dumps(match_result, indent=2)}\n\n"
        f"Candidate Profile (use ONLY facts from here):\n{json.dumps(candidate_profile, indent=2)[:5000]}\n\n"
        f"Campaign Preferences:\n{json.dumps({'target_roles': campaign_config.get('target_roles', []), 'employment_types': campaign_config.get('employment_types', []), 'email_tone': campaign_config.get('email_tone', 'professional'), 'email_length': campaign_config.get('email_length', 'concise'), 'custom_instructions': campaign_config.get('custom_instructions', [])})}"
        f"{feedback_block}"
    )

    result, _ = gemini_service.generate_structured(
        db,
        agent_name="email_writing_agent",
        operation_type="generation",
        system_instruction=system_instruction,
        user_prompt=user_prompt,
        response_schema=GeneratedEmailSchema,
        workspace_id=workspace_id,
        user_id=user_id,
        campaign_id=campaign_id,
        temperature=0.5,
    )
    result.suggested_cta = sanitize_scheduling_phrases(result.suggested_cta)
    result.body = assemble_formatted_email(
        salutation=result.salutation,
        body_paragraphs=result.body_paragraphs,
        closing=result.closing,
        signature=result.signature,
        fallback_body=result.body,
        recipient_name=str(decision_maker.get("full_name", "")),
        candidate_name=str(candidate_profile.get("name", "")),
        resume_link_url=resume_link_url,
        resume_link_params=resume_link_params,
    )
    return result
