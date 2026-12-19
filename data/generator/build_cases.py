"""Deterministic, privacy-safe police-domain synthetic dataset & demo case generator.

Generates MLX chat-format JSONL splits (train/valid/test) strictly partitioned by
disjoint scenario seeds and entity pools, plus 3 fictional multi-statement demo cases.
"""

from __future__ import annotations

import json
import random
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.prompts import (
    TASK_A_SYSTEM_PROMPT,
    TASK_B_SYSTEM_PROMPT,
    format_task_a_user,
    format_task_b_user,
)
from backend.app.schemas import (
    ComparisonResult,
    DiscrepancyItem,
    ExtractedFact,
    FactExtractionResult,
)

# ---------------------------------------------------------------------------
# Disjoint entity pools per split (prevents entity leakage into valid/test)
# ---------------------------------------------------------------------------
POOLS: dict[str, dict[str, list[Any]]] = {
    "train": {
        "witnesses": [
            "Marcus Vance", "Elena Morales", "Devon Brooks", "Priya Nair",
            "Arthur Pendelton", "Tessa Lindholm", "Caleb Okafor", "Nadia Kowalski",
            "Hector Alvarez", "Simone Baptiste", "Owen Gallagher", "Mei-Ling Zhou",
            "Trevor Halstead", "Fatima Haddad", "Grant Whittaker", "Keiko Takahashi",
            "Darius Sterling", "Rosa Delgado", "Callum Fraser", "Ananya Subramanian",
        ],
        "officers": [
            ("Officer R. Reyes", "Badge #412"), ("Sgt. K. Holloway", "Badge #188"),
            ("Det. M. Osei", "Badge #275"), ("Officer T. Novak", "Badge #509"),
            ("Cpl. J. Patel", "Badge #331"), ("Det. L. Fontaine", "Badge #214"),
            ("Officer S. Kim", "Badge #620"), ("Sgt. D. McAllister", "Badge #142"),
        ],
        "vehicles": [
            "blue delivery van", "white cargo truck", "silver sedan",
            "dark green pickup", "gray box truck", "maroon utility SUV",
            "black hatchback", "yellow courier van",
        ],
        "locations": [
            "North Loading Dock", "East Gate", "South Service Bay", "West Perimeter Fence",
            "Dock 4", "Receiving Office B", "Annex Storage Room 2", "Basement Garage Level 1",
            "Main Freight Lobby", "Central Dispatch Counter", "Side Alley Ramp",
            "Courtyard Gate C", "Security Booth 3", "Cold Storage Wing",
        ],
        "broad_areas": [
            "the warehouse area", "the main compound", "the cargo facility",
            "the north side of the site", "the storage complex",
        ],
        "items": [
            ("pallets", "pallet"), ("crates", "crate"), ("sealed boxes", "sealed box"),
            ("shipping cases", "shipping case"), ("laptops", "laptop"),
            ("evidence envelopes", "evidence envelope"), ("copper spools", "copper spool"),
            ("containers", "container"), ("cartons", "carton"),
        ],
        "currencies_units": [
            ("kg", 2.20462, "lbs"),
            ("lbs", 0.453592, "kg"),
        ],
        "callsigns": ["Unit 14", "Unit 22", "Unit 37", "Unit 41", "Unit 58", "Unit 63"],
        "cameras": ["CAM-01", "CAM-04", "CAM-07", "CAM-11", "CAM-15", "CAM-19"],
        "events": [
            ("the perimeter alarm sounded", "perimeter alarm triggered"),
            ("the gate badge was swiped", "gate badge swipe"),
            ("the delivery vehicle arrived", "vehicle arrival"),
            ("dispatch logged the call", "dispatch call logged"),
            ("the patrol unit reached the scene", "patrol unit arrival"),
            ("the CCTV feed dropped offline", "CCTV feed interruption"),
            ("the bay shutter was raised", "bay shutter opened"),
            ("the clerk exited the storeroom", "clerk exit"),
            ("the padlock was discovered broken", "broken padlock discovered"),
            ("the courier signed the manifest", "manifest signed"),
        ],
    },
    "valid": {
        "witnesses": [
            "Victor Ashworth", "Hannah Bergman", "Tariq Mensah", "Chloe Vermeer",
            "Rafael Montoya", "Ingrid Solberg", "Kieran Doyle", "Laila Mansour",
        ],
        "officers": [
            ("Officer B. Sato", "Badge #704"), ("Det. C. Mercer", "Badge #289"),
            ("Sgt. N. Volkov", "Badge #164"),
        ],
        "vehicles": [
            "charcoal minivan", "tan panel van", "navy station wagon", "red flatbed truck",
        ],
        "locations": [
            "Pier 9 Gate", "Vault Corridor A", "Upper Mezzanine", "Loading Bay 7",
            "West Dock Ramp", "Locker Alcove D", "Front Reception Desk", "Roof Access Stairwell",
        ],
        "broad_areas": ["the pier facility", "the terminal complex", "the dockside yard"],
        "items": [
            ("totes", "tote"), ("parcels", "parcel"), ("locked trunks", "locked trunk"),
            ("tablets", "tablet"), ("property bags", "property bag"),
        ],
        "currencies_units": [("kg", 2.20462, "lbs"), ("lbs", 0.453592, "kg")],
        "callsigns": ["Unit 71", "Unit 74", "Unit 79"],
        "cameras": ["CAM-23", "CAM-26", "CAM-29"],
        "events": [
            ("the motion sensor tripped", "motion sensor triggered"),
            ("the keypad door unlocked", "keypad door unlock"),
            ("the shuttle pulled up", "shuttle arrival"),
            ("the radio alert went out", "radio alert issued"),
            ("the supervisor inspected the bay", "supervisor bay inspection"),
            ("the exterior lights switched off", "exterior lights off"),
        ],
    },
    "test": {
        "witnesses": [
            "Nolan Prescott", "Zara Al-Mansoori", "Gideon Park", "Freya Lindqvist",
            "Mateo Castellanos", "Bridget Callahan", "Soren Lind", "Amara Nwosu",
        ],
        "officers": [
            ("Officer H. Cho", "Badge #811"), ("Det. P. Girard", "Badge #302"),
            ("Sgt. W. Bennett", "Badge #195"),
        ],
        "vehicles": [
            "teal cargo van", "bronze pickup truck", "cream delivery lorry", "slate sedan",
        ],
        "locations": [
            "Terminal 3 Gate", "East Archive Room", "Sub-level B Bay", "Harbor Checkpost 2",
            "Baggage Shed F", "North Freight Elevator", "Evidence Intake Window", "South Yard Gate",
        ],
        "broad_areas": ["the depot grounds", "the freight terminal", "the archive building"],
        "items": [
            ("drums", "drum"), ("hard drives", "hard drive"), ("binders", "binder"),
            ("palletized crates", "palletized crate"), ("cash pouches", "cash pouch"),
        ],
        "currencies_units": [("kg", 2.20462, "lbs"), ("lbs", 0.453592, "kg")],
        "callsigns": ["Unit 82", "Unit 88", "Unit 94"],
        "cameras": ["CAM-31", "CAM-35", "CAM-39"],
        "events": [
            ("the dock siren sounded", "dock siren triggered"),
            ("the turnstile card scanned", "turnstile card scan"),
            ("the lorry backed into the bay", "lorry arrival"),
            ("the supervisor placed the emergency call", "emergency call placed"),
            ("the responding cruiser arrived", "cruiser arrival"),
            ("the badge terminal rebooted", "badge terminal reboot"),
        ],
    },
}

