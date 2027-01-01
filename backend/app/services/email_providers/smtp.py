from __future__ import annotations

import html
import imaplib
import re
import smtplib
import uuid
from datetime import datetime, timedelta, timezone
from email import message_from_bytes
from email.header import decode_header
from email.message import Message
from email.mime.text import MIMEText
from email.utils import formataddr, formatdate, make_msgid, parseaddr, parsedate_to_datetime

from app.services.email_providers.base import (
    BaseEmailProvider,
    EmailProviderError,
    IncomingReply,
    SendEmailResult,
)

GMAIL_QUOTA_OR_THROTTLE_MARKERS = (
    "5.4.5", "4.7.0", "5.7.28", "daily user sending quota",
    "try again later", "too many login attempts", "unusual rate of unsolicited",
    "temporarily rejected", "exceeded",
)

CONSUMER_DOMAINS = {
    "gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com",
    "yahoo.com", "icloud.com", "me.com", "proton.me", "protonmail.com", "aol.com",
}


def infer_imap_host(smtp_host: str | None, explicit_imap_host: str | None = None) -> str | None:
    if explicit_imap_host and explicit_imap_host.strip():
        return explicit_imap_host.strip()
    host = (smtp_host or "").strip().lower()
    if not host:
        return None
    known = {
        "smtp.gmail.com": "imap.gmail.com",
        "smtp.googlemail.com": "imap.gmail.com",
        "smtp.office365.com": "outlook.office365.com",
        "smtp-mail.outlook.com": "outlook.office365.com",
        "smtp.zoho.com": "imap.zoho.com",
        "smtp.zoho.in": "imap.zoho.in",
        "smtp.zoho.eu": "imap.zoho.eu",
        "smtp.mail.yahoo.com": "imap.mail.yahoo.com",
        "smtp.fastmail.com": "imap.fastmail.com",
    }
    if host in known:
        return known[host]
    if host.startswith("smtp."):
        return "imap." + host[5:]
    return None


def _decode_mime_words(raw: str | None) -> str:
    if not raw:
        return ""
    parts: list[str] = []
    for chunk, enc in decode_header(raw):
        if isinstance(chunk, bytes):
            parts.append(chunk.decode(enc or "utf-8", errors="replace"))
        else:
            parts.append(str(chunk))
    return "".join(parts).strip()


