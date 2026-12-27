from __future__ import annotations

import re
from typing import Any

from app.services.web_research import normalize_domain

IGNORED_GENERIC_PREFIXES = (
    "noreply", "no-reply", "donotreply", "do-not-reply", "support", "help", "helpdesk",
    "privacy", "legal", "abuse", "security", "dmca", "billing", "sales", "marketing",
    "press", "media", "pr", "info", "hello", "hi", "contact", "team", "admin", "office",
    "enquiries", "inquiries", "customerservice", "feedback", "demo",
)
PREFERRED_ROLE_INBOXES = ("founders", "founder", "careers", "hiring", "jobs", "talent")
HIRING_TEAM_INBOXES = ("careers", "hiring", "jobs", "talent")
CONSUMER_FREE_DOMAINS = {
    "gmail.com", "googlemail.com", "yahoo.com", "hotmail.com", "outlook.com",
    "icloud.com", "me.com", "proton.me", "protonmail.com", "mail.ru", "aol.com",
}
TWO_LABEL_SUFFIXES = {
    "co.uk", "org.uk", "ac.uk", "co.in", "ernet.in", "ac.in", "edu.in",
    "com.au", "edu.au", "co.jp", "ac.jp", "com.sg", "edu.sg", "co.nz", "com.br", "co.il",
}


def _reg_domain(url_or_domain: str) -> str:
    host = normalize_domain(url_or_domain)
    if not host or "." not in host:
        return host
    if host.endswith((".example.com", ".example.org", ".example.net")):
        parts = host.split(".")
        return ".".join(parts[-3:]) if len(parts) >= 3 else host
    parts = host.split(".")
    if len(parts) >= 3 and ".".join(parts[-2:]) in TWO_LABEL_SUFFIXES:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def _is_academic_domain(domain: str) -> bool:
    d = normalize_domain(domain)
    return bool(d.endswith(".edu") or ".edu." in d or d.endswith((".ac.uk", ".ac.in", ".ac.jp", ".ethz.ch", ".gov")))


def is_role_inbox(email: str | None) -> bool:
    if not email or "@" not in email:
        return False
    local = email.strip().lower().split("@")[0].split("+")[0]
    return local in PREFERRED_ROLE_INBOXES or local in IGNORED_GENERIC_PREFIXES


def is_hiring_team_inbox(email: str | None) -> bool:
    if not email or "@" not in email:
        return False
    local = email.strip().lower().split("@")[0].split("+")[0]
    return local in HIRING_TEAM_INBOXES


def is_non_operational_role(role_title: str | None) -> bool:
    r = (role_title or "").strip().lower()
    if not r:
        return False
    operational = (
        "cto", "ceo", "chief", "vp", "vice president", "head of",
        "director", "manager", "engineer", "lead", "architect",
        "recruiter", "recruiting", "talent", "hr", "human resources", "people",
    )
    non_op = (
        "board chair", "board member", "board director", "chairman", "chairwoman",
        "advisor", "adviser", "investor", "observer", "professor", "emeritus",
    )
    return any(k in r for k in non_op) and not any(op in r for op in operational)


def score_role_for_engineering_outreach(role_title: str | None) -> int:
    """Lower rank integer = higher priority for technical candidate outreach."""
    r = (role_title or "").strip().lower()
    if is_non_operational_role(r):
        return 5
    tech_exec = (
        "cto", "chief technology", "chief technical", "vp of eng", "vp eng",
        "vice president of eng", "head of eng", "head of ai", "chief ai",
        "chief scientist", "vp of ai",
    )
    tech_lead = (
        "engineering manager", "eng manager", "director of eng", "founding engineer",
        "lead engineer", "principal engineer", "staff engineer", "tech lead",
        "technical lead", "hiring manager",
    )
    founder_ceo = ("founder", "co-founder", "cofounder", "ceo", "chief executive")
    talent_hr = (
        "talent acquisition", "technical recruiter", "engineering recruiter", "recruiter",
        "recruiting", "head of talent", "talent partner", "talent lead",
        "head of people", "people operations", "people & talent", "human resources", "hr manager", "hr lead",
    )
    if any(k in r for k in tech_exec):
        return 0
    if any(k in r for k in tech_lead):
        return 1
    if any(k in r for k in founder_ceo):
        return 2
    if any(k in r for k in talent_hr) or r in ("hr", "talent", "people"):
        return 3
    return 4


