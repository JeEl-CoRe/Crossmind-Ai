"""Dedicated Authentication & RBAC database (isolated from case evidence DB)."""

from __future__ import annotations

import json
from collections.abc import Generator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Boolean, DateTime, Engine, Integer, String, Text, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.config import ROOT_DIR, get_settings


def utcnow() -> datetime:
    return datetime.now(UTC)


class AuthBase(DeclarativeBase):
    pass


class AuthUser(AuthBase):
    """Registered law-enforcement user stored in the dedicated auth database."""

    __tablename__ = "auth_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(128))
    badge_number: Mapped[str] = mapped_column(String(64), default="")
    department: Mapped[str] = mapped_column(String(128), default="Forensics Division")
    role: Mapped[str] = mapped_column(String(32), default="detective", index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuthEvent(AuthBase):
    """Append-only authentication audit log inside the dedicated auth database."""

    __tablename__ = "auth_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), index=True)
    role: Mapped[str] = mapped_column(String(32))
    action: Mapped[str] = mapped_column(String(64), index=True)
    details_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


def _normalize_auth_url(url: str) -> str:
    if url.startswith("sqlite:///./"):
        rel = url.removeprefix("sqlite:///./")
        abs_path = (ROOT_DIR / rel).resolve()
        abs_path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{abs_path}"
    if url.startswith("sqlite:///") and not url.startswith("sqlite:///:memory:"):
        p = Path(url.removeprefix("sqlite:///"))
        p.parent.mkdir(parents=True, exist_ok=True)
    return url


def build_auth_engine(database_url: str | None = None) -> Engine:
    url = _normalize_auth_url(database_url or get_settings().auth_database_url)
    kwargs: dict[str, Any] = {"future": True}
    is_file_sqlite = url.startswith("sqlite") and ":memory:" not in url
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30}
        if ":memory:" in url:
            kwargs["poolclass"] = StaticPool
    engine = create_engine(url, **kwargs)
    if is_file_sqlite:
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragmas(dbapi_conn: Any, _conn_record: Any) -> None:
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.execute("PRAGMA busy_timeout=30000")
            cursor.close()
    return engine


def init_auth_db(engine: Engine | None = None) -> Engine:
    eng = engine or build_auth_engine()
    AuthBase.metadata.create_all(bind=eng)
    return eng


def make_auth_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


_cached_auth_factory: sessionmaker[Session] | None = None


def get_auth_db() -> Generator[Session, None, None]:
    global _cached_auth_factory
    if _cached_auth_factory is None:
        _cached_auth_factory = make_auth_session_factory(init_auth_db())
    db = _cached_auth_factory()
    try:
        yield db
    finally:
        db.close()


def record_auth_event(
    auth_db: Session,
    *,
    username: str,
    role: str,
    action: str,
    details: dict[str, Any] | None = None,
) -> AuthEvent:
    ev = AuthEvent(
        username=username,
        role=role,
        action=action,
        details_json=json.dumps(details or {}, ensure_ascii=False),
    )
    auth_db.add(ev)
    return ev