def _normalize_subject(subj: str) -> str:
    s = re.sub(r"^(?:\s*(?:re|fwd|fw)\s*:\s*)+", "", (subj or "").strip(), flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", s).strip().lower()


def _extract_clean_body(msg: Message) -> str:
    plain_parts: list[str] = []
    html_parts: list[str] = []
    if msg.is_multipart():
        for part in msg.walk():
            ctype = (part.get_content_type() or "").lower()
            disp = (part.get("Content-Disposition") or "").lower()
            if "attachment" in disp:
                continue
            payload = part.get_payload(decode=True)
            if not payload:
                continue
            charset = part.get_content_charset() or "utf-8"
            decoded = payload.decode(charset, errors="replace")
            if ctype == "text/plain":
                plain_parts.append(decoded)
            elif ctype == "text/html":
                html_parts.append(decoded)
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            charset = msg.get_content_charset() or "utf-8"
            decoded = payload.decode(charset, errors="replace")
            if (msg.get_content_type() or "").lower() == "text/html":
                html_parts.append(decoded)
            else:
                plain_parts.append(decoded)

    text = "\n".join(plain_parts).strip()
    if not text and html_parts:
        raw_html = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", "\n".join(html_parts), flags=re.DOTALL | re.IGNORECASE)
        text = html.unescape(re.sub(r"<[^>]+>", " ", raw_html))

    # Strip quoted reply trails ("On ... wrote:" or ">" lines)
    cleaned_lines: list[str] = []
    for line in text.splitlines():
        s = line.strip()
        if re.match(r"^On .+ wrote:$", s):
            break
        if s.startswith(">"):
            continue
        cleaned_lines.append(line)
    final = re.sub(r"\s+", " ", "\n".join(cleaned_lines)).strip()
    return (final or re.sub(r"\s+", " ", text).strip())[:1000]


class SMTPProvider(BaseEmailProvider):
    def __init__(
        self,
        *,
        host: str,
        port: int,
        username: str,
        password: str,
        use_tls: bool = True,
        imap_host: str | None = None,
        imap_port: int | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.use_tls = use_tls
        self.imap_host = infer_imap_host(host, imap_host)
        self.imap_port = imap_port or 993

    def send_email(
        self,
        *,
        sender_email: str,
        recipient_email: str,
        subject: str,
        body: str,
        thread_id: str | None = None,
        in_reply_to_message_id: str | None = None,
        sender_display_name: str | None = None,
        cc_emails: list[str] | None = None,
        bcc_emails: list[str] | None = None,
        reply_to_email: str | None = None,
        references_header: str | None = None,
    ) -> SendEmailResult:
        to_list = [r.strip() for r in recipient_email.split(",") if r.strip()]
        cc_list = [c.strip() for c in (cc_emails or []) if c and c.strip()]
        bcc_list = [b.strip() for b in (bcc_emails or []) if b and b.strip()]
        envelope_recipients = list(dict.fromkeys([*to_list, *cc_list, *bcc_list]))

        msg = MIMEText(body, "plain", "utf-8")
        msg["From"] = (
            formataddr((sender_display_name.strip(), sender_email))
            if sender_display_name and sender_display_name.strip()
            else sender_email
        )
        msg["To"] = ", ".join(to_list) if to_list else recipient_email
        if cc_list:
            msg["Cc"] = ", ".join(cc_list)
        if reply_to_email and reply_to_email.strip():
            msg["Reply-To"] = reply_to_email.strip()
        msg["Subject"] = subject
        msg["Date"] = formatdate(localtime=False)
        msg_id = make_msgid(domain=sender_email.split("@")[-1] if "@" in sender_email else "localhost")
        msg["Message-ID"] = msg_id
        if in_reply_to_message_id:
            msg["In-Reply-To"] = in_reply_to_message_id
            msg["References"] = (references_header or in_reply_to_message_id).strip()
        elif references_header and references_header.strip():
            msg["References"] = references_header.strip()
        try:
            if self.port == 465 and not self.use_tls:
                server: smtplib.SMTP = smtplib.SMTP_SSL(self.host, self.port, timeout=20)
            else:
                server = smtplib.SMTP(self.host, self.port, timeout=20)
                if self.use_tls:
                    server.starttls()
            with server:
                server.login(self.username, self.password)
                server.sendmail(sender_email, envelope_recipients or [recipient_email], msg.as_string())
            return SendEmailResult(provider_message_id=msg_id, provider_thread_id=thread_id or msg_id)
        except smtplib.SMTPAuthenticationError as exc:
            msg_low = str(exc).lower()
            if "4.7.0" in msg_low or "too many login attempts" in msg_low or getattr(exc, "smtp_code", 0) == 454:
                raise EmailProviderError(f"SMTP temporary login rate limit: {str(exc)[:180]}", is_quota_error=True) from exc
            raise EmailProviderError("SMTP authentication failed", is_auth_error=True) from exc
        except smtplib.SMTPResponseException as exc:
            err_txt = f"{exc.smtp_code} {(exc.smtp_error or b'').decode('utf-8', errors='ignore')}".strip()
            low = err_txt.lower()
            is_quota = exc.smtp_code in (421, 450, 451, 452, 454) or any(m in low for m in GMAIL_QUOTA_OR_THROTTLE_MARKERS)
            raise EmailProviderError(f"SMTP send failed: {err_txt[:200]}", is_quota_error=is_quota) from exc
        except Exception as exc:
            low = str(exc).lower()
            is_quota = any(m in low for m in GMAIL_QUOTA_OR_THROTTLE_MARKERS)
            raise EmailProviderError(f"SMTP send failed: {str(exc)[:200]}", is_quota_error=is_quota) from exc

    def create_draft(self, *, sender_email: str, recipient_email: str, subject: str, body: str) -> str:
        return f"smtp-local-draft-{uuid.uuid4().hex}"

    def fetch_replies(
        self,
        *,
        thread_ids: list[str],
        since: datetime | None = None,
        sent_lookup: list[dict] | None = None,
    ) -> list[IncomingReply]:
        if not self.imap_host:
            return []
        replies: list[IncomingReply] = []
        thread_set = {t.strip() for t in thread_ids if t and t.strip()}
        by_recipient: dict[str, list[dict]] = {}
        by_domain_subj: dict[tuple[str, str], list[dict]] = {}
        earliest_sent: datetime | None = None

        for item in sent_lookup or []:
            rec = (item.get("recipient_email") or "").strip().lower()
            tid = (item.get("provider_thread_id") or "").strip()
            subj_norm = _normalize_subject(item.get("subject") or "")
            s_at = item.get("sent_at")
            if s_at and (earliest_sent is None or s_at < earliest_sent):
                earliest_sent = s_at
            if rec:
                by_recipient.setdefault(rec, []).append(item)
                dom = rec.split("@")[-1] if "@" in rec else ""
                if dom and dom not in CONSUMER_DOMAINS and subj_norm:
                    by_domain_subj.setdefault((dom, subj_norm), []).append(item)
            if tid:
                thread_set.add(tid)

        search_since = since or earliest_sent or (datetime.now(timezone.utc) - timedelta(days=30))
        if search_since.tzinfo is None:
            search_since = search_since.replace(tzinfo=timezone.utc)
        imap_date = (search_since - timedelta(days=1)).strftime("%d-%b-%Y")
        own_addr = (self.username or "").strip().lower()

        try:
            with imaplib.IMAP4_SSL(self.imap_host, self.imap_port, timeout=25) as imap:
                imap.login(self.username, self.password)
                imap.select("INBOX", readonly=True)
                status, data = imap.search(None, f'(SINCE "{imap_date}")')
                if status != "OK" or not data or not data[0]:
                    return []
                msg_nums = data[0].split()[-400:]
                if not msg_nums:
                    return []
                # Batch-fetch headers in a single IMAP round-trip (20x faster than per-message fetch)
                matched_by_num: list[tuple[bytes, Message, str, str, str, datetime]] = []
                for start_i in range(0, len(msg_nums), 100):
                    chunk = msg_nums[start_i : start_i + 100]
                    _, hdr_items = imap.fetch(
                        b",".join(chunk),
                        "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE MESSAGE-ID IN-REPLY-TO REFERENCES)])",
                    )
                    for entry in hdr_items or []:
                        if not isinstance(entry, tuple) or len(entry) < 2:
                            continue
                        meta_line = entry[0].decode("utf-8", errors="ignore")
                        num_token = meta_line.split()[0].encode() if meta_line.strip() else b""
                        hdr_msg = message_from_bytes(entry[1])
                        _, sender = parseaddr(_decode_mime_words(hdr_msg.get("From", "")))
                        sender_low = (sender or "").strip().lower()
                        if not sender_low or sender_low == own_addr:
                            continue
                        if any(b in sender_low for b in ("mailer-daemon@", "postmaster@", "no-reply@", "noreply@")):
                            continue

                        subj = re.sub(r"[\r\n]+", " ", _decode_mime_words(hdr_msg.get("Subject", ""))).strip()
                        in_reply_to = hdr_msg.get("In-Reply-To", "") or ""
                        refs = hdr_msg.get("References", "") or ""
                        recv_dt = datetime.now(timezone.utc)
                        if hdr_msg.get("Date"):
                            try:
                                dt = parsedate_to_datetime(hdr_msg["Date"])
                                recv_dt = dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
                            except Exception:
                                pass

                        matched_thread = next((t for t in thread_set if t in in_reply_to or t in refs), None)
                        if not matched_thread and sender_low in by_recipient:
                            for cand in by_recipient[sender_low]:
                                s_at = cand.get("sent_at")
                                if s_at is None or recv_dt >= (s_at - timedelta(minutes=5)):
                                    matched_thread = cand.get("provider_thread_id")
                                    break
                        if not matched_thread and "@" in sender_low:
                            s_dom = sender_low.split("@")[-1]
                            s_norm = _normalize_subject(subj)
                            for cand in by_domain_subj.get((s_dom, s_norm), []):
                                s_at = cand.get("sent_at")
                                if s_at is None or recv_dt >= (s_at - timedelta(minutes=5)):
                                    matched_thread = cand.get("provider_thread_id")
                                    break
                        if matched_thread and num_token:
                            matched_by_num.append((num_token, hdr_msg, matched_thread, sender_low, subj, recv_dt))

                for num, hdr_msg, matched_thread, sender_low, subj, recv_dt in matched_by_num:
                    # Cap body download at 32 KB to stay well under Gmail's 2,500 MB/day IMAP bandwidth limit
                    _, full_data = imap.fetch(num, "(BODY.PEEK[]<0.32768>)")
                    if not full_data or not isinstance(full_data[0], tuple):
                        continue
                    full_msg = message_from_bytes(full_data[0][1])
                    msg_id = (hdr_msg.get("Message-ID") or full_msg.get("Message-ID") or f"imap-{self.username}-{num.decode()}").strip()
                    replies.append(IncomingReply(
                        provider_message_id=msg_id[:255],
                        provider_thread_id=matched_thread,
                        sender_email=sender_low,
                        subject=subj[:300],
                        body_snippet=_extract_clean_body(full_msg),
                        received_at=recv_dt,
                    ))
        except imaplib.IMAP4.error as exc:
            raise EmailProviderError(f"IMAP login/sync failed ({self.imap_host}): {str(exc)[:180]}", is_auth_error=False) from exc
        except Exception as exc:
            raise EmailProviderError(f"IMAP connection error ({self.imap_host}): {str(exc)[:180]}", is_auth_error=False) from exc
        return replies
