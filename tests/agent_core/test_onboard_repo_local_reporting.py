"""Unit X3 / ADR 0070 §4, `tasks/03` Step 5 — a local runtime (AGENT_PLATFORM_API_URL +
AGENT_PLATFORM_PAT set, no DB access) reports onboarding progress over HTTP, fail-open to
a spool when the hosted API is unreachable; `--flush-only` delivers the spool later."""

import argparse
import json
import subprocess
from pathlib import Path

import pytest

from agent_core import cli
from agent_core.hosted_client import HostedClientError


def _init_source_repo(repo_root: Path) -> None:
    repo_root.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=repo_root, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo_root, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo_root, check=True)
    (repo_root / "app.py").write_text("print('hello')\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo_root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo_root, check=True)


def _onboard_args(checkout: Path, **overrides):
    defaults = dict(
        repo_url=None,
        repo_path=str(checkout),
        scan_root=".",
        org_id="org-x",
        connection_id="conn-1",
        initiated_by=None,
        flush_only=False,
    )
    defaults.update(overrides)
    return argparse.Namespace(**defaults)


@pytest.fixture(autouse=True)
def _isolated_spool(tmp_path, monkeypatch):
    monkeypatch.setattr(cli.onboard, "ONBOARDING_STATE_SPOOL_PATH", tmp_path / "onboarding-state.jsonl")
    # Gap G4 (ADR 0135 §2) deleted `_derive_onboarding_baseline_sections`; the product
    # sections are derived DB-direct at the end of `cmd_onboard_repo` instead, and that is
    # what this suite stubs out. Imported lazily inside the command, so patching the
    # module attribute is what reaches it.
    from agent_core.agents import product_import
    from agent_monitoring.api import _helpers

    monkeypatch.setattr(_helpers, "_resolve_org_product_id", lambda conn, org_id: "prod-1")
    monkeypatch.setattr(
        product_import, "derive_product_sections_from_inputs", lambda conn, org_id, product_id, **_kw: {}
    )
    # Unit U3 tasks/04 (ADR 0141 §3, VD12): the DB-direct post-persist branch now also
    # asks `repos_readiness` whether this `first_read` completed VD2's `all_read` before
    # deciding to run the cross-repo pass. `test_hosted_worker_no_pat_env_persists_
    # directly_to_db`'s `_FakeConn` supports only the calls this suite already stubbed;
    # stubbing this too keeps that test's own point (the `report_over_http` gate, not
    # the understanding trigger) unchanged rather than growing `_FakeConn` a real
    # `execute()`. `all_read: False` means no pass runs, matching this suite's existing
    # `derive_product_sections_from_inputs` stub never being asked to do anything either.
    monkeypatch.setattr(
        _helpers, "repos_readiness",
        lambda conn, org_id: {"declared": None, "connected": 0, "read": 0, "all_read": False},
    )

    def fake_generate_map(self, clone_dir: Path, scan_root: str, **_kwargs) -> Path:
        map_path = clone_dir / "codebase-map.json"
        map_path.write_text(
            json.dumps({"files": [{"path": "app.py"}], "edges": [], "endpoints": [], "entities": []}),
            encoding="utf-8",
        )
        return map_path

    from agent_core.agents.onboarding import RepoOnboarder

    monkeypatch.setattr(RepoOnboarder, "_generate_map", fake_generate_map)


def test_hosted_api_unreachable_spools_and_exits_zero_then_flush_only_delivers(tmp_path, monkeypatch, capsys):
    checkout = tmp_path / "checkout"
    _init_source_repo(checkout)

    monkeypatch.setenv("AGENT_PLATFORM_API_URL", "https://hosted.example.test")
    monkeypatch.setenv("AGENT_PLATFORM_PAT", "pat-123")

    posted = []

    def failing_post(org_id, repo_id, state, *, api_url, pat, timeout=10.0):
        raise HostedClientError("could not reach hosted.example.test")

    monkeypatch.setattr("agent_core.hosted_client.post_onboarding_state", failing_post)

    rc = cli.cmd_onboard_repo(_onboard_args(checkout))
    assert rc == 0

    lines = cli._spool_lines(cli.onboard.ONBOARDING_STATE_SPOOL_PATH)
    assert len(lines) >= 1
    last = json.loads(lines[-1])
    assert last["org_id"] == "org-x"
    assert last["repo_id"] == "conn-1"
    assert last["onboarding_state"]["status"] == "succeeded"

    def succeeding_post(org_id, repo_id, state, *, api_url, pat, timeout=10.0):
        posted.append((org_id, repo_id, state))

    monkeypatch.setattr("agent_core.hosted_client.post_onboarding_state", succeeding_post)

    rc = cli.cmd_onboard_repo(_onboard_args(checkout, flush_only=True))
    assert rc == 0
    assert len(posted) >= 1
    assert cli._spool_lines(cli.onboard.ONBOARDING_STATE_SPOOL_PATH) == []


def test_reachable_hosted_api_reports_directly_no_spool(tmp_path, monkeypatch):
    checkout = tmp_path / "checkout"
    _init_source_repo(checkout)

    monkeypatch.setenv("AGENT_PLATFORM_API_URL", "https://hosted.example.test")
    monkeypatch.setenv("AGENT_PLATFORM_PAT", "pat-123")

    posted = []

    def succeeding_post(org_id, repo_id, state, *, api_url, pat, timeout=10.0):
        posted.append((org_id, repo_id, dict(state)))

    monkeypatch.setattr("agent_core.hosted_client.post_onboarding_state", succeeding_post)

    rc = cli.cmd_onboard_repo(_onboard_args(checkout))

    assert rc == 0
    assert cli._spool_lines(cli.onboard.ONBOARDING_STATE_SPOOL_PATH) == []
    assert posted, "expected at least one direct HTTP report"
    assert posted[-1][2]["status"] == "succeeded"


def test_hosted_worker_no_pat_env_persists_directly_to_db(tmp_path, monkeypatch):
    """No AGENT_PLATFORM_API_URL/PAT ⇒ the hosted-worker sink (direct DB write) is used,
    unchanged from before this task — regression guard for report_over_http gating."""
    checkout = tmp_path / "checkout"
    _init_source_repo(checkout)
    monkeypatch.delenv("AGENT_PLATFORM_API_URL", raising=False)
    monkeypatch.delenv("AGENT_PLATFORM_PAT", raising=False)

    calls = []

    class _FakeConn:
        def close(self):
            pass

    monkeypatch.setattr(cli.monitoring_db, "get_connection", lambda: _FakeConn())
    monkeypatch.setattr(cli.monitoring_db, "get_repo_connection", lambda conn, org, cid: None)
    monkeypatch.setattr(
        cli.monitoring_db,
        "update_repo_connection_onboarding_state",
        lambda conn, org, cid, state: calls.append((org, cid, json.loads(state))),
    )
    monkeypatch.setattr(cli.monitoring_db, "record_repo_connection_reindexed", lambda conn, org, cid: None)
    monkeypatch.setattr(cli.monitoring_db, "set_repo_connection_default_branch_if_empty", lambda conn, org, cid, branch: True)

    rc = cli.cmd_onboard_repo(_onboard_args(checkout))

    assert rc == 0
    assert calls, "expected direct DB persistence"
    assert calls[-1][2]["status"] == "succeeded"
