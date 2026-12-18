from __future__ import annotations

import json
import re
from sqlalchemy.orm import Session

from app.schemas.ai import ContactDiscoveryOutputSchema
from app.services.gemini_service import gemini_service

EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def identify_decision_makers(
    db: Session,
    *,
    company_name: str,
    company_website: str,
    company_research_summary: str,
    target_contacts: list[str],
    workspace_id: str,
    user_id: str,
    campaign_id: str,
) -> tuple[ContactDiscoveryOutputSchema, list[dict[str, str]]]:
    """Agent 3: Finds verifiable founders, CEOs, CTOs, engineering leads, and hiring managers."""
    system_instruction = (
        "You are the Founder and Decision-Maker Identification Agent.\n"
        "NON-NEGOTIABLE RULES:\n"
        "1. Identify real decision-makers currently at the specified company matching target_contacts.\n"
        "2. Never assume someone is a founder based on a similar name; confirm they are associated with this exact company.\n"
        "3. Every contact must include at least one public source_url in evidence.\n"
        "4. NEVER guess email addresses from name patterns (e.g. firstname@domain.com) and mark them as 'verified'.\n"
        "5. Only set email_verification_status='verified' if an explicit public email appears on an official source URL. "
        "Otherwise set email='' and email_verification_status='missing' (or 'unverified' if unconfirmed)."
    )
    user_prompt = (
        f"Company: {company_name}\nWebsite: {company_website}\n"
        f"Target Contact Roles: {json.dumps(target_contacts or ['Founder', 'CEO', 'CTO', 'Engineering Lead'])}\n"
        f"Known Company Context:\n{company_research_summary[:3000]}\n"
        "Find 1 to 3 relevant decision-makers with verifiable evidence."
    )

    result, grounding_sources = gemini_service.generate_structured(
        db,
        agent_name="decision_maker_agent",
        operation_type="research",
        system_instruction=system_instruction,
        user_prompt=user_prompt,
        response_schema=ContactDiscoveryOutputSchema,
        workspace_id=workspace_id,
        user_id=user_id,
        campaign_id=campaign_id,
        use_search_grounding=True,
        temperature=0.1,
    )

    # Deterministic safeguard: enforce email verification rules strictly
    for contact in result.contacts:
        valid_evidence = [e for e in contact.evidence if e.source_url.startswith(("http://", "https://"))]
        contact.evidence = valid_evidence
        if not valid_evidence:
            contact.identity_verification_status = "unverified"
        if not contact.email or not EMAIL_PATTERN.match(contact.email.strip()):
            contact.email = ""
            contact.email_verification_status = "missing"
        elif contact.email_verification_status == "verified" and not valid_evidence:
            contact.email_verification_status = "unverified"

    return result, grounding_sources
