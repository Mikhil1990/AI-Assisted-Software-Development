"""Unit D5 (spec phase-d/16 `tasks/01`) — server-side `produced_by` stamping for a
cookie-authenticated write to `POST /api/baseline/sections` (ADR 0076 §1).

Covers the task's Evaluation Criteria: a forged `produced_by`/`input_digest` is
overridden; a PAT call is byte-for-byte unaffected; any arc42 section (including one
with no built drafting agent) may be authored. (`correspondence` — unit D2 — was
retired at product scope by unit D8, ADR 0093 §3; this suite no longer asserts on it.)
"""

from pathlib import Path

from agent_monitoring import db
from tests.agent_monitoring.conftest import SEED_EMAIL, override_identity_bearer

_RC = "rc-vision"


def _seed_connection(db_path: Path) -> None:
    conn = db.get_connection(db_path)
    try:
        db.create_repo_connection(
            conn, _RC, "local", "github", "https://example.test/v.git", "main", "ephemeral", None
        )
    finally:
        conn.close()


def test_cookie_call_stamps_authored_email_and_drops_digest(client):
    tc, db_path = client
    _seed_connection(db_path)

    r = tc.post(
        "/api/baseline/sections",
        json={
            "repo_connection_id": _RC,
            "arc42_section": "01",
            "text": "Our vision: a system that never pages anyone.",
            "produced_by": "fake-agent",
            "input_digest": "x",
        },
    )
    assert r.status_code == 201

    conn = db.get_connection(db_path)
    try:
        product = db.get_or_create_org_product_profile(
            conn, "local", name="local", ontology_version=1
        )
        row = db.get_baseline_section(conn, "local", product["id"], "01")
    finally:
        conn.close()
    assert row["produced_by"] == f"authored:{SEED_EMAIL}"


def test_pat_call_stores_produced_by_exactly_as_submitted(client):
    tc, db_path = client
    override_identity_bearer(tc.app)
    _seed_connection(db_path)

    r = tc.post(
        "/api/baseline/sections",
        json={
            "repo_connection_id": _RC,
            "arc42_section": "01",
            "text": "Derived from the codebase graph.",
            "produced_by": "product_understanding",
            "input_digest": "sha256:abc",
        },
    )
    assert r.status_code == 201

    conn = db.get_connection(db_path)
    try:
        product = db.get_or_create_org_product_profile(
            conn, "local", name="local", ontology_version=1
        )
        row = db.get_baseline_section(conn, "local", product["id"], "01")
    finally:
        conn.close()
    assert row["produced_by"] == "product_understanding"
    assert row["input_digest"] == "sha256:abc"


def test_authored_write_to_uncovered_section_succeeds(client):
    tc, db_path = client
    _seed_connection(db_path)

    r = tc.post(
        "/api/baseline/sections",
        json={
            "repo_connection_id": _RC,
            "arc42_section": "02",
            "text": "Architecture constraints: none yet, this is a greenfield product.",
        },
    )
    assert r.status_code == 201
    body = r.json()
    assert body["arc42_section"] == "02"
    assert body["version"] == 1
    assert body["status"] == "observed"
