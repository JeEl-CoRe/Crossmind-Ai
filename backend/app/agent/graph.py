"""5-Node LangGraph Contradiction-Hunting Agent + Grounded Investigator RAG Chat."""

from __future__ import annotations

import json
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError
from sqlalchemy.orm import Session

from backend.app.agent.guardrails import (
    ADVISORY_DISCLAIMER,
    enforce_discrepancy_guardrails,
    sanitize_neutral_text,
)
from backend.app.agent.llm_client import LLMBackend, strip_code_fences
from backend.app.db.models import DiscrepancyFlag, FactRecord, Statement, StatementChunk
from backend.app.db.session import record_audit
from backend.app.ingestion.parser import align_quote_to_source, chunk_text_with_spans
from backend.app.prompts import (
    TASK_A_SYSTEM_PROMPT,
    TASK_B_SYSTEM_PROMPT,
    format_task_a_user,
    format_task_b_user,
)
from backend.app.rag.hybrid import HybridCaseIndex, IndexedChunk, LocalNLIPreFilter
from backend.app.schemas import ComparisonResult, FactExtractionResult
from backend.app.tools.symbolic import SequenceRelation, build_symbolic_hints


class CandidatePair(TypedDict):
    statement_a_id: int
    statement_b_id: int
    nli_contradiction: float
    rrf_score: float


class RawFlagCandidate(TypedDict):
    statement_a_id: int
    statement_b_id: int
    status: str
    item: dict[str, Any]
    symbolic_hints: dict[str, Any]
    nli_score: float


class HunterState(TypedDict):
    case_id: int
    actor_id: str
    chunks_indexed: int
    facts_extracted: int
    candidate_pairs: list[CandidatePair]
    raw_flags: list[RawFlagCandidate]
    persisted_flag_ids: list[int]
    errors: list[str]


def _extract_symbolic_inputs(
    facts_a: list[FactRecord],
    facts_b: list[FactRecord],
    stmt_a: Statement,
    stmt_b: Statement,
) -> dict[str, Any]:
    """Assemble deterministic symbolic checks from extracted facts of Statement A & B."""
    date_a = next((f.raw_value for f in facts_a if f.category == "DATE"), None)
    date_b = next((f.raw_value for f in facts_b if f.category == "DATE"), None)
    loc_a = next((f.raw_value for f in facts_a if f.category == "LOCATION"), None)
    loc_b = next((f.raw_value for f in facts_b if f.category == "LOCATION"), None)
    qty_a = next((f.raw_value for f in facts_a if f.category == "QUANTITY"), None)
    qty_b = next((f.raw_value for f in facts_b if f.category == "QUANTITY"), None)

    seq_rels: list[SequenceRelation] = []
    for stmt, flist in ((stmt_a, facts_a), (stmt_b, facts_b)):
        for f in flist:
            if f.category != "SEQUENCE":
                continue
            try:
                norm = json.loads(f.normalized_json or "{}")
            except json.JSONDecodeError:
                norm = {}
            ev_a = norm.get("event_a")
            rel = norm.get("relation")
            ev_b = norm.get("event_b")
            if ev_a and rel in ("before", "after") and ev_b:
                seq_rels.append(
                    SequenceRelation(
                        event_a=str(ev_a),
                        relation=str(rel),
                        event_b=str(ev_b),
                        statement_id=stmt.statement_key,
                    )
                )

    return build_symbolic_hints(
        date_a=date_a,
        date_b=date_b,
        loc_a=loc_a,
        loc_b=loc_b,
        qty_a=qty_a,
        qty_b=qty_b,
        sequence_relations=seq_rels or None,
        text_a=stmt_a.raw_text,
        text_b=stmt_b.raw_text,
    )


