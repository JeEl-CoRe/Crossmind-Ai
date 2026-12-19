"""Court-safe Investigative Discrepancy Brief exporter (JSON & Markdown)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from backend.app.agent.guardrails import ADVISORY_DISCLAIMER
from backend.app.db.models import Case, DiscrepancyFlag, Statement

APPROVED_BRIEF_STATUSES = ("confirmed_discrepancy", "needs_follow_up")


def build_case_brief(
    db: Session,
    case: Case,
    *,
    exported_by: str,
    include_unreviewed: bool = False,
) -> dict[str, Any]:
    """Assemble a court-safe case brief with SHA-256 hashes and detective sign-off enforcement."""
    statements = (
        db.query(Statement)
        .filter(Statement.case_id == case.id)
        .order_by(Statement.id.asc())
        .all()
    )
    stmt_map = {s.id: s for s in statements}

    query = db.query(DiscrepancyFlag).filter(DiscrepancyFlag.case_id == case.id)
    if not include_unreviewed:
        query = query.filter(DiscrepancyFlag.review_status.in_(APPROVED_BRIEF_STATUSES))
    flags = query.order_by(DiscrepancyFlag.id.asc()).all()

    total_flags = db.query(DiscrepancyFlag).filter(DiscrepancyFlag.case_id == case.id).count()
    excluded_unreviewed = total_flags - len(flags)

    return {
        "brief_type": "INTERNAL_DRAFT_WITH_UNREVIEWED" if include_unreviewed else "DETECTIVE_REVIEWED_BRIEF",
        "advisory_disclaimer": ADVISORY_DISCLAIMER,
        "generated_at": datetime.now(UTC).isoformat(),
        "exported_by": exported_by,
        "case": {
            "id": case.id,
            "case_number": case.case_number,
            "title": case.title,
            "summary": case.summary,
        },
        "evidence_chain_of_custody": [
            {
                "statement_id": s.id,
                "statement_key": s.statement_key,
                "doc_type": s.doc_type,
                "title": s.title,
                "author": s.author,
                "reported_date": s.reported_date,
                "filename": s.filename,
                "file_sha256": s.file_sha256,
                "char_count": s.char_count,
            }
            for s in statements
        ],
        "summary_counts": {
            "included_flags": len(flags),
            "excluded_unreviewed_or_dismissed": excluded_unreviewed,
        },
        "discrepancies": [
            {
                "flag_id": f.id,
                "category": f.category,
                "status": f.status,
                "severity": f.severity,
                "confidence": f.confidence,
                "review_status": f.review_status,
                "reviewer_id": f.reviewer_id,
                "reviewer_notes": f.reviewer_notes,
                "reviewed_at": f.reviewed_at.isoformat() if f.reviewed_at else None,
                "statement_a": {
                    "statement_key": stmt_map[f.statement_a_id].statement_key,
                    "title": stmt_map[f.statement_a_id].title,
                    "file_sha256": stmt_map[f.statement_a_id].file_sha256,
                    "excerpt": f.excerpt_a_quote,
                    "char_start": f.excerpt_a_start,
                    "char_end": f.excerpt_a_end,
                },
                "statement_b": {
                    "statement_key": stmt_map[f.statement_b_id].statement_key,
                    "title": stmt_map[f.statement_b_id].title,
                    "file_sha256": stmt_map[f.statement_b_id].file_sha256,
                    "excerpt": f.excerpt_b_quote,
                    "char_start": f.excerpt_b_start,
                    "char_end": f.excerpt_b_end,
                },
                "neutral_explanation": f.neutral_explanation,
                "benign_explanations": json.loads(f.benign_explanations_json or "[]"),
                "symbolic_evidence": json.loads(f.symbolic_evidence_json or "{}"),
                "provenance": {
                    "model_id": f.model_id,
                    "adapter_version": f.adapter_version,
                    "nli_contradiction_score": f.nli_contradiction_score,
                },
            }
            for f in flags
        ],
    }


def render_brief_markdown(brief: dict[str, Any]) -> str:
    """Render a printable Markdown Discrepancy Brief with mandatory legal disclaimer."""
    lines = [
        f"# Investigative Discrepancy Brief — {brief['case']['case_number']}: {brief['case']['title']}",
        "",
        f"> **{brief['advisory_disclaimer']}**",
        "",
        f"- **Brief Type:** `{brief['brief_type']}`",
        f"- **Generated At:** `{brief['generated_at']}`",
        f"- **Exported By:** `{brief['exported_by']}`",
        (
            f"- **Included Discrepancies:** {brief['summary_counts']['included_flags']} "
            f"(Excluded unreviewed/dismissed: {brief['summary_counts']['excluded_unreviewed_or_dismissed']})"
        ),
        "",
        "## Evidence Chain of Custody (SHA-256)",
        "| Key | Document | Author | SHA-256 |",
        "| :--- | :--- | :--- | :--- |",
    ]
    for doc in brief["evidence_chain_of_custody"]:
        lines.append(
            f"| `{doc['statement_key']}` | {doc['title']} ({doc['doc_type']}) | {doc['author']} | `{doc['file_sha256'][:16]}...` |"
        )
    lines.append("")
    lines.append("## Side-by-Side Discrepancies")
    if not brief["discrepancies"]:
        lines.append("_No detective-approved discrepancies to include in this brief._")
    for idx, d in enumerate(brief["discrepancies"], start=1):
        lines.extend([
            f"### {idx}. [{d['category']}] ({d['severity'].upper()} · Review: `{d['review_status']}`)",
            f"- **Statement A (`{d['statement_a']['statement_key']}`, chars {d['statement_a']['char_start']}–{d['statement_a']['char_end']}):** \"{d['statement_a']['excerpt']}\"",
            f"- **Statement B (`{d['statement_b']['statement_key']}`, chars {d['statement_b']['char_start']}–{d['statement_b']['char_end']}):** \"{d['statement_b']['excerpt']}\"",
            f"- **Neutral Analysis:** {d['neutral_explanation']}",
            f"- **Plausible Benign Explanations:** {'; '.join(d['benign_explanations'])}",
            f"- **Detective Notes ({d['reviewer_id'] or 'unassigned'}):** {d['reviewer_notes'] or 'None'}",
            f"- **Model Provenance:** `{d['provenance']['model_id']}` (`{d['provenance']['adapter_version']}`)",
            "",
        ])
    lines.extend(["---", f"*{brief['advisory_disclaimer']}*"])
    return "\n".join(lines)
