from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from sqlalchemy import DateTime, ForeignKey, Index, JSON, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin, utcnow

if TYPE_CHECKING:
    from app.models.contact import CandidateMatch, Contact


class Company(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "companies"
    __table_args__ = (
        UniqueConstraint("workspace_id", "campaign_id", "normalized_domain", name="uq_campaign_company_domain"),
        Index("ix_companies_workspace_campaign", "workspace_id", "campaign_id"),
    )

    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    campaign_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True)

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    website: Mapped[str] = mapped_column(String(512), nullable=False)
    normalized_domain: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    industry: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    stage: Mapped[str] = mapped_column(String(100), nullable=False, default="unknown")
    location: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    discovery_source_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    research_status: Mapped[str] = mapped_column(String(32), nullable=False, default="discovered")

    research: Mapped["CompanyResearch | None"] = relationship(back_populates="company", uselist=False, cascade="all, delete-orphan")
    evidence: Mapped[list["CompanyEvidence"]] = relationship(back_populates="company", cascade="all, delete-orphan")
    contacts: Mapped[list["Contact"]] = relationship(back_populates="company", cascade="all, delete-orphan")
    match: Mapped["CandidateMatch | None"] = relationship(back_populates="company", uselist=False, cascade="all, delete-orphan")


class CompanyResearch(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "company_research"

    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, unique=True)

    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    products: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    technical_direction: Mapped[str] = mapped_column(Text, nullable=False, default="")
    founding_team: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    recent_developments: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    careers_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    hiring_signals: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    engineering_challenges: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    verified_facts: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    unverified_claims: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    unknown_fields: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    researched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    company: Mapped["Company"] = relationship(back_populates="research")


class CompanyEvidence(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "company_evidence"
    __table_args__ = (Index("ix_company_evidence_company", "workspace_id", "company_id"),)

    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    source_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    source_title: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    extracted_claim: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="general")
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="verified")
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    company: Mapped["Company"] = relationship(back_populates="evidence")
