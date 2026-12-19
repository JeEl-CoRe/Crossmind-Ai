"""Shared forensic Pydantic schemas and non-accusatory policy helpers for FOR07."""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

FactCategory = Literal["DATE", "LOCATION", "QUANTITY", "SEQUENCE"]
ComparisonStatus = Literal[
    "potential_contradiction",
    "partial_discrepancy",
    "compatible",
    "insufficient_context",
]
Severity = Literal["low", "medium", "high"]
DocumentType = Literal[
    "WITNESS_STATEMENT",
    "OFFICER_INCIDENT_REPORT",
    "DISPATCH_CAD_LOG",
    "CCTV_ACCESS_LOG",
    "EVIDENCE_PROPERTY_RECEIPT",
]


class ExtractedFact(BaseModel):
    """A single atomic fact extracted verbatim from a source statement."""

    category: FactCategory
    entity: str = Field(..., min_length=1)
    claim_summary: str = Field(..., min_length=1)
    raw_value: str = Field(..., min_length=1)
    normalized_value: dict[str, Any] = Field(default_factory=dict)
    exact_quote: str = Field(..., min_length=1)


class FactExtractionResult(BaseModel):
    """Structured output schema for Task A (verbatim atomic fact extraction)."""

    facts: list[ExtractedFact] = Field(default_factory=list)


class DiscrepancyItem(BaseModel):
    """A single atomic cross-statement discrepancy requiring human review."""

    category: FactCategory
    severity: Severity
    confidence: float = Field(..., ge=0.0, le=1.0)
    excerpt_a_quote: str = Field(..., min_length=1)
    excerpt_b_quote: str = Field(..., min_length=1)
    neutral_explanation: str = Field(..., min_length=1)
    benign_explanations: list[str] = Field(..., min_length=1, max_length=3)
    needs_human_review: bool = True

    @model_validator(mode="after")
    def enforce_human_review(self) -> DiscrepancyItem:
        if not self.needs_human_review:
            raise ValueError("Every discrepancy must set needs_human_review=True.")
        return self


class ComparisonResult(BaseModel):
    """Structured output schema for Task B (cross-statement comparison)."""

    status: ComparisonStatus
    conflicts: list[DiscrepancyItem] = Field(default_factory=list)
    summary: str = Field(..., min_length=1)
    needs_human_review: bool = False

    @model_validator(mode="after")
    def validate_consistency(self) -> ComparisonResult:
        if self.status in ("compatible", "insufficient_context") and self.conflicts:
            raise ValueError(
                f"conflicts must be empty when status is '{self.status}'."
            )
        if self.status in ("potential_contradiction", "partial_discrepancy"):
            if not self.conflicts:
                raise ValueError(
                    f"conflicts must be non-empty when status is '{self.status}'."
                )
            if not self.needs_human_review:
                raise ValueError(
                    "needs_human_review must be True when conflicts are reported."
                )
        return self


BANNED_ACCUSATORY_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\blied\b", re.IGNORECASE),
    re.compile(r"\blying\b", re.IGNORECASE),
    re.compile(r"\bliar\b", re.IGNORECASE),
    re.compile(r"\bfabricat\w*\b", re.IGNORECASE),
    re.compile(r"\bguilty\b", re.IGNORECASE),
    re.compile(r"\bdecepti\w*\b", re.IGNORECASE),
    re.compile(r"\bdeceiv\w*\b", re.IGNORECASE),
    re.compile(r"\bfraud\w*\b", re.IGNORECASE),
    re.compile(r"\bfalsif\w*\b", re.IGNORECASE),
    re.compile(r"\bperjur\w*\b", re.IGNORECASE),
    re.compile(r"\bcover[- ]?up\b", re.IGNORECASE),
    re.compile(r"\bdeliberately false\b", re.IGNORECASE),
    re.compile(r"\bintentionally false\b", re.IGNORECASE),
    re.compile(r"\bmade up\b", re.IGNORECASE),
    re.compile(r"\bdishonest\w*\b", re.IGNORECASE),
)


def find_accusatory_terms(text: str) -> list[str]:
    """Return any prohibited accusatory words or phrases found in text."""
    matches: list[str] = []
    for pattern in BANNED_ACCUSATORY_PATTERNS:
        for m in pattern.finditer(text):
            matches.append(m.group(0))
    return matches
