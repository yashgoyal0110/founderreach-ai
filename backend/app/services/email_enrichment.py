from __future__ import annotations

from functools import lru_cache
import re
from typing import Any
from urllib.parse import urljoin

import dns.resolver
import httpx
from bs4 import BeautifulSoup
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.services.contact_ranking import (
    HIRING_TEAM_INBOXES,
    IGNORED_GENERIC_PREFIXES as IGNORED_PREFIXES,
    PREFERRED_ROLE_INBOXES,
    is_hiring_team_inbox,
    is_non_operational_role,
    is_role_inbox,
    rank_contacts_for_outreach,
)
from app.services.gemini_service import gemini_service
from app.services.web_research import is_safe_public_url, normalize_domain

logger = get_logger(__name__)

EMAIL_FIND_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
OBFUSCATED_EMAIL_RE = re.compile(
    r"\b([A-Za-z0-9._%+-]+)\s*(?:\[at\]|\(at\)|\sat\s)\s*([A-Za-z0-9.-]+)\s*(?:\[dot\]|\(dot\)|\sdot\s)\s*([A-Za-z]{2,})\b",
    re.IGNORECASE,
)
BAD_EMAIL_EXTENSIONS = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".css", ".js")
PUBLIC_CONTACT_PATHS = ("", "/contact", "/about", "/team", "/careers", "/jobs", "/company", "/founders")
TWO_LABEL_PUBLIC_SUFFIXES = {
    "co.uk", "org.uk", "ac.uk", "co.in", "ernet.in", "ac.in", "edu.in",
    "com.au", "edu.au", "co.jp", "ac.jp", "com.sg", "edu.sg", "co.nz", "com.br", "co.il",
}
OFFLINE_TEST_SUFFIXES = (".example.com", ".example.org", ".example.net", ".example", ".test", ".localhost")
OFFLINE_TEST_DOMAINS = {"example.com", "example.org", "example.net", "localhost"}
HONORIFIC_TOKENS = {"dr", "prof", "mr", "ms", "mrs", "miss", "sir", "eng", "ir", "md", "phd"}
THIRD_PARTY_EMAIL_DOMAINS = {
    "example.com", "sentry.io", "wixpress.com", "w3.org", "schema.org",
    "gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "yahoo.com",
    "github.com", "linkedin.com", "x.com", "twitter.com",
}


def _clean_person_name_parts(full_name: str) -> list[str]:
    parts: list[str] = []
    for raw in (full_name or "").split():
        cleaned = re.sub(r"[^a-z]", "", raw.lower())
        if len(cleaned) >= 2 and cleaned not in HONORIFIC_TOKENS:
            parts.append(cleaned)
    return parts


def _brand_stem(domain: str) -> str:
    reg = registrable_domain(domain)
    label = reg.split(".")[0] if reg else ""
    return re.sub(r"[^a-z0-9]", "", label.lower())


class _PersonEmailLookupSchema(BaseModel):
    email: str = ""
    source_url: str = ""
    source_title: str = ""
    extracted_claim: str = ""
    is_direct_public_match: bool = False
    alternate_company_email: str = ""
    alternate_source_url: str = ""


def registrable_domain(url_or_domain: str) -> str:
    host = normalize_domain(url_or_domain)
    if not host or "." not in host:
        return host
    if host.endswith((".example.com", ".example.org", ".example.net")):
        parts = host.split(".")
        return ".".join(parts[-3:]) if len(parts) >= 3 else host
    parts = host.split(".")
    if len(parts) >= 3 and ".".join(parts[-2:]) in TWO_LABEL_PUBLIC_SUFFIXES:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def is_academic_or_institutional_domain(domain: str) -> bool:
    d = normalize_domain(domain)
    return bool(d.endswith(".edu") or ".edu." in d or d.endswith((".ac.uk", ".ac.in", ".ac.jp", ".gov")))


def is_domain_aligned_with_company(email: str, company_website: str) -> bool:
    e = (email or "").strip().lower()
    if "@" not in e:
        return False
    email_dom = normalize_domain(e.split("@")[-1])
    comp_dom = normalize_domain(company_website)
    if not email_dom or not comp_dom:
        return False
    if is_academic_or_institutional_domain(email_dom) and not is_academic_or_institutional_domain(comp_dom):
        return False
    if registrable_domain(email_dom) == registrable_domain(comp_dom):
        return True
    # Also align brand-identical corporate mail domains (e.g. micro-agi.com on microagi.ai)
    e_stem, c_stem = _brand_stem(email_dom), _brand_stem(comp_dom)
    return bool(len(e_stem) >= 5 and e_stem == c_stem and email_dom not in THIRD_PARTY_EMAIL_DOMAINS)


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