DOC_TYPES = [
    "WITNESS_STATEMENT",
    "OFFICER_INCIDENT_REPORT",
    "DISPATCH_CAD_LOG",
    "CCTV_ACCESS_LOG",
    "EVIDENCE_PROPERTY_RECEIPT",
]

NUMBER_WORDS = {
    2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven",
    8: "eight", 9: "nine", 10: "ten", 11: "eleven", 12: "twelve",
    14: "fourteen", 15: "fifteen", 16: "sixteen", 18: "eighteen", 20: "twenty",
}

BENIGN_POOL = {
    "DATE": [
        "Possible transcription or recollection error between similar dates or times.",
        "Unaligned device clocks or CCTV/CAD timestamp drift (e.g., daylight saving or timezone offset).",
        "Statements may refer to two separate visits or shifts involving the same vehicle or person.",
        "AM/PM or 24-hour clock conversion slip when preparing the written summary.",
    ],
    "LOCATION": [
        "Witnesses may describe the same entrance or area by different informal labels.",
        "The person or vehicle may have moved between locations during the unlogged interval.",
        "Vantage point differences or partial obstruction may affect which gate or bay appeared in use.",
        "Possible clerical mix-up referencing an adjacent loading bay or checkpoint.",
    ],
    "QUANTITY": [
        "Counts may differ due to visual estimation, partial stacking, or items added/removed between counts.",
        "Different counting units or packaging groupings (e.g., loose items vs. bundled crates) may have been used.",
        "Possible rounding during verbal reporting or clerical entry typo.",
        "Item total may reflect gross versus net weight or pre- versus post-transfer inventory.",
    ],
    "SEQUENCE": [
        "Under stress or rapid activity, witnesses commonly recall the order of closely spaced events differently.",
        "Independent systems (alarm panel, CCTV, CAD) may log events with reporting delay or clock skew.",
        "A secondary or repeated event (e.g., re-entry or reset alarm) could explain the reversed order.",
        "Summary phrasing may compress simultaneous events into sequential wording.",
    ],
}


def fmt_date_human(d: date, rng: random.Random) -> str:
    style = rng.choice(["d_m_y", "m_d_y", "m_d", "d_m"])
    if style == "d_m_y":
        return f"{d.day} {d.strftime('%B')} {d.year}"
    if style == "m_d_y":
        return f"{d.strftime('%B')} {d.day}, {d.year}"
    if style == "m_d":
        return f"{d.strftime('%B')} {d.day}"
    return f"{d.day} {d.strftime('%B')}"


def fmt_time_12h(hour: int, minute: int) -> str:
    dt = datetime(2025, 1, 1, hour, minute)
    return dt.strftime("%-I:%M %p")


def fmt_time_24h(hour: int, minute: int, suffix: bool = True) -> str:
    base = f"{hour:02d}:{minute:02d}"
    return f"{base} hrs" if suffix else base


def pick_benign(cat: str, rng: random.Random, k: int = 2) -> list[str]:
    return rng.sample(BENIGN_POOL[cat], k=min(k, len(BENIGN_POOL[cat])))


def pick_meta(pool: dict[str, list[Any]], doc_type: str, rng: random.Random) -> str:
    if doc_type == "WITNESS_STATEMENT":
        return f"{doc_type}, {rng.choice(pool['witnesses'])}"
    if doc_type == "OFFICER_INCIDENT_REPORT":
        name, badge = rng.choice(pool["officers"])
        return f"{doc_type}, {name} ({badge})"
    if doc_type == "DISPATCH_CAD_LOG":
        return f"{doc_type}, {rng.choice(pool['callsigns'])}"
    if doc_type == "CCTV_ACCESS_LOG":
        return f"{doc_type}, {rng.choice(pool['cameras'])}"
    name, badge = rng.choice(pool["officers"])
    return f"{doc_type}, {name} ({badge})"


def make_date_phrase(dt: datetime, doc_type: str, rng: random.Random) -> tuple[str, str]:
    d_str = fmt_date_human(dt.date(), rng)
    if doc_type in ("DISPATCH_CAD_LOG", "CCTV_ACCESS_LOG"):
        t_str = fmt_time_24h(dt.hour, dt.minute, suffix=rng.choice([True, False]))
        return f"{dt.strftime('%Y-%m-%d')} at {t_str}", dt.strftime("%Y-%m-%dT%H:%M:00")
    t_str = fmt_time_12h(dt.hour, dt.minute) if rng.random() < 0.7 else fmt_time_24h(dt.hour, dt.minute)
    return f"{t_str} on {d_str}", dt.strftime("%Y-%m-%dT%H:%M:00")


