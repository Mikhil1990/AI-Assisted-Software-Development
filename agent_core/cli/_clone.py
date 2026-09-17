"""Unit R19 tasks/05 (VD11): the one per-run clone helper every hosted repo-reading job
shares. ADR 0149 §1 puts all repo reading on our servers, against a per-run clone; ADR
0015's "never at-rest" rule is the one part that ADR does not amend (Review Note 7) —
this helper deletes the checkout on exit, including when the block raises.

Reuses `RepoOnboarder._clone` (no second clone implementation) and
`git_credentials.resolve_git_credential` (the same credential path the onboarding clone
and the PR-comment path already use) — never a fresh git invocation of its own.
"""
import contextlib
import shutil
import tempfile
from pathlib import Path
from typing import Iterator

from agent_core import git_credentials
from agent_core.agents.onboarding import RepoOnboarder
from agent_monitoring import db as monitoring_db


class PerRunCheckoutError(RuntimeError):
    """Raised when the connection is missing or its clone/credential resolution fails."""


@contextlib.contextmanager
def per_run_checkout(org_id: str, repo_connection_id: str) -> Iterator[Path]:
    """Clone `repo_connection_id`'s repo into a fresh temp directory and yield its path.

    The directory is `shutil.rmtree`d on exit — normal return or a raised exception —
    so nothing this yields ever outlives the `with` block (ADR 0015, never at-rest)."""
    conn = monitoring_db.get_connection()
    try:
        connection = monitoring_db.get_repo_connection(conn, org_id, repo_connection_id)
        if not connection:
            raise PerRunCheckoutError(
                f"no repo connection {repo_connection_id!r} in org {org_id!r}"
            )
        try:
            credential = git_credentials.resolve_git_credential(
                connection.get("provider") or "generic", org_id, connection, conn
            )
        except git_credentials.GitCredentialError as exc:
            raise PerRunCheckoutError(str(exc)) from exc
    finally:
        conn.close()

    remote_url = connection.get("remote_url")
    if not remote_url:
        raise PerRunCheckoutError(f"repo connection {repo_connection_id!r} has no remote_url")

    clone_dir = Path(tempfile.mkdtemp(prefix="per-run-checkout-"))
    try:
        RepoOnboarder()._clone(remote_url, clone_dir, credential)
        yield clone_dir
    finally:
        shutil.rmtree(clone_dir, ignore_errors=True)
