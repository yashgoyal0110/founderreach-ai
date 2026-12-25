from __future__ import annotations

from datetime import datetime
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, JSON, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.job import BackgroundJob  # noqa: F401


class Campaign(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "campaigns"
    __table_args__ = (Index("ix_campaigns_workspace_status", "workspace_id", "status"),)

    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(240), nullable=False)
    natural_language_prompt: Mapped[str] = mapped_column(Text, nullable=False)

    resume_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True)
    candidate_profile_version_id: Mapped[str | None] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("candidate_profile_versions.id", ondelete="SET NULL"), nullable=True
    )
    email_integration_id: Mapped[str | None] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("email_integrations.id", ondelete="SET NULL"), nullable=True
    )

    status: Mapped[str] = mapped_column(String(40), nullable=False, default="PENDING", index=True)
    previous_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    progress_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    auto_send_authorized: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    followups_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    followup_delay_days: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    max_followups: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    daily_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    target_company_count: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    include_resume_link: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    resume_link_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    resume_link_params: Mapped[str | None] = mapped_column(String(255), nullable=True)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    config: Mapped["CampaignConfigModel | None"] = relationship(back_populates="campaign", uselist=False, cascade="all, delete-orphan")


class CampaignConfigModel(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "campaign_configs"

    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    campaign_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, unique=True)

    target_roles: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    industries: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    technologies: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    geographies: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    company_stages: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    target_contacts: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    employment_types: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    remote_preference: Mapped[str] = mapped_column(String(64), nullable=False, default="any")
    experience_level: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    daily_outreach_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    email_tone: Mapped[str] = mapped_column(String(64), nullable=False, default="professional")
    email_length: Mapped[str] = mapped_column(String(64), nullable=False, default="concise")
    custom_instructions: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    exclusion_criteria: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    clarification_questions: Mapped[list] = mapped_column(JSON, nullable=False, default=list)

    campaign: Mapped["Campaign"] = relationship(back_populates="config")