def render_statement(
    doc_type: str,
    vehicle: str,
    loc: str,
    date_phrase: str,
    qty_phrase: str | None,
    ev1_clause: str,
    rel_word: str,
    ev2_clause: str,
    tag_id: str,
    rng: random.Random,
    *,
    include_seq: bool = True,
    style: str = "multi",
) -> tuple[str, dict[str, str]]:
    """Render a realistic police-style statement and return verbatim span phrases.

    Styles:
      multi     - one fact per sentence (v1 template)
      compact   - every fact packed into a single sentence; sequence anchored to the vehicle arrival
      narrative - free prose with filler, varied order; sequence anchored to the vehicle arrival
    """
    if style == "compact":
        return _render_compact(doc_type, vehicle, loc, date_phrase, qty_phrase, rel_word, ev2_clause, tag_id, rng, include_seq)
    if style == "narrative":
        return _render_narrative(doc_type, vehicle, loc, date_phrase, qty_phrase, rel_word, ev2_clause, tag_id, rng, include_seq)

    seq_sentence = ""
    if include_seq:
        if doc_type == "DISPATCH_CAD_LOG":
            seq_sentence = f"CAD sequence notes {ev1_clause} {rel_word} {ev2_clause}."
        elif doc_type == "CCTV_ACCESS_LOG":
            seq_sentence = f"Playback log indicates {ev1_clause} {rel_word} {ev2_clause}."
        else:
            seq_sentence = f"According to the report, {ev1_clause} {rel_word} {ev2_clause}."

    if doc_type == "WITNESS_STATEMENT":
        s_main = rng.choice([
            f"I observed the {vehicle} at the {loc} at {date_phrase}.",
            f"The {vehicle} was seen entering the {loc} at {date_phrase}.",
            f"At {date_phrase}, I saw the {vehicle} parked near the {loc}.",
        ])
        s_qty = f"I counted {qty_phrase} being unloaded." if qty_phrase else ""
    elif doc_type == "OFFICER_INCIDENT_REPORT":
        s_main = f"Responding report documents the {vehicle} at the {loc} at {date_phrase}."
        s_qty = f"Initial inspection recorded {qty_phrase} on site." if qty_phrase else ""
    elif doc_type == "DISPATCH_CAD_LOG":
        s_main = f"LOG [{tag_id}]: Caller reported the {vehicle} at {loc} on {date_phrase}."
        s_qty = f"Estimated load logged as {qty_phrase}." if qty_phrase else ""
    elif doc_type == "CCTV_ACCESS_LOG":
        s_main = f"SYSTEM [{tag_id}]: Object matching {vehicle} detected at {loc}, timestamp {date_phrase}."
        s_qty = f"Automated manifest cross-check notes {qty_phrase}." if qty_phrase else ""
    else:  # EVIDENCE_PROPERTY_RECEIPT
        s_main = f"RECEIPT [{tag_id}]: Items associated with {vehicle} received at {loc} ({date_phrase})."
        s_qty = f"Verified inventory total: {qty_phrase}." if qty_phrase else ""

    parts = [p for p in (s_main, s_qty, seq_sentence) if p]
    text = " ".join(parts)
    spans = {"main": s_main, "qty": s_qty, "seq": seq_sentence}
    assert all(v in text for v in spans.values() if v), "Span invariant broken"
    return text, spans


STYLE_WEIGHTS = (("multi", 35), ("compact", 35), ("narrative", 30))

FILLER_WITNESS = [
    "I was working the late shift that day.",
    "The weather was clear and the lot lights were on.",
    "I had just finished a radio check with the front desk.",
    "I remember it because I was about to take my break.",
]
FILLER_OFFICIAL = [
    "Entry prepared from contemporaneous notes.",
    "Lighting conditions were adequate.",
    "No other vehicles were noted in the immediate area.",
    "Details below reflect the record as reviewed.",
]


def choose_style(rng: random.Random) -> str:
    return rng.choices([s for s, _ in STYLE_WEIGHTS], weights=[w for _, w in STYLE_WEIGHTS], k=1)[0]


def _render_compact(
    doc_type: str, vehicle: str, loc: str, date_phrase: str, qty_phrase: str | None,
    rel_word: str, ev2_clause: str, tag_id: str, rng: random.Random, include_seq: bool,
) -> tuple[str, dict[str, str]]:
    qty_part = f" with {qty_phrase} aboard" if qty_phrase else ""
    seq_part = f", {rel_word} {ev2_clause}" if include_seq else ""
    if doc_type == "WITNESS_STATEMENT":
        sentence = rng.choice([
            f"The {vehicle} arrived at the {loc} at {date_phrase}{qty_part}{seq_part}.",
            f"I saw the {vehicle} pull into the {loc} at {date_phrase}{qty_part}{seq_part}.",
        ])
    elif doc_type == "OFFICER_INCIDENT_REPORT":
        sentence = rng.choice([
            f"The officer logged the {vehicle} entering through the {loc} at {date_phrase}{qty_part}{seq_part}.",
            f"Reporting officer placed the {vehicle} at the {loc} at {date_phrase}{qty_part}{seq_part}.",
        ])
    elif doc_type == "DISPATCH_CAD_LOG":
        sentence = f"LOG [{tag_id}]: {vehicle} at {loc} on {date_phrase}{qty_part}{seq_part}."
    elif doc_type == "CCTV_ACCESS_LOG":
        sentence = f"SYSTEM [{tag_id}]: {vehicle} entered {loc} at {date_phrase}{qty_part}{seq_part}."
    else:
        sentence = f"RECEIPT [{tag_id}]: Load from the {vehicle} logged at {loc} on {date_phrase}{qty_part}{seq_part}."
    spans = {
        "main": sentence,
        "qty": sentence if qty_phrase else "",
        "seq": sentence if include_seq else "",
    }
    return sentence, spans


