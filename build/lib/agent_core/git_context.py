import json
import logging
import subprocess
from pathlib import Path
from typing import List, Optional, Tuple

logger = logging.getLogger(__name__)


def run_command(cmd: List[str], cwd: Path) -> Tuple[int, str, str]:
    try:
        result = subprocess.run(
            cmd, cwd=str(cwd), capture_output=True, text=True, check=False
        )
        return result.returncode, result.stdout, result.stderr
    except Exception as exc:
        return -1, "", str(exc)


def get_current_branch(repo_root: Path) -> str:
    code, out, _ = run_command(["git", "rev-parse", "--abbrev-ref", "HEAD"], repo_root)
    return out.strip() if code == 0 else ""


def get_fork_parent(repo_root: Path) -> Optional[str]:
    """Return parent repo full name (e.g. dotnet/eShop) when clone is a GitHub fork."""
    code, out, _ = run_command(
        ["gh", "repo", "view", "--json", "isFork,parent"],
        repo_root,
    )
    if code != 0 or not out.strip():
        return None
    try:
        data = json.loads(out)
    except json.JSONDecodeError:
        return None
    if not data.get("isFork"):
        return None
    parent = data.get("parent") or {}
    owner = (parent.get("owner") or {}).get("login")
    name = parent.get("name")
    if owner and name:
        return f"{owner}/{name}"
    return None


def ensure_upstream_remote(repo_root: Path) -> Optional[str]:
    """Add upstream remote for a fork if missing. Returns upstream full name."""
    parent = get_fork_parent(repo_root)
    if not parent:
        return None

    code, _, _ = run_command(["git", "remote", "get-url", "upstream"], repo_root)
    if code == 0:
        return parent

    upstream_url = f"https://github.com/{parent}.git"
    code, _, err = run_command(["git", "remote", "add", "upstream", upstream_url], repo_root)
    if code != 0:
        logger.warning("Could not add upstream remote: %s", err)
        return parent

    run_command(["git", "fetch", "upstream", "--quiet"], repo_root)
    return parent


def list_branches_ahead_of_base(repo_root: Path, base_branch: str, limit: int = 10) -> List[str]:
    """List local and origin branches that have commits ahead of base (excludes upstream/*)."""
    candidates: List[str] = []
    code, out, _ = run_command(["git", "branch", "-a", "--format=%(refname:short)"], repo_root)
    if code != 0:
        return candidates

    seen = set()
    for raw in out.splitlines():
        branch = raw.strip()
        if not branch or branch in ("HEAD", base_branch) or branch in seen:
            continue
        if branch.startswith("upstream/"):
            continue
        if branch.startswith("origin/"):
            branch = branch.removeprefix("origin/")
        if branch in seen or branch == base_branch:
            continue
        seen.add(branch)

        for ref in (branch, f"origin/{branch}"):
            code, diff_out, _ = run_command(
                ["git", "diff", "--name-only", f"{base_branch}...{ref}"],
                repo_root,
            )
            if code == 0 and diff_out.strip():
                candidates.append(branch)
                break
        if len(candidates) >= limit:
            break

    return candidates


def _diff_refs(
    repo_root: Path, base_ref: str, head_ref: str
) -> Tuple[str, List[str]]:
    code, diff, _ = run_command(["git", "diff", f"{base_ref}...{head_ref}"], repo_root)
    if code != 0:
        code, diff, _ = run_command(["git", "diff", f"{base_ref}..{head_ref}"], repo_root)

    code, names_out, _ = run_command(
        ["git", "diff", "--name-only", f"{base_ref}...{head_ref}"],
        repo_root,
    )
    if code != 0:
        code, names_out, _ = run_command(
            ["git", "diff", "--name-only", f"{base_ref}..{head_ref}"],
            repo_root,
        )

    modified_files = [line.strip() for line in names_out.splitlines() if line.strip()]
    return diff if code == 0 else "", modified_files


def fetch_pr_diff_via_gh(repo_root: Path, pr_number: int) -> Tuple[str, List[str], dict]:
    """Fetch diff for a PR on the fork (or any repo gh resolves from cwd)."""
    code, repo_out, err = run_command(
        ["gh", "repo", "view", "--json", "nameWithOwner"],
        repo_root,
    )
    if code != 0:
        raise RuntimeError(f"Could not resolve GitHub repo: {err or repo_out}")
    repo_full_name = json.loads(repo_out).get("nameWithOwner", "")

    code, meta_out, err = run_command(
        [
            "gh",
            "pr",
            "view",
            str(pr_number),
            "--repo",
            repo_full_name,
            "--json",
            "title,state,baseRefName,headRefName,url,author,files",
        ],
        repo_root,
    )
    if code != 0:
        raise RuntimeError(f"Failed to fetch PR #{pr_number}: {err or meta_out}")
    metadata = json.loads(meta_out)

    code, diff, err = run_command(
        ["gh", "pr", "diff", str(pr_number), "--repo", repo_full_name],
        repo_root,
    )
    if code != 0:
        raise RuntimeError(f"Failed to fetch PR diff: {err or diff}")

    modified_files: List[str] = []
    for entry in metadata.get("files", []):
        path = entry.get("path")
        if path:
            modified_files.append(path)

    metadata["pr_url"] = metadata.get("url", "")
    metadata["number"] = pr_number
    owner, repo = repo_full_name.split("/", 1)
    metadata["owner"] = owner
    metadata["repo"] = repo
    return diff, modified_files, metadata


