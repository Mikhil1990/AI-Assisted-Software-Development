import json
import subprocess
from pathlib import Path

import pytest

from agent_core.agents.onboarding import RepoOnboarder, RepoOnboarderError


def _init_source_repo(repo_root: Path) -> None:
    repo_root.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=repo_root, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo_root, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo_root, check=True)
    (repo_root / "app.py").write_text("print('hello')\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo_root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo_root, check=True)


def test_run_clones_indexes_and_cleans_up(tmp_path, monkeypatch):
    source_repo = tmp_path / "source"
    _init_source_repo(source_repo)

    seen_clone_dirs = []

    def fake_generate_map(self, clone_dir: Path, scan_root: str, **_kwargs) -> Path:
        # Real clone must have happened before map generation is attempted.
        assert (clone_dir / "app.py").is_file()
        seen_clone_dirs.append(clone_dir)
        map_path = clone_dir / "codebase-map.json"
        map_path.write_text(json.dumps({
            "files": [{"path": "app.py"}],
            "edges": [],
            "endpoints": [],
            "entities": [],
        }), encoding="utf-8")
        return map_path

    monkeypatch.setattr(RepoOnboarder, "_generate_map", fake_generate_map)

    result = RepoOnboarder().run(repo_url=str(source_repo), scan_root=".")

    assert result["files"] == 1
    assert result["edges"] == 0
    assert result["repo_url"] == str(source_repo)
    assert result["codebase_map"]["files"] == [{"path": "app.py"}]

    # Ephemeral: nothing left behind after the run, win or fail.
    assert len(seen_clone_dirs) == 1
    assert not seen_clone_dirs[0].exists()


def test_run_cleans_up_on_map_generation_failure(tmp_path, monkeypatch):
    source_repo = tmp_path / "source"
    _init_source_repo(source_repo)

    seen_clone_dirs = []

    def failing_generate_map(self, clone_dir: Path, scan_root: str, **_kwargs) -> Path:
        seen_clone_dirs.append(clone_dir)
        raise RepoOnboarderError("indexing failed")

    monkeypatch.setattr(RepoOnboarder, "_generate_map", failing_generate_map)

    with pytest.raises(RepoOnboarderError):
        RepoOnboarder().run(repo_url=str(source_repo), scan_root=".")

    assert not seen_clone_dirs[0].exists()


def test_run_raises_on_clone_failure():
    with pytest.raises(RepoOnboarderError):
        RepoOnboarder().run(repo_url="/nonexistent/not-a-repo", scan_root=".")


def test_run_with_repo_path_skips_clone_and_does_not_delete_checkout(tmp_path, monkeypatch):
    """Unit X3 / ADR 0070 §4 — `--repo-path` onboards an existing local checkout: no
    clone, and the checkout survives the run (unlike an ephemeral clone dir)."""
    checkout = tmp_path / "checkout"
    _init_source_repo(checkout)

    def fake_generate_map(self, clone_dir: Path, scan_root: str, **_kwargs) -> Path:
        assert clone_dir == checkout.resolve()
        map_path = clone_dir / "codebase-map.json"
        map_path.write_text(
            json.dumps({"files": [{"path": "app.py"}], "edges": [], "endpoints": [], "entities": []}),
            encoding="utf-8",
        )
        return map_path

    monkeypatch.setattr(RepoOnboarder, "_generate_map", fake_generate_map)

    seen = []

    def on_progress(step, status, detail):
        seen.append((step, status, detail))

    result = RepoOnboarder().run(repo_path=str(checkout), scan_root=".", on_progress=on_progress)

    assert result["local_checkout"] is True
    assert result["repo_url"] == str(checkout.resolve())
    assert (checkout / "app.py").exists(), "the checkout must not be deleted"
    assert (checkout / ".git").exists(), "not even the .git dir"
    branch = subprocess.run(
        ["git", "symbolic-ref", "--short", "HEAD"], cwd=checkout, capture_output=True, text=True, check=True
    ).stdout.strip()
    assert ("repo_reachable", "done", {"local_checkout": True, "default_branch": branch}) in seen


def test_run_with_repo_path_and_no_repo_url_or_repo_path_raises():
    with pytest.raises(RepoOnboarderError):
        RepoOnboarder().run()


def test_run_with_nonexistent_repo_path_raises(tmp_path):
    with pytest.raises(RepoOnboarderError):
        RepoOnboarder().run(repo_path=str(tmp_path / "does-not-exist"), scan_root=".")