def _render_narrative(
    doc_type: str, vehicle: str, loc: str, date_phrase: str, qty_phrase: str | None,
    rel_word: str, ev2_clause: str, tag_id: str, rng: random.Random, include_seq: bool,
) -> tuple[str, dict[str, str]]:
    witness = doc_type == "WITNESS_STATEMENT"
    filler = rng.choice(FILLER_WITNESS if witness else FILLER_OFFICIAL)
    if witness:
        s_main = rng.choice([
            f"Around then the {vehicle} pulled into the {loc}, and I noted the time as {date_phrase}.",
            f"I clearly remember the {vehicle} stopping at the {loc} at {date_phrase}.",
            f"At {date_phrase} the {vehicle} came through the {loc}.",
        ])
        s_seq = rng.choice([
            f"That was {rel_word} {ev2_clause}.",
            f"As far as I recall, this happened {rel_word} {ev2_clause}.",
        ]) if include_seq else ""
        s_qty = rng.choice([
            f"My own tally came to {qty_phrase}.",
            f"The load looked like {qty_phrase} to me.",
        ]) if qty_phrase else ""
    else:
        s_main = rng.choice([
            f"[{tag_id}] Record places the {vehicle} at the {loc} at {date_phrase}.",
            f"[{tag_id}] Upon review, the {vehicle} was located at the {loc} on {date_phrase}.",
        ])
        s_seq = rng.choice([
            f"This entry occurred {rel_word} {ev2_clause}.",
            f"Timeline review shows the arrival came {rel_word} {ev2_clause}.",
        ]) if include_seq else ""
        s_qty = rng.choice([
            f"Quantity on record: {qty_phrase}.",
            f"Associated load was documented as {qty_phrase}.",
        ]) if qty_phrase else ""
    tail = [p for p in (s_seq, s_qty) if p]
    rng.shuffle(tail)
    parts = [filler, s_main, *tail] if rng.random() < 0.6 else [s_main, *tail, filler]
    text = " ".join(parts)
    spans = {"main": s_main, "qty": s_qty, "seq": s_seq}
    assert all(v in text for v in spans.values() if v), "Span invariant broken"
    return text, spans


# ---------------------------------------------------------------------------
# Task A: Verbatim Atomic Fact Extraction
# ---------------------------------------------------------------------------
def build_task_a_example(pool: dict[str, list[Any]], rng: random.Random, idx: int) -> dict[str, Any]:
    doc_type = rng.choice(DOC_TYPES)
    speaker = pick_meta(pool, doc_type, rng)
    vehicle = rng.choice(pool["vehicles"])
    loc = rng.choice(pool["locations"])
    base_dt = datetime(2025, 1, 1) + timedelta(
        days=rng.randint(0, 300), hours=rng.randint(6, 23), minutes=rng.choice([0, 5, 10, 15, 20, 30, 40, 45, 50, 55])
    )
    date_phrase, iso_dt = make_date_phrase(base_dt, doc_type, rng)

    include_qty = doc_type == "EVIDENCE_PROPERTY_RECEIPT" or rng.random() < 0.75
    qty_phrase = None
    qty_amt = None
    qty_unit = None
    if include_qty:
        if rng.random() < 0.28:
            qty_amt = rng.randrange(5000, 95000, 500)
            qty_unit = "USD"
            qty_phrase = f"${qty_amt:,}"
        elif rng.random() < 0.25:
            qty_amt = rng.randint(15, 240)
            qty_unit = rng.choice(["kg", "lbs"])
            qty_phrase = f"{qty_amt} {qty_unit}"
        else:
            qty_amt = rng.randint(3, 42)
            plural, _ = rng.choice(pool["items"])
            qty_unit = plural
            qty_phrase = f"{qty_amt} {plural}"

    include_seq = rng.random() < 0.8
    (ev1_clause, ev1_short), (ev2_clause, ev2_short) = rng.sample(pool["events"], 2)
    rel_word = rng.choice(["before", "after"])
    tag_id = f"REF-{idx:04d}"
    style = choose_style(rng)
    if style != "multi":
        ev1_clause, ev1_short = f"the {vehicle} arrived", "vehicle arrival"

    text, spans = render_statement(
        doc_type, vehicle, loc, date_phrase, qty_phrase,
        ev1_clause, rel_word, ev2_clause, tag_id, rng,
        include_seq=include_seq, style=style,
    )

    facts: list[ExtractedFact] = [
        ExtractedFact(
            category="DATE",
            entity=vehicle,
            claim_summary=f"{vehicle.capitalize()} recorded at {iso_dt}",
            raw_value=date_phrase,
            normalized_value={"iso_datetime": iso_dt},
            exact_quote=spans["main"],
        ),
        ExtractedFact(
            category="LOCATION",
            entity=vehicle,
            claim_summary=f"{vehicle.capitalize()} located at {loc}",
            raw_value=loc,
            normalized_value={"location": loc},
            exact_quote=spans["main"],
        ),
    ]
    if include_qty and qty_phrase and qty_amt is not None and qty_unit is not None:
        facts.append(
            ExtractedFact(
                category="QUANTITY",
                entity=qty_unit,
                claim_summary=f"Recorded quantity: {qty_phrase}",
                raw_value=qty_phrase,
                normalized_value={"amount": qty_amt, "unit": qty_unit},
                exact_quote=spans["qty"],
            )
        )
    if include_seq:
        facts.append(
            ExtractedFact(
                category="SEQUENCE",
                entity=f"{ev1_short} / {ev2_short}",
                claim_summary=f"{ev1_short} occurred {rel_word} {ev2_short}",
                raw_value=f"{ev1_clause} {rel_word} {ev2_clause}",
                normalized_value={
                    "event_a": ev1_short,
                    "relation": rel_word,
                    "event_b": ev2_short,
                },
                exact_quote=spans["seq"],
            )
        )

    target = FactExtractionResult(facts=facts)
    return {
        "task": "task_a",
        "messages": [
            {"role": "system", "content": TASK_A_SYSTEM_PROMPT},
            {"role": "user", "content": format_task_a_user(doc_type, speaker, text)},
            {"role": "assistant", "content": json.dumps(target.model_dump(), ensure_ascii=False)},
        ],
    }


