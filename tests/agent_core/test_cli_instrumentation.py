import argparse
import subprocess
from pathlib import Path

import pytest

from agent_core import cli
from agent_monitoring import db


class _StubConfig:
    model = "stub-model"


class StubLLMClient:
    """Minimal LLMClient stub — returns canned text, never calls a real API."""

    def __init__(self, response: str = "Stub report body."):
        self.config = _StubConfig()
        self.response = response

    def call(self, system_prompt: str, user_content: str) -> str:
        return self.response


def _init_repo(repo_root: Path) -> None:
    repo_root.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=repo_root, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo_root, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo_root, check=True)
    (repo_root / "app.py").write_text("print('hello')\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo_root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo_root, check=True)
    (repo_root / "app.py").write_text("print('hello world')\n", encoding="utf-8")


@pytest.fixture
def monitoring_paths(tmp_path, monkeypatch):
    history_path = tmp_path / "history.jsonl"
    db_path = tmp_path / "monitoring.db"
    monkeypatch.setenv("AGENT_HISTORY_PATH", str(history_path))
    monkeypatch.setenv("AGENT_MONITORING_DB_PATH", str(db_path))
    return history_path, db_path


def test_cmd_impact_records_a_succeeded_run(tmp_path, monkeypatch, monitoring_paths):
    _, db_path = monitoring_paths
    repo_root = tmp_path / "repo"
    _init_repo(repo_root)

    monkeypatch.setattr(cli.impact, "build_llm_client", lambda config: StubLLMClient("## Impact\nLooks fine."))

    args = argparse.Namespace(
        local=True,
        base="main",
        head=None,
        pr=None,
        dry_run=False,
        repo_path=str(repo_root),
        output="impact-report.md",
    )

    exit_code = cli.cmd_impact(args)

    assert exit_code == 0
    conn = db.get_connection(db_path)
    try:
        runs = db.list_runs(conn, "local")
    finally:
        conn.close()
    assert len(runs) == 1
    assert runs[0]["action"] == "impact"
    assert runs[0]["status"] == "succeeded"


def test_cmd_impact_records_a_failed_run_on_agent_error(tmp_path, monkeypatch, monitoring_paths):
    _, db_path = monitoring_paths
    repo_root = tmp_path / "repo"
    _init_repo(repo_root)

    class ExplodingClient(StubLLMClient):
        def call(self, system_prompt: str, user_content: str) -> str:
            raise RuntimeError("LLM unavailable")

    monkeypatch.setattr(cli.impact, "build_llm_client", lambda config: ExplodingClient())

    args = argparse.Namespace(
        local=True,
        base="main",
        head=None,
        pr=None,
        dry_run=False,
        repo_path=str(repo_root),
        output="impact-report.md",
    )

    with pytest.raises(RuntimeError):
        cli.cmd_impact(args)

    conn = db.get_connection(db_path)
    try:
        runs = db.list_runs(conn, "local")
    finally:
        conn.close()
    assert len(runs) == 1
    assert runs[0]["status"] == "failed"
    assert "LLM unavailable" in runs[0]["error"]


