from __future__ import annotations

from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import decrypt_secret, encrypt_secret
from app.models.platform import PromptVersion, SystemSetting
from app.services.policy_defaults import DEFAULT_WRITING_POLICY, DEFAULT_WRITING_SYSTEM_PROMPT


def get_setting_row(db: Session, key: str) -> SystemSetting | None:
    return db.execute(select(SystemSetting).where(SystemSetting.key == key)).scalar_one_or_none()


def upsert_setting(
    db: Session,
    *,
    key: str,
    category: str,
    value_json: dict[str, Any] | None = None,
    secret_plaintext: str | None = None,
    is_secret: bool = False,
    updated_by_user_id: str | None = None,
) -> SystemSetting:
    row = get_setting_row(db, key)
    if row is None:
        row = SystemSetting(key=key, category=category, is_secret=is_secret)
        db.add(row)
    row.category = category
    row.is_secret = is_secret
    row.updated_by_user_id = updated_by_user_id
    if is_secret:
        if secret_plaintext is not None:
            row.encrypted_value = encrypt_secret(secret_plaintext)
    else:
        row.value_json = value_json
    db.flush()
    return row


def get_gemini_runtime_config(db: Session) -> dict[str, Any]:
    env = get_settings()
    cfg_row = get_setting_row(db, "gemini_config")
    key_row = get_setting_row(db, "gemini_api_key")

    api_key = ""
    key_source = "unconfigured"
    if key_row and key_row.encrypted_value:
        try:
            api_key = decrypt_secret(key_row.encrypted_value)
            if api_key:
                key_source = "admin_settings"
        except ValueError:
            api_key = ""
    if not api_key and env.GEMINI_API_KEY:
        api_key = env.GEMINI_API_KEY
        key_source = "environment"

    stored = cfg_row.value_json if cfg_row and cfg_row.value_json else {}
    default_m = stored.get("default_model", env.GEMINI_DEFAULT_MODEL)
    return {
        "api_key": api_key,
        "api_key_configured": bool(api_key),
        "api_key_source": key_source,
        "default_model": default_m,
        "generation_model": stored.get("generation_model", env.GEMINI_GENERATION_MODEL),
        "evaluation_model": stored.get("evaluation_model", env.GEMINI_EVALUATION_MODEL),
        "research_model": stored.get("research_model", env.GEMINI_RESEARCH_MODEL),
        "fallback_model": stored.get("fallback_model", env.GEMINI_FALLBACK_MODEL),
        "temperature": float(stored.get("temperature", 0.2)),
        "max_output_tokens": int(stored.get("max_output_tokens", 4096)),
        "timeout_seconds": int(stored.get("timeout_seconds", env.GEMINI_TIMEOUT_SECONDS)),
        "requests_per_minute_limit": int(stored.get("requests_per_minute_limit", 60)),
        "enable_search_grounding": bool(stored.get("enable_search_grounding", True)),
        "enable_url_context": bool(stored.get("enable_url_context", True)),
    }


def get_research_runtime_config(db: Session) -> dict[str, Any]:
    row = get_setting_row(db, "research_config")
    stored = row.value_json if row and row.value_json else {}
    return {
        "search_provider": stored.get("search_provider", "gemini_google_search"),
        "daily_search_quota": int(stored.get("daily_search_quota", 500)),
        "max_companies_per_campaign": int(stored.get("max_companies_per_campaign", 50)),
    }


def get_active_writing_policy(db: Session) -> dict[str, Any]:
    pv = db.execute(
        select(PromptVersion)
        .where(PromptVersion.policy_name == "global_email_writing_policy", PromptVersion.is_active.is_(True))
        .order_by(PromptVersion.version_number.desc())
    ).scalars().first()
    if pv:
        merged = {**DEFAULT_WRITING_POLICY, **(pv.policy_config or {})}
        return {
            "version_id": pv.id,
            "version_number": pv.version_number,
            "system_prompt": pv.system_prompt,
            "change_notes": pv.change_notes,
            "updated_at": pv.updated_at,
            **merged,
        }
    return {
        "version_id": None,
        "version_number": 0,
        "system_prompt": DEFAULT_WRITING_SYSTEM_PROMPT,
        "change_notes": "Built-in default policy",
        "updated_at": None,
        **DEFAULT_WRITING_POLICY,
    }


def create_writing_policy_version(
    db: Session,
    *,
    system_prompt: str,
    policy_config: dict[str, Any],
    created_by_user_id: str | None,
    change_notes: str,
) -> PromptVersion:
    existing = db.execute(
        select(PromptVersion)
        .where(PromptVersion.policy_name == "global_email_writing_policy")
        .order_by(PromptVersion.version_number.desc())
    ).scalars().all()
    next_version = (existing[0].version_number + 1) if existing else 1
    for prev in existing:
        prev.is_active = False

    pv = PromptVersion(
        policy_name="global_email_writing_policy",
        version_number=next_version,
        is_active=True,
        system_prompt=system_prompt,
        policy_config=policy_config,
        created_by_user_id=created_by_user_id,
        change_notes=change_notes,
    )
    db.add(pv)
    db.flush()
    return pv
