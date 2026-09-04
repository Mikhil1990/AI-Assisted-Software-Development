"""Acceptance criteria for spec phase-b/25 (unit R10) tasks/01 — `sre_digest.collect_signals`,
`SREAgent`, `agent-cli sre-digest`. Problem-finder only: no gate, no proposal, no command.
"""

import argparse
import re
from pathlib import Path

import pytest

from agent_core import cli
from agent_core import sre_digest
from agent_core.agents.registry import get_agent_registry
from agent_core.sre_digest import SubSignal

_REPO_ROOT = Path(__file__).resolve().parents[2]


class _StubConfig:
    model = "stub-model"


class _EchoLLM:
    config = _StubConfig()

    def call(self, system_prompt, user_content):
        # a grounded stand-in: name every present source + a severity
        return (
            "## Reliability Posture\nAssembled.\n\n## Risks\n"
            "- cloud drift: an undeclared resource (source: cloud drift, severity: medium)\n"
            "- pipeline runs: a failed run (source: pipeline runs, severity: high)\n"
            "- architecture audit: a keystone finding (source: architecture audit, severity: low)\n"
            "\n## Check Before Release\n- re-run the failed pipeline\n"
        )


@pytest.fixture
def monitoring_paths(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_HISTORY_PATH", str(tmp_path / "history.jsonl"))
    monkeypatch.setenv("AGENT_MONITORING_DB_PATH", str(tmp_path / "monitoring.db"))
    return tmp_path / "monitoring.db"


@pytest.fixture
def stub_signals(monkeypatch):
    monkeypatch.setattr(
        sre_digest, "_cloud_signals",
        lambda root, te: (
            SubSignal("cloud inventory", True, data=[{"symbolic_name": "vpc", "resource_type": "net"}]),
            SubSignal("cloud drift", True, data={"undeclared": [{"symbolic_name": "x", "resource_type": "y"}], "missing": []}),
        ),
    )
    monkeypatch.setattr(
        sre_digest, "_pipeline_signal",
        lambda sys, ctx: SubSignal("pipeline runs", True, data=[{"pipeline": "deploy", "id": "9", "conclusion": "failure", "failed": True}]),
    )
    monkeypatch.setattr(
        sre_digest, "_architecture_audit_signal",
        lambda: SubSignal("architecture audit", True, data={"findings": [{"file": "cli.py", "degree": 40}], "narrative": None}),
    )
    monkeypatch.setattr(sre_digest, "_incident_signal", lambda root: SubSignal("incidents", False, note="none"))
    monkeypatch.setattr(cli.pipeline, "build_llm_client", lambda config: _EchoLLM())


def _args(**over):
    base = dict(
        cloud="aws", system="github", repo_path=str(_REPO_ROOT), dry_run=True,
        subscription_id=None, resource_group=None, key_vault_uri=None, region=None,
        initiated_by=None,
    )
    base.update(over)
    return argparse.Namespace(**base)


# -- criterion 1: dry-run digest names all three risks, no row ----------------------

def test_dry_run_digest_names_three_risks_no_row(stub_signals, monitoring_paths, capsys):
    rc = cli.cmd_sre_digest(_args(dry_run=True))
    out = capsys.readouterr().out
    assert rc == 0
    assert "## Risks" in out
    assert "cloud drift" in out and "pipeline runs" in out and "architecture audit" in out
    assert "severity" in out.lower()
    from agent_monitoring import db
    conn = db.get_connection()
    assert conn.execute("SELECT COUNT(*) FROM audit_reports").fetchone()[0] == 0
    conn.close()


# -- criterion 2: non-dry-run writes one kind="reliability" row, no approval --------

def test_non_dry_run_one_reliability_row_no_gate(stub_signals, monitoring_paths):
    rc = cli.cmd_sre_digest(_args(dry_run=False))
    assert rc == 0
    from agent_monitoring import db
    conn = db.get_connection()
    kinds = [r[0] for r in conn.execute("SELECT kind FROM audit_reports").fetchall()]
    approvals = conn.execute("SELECT COUNT(*) FROM approvals").fetchone()[0]
    conn.close()
    assert kinds == ["reliability"]
    assert approvals == 0


# -- criterion 3: no cloud + no system → absent, no crash -------------------------

def test_absent_sources_do_not_crash(monkeypatch, monitoring_paths, tmp_path, capsys):
    monkeypatch.setattr(cli.pipeline, "build_llm_client", lambda config: _EchoLLM())
    rc = cli.cmd_sre_digest(_args(cloud=None, system=None, repo_path=str(tmp_path), dry_run=True))
    out = capsys.readouterr().out
    assert rc == 0
    assert "absent" in out.lower()


def test_collect_signals_absent_when_unbound(tmp_path):
    bundle = sre_digest.collect_signals(tmp_path)
    assert set(bundle.absent_sources()) >= {"cloud inventory", "pipeline runs"}
    assert bundle.to_dict()["cloud_inventory"]["present"] is False


# -- criterion 4: no remediation / proposal / cloud-CLI call in the two files -------

def test_sre_files_emit_no_remediation():
    rx = re.compile(
        r"ChangeProposal|commands\s*=|iac_patch|post_cloud_proposal|create_approval"
        r"|\baz \b|\bgcloud \b|\baws \b|start-pipeline"
    )
    for rel in ("agent_core/agents/sre.py", "agent_core/sre_digest.py"):
        text = (_REPO_ROOT / rel).read_text(encoding="utf-8")
        hits = [ln for ln in text.splitlines() if rx.search(ln)]
        assert not hits, f"{rel}: {hits}"


# -- criterion 5: registry auto-discovers sre with an empty HITL list -------------

def test_registry_includes_sre():
    entry = next(e for e in get_agent_registry() if e["name"] == "sre")
    assert entry["skill_path"] and entry["architecture_blocks_link"]
    assert entry["hitl_rows"] == []
