from __future__ import annotations

from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.contact import Contact
from app.models.delivery import SentEmail
from app.models.research import Company


def build_workspace_prior_sent_lookup(db: Session, workspace_id: str) -> dict[str, dict[Any, list[dict[str, Any]]]]:
    """
    Loads all sent emails in a workspace once so draft/lead serializers can flag
    companies and people that were previously emailed without N+1 queries.
    """
    rows = db.execute(
        select(
            SentEmail.email_draft_id,
            SentEmail.campaign_id,
            SentEmail.recipient_email,
            SentEmail.sent_at,
            Contact.full_name,
            Company.normalized_domain,
        )
        .outerjoin(Contact, SentEmail.contact_id == Contact.id)
        .outerjoin(Company, Contact.company_id == Company.id)
        .where(
            SentEmail.workspace_id == workspace_id,
            SentEmail.delivery_status == "sent",
        )
    ).all()

    by_email: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_domain: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_person_domain: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)

    for draft_id, campaign_id, recipient_email, sent_at, full_name, domain in rows:
        entry = {"email_draft_id": draft_id, "campaign_id": campaign_id, "sent_at": sent_at}
        norm_email = (recipient_email or "").strip().lower()
        norm_domain = (domain or "").strip().lower()
        norm_name = (full_name or "").strip().lower()
        if norm_email:
            by_email[norm_email].append(entry)
        if norm_domain:
            by_domain[norm_domain].append(entry)
        if norm_domain and norm_name:
            by_person_domain[(norm_domain, norm_name)].append(entry)

    return {
        "by_email": by_email,
        "by_domain": by_domain,
        "by_person_domain": by_person_domain,
    }


def compute_prior_sent_flags(
    lookup: dict[str, dict[Any, list[dict[str, Any]]]],
    *,
    company_domain: str | None,
    contact_email: str | None,
    contact_name: str | None = None,
    exclude_draft_id: str | None = None,
    exclude_campaign_id: str | None = None,
) -> dict[str, Any]:
    def _filter(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out = []
        for e in entries:
            if exclude_draft_id and e["email_draft_id"] == exclude_draft_id:
                continue
            if exclude_campaign_id and e["campaign_id"] == exclude_campaign_id:
                continue
            out.append(e)
        return out

    norm_domain = (company_domain or "").strip().lower()
    norm_email = (contact_email or "").strip().lower()
    norm_name = (contact_name or "").strip().lower()

    comp_hits = _filter(lookup["by_domain"].get(norm_domain, [])) if norm_domain else []

    person_hits_raw: list[dict[str, Any]] = []
    if norm_email:
        person_hits_raw.extend(lookup["by_email"].get(norm_email, []))
    if norm_domain and norm_name:
        person_hits_raw.extend(lookup["by_person_domain"].get((norm_domain, norm_name), []))

    # Deduplicate person hits by (email_draft_id, sent_at)
    seen_keys: set[tuple[Any, Any]] = set()
    person_hits = []
    for e in _filter(person_hits_raw):
        k = (e["email_draft_id"], e["sent_at"])
        if k not in seen_keys:
            seen_keys.add(k)
            person_hits.append(e)

    return {
        "previously_sent_to_company": len(comp_hits) > 0,
        "previously_sent_to_company_count": len(comp_hits),
        "previously_sent_to_person": len(person_hits) > 0,
        "previously_sent_to_person_count": len(person_hits),
    }
