"""Phase 3 tests: ingestion, SHA-256 spans, SQLAlchemy DB, 4 symbolic tools, and offline Hybrid RAG + NLI."""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path

from docx import Document

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.db.models import (
    Case,
    DiscrepancyFlag,
    FactRecord,
    Statement,
    StatementChunk,
)
from backend.app.db.session import (
    build_engine,
    init_db,
    make_session_factory,
    record_audit,
)
from backend.app.ingestion.parser import (
    align_quote_to_source,
    chunk_text_with_spans,
    parse_document_bytes,
    parse_plain_text,
)
from backend.app.rag.hybrid import (
    HybridCaseIndex,
    IndexedChunk,
    LocalEmbedder,
    LocalNLIPreFilter,
)
from backend.app.tools.symbolic import (
    SequenceRelation,
    build_symbolic_hints,
    check_dates,
    check_location_overlap,
    check_quantities,
    check_sequence,
)


def test_ingestion_sha256_docx_and_verbatim_chunks() -> None:
    doc = Document()
    doc.add_paragraph("The blue delivery van arrived at North Loading Dock at 8:15 PM on March 14, 2025.")
    doc.add_paragraph("From the booth I counted 14 pallets stacked near Dock 4.")
    doc.add_paragraph("I called dispatch after the van exited through the same gate.")
    buf = io.BytesIO()
    doc.save(buf)
    raw_bytes = buf.getvalue()

    parsed = parse_document_bytes("witness_01.docx", raw_bytes)
    assert len(parsed.file_sha256) == 64
    assert "14 pallets" in parsed.raw_text

    chunks = chunk_text_with_spans(parsed.raw_text, max_chars=110, overlap_sentences=1)
    assert len(chunks) >= 2
    for ch in chunks:
        # Strict zero-hallucination span invariant
        assert parsed.raw_text[ch.char_start : ch.char_end] == ch.text


def test_quote_aligner_exact_fuzzy_and_rejects_hallucinations() -> None:
    raw = "A blue delivery van pulled into the North Loading Dock at 8:15 PM on March 14, 2025, right before the alarm sounded."

    exact = align_quote_to_source("North Loading Dock at 8:15 PM on March 14, 2025", raw)
    assert exact is not None
    assert exact.match_type == "exact"
    assert raw[exact.char_start : exact.char_end] == exact.exact_quote

    # Minor punctuation/case drift snaps cleanly back to verbatim source span
    fuzzy = align_quote_to_source("blue delivery van pulled into north loading dock at 8:15 pm on march 14 2025", raw)
    assert fuzzy is not None
    assert raw[fuzzy.char_start : fuzzy.char_end] == fuzzy.exact_quote

    # Completely invented quote must be rejected
    bogus = align_quote_to_source("The red helicopter landed on the roof at midnight with 90 gold bars.", raw)
    assert bogus is None


