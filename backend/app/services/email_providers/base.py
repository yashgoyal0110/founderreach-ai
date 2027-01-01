from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime


class EmailProviderError(RuntimeError):
    def __init__(self, message: str, *, is_auth_error: bool = False, is_quota_error: bool = False) -> None:
        super().__init__(message)
        self.is_auth_error = is_auth_error
        self.is_quota_error = is_quota_error


@dataclass
class SendEmailResult:
    provider_message_id: str
    provider_thread_id: str | None = None
    raw_status: str = "sent"


@dataclass
class IncomingReply:
    provider_message_id: str
    provider_thread_id: str | None
    sender_email: str
    subject: str
    body_snippet: str
    received_at: datetime


@dataclass
class OAuthTokenBundle:
    access_token: str
    refresh_token: str | None = None
    expires_at: datetime | None = None
    scopes: list[str] = field(default_factory=list)


class BaseEmailProvider(ABC):
    @abstractmethod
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
        raise NotImplementedError

    @abstractmethod
    def create_draft(
        self,
        *,
        sender_email: str,
        recipient_email: str,
        subject: str,
        body: str,
    ) -> str:
        raise NotImplementedError

    @abstractmethod
    def fetch_replies(self, *, thread_ids: list[str], since: datetime | None = None) -> list[IncomingReply]:
        raise NotImplementedError
