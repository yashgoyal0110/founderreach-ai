from __future__ import annotations

import re
import secrets
import string
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

TRACKING_ALPHABET = string.ascii_lowercase + string.digits


def _parse_extra_params(extra_params: str | None) -> list[tuple[str, str]]:
    raw = (extra_params or "").strip().lstrip("?&")
    if not raw:
        return []
    if "=" not in raw:
        return [("ref", raw)]
    return [(k.strip(), v.strip()) for k, v in parse_qsl(raw, keep_blank_values=True) if k.strip() and k.strip() != "v"]


def append_resume_tracking_param(url: str, extra_params: str | None = None) -> str:
    """Appends optional user query params plus a unique random ?v=cm-XXXXX tracking param to a resume URL."""
    cleaned = (url or "").strip()
    if not cleaned:
        return ""
    code = "".join(secrets.choice(TRACKING_ALPHABET) for _ in range(5))
    parts = urlsplit(cleaned)
    extra_pairs = _parse_extra_params(extra_params)
    extra_keys = {k for k, _ in extra_pairs}
    query_pairs = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if k != "v" and k not in extra_keys
    ]
    query_pairs.extend(extra_pairs)
    query_pairs.append(("v", f"cm-{code}"))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query_pairs), parts.fragment))


def ensure_resume_tracking_in_body(body: str, base_resume_url: str | None, extra_params: str | None = None) -> str:
    """Ensures any plain base_resume_url in an email body has optional params + a unique v=cm-XXXXX query parameter."""
    if not body or not base_resume_url or not base_resume_url.strip():
        return body
    base = base_resume_url.strip()
    extra_pairs = _parse_extra_params(extra_params)
    has_tracking = bool(re.search(r"[?&]v=cm-[a-z0-9]{4,8}\b", body, re.IGNORECASE))
    has_all_extra = all(f"{k}=" in body for k, _ in extra_pairs)
    if has_tracking and has_all_extra:
        return body
    tracked = append_resume_tracking_param(base, extra_params=extra_params)
    # Replace existing Resume: <url> line if present, else replace base URL occurrence
    m = re.search(r"^Resume:\s*(\S+)\s*$", body, flags=re.MULTILINE)
    if m:
        return body[: m.start()] + f"Resume: {tracked}" + body[m.end() :]
    if base in body:
        return body.replace(base, tracked, 1)
    return body


def replace_resume_link_in_body(body: str, new_base_url: str, extra_params: str | None = None) -> str:
    """Replaces an existing Resume: <url> line (or appends one) with new_base_url + optional params + unique v=cm-XXXXX."""
    if not body or not new_base_url or not new_base_url.strip():
        return body
    tracked = append_resume_tracking_param(new_base_url.strip(), extra_params=extra_params)
    if re.search(r"^Resume:\s*\S+\s*$", body, flags=re.MULTILINE):
        return re.sub(r"^Resume:\s*\S+\s*$", f"Resume: {tracked}", body, count=1, flags=re.MULTILINE)
    return f"{body.rstrip()}\nResume: {tracked}"

SALUTATION_RE = re.compile(r"^(hi|hello|hey|dear)\s+[^,\n]{1,60}[,:]?\s*$", re.IGNORECASE)
INLINE_SALUTATION_RE = re.compile(r"^((?:hi|hello|hey|dear)\s+[A-Za-z][A-Za-z' .-]{0,35},)\s+", re.IGNORECASE)
CLOSING_LINE_RE = re.compile(
    r"^(best|best regards|regards|thanks|thank you|kind regards|warm regards|sincerely|cheers),?\s*$",
    re.IGNORECASE,
)
INLINE_CLOSING_RE = re.compile(
    r"\s+((?:best regards|kind regards|warm regards|thank you|best|regards|thanks|sincerely|cheers),)\s+(.+)$",
    re.IGNORECASE,
)


NEXT_WEEK_RE = re.compile(
    r"\b(?:(?:sometime|early|later|anytime)\s+)?next\s+week\b",
    re.IGNORECASE,
)


