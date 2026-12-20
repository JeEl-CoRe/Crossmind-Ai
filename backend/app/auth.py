"""JWT authentication, bcrypt password hashing, account registration, and RBAC (dedicated auth DB)."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Literal

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.app.db.auth_db import AuthUser, get_auth_db, record_auth_event

Role = Literal["detective", "supervisor", "auditor", "admin"]
SelfRegisterRole = Literal["detective", "supervisor", "auditor"]
VALID_ROLES: tuple[str, ...] = ("detective", "supervisor", "auditor", "admin")
SELF_REGISTER_ROLES: tuple[str, ...] = ("detective", "supervisor", "auditor")

ROLE_PERMISSIONS: dict[str, list[str]] = {
    "detective": ["cases:write", "statements:write", "analyze:run", "flags:review", "chat:ask", "brief:export"],
    "supervisor": [
        "cases:write",
        "statements:write",
        "analyze:run",
        "flags:review",
        "chat:ask",
        "brief:export",
        "audit:read",
    ],
    "auditor": ["cases:read", "flags:read", "chat:ask", "brief:export", "audit:read"],
    "admin": [
        "cases:write",
        "statements:write",
        "analyze:run",
        "flags:review",
        "chat:ask",
        "brief:export",
        "audit:read",
        "users:manage",
    ],
}

_USERNAME_RE = re.compile(r"^[a-zA-Z0-9._-]{3,64}$")
_bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))


def serialize_user(user: AuthUser) -> dict[str, object]:
    return {
        "id": user.id,
        "username": user.username,
        "badge_number": user.badge_number,
        "full_name": user.full_name,
        "department": user.department,
        "role": user.role,
        "permissions": ROLE_PERMISSIONS.get(user.role, []),
    }


def create_access_token(
    user: AuthUser,
    *,
    secret: str | None = None,
    expire_minutes: int | None = None,
) -> str:
    settings = get_settings()
    key = secret or settings.jwt_secret
    exp = datetime.now(UTC) + timedelta(minutes=expire_minutes or settings.jwt_expire_minutes)
    payload = {
        "sub": user.username,
        "uid": user.id,
        "role": user.role,
        "badge": user.badge_number,
        "exp": exp,
    }
    return jwt.encode(payload, key, algorithm="HS256")


def decode_access_token(token: str, *, secret: str | None = None) -> dict[str, object]:
    key = secret or get_settings().jwt_secret
    try:
        return jwt.decode(token, key, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
        ) from exc


def register_account(
    auth_db: Session,
    *,
    username: str,
    password: str,
    full_name: str,
    role: str,
    badge_number: str = "",
    department: str = "Forensics Division",
) -> AuthUser:
    """Create a new user account with an assigned RBAC role in the dedicated auth DB."""
    clean_user = username.strip().lower()
    if not _USERNAME_RE.match(clean_user):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username must be 3–64 characters using letters, numbers, '.', '_', or '-'.",
        )
    if len(password) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 6 characters long.",
        )
    clean_role = role.strip().lower()
    if clean_role not in SELF_REGISTER_ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Role '{role}' cannot be self-registered. Choose one of: {', '.join(SELF_REGISTER_ROLES)}.",
        )

    existing = auth_db.query(AuthUser).filter(AuthUser.username == clean_user).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Username '{clean_user}' is already registered.",
        )

    clean_badge = badge_number.strip() or f"{clean_role[:3].upper()}-{auth_db.query(AuthUser).count() + 101}"
    user = AuthUser(
        username=clean_user,
        full_name=full_name.strip(),
        badge_number=clean_badge,
        department=department.strip() or "Forensics Division",
        role=clean_role,
        password_hash=hash_password(password),
        is_active=True,
        last_login_at=datetime.now(UTC),
    )
    auth_db.add(user)
    auth_db.flush()
    record_auth_event(
        auth_db,
        username=user.username,
        role=user.role,
        action="REGISTER_ACCOUNT",
        details={"badge_number": user.badge_number, "department": user.department},
    )
    auth_db.commit()
    auth_db.refresh(user)
    return user


def seed_default_dev_users(auth_db: Session) -> None:
    """Seed local development users into the dedicated auth DB (never runs in production)."""
    if get_settings().environment.lower() == "production":
        return
    defaults = [
        ("detective1", "BADGE-412", "Det. R. Reyes", "detective", "detective123"),
        ("supervisor1", "BADGE-188", "Sgt. K. Holloway", "supervisor", "supervisor123"),
        ("auditor1", "AUD-009", "Internal Auditor", "auditor", "auditor123"),
        ("admin1", "ADM-001", "System Administrator", "admin", "admin123"),
    ]
    for username, badge, full_name, role, pw in defaults:
        if auth_db.query(AuthUser).filter(AuthUser.username == username).first() is None:
            auth_db.add(
                AuthUser(
                    username=username,
                    badge_number=badge,
                    full_name=full_name,
                    role=role,
                    password_hash=hash_password(pw),
                )
            )
    auth_db.commit()


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    auth_db: Session = Depends(get_auth_db),
) -> AuthUser:
    if creds is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    payload = decode_access_token(creds.credentials)
    username = str(payload.get("sub", ""))
    user = auth_db.query(AuthUser).filter(AuthUser.username == username, AuthUser.is_active.is_(True)).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or inactive.",
        )
    return user


def require_roles(*allowed_roles: str) -> Callable[..., AuthUser]:
    def _dep(user: AuthUser = Depends(get_current_user)) -> AuthUser:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user.role}' is not permitted for this action. Required: {', '.join(allowed_roles)}.",
            )
        return user

    return _dep
