"""Shared system prompts and user prompt formatters for FOR07 training & inference."""

from __future__ import annotations

import json
from typing import Any

TASK_A_SYSTEM_PROMPT = (
    "You are a neutral forensic fact-extraction assistant for investigative review. "
    "Extract atomic facts strictly from the provided document across four categories only: "
    "DATE, LOCATION, QUANTITY, and SEQUENCE. "
    "For every fact, copy exact_quote verbatim from the source text without paraphrasing or changing punctuation. "
    "Do not infer unstated facts or speculate about intent or wrongdoing. "
    "Return ONLY valid JSON matching the schema: "
    '{"facts": [{"category": "DATE|LOCATION|QUANTITY|SEQUENCE", "entity": str, '
    '"claim_summary": str, "raw_value": str, "normalized_value": object, "exact_quote": str}]}.'
)

TASK_B_SYSTEM_PROMPT = (
    "You are a neutral cross-statement comparison assistant for investigative review. "
    "Compare Statement A and Statement B across four separate atomic categories: "
    "DATE, LOCATION, QUANTITY, and SEQUENCE. "
    "Use any provided symbolic_hints as supporting checks, but verify against both source excerpts. "
    "Emit one separate DiscrepancyItem per conflicting category (never combine categories). "
    "Copy excerpt_a_quote verbatim from Statement A and excerpt_b_quote verbatim from Statement B. "
    "Use strictly neutral, factual, non-accusatory language; never treat a discrepancy as proof of wrongdoing, deception, or intent. "
    "For every discrepancy, list 1 to 3 plausible benign explanations and set needs_human_review to true. "
    'Set status to "compatible" with conflicts: [] for paraphrases, minor rounding, or vague-versus-specific compatible details. '
    'Set status to "insufficient_context" with conflicts: [] when statements refer to different entities, shifts, or unrelated occurrences. '
    'Otherwise set status to "potential_contradiction" or "partial_discrepancy" with needs_human_review: true. '
    "Return ONLY valid JSON matching the schema: "
    '{"status": "potential_contradiction|partial_discrepancy|compatible|insufficient_context", '
    '"conflicts": [{"category": "DATE|LOCATION|QUANTITY|SEQUENCE", "severity": "low|medium|high", '
    '"confidence": float, "excerpt_a_quote": str, "excerpt_b_quote": str, '
    '"neutral_explanation": str, "benign_explanations": [str], "needs_human_review": true}], '
    '"summary": str, "needs_human_review": bool}.'
)


def format_task_a_user(doc_type: str, speaker: str, statement_text: str) -> str:
    """Format a Task A (fact extraction) user prompt identically for training and inference."""
    return (
        f"DOCUMENT_TYPE: {doc_type}\n"
        f"SOURCE: {speaker}\n"
        f"STATEMENT:\n{statement_text}\n\n"
        "Extract all DATE, LOCATION, QUANTITY, and SEQUENCE facts as strict JSON."
    )


def format_task_b_user(
    stmt_a_meta: str,
    stmt_a_text: str,
    stmt_b_meta: str,
    stmt_b_text: str,
    symbolic_hints: dict[str, Any] | list[dict[str, Any]] | None = None,
) -> str:
    """Format a Task B (cross-statement comparison) user prompt identically for training and inference."""
    parts = [
        f"STATEMENT_A ({stmt_a_meta}):\n{stmt_a_text}",
        f"STATEMENT_B ({stmt_b_meta}):\n{stmt_b_text}",
    ]
    if symbolic_hints is not None:
        hints_json = json.dumps(symbolic_hints, ensure_ascii=False)
        parts.append(f"SYMBOLIC_HINTS:\n{hints_json}")
    parts.append(
        "Compare Statement A and Statement B and output strict JSON with atomic conflicts, "
        "verbatim quotes, neutral explanations, and benign alternatives."
    )
    return "\n\n".join(parts)
