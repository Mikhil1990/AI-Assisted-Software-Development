"""Acceptance criteria for spec phase-b/23 (unit R8) — the DevOps agent, `pipeline_query`,
`agent-cli pipeline-audit` / `pipeline-rerun-proposal`, read-only + propose-only.

No live CI system is touched: `agent_core.integrations.pipeline_query` is monkeypatched to
fixtures (phase-4/02 VD3 — no customer credential exists). tasks/01 = criteria 1–8;
tasks/02 = the Azure + AWS adapter criteria at the bottom.
"""

import argparse
import re
from pathlib import Path

import pytest

from agent_core import cli
from agent_core.agents.devops import DevOpsAgent
from agent_core.agents.registry import get_agent_registry
from agent_core.cloud_ops.proposal import ChangeProposal
from agent_core.integrations import pipeline_query
from agent_core.integrations.pipeline_query import Pipeline, PipelineRun


class _StubConfig:
    model = "stub-model"


class _EchoLLM:
    def __init__(self):
        self.config = _StubConfig()

    def call(self, system_prompt: str, user_content: str) -> str:
        ids = re.findall(r"`([^`]+)`", user_content)
        return "## Summary\nRead.\n## Pipelines\n" + "\n".join(f"- {i}" for i in ids) + (
            "\n## Recent runs\n(see above)\n## Answer\nSee pipelines."
        )


_PIPELINES = [
    Pipeline(id="1", name="build", system="github", source_ref=".github/workflows/build.yml"),
    Pipeline(id="2", name="deploy", system="github", source_ref=".github/workflows/deploy.yml"),
]
_RUNS = {
    "1": [PipelineRun(id="100", pipeline_id="1", status="completed", conclusion="success")],
    "2": [PipelineRun(id="12345", pipeline_id="2", status="completed", conclusion="failure",
                      head_sha="deadbeefcafe")],
}


