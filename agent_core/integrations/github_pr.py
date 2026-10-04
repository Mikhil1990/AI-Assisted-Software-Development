import json
import logging
import os
import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

logger = logging.getLogger("agent_core.integrations.github_pr")


@dataclass
class PullRequestRef:
    owner: str
    repo: str
    number: int
    url: str

    @property
    def full_name(self) -> str:
        return f"{self.owner}/{self.repo}"


PR_URL_PATTERN = re.compile(
    r"https?://github\.com/(?P<owner>[^/]+)/(?P<repo>[^/]+)/pull/(?P<number>\d+)"
)


def resolve_pr_connection_id(connections: list, full_name: str) -> Optional[str]:
    """The id of the connection whose `remote_url` is `full_name` (`owner/repo`), or None.
    A PR's own repository is its identity (spec phase-b/49 VD4) — never a client-sent id."""
    want = full_name.lower()
    for c in connections:
        tail = "/".join((c.get("remote_url") or "").rstrip("/").removesuffix(".git").split("/")[-2:])
        if tail.lower() == want:
            return c.get("id")
    return None


def parse_pr_url(pr_url: str) -> PullRequestRef:
    """Parse a GitHub pull request URL into owner, repo, and number."""
    match = PR_URL_PATTERN.match(pr_url.strip())
    if not match:
        raise ValueError(
            f"Invalid GitHub PR URL: {pr_url}. Expected format: "
            "https://github.com/owner/repo/pull/123"
        )
    return PullRequestRef(
        owner=match.group("owner"),
        repo=match.group("repo"),
        number=int(match.group("number")),
        url=pr_url.strip(),
    )


def _run_gh(args: List[str], cwd: Optional[Path] = None) -> Tuple[int, str, str]:
    try:
        result = subprocess.run(
            ["gh", *args],
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            check=False,
        )
        return result.returncode, result.stdout, result.stderr
    except FileNotFoundError as exc:
        logger.error("GitHub CLI (`gh`) is required for PR-link review. Install from https://cli.github.com/")
        raise RuntimeError(
            "GitHub CLI (`gh`) is required for PR-link review. Install from https://cli.github.com/"
        ) from exc


def fetch_pr_metadata(pr_ref: PullRequestRef) -> dict:
    """Fetch PR metadata via GitHub CLI."""
    code, out, err = _run_gh(
        [
            "pr",
            "view",
            str(pr_ref.number),
            "--repo",
            pr_ref.full_name,
            "--json",
            "title,state,baseRefName,headRefName,url,author,files",
        ]
    )
    if code != 0:
        logger.error("Failed to fetch PR metadata: %s", err or out)
        raise RuntimeError(f"Failed to fetch PR metadata: {err or out}")
    return json.loads(out)


def fetch_pr_diff(pr_ref: PullRequestRef, repo_path: Optional[Path] = None) -> Tuple[str, List[str], dict]:
    """Fetch PR diff and modified file list.

    Uses `gh pr diff` for the diff. File list comes from PR metadata or diff --name-only.
    """
    metadata = fetch_pr_metadata(pr_ref)

    code, diff, err = _run_gh(
        ["pr", "diff", str(pr_ref.number), "--repo", pr_ref.full_name],
        cwd=repo_path,
    )
    if code != 0:
        logger.error("Failed to fetch PR diff: %s", err or diff)
        raise RuntimeError(f"Failed to fetch PR diff: {err or diff}")

    modified_files: List[str] = []
    for f in metadata.get("files", []):
        path = f.get("path")
        if path:
            modified_files.append(path)

    if not modified_files:
        code, names_out, err = _run_gh(
            ["pr", "diff", str(pr_ref.number), "--repo", pr_ref.full_name, "--name-only"],
            cwd=repo_path,
        )
        if code == 0:
            modified_files = [line.strip() for line in names_out.splitlines() if line.strip()]

    metadata["pr_url"] = pr_ref.url
    metadata["owner"] = pr_ref.owner
    metadata["repo"] = pr_ref.repo
    metadata["number"] = pr_ref.number
    return diff, modified_files, metadata


def _default_runner(argv: List[str], cwd: Path) -> Tuple[int, str, str]:
    result = subprocess.run(
        argv, cwd=str(cwd), capture_output=True, text=True, check=False
    )
    return result.returncode, result.stdout, result.stderr


def default_branch(repo_root: Path, runner: Optional[Callable[[List[str], Path], Tuple[int, str, str]]] = None) -> str:
    """The repository's default branch — the base a feature or cloud-ops PR targets
    (2026-10-04: a PR based on whatever was checked out targeted an old feature branch).
    `gh` first, then the clone's `origin/HEAD`; raises `RuntimeError` when neither answers."""
    run = runner or _default_runner
    code, out, _ = run(["gh", "repo", "view", "--json", "defaultBranchRef", "-q", ".defaultBranchRef.name"], repo_root)
    if code == 0 and out.strip():
        return out.strip()
    code, out, _ = run(["git", "symbolic-ref", "--short", "refs/remotes/origin/HEAD"], repo_root)
    if code == 0 and out.strip():
        return out.strip().split("/", 1)[-1]
    raise RuntimeError("could not find this repository's default branch (`gh repo view` and `origin/HEAD` both failed)")