def _email_domain_tier(email: str, company_website: str = "") -> int:
    """0 = aligned company domain, 1 = personal free/other domain, 2 = stale academic/institutional domain."""
    if not email or "@" not in email:
        return 3
    edom = normalize_domain(email.split("@")[-1])
    if _is_academic_domain(edom):
        comp_dom = normalize_domain(company_website)
        if not comp_dom or not _is_academic_domain(comp_dom):
            return 2
    if company_website:
        creg = _reg_domain(company_website)
        if creg and _reg_domain(edom) == creg:
            return 0
        return 1
    return 1 if edom in CONSUMER_FREE_DOMAINS else 0


def _name_matches_local_part(full_name: str | None, email: str) -> int:
    """0 if email local-part plausibly matches this contact's name or is a role alias; 1 if it looks like another person's first name."""
    if not email or "@" not in email or is_role_inbox(email):
        return 0
    parts = [re.sub(r"[^a-z]", "", p.lower()) for p in (full_name or "").split() if len(p) >= 2]
    if not parts:
        return 0
    local = re.sub(r"[^a-z]", "", email.split("@")[0].lower())
    if any(p[:3] in local for p in parts):
        return 0
    return 1


def contact_outreach_sort_key(contact: Any, company_website: str = "") -> tuple[int, int, int, int, int, int]:
    email = (getattr(contact, "email", None) or "").strip().lower()
    status = (getattr(contact, "email_verification_status", None) or "missing").strip().lower()
    role = getattr(contact, "role_title", None) or ""
    name = getattr(contact, "full_name", None) or ""
    non_op = 1 if is_non_operational_role(role) else 0
    dom_tier = _email_domain_tier(email, company_website) if email else 3
    if not email or status == "missing":
        email_tier = 4
    elif status == "verified" and not is_role_inbox(email) and dom_tier == 0:
        email_tier = 0
    elif status == "verified" and (dom_tier == 0 or not is_role_inbox(email)):
        # Company-domain founders@/careers@ (dom_tier=0) beats off-domain/academic emails (dom_tier>=1)
        email_tier = 1 if dom_tier == 0 else 2
    elif status == "unverified" and not is_role_inbox(email) and dom_tier == 0:
        email_tier = 2
    else:
        email_tier = 3
    return (
        non_op,
        email_tier,
        dom_tier,
        _name_matches_local_part(name, email),
        score_role_for_engineering_outreach(role),
        0 if email else 1,
    )


def rank_contacts_for_outreach(contacts: list[Any], company_website: str = "") -> list[Any]:
    return sorted(contacts, key=lambda c: contact_outreach_sort_key(c, company_website))


def compute_draft_conversion_score(
    *,
    fit_score: float | None,
    has_active_hiring: bool,
    contact_email: str | None,
    contact_email_status: str | None,
    contact_role: str | None,
) -> int:
    """Deterministic 0-100 lead conversion score combining fit, active hiring, personal inbox quality, and role."""
    fit_pts = max(0.0, min(100.0, float(fit_score if fit_score is not None else 50.0))) * 0.55
    hiring_pts = 18.0 if has_active_hiring else 0.0

    email = (contact_email or "").strip().lower()
    st = (contact_email_status or "missing").strip().lower()
    role_box = is_role_inbox(email)
    if email and st == "verified" and not role_box:
        email_pts = 17.0
    elif email and st == "unverified" and not role_box:
        email_pts = 9.0
    elif email and st == "verified" and role_box:
        email_pts = 6.0
    elif email:
        email_pts = 3.0
    else:
        email_pts = 0.0

    role_rank = score_role_for_engineering_outreach(contact_role)
    role_pts = {0: 10.0, 1: 9.0, 2: 8.0, 3: 7.0, 4: 4.0}.get(role_rank, 1.0)
    return int(round(min(100.0, fit_pts + hiring_pts + email_pts + role_pts)))
