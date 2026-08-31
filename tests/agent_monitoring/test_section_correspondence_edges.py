"""Unit D2 (spec phase-d/11) — the stored section↔artifact correspondence edge.

The Evaluation Criteria the task file names for the ingest + read surface:
replace-not-merge, the digest no-op leaves edges untouched, both read directions come
from the stored table, and an unknown `source` is rejected 422.
"""

from pathlib import Path

import pytest

from agent_monitoring import db
from agent_monitoring.baseline_sections import section_content_hash
from tests.agent_monitoring.conftest import override_identity_bearer

_RC = "rc-corr"


@pytest.fixture(autouse=True)
def _bearer_identity(client):
    # This suite ingests with `input_digest`/`correspondence` and asserts they are
    # honored — a cookie-authenticated call (unit D5, ADR 0076 §1) now ignores both, so
    # these tests must run as the PAT/bearer identity a real derivation report uses.
    tc, _ = client
    override_identity_bearer(tc.app)


def _seed_connection(db_path: Path) -> None:
    conn = db.get_connection(db_path)
    try:
        db.create_repo_connection(
            conn, _RC, "local", "github", "https://example.test/x.git", "main", "ephemeral", None
        )
    finally:
        conn.close()


def _ingest(tc, *, text, digest, correspondence):
    return tc.post(
        "/api/baseline/sections",
        json={
            "repo_connection_id": _RC,
            "arc42_section": "03",
            "text": text,
            "input_digest": digest,
            "correspondence": correspondence,
        },
    )


def test_ingest_stores_edges_and_replaces_not_merges(client):
    tc, db_path = client
    _seed_connection(db_path)

    r = _ingest(
        tc,
        text="draft one",
        digest="sha256:d1",
        correspondence=[
            {"artifact_path": "a.py", "source": "structural"},
            {"artifact_path": "b.py", "source": "llm"},
        ],
    )
    assert r.status_code == 201

    conn = db.get_connection(db_path)
    try:
        rows = db.get_section_artifacts(conn, "local", _RC, "03")
    finally:
        conn.close()
    assert {(x["artifact_path"], x["source"]) for x in rows} == {
        ("a.py", "structural"),
        ("b.py", "llm"),
    }

    # digest no-op → edges untouched even though the body drops b.py
    r2 = _ingest(tc, text="draft one", digest="sha256:d1", correspondence=[
        {"artifact_path": "a.py", "source": "structural"},
    ])
    assert r2.status_code == 201
    conn = db.get_connection(db_path)
    try:
        rows = db.get_section_artifacts(conn, "local", _RC, "03")
    finally:
        conn.close()
    assert len(rows) == 2  # unchanged

    # changed digest → wholesale replace (b.py gone, c.py in)
    r3 = _ingest(tc, text="draft two", digest="sha256:d2", correspondence=[
        {"artifact_path": "a.py", "source": "structural"},
        {"artifact_path": "c.py", "source": "structural"},
    ])
    assert r3.status_code == 201
    conn = db.get_connection(db_path)
    try:
        rows = db.get_section_artifacts(conn, "local", _RC, "03")
    finally:
        conn.close()
    assert {x["artifact_path"] for x in rows} == {"a.py", "c.py"}


def test_unknown_source_is_rejected(client):
    tc, db_path = client
    _seed_connection(db_path)
    r = _ingest(tc, text="x", digest="sha256:e1", correspondence=[
        {"artifact_path": "x.py", "source": "guess"},
    ])
    assert r.status_code == 422


def test_read_endpoints_both_directions_from_the_stored_edge(client):
    tc, db_path = client
    _seed_connection(db_path)
    _ingest(tc, text="d", digest="sha256:f1", correspondence=[
        {"artifact_path": "a.py", "source": "structural"},
        {"artifact_path": "b.py", "source": "llm"},
    ])

    fwd = tc.get(f"/api/orgs/local/repos/{_RC}/baseline/03/artifacts")
    assert fwd.status_code == 200
    # ordered by (source, artifact_path) — 'llm' sorts before 'structural'
    assert fwd.json() == [
        {"artifact_path": "b.py", "source": "llm"},
        {"artifact_path": "a.py", "source": "structural"},
    ]

    rev = tc.get(f"/api/orgs/local/repos/{_RC}/correspondence", params={"artifact_path": "a.py"})
    assert rev.status_code == 200
    assert {"arc42_section": "03", "source": "structural"} in rev.json()

    # unknown path → 200 []
    empty = tc.get(f"/api/orgs/local/repos/{_RC}/correspondence", params={"artifact_path": "nope.py"})
    assert empty.status_code == 200 and empty.json() == []

    # missing param → 422
    assert tc.get(f"/api/orgs/local/repos/{_RC}/correspondence").status_code == 422

    # a section with no baseline row → 404
    assert tc.get(f"/api/orgs/local/repos/{_RC}/baseline/11/artifacts").status_code == 404
