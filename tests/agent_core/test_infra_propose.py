"""unit R7 (spec phase-b/22) tasks/01 — `ChangeProposal` + `agent-cli infra-propose`.

Acceptance criteria 1–3, 5, 7. The hosted-side gate (criteria 4, 6) is
`tests/agent_monitoring/test_cloud_proposals.py`.
"""

import json
import re
from pathlib import Path

import pytest

from agent_core import cli
from agent_core.agents.infrastructure import InfrastructureAgent
from agent_core.cloud_ops.proposal import (
    ChangeProposal,
    ExpectedCheck,
    ProposalValidationError,
    ProposedCommand,
)

_CANNED = ChangeProposal(
    summary="add a Storage account 'applogs' with 30-day retention",
    rationale="No log-archival account exists in the inventory.",
    risk="Creating a new account is low-risk; no existing resource is touched.",
    risk_level="low",
    commands=[
        ProposedCommand(
            cloud="azure",
            argv=["az", "storage", "account", "create", "--name", "applogs", "-g", "rg"],
            purpose="create the account",
        )
    ],
    expected_check=[
        ExpectedCheck(argv=["az", "storage", "account", "show", "--name", "applogs"], expect="applogs")
    ],
    rollback="az storage account delete --name applogs -g rg",
)


# -- criterion 3: validate() --------------------------------------------------------------

def test_validate_rejects_shell_string_command():
    bad = ChangeProposal(
        summary="x", rationale="y", risk="z",
        commands=[ProposedCommand(cloud="azure", argv="az storage account create ...")],  # type: ignore[arg-type]
        expected_check=[ExpectedCheck(argv=["az", "x", "show"], expect="ok")],
    )
    with pytest.raises(ProposalValidationError):
        bad.validate()


def test_validate_rejects_non_cloud_cli_first_token():
    bad = ChangeProposal(
        summary="x", rationale="y", risk="z",
        commands=[ProposedCommand(cloud="azure", argv=["rm", "-rf", "/"])],
        expected_check=[ExpectedCheck(argv=["az", "x", "show"], expect="ok")],
    )
    with pytest.raises(ProposalValidationError):
        bad.validate()


def test_validate_requires_an_expected_check_when_there_are_commands():
    bad = ChangeProposal(
        summary="x", rationale="y", risk="z",
        commands=[ProposedCommand(cloud="azure", argv=["az", "x", "create"])],
    )
    with pytest.raises(ProposalValidationError):
        bad.validate()


def test_valid_proposal_round_trips_json_and_markdown():
    _CANNED.validate()
    restored = ChangeProposal.from_dict(json.loads(_CANNED.to_json()))
    assert restored.commands[0].argv == _CANNED.commands[0].argv
    md = _CANNED.to_markdown()
    assert "az storage account create" in md
    assert "az storage account show" in md  # expected_check rendered


# -- criterion 5: no mutating call in cloud_ops or the propose method --------------------

_MUT = re.compile(
    r"subprocess|os\.system|Popen|shell=True|boto3.*(create|update|delete)"
    r"|\baz \b|\bgcloud \b|\baws \b"
)


def test_propose_change_method_issues_no_mutating_call():
    src = Path(InfrastructureAgent.__module__.replace(".", "/") + ".py")
    text = (Path(cli.__file__).parent.parent / "agents" / "infrastructure.py").read_text(encoding="utf-8")
    assert not _MUT.search(text)


# -- criteria 1 & 2: infra-propose --dry-run, IaC-declared vs click-ops -----------------

class _Args:
    def __init__(self, **kw):
        self.cloud = "azure"
        self.change = "add a Storage account 'applogs'"
        self.repo_path = "."
        self.open_pr = False
        self.dry_run = True
        self.subscription_id = None
        self.resource_group = None
        self.region = None
        self.key_vault_uri = None
        # unit D13 (ADR 0103 §6, VD11): infra-propose now requires a signed
        # 'deployment_view' packet; require_admitted_packet is stubbed by _stub_agent.
        self.packet_id = "pkt-deployment-view-1"
        self.__dict__.update(kw)


