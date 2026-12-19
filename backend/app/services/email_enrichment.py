from __future__ import annotations

import re
from typing import Any
from urllib.parse import urljoin

import dns.resolver
import httpx
from bs4 import BeautifulSoup
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.services.gemini_service import gemini_service
from app.services.web_research import is_safe_public_url, normalize_domain

logger = get_logger(__name__)

EMAIL_FIND_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
OBFUSCATED_EMAIL_RE = re.compile(
    r"\b([A-Za-z0-9._%+-]+)\s*(?:\[at\]|\(at\)|\sat\s)\s*([A-Za-z0-9.-]+)\s*(?:\[dot\]|\(dot\)|\sdot\s)\s*([A-Za-z]{2,})\b",
    re.IGNORECASE,
)
IGNORED_PREFIXES = (
    "noreply", "no-reply", "donotreply", "do-not-reply", "support", "privacy",
    "legal", "abuse", "security", "dmca", "billing", "sales", "marketing", "press", "media",
)
PREFERRED_ROLE_INBOXES = ("founders", "founder", "careers", "jobs", "hiring", "talent", "hello", "hi", "team", "contact", "info")
BAD_EMAIL_EXTENSIONS = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".css", ".js")
PUBLIC_CONTACT_PATHS = ("", "/contact", "/about", "/team", "/careers", "/jobs", "/company", "/founders")


class _PersonEmailLookupSchema(BaseModel):
    email: str = ""
    source_url: str = ""
    source_title: str = ""
    extracted_claim: str = ""
    is_direct_public_match: bool = False
    alternate_company_email: str = ""
    alternate_source_url: str = ""


def _is_valid_outreach_email(email: str) -> bool:
    e = (email or "").strip().lower()
    if not e or "@" not in e or len(e) > 254 or any(e.endswith(ext) for ext in BAD_EMAIL_EXTENSIONS):
        return False
    local, _, domain = e.partition("@")
    if not local or "." not in domain:
        return False
    if any(local == p or local.startswith(f"{p}+") for p in IGNORED_PREFIXES):
        return False
    if domain in ("example.com", "sentry.io", "wixpress.com", "w3.org", "schema.org"):
        return False
    return bool(EMAIL_FIND_RE.fullmatch(e))


def check_domain_has_mx(domain: str) -> bool:
    dom = normalize_domain(domain)
    if not dom or "." not in dom:
        return False
    try:
        return len(list(dns.resolver.resolve(dom, "MX", lifetime=3.0))) > 0
    except Exception:
        return False


def scrape_public_emails_from_site(company_website: str) -> list[dict[str, str]]:
    """Safely fetches public pages on the company website and extracts published emails with source_url."""
    domain = normalize_domain(company_website)
    if not domain:
        return []
    base = company_website if company_website.startswith(("http://", "https://")) else f"https://{domain}"
    found: dict[str, dict[str, str]] = {}

    with httpx.Client(
        timeout=5.0, follow_redirects=True, max_redirects=3,
        headers={"User-Agent": "FounderReachResearchBot/1.0 (+public-contact-discovery)"},
    ) as client:
        for path in PUBLIC_CONTACT_PATHS:
            url = urljoin(base.rstrip("/") + "/", path.lstrip("/")) if path else base
            if not is_safe_public_url(url):
                continue
            try:
                resp = client.get(url)
                if resp.status_code >= 400:
                    continue
                ctype = resp.headers.get("content-type", "")
                if "text/html" not in ctype and "text/plain" not in ctype:
                    continue
                soup = BeautifulSoup(resp.text, "html.parser")
                title = (soup.title.string.strip() if soup.title and soup.title.string else domain)[:200]
                page_url = str(resp.url)
                candidates: list[str] = []
                for a in soup.find_all("a", href=True):
                    href = str(a["href"])
                    if href.lower().startswith("mailto:"):
                        candidates.append(href[7:].split("?")[0].strip())
                text = soup.get_text(" ", strip=True)
                candidates.extend(EMAIL_FIND_RE.findall(text))
                for m in OBFUSCATED_EMAIL_RE.finditer(text):
                    candidates.append(f"{m.group(1)}@{m.group(2)}.{m.group(3)}")
                for raw in candidates:
                    e = raw.strip().lower().rstrip(".,;:")
                    if _is_valid_outreach_email(e) and e not in found:
                        found[e] = {"email": e, "source_url": page_url, "source_title": title}
            except Exception:
                continue
            if len(found) >= 6:
                break
    return list(found.values())


def _match_email_to_person(full_name: str, emails: list[dict[str, str]]) -> dict[str, str] | None:
    parts = [re.sub(r"[^a-z]", "", p.lower()) for p in full_name.split() if len(p) >= 2]
    first = parts[0] if parts else ""
    last = parts[-1] if len(parts) > 1 else ""
    for item in emails:
        local = item["email"].split("@")[0]
        if first and (
            local == first
            or local.startswith(f"{first}.")
            or local.startswith(f"{first}_")
            or (last and first in local and last[:3] in local)
        ):
            return item
    return None


