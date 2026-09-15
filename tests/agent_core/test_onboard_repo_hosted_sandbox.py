"""Unit X3 / ADR 0070 §5, `tasks/03` Step 8 — `cmd_onboard_repo`'s hosted worker path runs
the clone/index/docs-bridge span sandboxed and persists progress directly to the DB (no
AGENT_PLATFORM_API_URL/PAT — this is the hosted worker, not the customer runtime).

Since unit G4 (ADR 0135 §2) the baseline sections 01/03/12 are **not** derived per clone
inside that span: onboarding finishes, and the product-scoped derivation then runs once
from stored inputs at the end of the command. The D1/ADR 0048 §4 hard-fail moved with it
(spec phase-d/28 Review Note 4) — it now fails the *derivation*, exit 1, rather than
retroactively failing an onboard that succeeded."""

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

    # unit G4: the product-scoped derivation is the thing that runs now, once, after the
    # onboard — DB-direct and clone-free, so the fixture stubs it at its own module.
    derived_calls = []
    import agent_core.agents.product_import as product_import
    import agent_monitoring.api._helpers as api_helpers

    monkeypatch.setattr(api_helpers, "_resolve_org_product_id", lambda conn, org: "prod-1")
    monkeypatch.setattr(
        product_import,
        "derive_product_sections_from_inputs",
        lambda conn, org, product_id: derived_calls.append((org, product_id))
        or {"product_id": product_id, "sections": []},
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
    assert "derive_baseline" not in steps  # unit G4: no per-clone baseline step
    # the product description was derived exactly once, after the onboard, product-scoped.
    assert derived_calls == [("org-x", "prod-1")]


def test_product_description_derivation_still_hard_fails_without_llm_credentials(tmp_path, monkeypatch):
    """D1 / ADR 0048 §4's hard-fail survived the move off the clone (unit G4, ADR 0135;
    spec phase-d/28 Review Note 4): with no LLM credentials the real, unstubbed
    product-scoped derivation raises and `cmd_onboard_repo` exits 1.

    What changed is only *what* fails. The onboard itself no longer needs a model, so it
    is recorded as `succeeded` with every step done; the derivation that follows it is
    what fails, loudly, rather than best-effort."""
    source = tmp_path / "source"
    _init_source_repo(source)

    # This dev tree's own config/local.json carries a real Fireworks key (for the
    # agent's own use), so the ambient environment always "has credentials" — force the
    # gate `_product_baseline_llm_client` actually checks, independent of what happens to
    # be configured on this machine.
    import agent_core.cli_config as cli_config
    import agent_monitoring.api._helpers as api_helpers

    monkeypatch.setattr(cli_config, "config_has_credentials", lambda config: False)
    monkeypatch.setattr(api_helpers, "_resolve_org_product_id", lambda conn, org: "prod-1")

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
    # unit G4: the onboard itself succeeded — it needs no model any more. The exit code
    # is 1 because the product description could not be derived afterwards.
    assert final["status"] == "succeeded"
    assert final["steps"]["map_built"]["status"] == "done"
    assert final["steps"]["docs_bridge"]["status"] == "done"
