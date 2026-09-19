import logging
from typing import Dict, List, Tuple

import requests

from agent_core.integrations.github_pr import PullRequestRef

logger = logging.getLogger(__name__)

GITHUB_API_BASE = "https://api.github.com"
STICKY_COMMENT_HEADER = "change-impact"


def _raise_for_missing_pr_permission(status_code: int) -> None:
    """ADR 0153 §3, VD9: widening the App's permissions makes GitHub ask each
    installation's owner to accept them; until they do, a comment attempt gets `403`.
    There is no fallback credential — the caller records this on the run and the
    approval rather than retrying with a different token."""
    if status_code == 403:
        raise RuntimeError(
            "GitHub App installation has not granted 'Pull requests: write' — accept "
            "the updated permissions in the installation's GitHub settings (ADR 0153 §3)"
        )


def _api_headers(token: str) -> Dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def get_pull_request(token: str, owner: str, repo: str, pr_number: int) -> dict:
    """Read one PR's metadata, read-only (`GET /repos/{o}/{r}/pulls/{n}`) — `merged`,
    `merge_commit_sha` and `base.ref` are what the Check deployment job reads (unit R20,
    ADR 0173 §4). No diff, no files."""
    resp = requests.get(
        f"{GITHUB_API_BASE}/repos/{owner}/{repo}/pulls/{pr_number}", headers=_api_headers(token), timeout=30
    )
    if resp.status_code != 200:
        raise RuntimeError(f"Failed to read PR #{pr_number} (HTTP {resp.status_code}): {resp.text[:200]}")
    return resp.json()

def fetch_pr_diff_via_api(
    token: str, owner: str, repo: str, pr_number: int
) -> Tuple[str, List[str], dict]:
    """Fetch PR diff and metadata via GitHub REST API (Model B path)."""
    pr_ref = PullRequestRef(owner=owner, repo=repo, number=pr_number, url=f"https://github.com/{owner}/{repo}/pull/{pr_number}")
    base_url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}/pulls/{pr_number}"

    meta_resp = requests.get(base_url, headers=_api_headers(token), timeout=30)
    if meta_resp.status_code != 200:
        raise RuntimeError(f"Failed to fetch PR metadata (HTTP {meta_resp.status_code}): {meta_resp.text}")
    metadata = meta_resp.json()

    diff_headers = {**_api_headers(token), "Accept": "application/vnd.github.diff"}
    diff_resp = requests.get(base_url, headers=diff_headers, timeout=60)
    if diff_resp.status_code != 200:
        raise RuntimeError(f"Failed to fetch PR diff (HTTP {diff_resp.status_code}): {diff_resp.text}")
    diff = diff_resp.text

    files_resp = requests.get(f"{base_url}/files", headers=_api_headers(token), timeout=30)
    if files_resp.status_code != 200:
        raise RuntimeError(f"Failed to fetch PR files (HTTP {files_resp.status_code}): {files_resp.text}")

    modified_files = [f["filename"] for f in files_resp.json() if f.get("filename")]

    metadata["pr_url"] = pr_ref.url
    metadata["owner"] = owner
    metadata["repo"] = repo
    metadata["number"] = pr_number
    metadata["title"] = metadata.get("title", "")
    metadata["baseRefName"] = (metadata.get("base") or {}).get("ref", "main")
    metadata["headRefName"] = (metadata.get("head") or {}).get("ref", "head")
    metadata["author"] = {"login": (metadata.get("user") or {}).get("login", "unknown")}
    metadata["url"] = metadata.get("html_url", pr_ref.url)

    return diff, modified_files, metadata


def _sticky_marker(header: str = STICKY_COMMENT_HEADER) -> str:
    return f"<!-- {header} -->"


def upsert_sticky_pr_comment(
    token: str,
    owner: str,
    repo: str,
    pr_number: int,
    body: str,
    header: str = STICKY_COMMENT_HEADER,
) -> dict:
    """Create or update a sticky PR comment (same header convention as Model A workflow)."""
    marker = _sticky_marker(header)
    full_body = f"{marker}\n{body.strip()}\n"

    comments_url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}/issues/{pr_number}/comments"
    list_resp = requests.get(comments_url, headers=_api_headers(token), timeout=30)
    if list_resp.status_code != 200:
        raise RuntimeError(f"Failed to list PR comments (HTTP {list_resp.status_code}): {list_resp.text}")

    existing_id = None
    for comment in list_resp.json():
        if marker in (comment.get("body") or ""):
            existing_id = comment["id"]
            break

    if existing_id:
        update_url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}/issues/comments/{existing_id}"
        resp = requests.patch(update_url, headers=_api_headers(token), json={"body": full_body}, timeout=30)
        action = "updated"
    else:
        resp = requests.post(comments_url, headers=_api_headers(token), json={"body": full_body}, timeout=30)
        action = "created"

    _raise_for_missing_pr_permission(resp.status_code)
    if resp.status_code not in (200, 201):
        raise RuntimeError(f"Failed to {action} PR comment (HTTP {resp.status_code}): {resp.text}")

    result = resp.json()
    result["_action"] = action
    return result
