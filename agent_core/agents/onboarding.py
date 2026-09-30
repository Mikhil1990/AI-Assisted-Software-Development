import json
import logging
import os
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

from agent_core.context import codebase_map_project
from agent_core.git_redaction import redact_git_output

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[str, str, Dict[str, Any]], None]

# Repo profile materialization (unit D9, ADR 0096 §6 / VD11). The profile body is written
# into a hidden, dot-prefixed folder in the working tree on every run and **never
# committed** — the folder is an untracked artifact the runtime owns. A sentinel file marks
# a folder this runtime created, so a re-run reuses it rather than laddering to a new name.
# Referenced by `discover_doc_mirror_files` below to keep the mirror from ever walking it.
SDLC_AGENT_DIR = ".sdlc-agent"
SDLC_AGENT_SENTINEL = ".sdlc-agent-runtime"
SDLC_AGENT_SENTINEL_TEXT = (
    "This folder is created and maintained by the vyomgrid runtime on every onboarding /\n"
    "reindex run. It is not part of your repository — do not commit it. Delete it freely;\n"
    "the next run recreates it.\n"
)


def _repo_profile_dir_is_ours(path: Path) -> bool:
    return (path / SDLC_AGENT_SENTINEL).is_file()


def resolve_repo_profile_dir(tree_root: Path) -> Path:
    """The folder under `tree_root` the repo profile is materialized into (ADR 0096 §6 /
    VD11), collision-resolved: `.sdlc-agent/` when it is absent or was created by this
    runtime (marked by `SDLC_AGENT_SENTINEL` inside it); otherwise `.sdlc-agent-vyomgrid/`,
    then `.sdlc-agent-vyomgrid-2/`, `-3/`, … until one is free or ours.

    Pure and side-effect-free — it takes a path, not a connection, and creates nothing."""
    primary = tree_root / SDLC_AGENT_DIR
    if not primary.exists() or _repo_profile_dir_is_ours(primary):
        return primary
    n = 0
    while True:
        suffix = "-vyomgrid" if n == 0 else f"-vyomgrid-{n + 1}"
        candidate = tree_root / f"{SDLC_AGENT_DIR}{suffix}"
        if not candidate.exists() or _repo_profile_dir_is_ours(candidate):
            return candidate
        n += 1


# Documentation mirror discovery (unit D7, ADR 0075). The walk stays strictly inside the
# recognized documentation roots (`docs_bridge.DEFAULT_DOC_ROOTS`) plus a small, named set
# of top-level files — never an arbitrary source file, which is the exact custody boundary
# ADR 0075 drew. Filtered by an extension allowlist (a binary file dropped under `docs/`
# must not be read as text) and a per-file size ceiling (one oversized generated file is
# skipped, the batch still ships).
#
# The top-level pass takes **every** doc-extension file at the repository root, not a
# named allowlist (ADR 0158 §3). It used to keep only `README*`/`CONTRIBUTING*`/
# `CHANGELOG*`/`AGENTS*`/`CLAUDE*`, which made a root-level document under its own name —
# `personal_context_graph_coding_build_brief.md` in the evidence ADR 0158 was written
# against — invisible to the product brain no matter how good it was. The extension
# allowlist below is what still keeps arbitrary non-documentation text out of the mirror;
# widening it to catch `.cursorrules` and similar extensionless files remains out of scope.
#
# `agents`/`claude` stay named in `DOC_MIRROR_AGENT_FILE_PREFIXES` because the *count* of
# them is a downstream signal (unit D9, ADR 0096 §3): the repo profile's
# drafting-by-subtraction pass (`tasks/03`) and the contradiction check against the
# customer's own file (`tasks/05`) both need to tell "they have one" from "they do not".
# That is a statistic now, no longer a filter.
DOC_MIRROR_EXTENSIONS = (".md", ".mdx", ".txt", ".rst")
DOC_MIRROR_MAX_FILE_BYTES = 1_048_576  # 1 MiB
DOC_MIRROR_AGENT_FILE_PREFIXES = ("agents", "claude")