def sanitize_scheduling_phrases(text: str) -> str:
    """Replaces any 'next week' scheduling phrasing with 'this week or as per your availability'."""
    if not text:
        return ""

    def _repl(match: re.Match[str]) -> str:
        raw = match.group(0)
        return "This week or as per your availability" if raw[:1].isupper() else "this week or as per your availability"

    return NEXT_WEEK_RE.sub(_repl, text)


def _clean_text(text: str) -> str:
    if not text:
        return ""
    s = text.replace("\\r\\n", "\n").replace("\\n", "\n").replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"[ \t]+\n", "\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def _split_sentences(block: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z])", block.strip())
    return [p.strip() for p in parts if p.strip()]


def format_salutation_for_contact(*, recipient_name: str = "", company_name: str = "", recipient_email: str | None = None) -> str:
    local = (recipient_email or "").strip().lower().split("@")[0].split("+")[0] if recipient_email and "@" in recipient_email else ""
    if local in ("careers", "hiring", "jobs", "talent") and company_name.strip():
        return f"Hi {company_name.strip()} team,"
    first = (recipient_name or "").strip().split()[0] if (recipient_name or "").strip() else ""
    if first:
        return f"Hi {first},"
    if company_name.strip():
        return f"Hi {company_name.strip()} team,"
    return "Hi there,"


def swap_email_salutation(body: str, *, recipient_name: str = "", company_name: str = "", recipient_email: str | None = None) -> str:
    """Swaps the opening salutation line cleanly when switching a draft to another contact at the same company."""
    new_sal = format_salutation_for_contact(
        recipient_name=recipient_name,
        company_name=company_name,
        recipient_email=recipient_email,
    )
    text = sanitize_scheduling_phrases(_clean_text(body))
    if not text:
        return new_sal
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]
    if blocks and SALUTATION_RE.match(blocks[0].splitlines()[0].strip()):
        first_lines = blocks[0].splitlines()
        first_lines[0] = new_sal
        blocks[0] = "\n".join(first_lines)
        return "\n\n".join(blocks)
    return normalize_email_layout(f"{new_sal}\n\n{text}", recipient_name=recipient_name)


def normalize_email_layout(body: str, *, recipient_name: str = "", candidate_name: str = "") -> str:
    """
    Deterministically ensures clean business email formatting:
    Salutation

    Body paragraph 1

    Body paragraph 2 (and optional CTA paragraph)

    Closing,
    Candidate Name
    """
    text = sanitize_scheduling_phrases(_clean_text(body))
    if not text:
        return ""

    # Already has proper 3+ separated blocks (salutation, body, closing)
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]
    if len(blocks) >= 3 and SALUTATION_RE.match(blocks[0].splitlines()[0]):
        # Ensure closing line breaks cleanly before signature name if inline like "Best, Alex"
        last = blocks[-1]
        if "\n" not in last:
            m = re.match(
                r"^((?:best regards|kind regards|warm regards|thank you|best|regards|thanks|sincerely|cheers),)\s+(.+)$",
                last,
                re.IGNORECASE,
            )
            if m:
                blocks[-1] = f"{m.group(1)}\n{m.group(2).strip()}"
        return "\n\n".join(blocks)

    # Extract salutation
    salutation = ""
    rest = text
    first_line, _, remainder = text.partition("\n")
    if SALUTATION_RE.match(first_line.strip()):
        salutation = first_line.strip()
        if not salutation.endswith(","):
            salutation = salutation.rstrip(":") + ","
        rest = remainder.strip()
    else:
        m = INLINE_SALUTATION_RE.match(text)
        if m:
            salutation = m.group(1).strip()
            rest = text[m.end() :].strip()
        elif recipient_name:
            first = recipient_name.strip().split()[0]
            salutation = f"Hi {first},"

    # Extract closing + signature
    closing_block = ""
    lines = [ln.strip() for ln in rest.splitlines() if ln.strip()]
    if len(lines) >= 2 and CLOSING_LINE_RE.match(lines[-2]):
        cl = lines[-2].rstrip(",") + ","
        sig = lines[-1]
        closing_block = f"{cl}\n{sig}"
        rest = "\n".join(lines[:-2]).strip()
    else:
        m_close = INLINE_CLOSING_RE.search(rest)
        if m_close:
            cl = m_close.group(1).strip()
            sig = m_close.group(2).strip()
            closing_block = f"{cl}\n{sig}"
            rest = rest[: m_close.start()].strip()
        elif candidate_name:
            closing_block = f"Best,\n{candidate_name.strip()}"

    # Split body into crisp readable paragraphs if flat
    raw_paras = [p.strip() for p in re.split(r"\n\s*\n", rest) if p.strip()]
    paragraphs: list[str] = []
    if len(raw_paras) >= 2:
        paragraphs = raw_paras
    elif raw_paras:
        sents = _split_sentences(raw_paras[0])
        if len(sents) >= 4:
            # Opening (1 sentence), Middle (experience + contribution), CTA (last sentence)
            paragraphs = [sents[0], " ".join(sents[1:-1]), sents[-1]]
        elif len(sents) == 3:
            paragraphs = [sents[0], sents[1], sents[2]]
        elif len(sents) == 2:
            paragraphs = [sents[0], sents[1]]
        else:
            paragraphs = [raw_paras[0]]

    sections = [s for s in [salutation, *paragraphs, closing_block] if s]
    return "\n\n".join(sections)


