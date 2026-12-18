from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, Field


class ExperienceEntry(BaseModel):
    company: str = ""
    role: str = ""
    start_date: str = ""
    end_date: str = ""
    description: str = ""
    technologies: list[str] = Field(default_factory=list)
    demonstrated_achievements: list[str] = Field(default_factory=list)


class EducationEntry(BaseModel):
    institution: str = ""
    degree: str = ""
    field_of_study: str = ""
    start_date: str = ""
    end_date: str = ""
    gpa: str = ""
    highlights: list[str] = Field(default_factory=list)


class ProjectEntry(BaseModel):
    name: str = ""
    description: str = ""
    technologies: list[str] = Field(default_factory=list)
    results: list[str] = Field(default_factory=list)
    relevant_links: list[str] = Field(default_factory=list)


class CandidateProfileSchema(BaseModel):
    name: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    professional_summary: str = ""
    experience: list[ExperienceEntry] = Field(default_factory=list)
    education: list[EducationEntry] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    explicit_skills: list[str] = Field(default_factory=list)
    inferred_skills: list[str] = Field(default_factory=list)
    projects: list[ProjectEntry] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    github_url: str = ""
    portfolio_url: str = ""
    linkedin_url: str = ""
    other_links: list[str] = Field(default_factory=list)


class CandidateProfileUpdateRequest(BaseModel):
    profile: CandidateProfileSchema
    change_summary: str | None = Field(default="Manual profile correction", max_length=500)


class ProfileVersionResponse(BaseModel):
    id: str
    version_number: int
    profile_data: dict
    explicit_skills: list[str]
    inferred_skills: list[str]
    change_source: str
    change_summary: str | None
    created_at: datetime


class ResumeResponse(BaseModel):
    id: str
    original_filename: str
    file_ext: str
    file_size_bytes: int
    version_number: int
    is_active: bool
    parse_status: str
    parse_error: str | None
    extracted_links: list[str]
    profile_id: str | None = None
    current_profile_version_id: str | None = None
    current_profile_version_number: int | None = None
    profile_data: dict | None = None
    explicit_skills: list[str] = Field(default_factory=list)
    inferred_skills: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
