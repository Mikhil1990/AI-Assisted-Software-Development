"""Unit X3 / ADR 0070 §5, `tasks/03` Step 8 — the hosted onboard's clone + map + docs-bridge
span runs inside `agent_core/sandbox.py` as a real subprocess (`_run_materialize_sandboxed` →
the hidden `_onboard-materialize` CLI subcommand → `RepoOnboarder.materialize`)."""

import shutil
import subprocess
from pathlib import Path

import pytest

from agent_core.agents.onboarding import RepoOnboarderError
from agent_core.cli import _run_materialize_sandboxed


def _init_source_repo(repo_root: Path) -> None:
    repo_root.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=repo_root, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo_root, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo_root, check=True)
    (repo_root / "src").mkdir()
    (repo_root / "src" / "app.py").write_text("print('hello')\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo_root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo_root, check=True)


def test_sandboxed_materialize_public_repo_end_to_end(tmp_path):
    source = tmp_path / "source"
    _init_source_repo(source)

    seen = []
    materialized = _run_materialize_sandboxed(
        str(source), "src", None, None, lambda s, st, d: seen.append((s, st, d))
    )
    try:
        assert materialized["map_detail"]["files"] == 1
        assert (materialized["clone_dir"] / "src" / "app.py").is_file()
        assert not materialized["local_checkout"]
        steps = {s for s, _, _ in seen}
        assert steps == {"repo_reachable", "map_built", "product_rules", "docs_bridge"}
        assert all(status == "done" for _, status, _ in seen)
    finally:
        shutil.rmtree(materialized["work_dir"], ignore_errors=True)


def test_sandboxed_materialize_clone_failure_raises_and_relays_progress():
    seen = []
    with pytest.raises(RepoOnboarderError):
        _run_materialize_sandboxed(
            "/nonexistent/not-a-repo", "src", None, None, lambda s, st, d: seen.append((s, st, d))
        )
    assert ("repo_reachable", "error") in {(s, st) for s, st, _ in seen}