def discover_doc_mirror_files(clone_dir: Path) -> Tuple[list, Dict[str, Any]]:
    """Walk the recognized documentation roots of an already-materialized clone/checkout
    and return the verbatim text of every qualifying file, for the documentation mirror
    (unit D7, ADR 0075). Runs on the same tree `_build_docs_bridge` already reads, before
    it is deleted — it needs no LLM credentials, so it is safe inside the sandboxed span.

    Scope: `docs_bridge.DEFAULT_DOC_ROOTS` (recursively, minus `EXCLUDED_DOC_DIRS`) plus
    **every** top-level file with a documentation extension (ADR 0158 §3 — no name
    allowlist; a root document under its own name used to be invisible). Extension allowlist
    (`DOC_MIRROR_EXTENSIONS`); a file over `DOC_MIRROR_MAX_FILE_BYTES` or one that is not
    valid UTF-8 is skipped, not read. **Never** walks our own materialized repo profile
    (unit D9, ADR 0096 §3/§6) — mirroring our own drafted `AGENTS.md` back as "customer
    documentation" would poison the `tasks/03` subtraction set with its own output.

    Returns `([{"path": <repo-relative posix>, "text": <verbatim>}, ...], stats)`, where
    `stats["agents_claude_files"]` is how many of the returned files matched the
    `agents`/`claude` prefixes — so `tasks/03`/`tasks/05` can tell "they have one" from
    "they do not" without re-walking.
    """
    from agent_core.context import docs_bridge

    def _under_repo_profile_dir(path: Path) -> bool:
        try:
            rel = path.relative_to(clone_dir)
        except ValueError:
            return False
        # Matches the whole collision-ladder family (`.sdlc-agent`, `.sdlc-agent-vyomgrid`,
        # `-2`, `-3`, ...), not just whichever name this particular run resolved to.
        return bool(rel.parts) and rel.parts[0].startswith(SDLC_AGENT_DIR)

    seen: Dict[str, Path] = {}
    for root_name in docs_bridge.DEFAULT_DOC_ROOTS:
        root_dir = clone_dir / root_name
        if not root_dir.is_dir():
            continue
        for path in root_dir.rglob("*"):
            if not path.is_file():
                continue
            if _under_repo_profile_dir(path):
                continue
            rel_to_root = path.relative_to(root_dir)
            if any(part in docs_bridge.EXCLUDED_DOC_DIRS for part in rel_to_root.parts):
                continue
            if path.suffix.lower() not in DOC_MIRROR_EXTENSIONS:
                continue
            seen.setdefault(path.relative_to(clone_dir).as_posix(), path)

    for path in clone_dir.glob("*"):
        if not path.is_file():
            continue
        if _under_repo_profile_dir(path):
            continue
        if path.suffix.lower() not in DOC_MIRROR_EXTENSIONS:
            continue
        seen.setdefault(path.name, path)

    files: list = []
    skipped_oversize = 0
    skipped_unreadable = 0
    agents_claude_files = 0
    for rel in sorted(seen):
        path = seen[rel]
        try:
            if path.stat().st_size > DOC_MIRROR_MAX_FILE_BYTES:
                skipped_oversize += 1
                continue
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            skipped_unreadable += 1
            continue
        files.append({"path": rel, "text": text})
        if path.name.lower().startswith(DOC_MIRROR_AGENT_FILE_PREFIXES):
            agents_claude_files += 1

    stats = {
        "files": len(files),
        "skipped_oversize": skipped_oversize,
        "skipped_unreadable": skipped_unreadable,
        "agents_claude_files": agents_claude_files,
    }
    return files, stats


# Folder report (unit U4, ADR 0142 §1). Breadth-first from the checkout — every
# depth-1 folder before any depth-2, every depth-2 before any depth-3 — deterministic,
# no LLM. Feeds the Product parts tree's pre-labeling and `run_repo_pass`'s evidence.
# Skipped names mirror `discover_doc_mirror_files`'s `.sdlc-agent*` exclusion plus the
# common vendored/build directories.
FOLDER_REPORT_MAX_DEPTH = 3
FOLDER_REPORT_MAX_ENTRIES = 800
_FOLDER_REPORT_SKIP_NAMES = {
    "node_modules", "vendor", "dist", "build", "target", "__pycache__", ".venv",
}


def build_folder_report(clone_dir: Path) -> list:
    """`[{"path": <repo-relative posix>, "depth": 1|2|3}, ...]`, breadth-first, at most
    `FOLDER_REPORT_MAX_ENTRIES`, skipping hidden folders (name starts with `.`) and
    `_FOLDER_REPORT_SKIP_NAMES`. A folder that fails to list (permissions, a symlink
    loop) is silently skipped — this is a display aid, never a step failure. See
    `build_folder_report_with_totals` for the truncation-reporting shape (ADR 0142 §1,
    VD2) both onboarding call sites must use."""
    return build_folder_report_with_totals(clone_dir)[0]