def build_hunter_graph(
    db: Session,
    index: HybridCaseIndex,
    llm: LLMBackend,
    nli: LocalNLIPreFilter | None = None,
) -> Any:
    """Compile the 5-node LangGraph Contradiction-Hunting Agent."""

    # Node 1: Span-preserving chunking + Hybrid RAG indexing
    def ingest_and_index(state: HunterState) -> dict[str, Any]:
        case_id = state["case_id"]
        statements = (
            db.query(Statement)
            .filter(Statement.case_id == case_id)
            .order_by(Statement.id.asc())
            .all()
        )
        indexed_items: list[IndexedChunk] = []
        for stmt in statements:
            chunks = (
                db.query(StatementChunk)
                .filter(StatementChunk.statement_id == stmt.id)
                .order_by(StatementChunk.chunk_index.asc())
                .all()
            )
            if not chunks:
                for ch in chunk_text_with_spans(stmt.raw_text):
                    row = StatementChunk(
                        statement_id=stmt.id,
                        chunk_index=ch.chunk_index,
                        text=ch.text,
                        char_start=ch.char_start,
                        char_end=ch.char_end,
                        page_number=ch.page_number,
                    )
                    db.add(row)
                    chunks.append(row)
                db.flush()

            for ch_row in chunks:
                indexed_items.append(
                    IndexedChunk(
                        chunk_id=f"c{case_id}_s{stmt.id}_ch{ch_row.chunk_index}",
                        case_id=str(case_id),
                        statement_id=str(stmt.id),
                        statement_title=stmt.title,
                        doc_type=stmt.doc_type,
                        text=ch_row.text,
                        char_start=ch_row.char_start,
                        char_end=ch_row.char_end,
                        page_number=ch_row.page_number,
                    )
                )

        count = index.index_chunks(str(case_id), indexed_items)
        db.commit()
        return {"chunks_indexed": count}

    # Node 2: Atomic Fact Extraction (Task-A LoRA) + Verbatim Quote Alignment
    def extract_facts(state: HunterState) -> dict[str, Any]:
        case_id = state["case_id"]
        errors = list(state.get("errors", []))
        # Clear prior facts for clean re-analysis of the case
        db.query(FactRecord).filter(FactRecord.case_id == case_id).delete()
        db.flush()

        statements = (
            db.query(Statement)
            .filter(Statement.case_id == case_id)
            .order_by(Statement.id.asc())
            .all()
        )
        extracted = 0
        for stmt in statements:
            user_prompt = format_task_a_user(stmt.doc_type, stmt.author, stmt.raw_text)
            raw = llm.chat(TASK_A_SYSTEM_PROMPT, user_prompt, max_tokens=800)
            try:
                parsed = FactExtractionResult.model_validate_json(strip_code_fences(raw))
            except (ValidationError, ValueError) as exc:
                errors.append(f"Task A parse error on statement {stmt.statement_key}: {exc}")
                continue

            for fact in parsed.facts:
                aligned = align_quote_to_source(fact.exact_quote, stmt.raw_text)
                if aligned is None:
                    continue
                db.add(
                    FactRecord(
                        case_id=case_id,
                        statement_id=stmt.id,
                        category=fact.category,
                        entity=fact.entity,
                        claim_summary=fact.claim_summary,
                        raw_value=fact.raw_value,
                        normalized_json=json.dumps(fact.normalized_value, ensure_ascii=False),
                        exact_quote=aligned.exact_quote,
                        char_start=aligned.char_start,
                        char_end=aligned.char_end,
                        model_id=llm.model_id,
                        adapter_version=llm.adapter_version,
                    )
                )
                extracted += 1
        db.commit()
        return {"facts_extracted": extracted, "errors": errors}

    # Node 3: Cross-Statement Hybrid RAG Candidate Retrieval + DeBERTa NLI Pre-Scoring
    def retrieve_candidates(state: HunterState) -> dict[str, Any]:
        case_id = state["case_id"]
        statements = (
            db.query(Statement)
            .filter(Statement.case_id == case_id)
            .order_by(Statement.id.asc())
            .all()
        )
        stmt_by_id = {s.id: s for s in statements}
        pair_scores: dict[tuple[int, int], float] = {}

        for stmt in statements:
            hits = index.search(
                str(case_id),
                stmt.raw_text[:500],
                top_k=5,
                exclude_statement_id=str(stmt.id),
            )
            for hit in hits:
                other_id = int(hit.chunk.statement_id)
                if other_id not in stmt_by_id or other_id == stmt.id:
                    continue
                key = (min(stmt.id, other_id), max(stmt.id, other_id))
                pair_scores[key] = max(pair_scores.get(key, 0.0), hit.rrf_score)

        ordered_keys = sorted(pair_scores.keys(), key=lambda k: pair_scores[k], reverse=True)
        nli_scores: list[float] = [0.5] * len(ordered_keys)
        if nli is not None and ordered_keys:
            text_pairs = [
                (stmt_by_id[a].raw_text[:512], stmt_by_id[b].raw_text[:512])
                for a, b in ordered_keys
            ]
            scored = nli.score_pairs(text_pairs)
            nli_scores = [s.contradiction for s in scored]

        candidates: list[CandidatePair] = [
            {
                "statement_a_id": a,
                "statement_b_id": b,
                "nli_contradiction": nli_s,
                "rrf_score": pair_scores[(a, b)],
            }
            for (a, b), nli_s in zip(ordered_keys, nli_scores, strict=True)
        ]
        return {"candidate_pairs": candidates}

    # Node 4: Deterministic Symbolic Verification + Fine-Tuned LLM Adjudication (Task-B LoRA)
    def symbolic_and_llm_verify(state: HunterState) -> dict[str, Any]:
        case_id = state["case_id"]
        errors = list(state.get("errors", []))
        statements = {
            s.id: s
            for s in db.query(Statement).filter(Statement.case_id == case_id).all()
        }
        facts_by_stmt: dict[int, list[FactRecord]] = {}
        for f in db.query(FactRecord).filter(FactRecord.case_id == case_id).all():
            facts_by_stmt.setdefault(f.statement_id, []).append(f)

        raw_flags: list[RawFlagCandidate] = []
        for pair in state.get("candidate_pairs", []):
            stmt_a = statements[pair["statement_a_id"]]
            stmt_b = statements[pair["statement_b_id"]]
            hints = _extract_symbolic_inputs(
                facts_by_stmt.get(stmt_a.id, []),
                facts_by_stmt.get(stmt_b.id, []),
                stmt_a,
                stmt_b,
            )
            user_prompt = format_task_b_user(
                f"{stmt_a.doc_type}, {stmt_a.author}",
                stmt_a.raw_text,
                f"{stmt_b.doc_type}, {stmt_b.author}",
                stmt_b.raw_text,
                symbolic_hints=hints or None,
            )
            raw = llm.chat(TASK_B_SYSTEM_PROMPT, user_prompt, max_tokens=900)
            try:
                comp = ComparisonResult.model_validate_json(strip_code_fences(raw))
            except (ValidationError, ValueError) as exc:
                errors.append(
                    f"Task B parse error on ({stmt_a.statement_key}, {stmt_b.statement_key}): {exc}"
                )
                continue

            if comp.status in ("potential_contradiction", "partial_discrepancy"):
                for item in comp.conflicts:
                    raw_flags.append(
                        {
                            "statement_a_id": stmt_a.id,
                            "statement_b_id": stmt_b.id,
                            "status": comp.status,
                            "item": item.model_dump(),
                            "symbolic_hints": hints,
                            "nli_score": pair["nli_contradiction"],
                        }
                    )

        return {"raw_flags": raw_flags, "errors": errors}

    # Node 5: Non-Accusatory Guardrail Critic + Verbatim Span Lock + DB Persistence + Audit Log
    def guardrail_and_persist(state: HunterState) -> dict[str, Any]:
        from backend.app.schemas import DiscrepancyItem

        case_id = state["case_id"]
        statements = {
            s.id: s
            for s in db.query(Statement).filter(Statement.case_id == case_id).all()
        }
        # Clear prior unreviewed flags before writing fresh analysis
        db.query(DiscrepancyFlag).filter(
            DiscrepancyFlag.case_id == case_id,
            DiscrepancyFlag.review_status == "unreviewed",
        ).delete()
        db.flush()

        persisted_ids: list[int] = []
        for cand in state.get("raw_flags", []):
            stmt_a = statements[cand["statement_a_id"]]
            stmt_b = statements[cand["statement_b_id"]]
            item = DiscrepancyItem.model_validate(cand["item"])
            grounded = enforce_discrepancy_guardrails(item, stmt_a.raw_text, stmt_b.raw_text)
            if grounded is None:
                continue

            flag = DiscrepancyFlag(
                case_id=case_id,
                statement_a_id=stmt_a.id,
                statement_b_id=stmt_b.id,
                category=grounded.item.category,
                status=cand["status"],
                severity=grounded.item.severity,
                confidence=grounded.item.confidence,
                excerpt_a_quote=grounded.span_a.exact_quote,
                excerpt_a_start=grounded.span_a.char_start,
                excerpt_a_end=grounded.span_a.char_end,
                excerpt_b_quote=grounded.span_b.exact_quote,
                excerpt_b_start=grounded.span_b.char_start,
                excerpt_b_end=grounded.span_b.char_end,
                neutral_explanation=grounded.item.neutral_explanation,
                benign_explanations_json=json.dumps(grounded.item.benign_explanations, ensure_ascii=False),
                symbolic_evidence_json=json.dumps(cand["symbolic_hints"], ensure_ascii=False),
                nli_contradiction_score=cand["nli_score"],
                needs_human_review=True,
                review_status="unreviewed",
                model_id=llm.model_id,
                adapter_version=llm.adapter_version,
            )
            db.add(flag)
            db.flush()
            persisted_ids.append(flag.id)

        record_audit(
            db,
            actor_id=state["actor_id"],
            action="ANALYZE_CASE",
            target_type="case",
            target_id=case_id,
            case_id=case_id,
            details={
                "chunks_indexed": state.get("chunks_indexed", 0),
                "facts_extracted": state.get("facts_extracted", 0),
                "flags_created": len(persisted_ids),
                "model_id": llm.model_id,
                "adapter_version": llm.adapter_version,
            },
        )
        db.commit()
        return {"persisted_flag_ids": persisted_ids}

    graph = StateGraph(HunterState)
    graph.add_node("ingest_and_index", ingest_and_index)
    graph.add_node("extract_facts", extract_facts)
    graph.add_node("retrieve_candidates", retrieve_candidates)
    graph.add_node("symbolic_and_llm_verify", symbolic_and_llm_verify)
    graph.add_node("guardrail_and_persist", guardrail_and_persist)

    graph.add_edge(START, "ingest_and_index")
    graph.add_edge("ingest_and_index", "extract_facts")
    graph.add_edge("extract_facts", "retrieve_candidates")
    graph.add_edge("retrieve_candidates", "symbolic_and_llm_verify")
    graph.add_edge("symbolic_and_llm_verify", "guardrail_and_persist")
    graph.add_edge("guardrail_and_persist", END)
    return graph.compile()