# ---------------------------------------------------------------------------
# Task B: Cross-Statement Comparison (conflicts, multi-conflict, hard negatives)
# ---------------------------------------------------------------------------
def build_task_b_example(
    pool: dict[str, list[Any]],
    rng: random.Random,
    scenario: str,
    idx: int,
) -> dict[str, Any]:
    doc_a = rng.choice(DOC_TYPES)
    doc_b = rng.choice([d for d in DOC_TYPES if d != doc_a] or DOC_TYPES)
    meta_a = pick_meta(pool, doc_a, rng)
    meta_b = pick_meta(pool, doc_b, rng)

    vehicle = rng.choice(pool["vehicles"])
    loc_a = rng.choice(pool["locations"])
    loc_b = loc_a
    dt_a = datetime(2025, 1, 1) + timedelta(
        days=rng.randint(0, 300), hours=rng.randint(6, 22), minutes=rng.choice([0, 5, 10, 15, 20, 30, 45])
    )
    dt_b = dt_a
    plural, _ = rng.choice(pool["items"])
    qty_mode = rng.choice(["count", "money", "weight"])
    if qty_mode == "count":
        amt_a = rng.randint(6, 30)
        unit_a = unit_b = plural
        amt_b = amt_a
        qty_phrase_a = f"{amt_a} {plural}"
        qty_phrase_b = qty_phrase_a
    elif qty_mode == "money":
        amt_a = rng.randrange(10000, 80000, 1000)
        unit_a = unit_b = "USD"
        amt_b = amt_a
        qty_phrase_a = f"${amt_a:,}"
        qty_phrase_b = qty_phrase_a
    else:
        amt_a = rng.randint(20, 120)
        unit_a, _factor, _other_unit = rng.choice(pool["currencies_units"])
        unit_b = unit_a
        amt_b = amt_a
        qty_phrase_a = f"{amt_a} {unit_a}"
        qty_phrase_b = qty_phrase_a

    (ev1_clause, ev1_short), (ev2_clause, ev2_short) = rng.sample(pool["events"], 2)
    style_a = choose_style(rng)
    # Mostly same style for both docs; sometimes mix (real case files mix styles)
    style_b = style_a if rng.random() < 0.6 else choose_style(rng)
    if style_a != "multi" or style_b != "multi":
        style_a = style_a if style_a != "multi" else "narrative"
        style_b = style_b if style_b != "multi" else "narrative"
        ev1_clause, ev1_short = f"the {vehicle} arrived", "vehicle arrival"
    rel_a = rng.choice(["before", "after"])
    rel_b = rel_a
    include_qty = scenario in ("QTY", "MULTI_2", "MULTI_3", "COMPAT_ROUND", "COMPAT_PARAPHRASE") or rng.random() < 0.5
    include_seq = scenario in ("SEQ", "MULTI_2", "MULTI_3") or rng.random() < 0.5

    hints: dict[str, Any] = {}
    conflicts_spec: list[tuple[str, str, float, str, str, str]] = []
    status = "compatible"
    summary = ""
    date_phrase_a, _ = make_date_phrase(dt_a, doc_a, rng)
    date_phrase_b, _ = make_date_phrase(dt_b, doc_b, rng)

    active_conflicts: set[str] = set()
    if scenario == "DATE":
        active_conflicts.add("DATE")
    elif scenario == "LOCATION":
        active_conflicts.add("LOCATION")
    elif scenario == "QUANTITY":
        active_conflicts.add("QUANTITY")
        include_qty = True
    elif scenario == "SEQUENCE":
        active_conflicts.add("SEQUENCE")
        include_seq = True
    elif scenario == "MULTI_2":
        active_conflicts.update(rng.sample(["DATE", "LOCATION", "QUANTITY", "SEQUENCE"], 2))
        if "QUANTITY" in active_conflicts:
            include_qty = True
        if "SEQUENCE" in active_conflicts:
            include_seq = True
    elif scenario == "MULTI_3":
        active_conflicts.update(rng.sample(["DATE", "LOCATION", "QUANTITY", "SEQUENCE"], 3))
        if "QUANTITY" in active_conflicts:
            include_qty = True
        if "SEQUENCE" in active_conflicts:
            include_seq = True

    if "DATE" in active_conflicts:
        shift_kind = rng.choice(["days", "hours", "ampm"])
        if shift_kind == "days":
            delta_days = rng.choice([1, 2, 3, 5])
            dt_b = dt_a + timedelta(days=delta_days)
            delta_desc = f"{delta_days} day(s)"
            sev, conf = "high", round(rng.uniform(0.84, 0.96), 2)
            status_candidate = "potential_contradiction"
        elif shift_kind == "hours":
            delta_hrs = rng.choice([2, 3, 4, 6])
            dt_b = dt_a + timedelta(hours=delta_hrs)
            delta_desc = f"{delta_hrs} hour(s)"
            sev, conf = "medium", round(rng.uniform(0.75, 0.89), 2)
            status_candidate = rng.choice(["potential_contradiction", "partial_discrepancy"])
        else:
            dt_b = dt_a + timedelta(hours=12 if dt_a.hour < 12 else -12)
            delta_desc = "12 hour(s) (AM/PM difference)"
            sev, conf = "medium", round(rng.uniform(0.78, 0.90), 2)
            status_candidate = "partial_discrepancy"
        date_phrase_b, _ = make_date_phrase(dt_b, doc_b, rng)
        hints["date_check"] = {"delta": delta_desc, "status": "mismatch"}
        conflicts_spec.append((
            "DATE", sev, conf, "main", "main",
            f"Statement A lists {date_phrase_a} for the {vehicle}, whereas Statement B lists {date_phrase_b} (a difference of {delta_desc}).",
        ))
        status = status_candidate

    if "LOCATION" in active_conflicts:
        loc_b = rng.choice([x for x in pool["locations"] if x != loc_a])
        hints["location_check"] = {"location_a": loc_a, "location_b": loc_b, "overlap": True, "status": "mismatch"}
        conflicts_spec.append((
            "LOCATION", "high", round(rng.uniform(0.82, 0.95), 2), "main", "main",
            f"Statement A places the {vehicle} at {loc_a}, whereas Statement B places it at {loc_b} for the corresponding timeframe.",
        ))
        status = "potential_contradiction"

    if "QUANTITY" in active_conflicts:
        if qty_mode == "count":
            delta = rng.choice([3, 4, 5, 7, 9])
            amt_b = amt_a + delta
            qty_phrase_b = f"{amt_b} {plural}"
            pct = round(delta / amt_a * 100, 1)
            hints["quantity_check"] = {"a": f"{amt_a} {unit_a}", "b": f"{amt_b} {unit_b}", "diff": f"+{delta} (+{pct}%)", "status": "mismatch"}
            expl = f"Statement A reports {qty_phrase_a}, whereas Statement B reports {qty_phrase_b} (a difference of {delta} {plural}, or {pct}%)."
        elif qty_mode == "money":
            delta = rng.choice([2500, 4000, 6500, 11000])
            amt_b = amt_a + delta
            qty_phrase_b = f"${amt_b:,}"
            pct = round(delta / amt_a * 100, 1)
            hints["quantity_check"] = {"a": qty_phrase_a, "b": qty_phrase_b, "diff": f"+${delta:,} (+{pct}%)", "status": "mismatch"}
            expl = f"Statement A lists {qty_phrase_a}, whereas Statement B lists {qty_phrase_b} (a difference of ${delta:,}, or {pct}%)."
        else:
            unit_b = "lbs" if unit_a == "kg" else "kg"
            amt_b = amt_a  # classic unit confusion: same number, wrong unit
            qty_phrase_b = f"{amt_b} {unit_b}"
            hints["quantity_check"] = {"a": qty_phrase_a, "b": qty_phrase_b, "unit_mismatch": True, "status": "mismatch"}
            expl = f"Statement A records {qty_phrase_a}, whereas Statement B records {qty_phrase_b}, representing substantially different weights due to the unit difference ({unit_a} vs {unit_b})."
        conflicts_spec.append((
            "QUANTITY",
            "medium" if qty_mode != "count" or delta <= 5 else "high",
            round(rng.uniform(0.80, 0.94), 2),
            "qty", "qty", expl,
        ))
        status = "potential_contradiction"

    if "SEQUENCE" in active_conflicts:
        rel_b = "after" if rel_a == "before" else "before"
        hints["sequence_check"] = {
            "event_a": ev1_short,
            "event_b": ev2_short,
            "order_a": f"{ev1_short} {rel_a} {ev2_short}",
            "order_b": f"{ev1_short} {rel_b} {ev2_short}",
            "cycle_detected": True,
        }
        conflicts_spec.append((
            "SEQUENCE", "high", round(rng.uniform(0.85, 0.96), 2), "seq", "seq",
            f"Statement A states {ev1_clause} {rel_a} {ev2_clause}, whereas Statement B states {ev1_clause} {rel_b} {ev2_clause}, reversing the reported order of events.",
        ))
        status = "potential_contradiction"

    # Hard negatives
    if scenario == "COMPAT_PARAPHRASE":
        # Same exact time in 12h vs 24h, same quantity as word vs digit
        date_phrase_a = f"{fmt_time_12h(dt_a.hour, dt_a.minute)} on {fmt_date_human(dt_a.date(), rng)}"
        date_phrase_b = f"{dt_a.strftime('%Y-%m-%d')} at {fmt_time_24h(dt_a.hour, dt_a.minute)}"
        if qty_mode == "count" and amt_a in NUMBER_WORDS:
            qty_phrase_a = f"{NUMBER_WORDS[amt_a]} {plural}"
            qty_phrase_b = f"{amt_a} {plural}"
        hints = {"date_check": {"delta": "0 minutes", "status": "match"}, "location_check": {"overlap": True, "status": "match"}}
        status = "compatible"
        summary = "Statements A and B report consistent date, time, location, and details using different formatting conventions (e.g., 12-hour vs 24-hour clock)."
    elif scenario == "COMPAT_ROUND":
        # Approximate wording within minor rounding tolerance
        dt_b = dt_a + timedelta(minutes=rng.choice([3, 5, 7]))
        date_phrase_a = f"around {fmt_time_12h(dt_a.hour, dt_a.minute)} on {fmt_date_human(dt_a.date(), rng)}"
        date_phrase_b = f"{fmt_time_24h(dt_b.hour, dt_b.minute)} on {fmt_date_human(dt_b.date(), rng)}"
        if qty_mode == "count":
            amt_a = rng.choice([10, 15, 20, 25, 30])
            amt_b = amt_a + rng.choice([-1, 1])
            qty_phrase_a = f"about {amt_a} {plural}"
            qty_phrase_b = f"{amt_b} {plural}"
            hints["quantity_check"] = {"approx_wording": True, "diff_pct": round(1 / amt_a * 100, 1), "status": "within_rounding_tolerance"}
        hints["date_check"] = {"delta": f"{int((dt_b - dt_a).total_seconds() // 60)} minutes", "approx_wording": True, "status": "within_rounding_tolerance"}
        status = "compatible"
        summary = "Minor differences in timestamp and count fall within normal rounding and approximate-reporting tolerance; no material contradiction is indicated."
    elif scenario == "COMPAT_VAGUE":
        # Vague time/area vs specific time/location within same timeframe
        date_phrase_a = f"the evening of {fmt_date_human(dt_a.date(), rng)}" if dt_a.hour >= 17 else f"the morning of {fmt_date_human(dt_a.date(), rng)}"
        date_phrase_b = f"{fmt_time_24h(dt_a.hour, dt_a.minute)} on {fmt_date_human(dt_a.date(), rng)}"
        loc_a = rng.choice(pool["broad_areas"])
        hints = {"date_check": {"granularity": "broad_vs_specific", "status": "compatible"}, "location_check": {"granularity": "area_vs_specific", "status": "compatible"}}
        status = "compatible"
        summary = "Statement A provides a broader timeframe and area that are compatible with the more specific time and location recorded in Statement B."
    elif scenario == "INSUFFICIENT_CONTEXT":
        # Different vehicle and different day -> do not falsely flag
        other_vehicle = rng.choice([v for v in pool["vehicles"] if v != vehicle])
        other_loc = rng.choice([x for x in pool["locations"] if x != loc_a])
        other_dt = dt_a + timedelta(days=rng.randint(10, 45))
        other_date_phrase, _ = make_date_phrase(other_dt, doc_b, rng)
        text_a, _ = render_statement(
            doc_a, vehicle, loc_a, date_phrase_a, qty_phrase_a if include_qty else None,
            ev1_clause, rel_a, ev2_clause, f"A-{idx:04d}", rng, include_seq=include_seq, style=style_a,
        )
        text_b, _ = render_statement(
            doc_b, other_vehicle, other_loc, other_date_phrase, None,
            ev1_clause, rel_b, ev2_clause, f"B-{idx:04d}", rng, include_seq=False, style=style_b,
        )
        status = "insufficient_context"
        summary = f"Statement A references the {vehicle} on {date_phrase_a}, while Statement B references a different vehicle ({other_vehicle}) on {other_date_phrase}; there is insufficient shared context to treat these as conflicting accounts of the same event."
        hints = {"entity_match": False, "status": "distinct_entities"}
        target = ComparisonResult(
            status="insufficient_context",
            conflicts=[],
            summary=summary,
            needs_human_review=False,
        )
        use_hints = hints if rng.random() < 0.45 else None
        return {
            "task": "task_b",
            "scenario": scenario,
            "categories": [],
            "messages": [
                {"role": "system", "content": TASK_B_SYSTEM_PROMPT},
                {"role": "user", "content": format_task_b_user(meta_a, text_a, meta_b, text_b, use_hints)},
                {"role": "assistant", "content": json.dumps(target.model_dump(), ensure_ascii=False)},
            ],
        }

    text_a, spans_a = render_statement(
        doc_a, vehicle, loc_a, date_phrase_a, qty_phrase_a if include_qty else None,
        ev1_clause, rel_a, ev2_clause, f"A-{idx:04d}", rng, include_seq=include_seq, style=style_a,
    )
    text_b, spans_b = render_statement(
        doc_b, vehicle, loc_b, date_phrase_b, qty_phrase_b if include_qty else None,
        ev1_clause, rel_b, ev2_clause, f"B-{idx:04d}", rng, include_seq=include_seq, style=style_b,
    )

    conflict_items: list[DiscrepancyItem] = []
    for cat, sev, conf, key_a, key_b, expl in conflicts_spec:
        qa = spans_a[key_a]
        qb = spans_b[key_b]
        assert qa and qa in text_a and qb and qb in text_b
        conflict_items.append(
            DiscrepancyItem(
                category=cat,  # type: ignore[arg-type]
                severity=sev,  # type: ignore[arg-type]
                confidence=conf,
                excerpt_a_quote=qa,
                excerpt_b_quote=qb,
                neutral_explanation=expl,
                benign_explanations=pick_benign(cat, rng, k=2),
                needs_human_review=True,
            )
        )

    if conflict_items:
        cats_str = ", ".join(item.category for item in conflict_items)
        summary = (
            f"Identified {len(conflict_items)} potential discrepancy item(s) across categories: {cats_str}. "
            "These flags are leads for human review and are not proof of wrongdoing."
        )
        needs_review = True
    else:
        needs_review = False

    target = ComparisonResult(
        status=status,  # type: ignore[arg-type]
        conflicts=conflict_items,
        summary=summary,
        needs_human_review=needs_review,
    )
    use_hints = hints if (hints and rng.random() < 0.45) else None
    return {
        "task": "task_b",
        "scenario": scenario,
        "categories": [c.category for c in conflict_items],
        "messages": [
            {"role": "system", "content": TASK_B_SYSTEM_PROMPT},
            {"role": "user", "content": format_task_b_user(meta_a, text_a, meta_b, text_b, use_hints)},
            {"role": "assistant", "content": json.dumps(target.model_dump(), ensure_ascii=False)},
        ],
    }


