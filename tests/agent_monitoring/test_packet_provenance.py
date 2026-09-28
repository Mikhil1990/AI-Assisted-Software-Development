"""unit D10 (ADR 0099 §4, spec phase-d/19 `tasks/03`) — the `agent｜customer_upload｜absent`
provenance triple, the declare-absent route, and `GET /api/dossiers/{id}/required-packets`.

Review Note 1: a `NULL` producer is **not** `absent`. `absent` is a first-class value
reachable through a route a human calls, and "no row" is a fourth, distinct outcome.
"""
from pathlib import Path

import pytest

from agent_monitoring import db
from agent_monitoring.history import AgentRunRecord

from .conftest import SEED_EMAIL, SEED_USER_ID


@pytest.fixture
def conn(tmp_path: Path):
    connection = db.get_connection(tmp_path / "test.db")
    yield connection
    connection.close()


def _dossier(conn, org_id="local", dossier_id="dos-1"):
    if db.get_org(conn, org_id) is None:
        db.create_org(conn, org_id, name=org_id)
    profile = db.get_or_create_org_product_profile(conn, org_id, name="P", ontology_version=1)
    db.create_dossier(conn, dossier_id, org_id, profile["id"], None)
    return dossier_id


# --- Step 1 / Criterion 1: the three values are distinguishable; "no row" is a fourth ---


def test_three_producer_values_are_distinguishable_and_no_row_is_a_fourth_outcome(conn):
    dossier_id = _dossier(conn)
    db.create_packet(
        conn, "local", type="feature_intent", producer="agent", produced_by="feature_planning",
        subject_type="dossier", subject_id=dossier_id, payload_json={"summary": "x"},
    )
    db.create_packet(
        conn, "local", type="feature_spec", producer="customer_upload", produced_by="u-1",
        subject_type="dossier", subject_id=dossier_id, payload_json={"summary": "x"},
    )
    db.create_packet(
        conn, "local", type="ux_intent", producer="absent", produced_by=None,
        subject_type="dossier", subject_id=dossier_id, payload_json={"reason": "no designer on this team"},
    )

    rows = db.list_packets(conn, "local", subject_type="dossier", subject_id=dossier_id)
    by_type = {r["type"]: r for r in rows}
    assert by_type["feature_intent"]["producer"] == "agent"
    assert by_type["feature_spec"]["producer"] == "customer_upload"
    assert by_type["ux_intent"]["producer"] == "absent"
    assert by_type["ux_intent"]["produced_by"] is None
    assert len({r["producer"] for r in rows}) == 3

    # "no row" — a required type nobody produced or declared — is a FOURTH, distinct
    # outcome from producer='absent': an empty list, not an absent packet.
    assert db.list_packets(conn, "local", subject_type="dossier", subject_id=dossier_id, type="test_plan") == []


def test_create_packet_rejects_an_unknown_producer(conn):
    dossier_id = _dossier(conn)
    with pytest.raises(ValueError):
        db.create_packet(
            conn, "local", type="feature_intent", producer="NULL", subject_type="dossier",
            subject_id=dossier_id, payload_json={},
        )


# --- Step 2 / Criterion 2: the declare-absent route + its mandatory reason ---


def _as_admin(db_path):
    """ADR 0151 §1/§2: marking `ux_intent` absent is the UX Designer's step; there is no
    org-level UX slot, so outside a dossier assignment the org admin does it."""
    conn = db.get_connection(db_path)
    try:
        db.set_org_role(conn, "local", SEED_USER_ID, "admin")
    finally:
        conn.close()


@pytest.mark.parametrize("reason", ["", "   ", "\t\n"])
def test_declare_absent_blank_reason_is_400(client, reason):
    api_client, _ = client
    resp = api_client.post(
        "/api/packets/absent",
        json={"type": "ux_intent", "subject_id": "dos-1", "reason": reason},
    )
    assert resp.status_code == 400


def test_declare_absent_with_reason_creates_a_signed_absent_packet(client):
    api_client, db_path = client
    _as_admin(db_path)
    resp = api_client.post(
        "/api/packets/absent",
        json={"type": "ux_intent", "subject_id": "dos-1", "reason": "no UX designer on this team"},
    )
    assert resp.status_code == 201, resp.text
    packet = resp.json()
    assert packet["producer"] == "absent"
    assert packet["produced_by"] is None
    assert packet["payload_json"] == {"reason": "no UX designer on this team"}
    assert packet["status"] == "signed"
    assert packet["signed_by"] == SEED_EMAIL


def test_declare_absent_unregistered_type_is_400_naming_the_six(client):
    api_client, _ = client
    resp = api_client.post(
        "/api/packets/absent",
        json={"type": "security", "subject_id": "dos-1", "reason": "n/a"},
    )
    assert resp.status_code == 400
    for t in ("feature_intent", "feature_spec", "ux_intent", "test_plan", "repo_handoff", "deployment_view"):
        assert t in resp.json()["detail"]


