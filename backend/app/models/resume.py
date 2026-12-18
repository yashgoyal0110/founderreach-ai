from __future__ import annotations

from sqlalchemy import Boolean, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


class Resume(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "resumes"
    __table_args__ = (
        Index("ix_resumes_workspace_user", "workspace_id", "user_id"),
    )

    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_ext: Mapped[str] = mapped_column(String(16), nullable=False)
    content_type: Mapped[str] = mapped_column(String(128), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    checksum_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_uri: Mapped[str] = mapped_column(String(512), nullable=False)
    raw_extracted_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    extracted_links: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    parse_status: Mapped[str] = mapped_column(String(32), nullable=False, default="parsed")  # pending | parsed | failed
    parse_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    profile: Mapped["CandidateProfile | None"] = relationship(back_populates="resume", uselist=False, cascade="all, delete-orphan")


class CandidateProfile(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "candidate_profiles"
    __table_args__ = (
        Index("ix_candidate_profiles_workspace", "workspace_id", "user_id"),
    )

    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    resume_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False, unique=True)
    current_version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    profile_data: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    explicit_skills: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    inferred_skills: Mapped[list] = mapped_column(JSON, nullable=False, default=list)

    resume: Mapped["Resume"] = relationship(back_populates="profile")
    versions: Mapped[list["CandidateProfileVersion"]] = relationship(
        back_populates="candidate_profile",
        cascade="all, delete-orphan",
        order_by="CandidateProfileVersion.version_number.desc()",
    )


class CandidateProfileVersion(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "candidate_profile_versions"
    __table_args__ = (
        UniqueConstraint("candidate_profile_id", "version_number", name="uq_profile_version_num"),
        Index("ix_profile_versions_workspace", "workspace_id", "candidate_profile_id"),
    )

    workspace_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    candidate_profile_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("candidate_profiles.id", ondelete="CASCADE"), nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    profile_data: Mapped[dict] = mapped_column(JSON, nullable=False)
    explicit_skills: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    inferred_skills: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    change_source: Mapped[str] = mapped_column(String(32), nullable=False, default="ai_parse")  # ai_parse | manual_edit
    change_summary: Mapped[str | None] = mapped_column(String(500), nullable=True)

    candidate_profile: Mapped["CandidateProfile"] = relationship(back_populates="versions")
