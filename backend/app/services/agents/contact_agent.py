from __future__ import annotations

import json
import re
from sqlalchemy.orm import Session

from app.schemas.ai import ContactDiscoveryOutputSchema, EvidenceItemSchema
from app.services.email_enrichment import (
    _is_valid_outreach_email,
    check_domain_has_mx,
    enrich_contact_email,
    is_domain_aligned_with_company,
    is_non_operational_role,
    rank_contacts_for_outreach,
    scrape_public_emails_from_site,
)
from app.services.gemini_service import gemini_service

EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
DEFAULT_TECHNICAL_TARGETS = [
    "CTO", "CEO", "Founder", "VP Engineering", "Head of Engineering", "Head of AI",
    "Engineering Manager", "Founding Engineer", "Hiring Manager",
    "Technical Recruiter", "Talent Acquisition", "Head of People",
]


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
    """Agent 3: Finds Founders/CTO/CEO/Eng leaders PLUS Hiring Managers / Talent Acquisition / HR when available."""
    system_instruction = (
        "You are the Technical Decision-Maker, Founder & Hiring Contact Identification Agent.\n"
        "NON-NEGOTIABLE RULES:\n"
        "1. CORE FOUNDERS & ENGINEERING LEADERS (DO NOT REDUCE): Always identify 2 to 3 currently active founders and "
        "technical leaders at the exact company (Founder, Co-Founder, CEO, CTO, VP/Head of Engineering, Head of AI, "
        "Engineering Manager, Founding/Lead Engineer).\n"
        "2. ADDITIVE HIRING / TALENT / HR CONTACTS (WHEN AVAILABLE — NEVER FORCE): In addition to the founders/CTO/CEO above, "
        "check if the company publicly has a verifiable Hiring Manager, Technical Recruiter, Talent Acquisition specialist/lead, "
        "Head of Talent, or People/HR contact. If they exist, include 1 to 2 of them as extra contacts (up to 5 total contacts). "
        "If the startup is small and has no dedicated hiring/talent/HR person, do NOT force or invent one.\n"
        "3. EXCLUDE non-operational governance or external roles: Board Chair, Board Member, Advisor, Investor, Professor, Visiting Scholar.\n"
        "4. Never assume someone works at this company based on a similar name; verify exact company association.\n"
        "5. Every contact must include at least one public source_url in evidence.\n"
        "6. NEVER return stale academic (.edu/.ac.uk), ex-employer, or generic customer support (info@/hello@/contact@/help@) emails.\n"
        "7. NEVER guess email addresses from name patterns and mark them as 'verified'. Only set email_verification_status='verified' "
        "if an explicit public email on the company's own domain appears on an official source URL; otherwise set email='' and email_verification_status='missing'."
    )
    site_emails = scrape_public_emails_from_site(company_website)
    scraped_note = (
        f"\nPublic outreach-eligible emails found directly on {company_website}: {json.dumps(site_emails[:8])}\n"
        if site_emails
        else ""
    )
    base_targets = list(target_contacts or DEFAULT_TECHNICAL_TARGETS)
    additive_hiring_roles = ["Hiring Manager", "Technical Recruiter", "Talent Acquisition", "HR / People"]
    effective_targets = base_targets + [r for r in additive_hiring_roles if r.lower() not in {t.lower() for t in base_targets}]
    user_prompt = (
        f"Company: {company_name}\nWebsite: {company_website}\n"
        f"Target Contact Roles: {json.dumps(effective_targets)}\n"
        f"{scraped_note}"
        f"Known Company Context:\n{company_research_summary[:3000]}\n"
        "Find 2 to 3 Founders / CTO / CEO / Engineering Leaders, PLUS 1 to 2 Hiring Managers / Talent Acquisition / Technical Recruiters / HR contacts if any publicly exist at this company (up to 5 verifiable contacts total)."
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

    # Filter out pure non-operational governance roles while preserving Founders/CTO/CEO + additive Hiring/Talent/HR (up to 5)
    operational = [c for c in result.contacts if not is_non_operational_role(c.role_title)]
    candidates = (operational or result.contacts)[:5]

    # Deterministic domain/MX safeguard + multi-stage email enrichment for missing/rejected emails
    for contact in candidates:
        valid_evidence = [e for e in contact.evidence if e.source_url.startswith(("http://", "https://"))]
        contact.evidence = valid_evidence
        if not valid_evidence:
            contact.identity_verification_status = "unverified"
        cand_email = (contact.email or "").strip().lower()
        if (
            not cand_email
            or not EMAIL_PATTERN.match(cand_email)
            or not _is_valid_outreach_email(cand_email)
            or not is_domain_aligned_with_company(cand_email, company_website)
            or not check_domain_has_mx(cand_email.split("@")[-1])
        ):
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

    result.contacts = rank_contacts_for_outreach(candidates, company_website)
    return result, grounding_sources
