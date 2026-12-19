"""Unit and quality-gate tests for Phase 2 schemas, prompts, dataset, and demo cases."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.schemas import (
    ComparisonResult,
    DiscrepancyItem,
    ExtractedFact,
    FactExtractionResult,
    find_accusatory_terms,
)
from training.prepare_dataset import validate_split


def test_find_accusatory_terms_flags_violations() -> None:
    assert find_accusatory_terms("The witness lied about the time.") == ["lied"]
    assert find_accusatory_terms("This looks like fraudulent fabrication.") != []
    assert find_accusatory_terms("Statements differ by 2 days; possible clerical typo.") == []


def test_comparison_result_enforces_human_review_and_consistency() -> None:
    item = DiscrepancyItem(
        category="DATE",
        severity="high",
        confidence=0.9,
        excerpt_a_quote="March 14",
        excerpt_b_quote="March 16",
        neutral_explanation="Dates differ by 2 days.",
        benign_explanations=["Possible recollection slip."],
        needs_human_review=True,
    )
    valid = ComparisonResult(
        status="potential_contradiction",
        conflicts=[item],
        summary="Potential date discrepancy for human review.",
        needs_human_review=True,
    )
    assert valid.needs_human_review is True

    with pytest.raises(ValidationError):
        DiscrepancyItem(
            category="DATE",
            severity="high",
            confidence=0.9,
            excerpt_a_quote="a",
            excerpt_b_quote="b",
            neutral_explanation="x",
            benign_explanations=["y"],
            needs_human_review=False,
        )

    with pytest.raises(ValidationError):
        ComparisonResult(
            status="compatible",
            conflicts=[item],
            summary="Should fail when compatible has conflicts.",
            needs_human_review=False,
        )


def test_fact_extraction_schema_valid() -> None:
    res = FactExtractionResult(
        facts=[
            ExtractedFact(
                category="SEQUENCE",
                entity="alarm / van",
                claim_summary="van arrived before alarm sounded",
                raw_value="van arrived before the alarm sounded",
                normalized_value={"event_a": "van arrived", "relation": "before", "event_b": "alarm sounded"},
                exact_quote="The van arrived before the alarm sounded.",
            )
        ]
    )
    assert len(res.facts) == 1


@pytest.mark.parametrize("split", ["train", "valid", "test"])
def test_dataset_splits_pass_quality_gate(split: str) -> None:
    path = ROOT / "data" / "processed" / f"{split}.jsonl"
    assert path.exists(), f"Missing {path}; run training/prepare_dataset.py first."
    report = validate_split(path)
    assert report["schema_failures"] == 0
    assert report["quote_failures"] == 0
    assert report["neutrality_failures"] == 0
    assert report["approx_max_tokens"] <= 1800  # type: ignore[operator]


def test_splits_have_no_prompt_leakage() -> None:
    seen: dict[str, set[str]] = {}
    for split in ("train", "valid", "test"):
        path = ROOT / "data" / "processed" / f"{split}.jsonl"
        prompts: set[str] = set()
        with path.open("r", encoding="utf-8") as f:
            for line in f:
                row = json.loads(line)
                prompts.add(row["messages"][1]["content"])
        seen[split] = prompts
    assert seen["train"].isdisjoint(seen["valid"])
    assert seen["train"].isdisjoint(seen["test"])
    assert seen["valid"].isdisjoint(seen["test"])


def test_demo_cases_present_and_well_formed() -> None:
    demo_dir = ROOT / "data" / "demo_cases"
    expected = [
        "case_01_harbor_warehouse.json",
        "case_02_express_freight.json",
        "case_03_evidence_locker.json",
    ]
    for fname in expected:
        p = demo_dir / fname
        assert p.exists(), f"Missing demo case {p}"
        data = json.loads(p.read_text(encoding="utf-8"))
        assert data["case_id"].startswith("DEMO-")
        assert len(data["statements"]) >= 3
        assert len(data["expected_discrepancies"]) >= 3
        for stmt in data["statements"]:
            assert stmt["statement_id"]
            assert stmt["text"].strip()
            assert find_accusatory_terms(stmt["text"]) == []