def _pick_official_company_inbox(emails: list[dict[str, str]], company_domain: str) -> dict[str, str] | None:
    same_domain = [e for e in emails if e["email"].endswith(f"@{company_domain}")]
    pool = same_domain or emails
    for pref in PREFERRED_ROLE_INBOXES:
        for item in pool:
            if item["email"].split("@")[0] == pref:
                return item
    return same_domain[0] if same_domain else None


def suggest_unverified_pattern(full_name: str, company_domain: str) -> str:
    parts = [re.sub(r"[^a-z]", "", p.lower()) for p in full_name.split() if len(p) >= 2]
    if not parts or not company_domain or "." not in company_domain:
        return ""
    return f"{parts[0]}@{company_domain}"


def enrich_contact_email(
    db: Session,
    *,
    full_name: str,
    role_title: str,
    company_name: str,
    company_website: str,
    site_emails: list[dict[str, str]] | None = None,
    workspace_id: str,
    user_id: str,
    campaign_id: str,
    allow_deep_research: bool = False,
) -> dict[str, Any]:
    """
    4-stage public email discovery:
    1. Directly scraped personal email on company website -> verified
    2. Dedicated Gemini Google Search lookup (arXiv/GitHub/YC/personal site) -> verified if sourced
    3. Directly scraped official founder/careers/contact inbox on company website -> verified
    4. DNS MX-verified domain pattern -> strictly marked 'unverified' (NEVER 'verified')
    """
    domain = normalize_domain(company_website)
    scraped = list(site_emails) if site_emails is not None else scrape_public_emails_from_site(company_website)

    # Stage 1
    direct = _match_email_to_person(full_name, scraped)
    if direct:
        return {
            "email": direct["email"], "status": "verified",
            "source_url": direct["source_url"], "source_title": direct["source_title"],
            "claim": f"Published email {direct['email']} found directly on company website",
        }

    # Stage 2
    try:
        sys_prompt = (
            "Find publicly published professional email addresses for a specific startup founder/leader across "
            "company pages, YC Launch, GitHub, arXiv/academic papers, personal sites, and press/job posts.\n"
            "RULES: (1) Only set is_direct_public_match=true with email when a REAL published email appears on a public source_url. "
            "(2) If no personal email is published, return any published official company inbox (founders@, careers@, hello@, contact@) in alternate_company_email with alternate_source_url. "
            "(3) NEVER guess an email and set is_direct_public_match=true."
        )
        usr_prompt = (
            f"Person: {full_name} ({role_title}) at {company_name} ({company_website}, domain: {domain}).\n"
            f"Search public sources for {full_name}'s email (including @{domain}, arXiv, GitHub, personal homepage, or company contact page)."
        )
        lookup, grounding = gemini_service.generate_structured(
            db, agent_name="contact_email_enrichment", operation_type="research",
            system_instruction=sys_prompt, user_prompt=usr_prompt,
            response_schema=_PersonEmailLookupSchema,
            workspace_id=workspace_id, user_id=user_id, campaign_id=campaign_id,
            use_search_grounding=True, temperature=0.0, allow_deep_research=allow_deep_research,
        )
        src = lookup.source_url or (grounding[0]["url"] if grounding else "")
        if lookup.is_direct_public_match and _is_valid_outreach_email(lookup.email) and src.startswith(("http://", "https://")):
            return {
                "email": lookup.email.strip().lower(), "status": "verified",
                "source_url": src, "source_title": lookup.source_title or "Public Web Source",
                "claim": lookup.extracted_claim or f"Publicly listed email for {full_name}",
            }
        alt_src = lookup.alternate_source_url or src
        if _is_valid_outreach_email(lookup.alternate_company_email) and alt_src.startswith(("http://", "https://")):
            scraped.append({"email": lookup.alternate_company_email.strip().lower(), "source_url": alt_src, "source_title": company_name})
    except Exception as exc:
        logger.info("Email search lookup skipped", extra={"extra_data": {"company": company_name, "error": str(exc)[:180]}})

    # Stage 3
    inbox = _pick_official_company_inbox(scraped, domain)
    if inbox:
        return {
            "email": inbox["email"], "status": "verified",
            "source_url": inbox["source_url"], "source_title": inbox["source_title"],
            "claim": f"Official company inbox {inbox['email']} published on {company_name} website",
        }

    # Stage 4: MX-checked unverified pattern (clearly flagged unverified, never verified)
    if domain and check_domain_has_mx(domain):
        suggested = suggest_unverified_pattern(full_name, domain)
        if suggested:
            return {
                "email": suggested, "status": "unverified",
                "source_url": company_website, "source_title": f"DNS MX verified ({domain})",
                "claim": f"MX record confirmed for {domain}; pattern {suggested} is unverified — confirm before sending.",
            }

    return {"email": "", "status": "missing", "source_url": "", "source_title": "", "claim": ""}
