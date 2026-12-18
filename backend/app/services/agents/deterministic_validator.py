from __future__ import annotations

import re
from typing import Any

from app.core.security import sha256_hex
from app.services.agents.email_formatter import validate_email_layout

EM_DASH_PATTERN = re.compile(r"(\u2014|\u2013|--)")


def compute_email_content_hash(subject: str, body: str) -> str:
    normalized = re.sub(r"\s+", " ", f"{subject.strip().lower()}||{body.strip().lower()}")
    return sha256_hex(normalized)


def count_words(text: str) -> int:
    return len(re.findall(r"\b[\w'-]+\b", text or ""))


def run_deterministic_email_checks(
    *,
    subject: str,
    body: str,
    personalization_evidence: list[dict[str, Any]],
    candidate_experience_references: list[str],
    verified_company_urls: set[str],
    contact_email_status: str,
    existing_content_hashes: set[str],
    policy: dict[str, Any],
) -> dict[str, Any]:
    """Deterministic validation layer. LLM scores never override these checks."""
    violations: list[str] = []
    warnings: list[str] = []
    full_text = f"{subject}\n{body}"
    lowered = full_text.lower()

    if not subject.strip():
        violations.append("Missing email subject.")
    if not body.strip():
        violations.append("Missing email body.")
    else:
        violations.extend(validate_email_layout(body))

    if policy.get("disallow_em_dash", True) and EM_DASH_PATTERN.search(full_text):
        violations.append("Contains forbidden em dash or double hyphen punctuation.")

    for phrase in policy.get("forbidden_phrases", []):
        if phrase and phrase.lower() in lowered:
            violations.append(f"Contains forbidden generic phrase: '{phrase}'.")

    wc = count_words(body)
    min_w = int(policy.get("min_word_count", 70))
    max_w = int(policy.get("max_word_count", 130))
    if wc < min_w:
        violations.append(f"Email body too short ({wc} words; minimum is {min_w}).")
    elif wc > max_w:
        violations.append(f"Email body too long ({wc} words; maximum is {max_w}).")

    valid_sources = [
        ev.get("source_url", "")
        for ev in personalization_evidence
        if isinstance(ev, dict) and str(ev.get("source_url", "")).startswith(("http://", "https://"))
    ]
    if not valid_sources:
        violations.append("Missing personalization evidence with a valid source URL.")
    elif verified_company_urls and not any(url in verified_company_urls for url in valid_sources):
        violations.append("Personalization evidence URL does not match any verified company research source.")

    if not candidate_experience_references:
        violations.append("Missing explicit resume evidence references supporting candidate claims.")

    content_hash = compute_email_content_hash(subject, body)
    if content_hash in existing_content_hashes:
        violations.append("Duplicate email content detected within workspace.")

    if contact_email_status != "verified":
        warnings.append(
            f"Recipient email status is '{contact_email_status}' (not verified); verify before sending."
        )

    return {
        "passed": len(violations) == 0,
        "word_count": wc,
        "content_hash": content_hash,
        "violations": violations,
        "warnings": warnings,
    }
