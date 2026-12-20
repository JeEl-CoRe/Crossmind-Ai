"""FastAPI backend for FOR07 Contradiction Hunter (RBAC, LangGraph Agent, RAG Chat, Audit, Briefs)."""

from __future__ import annotations

import json
import threading
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.agent.graph import answer_investigator_query, build_hunter_graph
from backend.app.agent.guardrails import ADVISORY_DISCLAIMER
from backend.app.agent.llm_client import LLMBackend, LocalOpenAIClient
from backend.app.auth import (
    SelfRegisterRole,
    create_access_token,
    get_current_user,
    register_account,
    require_roles,
    seed_default_dev_users,
    serialize_user,
    verify_password,
)
from backend.app.brief import build_case_brief, render_brief_markdown
from backend.app.config import ROOT_DIR, get_settings
from backend.app.db.auth_db import (
    AuthUser,
    get_auth_db,
    init_auth_db,
    make_auth_session_factory,
    record_auth_event,
)
from backend.app.db.models import (
    AuditLog,
    Case,
    DiscrepancyFlag,
    FactRecord,
    Statement,
    StatementChunk,
)
from backend.app.db.session import get_db, init_db, record_audit
from backend.app.ingestion.parser import (
    chunk_text_with_spans,
    parse_document_bytes,
    parse_plain_text,
)
from backend.app.rag.hybrid import HybridCaseIndex, LocalNLIPreFilter

# ---------------------------------------------------------------------------
# Dependency Providers (overridable cleanly in tests)
# ---------------------------------------------------------------------------
_index_singleton: HybridCaseIndex | None = None
_nli_singleton: LocalNLIPreFilter | None = None
_llm_singleton: LocalOpenAIClient | None = None
_analyze_lock = threading.Lock()
MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB per statement upload


def get_hybrid_index() -> HybridCaseIndex:
    global _index_singleton
    if _index_singleton is None:
        _index_singleton = HybridCaseIndex()
    return _index_singleton


def get_nli_filter() -> LocalNLIPreFilter:
    global _nli_singleton
    if _nli_singleton is None:
        _nli_singleton = LocalNLIPreFilter()
    return _nli_singleton


def get_llm_client() -> LLMBackend:
    global _llm_singleton
    if _llm_singleton is None:
        _llm_singleton = LocalOpenAIClient()
    return _llm_singleton


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    settings.validate_security()
    init_db()
    auth_engine = init_auth_db()
    with make_auth_session_factory(auth_engine)() as auth_db:
        seed_default_dev_users(auth_db)
    yield


app = FastAPI(
    title="Contradiction Hunter (FOR07)",
    description="Self-hosted, zero-API-cost cross-statement fact checker for investigators.",
    version="0.4.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Request / Response Models
# ---------------------------------------------------------------------------
class LoginRequest(BaseModel):
    username: str
    password: str


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)
    password: str = Field(..., min_length=6, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=128)
    role: SelfRegisterRole = "detective"
    badge_number: str = Field(default="", max_length=64)
    department: str = Field(default="Forensics Division", max_length=128)


class CreateCaseRequest(BaseModel):
    case_number: str = Field(..., min_length=2, max_length=64)
    title: str = Field(..., min_length=2, max_length=255)
    summary: str = ""


class ReviewFlagRequest(BaseModel):
    review_status: Literal["confirmed_discrepancy", "needs_follow_up", "explained_benign", "dismissed"]
    reviewer_notes: str = ""


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=12)


# ---------------------------------------------------------------------------
# Health & Auth
# ---------------------------------------------------------------------------
@app.get("/health")
def health() -> dict[str, Any]:
    s = get_settings()
    clean_model = s.llm_model.split("/")[-1].removeprefix("mlx-community__")
    return {
        "status": "ok",
        "offline_mode": bool(s.hf_hub_offline),
        "llm_model": clean_model,
        "adapter_version": s.adapter_version,
        "advisory_notice": ADVISORY_DISCLAIMER,
    }


