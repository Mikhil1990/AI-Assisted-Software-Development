"""phase-b/10 unit S1 task 02 — the admin role is enforced on org-configuration
mutations, and reads / approval actions are not (VD3).

Like `test_auth_boundary.py`, these mint real PATs and go through `get_identity`
end to end — the dependency override used elsewhere would mask the role check.
"""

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
        plaintext, prefix, token_hash = auth.generate_api_token()
        db.create_api_token(
            conn, f"tok-{org_id}-{user_id}", user_id, org_id, "test", token_hash, prefix, None
        )
    finally:
        conn.close()
    return plaintext


def _h(pat: str) -> dict:
    return {"Authorization": f"Bearer {pat}"}


def test_config_route_admin_200_member_403(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint_pat(db_path, "org-x", "admin-u", role="admin")
    member = _mint_pat(db_path, "org-x", "member-u", role="member")

    # an account the invite can resolve to
    conn = db.get_connection(db_path)
    try:
        db.create_user(conn, "invitee-u", email="invitee@example.test", oidc_subject=None, display_name="i")
    finally:
        conn.close()

    body = {"email": "invitee@example.test"}
    assert client.post("/api/orgs/org-x/invites", json=body, headers=_h(admin)).status_code == 200
    assert client.post("/api/orgs/org-x/invites", json=body, headers=_h(member)).status_code == 403

    rename = {"name": "renamed"}
    assert client.patch("/api/orgs/org-x", json=rename, headers=_h(admin)).status_code == 200
    assert client.patch("/api/orgs/org-x", json=rename, headers=_h(member)).status_code == 403

    repo = {"provider": "github", "remote_url": "https://github.com/x/y"}
    assert client.post("/api/orgs/org-x/repos", json=repo, headers=_h(admin)).status_code == 200
    assert client.post("/api/orgs/org-x/repos", json=repo, headers=_h(member)).status_code == 403


def test_reads_and_approvals_not_admin_gated(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    member = _mint_pat(db_path, "org-r", "member-u", role="member")

    assert client.get("/api/orgs/org-r/members", headers=_h(member)).status_code == 200
    # passes the auth/role layer, fails only on lookup — not a 403. A decision is made
    # from a browser session, never a PAT (ADR 0151 §4).
    assert client.post(
        "/api/approvals/nonexistent/approve", headers=session_headers("org-r", "member-u")
    ).status_code == 404


def test_create_org_route_is_retired_for_admin_and_member(tmp_path):
    """phase-b/36 (unit P8) tasks/03, VD10 — the Review Notes' named regression:
    the route itself must reject a direct call, not just have its button hidden.
    Neither role gets a 200, admin included — there is no exception path."""
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint_pat(db_path, "org-y", "admin-u", role="admin")
    member = _mint_pat(db_path, "org-y", "member-u", role="member")

    admin_resp = client.post("/api/orgs", json={"name": "second-team"}, headers=_h(admin))
    member_resp = client.post("/api/orgs", json={"name": "second-team"}, headers=_h(member))

    assert admin_resp.status_code == 403
    assert member_resp.status_code == 403


def test_invite_triggers_one_email_send(tmp_path, monkeypatch):
    """phase-b/36 (unit P8) tasks/03, VD8 — team-add gains an email notification on
    success, reusing `email_client_from_env` the same way founder-invite mint does."""
    from agent_monitoring.api import _app as app_module

    class _RecordingEmailClient:
        def __init__(self):
            self.sent = []

        def send(self, to, subject, body):
            self.sent.append((to, subject, body))
            return True

    client_double = _RecordingEmailClient()
    monkeypatch.setattr(app_module, "email_client_from_env", lambda: client_double)

    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint_pat(db_path, "org-z", "admin-u", role="admin")

    conn = db.get_connection(db_path)
    try:
        db.create_user(conn, "invitee-u", email="Invitee@Example.test", oidc_subject=None, display_name="i")
    finally:
        conn.close()

    resp = client.post("/api/orgs/org-z/invites", json={"email": "invitee@example.test"}, headers=_h(admin))

    assert resp.status_code == 200
    assert len(client_double.sent) == 1
    to, _subject, _body = client_double.sent[0]
    assert to == "invitee@example.test"


def test_set_member_role_promote_and_guards(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint_pat(db_path, "org-p", "admin-u", role="admin")
    member = _mint_pat(db_path, "org-p", "member-u", role="member")

    # member cannot manage roles
    r = client.put("/api/orgs/org-p/members/admin-u", json={"role": "member"}, headers=_h(member))
    assert r.status_code == 403

    # admin promotes the member
    r = client.put("/api/orgs/org-p/members/member-u", json={"role": "admin"}, headers=_h(admin))
    assert r.status_code == 200
    conn = db.get_connection(db_path)
    try:
        assert db.get_org_role(conn, "org-p", "member-u") == "admin"
    finally:
        conn.close()

    # bad role -> 422; non-member target -> 404
    assert client.put(
        "/api/orgs/org-p/members/member-u", json={"role": "owner"}, headers=_h(admin)
    ).status_code == 422
    assert client.put(
        "/api/orgs/org-p/members/ghost", json={"role": "member"}, headers=_h(admin)
    ).status_code == 404


def test_last_admin_cannot_be_demoted(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint_pat(db_path, "org-l", "admin-u", role="admin")
    _mint_pat(db_path, "org-l", "member-u", role="member")

    # sole admin -> 409
    assert client.put(
        "/api/orgs/org-l/members/admin-u", json={"role": "member"}, headers=_h(admin)
    ).status_code == 409

    # promote a second admin, then the first may step down
    assert client.put(
        "/api/orgs/org-l/members/member-u", json={"role": "admin"}, headers=_h(admin)
    ).status_code == 200
    assert client.put(
        "/api/orgs/org-l/members/admin-u", json={"role": "member"}, headers=_h(admin)
    ).status_code == 200


def test_me_role_is_per_current_org(tmp_path):
    """task 03 — `GET /api/me` `role` is the caller's role in the *current* org, and each
    `orgs[]` entry carries the caller's role in that org (Review Note 7)."""
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    # Same user, admin in org A, plain member in org B. A PAT is bound to one org, so its
    # `/me` reflects that org.
    pat_a = _mint_pat(db_path, "org-a", "u1", role="admin")
    pat_b = _mint_pat(db_path, "org-b", "u1", role="member")

    me_a = client.get("/api/me", headers=_h(pat_a)).json()
    assert me_a["org_id"] == "org-a"
    assert me_a["role"] == "admin"

    me_b = client.get("/api/me", headers=_h(pat_b)).json()
    assert me_b["org_id"] == "org-b"
    assert me_b["role"] == "member"

    roles_by_org = {o["id"]: o["role"] for o in me_a["orgs"]}
    assert roles_by_org == {"org-a": "admin", "org-b": "member"}


# --- phase-b/15 (unit S3) — admin persona assignment + admin substitute decider ---


def _seed_dossier_with_scope_gate(db_path: Path, org_id: str) -> tuple[str, str]:
    """A dossier with a primary run and one pending, unassigned `feature_scope` gate —
    the common tier-1b case (nobody assigned, the admin steps in)."""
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


def test_persona_assignment_is_admin_only_and_writes_both_stores(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint_pat(db_path, "org-s", "admin-u", role="admin")
    member = _mint_pat(db_path, "org-s", "member-u", role="member")
    dossier_id, gate = _seed_dossier_with_scope_gate(db_path, "org-s")

    # member cannot assign
    r = client.post(
        f"/api/dossiers/{dossier_id}/assignments",
        json={"persona": "business_stakeholder", "user_id": "member-u"},
        headers=_h(member),
    )
    assert r.status_code == 403

    # admin assigns the member -> 200, claims_json set, pending gate backfilled
    r = client.post(
        f"/api/dossiers/{dossier_id}/assignments",
        json={"persona": "business_stakeholder", "user_id": "member-u"},
        headers=_h(admin),
    )
    assert r.status_code == 200
    assert r.json()["assigned_to"] == "member-u"
    conn = db.get_connection(db_path)
    try:
        import json as _json

        assert _json.loads(db.get_dossier(conn, "org-s", dossier_id)["claims_json"]) == {
            "business_stakeholder": "member-u"
        }
        assert db.get_approval(conn, "org-s", gate)["assigned_to"] == "member-u"
    finally:
        conn.close()

    # bad persona -> 422; non-member user_id -> 422
    assert client.post(
        f"/api/dossiers/{dossier_id}/assignments",
        json={"persona": "nope", "user_id": "member-u"},
        headers=_h(admin),
    ).status_code == 422
    assert client.post(
        f"/api/dossiers/{dossier_id}/assignments",
        json={"persona": "business_stakeholder", "user_id": "ghost"},
        headers=_h(admin),
    ).status_code == 422

    # the deleted self-service claim route is gone
    assert client.post(
        f"/api/dossiers/{dossier_id}/claim",
        json={"persona": "business_stakeholder"},
        headers=_h(member),
    ).status_code == 404


def test_org_admin_may_substitute_on_an_unassigned_dossier_gate(tmp_path):
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint_pat(db_path, "org-t", "admin-u", role="admin")
    member = _mint_pat(db_path, "org-t", "member-u", role="member")
    _dossier_id, gate = _seed_dossier_with_scope_gate(db_path, "org-t")

    # a non-admin who does not hold the slot is refused
    # (both from a browser session — a decision refuses a PAT, ADR 0151 §4)
    assert client.post(
        f"/api/approvals/{gate}/approve", headers=session_headers("org-t", "member-u")
    ).status_code == 403

    # an org admin who does not hold the slot may act as substitute decider
    assert client.post(
        f"/api/approvals/{gate}/approve", headers=session_headers("org-t", "admin-u")
    ).status_code == 200


# --- phase-b/17 (unit S6) — admin-enabled auto coverage delegation (task 01) ---


def test_auto_delegation_enable_disable_and_matrix(tmp_path):
    """VD7 core case: an admin enables auto and it round-trips through GET; a non-admin
    cannot enable; an out-of-scope persona is 422; DELETE removes it and leaves a
    resolved approval untouched."""
    import json as _json

    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint_pat(db_path, "org-a6", "admin-u", role="admin")
    member = _mint_pat(db_path, "org-a6", "member-u", role="member")
    other = _mint_pat(db_path, "org-other", "out-u", role="admin")
    dossier_id, gate = _seed_dossier_with_scope_gate(db_path, "org-a6")

    # non-admin member -> 403
    assert client.post(
        f"/api/dossiers/{dossier_id}/auto-delegations",
        json={"persona": "qa_test_owner"}, headers=_h(member),
    ).status_code == 403

    # admin of another org (dossier not theirs) -> 404
    assert client.post(
        f"/api/dossiers/{dossier_id}/auto-delegations",
        json={"persona": "qa_test_owner"}, headers=_h(other),
    ).status_code == 404

    # out-of-scope / unknown persona -> 422. `product_manager` is out of scope since
    # ADR 0151 §1 removed its `feature_spec` gate (spec phase-d/30 VD5); this test used it
    # as the covered persona and now uses `qa_test_owner`.
    assert client.post(
        f"/api/dossiers/{dossier_id}/auto-delegations",
        json={"persona": "tech_lead"}, headers=_h(admin),
    ).status_code == 422
    assert client.post(
        f"/api/dossiers/{dossier_id}/auto-delegations",
        json={"persona": "product_manager"}, headers=_h(admin),
    ).status_code == 422
    assert client.post(
        f"/api/dossiers/{dossier_id}/auto-delegations",
        json={"persona": "nope"}, headers=_h(admin),
    ).status_code == 422

    # admin enables -> 200, enabled_by == caller, enabled_at set
    r = client.post(
        f"/api/dossiers/{dossier_id}/auto-delegations",
        json={"persona": "qa_test_owner"}, headers=_h(admin),
    )
    assert r.status_code == 200
    assert r.json()["enabled_by"] == "admin-u"
    assert r.json()["enabled_at"]

    conn = db.get_connection(db_path)
    try:
        rows = db.list_persona_delegations(conn, dossier_id)
        assert [x["persona"] for x in rows] == ["qa_test_owner"]
        assert rows[0]["enabled_by"] == "admin-u"
    finally:
        conn.close()

    # GET reflects it (member-open)
    got = client.get(f"/api/dossiers/{dossier_id}", headers=_h(member)).json()
    assert "qa_test_owner" in got["auto_delegations"]
    assert got["auto_delegations"]["qa_test_owner"]["enabled_by"] == "admin-u"

    # resolve the seeded feature_scope gate, then confirm DELETE does not touch it
    assert client.post(
        f"/api/approvals/{gate}/approve", headers=session_headers("org-a6", "admin-u")
    ).status_code == 200  # a browser session — a decision refuses a PAT (ADR 0151 §4)
    conn = db.get_connection(db_path)
    try:
        before = db.get_approval(conn, "org-a6", gate)
    finally:
        conn.close()

    # DELETE -> 200; second DELETE -> 404; GET no longer lists it
    assert client.delete(
        f"/api/dossiers/{dossier_id}/auto-delegations/qa_test_owner", headers=_h(admin)
    ).status_code == 200
    assert client.delete(
        f"/api/dossiers/{dossier_id}/auto-delegations/qa_test_owner", headers=_h(admin)
    ).status_code == 404
    got2 = client.get(f"/api/dossiers/{dossier_id}", headers=_h(member)).json()
    assert got2["auto_delegations"] == {}

    conn = db.get_connection(db_path)
    try:
        after = db.get_approval(conn, "org-a6", gate)
    finally:
        conn.close()
    assert _json.dumps(before, sort_keys=True) == _json.dumps(after, sort_keys=True)


def test_enabling_auto_enqueues_one_job_per_pending_covered_gate(tmp_path):
    """Trigger 1 (Review Note 6): enabling auto resolves *pending* covered gates now —
    one `auto-persona-decision` job each — but does not itself resolve anything."""
    app, db_path = _app(tmp_path)
    client = TestClient(app)
    admin = _mint_pat(db_path, "org-trg", "admin-u", role="admin")
    # seed a dossier whose business_stakeholder feature_scope gate is pending
    dossier_id, _gate = _seed_dossier_with_scope_gate(db_path, "org-trg")

    r = client.post(
        f"/api/dossiers/{dossier_id}/auto-delegations",
        json={"persona": "business_stakeholder"}, headers=_h(admin),
    )
    assert r.status_code == 200

    conn = db.get_connection(db_path)
    try:
        jobs = [j for j in db.list_jobs(conn, "org-trg") if j["action"] == "auto-persona-decision"]
        # a persona with no pending gate enqueues nothing
        client.post(
            f"/api/dossiers/{dossier_id}/auto-delegations",
            json={"persona": "qa_test_owner"}, headers=_h(admin),
        )
        jobs_after = [j for j in db.list_jobs(conn, "org-trg") if j["action"] == "auto-persona-decision"]
    finally:
        conn.close()
    assert len(jobs) == 1
    assert len(jobs_after) == 1  # qa_test_owner had no pending gate
