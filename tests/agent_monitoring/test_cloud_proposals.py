"""unit R7 (spec phase-b/22 VD4/VD6 + ADR 0063) — the hosted `cloud_change` gate.

- POST /api/cloud-proposals → one `pending` approval assigned to the org's SRE/Ops slot
  (criterion 4); with no slot, the earliest org admin as substitute (ADR 0063 §3).
- Approving the gate runs nothing (criterion 6).
- POST /api/orgs/{id}/personas is admin-only and reassigns pending gates.
"""

import json

from agent_monitoring import db
from tests.agent_monitoring.conftest import SEED_ORG_ID, SEED_USER_ID, seed_identity_member


def _proposal_body():
    return {
        "repo": "demo",
        "summary": "add applogs",
        "proposal": {
            "summary": "add applogs",
            "commands": [{"cloud": "azure", "argv": ["az", "storage", "account", "create"]}],
            "expected_check": [{"argv": ["az", "storage", "account", "show"], "expect": "applogs"}],
        },
    }


def test_proposal_opens_pending_gate_assigned_to_sre_ops_slot(client):
    tc, db_path = client
    conn = db.get_connection(db_path)
    try:
        db.create_user(conn, "sre-1", email="sre@x.test", oidc_subject=None, display_name="SRE")
        db.add_org_member(conn, SEED_ORG_ID, "sre-1")
        db.set_org_persona(conn, SEED_ORG_ID, "sre_ops", "sre-1", assigned_by="admin")
    finally:
        conn.close()

    r = tc.post("/api/cloud-proposals", json=_proposal_body())
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["assigned_to"] == "sre-1"
    assert body["assignee_is_substitute"] is False

    approvals = tc.get("/api/approvals?status=pending").json()
    row = next(a for a in approvals if a["id"] == body["proposal_id"])
    assert row["type"] == "cloud_change"
    assert row["assigned_to"] == "sre-1"
    assert row["status"] == "pending"
    assert json.loads(row["patch_data"])["summary"] == "add applogs"


def test_proposal_falls_back_to_org_admin_as_substitute(client):
    tc, db_path = client
    conn = db.get_connection(db_path)
    try:
        db.set_org_role(conn, SEED_ORG_ID, SEED_USER_ID, "admin")  # first member is the admin (ADR 0045)
    finally:
        conn.close()
    # No sre_ops slot assigned ⇒ the org admin is the substitute approver (ADR 0063 §3).
    r = tc.post("/api/cloud-proposals", json=_proposal_body())
    assert r.status_code == 201
    body = r.json()
    assert body["assigned_to"] == SEED_USER_ID
    assert body["assignee_is_substitute"] is True


def _make_seed_admin(db_path):
    conn = db.get_connection(db_path)
    try:
        db.set_org_role(conn, SEED_ORG_ID, SEED_USER_ID, "admin")
    finally:
        conn.close()


def test_approving_a_cloud_change_gate_runs_nothing(client, monkeypatch):
    tc, db_path = client
    _make_seed_admin(db_path)
    ran = []
    # `_run_gh` moved into agent_monitoring.api._helpers with the ADR 0088 package split;
    # the patch must name the owning module, not the re-export on the package __init__.
    monkeypatch.setattr(
        "agent_monitoring.api._helpers._run_gh",
        lambda args, cwd=None: ran.append(args) or (0, "", ""),
    )
    monkeypatch.setattr(
        "agent_monitoring.api._helpers._github_pr_write",
        lambda *a, **k: ran.append(a) or (0, "", ""),
    )
    body = tc.post("/api/cloud-proposals", json=_proposal_body()).json()
    r = tc.post(f"/api/approvals/{body['proposal_id']}/approve")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "approved"
    assert ran == []  # no gh pr merge, no command execution


def test_assign_org_persona_is_admin_only_and_reassigns_pending(client):
    tc, db_path = client
    _make_seed_admin(db_path)
    conn = db.get_connection(db_path)
    try:
        for uid in ("sre-a", "sre-b", "member-1"):
            db.create_user(conn, uid, email=f"{uid}@x.test", oidc_subject=None, display_name=uid)
            db.add_org_member(conn, SEED_ORG_ID, uid)
        db.set_org_role(conn, SEED_ORG_ID, "member-1", "member")
    finally:
        conn.close()

    # a pending proposal, currently on the admin substitute
    prop = tc.post("/api/cloud-proposals", json=_proposal_body()).json()

    ok = tc.post(f"/api/orgs/{SEED_ORG_ID}/personas", json={"persona": "sre_ops", "user_id": "sre-a"})
    assert ok.status_code == 200, ok.text

    row = tc.get(f"/api/approvals/{prop['proposal_id']}").json()
    assert row["assigned_to"] == "sre-a"  # pending gate re-pointed

    bad_persona = tc.post(f"/api/orgs/{SEED_ORG_ID}/personas", json={"persona": "wizard", "user_id": "sre-a"})
    assert bad_persona.status_code == 422
    non_member = tc.post(f"/api/orgs/{SEED_ORG_ID}/personas", json={"persona": "sre_ops", "user_id": "ghost"})
    assert non_member.status_code == 422


def test_verification_result_records_on_the_gate(client):
    tc, db_path = client
    prop = tc.post("/api/cloud-proposals", json=_proposal_body()).json()
    r = tc.post(
        f"/api/cloud-proposals/{prop['proposal_id']}/verification",
        json={"ok": False, "checks": [{"argv": ["az", "x", "show"], "status": "unverified"}]},
    )
    assert r.status_code == 200
    row = tc.get(f"/api/approvals/{prop['proposal_id']}").json()
    assert json.loads(row["patch_data"])["verification"]["ok"] is False
    assert row["status"] == "pending"  # recording a check never resolves the gate
