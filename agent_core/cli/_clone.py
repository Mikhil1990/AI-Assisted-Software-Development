"""Unit R19 tasks/05 (VD11): the one per-run clone helper every hosted repo-reading job
shares. ADR 0149 §1 puts all repo reading on our servers, against a per-run clone; ADR
0015's "never at-rest" rule is the one part that ADR does not amend (Review Note 7) —
this helper deletes the checkout on exit, including when the block raises.

Unit R22 (ADR 0193 — the ADR 0015 amendment): a bare, shallow **mirror** of the
connection's default branch may now rest for up to 24h under `cache_root()`, fetch-
refreshed on use, never a working tree, never a credential. Every job still gets its own
throwaway local clone from the mirror (hardlinked, no network), deleted on exit exactly as
before — the cache changes only where the throwaway's objects come from. **The fresh
`--depth 1` clone is never removed**: any cache miss, lock timeout, corrupt mirror, or
unexpected failure in the cache path falls back to it unchanged, and no cache condition
ever fails a job (Review Note 1).

Reuses `RepoOnboarder._clone`/`RepoOnboarder._git_fetch` (no second clone or fetch
implementation) and `git_credentials.resolve_git_credential` (the same credential path the
onboarding clone and the PR-comment path already use) — never a fresh git invocation of
its own, never a second credential path (ADR 0070 §1).
"""
import contextlib
import fcntl
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Iterator, List, Optional, Tuple

from agent_core import git_credentials
from agent_core.agents.onboarding import RepoOnboarder
from agent_core.git_redaction import redact_git_output
from agent_monitoring import db as monitoring_db

# Unit R22 tunables (ADR 0193), named here per the task file's instruction. The env var is
# the one override point — local scratch verification points it at a temp dir; nothing
# else reads it.
CACHE_ROOT_ENV = "AGENT_PLATFORM_CLONE_CACHE_DIR"
CACHE_ROOT_DEFAULT = "/home/data/clone-cache"
CACHE_TTL_SECONDS = 24 * 60 * 60
CACHE_MAX_BYTES = 2 * 1024 * 1024 * 1024  # ~2 GiB (VD5's budget)
CACHE_MAX_ENTRIES = 20
CACHE_LOCK_TIMEOUT_SECONDS = 30
CACHE_LOCK_POLL_SECONDS = 0.2
MARKER_NAME = ".refreshed_at"


class PerRunCheckoutError(RuntimeError):
    """Raised when the connection is missing or its clone/credential resolution fails."""


class _CacheUnavailable(RuntimeError):
    """Internal signal only: the cache path could not be used this time. Always caught
    inside `per_run_checkout` and turned into the fresh-clone fallback — this exception
    never escapes the module and never fails a job (Review Note 1)."""


def cache_root() -> Path:
    return Path(os.environ.get(CACHE_ROOT_ENV) or CACHE_ROOT_DEFAULT)


def _entry_dir(org_id: str, repo_connection_id: str) -> Path:
    return cache_root() / org_id / repo_connection_id


def _lock_path(org_id: str, repo_connection_id: str) -> Path:
    # Sibling to the entry, not inside it — the lock must exist even before the entry
    # directory is ever created (the first "miss" for a connection).
    return cache_root() / org_id / f"{repo_connection_id}.lock"


def _marker_path(entry_dir: Path) -> Path:
    return entry_dir / MARKER_NAME


