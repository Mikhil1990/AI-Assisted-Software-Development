"""unit D10 (ADR 0099 §3, spec phase-d/19 `tasks/02`) — the six-type registry and the
hosted packet routes: `GET /api/packet-types`, `POST /api/packets`, `GET /api/packets`,
`GET /api/packets/{id}`, `POST /api/packets/{id}/sign`."""
from agent_monitoring import db


SIX_TYPES = {
    "feature_intent", "feature_spec", "ux_intent", "test_plan", "repo_handoff",
    "deployment_view",
}


def test_packet_types_are_exactly_six(client):
    api_client, _ = client
    resp = api_client.get("/api/packet-types")
    assert resp.status_code == 200
    types = {t["type"] for t in resp.json()}
    assert types == SIX_TYPES


def test_create_packet_unregistered_type_is_400_naming_legal_values(client):
    api_client, _ = client
    resp = api_client.post(
        "/api/packets",
        json={
            "type": "security", "producer": "agent", "subject_id": "dos-1",
            "payload_json": {},
        },
    )
    assert resp.status_code == 400
    detail = resp.json()["detail"]
    for t in SIX_TYPES:
        assert t in detail


def test_create_and_sign_packet_round_trip(client):
    api_client, db_path = client
    resp = api_client.post(
        "/api/packets",
        json={
            "type": "feature_spec", "producer": "agent", "subject_id": "dos-1",
            "payload_json": {"summary": "s", "acceptance_criteria": "a"},
        },
    )
    assert resp.status_code == 201, resp.text
    packet = resp.json()
    assert packet["status"] == "draft"
    assert packet["signed_by"] is None

    # ADR 0151 §1: `feature_spec` is agent-produced, so signing it is the Tech Lead's; with
    # no dossier behind `dos-1`, the org `tech_lead` slot holder signs.
    conn = db.get_connection(db_path)
    try:
        db.set_org_persona(conn, "local", "tech_lead", "test-user", assigned_by="admin")
    finally:
        conn.close()
    resp = api_client.post(f"/api/packets/{packet['id']}/sign", json={})
    assert resp.status_code == 200, resp.text
    signed = resp.json()
    assert signed["status"] == "signed"
    assert signed["signed_by"] == "test-user@example.test"
    assert signed["signed_at"] is not None


def test_get_packet_from_another_org_is_404(client):
    api_client, db_path = client
    conn = db.get_connection(db_path)
    try:
        db.create_org(conn, "other-org", name="Other")
        other = db.create_packet(
            conn, "other-org", type="feature_spec", producer="agent",
            subject_type="dossier", subject_id="dos-x", payload_json={"summary": "x"},
        )
    finally:
        conn.close()

    resp = api_client.get(f"/api/packets/{other['id']}")
    assert resp.status_code == 404


def test_list_packets_filters_by_subject_and_type(client):
    api_client, _ = client
    api_client.post(
        "/api/packets",
        json={
            "type": "feature_spec", "producer": "agent", "subject_id": "dos-1",
            "payload_json": {"summary": "s", "acceptance_criteria": "a"},
        },
    )
    api_client.post(
        "/api/packets",
        json={
            "type": "feature_intent", "producer": "agent", "subject_id": "dos-1",
            "payload_json": {"summary": "s"},
        },
    )
    resp = api_client.get("/api/packets?subject_type=dossier&subject_id=dos-1&type=feature_spec")
    assert resp.status_code == 200
    rows = resp.json()
    assert len(rows) == 1
    assert rows[0]["type"] == "feature_spec"


def test_sign_packet_no_code_path_sets_signed_by_from_agent_key():
    """No caller of `sign_packet` outside the route (Evaluation Criterion)."""
    import subprocess

    out = subprocess.run(
        ["grep", "-rn", "sign_packet(", "agent_monitoring/", "--include=*.py"],
        cwd=".", capture_output=True, text=True,
    ).stdout
    call_sites = [
        line for line in out.splitlines()
        if "def sign_packet" not in line and "api_sign_packet" not in line
    ]
    # Only the two backend definitions and the db.py re-exports should remain —
    # no caller anywhere else invokes it directly.
    non_def_calls = [
        line for line in call_sites
        if "db.sign_packet" in line or line.strip().startswith("sign_packet(")
    ]
    # Both call sites are human-ratification paths: `api_sign_packet` (the sign route)
    # and `_approve_feature_spec_build_approval` (unit D11 / ADR 0101 — a PM approving the
    # `feature_spec_build` gate signs the `feature_spec` packet, mirroring
    # `_approve_level_1_decision`'s `repo_handoff` cut). No agent/service path signs.
    assert all(
        ("_app.py" in line) or ("_helpers.py" in line) for line in non_def_calls
    ), non_def_calls
