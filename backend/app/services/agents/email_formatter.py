from __future__ import annotations

import re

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


def normalize_email_layout(body: str, *, recipient_name: str = "", candidate_name: str = "") -> str:
    """
    Deterministically ensures clean business email formatting:
    Salutation

    Body paragraph 1

    Body paragraph 2 (and optional CTA paragraph)

    Closing,
    Candidate Name
    """
    text = _clean_text(body)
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
) -> str:
    paras = [_clean_text(p) for p in (body_paragraphs or []) if p and p.strip()]
    if salutation.strip() and paras:
        sal = salutation.strip()
        if not sal.endswith(","):
            sal = sal.rstrip(":") + ","
        cl = (closing.strip() or "Best,").rstrip(",") + ","
        sig = signature.strip() or candidate_name.strip()
        sign_lines = [cl]
        if sig:
            sign_lines.append(sig)
        if resume_link_url and resume_link_url.strip() and resume_link_url.strip() not in "\n".join(paras + sign_lines):
            sign_lines.append(f"Resume: {resume_link_url.strip()}")
        return "\n\n".join([sal, *paras, "\n".join(sign_lines)])
    formatted = normalize_email_layout(fallback_body, recipient_name=recipient_name, candidate_name=candidate_name)
    if resume_link_url and resume_link_url.strip() and resume_link_url.strip() not in formatted:
        formatted = f"{formatted}\nResume: {resume_link_url.strip()}"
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
