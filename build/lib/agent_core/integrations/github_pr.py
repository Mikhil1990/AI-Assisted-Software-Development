import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple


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