@contextlib.contextmanager
def _entry_lock(org_id: str, repo_connection_id: str) -> Iterator[bool]:
    """Yields True once the per-entry lock is held, False on a bounded timeout — the
    caller falls back to a fresh clone rather than waiting indefinitely (VD4). Uses
    `fcntl.flock` rather than `O_CREAT|O_EXCL`: it self-releases if the holding process
    dies mid-refresh, so a crashed worker can never leave a permanently stuck lock file
    (no extra on-disk staleness state to track, VD7's on-disk-only, minimal-state spirit).
    Held only around create/refresh — never around the hand-off clone."""
    lock_path = _lock_path(org_id, repo_connection_id)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR)
    acquired = False
    try:
        deadline = time.monotonic() + CACHE_LOCK_TIMEOUT_SECONDS
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired = True
                break
            except OSError:
                if time.monotonic() >= deadline:
                    break
                time.sleep(CACHE_LOCK_POLL_SECONDS)
        yield acquired
    finally:
        if acquired:
            fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def _is_fresh(entry_dir: Path) -> bool:
    marker = _marker_path(entry_dir)
    if not marker.is_file():
        return False
    try:
        refreshed_at = float(marker.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return False
    return (time.time() - refreshed_at) < CACHE_TTL_SECONDS


def _write_marker(entry_dir: Path) -> None:
    _marker_path(entry_dir).write_text(str(time.time()), encoding="utf-8")


def _entry_age_seconds(entry_dir: Path) -> Optional[float]:
    marker = _marker_path(entry_dir)
    try:
        return time.time() - float(marker.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None


def _integrity_ok(entry_dir: Path, default_branch: str) -> bool:
    """A light check (Review Note / Step 6): the ref resolves and its commit object is
    actually readable — `cat-file -e` forces a zlib read, so a truncated object (the
    fallback fixture's corruption trigger) fails here rather than only at hand-off time."""
    if not (entry_dir / "HEAD").is_file():
        return False
    result = subprocess.run(
        ["git", "--git-dir", str(entry_dir), "cat-file", "-e", f"refs/heads/{default_branch}^{{commit}}"],
        capture_output=True,
        text=True,
    )
    return result.returncode == 0


def _ensure_tokenless_origin(entry_dir: Path, remote_url: str) -> None:
    """The mirror's `origin` always points at the tokenless URL (no-credential-at-rest,
    Review Note 2) — set on create, kept in sync on every refresh in case it drifted."""
    result = subprocess.run(
        ["git", "--git-dir", str(entry_dir), "remote", "set-url", "origin", remote_url],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        subprocess.run(
            ["git", "--git-dir", str(entry_dir), "remote", "add", "origin", remote_url],
            capture_output=True,
            text=True,
        )


def _create_or_refresh_mirror(
    entry_dir: Path,
    remote_url: str,
    default_branch: str,
    credential: Optional[Tuple[str, str]],
    *,
    exists: bool,
) -> None:
    """Step 1/2: create the bare shallow mirror, or refresh it. The refresh always fetches
    — a ref that resolves locally is never trusted as current (VD3) — and the leading `+`
    in the refspec forces the local ref to match origin even on a non-fast-forward
    history, so a force-push is handled by construction."""
    onboarder = RepoOnboarder()
    # The refspec's source must be the FULL refname (`refs/heads/<branch>`), never the
    # short name: `git fetch --prune` pattern-matches remote refs against the refspec's
    # source literally, and no remote ref is literally named `<branch>` — so a short
    # source makes prune delete the destination ref before the update (verified against
    # real git: the refresh then fails with `cannot lock ref`, or silently empties the
    # mirror with exit 0). With the full refname, prune only acts when the remote branch
    # itself is gone — which fails the fetch and falls back, exactly as designed.
    refspec = f"+refs/heads/{default_branch}:refs/heads/{default_branch}"
    if not exists:
        entry_dir.mkdir(parents=True, exist_ok=True)
        result = subprocess.run(["git", "init", "--bare", "-q", str(entry_dir)], capture_output=True, text=True)
        if result.returncode != 0:
            raise _CacheUnavailable(f"git init --bare failed: {result.stderr}")
        onboarder._git_fetch(entry_dir, remote_url, refspec, credential, depth=1)
        subprocess.run(
            ["git", "--git-dir", str(entry_dir), "symbolic-ref", "HEAD", f"refs/heads/{default_branch}"],
            capture_output=True,
            text=True,
        )
    else:
        onboarder._git_fetch(entry_dir, remote_url, refspec, credential, prune=True, depth=1)
    _ensure_tokenless_origin(entry_dir, remote_url)
    _write_marker(entry_dir)


def _hand_off_clone(entry_dir: Path, remote_url: str) -> Path:
    """Step 5: each job gets its own throwaway local clone from the mirror — a local-path
    `git clone` hardlinks objects automatically on the same filesystem, no network. The
    throwaway's `origin` is then repointed at the real (tokenless) remote so an on-demand
    extra ref can be fetched from origin into the throwaway only, never into the mirror."""
    dest = Path(tempfile.mkdtemp(prefix="per-run-checkout-"))
    result = subprocess.run(["git", "clone", "-q", str(entry_dir), str(dest)], capture_output=True, text=True)
    if result.returncode != 0:
        shutil.rmtree(dest, ignore_errors=True)
        raise _CacheUnavailable(f"local hand-off clone failed: {result.stderr}")
    subprocess.run(
        ["git", "-C", str(dest), "remote", "set-url", "origin", remote_url], capture_output=True, text=True
    )
    return dest


def _dir_size(path: Path) -> int:
    total = 0
    for p in path.rglob("*"):
        try:
            if p.is_file():
                total += p.stat().st_size
        except OSError:
            continue
    return total


def _all_entries(root: Path) -> List[Path]:
    if not root.is_dir():
        return []
    entries = []
    for org_dir in root.iterdir():
        if not org_dir.is_dir():
            continue
        for entry in org_dir.iterdir():
            if entry.is_dir():
                entries.append(entry)
    return entries


def _sweep(root: Path, keep: Path) -> None:
    """Step 3, the only eviction: runs inline in this call, at job start — no thread, no
    timer, no poller (ADR 0193 §3, ADR 0068). Best-effort: a racing eviction's
    `FileNotFoundError` is swallowed, never raised — this is an optimization, not a
    correctness path."""
    keep_resolved = keep.resolve()
    entries = [e for e in _all_entries(root) if e.resolve() != keep_resolved]

    def _marker_time(entry: Path) -> float:
        try:
            return float(_marker_path(entry).read_text(encoding="utf-8").strip())
        except (OSError, ValueError):
            return 0.0

    entries.sort(key=_marker_time)
    sizes = {e: _dir_size(e) for e in entries}
    total_bytes = _dir_size(keep) + sum(sizes.values())
    total_entries = len(entries) + 1

    while entries and (total_entries > CACHE_MAX_ENTRIES or total_bytes > CACHE_MAX_BYTES):
        victim = entries.pop(0)
        total_bytes -= sizes.get(victim, 0)
        total_entries -= 1
        try:
            shutil.rmtree(victim)
        except OSError:
            continue
        lock = victim.parent / f"{victim.name}.lock"
        try:
            lock.unlink()
        except OSError:
            pass


def delete_cache_entry(org_id: str, repo_connection_id: str) -> None:
    """Unit R22 tasks/02 (ADR 0193 §3): delete the cache entry of a disconnected
    connection — the one deletion path, reused by both monitoring backends'
    `delete_repo_connection` (the ADR 0075 delete-on-disconnect precedent). A missing
    entry deletes nothing and is not an error; callers guard it so a cache problem can
    never fail the disconnect (the fallback rule — no path may assume the cache exists).
    Lazy-imported by the backends because this module imports their router."""
    shutil.rmtree(_entry_dir(org_id, repo_connection_id), ignore_errors=True)
    try:
        _lock_path(org_id, repo_connection_id).unlink()
    except OSError:
        pass


def _checkout_via_cache(
    org_id: str,
    repo_connection_id: str,
    remote_url: str,
    default_branch: str,
    credential: Optional[Tuple[str, str]],
) -> Tuple[Path, str]:
    entry_dir = _entry_dir(org_id, repo_connection_id)

    if entry_dir.is_dir() and _is_fresh(entry_dir) and _integrity_ok(entry_dir, default_branch):
        status = "hit"
    else:
        with _entry_lock(org_id, repo_connection_id) as acquired:
            if not acquired:
                raise _CacheUnavailable("lock timeout")
            # Double-checked: another job may have refreshed this entry while we waited.
            exists = entry_dir.is_dir()
            if exists and _is_fresh(entry_dir) and _integrity_ok(entry_dir, default_branch):
                status = "hit"
            else:
                try:
                    _create_or_refresh_mirror(entry_dir, remote_url, default_branch, credential, exists=exists)
                except Exception:
                    shutil.rmtree(entry_dir, ignore_errors=True)
                    raise
                if not _integrity_ok(entry_dir, default_branch):
                    shutil.rmtree(entry_dir, ignore_errors=True)
                    raise _CacheUnavailable("mirror failed its integrity check after refresh")
                status = "refresh" if exists else "miss"

    _sweep(cache_root(), keep=entry_dir)

    try:
        dest = _hand_off_clone(entry_dir, remote_url)
    except _CacheUnavailable:
        shutil.rmtree(entry_dir, ignore_errors=True)
        raise
    return dest, status


def _resolve_connection(org_id: str, repo_connection_id: str) -> Tuple[dict, Optional[Tuple[str, str]]]:
    """The connection row and its git credential — the one resolution `per_run_checkout`
    and `refresh_cache` share. Raises `PerRunCheckoutError` on a missing connection,
    credential failure or missing `remote_url`."""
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
    if not connection.get("remote_url"):
        raise PerRunCheckoutError(f"repo connection {repo_connection_id!r} has no remote_url")
    return connection, credential


def refresh_cache(org_id: str, repo_connection_id: str) -> str:
    """Refresh the connection's mirror now, whatever its age, so the next job clones the
    latest default branch. Called by `close-update` (ADR 0193 §2, refresh "whenever it is
    required"): a shipped request has merged new code. Best-effort like every cache path —
    returns a one-word outcome (`refreshed`, `created`, `skipped: <reason>`) and never raises;
    a failure leaves the old entry to the normal 24h rule, and the fresh-clone fallback stays."""
    try:
        connection, credential = _resolve_connection(org_id, repo_connection_id)
        default_branch = connection.get("default_branch")
        if not default_branch:
            return "skipped: connection has no default_branch recorded"
        entry_dir = _entry_dir(org_id, repo_connection_id)
        with _entry_lock(org_id, repo_connection_id) as acquired:
            if not acquired:
                return "skipped: lock timeout"
            exists = entry_dir.is_dir()
            try:
                _create_or_refresh_mirror(
                    entry_dir, connection["remote_url"], default_branch, credential, exists=exists
                )
            except Exception:
                shutil.rmtree(entry_dir, ignore_errors=True)
                raise
            if not _integrity_ok(entry_dir, default_branch):
                shutil.rmtree(entry_dir, ignore_errors=True)
                return "skipped: mirror failed its integrity check"
        return "refreshed" if exists else "created"
    except Exception as exc:  # noqa: BLE001 - an optimization; never fails the caller
        secrets = []
        return f"skipped: {redact_git_output(str(exc), secrets)}"


@contextlib.contextmanager
def per_run_checkout(org_id: str, repo_connection_id: str) -> Iterator[Path]:
    """Clone `repo_connection_id`'s repo into a fresh temp directory and yield its path.

    The directory is `shutil.rmtree`d on exit — normal return or a raised exception —
    so nothing this yields ever outlives the `with` block (ADR 0015, never at-rest).

    Unit R22: on a warm, in-TTL cache the clone is a local hardlink from the connection's
    persisted mirror (no network); otherwise the mirror is created or refreshed first.
    Any failure anywhere in that path — a lock timeout, a corrupt mirror, an unreadable
    cache root, any unexpected exception — falls back to today's exact fresh `--depth 1`
    clone. The cache can only ever be an optimization in front of that path."""
    connection, credential = _resolve_connection(org_id, repo_connection_id)
    remote_url = connection["remote_url"]
    default_branch = connection.get("default_branch")

    secrets = [credential[1]] if credential else []
    clone_dir: Optional[Path] = None
    status = "fallback"
    reason: Optional[str] = None

    if default_branch:
        try:
            clone_dir, status = _checkout_via_cache(org_id, repo_connection_id, remote_url, default_branch, credential)
        except Exception as exc:  # noqa: BLE001 - the cache is an optimization; it never fails a job (Review Note 1)
            clone_dir = None
            status = "fallback"
            reason = redact_git_output(str(exc), secrets)
    else:
        reason = "connection has no default_branch recorded"

    if clone_dir is None:
        clone_dir = Path(tempfile.mkdtemp(prefix="per-run-checkout-"))
        try:
            RepoOnboarder()._clone(remote_url, clone_dir, credential)
        except Exception:
            shutil.rmtree(clone_dir, ignore_errors=True)
            raise

    age = _entry_age_seconds(_entry_dir(org_id, repo_connection_id)) if status != "fallback" else None
    event = f"cache: {status} ref={default_branch or 'unknown'}"
    if age is not None:
        event += f" age={age:.0f}s"
    if reason:
        event += f" reason={reason}"
    print(event, file=sys.stderr)

    try:
        yield clone_dir
    finally:
        shutil.rmtree(clone_dir, ignore_errors=True)
