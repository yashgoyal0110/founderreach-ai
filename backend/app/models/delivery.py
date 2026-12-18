from __future__ import annotations

from datetime import datetime
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class SentEmail(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "sent_emails"
    __table_args__ = (
        UniqueConstraint("workspace_id", "campaign_id", "recipient_email", "sequence_step", name="uq_no_duplicate_send"),
        Index("ix_sent_emails_workspace_campaign", "workspace_id", "campaign_id"),
    )

    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    campaign_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True)
    email_draft_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), ForeignKey("email_drafts.id", ondelete="SET NULL"), nullable=True)
    contact_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True)
    email_integration_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), ForeignKey("email_integrations.id", ondelete="SET NULL"), nullable=True)

    sender_email: Mapped[str] = mapped_column(String(320), nullable=False)
    recipient_email: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    subject: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    sequence_step: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)

    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_message_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    provider_thread_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    delivery_status: Mapped[str] = mapped_column(String(32), nullable=False, default="sent")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class EmailReply(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "email_replies"
    __table_args__ = (
        UniqueConstraint("workspace_id", "provider_message_id", name="uq_workspace_reply_provider_msg"),
        Index("ix_email_replies_workspace_campaign", "workspace_id", "campaign_id"),
    )

    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    campaign_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True, index=True)
    sent_email_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("sent_emails.id", ondelete="CASCADE"), nullable=False, index=True)
    sender_email: Mapped[str] = mapped_column(String(320), nullable=False)
    subject: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    body_snippet: Mapped[str] = mapped_column(Text, nullable=False, default="")
    provider_message_id: Mapped[str] = mapped_column(String(255), nullable=False)
    provider_thread_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sentiment: Mapped[str] = mapped_column(String(32), nullable=False, default="neutral")
    is_opt_out: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Followup(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "followups"
    __table_args__ = (
        UniqueConstraint("sent_email_id", "step_number", name="uq_followup_sent_step"),
        Index("ix_followups_due", "status", "scheduled_for"),
    )

    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    campaign_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True)
    sent_email_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("sent_emails.id", ondelete="CASCADE"), nullable=False)
    step_number: Mapped[int] = mapped_column(Integer, nullable=False)
    subject: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="scheduled")
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)


class SuppressionEntry(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "suppression_list"
    __table_args__ = (UniqueConstraint("workspace_id", "email", name="uq_suppression_workspace_email"),)

    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    reason: Mapped[str] = mapped_column(String(64), nullable=False, default="opt_out")
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="user")