def test_forensic_database_persistence_and_audit_log() -> None:
    engine = init_db(build_engine("sqlite:///:memory:"))
    session_factory = make_session_factory(engine)
    with session_factory() as db:
        case = Case(case_number="CASE-2025-999", title="Test Audit Case", created_by="det_412")
        db.add(case)
        db.flush()

        parsed = parse_plain_text("s1.txt", "Blue van arrived at North Gate at 20:15 on March 14.")
        stmt = Statement(
            case_id=case.id,
            statement_key="S1",
            doc_type="WITNESS_STATEMENT",
            title="Witness 1",
            author="A. Pendelton",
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

        db.add(
            FactRecord(
                case_id=case.id,
                statement_id=stmt.id,
                category="DATE",
                entity="blue van",
                claim_summary="Arrived 2025-03-14 20:15",
                raw_value="20:15 on March 14",
                exact_quote=parsed.raw_text,
                char_start=0,
                char_end=len(parsed.raw_text),
                model_id="Qwen2.5-7B-Instruct-4bit",
                adapter_version="for07-v2",
            )
        )
        db.add(
            DiscrepancyFlag(
                case_id=case.id,
                statement_a_id=stmt.id,
                statement_b_id=stmt.id,
                category="DATE",
                status="potential_contradiction",
                severity="high",
                confidence=0.91,
                excerpt_a_quote=parsed.raw_text,
                excerpt_a_start=0,
                excerpt_a_end=len(parsed.raw_text),
                excerpt_b_quote=parsed.raw_text,
                excerpt_b_start=0,
                excerpt_b_end=len(parsed.raw_text),
                neutral_explanation="Dates differ by 2 days.",
                benign_explanations_json='["Possible recollection slip."]',
                model_id="Qwen2.5-7B-Instruct-4bit",
                adapter_version="for07-v2",
            )
        )
        record_audit(
            db,
            actor_id="det_412",
            action="INGEST_STATEMENT",
            target_type="statement",
            target_id=stmt.id,
            case_id=case.id,
            details={"sha256": parsed.file_sha256},
        )
        db.commit()

        assert db.query(Statement).count() == 1
        assert db.query(FactRecord).count() == 1
        assert db.query(DiscrepancyFlag).first().review_status == "unreviewed"


def test_symbolic_date_checker() -> None:
    # 12h vs 24h exact match
    m = check_dates("8:15 PM on March 14, 2025", "2025-03-14 20:15 hrs")
    assert m["status"] == "match"

    # 2-day discrepancy
    d = check_dates("20:15 on 14 March 2025", "20:15 on 16 March 2025")
    assert d["status"] == "mismatch"
    assert d["delta"] == "2 day(s)"

    # 12-hour AM/PM slip
    ampm = check_dates("8:15 AM on March 14, 2025", "8:15 PM on March 14, 2025")
    assert ampm["status"] == "mismatch"
    assert ampm["am_pm_slip"] is True

    # Approximate wording within tolerance
    approx = check_dates("around 8:00 PM on March 14, 2025", "20:07 hrs on March 14, 2025")
    assert approx["status"] == "within_rounding_tolerance"

    # Vague vs specific
    vague = check_dates("the evening of March 14, 2025", "20:15 hrs on March 14, 2025")
    assert vague["status"] == "compatible"


def test_symbolic_quantity_checker() -> None:
    # Word vs digit exact match
    assert check_quantities("fourteen pallets", "14 pallets")["status"] == "match"

    # Count mismatch
    cnt = check_quantities("14 pallets", "18 pallets")
    assert cnt["status"] == "mismatch"
    assert cnt["diff"] == 4.0

    # Unit confusion: 120 kg vs 120 lbs (Demo Case 2!)
    wt = check_quantities("120 kg", "120 lbs")
    assert wt["status"] == "mismatch"
    assert wt["unit_mismatch"] is True

    # Rounding tolerance: about 20 cartons vs 19 cartons (Demo Case 3!)
    rnd = check_quantities("about 20 cartons", "19 cartons")
    assert rnd["status"] == "within_rounding_tolerance"

    # Currency mismatch
    money = check_quantities("$42,000", "$48,500")
    assert money["status"] == "mismatch"
    assert money["diff"] == 6500.0


def test_symbolic_sequence_dag_checker() -> None:
    # Contradictory order -> cycle detected even with slightly varied wording
    res = check_sequence([
        SequenceRelation("blue van arrived", "before", "the perimeter alarm sounded", "S1"),
        SequenceRelation("blue van arrived", "after", "perimeter alarm sounded", "S2"),
    ])
    assert res["status"] == "mismatch"
    assert res["cycle_detected"] is True
    assert len(res["cycles"]) == 1
    assert set(res["cycles"][0]["statements"]) == {"S1", "S2"}

    # Consistent chain -> topological order, no cycles
    ok = check_sequence([
        SequenceRelation("van arrived", "before", "alarm sounded", "S1"),
        SequenceRelation("alarm sounded", "before", "unit 14 arrived", "S3"),
    ])
    assert ok["status"] == "compatible"
    assert ok["cycle_detected"] is False
    assert len(ok["topological_order"]) == 3


def test_symbolic_location_checker_and_bundle() -> None:
    # Dual presence mismatch at overlapping time
    dual = check_location_overlap(
        "North Loading Dock",
        "East Gate",
        dt_a="2025-03-14 20:15 hrs",
        dt_b="2025-03-14 20:20 hrs",
    )
    assert dual["status"] == "mismatch"
    assert dual["overlap"] is True

    # Broad area vs specific dock -> compatible
    broad = check_location_overlap("the warehouse area", "North Loading Dock")
    assert broad["status"] == "compatible"

    # Bundled hints for Phase 1 regression pair
    hints = build_symbolic_hints(
        date_a="20:15 on 14 March 2025",
        date_b="20:15 on 16 March 2025",
        loc_a="North Gate",
        loc_b="East Gate",
        sequence_relations=[
            SequenceRelation("van arrived", "before", "alarm sounded", "A"),
            SequenceRelation("van arrived", "after", "alarm sounded", "B"),
        ],
    )
    assert hints["date_check"]["status"] == "mismatch"
    assert hints["sequence_check"]["cycle_detected"] is True


def test_offline_hybrid_rag_and_nli_on_demo_case() -> None:
    demo = json.loads((ROOT / "data" / "demo_cases" / "case_01_harbor_warehouse.json").read_text(encoding="utf-8"))
    embedder = LocalEmbedder(device="cpu")
    nli = LocalNLIPreFilter(device="cpu")
    index = HybridCaseIndex(ephemeral=True, embed_fn=embedder.encode)

    indexed: list[IndexedChunk] = []
    for stmt in demo["statements"]:
        for ch in chunk_text_with_spans(stmt["text"], max_chars=260, overlap_sentences=0):
            indexed.append(
                IndexedChunk(
                    chunk_id=f"{stmt['statement_id']}_{ch.chunk_index}",
                    case_id=demo["case_id"],
                    statement_id=stmt["statement_id"],
                    statement_title=stmt["title"],
                    doc_type=stmt["doc_type"],
                    text=ch.text,
                    char_start=ch.char_start,
                    char_end=ch.char_end,
                    page_number=ch.page_number,
                )
            )
    count = index.index_chunks(demo["case_id"], indexed)
    assert count >= len(demo["statements"])

    # Cross-statement search from S1 excluding S1 must surface S2/S3/S4
    hits = index.search(
        demo["case_id"],
        "blue delivery van North Loading Dock 14 pallets perimeter alarm",
        top_k=4,
        exclude_statement_id="S1",
    )
    assert hits
    assert all(h.chunk.statement_id != "S1" for h in hits)
    assert any(h.chunk.statement_id == "S2" for h in hits)

    # Local offline DeBERTa NLI catches contradiction between S1 and S2 excerpts
    scores = nli.score_pairs([
        (
            "A blue delivery van pulled into the North Loading Dock at 8:15 PM on March 14, 2025, right before the perimeter alarm sounded.",
            "Initial walkthrough with the night guard placed the blue delivery van at the East Gate at 20:15 hrs on March 16, 2025, after the perimeter alarm sounded.",
        )
    ])
    assert scores[0].label == "contradiction"
    assert scores[0].contradiction > 0.7