def assemble_formatted_email(
    *,
    salutation: str = "",
    body_paragraphs: list[str] | None = None,
    closing: str = "",
    signature: str = "",
    fallback_body: str = "",
    recipient_name: str = "",
    candidate_name: str = "",
    resume_link_url: str | None = None,
    resume_link_params: str | None = None,
) -> str:
    paras = [sanitize_scheduling_phrases(_clean_text(p)) for p in (body_paragraphs or []) if p and p.strip()]
    if salutation.strip() and paras:
        sal = salutation.strip()
        if not sal.endswith(","):
            sal = sal.rstrip(":") + ","
        cl = (closing.strip() or "Best,").rstrip(",") + ","
        sig = signature.strip() or candidate_name.strip()
        sign_lines = [cl]
        if sig:
            sign_lines.append(sig)
        if resume_link_url and resume_link_url.strip():
            raw_link = resume_link_url.strip()
            existing_text = "\n".join(paras + sign_lines)
            if raw_link not in existing_text:
                sign_lines.append(f"Resume: {append_resume_tracking_param(raw_link, extra_params=resume_link_params)}")
            else:
                paras = [ensure_resume_tracking_in_body(p, raw_link, extra_params=resume_link_params) for p in paras]
                sign_lines = [ensure_resume_tracking_in_body(s, raw_link, extra_params=resume_link_params) for s in sign_lines]
        return "\n\n".join([sal, *paras, "\n".join(sign_lines)])
    formatted = normalize_email_layout(fallback_body, recipient_name=recipient_name, candidate_name=candidate_name)
    if resume_link_url and resume_link_url.strip():
        raw_link = resume_link_url.strip()
        if raw_link not in formatted:
            formatted = f"{formatted}\nResume: {append_resume_tracking_param(raw_link, extra_params=resume_link_params)}"
        else:
            formatted = ensure_resume_tracking_in_body(formatted, raw_link, extra_params=resume_link_params)
    return formatted


def validate_email_layout(body: str) -> list[str]:
    """Deterministically verifies Salutation -> Body paragraphs -> Closing layout."""
    violations: list[str] = []
    cleaned = _clean_text(body)
    blocks = [b.strip() for b in re.split(r"\n\s*\n", cleaned) if b.strip()]
    if len(blocks) < 3:
        violations.append(
            "Email must be formatted with blank lines separating Salutation, Body paragraphs, and Closing signature."
        )
        return violations
    if not SALUTATION_RE.match(blocks[0].splitlines()[0].strip()):
        violations.append("Email must begin with a proper salutation line (e.g., 'Hi <Name>,').")
    last_first_line = blocks[-1].splitlines()[0].strip()
    if not CLOSING_LINE_RE.match(last_first_line):
        violations.append("Email must end with a separated closing sign-off block (e.g., 'Best,\\n<Your Name>').")
    return violations
