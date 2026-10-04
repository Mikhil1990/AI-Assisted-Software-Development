import logging
from typing import Dict, List, Optional, Tuple

import requests

from agent_core.integrations.github_pr import PullRequestRef

logger = logging.getLogger(__name__)

GITHUB_API_BASE = "https://api.github.com"
STICKY_COMMENT_HEADER = "change-impact"

# ADR 0207 §1/§2 (unit U20): the one GitHub check name this App ever opens. A module
# constant so `qe_draft.py` (opener) and `qa_check.py` (closer) can never drift apart.
QA_CHECK_NAME = "VyomGrid · QA sign-off"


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


class GitHubPermissionMissing(RuntimeError):
    """ADR 0207 §4 (VD1, VD7): a `403` from the Checks API — the installation has not
    accepted the App's `Checks: write` permission. Named after `_raise_for_missing_pr_permission`'s
    shape (github_api.py had no standalone exception class before this — that helper raises
    a bare `RuntimeError`), so this is the module's first named permission error and every
    future one should subclass it rather than raise a bare `RuntimeError` again. There is no
    fallback credential; the caller (the `qe-draft` opener or the `qa-check` closer) records
    this on the dossier/run rather than retrying."""

    def __init__(self, permission: str):
        self.permission = permission
        super().__init__(
            f"GitHub App installation has not granted '{permission}' — accept the "
            f"updated permissions in the installation's GitHub settings (ADR 0207 §4)"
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

def compare_commits(token: str, owner: str, repo: str, base: str, head: str) -> dict:
    """Compare two commits, read-only (`GET /repos/{o}/{r}/compare/{base}...{head}`). `status` is
    `ahead` | `identical` | `behind` | `diverged`, read as `head` relative to `base` — `ahead` or
    `identical` means `head` already contains `base` (unit U43, spec phase-b/86 VD6)."""
    resp = requests.get(
        f"{GITHUB_API_BASE}/repos/{owner}/{repo}/compare/{base}...{head}",
        headers=_api_headers(token), params={"per_page": 1}, timeout=30,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"Failed to compare {base[:8]}...{head[:8]} (HTTP {resp.status_code}): {resp.text[:200]}")
    return resp.json()


def list_pull_request_files(token: str, owner: str, repo: str, pr_number: int) -> List[dict]:
    """A PR's changed files, read-only (`GET /pulls/{n}/files`, 100 a page, every page) —
    `[{"filename", "status", "patch"}]`, `status` being GitHub's `added|modified|removed|renamed`
    (unit U43, spec phase-b/86 VD5). `patch` is the file's diff; `""` when GitHub sends none
    (binary or very large file) — ADR 0251."""
    files: List[dict] = []
    page = 1
    while True:
        resp = requests.get(
            f"{GITHUB_API_BASE}/repos/{owner}/{repo}/pulls/{pr_number}/files",
            headers=_api_headers(token), params={"per_page": 100, "page": page}, timeout=30,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"Failed to read PR #{pr_number} files (HTTP {resp.status_code}): {resp.text[:200]}")
        batch = resp.json()
        files.extend(
            {"filename": f["filename"], "status": f.get("status", ""), "patch": f.get("patch") or ""}
            for f in batch if f.get("filename")
        )
        if len(batch) < 100:
            return files
        page += 1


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


def create_check_run(
    token: str,
    owner: str,
    repo: str,
    *,
    head_sha: str,
    name: str,
    status: str,
    title: str,
    summary: str,
    conclusion: Optional[str] = None,
    details_url: Optional[str] = None,
) -> int:
    """Open a GitHub check run (ADR 0207 §1, VD1). Used both to open the QA sign-off check
    (`qe_draft.py`, `status="in_progress"`) and by `update_check_run` below, to re-create a
    run pinned to a head commit that has since moved — the GitHub API requires `conclusion`
    whenever `status="completed"`, so that path forwards its own `conclusion` here rather
    than opening a `completed` run with none."""
    body: dict = {
        "name": name,
        "head_sha": head_sha,
        "status": status,
        "output": {"title": title, "summary": summary},
    }
    if conclusion:
        body["conclusion"] = conclusion
    if details_url:
        body["details_url"] = details_url
    resp = requests.post(
        f"{GITHUB_API_BASE}/repos/{owner}/{repo}/check-runs",
        headers=_api_headers(token), json=body, timeout=30,
    )
    if resp.status_code == 403:
        raise GitHubPermissionMissing("Checks: write")
    if resp.status_code not in (200, 201):
        raise RuntimeError(f"Failed to create check run (HTTP {resp.status_code}): {resp.text[:200]}")
    return resp.json()["id"]


def update_check_run(
    token: str,
    owner: str,
    repo: str,
    check_run_id: int,
    *,
    head_sha: Optional[str] = None,
    status: str,
    conclusion: Optional[str] = None,
    title: str,
    summary: str,
    details_url: Optional[str] = None,
) -> int:
    """Complete (or re-open) a check run (ADR 0207 §1, VD1, VD6). A check run is pinned to
    one commit — when `head_sha` is given and differs from the stored run's own head (a push
    landed after the run was opened), this creates a **fresh** run on the new head via
    `create_check_run` instead of patching the stale one, using the module's one check name
    (`QA_CHECK_NAME`). Otherwise it `PATCH`es the existing run in place. Returns the id of
    whichever run now carries the result — the original id, or the newly created one."""
    if head_sha:
        get_resp = requests.get(
            f"{GITHUB_API_BASE}/repos/{owner}/{repo}/check-runs/{check_run_id}",
            headers=_api_headers(token), timeout=30,
        )
        if get_resp.status_code == 403:
            raise GitHubPermissionMissing("Checks: write")
        if get_resp.status_code == 200 and get_resp.json().get("head_sha") != head_sha:
            return create_check_run(
                token, owner, repo, head_sha=head_sha, name=QA_CHECK_NAME, status=status,
                title=title, summary=summary, conclusion=conclusion, details_url=details_url,
            )

    body: dict = {"status": status, "output": {"title": title, "summary": summary}}
    if conclusion:
        body["conclusion"] = conclusion
    if details_url:
        body["details_url"] = details_url
    resp = requests.patch(
        f"{GITHUB_API_BASE}/repos/{owner}/{repo}/check-runs/{check_run_id}",
        headers=_api_headers(token), json=body, timeout=30,
    )
    if resp.status_code == 403:
        raise GitHubPermissionMissing("Checks: write")
    if resp.status_code != 200:
        raise RuntimeError(f"Failed to update check run (HTTP {resp.status_code}): {resp.text[:200]}")
    return resp.json()["id"]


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