@pytest.fixture
def monitoring_paths(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_HISTORY_PATH", str(tmp_path / "history.jsonl"))
    monkeypatch.setenv("AGENT_MONITORING_DB_PATH", str(tmp_path / "monitoring.db"))
    return tmp_path / "monitoring.db"


@pytest.fixture
def stub_reads(monkeypatch):
    monkeypatch.setattr(pipeline_query, "list_pipelines", lambda system, ctx: list(_PIPELINES))
    monkeypatch.setattr(
        pipeline_query, "recent_runs", lambda system, pid, ctx, limit=20: list(_RUNS.get(pid, []))
    )
    monkeypatch.setattr(cli.pipeline, "build_llm_client", lambda config: _EchoLLM())
    # unit D13 (ADR 0103 §6, VD11): pipeline-rerun-proposal now requires a signed
    # 'deployment_view' packet; stub the admission check itself (transport-level
    # coverage is tests/agent_core/test_packet_admission.py's job, not this file's).
    import agent_core.packet_admission as pa
    monkeypatch.setattr(pa, "require_admitted_packet", lambda *a, **k: None)


def _args(**over):
    base = dict(
        system="github", question=None, repo_path=".", repo_slug="o/r", region=None,
        dry_run=False, initiated_by=None, run=None, pipeline=None,
        packet_id="pkt-deployment-view-1",
    )
    base.update(over)
    return argparse.Namespace(**base)


# -- criterion 1: dry-run narration names both pipelines + the failed run, no row ---------

def test_pipeline_audit_dry_run_narrates_no_row(stub_reads, monitoring_paths, capsys):
    rc = cli.cmd_pipeline_audit(_args(question="which pipelines failed", dry_run=True))
    out = capsys.readouterr().out
    assert rc == 0
    assert "build" in out and "deploy" in out
    assert "12345" in out and "failure" in out
    from agent_monitoring import db
    conn = db.get_connection()
    assert conn.execute("SELECT COUNT(*) FROM audit_reports").fetchone()[0] == 0
    conn.close()


# -- criterion 2: non-dry-run writes one kind="pipeline" audit report --------------------

def test_pipeline_audit_persists_one_report(stub_reads, monitoring_paths):
    rc = cli.cmd_pipeline_audit(_args(dry_run=False))
    assert rc == 0
    from agent_monitoring import db
    conn = db.get_connection()
    rows = conn.execute("SELECT kind FROM audit_reports").fetchall()
    conn.close()
    assert [r[0] for r in rows] == ["pipeline"]


# -- criterion 3: rerun proposal is the literal gh command + a read-only check -----------

def test_rerun_proposal_dry_run_is_literal_command(stub_reads, capsys):
    called = []
    import agent_core.hosted_client as hc
    hc_post = getattr(hc, "post_cloud_proposal")
    try:
        hc.post_cloud_proposal = lambda *a, **k: called.append(1) or "p1"
        rc = cli.cmd_pipeline_rerun_proposal(_args(run="12345", pipeline="2", dry_run=True))
    finally:
        hc.post_cloud_proposal = hc_post
    out = capsys.readouterr().out
    assert rc == 0
    assert not called
    assert "gh run rerun 12345" in out
    assert "gh run view 12345" in out


def test_propose_rerun_shape():
    run = PipelineRun(id="12345", pipeline_id="2", status="completed", conclusion="failure")
    p = DevOpsAgent(_EchoLLM()).propose_rerun(run, "github")
    assert isinstance(p, ChangeProposal)
    assert p.commands[0].argv == ["gh", "run", "rerun", "12345"]
    assert p.expected_check[0].argv == ["gh", "run", "view", "12345"]
    p.validate()


# -- criterion 4: non-dry-run posts exactly one proposal --------------------------------

def test_rerun_proposal_posts_once(stub_reads, monkeypatch):
    calls = []
    monkeypatch.setattr(
        "agent_core.hosted_client.post_cloud_proposal",
        lambda body, **k: calls.append(body) or "p1",
    )
    monkeypatch.setenv("AGENT_PLATFORM_API_URL", "http://x")
    monkeypatch.setenv("AGENT_PLATFORM_PAT", "pat")
    rc = cli.cmd_pipeline_rerun_proposal(_args(run="12345", pipeline="2", dry_run=False))
    assert rc == 0
    assert len(calls) == 1
    assert calls[0]["action"] == "pipeline-rerun-proposal"


# -- criterion 5: an unbound system is a clean error, not a traceback ------------------

def test_pipeline_audit_azure_missing_binding_clean_error(monitoring_paths, capsys):
    rc = cli.cmd_pipeline_audit(_args(system="azure", dry_run=True))
    err = capsys.readouterr().err
    assert rc == 1
    assert "ado_org_url" in err and "Traceback" not in err


def test_pipeline_query_rejects_unknown_system():
    with pytest.raises(ValueError, match="one of"):
        pipeline_query.list_pipelines("gitlab", pipeline_query.PipelineQueryContext())


# ============ spec phase-b/23 tasks/02 — Azure Pipelines + AWS CodePipeline ============


class _StubResp:
    status_code = 200

    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return self._payload


def test_azure_adapter_fits_frozen_interface(monkeypatch):
    from agent_core.integrations import pipeline_query_azure as az

    monkeypatch.setattr(az, "_resolve_pat", lambda ctx: "pat")
    calls = []

    def fake_get(url, headers=None, timeout=None):
        calls.append(url)
        if "/builds?" not in url:
            return _StubResp({"value": [{"id": 7, "name": "deploy", "path": "\\"}]})
        return _StubResp({"value": [
            {"id": 900, "status": "completed", "result": "failed", "sourceVersion": "abc"},
            {"id": 901, "status": "completed", "result": "succeeded"},
        ]})

    import requests
    monkeypatch.setattr(requests, "get", fake_get)
    ctx = pipeline_query.PipelineQueryContext(
        ado_org_url="https://dev.azure.com/org", ado_project="proj"
    )
    pipelines = pipeline_query.list_pipelines("azure", ctx)
    assert [p.id for p in pipelines] == ["7"] and pipelines[0].system == "azure"
    runs = pipeline_query.recent_runs("azure", "7", ctx)
    assert runs[0].conclusion == "failure" and runs[0].pipeline_id == "7"


def test_azure_adapter_names_the_build_read_scope(monkeypatch):
    from agent_core.integrations import pipeline_query_azure as az

    monkeypatch.setattr(az, "_resolve_pat", lambda ctx: "pat")

    class _Resp403:
        status_code = 403
        text = "no"

        def json(self):
            return {}

    import requests
    monkeypatch.setattr(requests, "get", lambda *a, **k: _Resp403())
    ctx = pipeline_query.PipelineQueryContext(
        ado_org_url="https://dev.azure.com/org", ado_project="proj"
    )
    with pytest.raises(ValueError, match="Build \\(read\\)"):
        pipeline_query.list_pipelines("azure", ctx)


def test_aws_adapter_fits_frozen_interface(monkeypatch):
    from agent_core.integrations import pipeline_query_aws as aws

    class _FakeCP:
        def list_pipelines(self, **k):
            return {"pipelines": [{"name": "prod-deploy"}]}

        def list_pipeline_executions(self, **k):
            return {"pipelineExecutionSummaries": [
                {"pipelineExecutionId": "ex-1", "status": "Failed",
                 "sourceRevisions": [{"revisionId": "sha1"}]},
            ]}

    monkeypatch.setattr(aws, "_client", lambda ctx: _FakeCP())
    ctx = pipeline_query.PipelineQueryContext()
    pipelines = pipeline_query.list_pipelines("aws", ctx)
    assert pipelines[0].id == "prod-deploy" and pipelines[0].system == "aws"
    runs = pipeline_query.recent_runs("aws", "prod-deploy", ctx)
    assert runs[0].id == "ex-1" and runs[0].conclusion == "failure"


def test_rerun_proposal_text_per_system():
    run = PipelineRun(id="55", pipeline_id="p", status="completed", conclusion="failure")
    az = DevOpsAgent(_EchoLLM()).propose_rerun(run, "azure")
    assert az.commands[0].argv == ["az", "pipelines", "run", "--id", "p"]
    aws = DevOpsAgent(_EchoLLM()).propose_rerun(run, "aws")
    assert aws.commands[0].argv == [
        "aws", "codepipeline", "start-pipeline-execution", "--name", "p"
    ]
    az.validate()
    aws.validate()


def test_pipeline_query_module_imports_without_boto3():
    import subprocess
    import sys
    r = subprocess.run(
        [sys.executable, "-c", "import agent_core.integrations.pipeline_query"],
        capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stderr


# -- criterion 8: registry auto-discovers devops --------------------------------------

def test_registry_includes_devops():
    entry = next(e for e in get_agent_registry() if e["name"] == "devops")
    assert entry["skill_path"] and entry["architecture_blocks_link"]
    assert entry["hitl_rows"] == [11]