def build_folder_report_with_totals(clone_dir: Path) -> Tuple[list, bool, int]:
    """`(folders, folders_truncated, folders_total)`. `folders` is the same shape as
    `build_folder_report`, capped at `FOLDER_REPORT_MAX_ENTRIES`. `folders_total` is the
    number of folders the breadth-first walk would list within `FOLDER_REPORT_MAX_DEPTH`
    with no budget; `folders_truncated` is whether that total exceeds the budget.
    Breadth-first is what makes truncation safe to report this way: cutting the combined
    list at the budget can only ever leave the *deepest* level partial, never skip a
    shallower one (ADR 0142 §1)."""
    out: list = []
    frontier = [clone_dir]
    depth = 1
    while frontier and depth <= FOLDER_REPORT_MAX_DEPTH:
        children: list = []
        for dir_path in frontier:
            try:
                children.extend(p for p in dir_path.iterdir() if p.is_dir())
            except OSError:
                continue
        children = sorted(
            c for c in children
            if not (c.name.startswith(".") or c.name in _FOLDER_REPORT_SKIP_NAMES)
        )
        out.extend(
            {"path": c.relative_to(clone_dir).as_posix(), "depth": depth} for c in children
        )
        frontier = children
        depth += 1
    total = len(out)
    folders = out[:FOLDER_REPORT_MAX_ENTRIES]
    return folders, total > FOLDER_REPORT_MAX_ENTRIES, total


