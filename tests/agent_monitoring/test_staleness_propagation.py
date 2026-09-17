"""Unit D3 (spec phase-d/12) — a ratification goes stale when its section moves.

Covers the spec's Success Criteria: snapshot-on-ratify, flag + one fresh gate on a real
version bump, no fire on a no-op, idempotent recompute, multi-persona, the delta, the
`?stale=` filter, and that nothing auto-clears a stale row.
"""

import json

import pytest

from agent_monitoring import db
from tests.agent_monitoring.conftest import SEED_USER_ID, override_identity, override_identity_bearer

_RC = "rc-stale"


@pytest.fixture(autouse=True)
def _bearer_identity(client):
    # This suite ingests through `input_digest`-driven no-op/version-bump control — a
    # cookie-authenticated call (unit D5, ADR 0076 §1) now ignores `input_digest`
    # entirely, so these tests must run as the PAT/bearer identity a real
    # `report-baseline` call would use.
    tc, db_path = client
    override_identity_bearer(tc.app)
    # ADR 0151 §1/§2: a product-scoped §11 ratification is the Tech Lead's — the org
    # `tech_lead` slot holder resolves it (was: any org member).
    conn = db.get_connection(db_path)
    try:
        db.set_org_persona(conn, "local", "tech_lead", SEED_USER_ID, assigned_by="admin")
    finally:
        conn.close()


def _approve_in_app(tc, approval_id):
    """ADR 0151 §4: a decision needs a browser session — a PAT is refused — so the
    approve runs as the cookie identity, then the suite goes back to ingesting as bearer."""
    override_identity(tc.app)
    try:
        return tc.post(f"/api/approvals/{approval_id}/approve")
    finally:
        override_identity_bearer(tc.app)


def _seed_connection(db_path):
    conn = db.get_connection(db_path)
    try:
        db.create_repo_connection(
            conn, _RC, "local", "github", "https://example.test/s.git", "main", "ephemeral", None
        )
    finally:
        conn.close()


def _ingest(tc, *, text, digest):
    return tc.post(
        "/api/baseline/sections",
        json={"repo_connection_id": _RC, "arc42_section": "11", "text": text, "input_digest": digest},
    )


def _section_id(db_path):
    conn = db.get_connection(db_path)
    try:
        product = db.get_or_create_org_product_profile(
            conn, "local", name="local", ontology_version=1
        )
        return db.get_baseline_section(conn, "local", product["id"], "11")["id"]
    finally:
        conn.close()


def _open_and_approve(tc, db_path, *, persona, assigned_to, target_version):
    conn = db.get_connection(db_path)
    try:
        appr_id = db.create_section_ratification_approval(
            conn, "local", baseline_section_id=_section_id(db_path), arc42_section="11",
            target_version=target_version, persona=persona, assigned_to=assigned_to,
        )
    finally:
        conn.close()
    r = _approve_in_app(tc, appr_id)
    assert r.status_code == 200, r.text
    return appr_id


def _approvals(db_path, **kw):
    conn = db.get_connection(db_path)
    try:
        return db.list_approvals(conn, "local", **kw)
    finally:
        conn.close()


def test_snapshot_flag_and_fresh_gate(client):
    tc, db_path = client
    _seed_connection(db_path)
    _ingest(tc, text="risk section v1 body", digest="sha256:v1")
    orig = _open_and_approve(tc, db_path, persona="architect", assigned_to="test-user", target_version=1)

    # snapshot written
    conn = db.get_connection(db_path)
    try:
        row = db.get_approval(conn, "local", orig)
    finally:
        conn.close()
    assert row["section_text_snapshot"] == "risk section v1 body\n" or row["section_text_snapshot"].startswith("risk section v1 body")
    assert row["section_snapshot_version"] == 1
    assert row["stale"] == 0

    # a text-changing re-derivation → v2
    _ingest(tc, text="risk section v2 body — now with a new risk", digest="sha256:v2")

    conn = db.get_connection(db_path)
    try:
        row = db.get_approval(conn, "local", orig)
        fresh = [
            a for a in db.list_approvals(conn, "local", status="pending")
            if a["type"] == "section_ratification"
        ]
    finally:
        conn.close()
    assert row["stale"] == 1 and row["stale_against_version"] == 2
    assert len(fresh) == 1
    payload = json.loads(fresh[0]["patch_data"])
    assert payload["target_version"] == 2 and payload["supersedes"] == orig
    assert fresh[0]["persona"] == "architect" and fresh[0]["assigned_to"] == "test-user"


