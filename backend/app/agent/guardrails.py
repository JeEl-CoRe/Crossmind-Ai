"""Non-accusatory forensic guardrail critic and verbatim span verification."""

from __future__ import annotations

import re
from dataclasses import dataclass

from backend.app.ingestion.parser import AlignedSpan, align_quote_to_source
from backend.app.schemas import (
    BANNED_ACCUSATORY_PATTERNS,
    DiscrepancyItem,
    find_accusatory_terms,
)

ADVISORY_DISCLAIMER = (
    "ADVISORY TOOL ONLY: Flagged inconsistencies highlight excerpts that merit human "
    "verification and are NOT proof of wrongdoing, deception, or intent."
)

_NEUTRAL_REPLACEMENTS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\blied\b", re.IGNORECASE), "reported differently"),
    (re.compile(r"\blying\b", re.IGNORECASE), "reporting differently"),
    (re.compile(r"\bliar\b", re.IGNORECASE), "witness"),
    (re.compile(r"\bfabricat\w*\b", re.IGNORECASE), "unverified detail"),
    (re.compile(r"\bguilty\b", re.IGNORECASE), "associated with a discrepancy"),
    (re.compile(r"\bdecepti\w*\b", re.IGNORECASE), "inconsistent"),
    (re.compile(r"\bdeceiv\w*\b", re.IGNORECASE), "differ from"),
    (re.compile(r"\bfraud\w*\b", re.IGNORECASE), "discrepancy"),
    (re.compile(r"\bfalsif\w*\b", re.IGNORECASE), "mismatched"),
    (re.compile(r"\bperjur\w*\b", re.IGNORECASE), "conflicting statement"),
    (re.compile(r"\bcover[- ]?up\b", re.IGNORECASE), "unexplained gap"),
    (re.compile(r"\bdeliberately false\b", re.IGNORECASE), "inconsistent"),
    (re.compile(r"\bintentionally false\b", re.IGNORECASE), "inconsistent"),
    (re.compile(r"\bmade up\b", re.IGNORECASE), "uncorroborated"),
    (re.compile(r"\bdishonest\w*\b", re.IGNORECASE), "inconsistent"),
)

DEFAULT_BENIGN_FALLBACK = (
    "Possible recollection difference, clerical transcription typo, or separate occurrence requiring human verification."
)


@dataclass(frozen=True)
class GroundedDiscrepancy:
    item: DiscrepancyItem
    span_a: AlignedSpan
    span_b: AlignedSpan
    was_sanitized: bool


def sanitize_neutral_text(text: str) -> tuple[str, bool]:
    """Rewrite any prohibited accusatory language into strictly neutral forensic phrasing."""
    if not find_accusatory_terms(text):
        return text, False

    cleaned = text
    for pat, repl in _NEUTRAL_REPLACEMENTS:
        cleaned = pat.sub(repl, cleaned)

    # Catch-all pass if any banned pattern remains
    for pat in BANNED_ACCUSATORY_PATTERNS:
        cleaned = pat.sub("inconsistent", cleaned)
    return cleaned, True


def enforce_discrepancy_guardrails(
    item: DiscrepancyItem,
    stmt_a_text: str,
    stmt_b_text: str,
) -> GroundedDiscrepancy | None:
    """Verify verbatim source grounding and enforce non-accusatory policy.

    Returns None if either excerpt cannot be grounded verbatim in its source document.
    """
    span_a = align_quote_to_source(item.excerpt_a_quote, stmt_a_text)
    span_b = align_quote_to_source(item.excerpt_b_quote, stmt_b_text)
    if span_a is None or span_b is None:
        return None

    clean_expl, mod1 = sanitize_neutral_text(item.neutral_explanation)
    clean_benigns: list[str] = []
    mod_any = mod1
    for b in item.benign_explanations:
        cb, mod_b = sanitize_neutral_text(b)
        mod_any = mod_any or mod_b
        if cb.strip():
            clean_benigns.append(cb.strip())
    if not clean_benigns:
        clean_benigns = [DEFAULT_BENIGN_FALLBACK]

    grounded_item = DiscrepancyItem(
        category=item.category,
        severity=item.severity,
        confidence=item.confidence,
        excerpt_a_quote=span_a.exact_quote,
        excerpt_b_quote=span_b.exact_quote,
        neutral_explanation=clean_expl,
        benign_explanations=clean_benigns[:3],
        needs_human_review=True,
    )
    return GroundedDiscrepancy(
        item=grounded_item,
        span_a=span_a,
        span_b=span_b,
        was_sanitized=mod_any,
    )