@lru_cache(maxsize=2048)
def check_domain_has_mx(domain: str) -> bool:
    dom = normalize_domain(domain)
    if not dom or "." not in dom:
        return False
    if dom in OFFLINE_TEST_DOMAINS or dom.endswith(OFFLINE_TEST_SUFFIXES):
        return True
    try:
        answers = list(dns.resolver.resolve(dom, "MX", lifetime=3.0))
        hosts = [str(getattr(r, "exchange", "")).strip().rstrip(".") for r in answers]
        return any(bool(h) for h in hosts)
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
                    if e in found or "@" not in e or any(e.endswith(ext) for ext in BAD_EMAIL_EXTENSIONS):
                        continue
                    if _is_valid_outreach_email(e):
                        found[e] = {"email": e, "source_url": page_url, "source_title": title}
                    elif is_domain_aligned_with_company(e, company_website):
                        # Keep brand-aligned generic inbox (e.g. info@micro-agi.com) strictly as a mail-domain hint, marked domain_hint_only
                        found[e] = {"email": e, "source_url": page_url, "source_title": title, "domain_hint_only": "1"}
            except Exception:
                continue
            if len(found) >= 6:
                break
    return list(found.values())


def _match_email_to_person(full_name: str, emails: list[dict[str, str]], company_website: str = "") -> dict[str, str] | None:
    parts = _clean_person_name_parts(full_name)
    first = parts[0] if parts else ""
    last = parts[-1] if len(parts) > 1 else ""
    for item in emails:
        if item.get("domain_hint_only"):
            continue
        addr = item["email"].strip().lower()
        if not _is_valid_outreach_email(addr):
            continue
        if company_website and not is_domain_aligned_with_company(addr, company_website):
            continue
        if not check_domain_has_mx(addr.split("@")[-1]):
            continue
        local = addr.split("@")[0]
        if first and (
            local == first
            or local.startswith(f"{first}.")
            or local.startswith(f"{first}_")
            or (last and first in local and last[:3] in local)
            or (last and local == f"{first[0]}{last}")
        ):
            return item
    return None


def _pick_official_company_inbox(emails: list[dict[str, str]], company_website: str) -> dict[str, str] | None:
    aligned = [
        e for e in emails
        if not e.get("domain_hint_only")
        and _is_valid_outreach_email(e["email"])
        and is_domain_aligned_with_company(e["email"], company_website)
        and check_domain_has_mx(e["email"].split("@")[-1])
    ]
    for pref in PREFERRED_ROLE_INBOXES:
        for item in aligned:
            if item["email"].split("@")[0] == pref:
                return item
    return None


def _infer_company_mail_domain_and_style(scraped: list[dict[str, str]], company_website: str) -> tuple[str, bool]:
    """Infers the company's actual mail domain (e.g. micro-agi.com vs microagi.ai) and whether site emails use first.last@."""
    fallback_dom = normalize_domain(company_website)
    domain_counts: dict[str, int] = {}
    uses_dot_format = False
    for item in scraped:
        addr = (item.get("email") or "").strip().lower()
        if "@" not in addr or not is_domain_aligned_with_company(addr, company_website):
            continue
        local, _, dom = addr.partition("@")
        if check_domain_has_mx(dom):
            domain_counts[dom] = domain_counts.get(dom, 0) + 1
            if "." in local and not is_role_inbox(addr):
                uses_dot_format = True
    best_dom = max(domain_counts, key=lambda d: domain_counts[d]) if domain_counts else fallback_dom
    return best_dom, uses_dot_format