def test_no_fire_on_noop_and_idempotent(client):
    tc, db_path = client
    _seed_connection(db_path)
    _ingest(tc, text="body one", digest="sha256:a")
    _open_and_approve(tc, db_path, persona="architect", assigned_to="u", target_version=1)

    # identical re-ingest → no version bump, no stale, no gate
    _ingest(tc, text="body one", digest="sha256:a")
    assert [a for a in _approvals(db_path, status="pending") if a["type"] == "section_ratification"] == []
    assert _approvals(db_path, stale=True) == []

    # bump to v2 twice → exactly one fresh gate
    _ingest(tc, text="body two", digest="sha256:b")
    _ingest(tc, text="body two", digest="sha256:b")
    fresh = [a for a in _approvals(db_path, status="pending") if a["type"] == "section_ratification"]
    assert len(fresh) == 1


def test_multi_persona(client):
    tc, db_path = client
    _seed_connection(db_path)
    _ingest(tc, text="shared body", digest="sha256:x1")
    a1 = _open_and_approve(tc, db_path, persona="architect", assigned_to="u1", target_version=1)
    a2 = _open_and_approve(tc, db_path, persona="security", assigned_to="u2", target_version=1)

    _ingest(tc, text="shared body changed", digest="sha256:x2")
    stale = {a["id"] for a in _approvals(db_path, stale=True)}
    assert stale == {a1, a2}
    fresh = [a for a in _approvals(db_path, status="pending") if a["type"] == "section_ratification"]
    assert {a["persona"] for a in fresh} == {"architect", "security"}
    assert len(fresh) == 2


def test_delta_and_stale_filter_and_no_autoclear(client):
    tc, db_path = client
    _seed_connection(db_path)
    _ingest(tc, text="alpha\nbeta\n", digest="sha256:d1")
    orig = _open_and_approve(tc, db_path, persona="architect", assigned_to="test-user", target_version=1)
    _ingest(tc, text="alpha\nGAMMA\n", digest="sha256:d2")

    fresh = [a for a in _approvals(db_path, status="pending") if a["type"] == "section_ratification"][0]
    d = tc.get(f"/api/approvals/{fresh['id']}/delta")
    assert d.status_code == 200
    body = d.json()
    assert body["signed_version"] == 1 and body["current_version"] == 2
    assert "GAMMA" in body["prose_diff"] and body["prose_diff"].strip()
    assert isinstance(body["current_artifacts"], list)

    # ?stale filter
    got = tc.get("/api/approvals", params={"assigned_to": "me", "stale": "true"}).json()
    assert orig in {a["id"] for a in got}
    not_stale = tc.get("/api/approvals", params={"assigned_to": "me", "stale": "false"}).json()
    assert orig not in {a["id"] for a in not_stale}

    # re-ratify the fresh gate at v2 → new snapshot; the old stale row is untouched
    assert _approve_in_app(tc, fresh["id"]).status_code == 200
    conn = db.get_connection(db_path)
    try:
        old = db.get_approval(conn, "local", orig)
        new = db.get_approval(conn, "local", fresh["id"])
    finally:
        conn.close()
    assert old["stale"] == 1 and old["section_snapshot_version"] == 1  # unchanged
    assert new["section_snapshot_version"] == 2


def test_delta_404_for_non_ratification(client):
    tc, db_path = client
    _seed_connection(db_path)
    assert tc.get("/api/approvals/nope/delta").status_code == 404