RAG_CHAT_SYSTEM_PROMPT = (
    "You are a neutral investigative case assistant. Answer the investigator's question using ONLY "
    "the provided case excerpts. Always cite statements inline as [Statement Title]. "
    "Use strictly neutral, factual, non-accusatory phrasing; never accuse anyone of lying or wrongdoing. "
    "If the excerpts do not contain the answer, state that clearly."
)


def answer_investigator_query(
    *,
    case_id: int,
    question: str,
    db: Session,
    index: HybridCaseIndex,
    llm: LLMBackend,
    top_k: int = 5,
) -> dict[str, Any]:
    """Grounded RAG Q&A returning neutral answer + clickable verbatim citations."""
    hits = index.search(str(case_id), question, top_k=top_k)
    if not hits:
        return {
            "answer": "No indexed statement excerpts were found for this case. Run case analysis or upload statements first.",
            "citations": [],
            "advisory_notice": ADVISORY_DISCLAIMER,
        }

    stmt_ids = {int(h.chunk.statement_id) for h in hits}
    stmt_map = {
        s.id: s
        for s in db.query(Statement).filter(Statement.id.in_(stmt_ids)).all()
    }

    context_blocks = []
    citations = []
    for h in hits:
        sid = int(h.chunk.statement_id)
        stmt = stmt_map.get(sid)
        key = stmt.statement_key if stmt else f"S{sid}"
        title = stmt.title if stmt else h.chunk.statement_title
        context_blocks.append(f"[{key}: {title} | chars {h.chunk.char_start}-{h.chunk.char_end}]\n{h.chunk.text}")
        citations.append(
            {
                "statement_id": sid,
                "statement_key": key,
                "statement_title": title,
                "excerpt": h.chunk.text,
                "char_start": h.chunk.char_start,
                "char_end": h.chunk.char_end,
                "rrf_score": h.rrf_score,
            }
        )

    user_prompt = (
        "CASE EXCERPTS:\n"
        + "\n\n".join(context_blocks)
        + f"\n\nINVESTIGATOR QUESTION:\n{question}"
    )
    raw_answer = llm.chat(RAG_CHAT_SYSTEM_PROMPT, user_prompt, max_tokens=500)
    clean_answer, _ = sanitize_neutral_text(raw_answer)
    return {
        "answer": clean_answer,
        "citations": citations,
        "advisory_notice": ADVISORY_DISCLAIMER,
    }
