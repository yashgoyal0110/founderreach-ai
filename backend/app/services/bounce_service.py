from __future__ import annotations

import imaplib
import re
from datetime import datetime, timedelta, timezone
from email import message_from_bytes
from email.message import Message
from email.utils import parseaddr
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.core.security import decrypt_secret
from app.models.contact import Contact
from app.models.delivery import Followup, SentEmail, SuppressionEntry
from app.models.email_integration import EmailIntegration
from app.services.email_providers.smtp import _decode_mime_words, infer_imap_host
from app.services.sending_service import is_email_suppressed

logger = get_logger(__name__)

EMAIL_ADDR_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
FINAL_RECIP_RE = re.compile(
    r"(?:Final-Recipient|Original-Recipient)\s*:\s*(?:rfc822\s*;\s*)?([^\s<>]+@[^\s<>]+)",
    re.IGNORECASE,
)
DELAY_MARKERS = ("will retry", "delivery delayed", "delayed mail", "still undelivered")
BOUNCE_SUBJECTS = (
    "delivery status notification", "undeliverable", "mail delivery failed",
    "returned mail", "delivery failure", "failure notice", "address not found",
)


SMTP_DIAG_RE = re.compile(r"\b(5\d\d[\s\-]+5\.\d+\.\d+[^\r\n]{0,110}|5\.\d+\.\d+[^\r\n]{0,110})", re.IGNORECASE)


def _decode_dsn_full_text(msg: Message, raw_bytes: bytes) -> str:
    chunks: list[str] = [raw_bytes.decode("utf-8", errors="ignore")]
    for part in msg.walk():
        for hdr in ("Final-Recipient", "Original-Recipient", "Diagnostic-Code", "Status"):
            if part.get(hdr):
                chunks.append(f"{hdr}: {part.get(hdr)}")
        payload = part.get_payload(decode=True)
        if payload:
            charset = part.get_content_charset() or "utf-8"
            chunks.append(payload.decode(charset, errors="ignore"))
    return "\n".join(chunks)


def extract_dsn_error_summary(raw_bytes: bytes) -> str:
    msg: Message = message_from_bytes(raw_bytes)
    txt = _decode_dsn_full_text(msg, raw_bytes)
    m = SMTP_DIAG_RE.search(txt)
    if m:
        cleaned = re.sub(r"\s+", " ", m.group(1)).strip().rstrip(".,;")
        return f"Hard bounce: {cleaned[:160]}"
    return "Hard bounce (5xx DSN detected via inbox sync)"


def extract_bounced_recipients_from_dsn(raw_bytes: bytes, known_recipients: set[str], own_email: str) -> set[str]:
    msg: Message = message_from_bytes(raw_bytes)
    subj = _decode_mime_words(msg.get("Subject", "")).lower()
    _, sender = parseaddr(_decode_mime_words(msg.get("From", "")))
    s_low = (sender or "").strip().lower()
    if not any(k in s_low for k in ("mailer-daemon@", "postmaster@")) and not any(k in subj for k in BOUNCE_SUBJECTS):
        return set()

    txt = _decode_dsn_full_text(msg, raw_bytes)
    low = txt.lower()
    if ("(delay)" in subj or any(m in low for m in DELAY_MARKERS)) and not re.search(r"\b5\.\d+\.\d+\b", low):
        return set()

    matched: set[str] = set()
    for hdr in msg.get_all("X-Failed-Recipients") or []:
        for e in EMAIL_ADDR_RE.findall(str(hdr)):
            if e.strip().lower() in known_recipients:
                matched.add(e.strip().lower())
    for m in FINAL_RECIP_RE.finditer(txt):
        el = m.group(1).strip().lower().rstrip(".,;>")
        if el in known_recipients:
            matched.add(el)
    if not matched:
        for e in EMAIL_ADDR_RE.findall(txt):
            el = e.strip().lower()
            if el != own_email and el in known_recipients:
                matched.add(el)
    return matched


