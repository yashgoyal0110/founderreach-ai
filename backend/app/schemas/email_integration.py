from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, EmailStr, Field


class SMTPConnectRequest(BaseModel):
    email_address: EmailStr
    display_name: str | None = Field(default=None, max_length=200)
    smtp_host: str = Field(min_length=2, max_length=255)
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str = Field(min_length=1, max_length=320)
    smtp_password: str = Field(min_length=1, max_length=512)
    smtp_use_tls: bool = True
    imap_host: str | None = Field(default=None, max_length=255)
    imap_port: int | None = Field(default=993, ge=1, le=65535)
    is_default: bool = True


class EmailIntegrationResponse(BaseModel):
    id: str
    provider: str
    email_address: str
    display_name: str | None
    status: str
    is_default: bool
    scopes: list[str]
    token_expires_at: datetime | None
    last_synced_at: datetime | None
    last_error: str | None
    created_at: datetime


class ProviderConfigStatus(BaseModel):
    provider: str
    configured: bool
    missing_env_vars: list[str] = Field(default_factory=list)
    setup_instructions: str = ""
