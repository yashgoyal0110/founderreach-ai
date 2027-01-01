from __future__ import annotations

from datetime import datetime, timedelta, timezone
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

OUTLOOK_SCOPES = ["offline_access", "User.Read", "Mail.Send", "Mail.ReadWrite"]
GRAPH_BASE = "https://graph.microsoft.com/v1.0/me"


def is_outlook_configured() -> bool:
    s = get_settings()
    return bool(s.MICROSOFT_OAUTH_CLIENT_ID and s.MICROSOFT_OAUTH_CLIENT_SECRET)


def _ms_auth_base() -> str:
    return f"https://login.microsoftonline.com/{get_settings().MICROSOFT_OAUTH_TENANT_ID}/oauth2/v2.0"


def build_outlook_authorize_url(state: str) -> str:
    s = get_settings()
    if not is_outlook_configured():
        raise EmailProviderError("Microsoft Outlook OAuth credentials are not configured on this server.")
    params = {
        "client_id": s.MICROSOFT_OAUTH_CLIENT_ID,
        "response_type": "code",
        "redirect_uri": s.MICROSOFT_OAUTH_REDIRECT_URI,
        "response_mode": "query",
        "scope": " ".join(OUTLOOK_SCOPES),
        "state": state,
    }
    return f"{_ms_auth_base()}/authorize?{urlencode(params)}"


def exchange_outlook_code(code: str) -> tuple[OAuthTokenBundle, str]:
    s = get_settings()
    if not is_outlook_configured():
        raise EmailProviderError("Microsoft Outlook OAuth credentials are not configured.")
    with httpx.Client(timeout=20.0) as client:
        resp = client.post(
            f"{_ms_auth_base()}/token",
            data={
                "client_id": s.MICROSOFT_OAUTH_CLIENT_ID,
                "client_secret": s.MICROSOFT_OAUTH_CLIENT_SECRET,
                "code": code,
                "redirect_uri": s.MICROSOFT_OAUTH_REDIRECT_URI,
                "grant_type": "authorization_code",
                "scope": " ".join(OUTLOOK_SCOPES),
            },
        )
        if resp.status_code >= 400:
            raise EmailProviderError(f"Outlook OAuth exchange failed (HTTP {resp.status_code})", is_auth_error=True)
        tok = resp.json()
        access_token = tok["access_token"]
        me = client.get(GRAPH_BASE, headers={"Authorization": f"Bearer {access_token}"})
        if me.status_code >= 400:
            raise EmailProviderError("Unable to retrieve Microsoft Graph user profile", is_auth_error=True)
        me_json = me.json()
        email_address = me_json.get("mail") or me_json.get("userPrincipalName")
        bundle = OAuthTokenBundle(
            access_token=access_token,
            refresh_token=tok.get("refresh_token"),
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=int(tok.get("expires_in", 3600))),
            scopes=str(tok.get("scope", "")).split(),
        )
        return bundle, email_address


def refresh_outlook_token(refresh_token: str) -> OAuthTokenBundle:
    s = get_settings()
    if not is_outlook_configured():
        raise EmailProviderError("Microsoft Outlook OAuth credentials are not configured.", is_auth_error=True)
    with httpx.Client(timeout=20.0) as client:
        resp = client.post(
            f"{_ms_auth_base()}/token",
            data={
                "client_id": s.MICROSOFT_OAUTH_CLIENT_ID,
                "client_secret": s.MICROSOFT_OAUTH_CLIENT_SECRET,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
                "scope": " ".join(OUTLOOK_SCOPES),
            },
        )
        if resp.status_code >= 400:
            raise EmailProviderError("Outlook token refresh failed; please reconnect.", is_auth_error=True)
        tok = resp.json()
        return OAuthTokenBundle(
            access_token=tok["access_token"],
            refresh_token=tok.get("refresh_token", refresh_token),
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=int(tok.get("expires_in", 3600))),
        )


class OutlookProvider(BaseEmailProvider):
    def __init__(self, access_token: str) -> None:
        self._access_token = access_token

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._access_token}", "Content-Type": "application/json"}

    def _handle_error(self, resp: httpx.Response, op: str) -> None:
        if resp.status_code == 401:
            raise EmailProviderError(f"Outlook token expired during {op}", is_auth_error=True)
        if resp.status_code == 429:
            raise EmailProviderError(f"Microsoft Graph throttled {op}", is_quota_error=True)
        if resp.status_code >= 400:
            raise EmailProviderError(f"Microsoft Graph error during {op} (HTTP {resp.status_code})")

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
        to_list = [{"emailAddress": {"address": r.strip()}} for r in recipient_email.split(",") if r.strip()]
        msg_body: dict = {
            "subject": subject,
            "body": {"contentType": "Text", "content": body},
            "toRecipients": to_list or [{"emailAddress": {"address": recipient_email}}],
        }
        if cc_emails:
            msg_body["ccRecipients"] = [{"emailAddress": {"address": c.strip()}} for c in cc_emails if c and c.strip()]
        if bcc_emails:
            msg_body["bccRecipients"] = [{"emailAddress": {"address": b.strip()}} for b in bcc_emails if b and b.strip()]
        if reply_to_email and reply_to_email.strip():
            msg_body["replyTo"] = [{"emailAddress": {"address": reply_to_email.strip()}}]
        with httpx.Client(timeout=20.0) as client:
            draft_resp = client.post(
                f"{GRAPH_BASE}/messages",
                headers=self._headers(),
                json=msg_body,
            )
            self._handle_error(draft_resp, "create_message")
            msg_data = draft_resp.json()
            msg_id = msg_data["id"]
            conv_id = msg_data.get("conversationId")

            send_resp = client.post(f"{GRAPH_BASE}/messages/{msg_id}/send", headers=self._headers())
            self._handle_error(send_resp, "send_email")
            return SendEmailResult(provider_message_id=msg_id, provider_thread_id=conv_id)

    def create_draft(self, *, sender_email: str, recipient_email: str, subject: str, body: str) -> str:
        with httpx.Client(timeout=20.0) as client:
            resp = client.post(
                f"{GRAPH_BASE}/messages",
                headers=self._headers(),
                json={
                    "subject": subject,
                    "body": {"contentType": "Text", "content": body},
                    "toRecipients": [{"emailAddress": {"address": recipient_email}}],
                },
            )
            self._handle_error(resp, "create_draft")
            return resp.json()["id"]

    def fetch_replies(self, *, thread_ids: list[str], since: datetime | None = None) -> list[IncomingReply]:
        replies: list[IncomingReply] = []
        with httpx.Client(timeout=20.0) as client:
            for conv_id in thread_ids[:50]:
                resp = client.get(
                    f"{GRAPH_BASE}/messages",
                    headers=self._headers(),
                    params={"$filter": f"conversationId eq '{conv_id}'", "$top": 20},
                )
                if resp.status_code >= 400:
                    continue
                for msg in resp.json().get("value", []):
                    sender = msg.get("from", {}).get("emailAddress", {}).get("address", "").lower()
                    dt_raw = msg.get("receivedDateTime")
                    try:
                        received_at = datetime.fromisoformat(dt_raw.replace("Z", "+00:00")) if dt_raw else datetime.now(timezone.utc)
                    except Exception:
                        received_at = datetime.now(timezone.utc)
                    if since and received_at < since:
                        continue
                    replies.append(
                        IncomingReply(
                            provider_message_id=msg["id"],
                            provider_thread_id=conv_id,
                            sender_email=sender,
                            subject=msg.get("subject", ""),
                            body_snippet=msg.get("bodyPreview", ""),
                            received_at=received_at,
                        )
                    )
        return replies
