from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, EmailStr, Field


class AdminGeminiSettingsUpdate(BaseModel):
    api_key: str | None = Field(default=None, description="Optional new Gemini API key; stored encrypted.")
    default_model: str = Field(min_length=2, max_length=128)
    generation_model: str | None = Field(default=None, min_length=2, max_length=128)
    evaluation_model: str | None = Field(default=None, min_length=2, max_length=128)
    research_model: str | None = Field(default=None, min_length=2, max_length=128)
    fallback_model: str = Field(min_length=2, max_length=128)
    temperature: float = Field(default=0.2, ge=0.0, le=1.5)
    max_output_tokens: int = Field(default=4096, ge=256, le=32768)
    timeout_seconds: int = Field(default=60, ge=10, le=300)
    requests_per_minute_limit: int = Field(default=60, ge=1, le=5000)
    enable_search_grounding: bool = True
    enable_url_context: bool = True


class AdminResearchSettingsUpdate(BaseModel):
    search_provider: str = Field(default="gemini_google_search", max_length=64)
    daily_search_quota: int = Field(default=500, ge=10, le=100000)
    max_companies_per_campaign: int = Field(default=50, ge=1, le=500)


class AdminWritingPolicyUpdate(BaseModel):
    system_prompt: str = Field(min_length=20, max_length=12000)
    min_word_count: int = Field(default=70, ge=30, le=200)
    max_word_count: int = Field(default=130, ge=60, le=300)
    forbidden_phrases: list[str] = Field(default_factory=list)
    disallow_em_dash: bool = True
    default_tone: str = "professional"
    min_accuracy_score: float = Field(default=75.0, ge=0, le=100)
    min_personalization_score: float = Field(default=70.0, ge=0, le=100)
    min_style_score: float = Field(default=75.0, ge=0, le=100)
    max_regeneration_attempts: int = Field(default=2, ge=1, le=3)
    change_notes: str = Field(default="Updated writing policy", max_length=500)


class AdminCreateUserRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=200)
    role: str = Field(default="user", pattern="^(user|super_admin)$")
    daily_send_limit: int = Field(default=20, ge=1, le=200)
    workspace_name: str | None = Field(default=None, max_length=200)


class AdminUserStatusUpdate(BaseModel):
    is_active: bool | None = None
    role: str | None = Field(default=None, pattern="^(user|super_admin)$")
    daily_send_limit: int | None = Field(default=None, ge=1, le=200)


class AdminChangePasswordRequest(BaseModel):
    new_password: str = Field(min_length=8, max_length=128)


class AdminUserSummary(BaseModel):
    id: str
    email: str
    full_name: str
    role: str
    is_active: bool
    daily_send_limit: int
    campaign_count: int
    sent_email_count: int
    total_tokens_used: int
    created_at: datetime
    last_login_at: datetime | None
    login_token: str | None = None
