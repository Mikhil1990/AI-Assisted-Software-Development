"""phase-b/17 unit S6 task 02 (VD7 core case) — the `auto-persona-decision` job resolves
a covered dossier gate from a stubbed model recommendation, attributed to the enabling
admin, and is fail-closed on a model error."""

import argparse
import json

import pytest

from agent_core import cli
from agent_monitoring import db
from agent_monitoring.history import AgentRunRecord


class _StubConfig:
    model = "stub-model"


class StubLLMClient:
    def __init__(self, response: str):
        self.config = _StubConfig()
        self.response = response

    def call(self, system_prompt: str, user_content: str) -> str:
        return self.response


class ExplodingLLMClient(StubLLMClient):
    def call(self, system_prompt: str, user_content: str) -> str:
        raise RuntimeError("model unreachable")


@pytest.fixture
def seeded(tmp_path, monkeypatch):
    db_path = tmp_path / "monitoring.db"
    monkeypatch.setenv("AGENT_MONITORING_DB_PATH", str(db_path))
    monkeypatch.setattr(cli.dossier, "config_has_credentials", lambda config: True)

    conn = db.get_connection(db_path)
    try:
        db.create_org(conn, "org-s6", name="org-s6")
        db.create_user(conn, "admin-u", email="a@x.test", oidc_subject=None, display_name="A")
        db.add_org_member(conn, "org-s6", "admin-u", role="admin")
        db.create_dossier(conn, "dos-s6", "org-s6", "rc-1", pr_url=None)
        db.record_run_start(
            conn,
            AgentRunRecord(
                run_id="run-s6", tenant_id="org-s6", repo="octo/demo", pr_number=1,
                action="open-dossier", deployment_model="A", status="running",
                started_at="2026-08-30T00:00:00+00:00",
            ),
        )
        db.set_dossier_primary_run_id(conn, "org-s6", "dos-s6", "run-s6")
        gate = db.create_approval(conn, "run-s6", "feature_spec", None, persona="product_manager")
        db.set_persona_delegation(
            conn, "dos-s6", "product_manager", "admin-u", "2026-08-30T00:00:00+00:00", None
        )
    finally:
        conn.close()
    return db_path, gate


def _args(gate: str):
    return argparse.Namespace(
        dossier_id="dos-s6", persona="product_manager", org_id="org-s6",
        approval_id=gate, initiated_by=None,
    )


def test_auto_persona_decision_approves_as_the_enabling_admin(seeded, monkeypatch):
    db_path, gate = seeded
    monkeypatch.setattr(cli.dossier, "build_llm_client",
        lambda config: StubLLMClient("VERDICT: APPROVE\nscope is coherent"),
    )

    assert cli.cmd_auto_persona_decision(_args(gate)) == 0

    conn = db.get_connection(db_path)
    try:
        approval = db.get_approval(conn, "org-s6", gate)
        payload = json.loads(approval["patch_data"])
        sections = json.loads(db.get_dossier(conn, "org-s6", "dos-s6")["sections_json"])
    finally:
        conn.close()

    assert approval["status"] == "approved"
    assert approval["resolved_by"] == "admin-u"
    assert payload["auto"] is True
    assert payload["enabled_by"] == "admin-u"
    assert payload["verdict"] == "approve"
    assert "coherent" in payload["rationale"]
    assert sections["03"] == "ratified"


def test_auto_persona_decision_is_fail_closed_on_model_error(seeded, monkeypatch):
    db_path, gate = seeded
    monkeypatch.setattr(cli.dossier, "build_llm_client", lambda config: ExplodingLLMClient(""))

    assert cli.cmd_auto_persona_decision(_args(gate)) == 1

    conn = db.get_connection(db_path)
    try:
        approval = db.get_approval(conn, "org-s6", gate)
    finally:
        conn.close()
    assert approval["status"] == "pending"


def test_unparseable_verdict_is_fail_closed(seeded, monkeypatch):
    db_path, gate = seeded
    monkeypatch.setattr(cli.dossier, "build_llm_client", lambda config: StubLLMClient("I am not sure, maybe?")
    )

    assert cli.cmd_auto_persona_decision(_args(gate)) == 1

    conn = db.get_connection(db_path)
    try:
        assert db.get_approval(conn, "org-s6", gate)["status"] == "pending"
    finally:
        conn.close()
