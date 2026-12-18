from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin, utcnow

if TYPE_CHECKING:
    from app.models.research import Company


class Contact(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "contacts"
    __table_args__ = (Index("ix_contacts_workspace_company", "workspace_id", "company_id"),)

    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    campaign_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)

    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    role_title: Mapped[str] = mapped_column(String(200), nullable=False)
    linkedin_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    public_profile_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True, index=True)
    email_verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
    identity_verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unverified")

    company: Mapped["Company"] = relationship(back_populates="contacts")
    evidence: Mapped[list["ContactEvidence"]] = relationship(back_populates="contact", cascade="all, delete-orphan")


class ContactEvidence(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "contact_evidence"
    __table_args__ = (Index("ix_contact_evidence_contact", "workspace_id", "contact_id"),)

    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    contact_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False)
    source_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    source_title: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    extracted_claim: Mapped[str] = mapped_column(Text, nullable=False)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="verified")
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    contact: Mapped["Contact"] = relationship(back_populates="evidence")


class CandidateMatch(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "candidate_matches"
    __table_args__ = (
        UniqueConstraint("campaign_id", "company_id", name="uq_campaign_company_match"),
        Index("ix_candidate_matches_workspace_campaign", "workspace_id", "campaign_id"),
    )

    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    campaign_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False)
    company_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    candidate_profile_version_id: Mapped[str | None] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("candidate_profile_versions.id", ondelete="SET NULL"), nullable=True
    )

    fit_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    matching_skills: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    relevant_projects: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    experience_evidence: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    potential_contributions: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    gaps: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    reasoning: Mapped[str] = mapped_column(Text, nullable=False, default="")
    match_rank: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    company: Mapped["Company"] = relationship(back_populates="match")