def build_split(split: str, n_task_a: int, n_task_b: int, seed: int) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    pool = POOLS[split]
    rows: list[dict[str, Any]] = []

    for i in range(n_task_a):
        rows.append(build_task_a_example(pool, rng, i + 1))

    # Weighted Task B distribution:
    # Single conflicts: 52% (13% each) | Multi-conflict: 18% | Hard negatives: 30%
    scenario_weights = [
        ("DATE", 13),
        ("LOCATION", 13),
        ("QUANTITY", 13),
        ("SEQUENCE", 13),
        ("MULTI_2", 10),
        ("MULTI_3", 8),
        ("COMPAT_PARAPHRASE", 10),
        ("COMPAT_ROUND", 7),
        ("COMPAT_VAGUE", 5),
        ("INSUFFICIENT_CONTEXT", 8),
    ]
    scenarios = [s for s, _ in scenario_weights]
    weights = [w for _, w in scenario_weights]
    chosen = rng.choices(scenarios, weights=weights, k=n_task_b)
    for j, sc in enumerate(chosen):
        rows.append(build_task_b_example(pool, rng, sc, j + 1))

    rng.shuffle(rows)
    return rows


# ---------------------------------------------------------------------------
# 3 Realistic Multi-Statement Fictional Demo Cases (for Phases 3-6)
# ---------------------------------------------------------------------------
def build_demo_cases() -> dict[str, dict[str, Any]]:
    return {
        "case_01_harbor_warehouse.json": {
            "case_id": "DEMO-2025-001",
            "title": "Harbor Warehouse Inventory Audit",
            "summary": "Fictional multi-document case file involving an after-hours warehouse alarm and missing electronics shipment.",
            "notice": "FICTIONAL TRAINING/DEMO CASE — No real persons or incidents.",
            "statements": [
                {
                    "statement_id": "S1",
                    "doc_type": "WITNESS_STATEMENT",
                    "title": "Night Guard Witness Statement",
                    "author": "Arthur Pendelton (Security Contractor)",
                    "reported_date": "2025-03-15",
                    "text": (
                        "I began my perimeter round on March 14, 2025 around 8:00 PM. "
                        "A blue delivery van pulled into the North Loading Dock at 8:15 PM on March 14, 2025, right before the perimeter alarm sounded. "
                        "From the booth I counted 14 pallets of sealed electronics stacked near Dock 4. "
                        "I called dispatch after the van exited through the same gate."
                    ),
                },
                {
                    "statement_id": "S2",
                    "doc_type": "OFFICER_INCIDENT_REPORT",
                    "title": "Initial Responding Officer Report",
                    "author": "Officer R. Reyes (Badge #412)",
                    "reported_date": "2025-03-15",
                    "text": (
                        "Unit 14 responded to Harbor Warehouse on 2025-03-14 at 20:32 hrs following an automated intrusion alert. "
                        "Initial walkthrough with the night guard placed the blue delivery van at the East Gate at 20:15 hrs on March 16, 2025, after the perimeter alarm sounded. "
                        "Shipping bay log appeared to show about 14 pallets earlier in the shift."
                    ),
                },
                {
                    "statement_id": "S3",
                    "doc_type": "DISPATCH_CAD_LOG",
                    "title": "CAD Dispatch Event Log",
                    "author": "Dispatch Console #2",
                    "reported_date": "2025-03-14",
                    "text": (
                        "CAD-8841 [2025-03-14 20:19 hrs]: Automated perimeter alarm triggered at North Loading Dock. "
                        "CAD-8842 [2025-03-14 20:22 hrs]: Security contractor called 911 regarding blue delivery van. "
                        "CAD-8845 [2025-03-14 20:32 hrs]: Unit 14 arrived on scene at North Loading Dock."
                    ),
                },
                {
                    "statement_id": "S4",
                    "doc_type": "EVIDENCE_PROPERTY_RECEIPT",
                    "title": "Warehouse Shipping Reconciliation",
                    "author": "Det. M. Osei (Badge #275)",
                    "reported_date": "2025-03-16",
                    "text": (
                        "INVENTORY RECEIPT [EV-102]: Post-incident audit at Dock 4 verified 18 pallets of sealed electronics (declared value $48,500) remaining on the manifest prior to departure. "
                        "Compared to the morning handoff count of 14 pallets, four pallets require reconciliation."
                    ),
                },
            ],
            "expected_discrepancies": ["DATE", "LOCATION", "QUANTITY", "SEQUENCE"],
        },
        "case_02_express_freight.json": {
            "case_id": "DEMO-2025-002",
            "title": "Express Freight Delivery Incident",
            "summary": "Fictional freight handoff case featuring unit confusion (kg vs lbs), dual location-time claims, and sequence reversal.",
            "notice": "FICTIONAL TRAINING/DEMO CASE — No real persons or incidents.",
            "statements": [
                {
                    "statement_id": "S1",
                    "doc_type": "WITNESS_STATEMENT",
                    "title": "Driver Written Statement",
                    "author": "Devon Brooks (Driver #209)",
                    "reported_date": "2025-05-04",
                    "text": (
                        "I arrived at South Service Bay at 10:30 AM on May 3, 2025 with the white cargo truck. "
                        "The dock manifest listed 120 kg of copper spools. "
                        "I signed the transfer receipt before the bay shutter was raised and remained at South Service Bay until 11:15 AM."
                    ),
                },
                {
                    "statement_id": "S2",
                    "doc_type": "WITNESS_STATEMENT",
                    "title": "Dock Supervisor Statement",
                    "author": "Priya Nair (Dock Supervisor)",
                    "reported_date": "2025-05-04",
                    "text": (
                        "The white cargo truck pulled into West Perimeter Fence at 10:40 AM on May 3, 2025. "
                        "I weighed the cargo spools and logged 120 lbs on the intake clipboard. "
                        "In my recollection, the bay shutter was raised before the driver signed the transfer receipt."
                    ),
                },
                {
                    "statement_id": "S3",
                    "doc_type": "CCTV_ACCESS_LOG",
                    "title": "Gate Access & Camera Log",
                    "author": "CAM-07 / Badge Reader #3",
                    "reported_date": "2025-05-03",
                    "text": (
                        "CAM-07 [2025-05-03 10:32 hrs]: White cargo truck entered South Service Bay. "
                        "READER-03 [2025-05-03 10:36 hrs]: Bay shutter sensor recorded open state. "
                        "CAM-07 [2025-05-03 10:41 hrs]: Driver observed signing clipboard after shutter opened."
                    ),
                },
            ],
            "expected_discrepancies": ["LOCATION", "QUANTITY", "SEQUENCE"],
        },
        "case_03_evidence_locker.json": {
            "case_id": "DEMO-2025-003",
            "title": "Evidence Locker Chain-of-Custody Check",
            "summary": "Fictional internal audit case mixing real timestamp/count/sequence discrepancies with benign rounding.",
            "notice": "FICTIONAL TRAINING/DEMO CASE — No real persons or incidents.",
            "statements": [
                {
                    "statement_id": "S1",
                    "doc_type": "EVIDENCE_PROPERTY_RECEIPT",
                    "title": "Evidence Clerk Intake Log",
                    "author": "Elena Morales (Evidence Clerk)",
                    "reported_date": "2025-08-19",
                    "text": (
                        "INTAKE [PR-440]: Received 12 sealed evidence envelopes and about 20 cartons at Vault Corridor A on August 18, 2025 at 14:15 hrs. "
                        "The intake seal was applied after the clerk logged the tag numbers."
                    ),
                },
                {
                    "statement_id": "S2",
                    "doc_type": "OFFICER_INCIDENT_REPORT",
                    "title": "Detective Supplemental Report",
                    "author": "Det. L. Fontaine (Badge #214)",
                    "reported_date": "2025-08-20",
                    "text": (
                        "Supplemental audit reflects 9 sealed evidence envelopes and 19 cartons transferred to Vault Corridor A on August 18, 2025 at 16:45 hrs. "
                        "Notes indicate the intake seal was applied before the tag numbers were logged."
                    ),
                },
                {
                    "statement_id": "S3",
                    "doc_type": "CCTV_ACCESS_LOG",
                    "title": "Vault Badge Access Log",
                    "author": "Badge Reader V-01",
                    "reported_date": "2025-08-18",
                    "text": (
                        "ACCESS [2025-08-18 14:12 hrs]: Badge granted to Vault Corridor A (Evidence Clerk). "
                        "ACCESS [2025-08-18 14:28 hrs]: Exit logged from Vault Corridor A. "
                        "No vault badge swipe recorded between 16:00 hrs and 17:30 hrs."
                    ),
                },
            ],
            "expected_discrepancies": ["DATE", "QUANTITY", "SEQUENCE"],
        },
    }


def generate_all(output_dir: Path | None = None, demo_dir: Path | None = None) -> dict[str, int]:
    out = output_dir or (ROOT / "data" / "processed")
    demos = demo_dir or (ROOT / "data" / "demo_cases")
    out.mkdir(parents=True, exist_ok=True)
    demos.mkdir(parents=True, exist_ok=True)

    splits = {
        "train": build_split("train", n_task_a=720, n_task_b=1200, seed=101),
        "valid": build_split("valid", n_task_a=90, n_task_b=150, seed=202),
        "test": build_split("test", n_task_a=90, n_task_b=150, seed=303),
    }

    counts: dict[str, int] = {}
    for split_name, rows in splits.items():
        path = out / f"{split_name}.jsonl"
        with path.open("w", encoding="utf-8") as f:
            for row in rows:
                # MLX ChatDataset only reads "messages"; strip metadata keys
                f.write(json.dumps({"messages": row["messages"]}, ensure_ascii=False) + "\n")
        counts[split_name] = len(rows)

    for fname, payload in build_demo_cases().items():
        (demos / fname).write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    return counts


if __name__ == "__main__":
    result = generate_all()
    print(f"Generated dataset splits: {result}")
