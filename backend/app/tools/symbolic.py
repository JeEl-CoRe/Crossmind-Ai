"""Deterministic forensic symbolic checkers (Date/Time, Quantity/Units, Sequence DAG, Location-Time).

These tools verify hard math, dates, unit conversions, and temporal ordering in Python so
the LLM never has to guess arithmetic or timeline logic.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import dateparser
import networkx as nx
from rapidfuzz import fuzz

APPROX_RE = re.compile(
    r"\b(about|around|approx(?:imately)?|roughly|nearly|almost|circa|est(?:imated)?)\b",
    re.IGNORECASE,
)

VAGUE_TIME_WINDOWS: dict[str, tuple[int, int]] = {
    "early morning": (4, 8),
    "morning": (5, 12),
    "midday": (11, 14),
    "noon": (11, 13),
    "afternoon": (12, 18),
    "evening": (17, 23),
    "night": (19, 24),
    "late night": (21, 24),
    "midnight": (23, 24),
}

BROAD_LOCATION_KEYWORDS = (
    "area",
    "compound",
    "facility",
    "complex",
    "grounds",
    "yard",
    "building",
    "site",
    "terminal",
    "warehouse",
    "depot",
)

NUMBER_WORDS: dict[str, float] = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20,
    "thirty": 30, "forty": 40, "fifty": 50, "hundred": 100,
}

# Weight conversion factors to kilograms
WEIGHT_TO_KG: dict[str, float] = {
    "kg": 1.0,
    "kgs": 1.0,
    "kilogram": 1.0,
    "kilograms": 1.0,
    "g": 0.001,
    "gram": 0.001,
    "grams": 0.001,
    "lb": 0.45359237,
    "lbs": 0.45359237,
    "pound": 0.45359237,
    "pounds": 0.45359237,
    "oz": 0.028349523,
    "ounce": 0.028349523,
    "ounces": 0.028349523,
}

TIME_EXPLICIT_RE = re.compile(r"\b(\d{1,2}:\d{2}(?:\s*(?:am|pm|hrs?))?|\d{1,2}\s*(?:am|pm))\b", re.IGNORECASE)
HRS_SUFFIX_RE = re.compile(r"\b(\d{1,2}:\d{2})\s*hrs?\b", re.IGNORECASE)


def _clean_date_text(raw: str) -> str:
    cleaned = HRS_SUFFIX_RE.sub(r"\1", raw)
    cleaned = APPROX_RE.sub("", cleaned)
    cleaned = re.sub(r"\bthe\s+(morning|afternoon|evening|night)\s+of\b", "", cleaned, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", cleaned).strip(" ,.;:()")


def parse_datetime_safe(raw: str, reference: datetime | None = None) -> tuple[datetime | None, bool]:
    """Parse a date/time phrase, returning (datetime, has_explicit_time)."""
    if not raw or not raw.strip():
        return None, False
    has_time = bool(TIME_EXPLICIT_RE.search(raw))
    cleaned = _clean_date_text(raw)
    settings: dict[str, Any] = {
        "PREFER_DATES_FROM": "past",
        "RETURN_AS_TIMEZONE_AWARE": False,
    }
    if reference is not None:
        settings["RELATIVE_BASE"] = reference
    dt = dateparser.parse(cleaned, settings=settings)
    return dt, has_time


def _detect_vague_window(text: str) -> tuple[str, tuple[int, int]] | None:
    low = text.lower()
    for label, bounds in VAGUE_TIME_WINDOWS.items():
        if re.search(rf"\b{re.escape(label)}\b", low):
            return label, bounds
    return None


def check_dates(
    val_a: str,
    val_b: str,
    *,
    text_a: str = "",
    text_b: str = "",
    rounding_minutes: int = 15,
) -> dict[str, Any]:
    """Deterministically compare two date/time expressions."""
    approx = bool(APPROX_RE.search(f"{val_a} {val_b} {text_a} {text_b}"))
    dt_a, has_time_a = parse_datetime_safe(val_a)
    dt_b, has_time_b = parse_datetime_safe(val_b)

    if dt_a is None or dt_b is None:
        return {
            "status": "unparseable",
            "parsed_a": dt_a.isoformat() if dt_a else None,
            "parsed_b": dt_b.isoformat() if dt_b else None,
        }

    # Check vague time-of-day vs specific timestamp on the same date
    vague_a = _detect_vague_window(val_a) if not has_time_a else None
    vague_b = _detect_vague_window(val_b) if not has_time_b else None
    if dt_a.date() == dt_b.date() and (vague_a or vague_b):
        if vague_a and has_time_b:
            lo, hi = vague_a[1]
            if lo <= dt_b.hour <= hi:
                return {
                    "status": "compatible",
                    "granularity": "broad_vs_specific",
                    "vague_label": vague_a[0],
                    "parsed_a": dt_a.date().isoformat(),
                    "parsed_b": dt_b.isoformat(),
                }
        if vague_b and has_time_a:
            lo, hi = vague_b[1]
            if lo <= dt_a.hour <= hi:
                return {
                    "status": "compatible",
                    "granularity": "broad_vs_specific",
                    "vague_label": vague_b[0],
                    "parsed_a": dt_a.isoformat(),
                    "parsed_b": dt_b.date().isoformat(),
                }

    # If neither has explicit time, compare dates only
    if not has_time_a and not has_time_b:
        day_diff = abs((dt_b.date() - dt_a.date()).days)
        return {
            "status": "match" if day_diff == 0 else "mismatch",
            "delta": f"{day_diff} day(s)",
            "delta_minutes": day_diff * 1440,
            "parsed_a": dt_a.date().isoformat(),
            "parsed_b": dt_b.date().isoformat(),
        }

    # If one has explicit time and the other only has a date, compare dates
    if has_time_a != has_time_b:
        day_diff = abs((dt_b.date() - dt_a.date()).days)
        if day_diff == 0:
            return {
                "status": "compatible",
                "granularity": "date_only_vs_timestamp",
                "parsed_a": dt_a.isoformat(),
                "parsed_b": dt_b.isoformat(),
            }
        return {
            "status": "mismatch",
            "delta": f"{day_diff} day(s)",
            "delta_minutes": day_diff * 1440,
            "parsed_a": dt_a.isoformat(),
            "parsed_b": dt_b.isoformat(),
        }

    delta_min = abs(int((dt_b - dt_a).total_seconds() // 60))
    if delta_min == 0:
        return {
            "status": "match",
            "delta": "0 minutes",
            "delta_minutes": 0,
            "parsed_a": dt_a.isoformat(),
            "parsed_b": dt_b.isoformat(),
        }

    if approx and delta_min <= rounding_minutes:
        return {
            "status": "within_rounding_tolerance",
            "delta": f"{delta_min} minutes",
            "delta_minutes": delta_min,
            "approx_wording": True,
            "parsed_a": dt_a.isoformat(),
            "parsed_b": dt_b.isoformat(),
        }

    if delta_min == 720:
        delta_desc = "12 hour(s) (possible AM/PM difference)"
    elif delta_min >= 1440 and delta_min % 1440 == 0:
        delta_desc = f"{delta_min // 1440} day(s)"
    elif delta_min >= 60 and delta_min % 60 == 0:
        delta_desc = f"{delta_min // 60} hour(s)"
    else:
        delta_desc = f"{delta_min} minute(s)"

    return {
        "status": "mismatch",
        "delta": delta_desc,
        "delta_minutes": delta_min,
        "am_pm_slip": delta_min == 720,
        "parsed_a": dt_a.isoformat(),
        "parsed_b": dt_b.isoformat(),
    }


_MONEY_RE = re.compile(r"\$\s*([\d,]+(?:\.\d+)?)\b|\b([\d,]+(?:\.\d+)?)\s*(?:usd|dollars?)\b", re.IGNORECASE)
_NUM_UNIT_RE = re.compile(r"\b([\d,]+(?:\.\d+)?)\s*([a-zA-Z][a-zA-Z\s-]{0,24})?\b")


def parse_quantity(raw: str) -> tuple[float | None, str]:
    """Parse a numeric quantity + normalized unit from text."""
    text = raw.strip()
    if not text:
        return None, ""

    m_money = _MONEY_RE.search(text)
    if m_money:
        num_str = (m_money.group(1) or m_money.group(2)).replace(",", "")
        return float(num_str), "usd"

    # Replace leading number word if no digits present
    if not re.search(r"\d", text):
        tokens = text.lower().split()
        for i, tok in enumerate(tokens):
            clean_tok = tok.strip(".,;:")
            if clean_tok in NUMBER_WORDS:
                unit = " ".join(tokens[i + 1 :]).strip(".,;:")
                return NUMBER_WORDS[clean_tok], _norm_unit(unit)
        return None, ""

    m_num = _NUM_UNIT_RE.search(text)
    if not m_num:
        return None, ""
    amount = float(m_num.group(1).replace(",", ""))
    unit = _norm_unit((m_num.group(2) or "").strip())
    return amount, unit


def _norm_unit(unit: str) -> str:
    u = re.sub(r"\s+", " ", unit.lower().strip(".,;:"))
    if u in ("dollar", "dollars", "$"):
        return "usd"
    # Trim trailing filler words like "being unloaded"
    u = re.split(r"\b(of|being|on|at|in|remaining|from)\b", u)[0].strip()
    if u in WEIGHT_TO_KG:
        return u
    # Simple plural normalization for comparison
    if len(u) > 3 and u.endswith("s") and not u.endswith("ss"):
        return u[:-1]
    return u


def check_quantities(
    val_a: str,
    val_b: str,
    *,
    text_a: str = "",
    text_b: str = "",
    approx_tolerance_pct: float = 10.0,
) -> dict[str, Any]:
    """Deterministically compare two quantities, including kg/lbs unit conversion & rounding tolerance."""
    amt_a, unit_a = parse_quantity(val_a)
    amt_b, unit_b = parse_quantity(val_b)
    if amt_a is None or amt_b is None:
        return {"status": "unparseable", "a": val_a, "b": val_b}

    approx = bool(APPROX_RE.search(f"{val_a} {val_b} {text_a} {text_b}"))

    # Weight unit conversion check (e.g., 120 kg vs 120 lbs)
    if unit_a in WEIGHT_TO_KG and unit_b in WEIGHT_TO_KG:
        kg_a = amt_a * WEIGHT_TO_KG[unit_a]
        kg_b = amt_b * WEIGHT_TO_KG[unit_b]
        diff_kg = abs(kg_b - kg_a)
        pct = round((diff_kg / max(kg_a, 1e-9)) * 100.0, 2)
        unit_mismatch = (unit_a != unit_b) and (abs(amt_a - amt_b) < 1e-6)
        if pct <= 1.0:
            return {"status": "match", "a": val_a, "b": val_b, "diff_pct": pct}
        if approx and pct <= approx_tolerance_pct:
            return {
                "status": "within_rounding_tolerance",
                "a": val_a,
                "b": val_b,
                "diff_pct": pct,
                "approx_wording": True,
            }
        return {
            "status": "mismatch",
            "a": val_a,
            "b": val_b,
            "kg_a": round(kg_a, 2),
            "kg_b": round(kg_b, 2),
            "diff_kg": round(diff_kg, 2),
            "diff_pct": pct,
            "unit_mismatch": unit_mismatch,
        }

    # Same unit or count comparison
    diff = abs(amt_b - amt_a)
    pct = round((diff / max(amt_a, 1e-9)) * 100.0, 2)
    if diff == 0:
        return {"status": "match", "a": val_a, "b": val_b, "diff": 0, "diff_pct": 0.0}
    if approx and pct <= approx_tolerance_pct:
        return {
            "status": "within_rounding_tolerance",
            "a": val_a,
            "b": val_b,
            "diff": round(diff, 2),
            "diff_pct": pct,
            "approx_wording": True,
        }
    return {
        "status": "mismatch",
        "a": val_a,
        "b": val_b,
        "diff": round(diff, 2),
        "diff_pct": pct,
        "unit_a": unit_a,
        "unit_b": unit_b,
    }


@dataclass(frozen=True)
class SequenceRelation:
    event_a: str
    relation: str  # "before" | "after"
    event_b: str
    statement_id: str


_STOPWORDS = {"the", "a", "an", "was", "were", "had", "has", "to", "of", "at", "in", "on"}


def _norm_event(text: str) -> str:
    tokens = [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in _STOPWORDS]
    return " ".join(tokens) or text.lower().strip()


def _canonicalize_events(events: list[str], threshold: float = 78.0) -> dict[str, str]:
    """Cluster near-duplicate event descriptions to canonical node labels."""
    canon_list: list[tuple[str, str]] = []  # (norm_str, display_label)
    mapping: dict[str, str] = {}
    for ev in events:
        norm = _norm_event(ev)
        matched_label: str | None = None
        for existing_norm, label in canon_list:
            if norm == existing_norm or fuzz.token_set_ratio(norm, existing_norm) >= threshold:
                matched_label = label
                break
        if matched_label is None:
            canon_list.append((norm, ev.strip()))
            matched_label = ev.strip()
        mapping[ev] = matched_label
    return mapping


def check_sequence(relations: list[SequenceRelation]) -> dict[str, Any]:
    """Build a directed temporal graph and detect timeline cycles (sequence contradictions)."""
    if not relations:
        return {"status": "no_relations", "cycle_detected": False, "cycles": []}

    all_events = [ev for r in relations for ev in (r.event_a, r.event_b)]
    canon = _canonicalize_events(all_events)

    graph: nx.DiGraph = nx.DiGraph()
    for rel in relations:
        a = canon[rel.event_a]
        b = canon[rel.event_b]
        if a == b:
            continue
        src, dst = (a, b) if rel.relation.lower() == "before" else (b, a)
        if graph.has_edge(src, dst):
            graph[src][dst]["statements"].add(rel.statement_id)
        else:
            graph.add_edge(src, dst, statements={rel.statement_id})

    raw_cycles = list(nx.simple_cycles(graph))
    cycles_out: list[dict[str, Any]] = []
    for cyc in raw_cycles:
        edges = []
        involved_stmts: set[str] = set()
        for idx in range(len(cyc)):
            u = cyc[idx]
            v = cyc[(idx + 1) % len(cyc)]
            stmts = sorted(graph[u][v]["statements"])
            involved_stmts.update(stmts)
            edges.append({"before": u, "after": v, "statements": stmts})
        cycles_out.append({"events": cyc, "edges": edges, "statements": sorted(involved_stmts)})

    if cycles_out:
        return {
            "status": "mismatch",
            "cycle_detected": True,
            "cycles": cycles_out,
        }

    return {
        "status": "compatible",
        "cycle_detected": False,
        "topological_order": list(nx.topological_sort(graph)),
        "cycles": [],
    }


def _is_broad_location(loc: str) -> bool:
    low = loc.lower()
    return any(re.search(rf"\b{kw}\b", low) for kw in BROAD_LOCATION_KEYWORDS)


def check_location_overlap(
    loc_a: str,
    loc_b: str,
    *,
    dt_a: str | None = None,
    dt_b: str | None = None,
    overlap_window_minutes: int = 60,
) -> dict[str, Any]:
    """Check whether two location claims conflict within an overlapping timeframe."""
    na = re.sub(r"\s+", " ", loc_a.strip().lower())
    nb = re.sub(r"\s+", " ", loc_b.strip().lower())
    if not na or not nb:
        return {"status": "insufficient_data"}

    if na == nb or fuzz.token_set_ratio(na, nb) >= 90.0:
        return {"status": "match", "location_a": loc_a, "location_b": loc_b}

    # Broad area vs specific gate/dock (e.g., "the warehouse area" vs "North Loading Dock")
    if (_is_broad_location(na) and not _is_broad_location(nb)) or (
        _is_broad_location(nb) and not _is_broad_location(na)
    ):
        return {
            "status": "compatible",
            "granularity": "area_vs_specific",
            "location_a": loc_a,
            "location_b": loc_b,
        }

    # Check whether timestamps overlap (if both provided)
    overlap = True
    time_delta_min: int | None = None
    if dt_a and dt_b:
        pa, ta = parse_datetime_safe(dt_a)
        pb, tb = parse_datetime_safe(dt_b)
        if pa and pb and ta and tb:
            time_delta_min = abs(int((pb - pa).total_seconds() // 60))
            overlap = time_delta_min <= overlap_window_minutes

    if overlap:
        return {
            "status": "mismatch",
            "location_a": loc_a,
            "location_b": loc_b,
            "overlap": True,
            "time_delta_minutes": time_delta_min,
        }
    return {
        "status": "compatible",
        "location_a": loc_a,
        "location_b": loc_b,
        "overlap": False,
        "time_delta_minutes": time_delta_min,
    }


def build_symbolic_hints(
    *,
    date_a: str | None = None,
    date_b: str | None = None,
    loc_a: str | None = None,
    loc_b: str | None = None,
    qty_a: str | None = None,
    qty_b: str | None = None,
    sequence_relations: list[SequenceRelation] | None = None,
    text_a: str = "",
    text_b: str = "",
) -> dict[str, Any]:
    """Run all applicable deterministic checks and bundle them for Task B LLM prompting."""
    hints: dict[str, Any] = {}
    if date_a and date_b:
        hints["date_check"] = check_dates(date_a, date_b, text_a=text_a, text_b=text_b)
    if loc_a and loc_b:
        hints["location_check"] = check_location_overlap(loc_a, loc_b, dt_a=date_a, dt_b=date_b)
    if qty_a and qty_b:
        hints["quantity_check"] = check_quantities(qty_a, qty_b, text_a=text_a, text_b=text_b)
    if sequence_relations:
        hints["sequence_check"] = check_sequence(sequence_relations)
    return hints
