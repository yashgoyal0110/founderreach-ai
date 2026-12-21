from __future__ import annotations

import json
from sqlalchemy.orm import Session

from app.schemas.ai import DiscoveredCompanySchema, DiscoveryOutputSchema
from app.services.gemini_service import gemini_service
from app.services.web_research import normalize_domain


def discover_companies(
    db: Session,
    *,
    campaign_config: dict,
    candidate_profile: dict,
    target_count: int,
    workspace_id: str,
    user_id: str,
    campaign_id: str,
    existing_domains: set[str] | None = None,
) -> tuple[list[DiscoveredCompanySchema], list[dict[str, str]]]:
    """Agent 1: Discovers real, verifiable companies matching CampaignConfig and CandidateProfile."""
    seen = set(existing_domains or set())
    system_instruction = (
        "You are the Company Discovery Agent. Use Google Search grounding to find REAL, currently operating startups "
        "and companies that match the CampaignConfig and CandidateProfile.\n"
        "NON-NEGOTIABLE RULES:\n"
        "1. NEVER invent or fabricate company names, websites, funding stages, or locations.\n"
        "2. Every company must have a real official website URL (https://...) and a discovery_source_url.\n"
        "3. Mark stage as 'unknown' if funding stage cannot be verified.\n"
        "4. Exclude organizations matching exclusion_criteria and avoid duplicates.\n"
        "5. Do not repeat any domain in existing_domains."
    )
    deduped: list[DiscoveredCompanySchema] = []
    all_sources: list[dict[str, str]] = []
    max_batches = max(1, min(20, (target_count + 19) // 20 + 1))

    for _batch in range(max_batches):
        remaining = target_count - len(deduped)
        if remaining <= 0:
            break
        batch_target = min(25, remaining)
        user_prompt = (
            f"Target company count for this batch: {batch_target}\n"
            f"Already discovered domains to exclude: {sorted(seen)[:250]}\n"
            f"CampaignConfig:\n{json.dumps(campaign_config, indent=2)}\n\n"
            f"Candidate skills & interests summary:\n"
            f"{json.dumps({'skills': candidate_profile.get('skills', []), 'summary': candidate_profile.get('professional_summary', '')})}\n"
            f"Discover up to {batch_target} NEW, distinct, relevant real companies not in the excluded domain list."
        )

        result, grounding_sources = gemini_service.generate_structured(
            db,
            agent_name="company_discovery_agent",
            operation_type="research",
            system_instruction=system_instruction,
            user_prompt=user_prompt,
            response_schema=DiscoveryOutputSchema,
            workspace_id=workspace_id,
            user_id=user_id,
            campaign_id=campaign_id,
            use_search_grounding=True,
            allow_deep_research=False,
            temperature=0.2,
        )
        all_sources.extend(grounding_sources)

        added_in_batch = 0
        for comp in result.companies:
            domain = normalize_domain(comp.website)
            if not domain or "." not in domain or domain in seen:
                continue
            seen.add(domain)
            if not comp.website.startswith(("http://", "https://")):
                comp.website = f"https://{domain}"
            if not comp.discovery_source_url and grounding_sources:
                comp.discovery_source_url = grounding_sources[0]["url"]
            deduped.append(comp)
            added_in_batch += 1
            if len(deduped) >= target_count:
                break
        if added_in_batch == 0:
            break

    return deduped, all_sources