def suggest_unverified_pattern(full_name: str, company_domain: str, *, prefer_dot: bool = False) -> str:
    parts = _clean_person_name_parts(full_name)
    if not parts or not company_domain or "." not in company_domain:
        return ""
    if prefer_dot and len(parts) >= 2:
        return f"{parts[0]}.{parts[-1]}@{company_domain}"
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
    direct = _match_email_to_person(full_name, scraped, company_website)
    if direct:
        return {
            "email": direct["email"], "status": "verified",
            "source_url": direct["source_url"], "source_title": direct["source_title"],
            "claim": f"Published email {direct['email']} found directly on company website",
        }

    # Stage 2
    try:
        sys_prompt = (
            "Find publicly published work email addresses for a specific startup founder or engineering leader across "
            "official company pages, YC Launch, GitHub profiles, personal sites, and press/job posts.\n"
            "RULES: (1) Only set is_direct_public_match=true with email when a REAL published work email on the company's own domain appears on a public source_url. "
            "(2) NEVER return stale university (.edu/.ac.uk) or ex-employer emails, and NEVER return generic info@/hello@/support@/contact@ addresses. "
            "(3) If no personal email is published, return any published official founders@ or careers@/hiring@ inbox on the company domain in alternate_company_email with alternate_source_url. "
            "(4) NEVER guess an email and set is_direct_public_match=true."
        )
        usr_prompt = (
            f"Person: {full_name} ({role_title}) at {company_name} ({company_website}, domain: {domain}).\n"
            f"Search public sources for {full_name}'s official @{domain} email (or official founders@/{domain} hiring inbox)."
        )
        lookup, grounding = gemini_service.generate_structured(
            db, agent_name="contact_email_enrichment", operation_type="research",
            system_instruction=sys_prompt, user_prompt=usr_prompt,
            response_schema=_PersonEmailLookupSchema,
            workspace_id=workspace_id, user_id=user_id, campaign_id=campaign_id,
            use_search_grounding=True, temperature=0.0, allow_deep_research=allow_deep_research,
        )
        src = lookup.source_url or (grounding[0]["url"] if grounding else "")
        cand_email = (lookup.email or "").strip().lower()
        claim_low = (lookup.extracted_claim or "").strip().lower()
        if (
            lookup.is_direct_public_match
            and _is_valid_outreach_email(cand_email)
            and not is_role_inbox(cand_email)
            and is_domain_aligned_with_company(cand_email, company_website)
            and check_domain_has_mx(cand_email.split("@")[-1])
            and src.startswith(("http://", "https://"))
            and (not claim_low or cand_email in claim_low)
        ):
            return {
                "email": cand_email, "status": "verified",
                "source_url": src, "source_title": lookup.source_title or "Public Web Source",
                "claim": lookup.extracted_claim or f"Publicly listed work email {cand_email} for {full_name}",
            }
        alt_src = lookup.alternate_source_url or src
        alt_email = (lookup.alternate_company_email or "").strip().lower()
        if (
            _is_valid_outreach_email(alt_email)
            and is_domain_aligned_with_company(alt_email, company_website)
            and check_domain_has_mx(alt_email.split("@")[-1])
            and alt_src.startswith(("http://", "https://"))
        ):
            scraped.append({"email": alt_email, "source_url": alt_src, "source_title": company_name})
    except Exception as exc:
        logger.info("Email search lookup skipped", extra={"extra_data": {"company": company_name, "error": str(exc)[:180]}})

    # Stage 3: Only founders@ / careers@ / hiring@ / jobs@ / talent@ on the aligned MX-valid company domain
    inbox = _pick_official_company_inbox(scraped, company_website)
    if inbox:
        return {
            "email": inbox["email"], "status": "verified",
            "source_url": inbox["source_url"], "source_title": inbox["source_title"],
            "claim": f"Official founder/hiring inbox {inbox['email']} published on {company_name} website",
        }

    # Stage 4: MX-checked unverified pattern using site-inferred mail domain & naming style (clearly flagged unverified)
    mail_dom, prefer_dot = _infer_company_mail_domain_and_style(scraped, company_website)
    if mail_dom and not is_academic_or_institutional_domain(mail_dom) and check_domain_has_mx(mail_dom):
        suggested = suggest_unverified_pattern(full_name, mail_dom, prefer_dot=prefer_dot)
        if suggested:
            return {
                "email": suggested, "status": "unverified",
                "source_url": company_website, "source_title": f"DNS MX verified ({mail_dom})",
                "claim": f"MX record confirmed for {mail_dom}; pattern {suggested} is unverified — confirm before sending.",
            }

    return {"email": "", "status": "missing", "source_url": "", "source_title": "", "claim": ""}
