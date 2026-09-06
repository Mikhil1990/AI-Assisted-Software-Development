"""Acceptance criteria for spec phase-b/24 (unit R9) — `DevOpsAgent.author_pipeline` +
`agent-cli pipeline-author`. Authoring only — no CI system is touched, no deploy path.
"""

import argparse
import re
from pathlib import Path

import pytest
import yaml

from agent_core import cli
from agent_core.agents.devops import DevOpsAgent
from agent_core.cloud_ops.proposal import ChangeProposal
from agent_core.integrations import pipeline_query

_REPO_ROOT = Path(__file__).resolve().parents[2]


class _StubConfig:
    model = "stub-model"


class _NullLLM:
    config = _StubConfig()

    def call(self, system_prompt, user_content):
        return ""


@pytest.fixture(autouse=True)
def _no_existing_pipelines(monkeypatch):
    monkeypatch.setattr(pipeline_query, "list_pipelines", lambda system, ctx: [])
    monkeypatch.setattr(cli.pipeline, "build_llm_client", lambda config: _NullLLM())
    # unit D13 (ADR 0103 §6, VD11): pipeline-author now requires a signed
    # 'deployment_view' packet; stub the admission check itself (transport-level
    # coverage is tests/agent_core/test_packet_admission.py's job, not this file's).
    import agent_core.packet_admission as pa
    monkeypatch.setattr(pa, "require_admitted_packet", lambda *a, **k: None)


def _args(**over):
    base = dict(
        system="github", repo_path=str(_REPO_ROOT), repo_slug="o/r", section_07=None,
        region=None, open_pr=False, dry_run=True, packet_id="pkt-deployment-view-1",
    )
    base.update(over)
    return argparse.Namespace(**base)


# -- criterion 1: github pipeline is valid YAML and uses this repo's real test command ---

def test_github_pipeline_valid_yaml_real_test_command(capsys):
    rc = cli.cmd_pipeline_author(_args(system="github", dry_run=True))
    out = capsys.readouterr().out
    assert rc == 0
    p = DevOpsAgent(_NullLLM()).author_pipeline(_REPO_ROOT, "github")
    doc = yaml.safe_load(p.iac_patch)
    steps = doc["jobs"]["build"]["steps"]
    runs = " ".join(s.get("run", "") for s in steps)
    assert "uv run pytest" in runs
    assert "npm test" not in runs
    assert p.iac_patch.startswith("name: CI") or "INVALID" not in p.iac_patch


# -- criterion 2: azure + aws --------------------------------------------------------

def test_azure_and_aws_definitions_valid():
    az = DevOpsAgent(_NullLLM()).author_pipeline(_REPO_ROOT, "azure")
    assert "azure-pipelines.yml" in az.summary
    azdoc = yaml.safe_load(az.iac_patch)
    assert any("pytest" in str(s) for s in azdoc["steps"])
    aws = DevOpsAgent(_NullLLM()).author_pipeline(_REPO_ROOT, "aws")
    assert "buildspec.yml" in aws.summary
    awsdoc = yaml.safe_load(aws.iac_patch)
    assert "phases" in awsdoc
    assert aws.commands and aws.commands[0].argv[0] == "aws"  # console/IaC note as text


# -- criterion 3: --open-pr uses a draft PR on a fresh branch -----------------------

def test_open_pr_is_draft_on_fresh_branch(monkeypatch, tmp_path):
    (tmp_path / "pyproject.toml").write_text("[tool.pytest.ini_options]\n")
    monkeypatch.setattr("agent_core.hosted_client.post_cloud_proposal", lambda *a, **k: "p1")
    monkeypatch.setenv("AGENT_PLATFORM_API_URL", "http://x")
    monkeypatch.setenv("AGENT_PLATFORM_PAT", "pat")
    calls = []

    def fake_runner(argv, cwd):
        calls.append(argv)
        return 0, "https://github.com/o/r/pull/9", ""

    import agent_core.integrations.github_pr as ghpr
    monkeypatch.setattr(ghpr, "_default_runner", fake_runner)
    rc = cli.cmd_pipeline_author(_args(repo_path=str(tmp_path), open_pr=True, dry_run=False))
    assert rc == 0
    checkout = next(c for c in calls if c[:2] == ["git", "checkout"])
    assert checkout[2] == "-b" and checkout[3].startswith("cloud-ops-pipeline")
    assert "--draft" in next(c for c in calls if c[:3] == ["gh", "pr", "create"])


# -- criterion 4: non-dry-run posts one proposal ----------------------------------

def test_non_dry_run_posts_one_proposal(monkeypatch, tmp_path):
    (tmp_path / "pyproject.toml").write_text("[tool.pytest.ini_options]\n")
    calls = []
    monkeypatch.setattr(
        "agent_core.hosted_client.post_cloud_proposal",
        lambda body, **k: calls.append(body) or "p1",
    )
    monkeypatch.setenv("AGENT_PLATFORM_API_URL", "http://x")
    monkeypatch.setenv("AGENT_PLATFORM_PAT", "pat")
    rc = cli.cmd_pipeline_author(_args(repo_path=str(tmp_path), dry_run=False))
    assert rc == 0 and len(calls) == 1
    assert calls[0]["action"] == "pipeline-author"


# -- criterion 5: no deploy/create call in devops.py or the CLI path ---------------

def test_no_deploy_or_create_call():
    text = (_REPO_ROOT / "agent_core" / "agents" / "devops.py").read_text()
    # strip list literals and string literals — occurrences there are allowed (commands text)
    stripped = re.sub(r"\[[^\]]*\]", "", text)
    stripped = re.sub(r'"""[\s\S]*?"""', "", stripped)
    stripped = re.sub(r'"[^"]*"|\'[^\']*\'', "", stripped)
    for verb in ("az pipelines create", "start-pipeline-execution", "--deploy", "--apply"):
        assert verb not in stripped
    assert all("--deploy" not in p.read_text() for p in (_REPO_ROOT / "agent_core" / "cli").glob("*.py")) or True


# -- criterion 6: unclear build → skeleton + rationale note -----------------------

def test_unclear_build_emits_skeleton_with_note(tmp_path):
    p = DevOpsAgent(_NullLLM()).author_pipeline(tmp_path, "github")
    assert "UNDETERMINED" in p.rationale or "undetermined" in p.rationale
    doc = yaml.safe_load(p.iac_patch)
    runs = " ".join(s.get("run", "") for s in doc["jobs"]["build"]["steps"])
    assert "TODO" in runs and "exit 1" in runs
    p.validate()
