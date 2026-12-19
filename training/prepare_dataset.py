"""Generate synthetic FOR07 dataset splits and run a strict 100% quality gate."""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pydantic import ValidationError

from backend.app.prompts import TASK_A_SYSTEM_PROMPT, TASK_B_SYSTEM_PROMPT
from backend.app.schemas import (
    ComparisonResult,
    FactExtractionResult,
    find_accusatory_terms,
)
from data.generator.build_cases import generate_all


def extract_task_a_statement(user_msg: str) -> str:
    match = re.search(r"STATEMENT:\n(.+?)\n\nExtract all", user_msg, flags=re.DOTALL)
    if not match:
        raise ValueError("Could not parse STATEMENT block from Task A user message.")
    return match.group(1)


def extract_task_b_statements(user_msg: str) -> tuple[str, str]:
    match_a = re.search(r"STATEMENT_A \(.+?\):\n(.+?)\n\nSTATEMENT_B \(", user_msg, flags=re.DOTALL)
    match_b = re.search(
        r"STATEMENT_B \(.+?\):\n(.+?)(?:\n\nSYMBOLIC_HINTS:|\n\nCompare Statement A)",
        user_msg,
        flags=re.DOTALL,
    )
    if not match_a or not match_b:
        raise ValueError("Could not parse STATEMENT_A / STATEMENT_B blocks from Task B user message.")
    return match_a.group(1), match_b.group(1)


def validate_split(path: Path) -> dict[str, object]:
    task_counts: Counter[str] = Counter()
    status_counts: Counter[str] = Counter()
    conflict_cat_counts: Counter[str] = Counter()
    max_chars = 0
    quote_failures = 0
    neutrality_failures = 0
    schema_failures = 0
    total = 0

    with path.open("r", encoding="utf-8") as f:
        for line_no, raw in enumerate(f, start=1):
            total += 1
            row = json.loads(raw)
            messages = row["messages"]
            assert len(messages) == 3, f"{path}:{line_no} expected 3 messages"
            sys_msg, user_msg, asst_msg = (m["content"] for m in messages)
            max_chars = max(max_chars, len(sys_msg) + len(user_msg) + len(asst_msg))

            try:
                payload = json.loads(asst_msg)
            except json.JSONDecodeError as exc:
                schema_failures += 1
                print(f"[FAIL] {path.name}:{line_no} invalid JSON: {exc}")
                continue

            if sys_msg == TASK_A_SYSTEM_PROMPT:
                task_counts["task_a"] += 1
                try:
                    parsed = FactExtractionResult.model_validate(payload)
                except (ValidationError, ValueError) as exc:
                    schema_failures += 1
                    print(f"[FAIL] {path.name}:{line_no} Task A schema: {exc}")
                    continue
                stmt_text = extract_task_a_statement(user_msg)
                for fact in parsed.facts:
                    if fact.exact_quote not in stmt_text:
                        quote_failures += 1
                        print(f"[FAIL] {path.name}:{line_no} Task A non-verbatim quote: {fact.exact_quote!r}")
                    if find_accusatory_terms(fact.claim_summary):
                        neutrality_failures += 1
            elif sys_msg == TASK_B_SYSTEM_PROMPT:
                task_counts["task_b"] += 1
                try:
                    parsed_b = ComparisonResult.model_validate(payload)
                except (ValidationError, ValueError) as exc:
                    schema_failures += 1
                    print(f"[FAIL] {path.name}:{line_no} Task B schema: {exc}")
                    continue
                status_counts[parsed_b.status] += 1
                stmt_a, stmt_b = extract_task_b_statements(user_msg)
                if find_accusatory_terms(parsed_b.summary):
                    neutrality_failures += 1
                for item in parsed_b.conflicts:
                    conflict_cat_counts[item.category] += 1
                    if item.excerpt_a_quote not in stmt_a:
                        quote_failures += 1
                        print(f"[FAIL] {path.name}:{line_no} quote A missing: {item.excerpt_a_quote!r}")
                    if item.excerpt_b_quote not in stmt_b:
                        quote_failures += 1
                        print(f"[FAIL] {path.name}:{line_no} quote B missing: {item.excerpt_b_quote!r}")
                    if find_accusatory_terms(item.neutral_explanation):
                        neutrality_failures += 1
                    for b in item.benign_explanations:
                        if find_accusatory_terms(b):
                            neutrality_failures += 1
            else:
                schema_failures += 1
                print(f"[FAIL] {path.name}:{line_no} unknown system prompt")

    return {
        "split": path.stem,
        "total": total,
        "tasks": dict(task_counts),
        "statuses": dict(status_counts),
        "conflict_categories": dict(conflict_cat_counts),
        "max_chars": max_chars,
        "approx_max_tokens": round(max_chars / 3.5),
        "schema_failures": schema_failures,
        "quote_failures": quote_failures,
        "neutrality_failures": neutrality_failures,
    }


def main() -> None:
    print("Generating police-domain synthetic dataset & demo cases...")
    counts = generate_all()
    print(f"Generated counts: {counts}\n")

    data_dir = ROOT / "data" / "processed"
    failed = False
    for split in ("train", "valid", "test"):
        report = validate_split(data_dir / f"{split}.jsonl")
        print(json.dumps(report, indent=2))
        if (
            report["schema_failures"]
            or report["quote_failures"]
            or report["neutrality_failures"]
            or report["approx_max_tokens"] > 1800  # type: ignore[operator]
        ):
            failed = True

    if failed:
        print("\nQUALITY GATE FAILED.")
        sys.exit(1)
    print("\nQUALITY GATE PASSED: 100% schema valid, 100% verbatim quotes, 0 accusatory terms.")


if __name__ == "__main__":
    main()
