"""JWT authentication, bcrypt password hashing, and Role-Based Access Control (RBAC)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Literal

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.app.db.models import User
from backend.app.db.session import get_db

Role = Literal["detective", "supervisor", "auditor", "admin"]
VALID_ROLES: tuple[str, ...] = ("detective", "supervisor", "auditor", "admin")

_bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))


def create_access_token(user: User, *, secret: str | None = None, expire_minutes: int | None = None) -> str:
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


def seed_default_dev_users(db: Session) -> None:
    """Seed local development users (never runs in production)."""
    if get_settings().environment.lower() == "production":
        return
    defaults = [
        ("detective1", "BADGE-412", "Det. R. Reyes", "detective", "detective123"),
        ("supervisor1", "BADGE-188", "Sgt. K. Holloway", "supervisor", "supervisor123"),
        ("auditor1", "AUD-009", "Internal Auditor", "auditor", "auditor123"),
        ("admin1", "ADM-001", "System Administrator", "admin", "admin123"),
    ]
    for username, badge, full_name, role, pw in defaults:
        if db.query(User).filter(User.username == username).first() is None:
            db.add(
                User(
                    username=username,
                    badge_number=badge,
                    full_name=full_name,
                    role=role,
                    password_hash=hash_password(pw),
                )
            )
    db.commit()


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    if creds is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    payload = decode_access_token(creds.credentials)
    username = str(payload.get("sub", ""))
    user = db.query(User).filter(User.username == username, User.is_active.is_(True)).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or inactive.",
        )
    return user


def require_roles(*allowed_roles: str) -> Callable[..., User]:
    def _dep(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user.role}' is not permitted for this action. Required: {', '.join(allowed_roles)}.",
            )
        return user

    return _dep
