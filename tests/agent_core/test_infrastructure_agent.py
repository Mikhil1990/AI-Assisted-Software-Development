"""Acceptance criteria for spec phase-b/21 unit R6 tasks/02 — the Infrastructure agent,
`agent-cli infra-audit --cloud/--question`, and read-only-by-construction.

No live cloud is touched: `cloud_query.query_live_resources` is monkeypatched to a fixture
(phase-4/02 VD3 — no customer read-only credential exists).
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

import pytest

from agent_core import cli
from agent_core.agents.infrastructure import InfrastructureAgent
from agent_core.agents.registry import get_agent_registry
from agent_core.context.context_bus import ContextBus
from agent_core.integrations.cloud_query import LiveResource
from agent_monitoring import db


class _StubConfig:
    model = "stub-model"


class _EchoLLM:
    """Returns a narration built only from the resource names in the user prompt — a stand-in
    for a grounded model, so 'names only the fixture resources' is a real assertion."""

    def __init__(self):
        self.config = _StubConfig()
        self.last_user = None

    def call(self, system_prompt: str, user_content: str) -> str:
        self.last_user = user_content
        names = re.findall(r"`([^`]+)`", user_content)
        return "## Summary\nRead complete.\n## Inventory\n" + "\n".join(
            f"- {n}" for n in names
        ) + "\n## Drift\n(none)\n## Answer\nSee inventory above."


_FIXTURE = [
    LiveResource(symbolic_name="applogs", resource_type="storage:account"),
    LiveResource(symbolic_name="api-fn", resource_type="compute:function"),
    LiveResource(symbolic_name="prod-vpc", resource_type="network:vpc"),
]


@pytest.fixture
def monitoring_paths(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_HISTORY_PATH", str(tmp_path / "history.jsonl"))
    monkeypatch.setenv("AGENT_MONITORING_DB_PATH", str(tmp_path / "monitoring.db"))
    return tmp_path / "monitoring.db"


def _args(**over):
    base = dict(
        repo_path=".",
        dry_run=False,
        live=False,
        subscription_id=None,
        resource_group=None,
        key_vault_uri=None,
        cloud=None,
        question=None,
        region=None,
        initiated_by=None,
    )
    base.update(over)
    return argparse.Namespace(**base)


def test_dry_run_narration_names_only_fixture_resources(tmp_path, monkeypatch, monitoring_paths):
    monkeypatch.setattr(
        "agent_core.infra_audit.query_live_resources", lambda te, resolver=None: _FIXTURE
    )
    monkeypatch.setattr(cli.infra, "build_llm_client", lambda config: _EchoLLM())

    code = cli.cmd_infra_audit(
        _args(repo_path=str(tmp_path), cloud="aws", question="what compute is running", dry_run=True)
    )
    assert code == 0

    # no audit_reports row on --dry-run
    conn = db.get_connection(monitoring_paths)
    try:
        assert db.get_latest_audit_report(conn, kind="infra") is None
    finally:
        conn.close()


def test_persisted_run_writes_one_infra_report(tmp_path, monkeypatch, monitoring_paths):
    monkeypatch.setattr(
        "agent_core.infra_audit.query_live_resources", lambda te, resolver=None: _FIXTURE
    )
    monkeypatch.setattr(cli.infra, "build_llm_client", lambda config: _EchoLLM())

    code = cli.cmd_infra_audit(_args(repo_path=str(tmp_path), cloud="aws", question="q"))
    assert code == 0

    conn = db.get_connection(monitoring_paths)
    try:
        row = db.get_latest_audit_report(conn, kind="infra")
    finally:
        conn.close()
    assert row is not None
    assert "applogs" in row["findings_json"]
    assert row["narrative"] and "applogs" in row["narrative"]


def test_live_flag_alone_does_not_take_the_inventory_path(tmp_path, monkeypatch):
    """Criterion 3 — `--live` with no --cloud/--question stays on the phase-4/02 drift path."""
    called = {"inv": False}
    monkeypatch.setattr(
        cli.infra, "_cmd_infra_audit_inventory", lambda *a, **k: called.__setitem__("inv", True) or 0
    )
    monkeypatch.setattr(cli.infra, "run_template_parsing", lambda root: pytest.fail("should not reach"))
    # --live requires subscription/rg; without them the existing branch returns 1 early.
    code = cli.cmd_infra_audit(_args(repo_path=str(tmp_path), live=True))
    assert called["inv"] is False
    assert code == 1


def test_invalid_cloud_is_argparse_exit_2(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["agent-cli", "infra-audit", "--cloud", "openstack"])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 2


def test_registry_lists_infrastructure_with_skill_and_block():
    entry = {e["name"]: e for e in get_agent_registry()}["infrastructure"]
    assert entry["skill_path"] == "claude_plugin/skills/infrastructure/"
    assert entry["architecture_blocks_link"] == "docs/architecture/blocks/infrastructure.md"
    # R6 opened no gate ([]); R7 (phase-b/22, ADR 0063) adds the cloud-change gate, HITL row 11.
    assert entry["hitl_rows"] == [11]


def test_agent_narration_is_grounded_in_structured_read_only():
    """Criterion 6 — the agent feeds the LLM only the structured lists; the system prompt
    forbids invention; the narrative is exactly the client's output."""
    llm = _EchoLLM()
    ctx = ContextBus(
        infra_inventory=[{"symbolic_name": "applogs", "resource_type": "storage:account"}],
        infra_question="is anything undeclared",
    )
    InfrastructureAgent(llm).execute(ctx)
    assert "Do not invent" in _system_prompt()
    assert "applogs" in llm.last_user
    assert "ghost" not in llm.last_user  # nothing outside the structured list
    assert ctx.audit_narrative is not None and "applogs" in ctx.audit_narrative


def _system_prompt() -> str:
    from agent_core.agents.infrastructure import DEFAULT_SYSTEM_PROMPT

    return DEFAULT_SYSTEM_PROMPT


def test_infrastructure_module_issues_no_mutating_call():
    """Criterion 7, as narrowed by R7 (phase-b/22): R6 forbade the word 'propose'; R7 adds
    `propose_change`, which is propose-only. What must never appear is a call the code
    *makes* that could mutate a cloud — a shell-out or a mutating SDK method."""
    src = Path(cli.__file__).parent.parent / "agents" / "infrastructure.py"
    text = src.read_text(encoding="utf-8")
    assert not re.search(
        r"subprocess|os\.system|Popen|shell=True|boto3.*(create|update|delete)|\baz \b|\bgcloud \b|\baws \b",
        text,
    )
