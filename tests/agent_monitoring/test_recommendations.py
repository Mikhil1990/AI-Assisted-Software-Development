"""phase-b/26 unit S4 — recommendations are a distinct record type (ADR 0037 / ADR 0062).

Anyone in the org may attach a recommendation to a pending decision; it persists in its
own `recommendations` table; it renders on the dossier separately from an approval; and
it can never satisfy a gate — a decision with only recommendations stays `pending`.

Like the sibling suites, these mint real PATs and go end to end through `get_identity`.
"""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from agent_monitoring import api, auth, db
from agent_monitoring.history import AgentRunRecord
from tests.agent_monitoring.conftest import session_headers


def _app(tmp_path: Path):
    db_path = tmp_path / "monitoring.db"
    return api.create_app(db_path=db_path), db_path


def _mint_pat(db_path: Path, org_id: str, user_id: str, role: str = "member") -> str:
    conn = db.get_connection(db_path)
    try:
        if db.get_org(conn, org_id) is None:
            db.create_org(conn, org_id, name=org_id)
        if db.get_user(conn, user_id) is None:
            db.create_user(
                conn, user_id, email=f"{user_id}@example.test", oidc_subject=None, display_name=user_id
            )
        db.add_org_member(conn, org_id, user_id, role=role)
        _plaintext, prefix, token_hash = auth.generate_api_token()
        db.create_api_token(
            conn, f"tok-{org_id}-{user_id}", user_id, org_id, "test", token_hash, prefix, None
        )
    finally:
        conn.close()
    return _plaintext


def _h(pat: str) -> dict:
    return {"Authorization": f"Bearer {pat}"}


def _seed_dossier_with_scope_gate(db_path: Path, org_id: str) -> tuple[str, str]:
    conn = db.get_connection(db_path)
    try:
        db.create_dossier(conn, "dos-1", org_id, "rc-1", pr_url=None)
        db.record_run_start(
            conn,
            AgentRunRecord(
                run_id="run-dos-1",
                tenant_id=org_id,
                repo="octo/demo",
                pr_number=1,
                action="open-dossier",
                deployment_model="A",
                status="running",
                started_at="2026-08-30T00:00:00+00:00",
            ),
        )
        db.set_dossier_primary_run_id(conn, org_id, "dos-1", "run-dos-1")
        gate = db.create_approval(
            conn, "run-dos-1", "feature_scope", None, persona="business_stakeholder"
        )
        return "dos-1", gate
    finally:
        conn.close()


def test_any_member_may_recommend_and_it_persists_as_its_own_record(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    member = _mint_pat(db_path, "org-s4", "member-u", role="member")
    _dossier_id, gate = _seed_dossier_with_scope_gate(db_path, "org-s4")

    # a plain member — not the assigned approver, not an admin — may recommend
    r = client.post(
        f"/api/approvals/{gate}/recommendations",
        json={"body": "  ship it behind a flag  "},
        headers=_h(member),
    )
    assert r.status_code == 200
    assert r.json()["author_user_id"] == "member-u"
    assert r.json()["body"] == "ship it behind a flag"  # stripped

    # it lives in `recommendations`, not `approvals`
    conn = db.get_connection(db_path)
    try:
        recs = db.list_recommendations(conn, gate)
        assert [x["body"] for x in recs] == ["ship it behind a flag"]
        assert db.get_approval(conn, "org-s4", gate)["type"] == "feature_scope"
    finally:
        conn.close()

    listed = client.get(f"/api/approvals/{gate}/recommendations", headers=_h(member)).json()
    assert len(listed) == 1 and listed[0]["author_user_id"] == "member-u"


def test_recommendation_rejects_empty_body_missing_approval_and_other_org(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    member = _mint_pat(db_path, "org-s4b", "member-u", role="member")
    outsider = _mint_pat(db_path, "org-other", "out-u", role="member")
    _dossier_id, gate = _seed_dossier_with_scope_gate(db_path, "org-s4b")

    assert client.post(
        f"/api/approvals/{gate}/recommendations", json={"body": "   "}, headers=_h(member)
    ).status_code == 422
    assert client.post(
        f"/api/approvals/nonexistent/recommendations", json={"body": "hi"}, headers=_h(member)
    ).status_code == 404
    # an approval that exists but not in the caller's org is a 404, not a leak
    assert client.post(
        f"/api/approvals/{gate}/recommendations", json={"body": "hi"}, headers=_h(outsider)
    ).status_code == 404


def test_recommendation_alone_never_satisfies_the_gate(tmp_path):
    """The done-condition: a recommendation is input, never a signature. The gate stays
    `pending` and the section stays un-ratified no matter how many are attached."""
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    member = _mint_pat(db_path, "org-s4c", "member-u", role="member")
    dossier_id, gate = _seed_dossier_with_scope_gate(db_path, "org-s4c")

    for msg in ("approve this", "yes from me too", "+1"):
        assert client.post(
            f"/api/approvals/{gate}/recommendations", json={"body": msg}, headers=_h(member)
        ).status_code == 200

    conn = db.get_connection(db_path)
    try:
        assert db.get_approval(conn, "org-s4c", gate)["status"] == "pending"
        sections = json.loads(db.get_dossier(conn, "org-s4c", dossier_id)["sections_json"])
        assert sections.get("01") != "ratified"
    finally:
        conn.close()

    got = client.get(f"/api/dossiers/{dossier_id}", headers=_h(member)).json()
    assert got["status"] == "open"
    # surfaced on the dossier, keyed by approval id, separate from `approvals`
    assert len(got["recommendations"][gate]) == 3
    assert all(a["status"] == "pending" for a in got["approvals"])


def test_cannot_recommend_on_a_resolved_decision(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint_pat(db_path, "org-s4d", "admin-u", role="admin")
    member = _mint_pat(db_path, "org-s4d", "member-u", role="member")
    _dossier_id, gate = _seed_dossier_with_scope_gate(db_path, "org-s4d")

    assert client.post(
        f"/api/approvals/{gate}/approve", headers=session_headers("org-s4d", "admin-u")
    ).status_code == 200  # a browser session — a decision refuses a PAT (ADR 0151 §4)
    r = client.post(
        f"/api/approvals/{gate}/recommendations", json={"body": "too late"}, headers=_h(member)
    )
    assert r.status_code == 409