@app.post("/auth/register", status_code=status.HTTP_201_CREATED)
def register(
    body: RegisterRequest,
    auth_db: Session = Depends(get_auth_db),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user = register_account(
        auth_db,
        username=body.username,
        password=body.password,
        full_name=body.full_name,
        role=body.role,
        badge_number=body.badge_number,
        department=body.department,
    )
    token = create_access_token(user)
    record_audit(
        db,
        actor_id=user.username,
        action="REGISTER_ACCOUNT",
        target_type="user",
        target_id=user.id,
        details={"role": user.role, "badge_number": user.badge_number},
    )
    db.commit()
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": serialize_user(user),
    }


@app.post("/auth/login")
def login(
    body: LoginRequest,
    auth_db: Session = Depends(get_auth_db),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    clean_username = body.username.strip().lower()
    user = (
        auth_db.query(AuthUser)
        .filter(AuthUser.username == clean_username, AuthUser.is_active.is_(True))
        .first()
    )
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password.")
    user.last_login_at = datetime.now(UTC)
    record_auth_event(auth_db, username=user.username, role=user.role, action="LOGIN")
    auth_db.commit()

    token = create_access_token(user)
    record_audit(db, actor_id=user.username, action="LOGIN", target_type="user", target_id=user.id)
    db.commit()
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": serialize_user(user),
    }


@app.get("/auth/me")
def me(user: AuthUser = Depends(get_current_user)) -> dict[str, Any]:
    return serialize_user(user)


