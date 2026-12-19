"""Database engine, session factory, and forensic audit helper."""

from __future__ import annotations

import json
from collections.abc import Generator
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.config import ROOT_DIR, get_settings
from backend.app.db.models import AuditLog, Base


def _normalize_db_url(url: str) -> str:
    if url.startswith("sqlite:///./"):
        rel = url.removeprefix("sqlite:///./")
        abs_path = (ROOT_DIR / rel).resolve()
        abs_path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{abs_path}"
    if url.startswith("sqlite:///") and not url.startswith("sqlite:///:memory:"):
        p = Path(url.removeprefix("sqlite:///"))
        p.parent.mkdir(parents=True, exist_ok=True)
    return url


def build_engine(database_url: str | None = None) -> Engine:
    url = _normalize_db_url(database_url or get_settings().database_url)
    kwargs: dict[str, Any] = {"future": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if ":memory:" in url:
            kwargs["poolclass"] = StaticPool
    return create_engine(url, **kwargs)


def init_db(engine: Engine | None = None) -> Engine:
    eng = engine or build_engine()
    Base.metadata.create_all(bind=eng)
    return eng


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    engine = init_db()
    factory = make_session_factory(engine)
    db = factory()
    try:
        yield db
    finally:
        db.close()


def record_audit(
    db: Session,
    *,
    actor_id: str,
    action: str,
    target_type: str,
    target_id: str | int,
    case_id: int | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    """Append an immutable audit log entry."""
    entry = AuditLog(
        case_id=case_id,
        actor_id=actor_id,
        action=action,
        target_type=target_type,
        target_id=str(target_id),
        details_json=json.dumps(details or {}, ensure_ascii=False),
    )
    db.add(entry)
    return entry
