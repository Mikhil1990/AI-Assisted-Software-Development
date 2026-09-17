"""phase-b/27 unit S5 — queue aging + urgency raised by another stakeholder (ADR 0035 amendment).

`GET /api/approvals` carries a derived `age_days`; a stakeholder *other than* the item's
assignee may mark a pending decision urgent, but only with a written reason. There is no
self-declared priority field. Deterministic — no LLM in this path (ADR 0006).

Mints real PATs and goes end to end through `get_identity`, like the sibling suites.
"""

from datetime import datetime, timedelta, timezone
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


def _seed_gate(db_path: Path, org_id: str, *, assigned_to: str | None = None) -> str:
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
            conn, "run-dos-1", "feature_scope", None,
            persona="business_stakeholder", assigned_to=assigned_to,
        )
        return gate
    finally:
        conn.close()


def test_non_assignee_raises_urgency_with_a_reason(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    member = _mint_pat(db_path, "org-s5", "member-u", role="member")
    gate = _seed_gate(db_path, "org-s5", assigned_to="someone-else")

    r = client.post(
        f"/api/approvals/{gate}/urgency",
        json={"reason": "  blocking the release  "},
        headers=_h(member),
    )
    assert r.status_code == 200
    assert r.json()["urgency_raised_by"] == "member-u"
    assert r.json()["urgency_reason"] == "blocking the release"  # stripped

    conn = db.get_connection(db_path)
    try:
        row = db.get_approval(conn, "org-s5", gate)
        assert row["urgency_reason"] == "blocking the release"
        assert row["urgency_raised_by"] == "member-u"
        assert row["urgency_raised_at"] is not None
        assert row["status"] == "pending"  # urgency does not resolve anything
    finally:
        conn.close()


def test_urgency_requires_a_non_empty_reason(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    member = _mint_pat(db_path, "org-s5b", "member-u", role="member")
    gate = _seed_gate(db_path, "org-s5b")

    assert client.post(
        f"/api/approvals/{gate}/urgency", json={"reason": "   "}, headers=_h(member)
    ).status_code == 400


def test_assignee_cannot_raise_urgency_on_their_own_item(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    owner_pat = _mint_pat(db_path, "org-s5c", "owner-u", role="member")
    gate = _seed_gate(db_path, "org-s5c", assigned_to="owner-u")

    assert client.post(
        f"/api/approvals/{gate}/urgency", json={"reason": "mine is urgent"}, headers=_h(owner_pat)
    ).status_code == 403


def test_urgency_404_and_409(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint_pat(db_path, "org-s5d", "admin-u", role="admin")
    member = _mint_pat(db_path, "org-s5d", "member-u", role="member")
    outsider = _mint_pat(db_path, "org-other", "out-u", role="member")
    gate = _seed_gate(db_path, "org-s5d")

    assert client.post(
        "/api/approvals/nonexistent/urgency", json={"reason": "x"}, headers=_h(member)
    ).status_code == 404
    assert client.post(
        f"/api/approvals/{gate}/urgency", json={"reason": "x"}, headers=_h(outsider)
    ).status_code == 404

    assert client.post(
        f"/api/approvals/{gate}/approve", headers=session_headers("org-s5d", "admin-u")
    ).status_code == 200  # a browser session — a decision refuses a PAT (ADR 0151 §4)
    assert client.post(
        f"/api/approvals/{gate}/urgency", json={"reason": "too late"}, headers=_h(member)
    ).status_code == 409


def test_list_approvals_carries_derived_age_days(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    member = _mint_pat(db_path, "org-s5e", "member-u", role="member")
    gate = _seed_gate(db_path, "org-s5e")

    old = (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()
    conn = db.get_connection(db_path)
    try:
        conn.execute("UPDATE approvals SET created_at = ? WHERE id = ?", (old, gate))
        conn.commit()
        # no age column exists — it is derived on read
        cols = {r[1] for r in conn.execute("PRAGMA table_info(approvals)").fetchall()}
        assert "age_days" not in cols
        assert {"urgency_raised_by", "urgency_reason", "urgency_raised_at"} <= cols
    finally:
        conn.close()

    rows = client.get("/api/approvals", headers=_h(member)).json()
    row = next(a for a in rows if a["id"] == gate)
    assert row["age_days"] >= 10