# ---------------------------------------------------------------------------
# Cases & Demo Case Loader
# ---------------------------------------------------------------------------
@app.post("/cases", status_code=status.HTTP_201_CREATED)
def create_case(
    body: CreateCaseRequest,
    user: AuthUser = Depends(require_roles("detective", "supervisor", "admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if db.query(Case).filter(Case.case_number == body.case_number).first():
        raise HTTPException(status_code=409, detail=f"Case number '{body.case_number}' already exists.")
    case = Case(
        case_number=body.case_number,
        title=body.title,
        summary=body.summary,
        created_by=user.username,
    )
    db.add(case)
    db.flush()
    record_audit(db, actor_id=user.username, action="CREATE_CASE", target_type="case", target_id=case.id, case_id=case.id)
    db.commit()
    return {"id": case.id, "case_number": case.case_number, "title": case.title, "summary": case.summary}


@app.get("/cases")
def list_cases(
    _user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    cases = db.query(Case).order_by(Case.id.desc()).all()
    out = []
    for c in cases:
        stmt_cnt = db.query(Statement).filter(Statement.case_id == c.id).count()
        flag_cnt = db.query(DiscrepancyFlag).filter(DiscrepancyFlag.case_id == c.id).count()
        out.append({
            "id": c.id,
            "case_number": c.case_number,
            "title": c.title,
            "summary": c.summary,
            "created_by": c.created_by,
            "statement_count": stmt_cnt,
            "flag_count": flag_cnt,
        })
    return out


@app.get("/cases/{case_id}")
def get_case(
    case_id: int,
    _user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    case = db.query(Case).filter(Case.id == case_id).first()
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    stmts = db.query(Statement).filter(Statement.case_id == case.id).order_by(Statement.id.asc()).all()
    facts = db.query(FactRecord).filter(FactRecord.case_id == case.id).order_by(FactRecord.id.asc()).all()
    return {
        "id": case.id,
        "case_number": case.case_number,
        "title": case.title,
        "summary": case.summary,
        "advisory_notice": ADVISORY_DISCLAIMER,
        "statements": [
            {
                "id": s.id,
                "statement_key": s.statement_key,
                "doc_type": s.doc_type,
                "title": s.title,
                "author": s.author,
                "reported_date": s.reported_date,
                "file_sha256": s.file_sha256,
                "raw_text": s.raw_text,
                "char_count": s.char_count,
            }
            for s in stmts
        ],
        "facts": [
            {
                "id": f.id,
                "statement_id": f.statement_id,
                "category": f.category,
                "entity": f.entity,
                "claim_summary": f.claim_summary,
                "raw_value": f.raw_value,
                "exact_quote": f.exact_quote,
                "char_start": f.char_start,
                "char_end": f.char_end,
            }
            for f in facts
        ],
    }


@app.post("/cases/load-demo/{demo_slug}", status_code=status.HTTP_201_CREATED)
def load_demo_case(
    demo_slug: str,
    user: AuthUser = Depends(require_roles("detective", "supervisor", "admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    demo_path = ROOT_DIR / "data" / "demo_cases" / f"{demo_slug}.json"
    if not demo_path.exists():
        raise HTTPException(status_code=404, detail=f"Demo case '{demo_slug}' not found.")
    payload = json.loads(demo_path.read_text(encoding="utf-8"))

    # Return existing case if already loaded
    existing = db.query(Case).filter(Case.case_number == payload["case_id"]).first()
    if existing:
        return {"id": existing.id, "case_number": existing.case_number, "title": existing.title, "already_loaded": True}

    case = Case(
        case_number=payload["case_id"],
        title=payload["title"],
        summary=payload.get("summary", ""),
        created_by=user.username,
    )
    db.add(case)
    db.flush()

    for s in payload["statements"]:
        parsed = parse_plain_text(f"{s['statement_id']}.txt", s["text"])
        stmt = Statement(
            case_id=case.id,
            statement_key=s["statement_id"],
            doc_type=s["doc_type"],
            title=s["title"],
            author=s["author"],
            reported_date=s.get("reported_date", ""),
            filename=parsed.filename,
            file_sha256=parsed.file_sha256,
            raw_text=parsed.raw_text,
            char_count=len(parsed.raw_text),
        )
        db.add(stmt)
        db.flush()
        for ch in chunk_text_with_spans(parsed.raw_text):
            db.add(
                StatementChunk(
                    statement_id=stmt.id,
                    chunk_index=ch.chunk_index,
                    text=ch.text,
                    char_start=ch.char_start,
                    char_end=ch.char_end,
                    page_number=ch.page_number,
                )
            )

    record_audit(
        db,
        actor_id=user.username,
        action="LOAD_DEMO_CASE",
        target_type="case",
        target_id=case.id,
        case_id=case.id,
        details={"demo_slug": demo_slug, "statements": len(payload["statements"])},
    )
    db.commit()
    return {"id": case.id, "case_number": case.case_number, "title": case.title, "statements": len(payload["statements"])}


# ---------------------------------------------------------------------------
# Statement Ingestion (File or Text + SHA-256 Chain of Custody)
# ---------------------------------------------------------------------------
@app.post("/cases/{case_id}/statements", status_code=status.HTTP_201_CREATED)
async def upload_statement(
    case_id: int,
    title: str = Form(...),
    doc_type: str = Form("WITNESS_STATEMENT"),
    author: str = Form("Unknown"),
    reported_date: str = Form(""),
    raw_text: str | None = Form(None),
    file: UploadFile | None = File(None),
    user: AuthUser = Depends(require_roles("detective", "supervisor", "admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    case = db.query(Case).filter(Case.id == case_id).first()
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")

    if file is not None:
        data = await file.read()
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="File exceeds maximum allowed size of 5 MB.",
            )
        parsed = parse_document_bytes(file.filename or "upload.txt", data)
    elif raw_text and raw_text.strip():
        parsed = parse_plain_text(f"{title}.txt", raw_text)
    else:
        raise HTTPException(status_code=400, detail="Provide either an uploaded file or non-empty raw_text.")

    existing_count = db.query(Statement).filter(Statement.case_id == case.id).count()
    stmt_key = f"S{existing_count + 1}"
    stmt = Statement(
        case_id=case.id,
        statement_key=stmt_key,
        doc_type=doc_type,
        title=title,
        author=author,
        reported_date=reported_date,
        filename=parsed.filename,
        file_sha256=parsed.file_sha256,
        raw_text=parsed.raw_text,
        char_count=len(parsed.raw_text),
    )
    db.add(stmt)
    db.flush()
    chunks = chunk_text_with_spans(parsed.raw_text, page_offsets=parsed.page_offsets)
    for ch in chunks:
        db.add(
            StatementChunk(
                statement_id=stmt.id,
                chunk_index=ch.chunk_index,
                text=ch.text,
                char_start=ch.char_start,
                char_end=ch.char_end,
                page_number=ch.page_number,
            )
        )

    record_audit(
        db,
        actor_id=user.username,
        action="INGEST_STATEMENT",
        target_type="statement",
        target_id=stmt.id,
        case_id=case.id,
        details={"statement_key": stmt_key, "file_sha256": parsed.file_sha256, "chunks": len(chunks)},
    )
    db.commit()
    return {
        "id": stmt.id,
        "statement_key": stmt.statement_key,
        "title": stmt.title,
        "file_sha256": stmt.file_sha256,
        "chunks": len(chunks),
    }


# ---------------------------------------------------------------------------
# LangGraph Analysis, Side-by-Side Flags & Detective Review
# ---------------------------------------------------------------------------
@app.post("/cases/{case_id}/analyze")
def analyze_case(
    case_id: int,
    user: AuthUser = Depends(require_roles("detective", "supervisor", "admin")),
    db: Session = Depends(get_db),
    index: HybridCaseIndex = Depends(get_hybrid_index),
    nli: LocalNLIPreFilter = Depends(get_nli_filter),
    llm: LLMBackend = Depends(get_llm_client),
) -> dict[str, Any]:
    case = db.query(Case).filter(Case.id == case_id).first()
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    stmt_count = db.query(Statement).filter(Statement.case_id == case.id).count()
    if stmt_count < 2:
        raise HTTPException(status_code=400, detail="At least 2 statements are required to compare.")

    graph = build_hunter_graph(db=db, index=index, llm=llm, nli=nli)
    with _analyze_lock:
        final_state = graph.invoke({
            "case_id": case.id,
            "actor_id": user.username,
            "chunks_indexed": 0,
            "facts_extracted": 0,
            "candidate_pairs": [],
            "raw_flags": [],
            "persisted_flag_ids": [],
            "errors": [],
        })
    return {
        "case_id": case.id,
        "chunks_indexed": final_state["chunks_indexed"],
        "facts_extracted": final_state["facts_extracted"],
        "candidate_pairs_evaluated": len(final_state["candidate_pairs"]),
        "flags_created": len(final_state["persisted_flag_ids"]),
        "flag_ids": final_state["persisted_flag_ids"],
        "errors": final_state["errors"],
        "advisory_notice": ADVISORY_DISCLAIMER,
    }


@app.get("/cases/{case_id}/flags")
def list_flags(
    case_id: int,
    category: str | None = Query(None),
    severity: str | None = Query(None),
    review_status: str | None = Query(None),
    _user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    case = db.query(Case).filter(Case.id == case_id).first()
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")

    q = db.query(DiscrepancyFlag).filter(DiscrepancyFlag.case_id == case_id)
    if category:
        q = q.filter(DiscrepancyFlag.category == category)
    if severity:
        q = q.filter(DiscrepancyFlag.severity == severity)
    if review_status:
        q = q.filter(DiscrepancyFlag.review_status == review_status)
    flags = q.order_by(DiscrepancyFlag.id.asc()).all()

    stmts = {
        s.id: s for s in db.query(Statement).filter(Statement.case_id == case_id).all()
    }
    return {
        "case_id": case_id,
        "advisory_notice": ADVISORY_DISCLAIMER,
        "flags": [
            {
                "id": f.id,
                "category": f.category,
                "status": f.status,
                "severity": f.severity,
                "confidence": f.confidence,
                "review_status": f.review_status,
                "reviewer_id": f.reviewer_id,
                "reviewer_notes": f.reviewer_notes,
                "reviewed_at": f.reviewed_at.isoformat() if f.reviewed_at else None,
                "neutral_explanation": f.neutral_explanation,
                "benign_explanations": json.loads(f.benign_explanations_json or "[]"),
                "symbolic_evidence": json.loads(f.symbolic_evidence_json or "{}"),
                "nli_contradiction_score": f.nli_contradiction_score,
                "model_id": f.model_id,
                "adapter_version": f.adapter_version,
                "statement_a": {
                    "id": f.statement_a_id,
                    "statement_key": stmts[f.statement_a_id].statement_key,
                    "title": stmts[f.statement_a_id].title,
                    "author": stmts[f.statement_a_id].author,
                    "raw_text": stmts[f.statement_a_id].raw_text,
                    "excerpt": f.excerpt_a_quote,
                    "char_start": f.excerpt_a_start,
                    "char_end": f.excerpt_a_end,
                },
                "statement_b": {
                    "id": f.statement_b_id,
                    "statement_key": stmts[f.statement_b_id].statement_key,
                    "title": stmts[f.statement_b_id].title,
                    "author": stmts[f.statement_b_id].author,
                    "raw_text": stmts[f.statement_b_id].raw_text,
                    "excerpt": f.excerpt_b_quote,
                    "char_start": f.excerpt_b_start,
                    "char_end": f.excerpt_b_end,
                },
            }
            for f in flags
        ],
    }


@app.patch("/cases/{case_id}/flags/{flag_id}/review")
def review_flag(
    case_id: int,
    flag_id: int,
    body: ReviewFlagRequest,
    user: AuthUser = Depends(require_roles("detective", "supervisor", "admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    flag = (
        db.query(DiscrepancyFlag)
        .filter(DiscrepancyFlag.id == flag_id, DiscrepancyFlag.case_id == case_id)
        .first()
    )
    if flag is None:
        raise HTTPException(status_code=404, detail="Discrepancy flag not found.")

    flag.review_status = body.review_status
    flag.reviewer_id = f"{user.username} ({user.badge_number})" if user.badge_number else user.username
    flag.reviewer_notes = body.reviewer_notes
    flag.reviewed_at = datetime.now(UTC)

    record_audit(
        db,
        actor_id=user.username,
        action="REVIEW_FLAG",
        target_type="discrepancy_flag",
        target_id=flag.id,
        case_id=case_id,
        details={"review_status": body.review_status, "notes_len": len(body.reviewer_notes)},
    )
    db.commit()
    return {
        "id": flag.id,
        "review_status": flag.review_status,
        "reviewer_id": flag.reviewer_id,
        "reviewer_notes": flag.reviewer_notes,
        "reviewed_at": flag.reviewed_at.isoformat(),
    }


# ---------------------------------------------------------------------------
# Grounded RAG Chat, Immutable Audit Trail & Court-Safe Brief Export
# ---------------------------------------------------------------------------
@app.post("/cases/{case_id}/chat")
def chat_case(
    case_id: int,
    body: ChatRequest,
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    index: HybridCaseIndex = Depends(get_hybrid_index),
    llm: LLMBackend = Depends(get_llm_client),
) -> dict[str, Any]:
    if db.query(Case).filter(Case.id == case_id).first() is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    result = answer_investigator_query(
        case_id=case_id,
        question=body.question,
        db=db,
        index=index,
        llm=llm,
        top_k=body.top_k,
    )
    record_audit(
        db,
        actor_id=user.username,
        action="RAG_CHAT_QUERY",
        target_type="case",
        target_id=case_id,
        case_id=case_id,
        details={"citations": len(result["citations"])},
    )
    db.commit()
    return result


@app.get("/cases/{case_id}/audit")
def get_audit_log(
    case_id: int,
    _user: AuthUser = Depends(require_roles("supervisor", "auditor", "admin")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = (
        db.query(AuditLog)
        .filter(AuditLog.case_id == case_id)
        .order_by(AuditLog.id.asc())
        .all()
    )
    return [
        {
            "id": r.id,
            "actor_id": r.actor_id,
            "action": r.action,
            "target_type": r.target_type,
            "target_id": r.target_id,
            "details": json.loads(r.details_json or "{}"),
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@app.get("/cases/{case_id}/brief")
def export_brief(
    case_id: int,
    fmt: Literal["json", "markdown"] = Query("json"),
    include_unreviewed: bool = Query(False),
    user: AuthUser = Depends(require_roles("detective", "supervisor", "auditor", "admin")),
    db: Session = Depends(get_db),
) -> Any:
    case = db.query(Case).filter(Case.id == case_id).first()
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    brief = build_case_brief(
        db,
        case,
        exported_by=f"{user.username} ({user.badge_number})" if user.badge_number else user.username,
        include_unreviewed=include_unreviewed,
    )
    record_audit(
        db,
        actor_id=user.username,
        action="EXPORT_BRIEF",
        target_type="case",
        target_id=case.id,
        case_id=case.id,
        details={"format": fmt, "include_unreviewed": include_unreviewed, "included_flags": brief["summary_counts"]["included_flags"]},
    )
    db.commit()
    if fmt == "markdown":
        return PlainTextResponse(render_brief_markdown(brief), media_type="text/markdown")
    return brief
