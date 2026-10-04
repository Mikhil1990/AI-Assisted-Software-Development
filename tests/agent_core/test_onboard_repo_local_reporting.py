"""Unit R19 (ADR 0149, spec phase-d/30 `tasks/04`) — there is no more local runtime: the
`AGENT_PLATFORM_API_URL`/`AGENT_PLATFORM_PAT`-gated HTTP-report/spool path this suite used
to exercise (unit X3 / ADR 0070 §4) is deleted outright, not folded into the DB-direct
path under a new name (Review Note 6). Onboarding always persists directly to the hosted
DB now, whether or not those env vars are set."""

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
    )
    defaults.update(overrides)
    return argparse.Namespace(**defaults)


@pytest.fixture(autouse=True)
def _tmp_doc_mirror_spool(tmp_path, monkeypatch):
    # The docs-mirror step still spools on a failed post; with the fake host below that wrote
    # `conn-1` records into the real ~/.agent-platform spool on every run (2026-10-04).
    from agent_core.cli import onboard, reporting

    for module in (onboard, reporting):
        monkeypatch.setattr(module, "DOC_MIRROR_SPOOL_PATH", tmp_path / "spool" / "docs-mirror.jsonl")
        monkeypatch.setattr(module, "DOC_MIRROR_REJECTED_SPOOL_PATH", tmp_path / "spool" / "docs-mirror.rejected.jsonl")


@pytest.fixture(autouse=True)
def _stub_understanding(monkeypatch):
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
    # deciding to run the cross-repo pass. `test_onboard_persists_directly_to_db_
    # regardless_of_env_vars`'s `_FakeConn` supports only the calls this suite already
    # stubbed; stubbing this too keeps that test's own point unchanged rather than
    # growing `_FakeConn` a real `execute()`. `all_read: False` means no pass runs,
    # matching this suite's existing `derive_product_sections_from_inputs` stub never
    # being asked to do anything either.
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


def test_onboard_repo_has_no_flush_only_flag(monkeypatch, capsys):
    """`onboard-repo --flush-only` used to flush the (now-deleted) onboarding-state
    spool; the flag itself is removed rather than left as a no-op (Review Note 6)."""
    monkeypatch.setattr("sys.argv", ["agent-cli", "onboard-repo", "--repo-path", ".", "--flush-only"])
    with pytest.raises(SystemExit):
        cli.main()
    assert "unrecognized arguments" in capsys.readouterr().err


def test_onboard_persists_directly_to_db_regardless_of_env_vars(tmp_path, monkeypatch):
    """Unit R19 (ADR 0149, Review Note 6): `AGENT_PLATFORM_API_URL`/`AGENT_PLATFORM_PAT`
    no longer select a reporting path — there is only the hosted-worker DB-direct sink,
    whether or not those env vars happen to be set."""
    checkout = tmp_path / "checkout"
    _init_source_repo(checkout)

    monkeypatch.setenv("AGENT_PLATFORM_API_URL", "https://hosted.example.test")
    monkeypatch.setenv("AGENT_PLATFORM_PAT", "pat-123")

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


def test_hosted_worker_no_env_vars_persists_directly_to_db(tmp_path, monkeypatch):
    """The env vars absent entirely ⇒ the same DB-direct sink — unchanged from before
    this task."""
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
