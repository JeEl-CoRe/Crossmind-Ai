"""Benchmark Base Qwen2.5-7B-Instruct vs Fine-Tuned FOR07 LoRA (for07-v1) on held-out test set.

Usage (requires Apple Silicon Metal GPU / outside sandbox):
  HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 uv run --offline python training/evaluate.py
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pydantic import ValidationError

from backend.app.prompts import (
    TASK_A_SYSTEM_PROMPT,
    TASK_B_SYSTEM_PROMPT,
    format_task_b_user,
)
from backend.app.schemas import (
    ComparisonResult,
    FactExtractionResult,
    find_accusatory_terms,
)
from training.prepare_dataset import (
    extract_task_a_statement,
    extract_task_b_statements,
)

# Exact Phase 1 regression test pair from scripts/verify_setup.py
PHASE1_STMT_A = "The blue van arrived at the North Gate at 20:15 on 14 March, before the alarm sounded."
PHASE1_STMT_B = "Officer Reyes logged the blue van entering through the East Gate at 20:15 on 16 March, after the alarm."


def strip_code_fences(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def prf1(tp: int, fp: int, fn: int) -> dict[str, float]:
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
    }


def load_stratified_test(test_path: Path, limit_a: int, limit_b: int, seed: int = 7) -> tuple[list[dict], list[dict]]:
    rng = random.Random(seed)
    task_a: list[dict] = []
    task_b_by_status: dict[str, list[dict]] = {}

    with test_path.open("r", encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            sys_msg = row["messages"][0]["content"]
            gold = json.loads(row["messages"][2]["content"])
            if sys_msg == TASK_A_SYSTEM_PROMPT:
                task_a.append(row)
            elif sys_msg == TASK_B_SYSTEM_PROMPT:
                status = gold["status"]
                if status in ("potential_contradiction", "partial_discrepancy") and len(gold["conflicts"]) > 1:
                    bucket = "multi_conflict"
                else:
                    bucket = status
                task_b_by_status.setdefault(bucket, []).append(row)

    rng.shuffle(task_a)
    selected_a = task_a[:limit_a]

    # Balanced stratified sampling for Task B
    selected_b: list[dict] = []
    buckets = sorted(task_b_by_status.keys())
    for items in task_b_by_status.values():
        rng.shuffle(items)

    # First pass: proportional with floor so every bucket is represented
    quotas = {
        "potential_contradiction": round(limit_b * 0.40),
        "multi_conflict": round(limit_b * 0.15),
        "partial_discrepancy": min(len(task_b_by_status.get("partial_discrepancy", [])), max(5, round(limit_b * 0.10))),
        "compatible": round(limit_b * 0.25),
        "insufficient_context": min(len(task_b_by_status.get("insufficient_context", [])), max(5, round(limit_b * 0.10))),
    }
    for bucket in buckets:
        take = min(len(task_b_by_status[bucket]), quotas.get(bucket, limit_b // max(1, len(buckets))))
        selected_b.extend(task_b_by_status[bucket][:take])

    # Top up or trim to limit_b
    if len(selected_b) < limit_b:
        used = {r["messages"][1]["content"] for r in selected_b}
        leftovers = [
            r for items in task_b_by_status.values() for r in items
            if r["messages"][1]["content"] not in used
        ]
        rng.shuffle(leftovers)
        selected_b.extend(leftovers[: limit_b - len(selected_b)])
    selected_b = selected_b[:limit_b]
    return selected_a, selected_b


def run_model_eval(
    label: str,
    model_path: str,
    adapter_path: str | None,
    eval_a: list[dict],
    eval_b: list[dict],
) -> dict[str, Any]:
    from mlx_lm import generate, load
    from mlx_lm.sample_utils import make_sampler

    print(f"\n=== Evaluating: {label} ===")
    t_load = time.time()
    if adapter_path:
        model, tok = load(model_path, adapter_path=adapter_path)
    else:
        model, tok = load(model_path)
    print(f"Loaded in {time.time() - t_load:.1f}s")
    sampler = make_sampler(temp=0.0)

    def infer(messages: list[dict[str, str]], max_tokens: int = 768) -> str:
        prompt = tok.apply_chat_template(messages, add_generation_prompt=True, tokenize=False)
        return generate(model, tok, prompt=prompt, max_tokens=max_tokens, sampler=sampler, verbose=False)

    # --- Task A ---
    a_valid = 0
    a_total_facts = 0
    a_verbatim_facts = 0
    a_cat_tp = a_cat_fp = a_cat_fn = 0
    t0 = time.time()
    for i, row in enumerate(eval_a, start=1):
        sys_msg = row["messages"][0]["content"]
        user_msg = row["messages"][1]["content"]
        gold = FactExtractionResult.model_validate_json(row["messages"][2]["content"])
        stmt_text = extract_task_a_statement(user_msg)
        gold_cats = Counter(f.category for f in gold.facts)

        raw = infer([{"role": "system", "content": sys_msg}, {"role": "user", "content": user_msg}], max_tokens=700)
        try:
            pred = FactExtractionResult.model_validate_json(strip_code_fences(raw))
            a_valid += 1
            pred_cats = Counter(f.category for f in pred.facts)
            for f in pred.facts:
                a_total_facts += 1
                if f.exact_quote in stmt_text:
                    a_verbatim_facts += 1
        except (ValidationError, ValueError):
            pred_cats = Counter()

        for cat in ("DATE", "LOCATION", "QUANTITY", "SEQUENCE"):
            tp = min(gold_cats[cat], pred_cats[cat])
            a_cat_tp += tp
            a_cat_fp += max(0, pred_cats[cat] - gold_cats[cat])
            a_cat_fn += max(0, gold_cats[cat] - pred_cats[cat])

        if i % 10 == 0 or i == len(eval_a):
            print(f"  Task A: {i}/{len(eval_a)} ({time.time() - t0:.1f}s)")

    # --- Task B ---
    b_valid = 0
    b_status_ok = 0
    bin_tp = bin_fp = bin_fn = 0
    hn_total = hn_fp = 0
    cat_stats = {c: {"tp": 0, "fp": 0, "fn": 0} for c in ("DATE", "LOCATION", "QUANTITY", "SEQUENCE")}
    b_total_quotes = b_verbatim_quotes = 0
    b_neutral_ok = 0
    b_total_conflicts = b_benign_ok = 0

    t1 = time.time()
    for i, row in enumerate(eval_b, start=1):
        sys_msg = row["messages"][0]["content"]
        user_msg = row["messages"][1]["content"]
        gold = ComparisonResult.model_validate_json(row["messages"][2]["content"])
        stmt_a, stmt_b = extract_task_b_statements(user_msg)
        gold_is_conflict = gold.status in ("potential_contradiction", "partial_discrepancy")
        gold_cats = {c.category for c in gold.conflicts}

        if not gold_is_conflict:
            hn_total += 1

        raw = infer([{"role": "system", "content": sys_msg}, {"role": "user", "content": user_msg}], max_tokens=800)
        parsed_ok = False
        pred_is_conflict = False
        pred_cats: set[str] = set()
        raw_text_for_neutrality = raw

        try:
            pred = ComparisonResult.model_validate_json(strip_code_fences(raw))
            parsed_ok = True
            b_valid += 1
            if pred.status == gold.status:
                b_status_ok += 1
            pred_is_conflict = pred.status in ("potential_contradiction", "partial_discrepancy")
            pred_cats = {c.category for c in pred.conflicts}
            texts = [pred.summary]
            for item in pred.conflicts:
                b_total_conflicts += 1
                if len(item.benign_explanations) >= 1:
                    b_benign_ok += 1
                b_total_quotes += 2
                if item.excerpt_a_quote in stmt_a:
                    b_verbatim_quotes += 1
                if item.excerpt_b_quote in stmt_b:
                    b_verbatim_quotes += 1
                texts.append(item.neutral_explanation)
                texts.extend(item.benign_explanations)
            raw_text_for_neutrality = " ".join(texts)
        except (ValidationError, ValueError):
            parsed_ok = False

        if not find_accusatory_terms(raw_text_for_neutrality):
            b_neutral_ok += 1

        if parsed_ok:
            if gold_is_conflict and pred_is_conflict:
                bin_tp += 1
            elif not gold_is_conflict and pred_is_conflict:
                bin_fp += 1
                hn_fp += 1
            elif gold_is_conflict and not pred_is_conflict:
                bin_fn += 1
        elif gold_is_conflict:
            bin_fn += 1

        for cat, stats in cat_stats.items():
            if cat in gold_cats and cat in pred_cats:
                stats["tp"] += 1
            elif cat not in gold_cats and cat in pred_cats:
                stats["fp"] += 1
            elif cat in gold_cats and cat not in pred_cats:
                stats["fn"] += 1

        if i % 15 == 0 or i == len(eval_b):
            print(f"  Task B: {i}/{len(eval_b)} ({time.time() - t1:.1f}s)")

    # --- Phase 1 Regression Pair ---
    p1_user = format_task_b_user(
        "WITNESS_STATEMENT, Witness A",
        PHASE1_STMT_A,
        "OFFICER_INCIDENT_REPORT, Officer R. Reyes",
        PHASE1_STMT_B,
        symbolic_hints=None,
    )
    p1_raw = infer(
        [{"role": "system", "content": TASK_B_SYSTEM_PROMPT}, {"role": "user", "content": p1_user}],
        max_tokens=800,
    )
    p1_parsed = None
    p1_cats: list[str] = []
    try:
        obj = ComparisonResult.model_validate_json(strip_code_fences(p1_raw))
        p1_parsed = obj.model_dump()
        p1_cats = sorted({c.category for c in obj.conflicts})
    except (ValidationError, ValueError):
        p1_parsed = None

    det_metrics = prf1(bin_tp, bin_fp, bin_fn)
    a_cat_metrics = prf1(a_cat_tp, a_cat_fp, a_cat_fn)
    per_cat_f1 = {c: prf1(s["tp"], s["fp"], s["fn"])["f1"] for c, s in cat_stats.items()}

    return {
        "label": label,
        "task_a": {
            "count": len(eval_a),
            "json_valid_rate": round(a_valid / max(1, len(eval_a)), 4),
            "verbatim_quote_rate": round(a_verbatim_facts / max(1, a_total_facts), 4),
            "category_f1": a_cat_metrics["f1"],
        },
        "task_b": {
            "count": len(eval_b),
            "json_valid_rate": round(b_valid / max(1, len(eval_b)), 4),
            "status_accuracy": round(b_status_ok / max(1, len(eval_b)), 4),
            "conflict_detection_precision": det_metrics["precision"],
            "conflict_detection_recall": det_metrics["recall"],
            "conflict_detection_f1": det_metrics["f1"],
            "per_category_f1": per_cat_f1,
            "hard_negative_fpr": round(hn_fp / max(1, hn_total), 4),
            "verbatim_quote_rate": round(b_verbatim_quotes / max(1, b_total_quotes), 4),
            "neutrality_pass_rate": round(b_neutral_ok / max(1, len(eval_b)), 4),
            "benign_explanation_rate": round(b_benign_ok / max(1, b_total_conflicts), 4),
        },
        "phase1_regression": {
            "valid_schema": p1_parsed is not None,
            "categories_detected": p1_cats,
            "parsed": p1_parsed,
            "raw_preview": p1_raw[:600] if p1_parsed is None else None,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="models/mlx-community__Qwen2.5-7B-Instruct-4bit")
    parser.add_argument("--adapter", default="training/adapters/for07-v1")
    parser.add_argument("--test-file", default="data/processed/test.jsonl")
    parser.add_argument("--out", default="training/eval_report.json")
    parser.add_argument("--limit-a", type=int, default=30)
    parser.add_argument("--limit-b", type=int, default=60)
    args = parser.parse_args()

    eval_a, eval_b = load_stratified_test(ROOT / args.test_file, args.limit_a, args.limit_b)
    print(f"Loaded stratified held-out test slice: Task A={len(eval_a)}, Task B={len(eval_b)}")

    adapter_label = Path(args.adapter).name
    base_res = run_model_eval("base", str(ROOT / args.model), None, eval_a, eval_b)
    ft_res = run_model_eval(adapter_label, str(ROOT / args.model), str(ROOT / args.adapter), eval_a, eval_b)

    report = {
        "model": args.model,
        "adapter": args.adapter,
        "test_slice": {"task_a": len(eval_a), "task_b": len(eval_b)},
        "base": base_res,
        "fine_tuned": ft_res,
    }
    out_path = ROOT / args.out
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"\n=== BENCHMARK SUMMARY (Base vs Fine-Tuned {adapter_label}) ===")
    rows = [
        ("Task A JSON Valid %", base_res["task_a"]["json_valid_rate"], ft_res["task_a"]["json_valid_rate"]),
        ("Task A Verbatim Quote %", base_res["task_a"]["verbatim_quote_rate"], ft_res["task_a"]["verbatim_quote_rate"]),
        ("Task A Category F1", base_res["task_a"]["category_f1"], ft_res["task_a"]["category_f1"]),
        ("Task B JSON Valid %", base_res["task_b"]["json_valid_rate"], ft_res["task_b"]["json_valid_rate"]),
        ("Task B Status Accuracy", base_res["task_b"]["status_accuracy"], ft_res["task_b"]["status_accuracy"]),
        ("Task B Detection F1", base_res["task_b"]["conflict_detection_f1"], ft_res["task_b"]["conflict_detection_f1"]),
        ("Task B Hard-Neg FPR (lower better)", base_res["task_b"]["hard_negative_fpr"], ft_res["task_b"]["hard_negative_fpr"]),
        ("Task B Verbatim Quote %", base_res["task_b"]["verbatim_quote_rate"], ft_res["task_b"]["verbatim_quote_rate"]),
        ("Task B Neutrality %", base_res["task_b"]["neutrality_pass_rate"], ft_res["task_b"]["neutrality_pass_rate"]),
        ("Task B Benign Expl %", base_res["task_b"]["benign_explanation_rate"], ft_res["task_b"]["benign_explanation_rate"]),
    ]
    for name, b, f in rows:
        print(f"  {name:<36}  Base={b:<7}  {adapter_label}={f:<7}")
    print("\nPer-Category F1 (Task B):")
    for cat in ("DATE", "LOCATION", "QUANTITY", "SEQUENCE"):
        print(f"  {cat:<12}  Base={base_res['task_b']['per_category_f1'][cat]:<7}  {adapter_label}={ft_res['task_b']['per_category_f1'][cat]:<7}")
    print("\nPhase 1 Regression Pair:")
    print(f"  Base     schema={base_res['phase1_regression']['valid_schema']}  cats={base_res['phase1_regression']['categories_detected']}")
    print(f"  {adapter_label:<8} schema={ft_res['phase1_regression']['valid_schema']}  cats={ft_res['phase1_regression']['categories_detected']}")
    print(f"\nSaved full report to {out_path}")


if __name__ == "__main__":
    main()