def _stub_agent(monkeypatch, proposal=_CANNED):
    monkeypatch.setattr(InfrastructureAgent, "propose_change", lambda self, ctx: proposal)
    monkeypatch.setattr(cli.infra, "build_llm_client", lambda cfg: object())
    # no live inventory in a test
    monkeypatch.setattr(cli.infra, "run_live_inventory", lambda te: (_ for _ in ()).throw(ValueError("no creds")))
    # unit D13: stub the admission check itself (transport-level coverage is
    # tests/agent_core/test_packet_admission.py's job, not this file's).
    import agent_core.packet_admission as pa
    monkeypatch.setattr(pa, "require_admitted_packet", lambda *a, **k: None)


def test_dry_run_prints_full_proposal_no_hosted_call(monkeypatch, tmp_path, capsys):
    _stub_agent(monkeypatch)
    called = []
    monkeypatch.setattr(
        "agent_core.hosted_client.post_cloud_proposal",
        lambda *a, **k: called.append(1) or "p1",
    )
    rc = cli.cmd_infra_propose(_Args(repo_path=str(tmp_path), dry_run=True))
    out = capsys.readouterr().out
    assert rc == 0
    assert not called
    assert "applogs" in out and "low" in out and "az storage account create" in out
    assert "Rollback" in out and "az storage account show" in out


def test_iac_declared_fixture_gets_a_patch(monkeypatch, tmp_path, capsys):
    (tmp_path / "infra").mkdir()
    (tmp_path / "infra" / "main.bicep").write_text(
        "resource applogs 'Microsoft.Storage/storageAccounts@2023-01-01' = {\n  name: 'applogs'\n}\n"
    )
    _stub_agent(monkeypatch)
    rc = cli.cmd_infra_propose(_Args(repo_path=str(tmp_path), dry_run=True))
    out = capsys.readouterr().out
    assert rc == 0
    assert "IaC patch" in out  # a patch hunk against the fixture's template


def test_clickops_fixture_gets_commands_only(monkeypatch, tmp_path, capsys):
    _stub_agent(monkeypatch)  # tmp_path has no bicep/tf
    rc = cli.cmd_infra_propose(_Args(repo_path=str(tmp_path), dry_run=True))
    out = capsys.readouterr().out
    assert rc == 0
    assert "IaC patch" not in out


# -- criterion 7: --open-pr uses github_pr.open_draft_pr with draft on a fresh branch ---

def test_open_pr_opens_a_draft_on_a_fresh_branch(monkeypatch, tmp_path):
    (tmp_path / "infra").mkdir()
    (tmp_path / "infra" / "main.bicep").write_text("name: 'applogs'\n")
    _stub_agent(monkeypatch)
    calls = []

    def fake_runner(argv, cwd):
        calls.append(argv)
        return 0, "https://github.com/o/r/pull/1", ""

    import agent_core.integrations.github_pr as ghpr
    monkeypatch.setattr(ghpr, "_default_runner", fake_runner)
    monkeypatch.setattr("agent_core.hosted_client.post_cloud_proposal", lambda *a, **k: "p1")
    monkeypatch.setenv("AGENT_PLATFORM_API_URL", "http://x")
    monkeypatch.setenv("AGENT_PLATFORM_PAT", "pat")

    rc = cli.cmd_infra_propose(_Args(repo_path=str(tmp_path), open_pr=True, dry_run=False))
    assert rc == 0
    checkout = next(c for c in calls if c[:2] == ["git", "checkout"])
    assert checkout[2] == "-b" and checkout[3].startswith("cloud-ops")
    pr = next(c for c in calls if c[:3] == ["gh", "pr", "create"])
    assert "--draft" in pr
    # never a push to main / an existing branch
    push = next(c for c in calls if c[:2] == ["git", "push"])
    assert push[-1] == checkout[3]
