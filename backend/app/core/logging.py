from __future__ import annotations

import contextvars
import json
import logging
import re
from datetime import datetime, timezone
from typing import Any

request_id_ctx: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")
campaign_id_ctx: contextvars.ContextVar[str] = contextvars.ContextVar("campaign_id", default="-")

SENSITIVE_KEYS = {
    "password",
    "password_hash",
    "access_token",
    "refresh_token",
    "token",
    "api_key",
    "authorization",
    "secret",
    "client_secret",
    "smtp_password",
    "raw_text",
    "resume_text",
    "email_body",
}

TOKEN_PATTERN = re.compile(r"(Bearer\s+[A-Za-z0-9\-_\.=]+|ya29\.[A-Za-z0-9\-_]+|AIza[0-9A-Za-z\-_]{35})")


def redact_value(key: str, value: Any) -> Any:
    if key.lower() in SENSITIVE_KEYS:
        return "[REDACTED]"
    if isinstance(value, str):
        return TOKEN_PATTERN.sub("[REDACTED_TOKEN]", value)
    if isinstance(value, dict):
        return {k: redact_value(k, v) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_value(key, item) for item in value]
    return value


class StructuredJsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": TOKEN_PATTERN.sub("[REDACTED_TOKEN]", record.getMessage()),
            "request_id": request_id_ctx.get(),
            "campaign_id": campaign_id_ctx.get(),
        }
        extra_data = getattr(record, "extra_data", None)
        if isinstance(extra_data, dict):
            payload["data"] = redact_value("data", extra_data)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(level: int = logging.INFO) -> None:
    root = logging.getLogger()
    root.setLevel(level)
    handler = logging.StreamHandler()
    handler.setFormatter(StructuredJsonFormatter())
    root.handlers = [handler]


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
