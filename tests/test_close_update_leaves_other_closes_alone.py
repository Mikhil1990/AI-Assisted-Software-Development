"""Only a shipped close reaches the close update, and a shipped close that proposes nothing changes
nothing (spec phase-b/86 VD16, ADR 0235 §1, ADR 0237 §1). The model is stubbed."""
import argparse
import json
import uuid

from fastapi.testclient import TestClient

from agent_core import close_proposals
from agent_core.cli.close_update import cmd_close_update
from agent_core.ontology import CURRENT_ONTOLOGY_VERSION
from agent_monitoring import api, auth, db
from agent_monitoring.api import _helpers
from agent_monitoring.auth import Identity
from agent_monitoring.history import AgentRunRecord
from tests.agent_monitoring.conftest import session_headers

ORG, ADMIN = "org1", "admin-u"


class NoChangeClient:
    """Every section's change list is empty."""

    last_usage = None

    def call(self, system, user):
        return json.dumps({"ops": []})


def _dossier_with_gate(conn, dossier_id):
    db.create_dossier(conn, dossier_id, ORG, "p1", pr_url=None, title=dossier_id)
    run_id = f"run-{dossier_id}"
    db.record_run_start(conn, AgentRunRecord(
        run_id=run_id, tenant_id=ORG, repo="octo/demo", pr_number=1, action="open-dossier",
        deployment_model="A", status="running", started_at="2026-10-01T00:00:00+00:00"))
    db.set_dossier_primary_run_id(conn, ORG, dossier_id, run_id)
    return db.create_approval(conn, run_id, "feature_scope", None, persona="business_stakeholder")


def _state(conn):
    return (
        [tuple(r) for r in conn.execute(
            "SELECT arc42_section, text, content_hash, version, status FROM baseline_sections ORDER BY 1")],
        [tuple(r) for r in conn.execute(
            "SELECT page_key, body_md, version FROM repo_docs_pages ORDER BY 1")],
        conn.execute("SELECT count(*) FROM approvals WHERE type = 'section_ratification'").fetchone()[0],
        len([j for j in db.list_jobs(conn, ORG) if j["action"] == "close-update"]),
    )


def test_only_a_shipped_close_reaches_the_close_update_and_a_no_op_one_changes_nothing(tmp_path, monkeypatch):
    db_path = tmp_path / "t.db"
    monkeypatch.setenv("AGENT_MONITORING_DB_PATH", str(db_path))
    for k, v in (("OIDC_ISSUER", "https://issuer.example.test"), ("OIDC_CLIENT_ID", "c"),
                 ("OIDC_CLIENT_SECRET", "s"), ("SESSION_SECRET", "x" * 40)):
        monkeypatch.setenv(f"AGENT_MONITORING_{k}", v)
    auth.reset_auth_config_cache()
    monkeypatch.setattr(close_proposals, "_client", lambda client: NoChangeClient())

    app = api.create_app(db_path=db_path)
    conn = db.get_connection(db_path)
    db.create_org(conn, ORG, "Acme")
    db.create_user(conn, ADMIN, email="admin@example.test", oidc_subject=None)
    db.add_org_member(conn, ORG, ADMIN, role="admin")
    db.create_repo_connection(conn, "conn1", ORG, "github", "https://github.com/acme/app", "main", "none", None)
    db.replace_repo_docs_pages(
        conn, ORG, "conn1",
        [{"page_key": "contracts", "kind": "contracts", "title": "Contracts", "origin": "ai",
          "body_md": "# Contracts\n\nThe EventSink collects events.\n"}], [])
    pid = db.get_or_create_org_product_profile(conn, ORG, name="app", ontology_version=CURRENT_ONTOLOGY_VERSION)["id"]
    texts = {
        "01": "## Introduction\n\nThe EventSink collects events.\n",
        "03": "## Technical Context\n\nThe EventSink stores events.\n",
        "12": "| Term | Definition |\n|---|---|\n| EventSink | The one interface collectors emit into. |\n",
    }
    for sec, text in texts.items():
        db.upsert_baseline_section(conn, ORG, id=uuid.uuid4().hex, product_id=pid, arc42_section=sec,
                                   text=text, produced_by="test", input_digest="d" + sec)
    kill_gate = _dossier_with_gate(conn, "d-kill")
    recycle_gate = _dossier_with_gate(conn, "d-recycle")
    db.create_dossier(conn, "d-hand", ORG, pid, pr_url=None, title="d-hand")
    db.create_dossier(conn, "d-ship", ORG, pid, pr_url=None, title="d-ship")
    packet = db.create_packet(conn, ORG, type="feature_spec", producer="absent", subject_type="dossier",
                              subject_id="d-recycle", payload_json={})
    before = _state(conn)

    admin = Identity(org_id=ORG, user_id=ADMIN, email="admin@example.test", auth_source="cookie", csrf="x")
    _helpers.resolve_approval_decision(conn, ORG, kill_gate, "kill", reason="abandon", resolved_by="admin@example.test", identity=admin)
    _helpers.resolve_approval_decision(conn, ORG, recycle_gate, "recycle", reason="redo", resolved_by="admin@example.test",
                                       identity=admin, packet_id=packet["id"])
    r = TestClient(app).post("/api/dossiers/d-hand/close", json={"reason": "stuck"}, headers=session_headers(ORG, ADMIN))
    assert r.status_code == 200, r.text
    assert db.get_approval(conn, ORG, kill_gate)["status"] == "rejected"
    assert db.get_dossier(conn, ORG, "d-hand")["status"] == "closed"
    assert _state(conn) == before  # no close-update job, no section, repo-docs page or sign-off card moved

    # a shipped close whose model proposes nothing: no card, no section row changes
    db.create_packet(conn, ORG, type="feature_spec", producer="agent", subject_type="dossier", subject_id="d-ship",
                     payload_json={"decisions_verified": ["Use the EventSink"]}, status="signed",
                     signed_by="admin@example.test", signed_at="2026-10-01T00:00:00+00:00", signed_against=1)
    db.close_dossier(conn, ORG, "d-ship")
    _helpers._record_experience_entry(conn, ORG, db.get_dossier(conn, ORG, "d-ship"), event="closed", decision="approve")
    assert cmd_close_update(argparse.Namespace(org_id=ORG, dossier_id="d-ship")) == 0
    assert _state(conn) == before
