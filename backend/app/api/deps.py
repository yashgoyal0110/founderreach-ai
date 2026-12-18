from __future__ import annotations

from dataclasses import dataclass
import jwt
from fastapi import Cookie, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_token
from app.models.auth import Membership, User, Workspace


@dataclass
class AuthContext:
    user: User
    workspace: Workspace
    membership: Membership


def _extract_token(authorization: str | None, access_cookie: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1].strip()
    if access_cookie:
        return access_cookie.strip()
    return None


def get_auth_context(
    request: Request,
    db: Session = Depends(get_db),
    authorization: str | None = Header(default=None),
    access_token: str | None = Cookie(default=None),
) -> AuthContext:
    """
    Strictly derives user and workspace identity from the verified JWT session.
    Never trusts client-supplied user_id or workspace_id parameters.
    """
    raw_token = _extract_token(authorization, access_token)
    if not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    try:
        payload = decode_token(raw_token)
        if payload.get("type") != "access":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type.")
        user_id = payload["sub"]
        workspace_id = payload["wid"]
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired session token.")

    user = db.execute(
        select(User).where(User.id == user_id, User.deleted_at.is_(None))
    ).scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account inactive or not found.")

    membership = db.execute(
        select(Membership).where(Membership.user_id == user.id, Membership.workspace_id == workspace_id)
    ).scalar_one_or_none()
    workspace = db.execute(
        select(Workspace).where(Workspace.id == workspace_id, Workspace.deleted_at.is_(None))
    ).scalar_one_or_none()

    if membership is None or workspace is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Workspace access denied.")

    request.state.user_id = user.id
    request.state.workspace_id = workspace.id
    return AuthContext(user=user, workspace=workspace, membership=membership)


def require_super_admin(ctx: AuthContext = Depends(get_auth_context)) -> AuthContext:
    if ctx.user.role != "super_admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Super Admin privileges required.")
    return ctx
