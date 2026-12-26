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
    campaign_prompt: str = "",
) -> GeneratedEmailSchema:
    """Agent 5: Generates a natural, evidence-backed outreach email obeying all global writing rules."""
    policy = get_active_writing_policy(db)
    forbidden = policy.get("forbidden_phrases", [])
    min_w = int(policy.get("min_word_count", 70))
    max_w = int(policy.get("max_word_count", 140))

    system_instruction = (
        f"{policy['system_prompt']}\n\n"
        "STRICT GLOBAL WRITING POLICY:\n"
        f"- Word count of email body MUST be between {min_w} and {max_w} words (aim for ~85 to 120 smooth, natural words).\n"
        "- NEVER use em dashes (—) or double hyphens (--).\n"
        f"- NEVER use any of these banned phrases: {', '.join(forbidden)}.\n"
        "- No fake compliments, no flattery, no corporate buzzwords, no stiff cover-letter filler.\n"
        "- Ground the opening in ONE specific verified detail from verified_evidence and cite its source_url in personalization_evidence.\n"
        "- Ground candidate references strictly in CandidateProfile experience, projects, or explicit skills, listing them in candidate_experience_references.\n"
        "- Never invent familiarity, company announcements, companies worked at, or candidate achievements.\n"
        "- For scheduling or asking for a call, NEVER say 'next week'. Always say 'this week' or 'as per your availability'.\n\n"
        "EXACT 3-PARAGRAPH STRUCTURE & TONE (CRITICAL):\n"
        "- Paragraph 1 (Company Hook — 1 to 2 crisp sentences, ~20-35 words):\n"
        "  * Speak directly in first/second person ('I' / 'you' / 'your team') about ONE concrete verified product, system, or focus area their company is building.\n"
        "  * DO NOT write third-person press-release summaries (BAD: \"<Company>'s work on X caught my attention. Building Y presents distinct requirements.\").\n"
        "  * Keep Paragraph 1 focused naturally on what they are building (save what role you're looking for for Paragraph 2).\n"
        "- Paragraph 2 (Companies I've Worked At + High-Level Work Done + What I'm Looking For — 2 to 3 smooth sentences, ~45-60 words):\n"
        "  * Sentence 1 (Companies & Work Done): Mention the actual companies/teams from CandidateProfile.experience (e.g., \"Previously, I've worked across Bulin AI, Argon Robotics, and Emergent Labs...\" or \"I've previously interned at Alan Core Systems and Delasso Clothing...\"; if no prior companies exist, reference main projects) and summarize what you built in clean, high-level, relatable language connected to their domain (e.g., \"building robotics simulation pipelines, real-time robot teleoperation stacks, and applied AI tooling\" or \"building production backend APIs, AI-assisted data workflows, and full-stack web systems\").\n"
        "  * NO BORING NICHE PLUMBING OR RANDOM NUMBERS: DO NOT stuff overly granular low-level trivia, obscure implementation minutiae, or random micro-stats (BAD: \"parsed supplier bills into schema-validated JSON with strict idempotency checks before atomic PostgreSQL writes\", BAD: \"100 Hz SocketCAN differential-IK loop\", BAD: \"improved queries by ~180x\" or \"cut reconciliation from 40 to 10 minutes\"). Keep it crisp, high-level, and engaging.\n"
        "  * Sentence 2 (What I'm Looking For): Explicitly and naturally state what role/opportunity you are looking for (based on Campaign Preferences target_roles / employment_types, e.g., \"I'm currently looking for a Robotics Engineering role (open to full-time or internship) where I can contribute hands-on to core robot software.\" or \"I'm currently looking for a Backend, Full-Stack, or GenAI Engineering role where I can take ownership and ship product features end to end.\").\n"
        "  * DO NOT start Paragraph 2 with banned phrases like \"My background is in...\".\n"
        "- Paragraph 3 (Polite Ask for a Quick Meet — 1 to 2 warm, polite sentences, ~18-28 words):\n"
        "  * DO NOT end with an abrupt, blunt 1-liner like \"Open to a quick 10-minute chat this week or as per your availability?\".\n"
        "  * Ask POLITELY and naturally for a brief 10 to 15 minute chat/meet connected to whether there might be a fit (e.g., \"If you think there could be a fit on your team, would you be open to a quick 10 to 15 minute chat this week or as per your availability? Really appreciate your time.\" or \"If your team is open to adding engineering help, I'd really appreciate a quick 10-minute chat this week or as per your availability to connect.\"). Vary the polite wording naturally.\n\n"
        "REQUIRED JSON OUTPUT FIELDS:\n"
        "- salutation: clean greeting line (e.g. 'Hi Maya,').\n"
        "- body_paragraphs: list of the 3 paragraphs above.\n"
        "- closing: simple sign-off (e.g. 'Best,') and signature: candidate's full name from CandidateProfile.\n"
        "- body: full email with sections separated by blank lines (\\n\\n) and a newline between closing and signature.\n"
        "- subject: short, natural founder subject line (3 to 7 words, no hype)."
    )

    feedback_block = ""
    if regeneration_feedback:
        feedback_block = (
            "\n\nPREVIOUS DRAFT WAS REJECTED BY QUALITY AUDITOR. FIX ALL ISSUES BELOW:\n"
            + "\n".join(f"- {fb}" for fb in regeneration_feedback)
        )

    prior_companies = [
        f"{exp.get('company', '').strip()} ({exp.get('role', '').strip()})"
        for exp in (candidate_profile.get("experience") or [])
        if isinstance(exp, dict) and str(exp.get("company", "")).strip()
    ]
    user_prompt = (
        f"Company: {company_name}\n"
        f"Recipient Decision-Maker: {json.dumps(decision_maker)}\n"
        f"Verified Company Evidence (use ONLY facts from here):\n{json.dumps(verified_evidence[:10], indent=2)}\n\n"
        f"Company Research Summary:\n{json.dumps({'summary': company_research.get('summary', ''), 'products': company_research.get('products', []), 'technical_direction': company_research.get('technical_direction', ''), 'engineering_challenges': company_research.get('engineering_challenges', [])})}\n\n"
        f"Candidate Prior Companies/Roles (from CandidateProfile): {json.dumps(prior_companies)}\n"
        f"Candidate Match Evidence:\n{json.dumps(match_result, indent=2)}\n\n"
        f"Candidate Profile (use ONLY facts from here):\n{json.dumps(candidate_profile, indent=2)[:5000]}\n\n"
        f"Campaign Preferences (what the candidate is looking for):\n{json.dumps({'target_roles': campaign_config.get('target_roles', []), 'employment_types': campaign_config.get('employment_types', []), 'experience_level': campaign_config.get('experience_level', ''), 'campaign_goal': campaign_prompt[:240], 'email_tone': campaign_config.get('email_tone', 'professional'), 'email_length': campaign_config.get('email_length', 'concise'), 'custom_instructions': campaign_config.get('custom_instructions', [])})}"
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
