from __future__ import annotations

from datetime import datetime
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class EmailDraft(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "email_drafts"
    __table_args__ = (
        Index("ix_email_drafts_workspace_campaign_status", "workspace_id", "campaign_id", "status"),
        Index(
            "uq_email_drafts_campaign_company_active",
            "campaign_id",
            "company_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
    )

    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    campaign_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    contact_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False, index=True)
    candidate_profile_version_id: Mapped[str | None] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("candidate_profile_versions.id", ondelete="SET NULL"), nullable=True
    )

    subject: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    word_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    suggested_cta: Mapped[str] = mapped_column(String(300), nullable=False, default="")

    personalization_evidence: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    candidate_evidence_refs: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    source_urls: Mapped[list] = mapped_column(JSON, nullable=False, default=list)

    audit_passed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    accuracy_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    personalization_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    relevance_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    style_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    audit_report: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    regeneration_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    status: Mapped[str] = mapped_column(String(32), nullable=False, default="AWAITING_APPROVAL", index=True)


class EmailApproval(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "email_approvals"
    __table_args__ = (Index("ix_email_approvals_draft", "workspace_id", "email_draft_id"),)

    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    email_draft_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("email_drafts.id", ondelete="CASCADE"), nullable=False)
    approved_by_user_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
