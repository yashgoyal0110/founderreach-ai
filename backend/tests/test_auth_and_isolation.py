from __future__ import annotations

from tests.conftest import (
    auth_headers,
    create_super_admin,
    make_synthetic_docx_bytes,
    register_user,
)


def test_auth_lifecycle_and_password_reset(client):
    reg = register_user(client, "alice@example.com", full_name="Alice Synthetic")
    token = reg["access_token"]
    assert reg["user"]["role"] == "user"

    # Protected route check
    me = client.get("/api/v1/auth/me", headers=auth_headers(token))
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"

    # Unauthenticated blocked (clear session cookies set during register)
    client.cookies.clear()
    unauth = client.get("/api/v1/auth/me")
    assert unauth.status_code == 401

    # Profile update
    upd = client.patch("/api/v1/auth/me", json={"full_name": "Alice Updated", "daily_send_limit": 15}, headers=auth_headers(token))
    assert upd.status_code == 200
    assert upd.json()["full_name"] == "Alice Updated"
    assert upd.json()["daily_send_limit"] == 15

    # Password reset flow
    req = client.post("/api/v1/auth/password-reset/request", json={"email": "alice@example.com"})
    assert req.status_code == 200
    reset_token = req.json()["dev_reset_token"]
    conf = client.post("/api/v1/auth/password-reset/confirm", json={"token": reset_token, "new_password": "NewStrongPassword99!"})
    assert conf.status_code == 200

    # Old password fails, new password succeeds
    bad = client.post("/api/v1/auth/login", json={"email": "alice@example.com", "password": "StrongPass123!"})
    assert bad.status_code == 401
    good = client.post("/api/v1/auth/login", json={"email": "alice@example.com", "password": "NewStrongPassword99!"})
    assert good.status_code == 200


def test_strict_multi_tenant_isolation(client):
    user_a = register_user(client, "tenant_a@example.com", full_name="Tenant A")
    user_b = register_user(client, "tenant_b@example.com", full_name="Tenant B")
    hdr_a = auth_headers(user_a["access_token"])
    hdr_b = auth_headers(user_b["access_token"])

    # Tenant A uploads a resume
    docx = make_synthetic_docx_bytes(["Tenant A Engineer", "tenant_a@example.com", "Skills: Go, Kubernetes, PostgreSQL"])
    res_a = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("tenant_a.docx", docx, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        headers=hdr_a,
    )
    assert res_a.status_code == 201
    resume_a_id = res_a.json()["id"]

    # Tenant A connects SMTP
    smtp_a = client.post(
        "/api/v1/integrations/smtp",
        json={
            "email_address": "sender_a@example.com",
            "smtp_host": "smtp.example.com",
            "smtp_port": 587,
            "smtp_username": "sender_a",
            "smtp_password": "super-secret-password",
        },
        headers=hdr_a,
    )
    assert smtp_a.status_code == 201
    # Ensure secret is NEVER returned in response
    assert "super-secret-password" not in smtp_a.text
    assert "encrypted_smtp_password" not in smtp_a.text

    # Tenant A creates campaign
    camp_a = client.post(
        "/api/v1/campaigns",
        json={
            "name": "Tenant A Campaign",
            "natural_language_prompt": "Find seed DevOps startups in US for Go backend roles",
            "resume_id": resume_a_id,
            "config": {"target_roles": ["Backend Engineer"], "industries": ["DevOps"], "geographies": ["US"]},
        },
        headers=hdr_a,
    )
    assert camp_a.status_code == 201
    camp_a_id = camp_a.json()["id"]

    # Tenant B CANNOT list or access Tenant A's resume, integrations, or campaigns
    assert client.get("/api/v1/resumes", headers=hdr_b).json() == []
    assert client.get(f"/api/v1/resumes/{resume_a_id}", headers=hdr_b).status_code == 404
    assert client.get("/api/v1/integrations", headers=hdr_b).json() == []
    assert client.get("/api/v1/campaigns", headers=hdr_b).json() == []
    assert client.get(f"/api/v1/campaigns/{camp_a_id}", headers=hdr_b).status_code == 404
    assert client.post(f"/api/v1/campaigns/{camp_a_id}/pause", headers=hdr_b).status_code == 404


def test_rbac_and_admin_privacy_boundary(client, db_session):
    regular = register_user(client, "regular@example.com", full_name="Regular User")
    admin = create_super_admin(db_session, client)

    # Regular user forbidden from admin routes
    assert client.get("/api/v1/admin/metrics", headers=auth_headers(regular["access_token"])).status_code == 403
    assert client.get("/api/v1/admin/users", headers=auth_headers(regular["access_token"])).status_code == 403

    # Super Admin can configure Gemini settings & writing policy (with secret never leaked back)
    upd = client.put(
        "/api/v1/admin/settings/gemini",
        json={
            "api_key": "AIzaSyntheticSecretKeyForTesting123456789",
            "default_model": "gemini-2.5-flash",
            "fallback_model": "gemini-2.0-flash",
            "temperature": 0.2,
            "max_output_tokens": 4096,
            "timeout_seconds": 60,
            "requests_per_minute_limit": 60,
            "enable_search_grounding": True,
            "enable_url_context": True,
        },
        headers=auth_headers(admin["access_token"]),
    )
    assert upd.status_code == 200
    assert upd.json()["api_key_configured"] is True
    assert "AIzaSyntheticSecretKeyForTesting123456789" not in upd.text

    # Admin metrics & users contain operational aggregates only, never private resume/email content
    users_resp = client.get("/api/v1/admin/users", headers=auth_headers(admin["access_token"]))
    assert users_resp.status_code == 200
    assert len(users_resp.json()) >= 2
    assert "raw_extracted_text" not in users_resp.text
    assert "encrypted_access_token" not in users_resp.text


