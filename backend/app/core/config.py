from __future__ import annotations

from functools import lru_cache
from typing import List
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    APP_NAME: str = "Kestrel"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    ALLOW_PUBLIC_REGISTRATION: bool = False
    API_V1_PREFIX: str = "/api/v1"
    BACKEND_URL: str = "http://localhost:8000"
    FRONTEND_URL: str = "http://localhost:3000"
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Security & Encryption
    JWT_SECRET_KEY: str = "dev-insecure-jwt-secret-change-in-production-64-chars-minimum"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 14
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: str = "lax"
    ENCRYPTION_MASTER_KEY: str = "dev-insecure-encryption-master-key-change-in-production"

    # Database
    DATABASE_URL: str = "postgresql+psycopg://outreach:outreach_dev_password@localhost:5432/outreach_platform"

    # Redis & Celery
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/1"

    # Object Storage
    STORAGE_BACKEND: str = "local"  # "s3" or "local"
    S3_ENDPOINT_URL: str = "http://localhost:9000"
    S3_ACCESS_KEY: str = "minioadmin"
    S3_SECRET_KEY: str = "minioadmin"
    S3_BUCKET_NAME: str = "outreach-resumes"
    S3_REGION: str = "us-east-1"
    LOCAL_STORAGE_PATH: str = "/tmp/outreach-storage"
    MAX_RESUME_UPLOAD_MB: int = 10

    # Gemini
    GEMINI_API_KEY: str = ""
    GEMINI_DEFAULT_MODEL: str = "gemini-3.8-flash"
    GEMINI_GENERATION_MODEL: str = "gemini-3.8-flash"
    GEMINI_EVALUATION_MODEL: str = "gemini-3.5-flash"
    GEMINI_RESEARCH_MODEL: str = "deep-research-preview-04-2026"
    GEMINI_FALLBACK_MODEL: str = "gemini-2.5-flash"
    GEMINI_TIMEOUT_SECONDS: int = 60
    GEMINI_MAX_RETRIES: int = 3

    # Gmail OAuth
    GOOGLE_OAUTH_CLIENT_ID: str = ""
    GOOGLE_OAUTH_CLIENT_SECRET: str = ""
    GOOGLE_OAUTH_REDIRECT_URI: str = "http://localhost:8000/api/v1/integrations/gmail/callback"

    # Microsoft Outlook OAuth
    MICROSOFT_OAUTH_CLIENT_ID: str = ""
    MICROSOFT_OAUTH_CLIENT_SECRET: str = ""
    MICROSOFT_OAUTH_TENANT_ID: str = "common"
    MICROSOFT_OAUTH_REDIRECT_URI: str = "http://localhost:8000/api/v1/integrations/outlook/callback"

    # Seed Admin
    SEED_ADMIN_EMAIL: str = "admin@founderreach.app"
    SEED_ADMIN_PASSWORD: str = "ChangeMeAdmin123!"
    SEED_ADMIN_NAME: str = "Platform Admin"

    # Operational Safeguards
    RATE_LIMIT_REQUESTS_PER_MINUTE: int = 120
    DEFAULT_DAILY_OUTREACH_LIMIT: int = 20
    MAX_DAILY_OUTREACH_LIMIT: int = 100
    MAX_CONCURRENT_CAMPAIGNS_PER_USER: int = 3
    MAX_EMAIL_REGENERATION_ATTEMPTS: int = 2

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @field_validator("MAX_EMAIL_REGENERATION_ATTEMPTS")
    @classmethod
    def clamp_regen_attempts(cls, v: int) -> int:
        return max(1, min(v, 3))


@lru_cache
def get_settings() -> Settings:
    return Settings()
