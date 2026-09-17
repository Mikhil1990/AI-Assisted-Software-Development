"""unit D10 (ADR 0100 §3/§4/§6, spec phase-d/19 `tasks/06`) — persona gates are
conditional on the ratified set, ratified at the existing `level_1_decision` gate, and
the pass never self-applies.

Every assertion here maps to one of `tasks/06`'s Evaluation Criteria; the criterion is
named in each test's docstring.
"""
import inspect
import json
from pathlib import Path

import pytest

from agent_monitoring import db
from agent_monitoring.api import _helpers

from .conftest import SEED_ORG_ID, SEED_USER_ID


def _seed(db_path: Path, *, with_block: bool = False, proposed=None,
          over_inclusive: bool = False, note=None, dossier_id: str = "dos-1"):
    """A dossier with a primary run, an (optionally empty) product roster, and an
    optionally pre-stored computed persona set."""
    conn = db.get_connection(db_path)
    try:
        org_id = SEED_ORG_ID
        profile = db.get_or_create_org_product_profile(conn, org_id, name="P", ontology_version=1)
        if with_block:
            db.upsert_product_block(
                conn, org_id, profile["id"], block_key="b1", name="B1", purpose="p", kind="service",
            )
        db.create_dossier(conn, dossier_id, org_id, profile["id"], None)
        from agent_monitoring.history import AgentRunRecord

        db.record_run_start(
            conn,
            AgentRunRecord(
                run_id=f"run-{dossier_id}", tenant_id=org_id, repo="o/r", pr_number=0,
                action="open-dossier", deployment_model="A", status="running",
                started_at="2026-09-06T00:00:00+00:00",
            ),
        )
        db.set_dossier_primary_run_id(conn, org_id, dossier_id, f"run-{dossier_id}")
        db.set_org_role(conn, org_id, SEED_USER_ID, "admin")
        if proposed is not None:
            _helpers.store_dossier_proposed_personas(
                conn, org_id, dossier_id,
                proposed=[{"persona": p, "reason": "r", "confidence_note": "clear"} for p in proposed],
                over_inclusive=over_inclusive, over_inclusive_note=note,
            )
    finally:
        conn.close()
    return dossier_id


def _open_level_1(api_client, dossier_id="dos-1"):
    resp = api_client.post(f"/api/dossiers/{dossier_id}/level-1", json={"feature_description": "a feature"})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def _approve(api_client, approval_id, ratified=None):
    body = None if ratified is None else {"ratified_personas": ratified}
    resp = api_client.post(f"/api/approvals/{approval_id}/approve", json=body)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _run_approvals(db_path, dossier_id="dos-1"):
    conn = db.get_connection(db_path)
    try:
        return [
            a for a in db.list_approvals(conn, SEED_ORG_ID)
            if a["run_id"] == f"run-{dossier_id}"
        ]
    finally:
        conn.close()


def _all_approvals_for_dossier(db_path, dossier_id="dos-1"):
    conn = db.get_connection(db_path)
    try:
        run_a = [a for a in db.list_approvals(conn, SEED_ORG_ID) if a["run_id"] == f"run-{dossier_id}"]
        lvl1 = db.find_level_1_decisions(conn, SEED_ORG_ID, dossier_id)
        return run_a, lvl1
    finally:
        conn.close()


# --- Criterion: a ratified set of two → exactly the two gates, and only after level-1 --

def test_ratified_pair_opens_exactly_two_persona_gates_only_after_level_1(client):
    """Criterion 1+2: before level-1 resolves, the only approval is the level_1_decision;
    after approving with `{business_stakeholder, qa_test_owner}` the dossier has exactly
    the two persona gates (`feature_scope`, `test_coverage`) and no others. (Was the PM's
    `feature_spec` pair; ADR 0151 §1 / spec phase-d/30 VD5 stopped opening that gate.)"""
    api_client, db_path = client
    _seed(db_path)

    approval_id = _open_level_1(api_client)
    run_a, lvl1 = _all_approvals_for_dossier(db_path)
    # before level-1 resolves: zero run-scoped persona gates; one level_1_decision
    assert run_a == []
    assert len(lvl1) == 1 and lvl1[0]["type"] == "level_1_decision"

    _approve(api_client, approval_id, ratified=["business_stakeholder", "qa_test_owner"])

    run_a, _ = _all_approvals_for_dossier(db_path)
    assert sorted(a["type"] for a in run_a) == ["feature_scope", "test_coverage"]
    assert {a["persona"] for a in run_a} == {"business_stakeholder", "qa_test_owner"}
    assert all(a["status"] == "pending" for a in run_a)