def test_public_signup_blocked_when_disabled_and_admin_creates_user(client, db_session, monkeypatch):
    from app.core.config import get_settings

    admin = create_super_admin(db_session, client)
    admin_hdr = auth_headers(admin["access_token"])

    # Disable public registration -> /auth/register returns 403
    monkeypatch.setattr(get_settings(), "ALLOW_PUBLIC_REGISTRATION", False)
    blocked = client.post("/api/v1/auth/register", json={"email": "blocked@example.com", "password": "Password123!", "full_name": "Blocked User"})
    assert blocked.status_code == 403

    # Admin creates user directly
    created = client.post(
        "/api/v1/admin/users",
        json={"email": "invited@example.com", "password": "UserPass123!", "full_name": "Invited Builder", "role": "user", "daily_send_limit": 25},
        headers=admin_hdr,
    )
    assert created.status_code == 201, created.text
    assert created.json()["email"] == "invited@example.com"

    # Newly added user logs in and accesses their isolated workspace
    client.cookies.clear()
    logged = client.post("/api/v1/auth/login", json={"email": "invited@example.com", "password": "UserPass123!"})
    assert logged.status_code == 200
    uhdr = auth_headers(logged.json()["access_token"])
    assert client.get("/api/v1/auth/me", headers=uhdr).json()["full_name"] == "Invited Builder"
    assert client.get("/api/v1/analytics/overview", headers=uhdr).status_code == 200


def test_admin_change_user_password(client, db_session):
    regular = register_user(client, "member@example.com", full_name="Workspace Member")
    admin = create_super_admin(db_session, client)
    admin_hdr = auth_headers(admin["access_token"])
    regular_hdr = auth_headers(regular["access_token"])
    member_id = regular["user"]["id"]

    # Non-admin cannot change passwords via admin endpoint
    forbidden = client.post(f"/api/v1/admin/users/{member_id}/password", json={"new_password": "NewStrongPass1!"}, headers=regular_hdr)
    assert forbidden.status_code == 403

    # Short password rejected
    too_short = client.post(f"/api/v1/admin/users/{member_id}/password", json={"new_password": "short"}, headers=admin_hdr)
    assert too_short.status_code == 422

    # Super Admin changes member password
    changed = client.post(f"/api/v1/admin/users/{member_id}/password", json={"new_password": "UpdatedPass99!"}, headers=admin_hdr)
    assert changed.status_code == 200, changed.text
    assert changed.json()["status"] == "password_updated"
    assert changed.json()["email"] == "member@example.com"

    # Old password fails, new password succeeds
    client.cookies.clear()
    assert client.post("/api/v1/auth/login", json={"email": "member@example.com", "password": "Password123!"}).status_code == 401
    ok = client.post("/api/v1/auth/login", json={"email": "member@example.com", "password": "UpdatedPass99!"})
    assert ok.status_code == 200

    # Super Admin can also update their own password
    self_changed = client.post(f"/api/v1/admin/users/{admin['user']['id']}/password", json={"new_password": "AdminNewPass99!"}, headers=admin_hdr)
    assert self_changed.status_code == 200
    client.cookies.clear()
    assert client.post("/api/v1/auth/login", json={"email": admin["user"]["email"], "password": "AdminNewPass99!"}).status_code == 200


def test_user_access_token_login_and_rotation(client, db_session):
    admin = create_super_admin(db_session, client)
    admin_hdr = auth_headers(admin["access_token"])

    # Admin creates user -> receives a pasteable kst_... login token automatically
    created = client.post(
        "/api/v1/admin/users",
        json={"email": "tokenuser@example.com", "password": "TokenUserPass1!", "full_name": "Token User", "role": "user"},
        headers=admin_hdr,
    )
    assert created.status_code == 201, created.text
    uid = created.json()["id"]
    tok1 = created.json()["login_token"]
    assert tok1 and tok1.startswith("kst_")

    # User signs in using pasted token
    client.cookies.clear()
    tlog = client.post("/api/v1/auth/token-login", json={"token": tok1})
    assert tlog.status_code == 200, tlog.text
    assert tlog.json()["user"]["email"] == "tokenuser@example.com"
    assert client.get("/api/v1/auth/me", headers=auth_headers(tlog.json()["access_token"])).status_code == 200

    # Email & password login remains valid as default
    client.cookies.clear()
    plog = client.post("/api/v1/auth/login", json={"email": "tokenuser@example.com", "password": "TokenUserPass1!"})
    assert plog.status_code == 200

    # Invalid token rejected
    assert client.post("/api/v1/auth/token-login", json={"token": "kst_invalid_token_value_1234"}).status_code == 401

    # Admin rotates token -> old token fails (401), new token succeeds (200)
    rot = client.post(f"/api/v1/admin/users/{uid}/rotate-token", headers=admin_hdr)
    assert rot.status_code == 200
    tok2 = rot.json()["login_token"]
    assert tok2 and tok2 != tok1
    assert client.post("/api/v1/auth/token-login", json={"token": tok1}).status_code == 401
    assert client.post("/api/v1/auth/token-login", json={"token": tok2}).status_code == 200

