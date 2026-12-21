from __future__ import annotations

import json
import re
from sqlalchemy.orm import Session

from app.schemas.ai import ContactDiscoveryOutputSchema, EvidenceItemSchema
from app.services.email_enrichment import enrich_contact_email, scrape_public_emails_from_site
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
    # Scrape public company pages once to give Agent 3 real published emails if available
    site_emails = scrape_public_emails_from_site(company_website)
    scraped_note = (
        f"\nPublic emails found directly on {company_website}: {json.dumps(site_emails[:8])}\n"
        if site_emails
        else ""
    )
    user_prompt = (
        f"Company: {company_name}\nWebsite: {company_website}\n"
        f"Target Contact Roles: {json.dumps(target_contacts or ['Founder', 'CEO', 'CTO', 'Engineering Lead'])}\n"
        f"{scraped_note}"
        f"Known Company Context:\n{company_research_summary[:3000]}\n"
        "Find 1 to 3 relevant decision-makers with verifiable evidence and public email addresses when available."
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
        allow_deep_research=False,
        temperature=0.1,
    )

    # Deterministic safeguard + multi-stage email enrichment for missing emails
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

        if not contact.email and contact.full_name:
            enriched = enrich_contact_email(
                db,
                full_name=contact.full_name,
                role_title=contact.role_title,
                company_name=company_name,
                company_website=company_website,
                site_emails=site_emails,
                workspace_id=workspace_id,
                user_id=user_id,
                campaign_id=campaign_id,
            )
            if enriched["email"]:
                contact.email = enriched["email"]
                contact.email_verification_status = enriched["status"]
                if enriched["source_url"]:
                    contact.evidence.append(
                        EvidenceItemSchema(
                            source_url=enriched["source_url"],
                            source_title=enriched["source_title"],
                            extracted_claim=enriched["claim"],
                            category="contact_email",
                            verification_status=enriched["status"],
                        )
                    )

    # Sort contacts so verified emails come first, then unverified, then missing
    rank = {"verified": 0, "unverified": 1, "unknown": 2, "missing": 3}
    result.contacts.sort(key=lambda c: (rank.get(c.email_verification_status, 3), 0 if c.email else 1))
    return result, grounding_sources