def require_on_default_branch(repo_root: Path, runner: Optional[Callable[[List[str], Path], Tuple[int, str, str]]] = None) -> str:
    """The default branch, when it is the one checked out — the new branch is cut from HEAD, so
    a PR against the default branch from anywhere else would carry another branch's commits.
    Raises `RuntimeError` naming both branches otherwise."""
    run = runner or _default_runner
    base = default_branch(repo_root, run)
    code, out, _ = run(["git", "rev-parse", "--abbrev-ref", "HEAD"], repo_root)
    current = out.strip() if code == 0 else ""
    if current != base:
        raise RuntimeError(
            f"this checkout is on `{current or 'an unknown branch'}`, not the default branch `{base}` — "
            f"switch to `{base}` (and pull) first, then run this again"
        )
    return base


def open_draft_pr(
    repo_root: Path,
    *,
    file_edits: Dict[str, str],
    title: str,
    body: str,
    branch_prefix: str = "cloud-ops",
    base: Optional[str] = None,
    runner: Optional[Callable[[List[str], Path], Tuple[int, str, str]]] = None,
) -> dict:
    """Open a **draft** PR carrying `file_edits` (`{repo-relative path: full new content}`)
    on a **fresh** branch — the one sanctioned write path for Track C (ADR 0061 §3, VD3 of
    phase-b/22). Never pushes to `base` or an existing branch, never merges.

    `runner(argv, cwd) -> (code, stdout, stderr)` is injectable for tests. Returns
    `{branch, pr_url, draft: True}`; raises `RuntimeError` on any git/gh failure.

    Refused on our servers (ADR 0153 §4): `JobWorkerPool._run_job` sets
    `AGENT_PLATFORM_HOSTED_WORKER=1` on every job it launches, the only place that
    variable is set. Still callable from a developer's own machine — `--open-pr` stays a
    Track C write path there, with their own git credentials.
    """
    if os.environ.get("AGENT_PLATFORM_HOSTED_WORKER") == "1":
        raise RuntimeError(
            "Our servers never open pull requests (ADR 0153 §4) — run this from your own "
            "Claude Code session"
        )
    run = runner or _default_runner
    # `base` omitted: the repository's default branch, and only from a checkout of it
    base = base or require_on_default_branch(repo_root, run)
    branch = f"{branch_prefix}/{int(time.time())}"

    code, _, err = run(["git", "checkout", "-b", branch], repo_root)
    if code != 0:
        logger.error("could not create branch %s: %s", branch, err)
        raise RuntimeError(f"could not create branch {branch}: {err}")

    for rel_path, content in file_edits.items():
        target = repo_root / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    # Stage only the edited files, never whatever else is in the working tree.
    run(["git", "add", "-A", "--", *file_edits.keys()], repo_root)
    code, _, err = run(["git", "commit", "-m", title], repo_root)
    if code != 0:
        logger.error("commit failed: %s", err)
        raise RuntimeError(f"commit failed: {err}")

    code, _, err = run(["git", "push", "-u", "origin", branch], repo_root)
    if code != 0:
        logger.error("push of %s failed: %s", branch, err)
        raise RuntimeError(f"push of {branch} failed: {err}")

    code, out, err = run(
        ["gh", "pr", "create", "--draft", "--title", title, "--body", body,
         "--base", base, "--head", branch],
        repo_root,
    )
    if code != 0:
        logger.error("gh pr create --draft failed: %s", err or out)
        raise RuntimeError(f"gh pr create --draft failed: {err or out}")
    return {"branch": branch, "pr_url": out.strip(), "draft": True}


def append_pr_body_note(pr_url: str, note: str, cwd: Optional[Path] = None) -> bool:
    """Best-effort: append `note` as its own line to an already-open PR's body (unit U17,
    ADR 0201 §1 — the `test_plan_error` marker reaching a PR that opened before the
    failing pass ran). `gh pr view --json body` then `gh pr edit --body`; any failure
    (network, `gh` missing, PR gone) is swallowed and logged — this never blocks or fails
    the caller, which has already opened the PR by the time this runs."""
    try:
        pr_ref = parse_pr_url(pr_url)
    except ValueError as e:
        logger.warning("append_pr_body_note: could not parse PR url %s: %s", pr_url, e)
        return False
    try:
        code, out, err = _run_gh(
            ["pr", "view", str(pr_ref.number), "--repo", pr_ref.full_name, "--json", "body"],
            cwd=cwd,
        )
        if code != 0:
            logger.warning("append_pr_body_note: gh pr view failed: %s", err or out)
            return False
        body = (json.loads(out).get("body") or "").rstrip()
        new_body = f"{body}\n\n{note}\n" if body else f"{note}\n"
        code, out, err = _run_gh(
            ["pr", "edit", str(pr_ref.number), "--repo", pr_ref.full_name, "--body", new_body],
            cwd=cwd,
        )
        if code != 0:
            logger.warning("append_pr_body_note: gh pr edit failed: %s", err or out)
            return False
        return True
    except Exception as e:  # noqa: BLE001 - best-effort, never fatal
        logger.warning("append_pr_body_note: unexpected failure: %s", e)
        return False


def resolve_local_repo_path(
    pr_ref: PullRequestRef, repo_path: Optional[Path] = None, search_roots: Optional[List[Path]] = None
) -> Optional[Path]:
    """Resolve a local clone path for constitution/map artifacts."""
    if repo_path and repo_path.is_dir():
        return repo_path.resolve()

    candidates = search_roots or [Path.cwd(), Path.home() / "Desktop", Path.home()]
    for root in candidates:
        if not root.is_dir():
            continue
        direct = root / pr_ref.repo
        if direct.is_dir() and (direct / ".git").is_dir():
            return direct.resolve()
        for match in root.glob(f"**/{pr_ref.repo}"):
            if match.is_dir() and (match / ".git").is_dir():
                return match.resolve()
    return None