def record_hard_bounce(db: Session, *, workspace_id: str, bounced_email: str, reason_note: str = "Hard bounce (DSN detected)") -> int:
    addr = bounced_email.strip().lower()
    if not addr:
        return 0
    sent_rows = db.execute(
        select(SentEmail).where(
            SentEmail.workspace_id == workspace_id,
            func.lower(SentEmail.recipient_email) == addr,
            SentEmail.delivery_status == "sent",
        )
    ).scalars().all()
    updated = 0
    for s in sent_rows:
        s.delivery_status = "bounced"
        s.error_message = reason_note[:500]
        updated += 1
        for fu in db.execute(select(Followup).where(Followup.sent_email_id == s.id, Followup.status == "scheduled")).scalars().all():
            fu.status = "cancelled_bounce"
            fu.cancel_reason = "Recipient address hard-bounced"
    if not is_email_suppressed(db, workspace_id, addr):
        db.add(SuppressionEntry(workspace_id=workspace_id, email=addr, reason="hard_bounce", source="bounce_detection"))
    for c in db.execute(select(Contact).where(Contact.workspace_id == workspace_id, func.lower(Contact.email) == addr, Contact.deleted_at.is_(None))).scalars().all():
        c.email_verification_status = "unverified"
    db.flush()
    return updated


def sync_bounces_for_integration(db: Session, integration: EmailIntegration) -> int:
    if integration.provider != "smtp":
        return 0
    host = infer_imap_host(integration.smtp_host, integration.imap_host)
    if not host or not integration.encrypted_smtp_password or host.endswith((".example.com", ".example", ".test")):
        return 0
    rows = db.execute(
        select(SentEmail.recipient_email, SentEmail.sent_at).where(
            SentEmail.workspace_id == integration.workspace_id,
            SentEmail.email_integration_id == integration.id,
            SentEmail.delivery_status == "sent",
        )
    ).all()
    if not rows:
        return 0

    known = {(r[0] or "").strip().lower() for r in rows if r[0]}
    dates = [r[1] for r in rows if r[1] is not None]
    base_since = integration.last_synced_at or (min(dates) if dates else (datetime.now(timezone.utc) - timedelta(days=14)))
    if base_since.tzinfo is None:
        base_since = base_since.replace(tzinfo=timezone.utc)
    imap_date = (base_since - timedelta(days=2)).strftime("%d-%b-%Y")
    own = (integration.email_address or "").strip().lower()

    found_reasons: dict[str, str] = {}
    try:
        with imaplib.IMAP4_SSL(host, integration.imap_port or 993, timeout=15) as imap:
            imap.login(integration.smtp_username or integration.email_address, decrypt_secret(integration.encrypted_smtp_password))
            imap.select("INBOX", readonly=True)
            st, data = imap.search(None, f'(SINCE "{imap_date}" (OR FROM "mailer-daemon" FROM "postmaster"))')
            if st != "OK" or not data or not data[0]:
                st, data = imap.search(None, f'(SINCE "{imap_date}" FROM "mailer-daemon")')
            nums = (data[0].split()[-60:]) if (st == "OK" and data and data[0]) else []
            for i in range(0, len(nums), 25):
                chunk = nums[i : i + 25]
                # Cap DSN download to first 16 KB (all 5xx diagnostic & Final-Recipient headers live in first 4-8 KB)
                _, items = imap.fetch(b",".join(chunk), "(BODY.PEEK[]<0.16384>)")
                for entry in items or []:
                    if isinstance(entry, tuple) and len(entry) >= 2 and isinstance(entry[1], (bytes, bytearray)):
                        rb = bytes(entry[1])
                        addrs = extract_bounced_recipients_from_dsn(rb, known, own)
                        if addrs:
                            summary = extract_dsn_error_summary(rb)
                            for a in addrs:
                                found_reasons[a] = summary
    except Exception as exc:
        logger.info("IMAP bounce scan skipped", extra={"extra_data": {"email": own, "error": str(exc)[:160]}})
        return 0

    return sum(
        1 for addr, reason in sorted(found_reasons.items())
        if record_hard_bounce(db, workspace_id=integration.workspace_id, bounced_email=addr, reason_note=reason) > 0
    )

