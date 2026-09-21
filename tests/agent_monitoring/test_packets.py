"""unit D10 (ADR 0099, spec phase-d/19 `tasks/01`+`tasks/02`) — the packets table,
write-once `repo_handoff`, version increments, and enum round-trips across both
backends. The Alembic upgrade/downgrade/upgrade round trip and the `dossier_handoffs`
grep are verified manually (see the implementation log); these tests cover the
Evaluation Criteria that explicitly ask for "a test"."""
import os
from pathlib import Path

import pytest

from agent_monitoring import db

from .conftest import SEED_USER_ID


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


def test_repo_handoff_write_once_raises(conn):
    dossier_id = _dossier(conn)
    db.create_packet(
        conn, "local", type="repo_handoff", producer="agent", subject_type="dossier",
        subject_id=dossier_id, repo_connection_ids=["conn-1"], payload_json={"slice": {}},
        status="signed",
    )
    with pytest.raises(ValueError):
        db.create_packet(
            conn, "local", type="repo_handoff", producer="agent", subject_type="dossier",
            subject_id=dossier_id, repo_connection_ids=["conn-1"], payload_json={"slice": {}},
            status="signed",
        )


def test_feature_spec_versions_increment(conn):
    dossier_id = _dossier(conn)
    p1 = db.create_packet(
        conn, "local", type="feature_spec", producer="agent", subject_type="dossier",
        subject_id=dossier_id, payload_json={"summary": "v1"},
    )
    p2 = db.create_packet(
        conn, "local", type="feature_spec", producer="agent", subject_type="dossier",
        subject_id=dossier_id, payload_json={"summary": "v2"},
    )
    assert p1["version"] == 1
    assert p2["version"] == 2
    assert p1["id"] != p2["id"]


@pytest.mark.parametrize("status", ["draft", "signed", "superseded", "withdrawn"])
def test_status_values_round_trip_sqlite(conn, status):
    dossier_id = _dossier(conn)
    packet = db.create_packet(
        conn, "local", type="feature_spec", producer="agent", subject_type="dossier",
        subject_id=dossier_id, payload_json={"summary": "x"}, status=status,
    )
    fetched = db.get_packet(conn, "local", packet["id"])
    assert fetched["status"] == status


@pytest.mark.parametrize("producer", ["agent", "customer_upload", "absent"])
def test_producer_values_round_trip_sqlite(conn, producer):
    dossier_id = _dossier(conn)
    packet = db.create_packet(
        conn, "local", type="feature_intent", producer=producer, subject_type="dossier",
        subject_id=dossier_id, payload_json={"summary": "x"},
    )
    fetched = db.get_packet(conn, "local", packet["id"])
    assert fetched["producer"] == producer


@pytest.mark.parametrize("status", ["draft", "signed", "superseded", "withdrawn"])
@pytest.mark.parametrize("producer", ["agent", "customer_upload", "absent"])
def test_status_and_producer_round_trip_postgres(status, producer):
    """The postgres twin is never exercised against a live database in this suite
    (no PG in CI) — skipped without one, per the spec's Evaluation Criteria."""
    if not (os.environ.get("DATABASE_URL") or os.environ.get("SUPABASE_DB_URL")):
        pytest.skip("no live Postgres configured (DATABASE_URL/SUPABASE_DB_URL unset)")
    from agent_monitoring import db_postgres

    conn = db_postgres.get_connection()
    try:
        packet = db_postgres.create_packet(
            conn, "local", type="feature_intent", producer=producer, subject_type="dossier",
            subject_id="dos-pg", payload_json={"summary": "x"}, status=status,
        )
        fetched = db_postgres.get_packet(conn, "local", packet["id"])
        assert fetched["status"] == status
        assert fetched["producer"] == producer
    finally:
        conn.close()


def test_level_1_approve_cuts_repo_handoff_packet_and_route_shape_unchanged(client):
    """The route contract of GET /api/dossiers/{id}/handoffs/{connection_id} stays
    byte-identical: same JSON keys as D8's `dossier_handoffs` shape, including
    `section_05_version` — the version-stamp field name the SPA reads."""
    api_client, db_path = client
    conn = db.get_connection(db_path)
    try:
        profile = db.get_or_create_org_product_profile(conn, "local", name="P", ontology_version=1)
        db.upsert_product_block(
            conn, "local", profile["id"], block_key="b1", name="B1", purpose="p", kind="service",
        )
        db.create_repo_connection(
            conn, "conn-1", "local", "github", "https://example.test/r.git", "main", "ephemeral", None
        )
        db.upsert_block_realization(
            conn, "local", profile["id"], repo_connection_id="conn-1", block_key="b1",
            path="src/", source="test",
        )
        db.create_dossier(conn, "dos-1", "local", profile["id"], None)
        db.set_dossier_primary_run_id(conn, "local", "dos-1", "run-open")  # step zero landed
        db.set_org_role(conn, "local", SEED_USER_ID, "admin")
    finally:
        conn.close()

    resp = api_client.post(
        "/api/dossiers/dos-1/level-1",
        json={"feature_description": "b1 change"},
    )
    assert resp.status_code == 201, resp.text
    approval_id = resp.json()["id"]

    resp = api_client.post(f"/api/approvals/{approval_id}/approve")
    assert resp.status_code == 200, resp.text

    resp = api_client.get("/api/dossiers/dos-1/handoffs/conn-1")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body.keys()) == {
        "id", "tenant_id", "dossier_id", "repo_connection_id", "document_json",
        "section_05_version", "created_at", "document",
    }
    assert body["repo_connection_id"] == "conn-1"
    assert body["section_05_version"] == 0

    # A re-opened gate never regenerates the stored hand-off (write-once survives the fold).
    resp = api_client.post(
        "/api/dossiers/dos-1/level-1",
        json={"feature_description": "b1 change again"},
    )
    assert resp.status_code == 201, resp.text
    approval_id_2 = resp.json()["id"]
    resp = api_client.post(f"/api/approvals/{approval_id_2}/approve")
    assert resp.status_code == 200, resp.text

    conn = db.get_connection(db_path)
    try:
        packets = db.list_packets(
            conn, "local", subject_type="dossier", subject_id="dos-1", type="repo_handoff"
        )
    finally:
        conn.close()
    assert len(packets) == 1
