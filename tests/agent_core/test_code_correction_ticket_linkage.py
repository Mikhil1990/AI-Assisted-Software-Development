"""Ticket-key threading into apply_and_propose_patch's branch name and PR body/title
(phase-2/03 task 03 step 4, Verified Decision D6). code_correction.apply_and_propose_patch
is the one function both Feature Build and Code Correction call to open a PR, so this
covers both callers without duplicating fixtures per agent."""

from pathlib import Path

import pytest

from agent_core.agents import code_correction


@pytest.fixture
def repo_root(tmp_path) -> Path:
    root = tmp_path / "repo"
    (root / ".git").mkdir(parents=True)
    return root


def _patch_git_success(monkeypatch, captured_commands):
    def fake_run_command(cmd, cwd):
        captured_commands.append(cmd)
        if cmd[:2] == ["git", "rev-parse"]:
            return 0, "main\n", ""
        if cmd[:3] == ["git", "apply", "--numstat"]:
            return 0, "1\t0\tx\0", ""
        if cmd[0] == "gh":
            return 0, "https://github.com/octo/demo/pull/7\n", ""
        return 0, "", ""

    monkeypatch.setattr(code_correction, "run_command", fake_run_command)
    monkeypatch.setattr(code_correction, "resolve_sandbox_config", lambda repo_root: {})
    monkeypatch.setattr(code_correction, "run_test_command", lambda cmd, cwd, **kw: (0, "ok", ""))


def test_ticket_key_threads_into_branch_name_and_pr(monkeypatch, repo_root):
    captured = []
    _patch_git_success(monkeypatch, captured)

    result = code_correction.apply_and_propose_patch(
        repo_root=repo_root,
        patch="--- a/x\n+++ b/x\n",
        explanation="Adds a guard.",
        test_command=["true"],
        incident_titles="Past outage",
        change_impact_report="(none)",
        ticket_key="ADO-412",
        ticket_url="https://dev.azure.com/acme/Billing/_workitems/edit/412",
    )

    assert result.status == "proposed"
    assert result.branch.startswith("code-correction/ADO-412-")

    pr_create_cmd = next(cmd for cmd in captured if cmd[0] == "gh")
    pr_title = pr_create_cmd[pr_create_cmd.index("--title") + 1]
    pr_body = pr_create_cmd[pr_create_cmd.index("--body") + 1]
    assert pr_title.startswith("[ADO-412] ")
    assert "https://dev.azure.com/acme/Billing/_workitems/edit/412" in pr_body
    assert "ADO-412" in pr_body


def test_no_ticket_key_leaves_branch_and_pr_unchanged(monkeypatch, repo_root):
    captured = []
    _patch_git_success(monkeypatch, captured)

    result = code_correction.apply_and_propose_patch(
        repo_root=repo_root,
        patch="--- a/x\n+++ b/x\n",
        explanation="Adds a guard.",
        test_command=["true"],
        incident_titles="Past outage",
        change_impact_report="(none)",
    )

    assert result.branch.startswith("code-correction/") and "ADO" not in result.branch

    pr_create_cmd = next(cmd for cmd in captured if cmd[0] == "gh")
    pr_title = pr_create_cmd[pr_create_cmd.index("--title") + 1]
    pr_body = pr_create_cmd[pr_create_cmd.index("--body") + 1]
    assert not pr_title.startswith("[")
    assert "Ticket" not in pr_body


def test_ticket_key_sanitized_for_branch_safety(monkeypatch, repo_root):
    captured = []
    _patch_git_success(monkeypatch, captured)

    result = code_correction.apply_and_propose_patch(
        repo_root=repo_root,
        patch="--- a/x\n+++ b/x\n",
        explanation="Adds a guard.",
        test_command=["true"],
        incident_titles="Past outage",
        change_impact_report="(none)",
        ticket_key="PROJ/BOARD 412",
        ticket_url="https://dev.azure.com/acme/Billing/_workitems/edit/412",
    )

    assert " " not in result.branch and "/" not in result.branch.split("code-correction/", 1)[1]
