"""Unit X3 / ADR 0070 §5, `tasks/03` Step 8 — `cmd_onboard_repo`'s hosted worker path runs
the clone/index/docs-bridge span sandboxed, persists progress directly to the DB (no
AGENT_PLATFORM_API_URL/PAT — this is the hosted worker, not the customer runtime), and
still runs baseline derivation afterwards, unsandboxed, with the D1/ADR 0048 hard-fail
unchanged."""

import argparse
import json
import subprocess
from pathlib import Path

import pytest

from agent_core import cli


def _init_source_repo(repo_root: Path) -> None:
    repo_root.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=repo_root, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo_root, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo_root, check=True)
    (repo_root / "src").mkdir()
    (repo_root / "src" / "app.py").write_text("print('hello')\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo_root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo_root, check=True)


class _FakeConn:
    def close(self):
        pass


def _hosted_args(source: Path):
    return argparse.Namespace(
        repo_url=str(source),
        repo_path=None,
        scan_root="src",
        org_id="org-x",
        connection_id="conn-1",
        initiated_by=None,
        flush_only=False,
    )


@pytest.fixture(autouse=True)
def _no_ambient_platform_env(monkeypatch):
    # Hosted-worker context: no AGENT_PLATFORM_API_URL/PAT (those mean "customer runtime").
    monkeypatch.delenv("AGENT_PLATFORM_API_URL", raising=False)
    monkeypatch.delenv("AGENT_PLATFORM_PAT", raising=False)


def test_hosted_connection_onboards_via_sandbox_and_persists_every_step_done(tmp_path, monkeypatch):
    source = tmp_path / "source"
    _init_source_repo(source)

    persisted_states = []

    monkeypatch.setattr(cli.monitoring_db, "get_connection", lambda: _FakeConn())
    monkeypatch.setattr(
        cli.monitoring_db,
        "get_repo_connection",
        lambda conn, org, cid: {
            "id": cid, "org_id": org, "provider": "generic",
            "remote_url": str(source), "execution_mode": "hosted",
            "repo_profile": None,
        },
    )
    monkeypatch.setattr(
        cli.monitoring_db,
        "update_repo_connection_onboarding_state",
        lambda conn, org, cid, state: persisted_states.append(json.loads(state)),
    )
    monkeypatch.setattr(cli.monitoring_db, "record_repo_connection_reindexed", lambda conn, org, cid: None)
    monkeypatch.setattr(cli.monitoring_db, "get_org_runtime_config", lambda conn, org: None)
    monkeypatch.setattr(cli.monitoring_db, "set_repo_connection_default_branch_if_empty", lambda conn, org, cid, branch: True)

    derived_calls = []
    monkeypatch.setattr(
        cli.onboard,
        "_derive_onboarding_baseline_sections",
        lambda clone_dir, codebase_map, connection_id, org_id=None: derived_calls.append(
            (clone_dir, len(codebase_map.get("files", [])))
        )
        or {"sections": ["01", "03", "12"]},
    )

    rc = cli.cmd_onboard_repo(_hosted_args(source))

    assert rc == 0
    assert persisted_states, "expected onboarding_state to be persisted directly to the DB"
    final = persisted_states[-1]
    assert final["status"] == "succeeded"
    steps = final["steps"]
    assert steps["repo_reachable"]["status"] == "done"
    assert steps["map_built"]["status"] == "done"
    assert steps["repo_profile"]["status"] == "done"
    assert steps["docs_bridge"]["status"] == "done"
    assert steps["derive_baseline"]["status"] == "done"
    # derivation ran on the already-materialised map, after the sandboxed span (unit X3
    # reordering — docs_bridge before derive_baseline, not the other way round as before).
    assert len(derived_calls) == 1
    assert derived_calls[0][1] == 1  # one file in the map


def test_hosted_connection_derive_baseline_still_hard_fails_without_llm_credentials(tmp_path, monkeypatch):
    """D1 / ADR 0048 §4's hard-fail is unchanged by the sandbox restructure (Review Note 6):
    a real (unstubbed) `_derive_onboarding_baseline_sections` still raises with no LLM
    credentials configured, and that failure still fails the whole onboard."""
    source = tmp_path / "source"
    _init_source_repo(source)

    # This dev tree's own config/local.json carries a real Fireworks key (for the
    # agent's own use), so the ambient environment always "has credentials" — force the
    # gate `_derive_onboarding_baseline_sections` actually checks, independent of what
    # happens to be configured on this machine.
    monkeypatch.setattr(cli.onboard, "config_has_credentials", lambda config: False)

    persisted_states = []
    monkeypatch.setattr(cli.monitoring_db, "get_connection", lambda: _FakeConn())
    monkeypatch.setattr(
        cli.monitoring_db,
        "get_repo_connection",
        lambda conn, org, cid: {
            "id": cid, "org_id": org, "provider": "generic",
            "remote_url": str(source), "execution_mode": "hosted",
            "repo_profile": None,
        },
    )
    monkeypatch.setattr(
        cli.monitoring_db,
        "update_repo_connection_onboarding_state",
        lambda conn, org, cid, state: persisted_states.append(json.loads(state)),
    )
    monkeypatch.setattr(cli.monitoring_db, "record_repo_connection_reindexed", lambda conn, org, cid: None)
    monkeypatch.setattr(cli.monitoring_db, "get_org_runtime_config", lambda conn, org: None)
    monkeypatch.setattr(cli.monitoring_db, "set_repo_connection_default_branch_if_empty", lambda conn, org, cid, branch: True)

    rc = cli.cmd_onboard_repo(_hosted_args(source))

    assert rc == 1
    assert persisted_states
    final = persisted_states[-1]
    assert final["status"] == "failed"
    assert "LLM" in final["error"] or "credentials" in final["error"]
    # the map/docs-bridge span itself still completed under the sandbox before derivation
    # failed — the hard-fail didn't prevent materialization.
    assert final["steps"]["map_built"]["status"] == "done"
    assert final["steps"]["docs_bridge"]["status"] == "done"