# --- Step 3 / Criterion 3: a declared-absent packet fails no run ---


def test_declaring_a_packet_absent_does_not_fail_the_run(client):
    api_client, db_path = client
    conn = db.get_connection(db_path)
    try:
        db.record_run_start(
            conn,
            AgentRunRecord(
                run_id="run-1", tenant_id="local", repo="octo/demo", pr_number=1,
                action="build", deployment_model="A", status="running",
                started_at="2026-09-06T00:00:00+00:00",
            ),
        )
        profile = db.get_or_create_org_product_profile(conn, "local", name="P", ontology_version=1)
        db.create_dossier(conn, "dos-1", "local", profile["id"], None)
        db.set_dossier_primary_run_id(conn, "local", "dos-1", "run-1")
        status_before = db.get_run(conn, "local", "run-1")["status"]
    finally:
        conn.close()

    _as_admin(db_path)
    resp = api_client.post(
        "/api/packets/absent",
        json={"type": "ux_intent", "subject_id": "dos-1", "reason": "declined"},
    )
    assert resp.status_code == 201, resp.text

    conn = db.get_connection(db_path)
    try:
        status_after = db.get_run(conn, "local", "run-1")["status"]
    finally:
        conn.close()

    # before -> after: unchanged. Declaring absent is a resolution, not a failure.
    assert status_before == "running"
    assert status_after == "running"


# --- Step 4 / Criterion 4: GET /api/dossiers/{id}/required-packets ---
# unit D13 (ADR 0103 §1, spec phase-d/22 `tasks/01`): the route now returns the
# **ratified** set, not the full six, and `required_set_state` distinguishes the three
# cases (Review Note 3).


def _seed_dossier(db_path, *, ratified=None):
    from agent_monitoring.api import _helpers

    conn = db.get_connection(db_path)
    try:
        profile = db.get_or_create_org_product_profile(conn, "local", name="P", ontology_version=1)
        db.create_dossier(conn, "dos-1", "local", profile["id"], None)
        if ratified is not None:
            _helpers.merge_dossier_meta(
                conn, "local", "dos-1",
                {"required_personas": {"ratified": list(ratified), "ratified_at": "2026-09-06T00:00:00+00:00"}},
            )
    finally:
        conn.close()


def test_required_packets_lists_one_entry_per_ratified_type_and_three_states_differ(client):
    """Review Note 3 — no ratified set / empty ratified set / a set are three distinct
    answers. Only the ratified types get an entry, each with its shape and owing persona."""
    api_client, db_path = client

    _seed_dossier(db_path)  # no ratified set — level 1 not approved
    body = api_client.get("/api/dossiers/dos-1/required-packets").json()
    assert body["required_set_state"] == "no_ratified_set"
    assert body["required_types"] == [] and body["entries"] == []

    from agent_monitoring.api import _helpers

    def _set_ratified(value):
        conn = db.get_connection(db_path)
        try:
            _helpers.merge_dossier_meta(
                conn, "local", "dos-1",
                {"required_personas": {"ratified": value, "ratified_at": "2026-09-06T00:00:00+00:00"}},
            )
        finally:
            conn.close()

    _set_ratified([])  # empty — level 1 approved, nobody required
    body = api_client.get("/api/dossiers/dos-1/required-packets").json()
    assert body["required_set_state"] == "empty_ratified_set"
    assert body["required_types"] == [] and body["entries"] == []

    _set_ratified(["ux_designer", "qa_test_owner"])
    body = api_client.get("/api/dossiers/dos-1/required-packets").json()
    assert body["required_set_state"] == "ratified"
    # ADR 0225: the UX Designer contributes through the `ux_intent` sign-off step, not a packet.
    assert body["required_types"] == ["test_plan"]
    assert len(body["entries"]) == 1
    for entry in body["entries"]:
        assert entry["shape"]["required_fields"], entry
        assert entry["owing_persona"]
        assert entry["packet"] is None


def test_required_packets_carries_the_current_packet_once_one_exists(client):
    api_client, db_path = client
    _seed_dossier(db_path, ratified=["qa_test_owner"])
    conn = db.get_connection(db_path)
    try:
        db.create_packet(
            conn, "local", type="test_plan", producer="absent", produced_by=None,
            subject_type="dossier", subject_id="dos-1", payload_json={"reason": "declined"},
        )
    finally:
        conn.close()
    resp = api_client.get("/api/dossiers/dos-1/required-packets")
    plan = next(e for e in resp.json()["entries"] if e["type"] == "test_plan")
    assert plan["packet"]["producer"] == "absent"


def test_required_packets_unknown_dossier_is_404(client):
    api_client, _ = client
    assert api_client.get("/api/dossiers/nope/required-packets").status_code == 404