def resolve_impact_diff(
    repo_root: Path,
    base_branch: str = "main",
    local_mode: bool = False,
    head_branch: Optional[str] = None,
    pr_number: Optional[int] = None,
) -> Tuple[str, List[str], dict]:
    """Resolve git diff for impact analysis, including fork-friendly fallbacks."""
    metadata: dict = {
        "repo_root": str(repo_root),
        "base_branch": base_branch,
        "current_branch": get_current_branch(repo_root),
    }

    parent = ensure_upstream_remote(repo_root)
    if parent:
        metadata["fork_parent"] = parent
        metadata["is_fork"] = True

    if pr_number is not None:
        diff, modified_files, pr_meta = fetch_pr_diff_via_gh(repo_root, pr_number)
        metadata.update(pr_meta)
        metadata["diff_source"] = f"pr:{pr_number}"
        return diff, modified_files, metadata

    if local_mode:
        code, out, _ = run_command(["git", "diff", "HEAD"], repo_root)
        if code == 0 and out.strip():
            diff = out
        else:
            code, out, _ = run_command(["git", "diff", "HEAD~1"], repo_root)
            diff = out if code == 0 else ""
        code, names_out, _ = run_command(["git", "diff", "--name-only", "HEAD"], repo_root)
        if code != 0 or not names_out.strip():
            code, names_out, _ = run_command(
                ["git", "--no-pager", "diff", "--name-only", "HEAD~1"], repo_root
            )
        modified_files = [line.strip() for line in names_out.splitlines() if line.strip()]
        metadata["diff_source"] = "local"
        return diff, modified_files, metadata

    base_ref = f"origin/{base_branch}"
    code, _, _ = run_command(["git", "rev-parse", "--verify", base_ref], repo_root)
    if code != 0:
        base_ref = base_branch

    head_ref = head_branch or metadata["current_branch"]
    if head_branch:
        for candidate in (head_branch, f"origin/{head_branch}"):
            code, _, _ = run_command(["git", "rev-parse", "--verify", candidate], repo_root)
            if code == 0:
                head_ref = candidate
                break
        metadata["diff_source"] = f"head:{head_branch}"
    else:
        metadata["diff_source"] = f"branch:{head_ref}"

    diff, modified_files = _diff_refs(repo_root, base_ref, head_ref)

    if not modified_files and not head_branch:
        for candidate in ("test/breaking-change", "breaking-change"):
            code, _, _ = run_command(["git", "rev-parse", "--verify", candidate], repo_root)
            if code != 0:
                code, _, _ = run_command(
                    ["git", "rev-parse", "--verify", f"origin/{candidate}"], repo_root
                )
                candidate = f"origin/{candidate}" if code == 0 else ""
            if candidate:
                candidate_diff, candidate_files = _diff_refs(repo_root, base_ref, candidate)
                if candidate_files:
                    diff, modified_files = candidate_diff, candidate_files
                    metadata["diff_source"] = f"auto:{candidate}"
                    metadata["auto_selected_head"] = candidate
                    break

    if not modified_files:
        metadata["branches_ahead"] = list_branches_ahead_of_base(repo_root, base_branch)

    return diff, modified_files, metadata


def format_no_diff_help(metadata: dict) -> str:
    """Build a fork-aware message when no diff is found."""
    lines = [
        "No modified files found. Nothing to analyze.",
        "",
        f"Current branch: {metadata.get('current_branch', '?')}",
        f"Compared against: {metadata.get('base_branch', 'main')} (your fork's default branch)",
    ]

    if metadata.get("is_fork"):
        lines.extend(
            [
                f"Fork parent (upstream): {metadata.get('fork_parent')}",
                "",
                "This clone is a fork. `impact` compares a feature branch against your fork's",
                f"`{metadata.get('base_branch', 'main')}` — not against upstream {metadata.get('fork_parent')}.",
                "Checking out fork `main` with no extra commits produces an empty diff.",
            ]
        )

    branches = metadata.get("branches_ahead") or []
    if branches:
        lines.extend(["", "Branches with changes vs base:", *[f"  - {b}" for b in branches]])

    lines.extend(
        [
            "",
            "Try one of:",
            f"  git checkout test/breaking-change",
            f"  uv run agent-cli impact --repo-path . --base {metadata.get('base_branch', 'main')} --head test/breaking-change --dry-run",
            "  uv run agent-cli impact --repo-path . --pr <number> --dry-run",
            "  uv run agent-cli review --pr-url https://github.com/<fork>/dotnet-eShop/pull/<n> --repo-path .",
        ]
    )
    return "\n".join(lines)
