from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
from email.mime.text import MIMEText
from email.utils import formataddr, parseaddr, parsedate_to_datetime
from urllib.parse import urlencode

import httpx

from app.core.config import get_settings
from app.services.email_providers.base import (
    BaseEmailProvider,
    EmailProviderError,
    IncomingReply,
    OAuthTokenBundle,
    SendEmailResult,
)

GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/userinfo.email",
]
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_API_BASE = "https://gmail.googleapis.com/gmail/v1/users/me"


def is_gmail_configured() -> bool:
    s = get_settings()
    return bool(s.GOOGLE_OAUTH_CLIENT_ID and s.GOOGLE_OAUTH_CLIENT_SECRET)


def build_gmail_authorize_url(state: str) -> str:
    s = get_settings()
    if not is_gmail_configured():
        raise EmailProviderError("Gmail OAuth credentials are not configured on this server.")
    params = {
        "client_id": s.GOOGLE_OAUTH_CLIENT_ID,
        "redirect_uri": s.GOOGLE_OAUTH_REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(GMAIL_SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


def exchange_gmail_code(code: str) -> tuple[OAuthTokenBundle, str]:
    s = get_settings()
    if not is_gmail_configured():
        raise EmailProviderError("Gmail OAuth credentials are not configured.")
    with httpx.Client(timeout=20.0) as client:
        resp = client.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": s.GOOGLE_OAUTH_CLIENT_ID,
                "client_secret": s.GOOGLE_OAUTH_CLIENT_SECRET,
                "redirect_uri": s.GOOGLE_OAUTH_REDIRECT_URI,
                "grant_type": "authorization_code",
            },
        )
        if resp.status_code >= 400:
            raise EmailProviderError(f"Gmail OAuth exchange failed (HTTP {resp.status_code})", is_auth_error=True)
        tok = resp.json()
        access_token = tok["access_token"]
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(tok.get("expires_in", 3600)))
        profile = client.get(f"{GMAIL_API_BASE}/profile", headers={"Authorization": f"Bearer {access_token}"})
        if profile.status_code >= 400:
            raise EmailProviderError("Failed to fetch authorized Gmail identity", is_auth_error=True)
        bundle = OAuthTokenBundle(
            access_token=access_token,
            refresh_token=tok.get("refresh_token"),
            expires_at=expires_at,
            scopes=str(tok.get("scope", "")).split(),
        )
        return bundle, profile.json()["emailAddress"]


def refresh_gmail_token(refresh_token: str) -> OAuthTokenBundle:
    s = get_settings()
    if not is_gmail_configured():
        raise EmailProviderError("Gmail OAuth credentials are not configured.", is_auth_error=True)
    with httpx.Client(timeout=20.0) as client:
        resp = client.post(
            GOOGLE_TOKEN_URL,
            data={
                "client_id": s.GOOGLE_OAUTH_CLIENT_ID,
                "client_secret": s.GOOGLE_OAUTH_CLIENT_SECRET,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
        )
        if resp.status_code >= 400:
            raise EmailProviderError("Gmail token refresh failed; please reconnect.", is_auth_error=True)
        tok = resp.json()
        return OAuthTokenBundle(
            access_token=tok["access_token"],
            refresh_token=refresh_token,
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=int(tok.get("expires_in", 3600))),
        )


class GmailProvider(BaseEmailProvider):
    def __init__(self, access_token: str) -> None:
        self._access_token = access_token

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._access_token}", "Content-Type": "application/json"}

    def _build_raw(
        self,
        sender: str,
        recipient: str,
        subject: str,
        body: str,
        in_reply_to: str | None = None,
        *,
        sender_display_name: str | None = None,
        cc_emails: list[str] | None = None,
        bcc_emails: list[str] | None = None,
        reply_to_email: str | None = None,
        references_header: str | None = None,
    ) -> str:
        msg = MIMEText(body, "plain", "utf-8")
        msg["To"] = recipient
        msg["From"] = (
            formataddr((sender_display_name.strip(), sender))
            if sender_display_name and sender_display_name.strip()
            else sender
        )
        if cc_emails:
            msg["Cc"] = ", ".join(c.strip() for c in cc_emails if c and c.strip())
        if bcc_emails:
            msg["Bcc"] = ", ".join(b.strip() for b in bcc_emails if b and b.strip())
        if reply_to_email and reply_to_email.strip():
            msg["Reply-To"] = reply_to_email.strip()
        msg["Subject"] = subject
        if in_reply_to:
            msg["In-Reply-To"] = in_reply_to
            msg["References"] = (references_header or in_reply_to).strip()
        elif references_header and references_header.strip():
            msg["References"] = references_header.strip()
        return base64.urlsafe_b64encode(msg.as_bytes()).decode("utf-8")

    def _handle_error(self, resp: httpx.Response, op: str) -> None:
        if resp.status_code == 401:
            raise EmailProviderError(f"Gmail authentication expired during {op}", is_auth_error=True)
        if resp.status_code in (403, 429):
            raise EmailProviderError(f"Gmail API quota limit hit during {op}", is_quota_error=True)
        if resp.status_code >= 400:
            raise EmailProviderError(f"Gmail API error during {op} (HTTP {resp.status_code})")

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
        payload: dict[str, str] = {
            "raw": self._build_raw(
                sender_email,
                recipient_email,
                subject,
                body,
                in_reply_to_message_id,
                sender_display_name=sender_display_name,
                cc_emails=cc_emails,
                bcc_emails=bcc_emails,
                reply_to_email=reply_to_email,
                references_header=references_header,
            )
        }
        if thread_id:
            payload["threadId"] = thread_id
        with httpx.Client(timeout=20.0) as client:
            resp = client.post(f"{GMAIL_API_BASE}/messages/send", headers=self._headers(), json=payload)
            self._handle_error(resp, "send_email")
            data = resp.json()
            return SendEmailResult(provider_message_id=data["id"], provider_thread_id=data.get("threadId"))

    def create_draft(self, *, sender_email: str, recipient_email: str, subject: str, body: str) -> str:
        payload = {"message": {"raw": self._build_raw(sender_email, recipient_email, subject, body)}}
        with httpx.Client(timeout=20.0) as client:
            resp = client.post(f"{GMAIL_API_BASE}/drafts", headers=self._headers(), json=payload)
            self._handle_error(resp, "create_draft")
            return resp.json()["id"]

    def fetch_replies(self, *, thread_ids: list[str], since: datetime | None = None) -> list[IncomingReply]:
        replies: list[IncomingReply] = []
        with httpx.Client(timeout=20.0) as client:
            for tid in thread_ids[:50]:
                resp = client.get(f"{GMAIL_API_BASE}/threads/{tid}", headers=self._headers(), params={"format": "metadata"})
                if resp.status_code >= 400:
                    continue
                for msg in resp.json().get("messages", []):
                    headers = {h["name"].lower(): h["value"] for h in msg.get("payload", {}).get("headers", [])}
                    _, sender = parseaddr(headers.get("from", ""))
                    try:
                        received_at = parsedate_to_datetime(headers.get("date", ""))
                        if received_at.tzinfo is None:
                            received_at = received_at.replace(tzinfo=timezone.utc)
                    except Exception:
                        received_at = datetime.now(timezone.utc)
                    if since and received_at < since:
                        continue
                    replies.append(
                        IncomingReply(
                            provider_message_id=msg["id"],
                            provider_thread_id=tid,
                            sender_email=sender.lower(),
                            subject=headers.get("subject", ""),
                            body_snippet=msg.get("snippet", ""),
                            received_at=received_at,
                        )
                    )
        return replies