def test_absent_ratified_set_means_the_computed_set_stands(client):
    """Criterion: the approve call may omit a ratified set — then the computed `proposed`
    set stands as ratified."""
    api_client, db_path = client
    _seed(db_path, proposed=["qa_test_owner", "ux_designer"], over_inclusive=True, note="ux_designer marginal")

    approval_id = _open_level_1(api_client)
    _approve(api_client, approval_id)  # no body

    conn = db.get_connection(db_path)
    try:
        dossier = db.get_dossier(conn, SEED_ORG_ID, "dos-1")
        rp = _helpers.dossier_required_personas(dossier)
    finally:
        conn.close()
    assert sorted(rp["ratified"]) == ["qa_test_owner", "ux_designer"]
    run_a, _ = _all_approvals_for_dossier(db_path)
    assert sorted(a["type"] for a in run_a) == ["test_coverage", "ux_intent"]


# --- Criterion: an empty ratified set opens zero gates and still reaches close ---------

def test_empty_ratified_set_opens_zero_gates_and_reaches_close(client):
    """Criterion 3+5: an empty ratified set opens zero persona gates after level-1
    approval and the dossier still reaches `closed` — through exactly two unconditional
    human stops (level-1 and the close-time go/no-go) and no more."""
    api_client, db_path = client
    _seed(db_path, proposed=[])  # dependency-bump path, no product blocks -> empty dispatch

    approval_id = _open_level_1(api_client)
    _approve(api_client, approval_id, ratified=[])

    run_a, _ = _all_approvals_for_dossier(db_path)
    persona_gate_types = set(_helpers.RATIFIED_PERSONA_APPROVAL_GATE.values())
    # exactly one approval opened on the run: the closing go/no-go, assigned to the
    # product_manager fallback signer (business_stakeholder is not in the ratified set;
    # ADR 0151 §1 / spec phase-d/30 VD6 — was: architect).
    assert len(run_a) == 1
    closing = run_a[0]
    assert closing["type"] == "feature_scope" and closing["persona"] == "product_manager"
    assert closing["status"] == "pending"

    _approve(api_client, closing["id"])

    conn = db.get_connection(db_path)
    try:
        dossier = db.get_dossier(conn, SEED_ORG_ID, "dos-1")
        drift = db.find_drift_checks(conn, SEED_ORG_ID, dossier_id="dos-1")
    finally:
        conn.close()
    assert dossier["status"] == "closed"
    # exactly two unconditional stops: the level-1 decision and the close-time go/no-go.
    # No drift check fired (predicted == actual == empty for a true dependency bump).
    assert drift == []
    run_a, lvl1 = _all_approvals_for_dossier(db_path)
    unconditional = [a for a in ([*run_a, *lvl1]) if a["type"] in ("level_1_decision", "feature_scope")]
    assert len(unconditional) == 2
    assert all(a["type"] not in persona_gate_types or a["type"] == "feature_scope" for a in run_a)


# --- Criterion: the pass never self-applies (call-site enumeration) -------------------

def test_gate_opener_is_reached_only_from_approve_level_1_decision():
    """Criterion 4 (spec Review Note 7): enumerate every call site of the gate opener
    `_open_ratified_persona_gates` in the hosted helpers module and assert each is inside
    `_approve_level_1_decision`. There is no other branch that opens a persona gate."""
    src = Path(_helpers.__file__).read_text()
    lines = src.splitlines()
    call_lines = [i for i, ln in enumerate(lines) if "_open_ratified_persona_gates(" in ln and "def _open_ratified_persona_gates" not in ln]
    assert call_lines, "expected at least one call site"

    def _enclosing_def(idx: int) -> str:
        for j in range(idx, -1, -1):
            stripped = lines[j].lstrip()
            if stripped.startswith("def ") and not lines[j].startswith(" "):
                return stripped.split("(")[0][len("def "):]
        return "<module>"

    enclosing = {_enclosing_def(i) for i in call_lines}
    assert enclosing == {"_approve_level_1_decision"}, enclosing

    # and the section-less `ux_intent` gate only opens through the same function
    assert "ux_intent" not in inspect.getsource(_helpers._maybe_open_closing_gate)


