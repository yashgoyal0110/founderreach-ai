from __future__ import annotations

import re
import secrets
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_secure_token,
    hash_password,
    sha256_hex,
    verify_password,
)
from app.models.auth import Membership, PasswordResetToken, User, Workspace
from app.schemas.auth import (
    AuthResponse,
    LoginRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    RegisterRequest,
    TokenLoginRequest,
    UserProfileUpdate,
    UserResponse,
)
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/auth", tags=["auth"])


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or "workspace"
    return f"{base}-{secrets.token_hex(4)}"


def _set_cookies(response: Response, access: str, refresh: str) -> None:
    s = get_settings()
    response.set_cookie("access_token", access, httponly=True, secure=s.COOKIE_SECURE, samesite=s.COOKIE_SAMESITE, max_age=s.ACCESS_TOKEN_EXPIRE_MINUTES * 60, path="/")
    response.set_cookie("refresh_token", refresh, httponly=True, secure=s.COOKIE_SECURE, samesite=s.COOKIE_SAMESITE, max_age=s.REFRESH_TOKEN_EXPIRE_DAYS * 86400, path="/")


def _to_user_resp(user: User, ws: Workspace) -> UserResponse:
    return UserResponse(
        id=user.id, email=user.email, full_name=user.full_name, role=user.role, is_active=user.is_active,
        timezone=user.timezone, daily_send_limit=user.daily_send_limit,
        workspace_id=ws.id, workspace_name=ws.name, created_at=user.created_at,
    )


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    if not get_settings().ALLOW_PUBLIC_REGISTRATION:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Public signup is disabled. Please ask an administrator to create your account.",
        )
    email = payload.email.strip().lower()
    if db.execute(select(User).where(func.lower(User.email) == email)).scalar_one_or_none():
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    user = User(email=email, full_name=payload.full_name.strip(), password_hash=hash_password(payload.password), role="user", is_active=True, last_login_at=datetime.now(timezone.utc))
    db.add(user)
    db.flush()
    ws_name = (payload.workspace_name or f"{user.full_name}'s Workspace").strip()
    ws = Workspace(name=ws_name, slug=_slugify(ws_name), owner_user_id=user.id)
    db.add(ws)
    db.flush()
    db.add(Membership(user_id=user.id, workspace_id=ws.id, role="owner"))
    record_audit_log(db, action="auth.register", resource_type="user", resource_id=user.id, workspace_id=ws.id, actor_user_id=user.id, ip_address=request.client.host if request.client else None)
    db.commit()
    access, refresh = create_access_token(user.id, ws.id, user.role), create_refresh_token(user.id, ws.id, user.role)
    _set_cookies(response, access, refresh)
    return AuthResponse(access_token=access, user=_to_user_resp(user, ws))


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.execute(select(User).where(func.lower(User.email) == email, User.deleted_at.is_(None))).scalar_one_or_none()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled.")
    mem = db.execute(select(Membership).where(Membership.user_id == user.id)).scalars().first()
    ws = db.get(Workspace, mem.workspace_id) if mem else None
    if not ws:
        raise HTTPException(status_code=403, detail="No active workspace found.")
    user.last_login_at = datetime.now(timezone.utc)
    record_audit_log(db, action="auth.login", resource_type="user", resource_id=user.id, workspace_id=ws.id, actor_user_id=user.id, ip_address=request.client.host if request.client else None)
    db.commit()
    access, refresh = create_access_token(user.id, ws.id, user.role), create_refresh_token(user.id, ws.id, user.role)
    _set_cookies(response, access, refresh)
    return AuthResponse(access_token=access, user=_to_user_resp(user, ws))


@router.post("/token-login", response_model=AuthResponse)
def token_login(payload: TokenLoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    raw = payload.token.strip()
    token_hash = sha256_hex(raw)
    user = db.execute(select(User).where(User.login_token_hash == token_hash, User.deleted_at.is_(None))).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=401, detail="Invalid access token.")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled.")
    mem = db.execute(select(Membership).where(Membership.user_id == user.id)).scalars().first()
    ws = db.get(Workspace, mem.workspace_id) if mem else None
    if not ws:
        raise HTTPException(status_code=403, detail="No active workspace found.")
    user.last_login_at = datetime.now(timezone.utc)
    record_audit_log(db, action="auth.token_login", resource_type="user", resource_id=user.id, workspace_id=ws.id, actor_user_id=user.id, ip_address=request.client.host if request.client else None)
    db.commit()
    access, refresh = create_access_token(user.id, ws.id, user.role), create_refresh_token(user.id, ws.id, user.role)
    _set_cookies(response, access, refresh)
    return AuthResponse(access_token=access, user=_to_user_resp(user, ws))


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie("access_token", path="/")
    response.delete_cookie("refresh_token", path="/")
    return {"status": "logged_out"}


@router.post("/refresh", response_model=AuthResponse)
def refresh_session(request: Request, response: Response, db: Session = Depends(get_db)):
    tok = request.cookies.get("refresh_token")
    if not tok:
        raise HTTPException(status_code=401, detail="Missing refresh token.")
    try:
        p = decode_token(tok)
        assert p.get("type") == "refresh"
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token.")
    user, ws = db.get(User, p["sub"]), db.get(Workspace, p["wid"])
    if not user or not user.is_active or not ws:
        raise HTTPException(status_code=401, detail="Session invalid.")
    access, new_ref = create_access_token(user.id, ws.id, user.role), create_refresh_token(user.id, ws.id, user.role)
    _set_cookies(response, access, new_ref)
    return AuthResponse(access_token=access, user=_to_user_resp(user, ws))


@router.get("/me", response_model=UserResponse)
def get_me(ctx: AuthContext = Depends(get_auth_context)):
    return _to_user_resp(ctx.user, ctx.workspace)


@router.patch("/me", response_model=UserResponse)
def update_profile(payload: UserProfileUpdate, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    if payload.full_name is not None:
        ctx.user.full_name = payload.full_name.strip()
    if payload.timezone is not None:
        ctx.user.timezone = payload.timezone.strip()
    if payload.daily_send_limit is not None:
        ctx.user.daily_send_limit = payload.daily_send_limit
    db.commit()
    return _to_user_resp(ctx.user, ctx.workspace)


@router.post("/password-reset/request")
def request_password_reset(payload: PasswordResetRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.execute(select(User).where(func.lower(User.email) == email, User.deleted_at.is_(None))).scalar_one_or_none()
    dev_token = None
    if user:
        raw = generate_secure_token(32)
        db.add(PasswordResetToken(user_id=user.id, token_hash=sha256_hex(raw), expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
        db.commit()
        if get_settings().ENVIRONMENT == "development":
            dev_token = raw
    resp = {"status": "ok", "message": "If an account exists, a password reset token has been created."}
    if dev_token:
        resp["dev_reset_token"] = dev_token
    return resp


@router.post("/password-reset/confirm")
def confirm_password_reset(payload: PasswordResetConfirm, db: Session = Depends(get_db)):
    row = db.execute(select(PasswordResetToken).where(PasswordResetToken.token_hash == sha256_hex(payload.token), PasswordResetToken.used_at.is_(None))).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=400, detail="Invalid or already used reset token.")
    exp = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="Reset token has expired.")
    user = db.get(User, row.user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    user.password_hash = hash_password(payload.new_password)
    row.used_at = datetime.now(timezone.utc)
    db.commit()
    return {"status": "password_updated"}
