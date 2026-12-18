from __future__ import annotations

from typing import Any
from sqlalchemy.orm import Session

from app.core.logging import redact_value, request_id_ctx
from app.models.platform import AuditLog


def record_audit_log(
    db: Session,
    *,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    workspace_id: str | None = None,
    actor_user_id: str | None = None,
    ip_address: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    sanitized = redact_value("details", details or {})
    entry = AuditLog(
        workspace_id=workspace_id,
        actor_user_id=actor_user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        ip_address=ip_address,
        request_id=request_id_ctx.get(),
        details=sanitized if isinstance(sanitized, dict) else {},
    )
    db.add(entry)
    db.flush()
    return entry
