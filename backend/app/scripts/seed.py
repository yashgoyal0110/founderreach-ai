from __future__ import annotations

import secrets
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.auth import Membership, User, Workspace
from app.models.platform import PromptVersion
from app.services.policy_defaults import DEFAULT_WRITING_POLICY, DEFAULT_WRITING_SYSTEM_PROMPT
from app.services.settings_service import create_writing_policy_version, get_setting_row, upsert_setting


def seed_platform() -> None:
    """Seeds non-sensitive default platform configuration, prompt version v1, and bootstrap Super Admin."""
    settings = get_settings()
    db = SessionLocal()
    try:
        # 1. Default Gemini and Research runtime settings (only seed if missing so admin edits persist across restarts)
        if get_setting_row(db, "gemini_config") is None:
            upsert_setting(
                db,
                key="gemini_config",
                category="gemini",
                value_json={
                    "default_model": settings.GEMINI_DEFAULT_MODEL,
                    "generation_model": settings.GEMINI_GENERATION_MODEL,
                    "evaluation_model": settings.GEMINI_EVALUATION_MODEL,
                    "research_model": settings.GEMINI_RESEARCH_MODEL,
                    "fallback_model": settings.GEMINI_FALLBACK_MODEL,
                    "temperature": 0.2,
                    "max_output_tokens": 4096,
                    "timeout_seconds": settings.GEMINI_TIMEOUT_SECONDS,
                    "requests_per_minute_limit": 60,
                    "enable_search_grounding": True,
                    "enable_url_context": True,
                },
            )
        if get_setting_row(db, "research_config") is None:
            upsert_setting(
                db,
                key="research_config",
                category="research",
                value_json={
                    "search_provider": "gemini_google_search",
                    "daily_search_quota": 500,
                    "max_companies_per_campaign": 50,
                },
            )

        # 2. Seed global writing policy v1 if none exists
        existing_pv = db.execute(
            select(PromptVersion).where(PromptVersion.policy_name == "global_email_writing_policy")
        ).scalars().first()
        if existing_pv is None:
            create_writing_policy_version(
                db,
                system_prompt=DEFAULT_WRITING_SYSTEM_PROMPT,
                policy_config=DEFAULT_WRITING_POLICY,
                created_by_user_id=None,
                change_notes="Initial default global writing policy",
            )

        # 3. Bootstrap Super Admin + full User Workspace account (idempotent)
        admin_email = settings.SEED_ADMIN_EMAIL.strip().lower()
        existing_admin = db.execute(select(User).where(func.lower(User.email) == admin_email)).scalar_one_or_none()
        if existing_admin is None:
            admin = User(
                email=admin_email,
                full_name=settings.SEED_ADMIN_NAME,
                password_hash=hash_password(settings.SEED_ADMIN_PASSWORD),
                role="super_admin",
                is_active=True,
                is_verified=True,
            )
            db.add(admin)
            db.flush()
            ws = Workspace(name=f"{settings.SEED_ADMIN_NAME}'s Workspace", slug=f"ws-{secrets.token_hex(4)}", owner_user_id=admin.id)
            db.add(ws)
            db.flush()
            db.add(Membership(user_id=admin.id, workspace_id=ws.id, role="owner"))
        else:
            existing_admin.role = "super_admin"
            existing_admin.is_active = True
            existing_admin.is_verified = True
            existing_admin.full_name = settings.SEED_ADMIN_NAME
            existing_admin.password_hash = hash_password(settings.SEED_ADMIN_PASSWORD)
            mem = db.execute(select(Membership).where(Membership.user_id == existing_admin.id)).scalars().first()
            if mem is None:
                ws = Workspace(name=f"{settings.SEED_ADMIN_NAME}'s Workspace", slug=f"ws-{secrets.token_hex(4)}", owner_user_id=existing_admin.id)
                db.add(ws)
                db.flush()
                db.add(Membership(user_id=existing_admin.id, workspace_id=ws.id, role="owner"))

        db.commit()
        print("Platform seed complete.")
    finally:
        db.close()


if __name__ == "__main__":
    seed_platform()
