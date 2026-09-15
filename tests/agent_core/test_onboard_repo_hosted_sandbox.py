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
    # Unit U3 tasks/04 (ADR 0141 §3, VD12) — updated, named here (K7): a single onboard no
    # longer derives unconditionally. With `expected_repo_count` unset (this test's
    # `get_org_runtime_config` stub returns `None`), `repos_readiness`'s `all_read` is
    # structurally always `False` (VD2: `declared is not None` is the first term), so
    # `--trigger first_read` (the derived default for a first-ever connection) never
    # reaches the cross-repo pass or the derivation this run. Stubbing `repos_readiness`
    # directly, rather than growing `_FakeConn` a real `execute()` for
    # `list_repo_connections`, keeps this test's point (the sandboxed span + direct-DB
    # persistence) unchanged.
    monkeypatch.setattr(
        api_helpers, "repos_readiness",
        lambda conn, org: {"declared": None, "connected": 1, "read": 1, "all_read": False},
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
    # Unit U3 tasks/04 — updated, named here (K7): no admin has declared how many repos
    # make this product, so `all_read` can never be true and this run's `first_read`
    # never continues into the cross-repo pass + derivation (was unconditional pre-U3).
    assert derived_calls == []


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
    # gate the check actually reads, independent of what happens to be configured on
    # this machine. Unit U3 tasks/04 (ADR 0141 §3, VD12) — updated, named here (K7): the
    # hard-fail moved from `product_import._product_baseline_llm_client` (which re-read
    # `cli_config.config_has_credentials` via a fresh local import every call) into
    # `onboard.run_understanding`, which reads `onboard.py`'s own top-level-bound
    # `config_has_credentials` instead — patching `cli_config`'s copy no longer reaches
    # it, since a `from x import y` binding does not follow later changes to `x.y`.
    import agent_monitoring.api._helpers as api_helpers

    monkeypatch.setattr(cli.onboard, "config_has_credentials", lambda config: False)
    monkeypatch.setattr(api_helpers, "_resolve_org_product_id", lambda conn, org: "prod-1")
    # Unlike the sibling test above, this one needs `run_understanding` to actually run
    # (moment="cross_repo") so its credential check is the thing that raises — declare
    # this the product's one and only repo so `all_read` is true the moment it is read.
    monkeypatch.setattr(
        api_helpers, "repos_readiness",
        lambda conn, org: {"declared": 1, "connected": 1, "read": 1, "all_read": True},
    )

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
