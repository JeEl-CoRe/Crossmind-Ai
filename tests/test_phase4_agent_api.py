"""Phase 4 tests: RBAC auth, safety guardrails, 5-node LangGraph agent, RAG chat, audit log & brief export."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.agent.guardrails import (
    ADVISORY_DISCLAIMER,
    enforce_discrepancy_guardrails,
    sanitize_neutral_text,
)
from backend.app.auth import seed_default_dev_users
from backend.app.config import Settings
from backend.app.db.auth_db import (
    AuthEvent,
    AuthUser,
    build_auth_engine,
    get_auth_db,
    init_auth_db,
    make_auth_session_factory,
)
from backend.app.db.session import build_engine, get_db, init_db, make_session_factory
from backend.app.main import app, get_hybrid_index, get_llm_client, get_nli_filter
from backend.app.prompts import TASK_A_SYSTEM_PROMPT, TASK_B_SYSTEM_PROMPT
from backend.app.rag.hybrid import HybridCaseIndex, NLIScore
from backend.app.schemas import DiscrepancyItem, find_accusatory_terms


def _stub_embed(texts: list[str]) -> list[list[float]]:
    """Fast deterministic 16-dim bag-of-words hash embedding for unit tests."""
    out: list[list[float]] = []
    for t in texts:
        vec = [0.0] * 16
        for tok in t.lower().split():
            idx = int(hashlib.md5(tok.encode()).hexdigest(), 16) % 16
            vec[idx] += 1.0
        norm = sum(v * v for v in vec) ** 0.5 or 1.0
        out.append([v / norm for v in vec])
    return out


class _StubNLI:
    def score_pairs(self, pairs: list[tuple[str, str]]) -> list[NLIScore]:
        return [NLIScore(0.88, 0.05, 0.07, "contradiction") for _ in pairs]


class _StubLLM:
    model_id = "Qwen2.5-7B-Instruct-4bit"
    adapter_version = "for07-v2"

    def chat(self, system_prompt: str, user_prompt: str, *, max_tokens: int = 800) -> str:
        if system_prompt == TASK_A_SYSTEM_PROMPT:
            if "March 14, 2025, right before the perimeter alarm sounded" in user_prompt:
                return json.dumps({
                    "facts": [
                        {
                            "category": "DATE",
                            "entity": "blue delivery van",
                            "claim_summary": "Arrived 2025-03-14 20:15",
                            "raw_value": "8:15 PM on March 14, 2025",
                            "normalized_value": {"iso_datetime": "2025-03-14T20:15:00"},
                            "exact_quote": "A blue delivery van pulled into the North Loading Dock at 8:15 PM on March 14, 2025, right before the perimeter alarm sounded.",
                        },
                        {
                            "category": "LOCATION",
                            "entity": "blue delivery van",
                            "claim_summary": "Located at North Loading Dock",
                            "raw_value": "North Loading Dock",
                            "normalized_value": {"location": "North Loading Dock"},
                            "exact_quote": "A blue delivery van pulled into the North Loading Dock at 8:15 PM on March 14, 2025, right before the perimeter alarm sounded.",
                        },
                        {
                            "category": "SEQUENCE",
                            "entity": "van / alarm",
                            "claim_summary": "van arrived before perimeter alarm sounded",
                            "raw_value": "before the perimeter alarm sounded",
                            "normalized_value": {"event_a": "blue delivery van arrived", "relation": "before", "event_b": "perimeter alarm sounded"},
                            "exact_quote": "A blue delivery van pulled into the North Loading Dock at 8:15 PM on March 14, 2025, right before the perimeter alarm sounded.",
                        },
                    ]
                })
            if "East Gate at 20:15 hrs on March 16, 2025" in user_prompt:
                return json.dumps({
                    "facts": [
                        {
                            "category": "DATE",
                            "entity": "blue delivery van",
                            "claim_summary": "Arrived 2025-03-16 20:15",
                            "raw_value": "20:15 hrs on March 16, 2025",
                            "normalized_value": {"iso_datetime": "2025-03-16T20:15:00"},
                            "exact_quote": "Initial walkthrough with the night guard placed the blue delivery van at the East Gate at 20:15 hrs on March 16, 2025, after the perimeter alarm sounded.",
                        },
                        {
                            "category": "LOCATION",
                            "entity": "blue delivery van",
                            "claim_summary": "Located at East Gate",
                            "raw_value": "East Gate",
                            "normalized_value": {"location": "East Gate"},
                            "exact_quote": "Initial walkthrough with the night guard placed the blue delivery van at the East Gate at 20:15 hrs on March 16, 2025, after the perimeter alarm sounded.",
                        },
                        {
                            "category": "SEQUENCE",
                            "entity": "van / alarm",
                            "claim_summary": "van arrived after perimeter alarm sounded",
                            "raw_value": "after the perimeter alarm sounded",
                            "normalized_value": {"event_a": "blue delivery van arrived", "relation": "after", "event_b": "perimeter alarm sounded"},
                            "exact_quote": "Initial walkthrough with the night guard placed the blue delivery van at the East Gate at 20:15 hrs on March 16, 2025, after the perimeter alarm sounded.",
                        },
                    ]
                })
            return json.dumps({"facts": []})

        if system_prompt == TASK_B_SYSTEM_PROMPT:
            if "North Loading Dock at 8:15 PM on March 14, 2025" in user_prompt and "East Gate at 20:15 hrs on March 16, 2025" in user_prompt:
                # Deliberately include an accusatory word ("lied") to prove the Guardrail Critic strips it!
                return json.dumps({
                    "status": "potential_contradiction",
                    "conflicts": [
                        {
                            "category": "DATE",
                            "severity": "high",
                            "confidence": 0.92,
                            "excerpt_a_quote": "A blue delivery van pulled into the North Loading Dock at 8:15 PM on March 14, 2025, right before the perimeter alarm sounded.",
                            "excerpt_b_quote": "Initial walkthrough with the night guard placed the blue delivery van at the East Gate at 20:15 hrs on March 16, 2025, after the perimeter alarm sounded.",
                            "neutral_explanation": "Witness A lied about the date: March 14 vs March 16 (2 days apart).",
                            "benign_explanations": ["Possible clerical typo between 14 and 16."],
                            "needs_human_review": True,
                        },
                        {
                            "category": "SEQUENCE",
                            "severity": "high",
                            "confidence": 0.91,
                            "excerpt_a_quote": "A blue delivery van pulled into the North Loading Dock at 8:15 PM on March 14, 2025, right before the perimeter alarm sounded.",
                            "excerpt_b_quote": "Initial walkthrough with the night guard placed the blue delivery van at the East Gate at 20:15 hrs on March 16, 2025, after the perimeter alarm sounded.",
                            "neutral_explanation": "Statement A reports arrival before the alarm, whereas Statement B reports arrival after the alarm.",
                            "benign_explanations": ["Stress-related recall difference on closely timed events."],
                            "needs_human_review": True,
                        },
                    ],
                    "summary": "Potential date and sequence discrepancies flagged for human review.",
                    "needs_human_review": True,
                })
            return json.dumps({
                "status": "compatible",
                "conflicts": [],
                "summary": "No material contradiction identified.",
                "needs_human_review": False,
            })

        # Grounded RAG chat response
        return "According to [S1: Night Guard Witness Statement], the van arrived at 8:15 PM on March 14, 2025."


def test_production_security_refuses_default_jwt_secret() -> None:
    prod_bad = Settings(environment="production", jwt_secret="change-me-in-production")
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        prod_bad.validate_security()

    prod_good = Settings(environment="production", jwt_secret="a-very-strong-random-police-secret-key-9999")
    prod_good.validate_security()


def test_guardrail_critic_sanitizes_accusations_and_rejects_hallucinations() -> None:
    cleaned, changed = sanitize_neutral_text("The suspect lied and fabricated a fraudulent log.")
    assert changed is True
    assert find_accusatory_terms(cleaned) == []

    # Hallucinated quote rejected
    hallucinated = DiscrepancyItem(
        category="QUANTITY",
        severity="high",
        confidence=0.9,
        excerpt_a_quote="Totally invented sentence not in the document.",
        excerpt_b_quote="Also invented.",
        neutral_explanation="Mismatch.",
        benign_explanations=["Typo."],
        needs_human_review=True,
    )
    assert enforce_discrepancy_guardrails(hallucinated, "Actual text A.", "Actual text B.") is None


def test_full_phase4_api_rbac_agent_review_chat_and_brief() -> None:
    engine = init_db(build_engine("sqlite:///:memory:"))
    session_factory = make_session_factory(engine)
    auth_engine = init_auth_db(build_auth_engine("sqlite:///:memory:"))
    auth_session_factory = make_auth_session_factory(auth_engine)
    with auth_session_factory() as adb:
        seed_default_dev_users(adb)

    index = HybridCaseIndex(ephemeral=True, embed_fn=_stub_embed)
    stub_nli = _StubNLI()
    stub_llm = _StubLLM()

    def override_db():
        with session_factory() as db:
            yield db

    def override_auth_db():
        with auth_session_factory() as adb:
            yield adb

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_auth_db] = override_auth_db
    app.dependency_overrides[get_hybrid_index] = lambda: index
    app.dependency_overrides[get_nli_filter] = lambda: stub_nli
    app.dependency_overrides[get_llm_client] = lambda: stub_llm

    try:
        client = TestClient(app)

        # 1. Health endpoint
        h = client.get("/health")
        assert h.status_code == 200
        assert h.json()["offline_mode"] is True

        # 2. Login as detective & supervisor
        det_tok = client.post("/auth/login", json={"username": "detective1", "password": "detective123"}).json()["access_token"]
        sup_tok = client.post("/auth/login", json={"username": "supervisor1", "password": "supervisor123"}).json()["access_token"]
        det_hdr = {"Authorization": f"Bearer {det_tok}"}
        sup_hdr = {"Authorization": f"Bearer {sup_tok}"}

        # 3. Load Demo Case 1 (Harbor Warehouse)
        res = client.post("/cases/load-demo/case_01_harbor_warehouse", headers=det_hdr)
        assert res.status_code == 201
        case_id = res.json()["id"]

        # 4. Run 5-node LangGraph Contradiction-Hunting Agent
        an = client.post(f"/cases/{case_id}/analyze", headers=det_hdr)
        assert an.status_code == 200
        an_data = an.json()
        assert an_data["facts_extracted"] == 6
        assert an_data["flags_created"] == 2

        # 5. Inspect side-by-side flags: verify exact char offsets, symbolic evidence & non-accusatory guardrail!
        flags_res = client.get(f"/cases/{case_id}/flags", headers=det_hdr)
        assert flags_res.status_code == 200
        flags = flags_res.json()["flags"]
        assert len(flags) == 2
        for fl in flags:
            sa = fl["statement_a"]
            sb = fl["statement_b"]
            assert sa["raw_text"][sa["char_start"] : sa["char_end"]] == sa["excerpt"]
            assert sb["raw_text"][sb["char_start"] : sb["char_end"]] == sb["excerpt"]
            # Guardrail must have stripped "lied" from the DATE explanation!
            assert find_accusatory_terms(fl["neutral_explanation"]) == []
            assert fl["symbolic_evidence"]["date_check"]["status"] == "mismatch"
            assert fl["symbolic_evidence"]["sequence_check"]["cycle_detected"] is True
            assert fl["adapter_version"] == "for07-v2"

        # 6. Court-safe brief BEFORE detective review must exclude unreviewed flags!
        brief_pre = client.get(f"/cases/{case_id}/brief", headers=det_hdr).json()
        assert brief_pre["summary_counts"]["included_flags"] == 0
        assert brief_pre["summary_counts"]["excluded_unreviewed_or_dismissed"] == 2
        assert brief_pre["advisory_disclaimer"] == ADVISORY_DISCLAIMER
        assert len(brief_pre["evidence_chain_of_custody"]) == 4

        # 7. Detective reviews & confirms flag #1
        flag_id = flags[0]["id"]
        rev = client.patch(
            f"/cases/{case_id}/flags/{flag_id}/review",
            headers=det_hdr,
            json={"review_status": "confirmed_discrepancy", "reviewer_notes": "Follow up with guard & CAD console."},
        )
        assert rev.status_code == 200
        assert rev.json()["review_status"] == "confirmed_discrepancy"

        # 8. Court-safe brief AFTER review includes ONLY the reviewed flag (both JSON and Markdown)
        brief_post = client.get(f"/cases/{case_id}/brief", headers=det_hdr).json()
        assert brief_post["summary_counts"]["included_flags"] == 1
        md = client.get(f"/cases/{case_id}/brief?fmt=markdown", headers=det_hdr)
        assert md.status_code == 200
        assert "ADVISORY TOOL ONLY" in md.text
        assert "SHA-256" in md.text

        # 9. Grounded Investigator RAG Chat
        chat = client.post(f"/cases/{case_id}/chat", headers=det_hdr, json={"question": "When did the blue van arrive?"})
        assert chat.status_code == 200
        assert len(chat.json()["citations"]) >= 1
        assert "March 14" in chat.json()["answer"]

        # 10. RBAC enforcement on immutable audit log (detective -> 403, supervisor -> 200)
        assert client.get(f"/cases/{case_id}/audit", headers=det_hdr).status_code == 403
        audit = client.get(f"/cases/{case_id}/audit", headers=sup_hdr)
        assert audit.status_code == 200
        actions = [e["action"] for e in audit.json()]
        assert "LOAD_DEMO_CASE" in actions
        assert "ANALYZE_CASE" in actions
        assert "REVIEW_FLAG" in actions
        assert "EXPORT_BRIEF" in actions
        assert "RAG_CHAT_QUERY" in actions
    finally:
        app.dependency_overrides.clear()


def test_create_account_with_role_persists_in_auth_db_and_enforces_rbac() -> None:
    case_engine = init_db(build_engine("sqlite:///:memory:"))
    case_factory = make_session_factory(case_engine)
    auth_engine = init_auth_db(build_auth_engine("sqlite:///:memory:"))
    auth_factory = make_auth_session_factory(auth_engine)

    def override_db():
        with case_factory() as db:
            yield db

    def override_auth_db():
        with auth_factory() as adb:
            yield adb

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_auth_db] = override_auth_db

    try:
        client = TestClient(app)

        # 1. Create a Detective account in the dedicated auth DB
        r_det = client.post(
            "/auth/register",
            json={
                "username": "det_vance",
                "password": "strongpassword1",
                "full_name": "Det. A. Vance",
                "badge_number": "BADGE-509",
                "role": "detective",
            },
        )
        assert r_det.status_code == 201
        assert r_det.json()["user"]["role"] == "detective"

        # Duplicate username must be rejected with 409
        dup = client.post(
            "/auth/register",
            json={
                "username": "det_vance",
                "password": "strongpassword1",
                "full_name": "Duplicate",
                "role": "supervisor",
            },
        )
        assert dup.status_code == 409

        # Self-registering as admin must be blocked (422 validation error)
        adm_try = client.post(
            "/auth/register",
            json={
                "username": "rogue_admin",
                "password": "strongpassword1",
                "full_name": "Rogue Admin",
                "role": "admin",
            },
        )
        assert adm_try.status_code == 422

        # 2. Sign in again with the newly created Detective account -> restores detective role
        login_det = client.post("/auth/login", json={"username": "det_vance", "password": "strongpassword1"})
        assert login_det.status_code == 200
        det_user = login_det.json()["user"]
        assert det_user["role"] == "detective"
        det_hdr = {"Authorization": f"Bearer {login_det.json()['access_token']}"}

        # Detective can create cases, cannot view audit log
        c_res = client.post(
            "/cases",
            headers=det_hdr,
            json={"case_number": "AUTH-TEST-01", "title": "Role Verification Case", "summary": ""},
        )
        assert c_res.status_code == 201
        case_id = c_res.json()["id"]
        assert client.get(f"/cases/{case_id}/audit", headers=det_hdr).status_code == 403

        # 3. Create an Auditor account -> sign in again -> read-only + audit access enforced
        r_aud = client.post(
            "/auth/register",
            json={
                "username": "aud_chen",
                "password": "auditpassword2",
                "full_name": "Auditor M. Chen",
                "role": "auditor",
            },
        )
        assert r_aud.status_code == 201
        login_aud = client.post("/auth/login", json={"username": "aud_chen", "password": "auditpassword2"})
        assert login_aud.status_code == 200
        assert login_aud.json()["user"]["role"] == "auditor"
        aud_hdr = {"Authorization": f"Bearer {login_aud.json()['access_token']}"}

        # Auditor is blocked from creating cases (403) but allowed to view cases & audit trail (200)
        assert (
            client.post(
                "/cases",
                headers=aud_hdr,
                json={"case_number": "AUD-BLOCK", "title": "Blocked", "summary": ""},
            ).status_code
            == 403
        )
        assert client.get(f"/cases/{case_id}", headers=aud_hdr).status_code == 200
        assert client.get(f"/cases/{case_id}/audit", headers=aud_hdr).status_code == 200

        # Confirm users and auth events were persisted in the separate auth database
        with auth_factory() as adb:
            assert adb.query(AuthUser).count() == 2
            assert adb.query(AuthEvent).count() >= 4
    finally:
        app.dependency_overrides.clear()