def _saved_step_outcome(detail: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    """`(status, detail)` for a step whose output must reach the database. Output that was
    only spooled (`spooled`) or refused (`not_saved`) is **not** `done` — the checklist
    shows `error` with the reason, even though the onboard itself carries on."""
    unsaved = detail.get("spooled") or detail.get("not_saved")
    if not unsaved:
        return "done", detail
    what = ", ".join(unsaved) if isinstance(unsaved, list) else "the output"
    reason = f" ({detail['reason']})" if detail.get("reason") else ""
    return "error", {**detail, "error": f"not saved to the database: {what}{reason}"}


def _head_branch_detail(tree: Path) -> Dict[str, Any]:
    """`{"default_branch": <HEAD branch>}` for the `repo_reachable` step (phase-b/40 VD3), or
    `{}` when HEAD is detached or git fails — the branch is a nicety, never a step failure."""
    try:
        proc = subprocess.run(
            ["git", "-C", str(tree), "symbolic-ref", "--short", "HEAD"],
            capture_output=True, text=True, timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return {}
    branch = proc.stdout.strip()
    return {"default_branch": branch} if proc.returncode == 0 and branch else {}


class RepoOnboarderError(RuntimeError):
    pass


class RepoOnboarder:
    """Ephemeral repo onboarding — phase-d/06 D1 (D2's cache isolation retired by ADR 0111).

    Unlike Phase 0's `scripts/bootstrap_repo.py` dev sandbox (forks to the operator's own
    GitHub account, injects a synthetic breaking change, hardcodes a developer's git
    identity), this clones plainly into a temp dir, indexes the clone into the ambient
    `codebase-memory-mcp` store as its own project, `delete_project`s that row once the map
    is built, and deletes the clone — no fork, no durable copy, no fixture data. It builds
    the map in-process via `agent_core.context.codebase_map_project` (ADR 0056 §5 — no
    subprocess into a `scripts/` path, so it runs from a no-checkout install).
    """

    def run(
        self,
        repo_url: Optional[str] = None,
        scan_root: str = "src",
        repo_profile: Optional[str] = None,
        on_progress: Optional[ProgressCallback] = None,
        derive_baseline: Optional[Callable[[Path, Dict[str, Any]], Dict[str, Any]]] = None,
        run_interview: Optional[Callable[[Path, Dict[str, Any]], Dict[str, Any]]] = None,
        report_docs_mirror: Optional[Callable[[Path, Dict[str, Any]], Dict[str, Any]]] = None,
        draft_repo_profile: Optional[Callable[[Path, Dict[str, Any]], Dict[str, Any]]] = None,
        check_repo_profile: Optional[Callable[[Path, Dict[str, Any], ProgressCallback], None]] = None,
        write_repo_docs: Optional[Callable[[Path, Dict[str, Any], ProgressCallback], None]] = None,
        check_brain_claims: Optional[Callable[[Path, Dict[str, Any], ProgressCallback], None]] = None,
        credential: Optional[Tuple[str, str]] = None,
        repo_path: Optional[str] = None,
        compiled_skills: Optional[Dict[str, str]] = None,
        is_reindex: bool = False,
    ) -> Dict[str, Any]:
        """Runs the checklist steps in order, calling `on_progress(step, status, detail)`
        after each one (spec-plan.md Implementation Plan step 2 — per-step progress).
        `step` is one of "repo_reachable", "map_built", "repo_profile", "docs_bridge",
        "derive_baseline"; `status` is "done" or "error". In-process: `materialize()`
        (clone/checkout + map + docs-bridge) then `_finish()` (derive_baseline + assemble).
        The **sandboxed hosted path** (unit X3 / ADR 0070 §5) runs `materialize()` inside
        `agent_core/sandbox.py` in a subprocess instead (`cli.py::_run_materialize_sandboxed`
        + the hidden `_onboard-materialize` subcommand) and calls `_finish()` here in the
        unsandboxed parent — same two methods, not a second onboarding sequence.

        `derive_baseline`, when supplied (unit D1 / ADR 0048 step 6a — the org-scoped
        job-queue invocation passes it, standalone CLI use does not), is called
        `derive_baseline(clone_dir, codebase_map)` **after** `docs_bridge` (unit X3 moved
        it here so it always runs on the already-materialised map, outside the sandboxed
        span it needs LLM credentials during). It draws sections 01/03/12 via the
        input-gated `BaselineDeriver`; it **raises** when no LLM credentials are
        configured, which fails onboarding (Verified Decision D11 — a "successful" onboard
        with a silently empty baseline is the worse state).

        `draft_repo_profile`, when supplied (unit D9, ADR 0096 §3, `tasks/03`), is called
        `draft_repo_profile(clone_dir, codebase_map)` after `report_docs_mirror` so the
        mirror's discovery has already run. **Best-effort**, unlike `derive_baseline`: a
        failure or missing model is reported as the `draft_repo_profile` step's state,
        never a failed onboard — nothing here needs onboarding to hard-fail the way a
        silently-empty architecture baseline does. The caller (`cli/onboard.py`) is the
        one that guards this on the connection's stored profile being empty; this method
        does not re-check that, so passing a non-`None` callback always calls it.

        `repo_path`, when given (unit X3 / ADR 0070 §4 — `agent-cli onboard --repo-path`),
        onboards an existing local checkout: the clone step is skipped entirely and the
        checkout is **not** deleted afterwards. Exactly one of `repo_url` / `repo_path`."""
        if not (repo_url or repo_path):
            raise RepoOnboarderError("onboarding needs one of repo_url or repo_path")
        local_checkout = repo_path is not None
        clone_dir = Path(repo_path).resolve() if local_checkout else Path(tempfile.mkdtemp(prefix="onboard-clone-"))
        try:
            materialized = self.materialize(
                clone_dir=clone_dir,
                scan_root=scan_root,
                repo_url=repo_url,
                local_checkout=local_checkout,
                repo_profile=repo_profile,
                on_progress=on_progress,
                credential=credential,
                is_reindex=is_reindex,
            )
            # Compiled agent skills (unit D18, ADR 0112 §8, spec phase-d/27 `tasks/04`):
            # materialized into the same `.sdlc-agent*/` folder the repo profile uses, with
            # a per-agent fallback to the nine shipped `SKILL.md` (Review Note 7). Never
            # committed — the `.sdlc-agent*/` gitignore rule. Best-effort: a materialization
            # failure never fails an onboard (VD11). Not run on the sandboxed URL-clone path
            # (`cli/onboard.py` calls `materialize`/`_finish` directly and the tree is
            # discarded there); the local-checkout run is where a materialized skill lives.
            try:
                from agent_core.skill_materializer import materialize_compiled_skills

                skill_sources = materialize_compiled_skills(clone_dir, fetched=compiled_skills)
                if on_progress:
                    on_progress(
                        "compiled_skills",
                        "done",
                        {"materialized": len(skill_sources), "sources": skill_sources},
                    )
            except Exception as exc:  # noqa: BLE001 - never fails an onboard (VD11)
                if on_progress:
                    on_progress("compiled_skills", "error", {"error": str(exc)})
            return self._finish(
                materialized,
                on_progress=on_progress,
                derive_baseline=derive_baseline,
                run_interview=run_interview,
                report_docs_mirror=report_docs_mirror,
                draft_repo_profile=draft_repo_profile,
                check_repo_profile=check_repo_profile,
                write_repo_docs=write_repo_docs,
                check_brain_claims=check_brain_claims,
            )
        finally:
            if not local_checkout:
                shutil.rmtree(clone_dir, ignore_errors=True)

    def materialize(
        self,
        *,
        clone_dir: Path,
        scan_root: str = "src",
        repo_url: Optional[str] = None,
        local_checkout: bool = False,
        repo_profile: Optional[str] = None,
        on_progress: Optional[ProgressCallback] = None,
        credential: Optional[Tuple[str, str]] = None,
        is_reindex: bool = False,
    ) -> Dict[str, Any]:
        """Clone-or-checkout, generate the codebase map, and build the docs bridge — the
        span unit X3 / ADR 0070 §5 sandboxes for a `hosted` connection. Does **not** create
        or delete `clone_dir`; the caller owns its lifecycle (`run()` in-process, or the
        sandboxed worker subprocess for the hosted path). Exactly one of `repo_url` /
        `local_checkout=True` (with `clone_dir` already the checkout).

        `is_reindex` (G6): a zero-file map (genuinely empty repo, or everything under an
        excluded/hidden dir — `scan_root` does not scope indexing, see the note at the
        `map_detail["files"] == 0` check below) is worse silent than visible on a
        first-time onboard (D11 shape) — `map_built` reports `"error"` and this method
        raises. On a reindex of a connection that has already onboarded successfully once,
        the same result is surfaced as a non-blocking `"warning"` instead."""
        notify = on_progress or (lambda step, status, detail: None)

        if local_checkout:
            if not clone_dir.is_dir():
                err = f"--repo-path {clone_dir} is not a directory"
                notify("repo_reachable", "error", {"error": err})
                raise RepoOnboarderError(err)
            notify("repo_reachable", "done", {"local_checkout": True, **_head_branch_detail(clone_dir)})
        else:
            try:
                self._clone(repo_url, clone_dir, credential=credential)
            except Exception as exc:
                secrets = [credential[1]] if credential else ()
                notify("repo_reachable", "error", {"error": redact_git_output(str(exc), secrets)})
                raise
            notify("repo_reachable", "done", _head_branch_detail(clone_dir))

        # Repo profile (unit D9, ADR 0096 §6): materialize the hosted document into a
        # collision-resolved hidden folder in the tree — **including** for a local checkout,
        # which is the common case and the one that most needs it. Never `git add`ed, never
        # committed; the tree keeps it as an untracked artifact.
        repo_profile_dir = resolve_repo_profile_dir(clone_dir)
        if repo_profile:
            repo_profile_dir.mkdir(parents=True, exist_ok=True)
            (repo_profile_dir / SDLC_AGENT_SENTINEL).write_text(
                SDLC_AGENT_SENTINEL_TEXT, encoding="utf-8"
            )
            (repo_profile_dir / "AGENTS.md").write_text(repo_profile, encoding="utf-8")

        try:
            map_path = self._generate_map(clone_dir, scan_root, throwaway=not local_checkout)
            map_data = json.loads(map_path.read_text(encoding="utf-8"))
        except Exception as exc:
            notify("map_built", "error", {"error": redact_git_output(str(exc))})
            raise
        folders, folders_truncated, folders_total = build_folder_report_with_totals(clone_dir)
        map_detail = {
            "files": len(map_data.get("files", [])),
            "edges": len(map_data.get("edges", [])),
            "endpoints": len(map_data.get("endpoints", [])),
            "entities": len(map_data.get("entities", [])),
            "folders": folders,
            "folders_truncated": folders_truncated,
            "folders_total": folders_total,
        }
        if map_detail["files"] == 0:
            # G6, corrected: `scan_root` is stored per-connection metadata (Layer 2) but
            # `codebase_map_project.build_map` does not filter by it — indexing always
            # covers the whole checkout, so a 0-file result means the repository has no
            # mappable files at all (empty, or entirely inside an excluded/hidden dir),
            # never a scan-root mismatch. The hint says so rather than pointing at
            # `--scan-root`, which would not fix it.
            hint = "no files were indexed in this repository — check that it isn't empty and that your code isn't entirely inside a hidden or excluded directory"
            if is_reindex:
                notify("map_built", "warning", {**map_detail, "error": hint, "scan_root": scan_root})
            else:
                notify("map_built", "error", {**map_detail, "error": hint, "scan_root": scan_root})
                raise RepoOnboarderError(hint)
        else:
            notify("map_built", "done", map_detail)

        profile_file = repo_profile_dir / "AGENTS.md"
        notify(
            "repo_profile",
            "done",
            {"found": profile_file.is_file(), "folder": repo_profile_dir.name},
        )

        try:
            docs_detail = self._build_docs_bridge(clone_dir)
        except Exception as exc:
            docs_detail = {"error": redact_git_output(str(exc))}
            notify("docs_bridge", "error", docs_detail)
        else:
            notify("docs_bridge", "done", docs_detail)

        return {
            "repo_url": repo_url,
            "scan_root": scan_root,
            "local_checkout": local_checkout,
            "clone_dir": clone_dir,
            "map_data": map_data,
            "map_detail": map_detail,
            "docs_detail": docs_detail,
            "repo_profile_dir": repo_profile_dir.name,
        }

    def _finish(
        self,
        materialized: Dict[str, Any],
        *,
        on_progress: Optional[ProgressCallback] = None,
        derive_baseline: Optional[Callable[[Path, Dict[str, Any]], Dict[str, Any]]] = None,
        run_interview: Optional[Callable[[Path, Dict[str, Any]], Dict[str, Any]]] = None,
        report_docs_mirror: Optional[Callable[[Path, Dict[str, Any]], Dict[str, Any]]] = None,
        draft_repo_profile: Optional[Callable[[Path, Dict[str, Any]], Dict[str, Any]]] = None,
        check_repo_profile: Optional[Callable[[Path, Dict[str, Any], ProgressCallback], None]] = None,
        write_repo_docs: Optional[Callable[[Path, Dict[str, Any], ProgressCallback], None]] = None,
        check_brain_claims: Optional[Callable[[Path, Dict[str, Any], ProgressCallback], None]] = None,
    ) -> Dict[str, Any]:
        """Baseline derivation (needs LLM credentials, unit D1 / ADR 0048 — never
        sandboxed) plus assembling `run()`'s return shape, given an already-`materialize`d
        clone/checkout. Shared by `run()` (in-process `materialize`) and `cli.py`'s
        sandboxed hosted path (subprocess `materialize`)."""
        notify = on_progress or (lambda step, status, detail: None)
        clone_dir = materialized["clone_dir"]
        map_data = materialized["map_data"]
        if derive_baseline is not None:
            try:
                baseline_detail = derive_baseline(clone_dir, map_data)
            except Exception as exc:
                notify("derive_baseline", "error", {"error": redact_git_output(str(exc))})
                raise
            notify("derive_baseline", *_saved_step_outcome(baseline_detail))
        if run_interview is not None:
            # Unit D6 (tasks/02, ADR 0071 §2): best-effort, unlike `derive_baseline` —
            # nothing in this spec requires onboarding to hard-fail without the
            # interview, and it must not change `derive_baseline`'s behavior in any way
            # (Review Note 7).
            try:
                interview_detail = run_interview(clone_dir, map_data)
                notify("interview", *_saved_step_outcome(interview_detail))
            except Exception as exc:  # noqa: BLE001 - best-effort, never fails onboarding
                notify("interview", "error", {"error": redact_git_output(str(exc))})
        if report_docs_mirror is not None:
            # Unit D7 (tasks/02, ADR 0075): best-effort like the interview — discovery
            # needs no LLM credentials, and transport is fail-open-spooled, so a failure
            # here must never fail an onboard.
            try:
                mirror_detail = report_docs_mirror(clone_dir, map_data)
                notify("mirror_docs", *_saved_step_outcome(mirror_detail))
            except Exception as exc:  # noqa: BLE001 - best-effort, never fails onboarding
                notify("mirror_docs", "error", {"error": redact_git_output(str(exc))})
        if draft_repo_profile is not None:
            # Unit D9 (tasks/03, ADR 0096 §3): best-effort like the interview and the
            # doc-mirror report — a drafting failure or a missing model must not fail an
            # onboard the way an empty architecture baseline does. The caller only wires
            # this callback in when the connection's stored profile is empty, so this
            # method never needs to re-check that guard itself.
            try:
                draft_detail = draft_repo_profile(clone_dir, map_data)
                notify("draft_repo_profile", "done", draft_detail)
            except Exception as exc:  # noqa: BLE001 - best-effort, never fails onboarding
                notify("draft_repo_profile", "error", {"error": redact_git_output(str(exc))})
        if check_repo_profile is not None:
            # Unit D9 (tasks/05/06, ADR 0096 §7 / ADR 0098 §4/§5): the contradiction
            # check and the growth check, both "at mirror time" — best-effort like the
            # doc-mirror report. This callback calls `notify` itself (it may emit zero,
            # one, or two step names — `repo_profile_contradiction`,
            # `repo_profile_growth`), so `_finish` does not also auto-notify a single
            # step here the way the other callbacks above do.
            try:
                check_repo_profile(clone_dir, map_data, notify)
            except Exception as exc:  # noqa: BLE001 - best-effort, never fails onboarding
                notify("repo_profile_check", "error", {"error": redact_git_output(str(exc))})
        if write_repo_docs is not None:
            # Unit U41 (ADR 0233 §4, spec phase-b/84 VD8/VD11): the repo docs link check
            # (every read) and the code-written pages (first read / new repo). This
            # callback calls `notify` itself on success; a failure is recorded as the
            # `repo_docs` step's `error` — loud in the caller, which exits 1 — but never
            # fails the read itself, and the previous pages stay as they were.
            try:
                write_repo_docs(clone_dir, map_data, notify)
            except Exception as exc:  # noqa: BLE001 - recorded as the step's error, see above
                notify("repo_docs", "error", {"error": redact_git_output(str(exc))})
        if check_brain_claims is not None:
            # Unit U42 (ADR 0236 §3, spec phase-b/85 VD6/VD7): mark the drafted brain's code
            # claims against the repo docs just written. Same shape as `repo_docs`: the
            # callback notifies itself on success; a failure is the `brain_claims` step's
            # `error` — loud in the caller, which exits 1 — and writes no row for the section.
            try:
                check_brain_claims(clone_dir, map_data, notify)
            except Exception as exc:  # noqa: BLE001 - recorded as the step's error, see above
                notify("brain_claims", "error", {"error": redact_git_output(str(exc))})
        return {
            "repo_url": materialized["repo_url"] or str(clone_dir),
            "scan_root": materialized["scan_root"],
            "local_checkout": materialized["local_checkout"],
            **materialized["map_detail"],
            "docs_bridge": materialized["docs_detail"],
            "codebase_map": map_data,
        }

    def _clone(
        self,
        repo_url: str,
        clone_dir: Path,
        credential: Optional[Tuple[str, str]] = None,
    ) -> None:
        """Clone `repo_url` into `clone_dir` (depth 1). With `credential=(username, secret)`
        (unit X3 / ADR 0070 §3) the secret is injected through a `GIT_ASKPASS` helper —
        never in argv, never in the URL, never in `.git/config`: the username goes in the
        clone URL (it is a literal like `x-access-token`, not a secret), the secret is
        read by the helper from a dedicated env var, and the origin remote is rewritten
        tokenless on success. `credential=None` is byte-identical to the old behaviour, so
        the public-repo and local-mode paths are untouched."""
        env = os.environ.copy()
        env["GIT_TERMINAL_PROMPT"] = "0"  # fail fast, never hang on an interactive prompt
        secret = credential[1] if credential else None
        secrets = [secret] if secret else ()
        clone_url = repo_url
        askpass_path: Optional[Path] = None

        if credential is not None and repo_url.startswith("https://"):
            username, secret = credential
            secrets = [secret]
            clone_url = f"https://{username}@{repo_url[len('https://'):]}"
            askpass_path = clone_dir.parent / f".git-askpass-{clone_dir.name}"
            askpass_path.write_text('#!/bin/sh\nprintf "%s" "$GIT_ASKPASS_SECRET"\n', encoding="utf-8")
            askpass_path.chmod(askpass_path.stat().st_mode | stat.S_IXUSR)
            env["GIT_ASKPASS"] = str(askpass_path)
            env["GIT_ASKPASS_SECRET"] = secret

        try:
            result = subprocess.run(
                ["git", "clone", "--depth", "1", clone_url, str(clone_dir)],
                capture_output=True,
                text=True,
                env=env,
            )
            if result.returncode != 0:
                detail = redact_git_output(result.stderr or result.stdout, secrets)
                raise RepoOnboarderError(
                    f"Failed to clone {redact_git_output(repo_url, secrets)}: {detail}"
                )
            if credential is not None and clone_url != repo_url:
                # Rewrite the remote so no credential (nor the injected username) lands in
                # .git/config even inside the ephemeral clone (ADR 0070 §3).
                subprocess.run(
                    ["git", "-C", str(clone_dir), "remote", "set-url", "origin", repo_url],
                    capture_output=True,
                    text=True,
                )
        finally:
            if askpass_path is not None and askpass_path.exists():
                askpass_path.unlink()

    def _git_fetch(
        self,
        repo_dir: Path,
        remote_url: str,
        refspec: str,
        credential: Optional[Tuple[str, str]] = None,
        *,
        prune: bool = False,
        depth: Optional[int] = None,
    ) -> None:
        """Unit R22 (ADR 0193 / ADR 0070 §1): the one credential-injected fetch operation,
        reused by the clone cache's mirror create, its TTL refresh, and any future
        on-demand extra-ref fetch into a throwaway clone — never a second credential path
        beside `_clone`'s. `repo_dir` may be a bare store or a working checkout; `git -C
        <repo_dir> fetch` works against either. The secret is injected through the same
        `GIT_ASKPASS` helper `_clone` uses — never in argv, never in the URL, never left in
        `repo_dir`'s config (the caller is responsible for pointing `origin` at the
        tokenless URL, exactly as `_clone` does). Unit R22 Review Note 2: `repo_dir` may be
        the **persisted mirror** on the `/home` cache mount — the askpass helper is always
        written under the system temp dir, never beside `repo_dir`, so nothing executable
        ever touches the cache root even transiently."""
        env = os.environ.copy()
        env["GIT_TERMINAL_PROMPT"] = "0"
        secret = credential[1] if credential else None
        secrets = [secret] if secret else ()
        fetch_url = remote_url
        askpass_path: Optional[Path] = None

        if credential is not None and remote_url.startswith("https://"):
            username, secret = credential
            secrets = [secret]
            fetch_url = f"https://{username}@{remote_url[len('https://'):]}"
            askpass_path = Path(tempfile.gettempdir()) / f".git-askpass-fetch-{os.getpid()}-{id(refspec)}"
            askpass_path.write_text('#!/bin/sh\nprintf "%s" "$GIT_ASKPASS_SECRET"\n', encoding="utf-8")
            askpass_path.chmod(askpass_path.stat().st_mode | stat.S_IXUSR)
            env["GIT_ASKPASS"] = str(askpass_path)
            env["GIT_ASKPASS_SECRET"] = secret

        argv = ["git", "-C", str(repo_dir), "fetch"]
        if prune:
            argv.append("--prune")
        if depth is not None:
            argv.extend(["--depth", str(depth)])
        argv.extend([fetch_url, refspec])

        try:
            result = subprocess.run(argv, capture_output=True, text=True, env=env)
            if result.returncode != 0:
                detail = redact_git_output(result.stderr or result.stdout, secrets)
                raise RepoOnboarderError(
                    f"Failed to fetch {redact_git_output(remote_url, secrets)}: {detail}"
                )
        finally:
            if askpass_path is not None and askpass_path.exists():
                askpass_path.unlink()

    def _generate_map(self, clone_dir: Path, scan_root: str, *, throwaway: bool = True) -> Path:
        output_map_path = clone_dir / "codebase-map.json"
        try:
            codebase_map_project.generate_map_file(
                clone_dir,
                output_map_path,
                root=scan_root,
                # An ephemeral clone indexes into the ambient store as its own project and
                # that row is dropped once the map is written (ADR 0111). A `--repo-path`
                # checkout is kept: reuse its project and never delete it — it may be the
                # one a live Claude session serves.
                cleanup_project=throwaway,
            )
        except codebase_map_project.GeneratorError as exc:
            raise RepoOnboarderError(f"Failed to generate codebase-map.json: {exc}") from exc
        return output_map_path

    def _build_docs_bridge(self, clone_dir: Path) -> Dict[str, int]:
        """Indexes the cloned repo's own doc roots (constitution/incidents/docs, if
        present) against the map just generated — the bridge DB lives inside `clone_dir`
        and is deleted with it (D1: no durable server-side artifact beyond the map)."""
        from agent_core.context import docs_bridge

        return docs_bridge.build_index(clone_dir)
