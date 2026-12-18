from __future__ import annotations

import imaplib
import smtplib
import uuid
from datetime import datetime, timezone
from email import message_from_bytes
from email.mime.text import MIMEText
from email.utils import make_msgid, parseaddr

from app.services.email_providers.base import (
    BaseEmailProvider,
    EmailProviderError,
    IncomingReply,
    SendEmailResult,
)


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
        self.imap_host = imap_host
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
    ) -> SendEmailResult:
        msg = MIMEText(body, "plain", "utf-8")
        msg["From"] = sender_email
        msg["To"] = recipient_email
        msg["Subject"] = subject
        msg_id = make_msgid(domain=sender_email.split("@")[-1] if "@" in sender_email else "localhost")
        msg["Message-ID"] = msg_id
        if in_reply_to_message_id:
            msg["In-Reply-To"] = in_reply_to_message_id
            msg["References"] = in_reply_to_message_id
        try:
            if self.port == 465 and not self.use_tls:
                server: smtplib.SMTP = smtplib.SMTP_SSL(self.host, self.port, timeout=20)
            else:
                server = smtplib.SMTP(self.host, self.port, timeout=20)
                if self.use_tls:
                    server.starttls()
            with server:
                server.login(self.username, self.password)
                server.sendmail(sender_email, [recipient_email], msg.as_string())
            return SendEmailResult(provider_message_id=msg_id, provider_thread_id=thread_id or msg_id)
        except smtplib.SMTPAuthenticationError as exc:
            raise EmailProviderError("SMTP authentication failed", is_auth_error=True) from exc
        except Exception as exc:
            raise EmailProviderError(f"SMTP send failed: {str(exc)[:200]}") from exc

    def create_draft(self, *, sender_email: str, recipient_email: str, subject: str, body: str) -> str:
        return f"smtp-local-draft-{uuid.uuid4().hex}"

    def fetch_replies(self, *, thread_ids: list[str], since: datetime | None = None) -> list[IncomingReply]:
        if not self.imap_host:
            return []
        replies: list[IncomingReply] = []
        try:
            with imaplib.IMAP4_SSL(self.imap_host, self.imap_port) as imap:
                imap.login(self.username, self.password)
                imap.select("INBOX")
                status, data = imap.search(None, "ALL")
                if status != "OK" or not data or not data[0]:
                    return []
                for num in data[0].split()[-50:]:
                    _, msg_data = imap.fetch(num, "(RFC822)")
                    if not msg_data or not isinstance(msg_data[0], tuple):
                        continue
                    parsed = message_from_bytes(msg_data[0][1])
                    in_reply_to = parsed.get("In-Reply-To", "")
                    refs = parsed.get("References", "")
                    matched_thread = next((t for t in thread_ids if t and (t in in_reply_to or t in refs)), None)
                    if not matched_thread:
                        continue
                    _, sender = parseaddr(parsed.get("From", ""))
                    replies.append(
                        IncomingReply(
                            provider_message_id=parsed.get("Message-ID") or f"imap-{num.decode()}",
                            provider_thread_id=matched_thread,
                            sender_email=sender.lower(),
                            subject=parsed.get("Subject", ""),
                            body_snippet=str(parsed.get_payload(decode=True) or b"")[:400],
                            received_at=datetime.now(timezone.utc),
                        )
                    )
        except Exception:
            return replies
        return replies