# --- Criterion: ux_designer joins DOSSIER_PERSONAS but NOT ALLOWED_ORG_PERSONAS -------

def test_ux_designer_is_dossier_vocabulary_only():
    """Criterion 6 (spec Review Note 11): `ux_designer` is in `DOSSIER_PERSONAS` and not
    in `ALLOWED_ORG_PERSONAS`. ADR 0151 §2 (spec phase-d/30 VD3) widened the org-persona
    tuple to the four slots a dossier-less gate resolves through; `ux_designer` is not one."""
    assert "ux_designer" in _helpers.DOSSIER_PERSONAS
    assert "ux_designer" not in _helpers.ALLOWED_ORG_PERSONAS
    assert _helpers.ALLOWED_ORG_PERSONAS == ("sre_ops", "tech_lead", "product_manager", "architect")
    # `architect` is now both: a dossier persona and an org slot (ADR 0151 §2).
    assert "architect" in _helpers.DOSSIER_PERSONAS and "architect" in _helpers.ALLOWED_ORG_PERSONAS


# --- Criterion: auto delegation for a non-ratified persona enqueues no job ------------

def test_standing_auto_delegation_for_a_dropped_persona_enqueues_no_job(client):
    """Criterion 7: a standing ADR 0053 auto delegation for a persona the ratified set
    does NOT include enqueues no `auto-persona-decision` job."""
    api_client, db_path = client
    _seed(db_path)
    conn = db.get_connection(db_path)
    try:
        db.set_persona_delegation(
            conn, "dos-1", "qa_test_owner", enabled_by=SEED_USER_ID,
            enabled_at="2026-09-06T00:00:00+00:00", model_ref=None,
        )
    finally:
        conn.close()

    approval_id = _open_level_1(api_client)
    _approve(api_client, approval_id, ratified=["business_stakeholder"])  # qa_test_owner NOT ratified

    conn = db.get_connection(db_path)
    try:
        jobs = [j for j in db.list_jobs(conn, SEED_ORG_ID) if j["action"] == "auto-persona-decision"]
    finally:
        conn.close()
    assert jobs == []


# --- Criterion: a superseding level-1 withdraws dropped gates, keeps resolved ones ----

def test_superseding_level_1_withdraws_dropped_gates_and_keeps_resolved(client):
    """Criterion 8 (ADR 0100 §6): re-running level-1 with a narrower set marks a dropped
    persona's still-open gate `withdrawn` (never deleted) and leaves an already-resolved
    gate resolved. No downstream regeneration (Review Note 12)."""
    api_client, db_path = client
    _seed(db_path)

    first = _open_level_1(api_client)
    # (was the PM's `feature_spec` gate; ADR 0151 §1 / spec phase-d/30 VD5 — QA's
    # `test_coverage` is the dropped persona gate now)
    _approve(api_client, first, ratified=["business_stakeholder", "qa_test_owner"])

    # resolve the feature_scope (opening) gate so it is already resolved before supersede
    run_a, _ = _all_approvals_for_dossier(db_path)
    scope = next(a for a in run_a if a["type"] == "feature_scope")
    spec = next(a for a in run_a if a["type"] == "test_coverage")
    _approve(api_client, scope["id"])

    before = {a["id"]: a["status"] for a in _run_approvals(db_path)}
    assert before[scope["id"]] == "approved"
    assert before[spec["id"]] == "pending"

    # supersede: drop qa_test_owner
    second = _open_level_1(api_client)
    _approve(api_client, second, ratified=["business_stakeholder"])

    after = {a["id"]: a for a in _run_approvals(db_path)}
    assert after[scope["id"]]["status"] == "approved"  # resolved stays resolved
    assert after[spec["id"]]["status"] == "withdrawn"  # dropped, pending -> withdrawn
    assert after[spec["id"]]["reason"]
    assert spec["id"] in after  # never deleted

    conn = db.get_connection(db_path)
    try:
        dossier = db.get_dossier(conn, SEED_ORG_ID, "dos-1")
        rp = _helpers.dossier_required_personas(dossier)
    finally:
        conn.close()
    assert rp["ratified"] == ["business_stakeholder"]
    assert len(rp["history"]) == 1
