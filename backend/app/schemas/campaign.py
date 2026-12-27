from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, Field


class CampaignConfigSchema(BaseModel):
    target_roles: list[str] = Field(default_factory=list)
    industries: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    geographies: list[str] = Field(default_factory=list)
    company_stages: list[str] = Field(default_factory=list)
    target_contacts: list[str] = Field(
        default_factory=lambda: [
            "CTO", "CEO", "Founder", "VP Engineering", "Head of Engineering",
            "Head of AI", "Engineering Manager", "Founding Engineer",
            "Hiring Manager", "Talent Acquisition",
        ]
    )
    employment_types: list[str] = Field(default_factory=list)
    remote_preference: str = "any"
    experience_level: str = ""
    daily_outreach_limit: int = Field(default=20, ge=1, le=100)
    email_tone: str = "professional"
    email_length: str = "concise"
    custom_instructions: list[str] = Field(default_factory=list)
    exclusion_criteria: list[str] = Field(default_factory=list)
    clarification_questions: list[str] = Field(default_factory=list)


class InterpretCampaignRequest(BaseModel):
    prompt: str = Field(min_length=10, max_length=4000)


class RefinePromptRequest(BaseModel):
    prompt: str = Field(min_length=5, max_length=4000)
    resume_id: str | None = None


class RefinePromptResponse(BaseModel):
    original_prompt: str
    refined_prompt: str
    improvements: list[str] = Field(default_factory=list)


class InterpretCampaignResponse(BaseModel):
    original_prompt: str
    suggested_name: str
    config: CampaignConfigSchema
    needs_clarification: bool = False
    clarification_questions: list[str] = Field(default_factory=list)


class CampaignCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=240)
    natural_language_prompt: str = Field(min_length=10, max_length=4000)
    resume_id: str | None = None
    email_integration_id: str | None = None
    config: CampaignConfigSchema
    auto_send_authorized: bool = False
    followups_enabled: bool = False
    followup_delay_days: int = Field(default=4, ge=1, le=30)
    max_followups: int = Field(default=0, ge=0, le=5)
    daily_limit: int = Field(default=20, ge=1, le=100)
    target_company_count: int = Field(default=10, ge=1, le=500)
    include_resume_link: bool = False
    resume_link_url: str | None = Field(default=None, max_length=1024)
    resume_link_params: str | None = Field(default=None, max_length=255)
    launch_immediately: bool = False


class CampaignUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=240)
    natural_language_prompt: str | None = Field(default=None, min_length=10, max_length=4000)
    email_integration_id: str | None = None
    config: CampaignConfigSchema | None = None
    auto_send_authorized: bool | None = None
    followups_enabled: bool | None = None
    followup_delay_days: int | None = Field(default=None, ge=1, le=30)
    max_followups: int | None = Field(default=None, ge=0, le=5)
    daily_limit: int | None = Field(default=None, ge=1, le=100)
    target_company_count: int | None = Field(default=None, ge=1, le=500)
    include_resume_link: bool | None = None
    resume_link_url: str | None = Field(default=None, max_length=1024)
    resume_link_params: str | None = Field(default=None, max_length=255)
    apply_resume_link_to_unsent: bool = False


class CampaignResponse(BaseModel):
    id: str
    name: str
    natural_language_prompt: str
    resume_id: str | None
    candidate_profile_version_id: str | None
    email_integration_id: str | None
    status: str
    progress_percent: int
    auto_send_authorized: bool
    followups_enabled: bool
    followup_delay_days: int
    max_followups: int
    daily_limit: int
    target_company_count: int
    include_resume_link: bool = False
    resume_link_url: str | None = None
    resume_link_params: str | None = None
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    config: CampaignConfigSchema | None = None
    stats: dict = Field(default_factory=dict)


class BackgroundJobResponse(BaseModel):
    id: str
    campaign_id: str | None
    job_type: str
    stage: str
    status: str
    attempts: int
    max_attempts: int
    progress_message: str | None
    logs: list[dict]
    error_message: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
