import argparse
import json
import subprocess
from pathlib import Path

from agent_core import cli


def _init_repo(repo_root: Path) -> None:
    repo_root.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=repo_root, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo_root, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo_root, check=True)
    (repo_root / "app.py").write_text("print('hello')\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo_root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo_root, check=True)
    (repo_root / "app.py").write_text("print('hello world')\n", encoding="utf-8")


def test_cmd_context_prints_diff_pu_and_incidents(tmp_path, capsys):
    repo_root = tmp_path / "repo"
    _init_repo(repo_root)
    incidents_dir = repo_root / "incidents"
    incidents_dir.mkdir()
    (incidents_dir / "outage.md").write_text(
        "---\ntitle: Payment retry outage\nfiles:\n  - app.py\n---\n# Outage\n",
        encoding="utf-8",
    )

    args = argparse.Namespace(local=True, base="main", head=None, pr=None, repo_path=str(repo_root), output=None)
    exit_code = cli.cmd_context(args)
    assert exit_code == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["modified_files"] == ["app.py"]
    assert "hello world" in payload["git_diff"]
    assert payload["product_understanding"]["modified_files"] == ["app.py"]
    assert len(payload["past_incidents"]) == 1
    assert payload["past_incidents"][0]["title"] == "Payment retry outage"


def test_cmd_context_writes_output_file(tmp_path):
    repo_root = tmp_path / "repo"
    _init_repo(repo_root)

    args = argparse.Namespace(
        local=True, base="main", head=None, pr=None, repo_path=str(repo_root), output="ctx.json"
    )
    exit_code = cli.cmd_context(args)
    assert exit_code == 0

    written = json.loads((repo_root / "ctx.json").read_text(encoding="utf-8"))
    assert written["modified_files"] == ["app.py"]


def test_cmd_context_no_diff_returns_zero_with_help(tmp_path, capsys):
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo_root, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo_root, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo_root, check=True)
    (repo_root / "app.py").write_text("print('hello')\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo_root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo_root, check=True)

    args = argparse.Namespace(local=True, base="main", head=None, pr=None, repo_path=str(repo_root), output=None)
    exit_code = cli.cmd_context(args)
    assert exit_code == 0
    assert "No modified files found" in capsys.readouterr().out


def test_cmd_apply_patch_applies_commits_and_fails_push_without_remote(tmp_path, capsys):
    repo_root = tmp_path / "repo"
    _init_repo(repo_root)
    subprocess.run(["git", "commit", "-aqm", "wip"], cwd=repo_root, check=True)

    patch_file = tmp_path / "patch.diff"
    patch_file.write_text(
        "--- a/app.py\n+++ b/app.py\n@@ -1 +1,2 @@\n print('hello world')\n+print('safeguard')\n",
        encoding="utf-8",
    )
    explanation_file = tmp_path / "explanation.txt"
    explanation_file.write_text("adds a safeguard", encoding="utf-8")

    args = argparse.Namespace(
        repo_path=str(repo_root),
        patch_file=str(patch_file),
        test_command=["true"],
        explanation_file=str(explanation_file),
        impact_report_file=None,
        incident_titles="Payment retry outage",
        branch_prefix="code-correction",
    )
    exit_code = cli.cmd_apply_patch(args)

    # No `origin` remote in this throwaway repo, so push fails — that's the expected
    # outcome here, not a test bug; it proves apply+commit ran and push/PR is where it stops.
    assert exit_code == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "apply_failed"
    assert payload["tests_passed"] is True
    assert "Push failed" in payload["detail"]

    log = subprocess.run(
        ["git", "log", "--all", "--oneline"], cwd=repo_root, check=True, capture_output=True, text=True
    ).stdout
    assert "code-correction: safeguard for Payment retry outage" in log


def test_cmd_apply_patch_bad_patch_returns_apply_failed(tmp_path, capsys):
    repo_root = tmp_path / "repo"
    _init_repo(repo_root)
    subprocess.run(["git", "commit", "-aqm", "wip"], cwd=repo_root, check=True)

    patch_file = tmp_path / "patch.diff"
    patch_file.write_text(
        "--- a/does-not-exist.py\n+++ b/does-not-exist.py\n@@ -1 +1,2 @@\n old\n+new\n",
        encoding="utf-8",
    )

    args = argparse.Namespace(
        repo_path=str(repo_root),
        patch_file=str(patch_file),
        test_command=["true"],
        explanation_file=None,
        impact_report_file=None,
        incident_titles=None,
        branch_prefix="code-correction",
    )
    exit_code = cli.cmd_apply_patch(args)

    assert exit_code == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "apply_failed"
    assert "apply" in payload["detail"].lower()
