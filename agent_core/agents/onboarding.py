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

# Documentation mirror discovery (unit D7, ADR 0075). The walk stays strictly inside the
# recognized documentation roots (`docs_bridge.DEFAULT_DOC_ROOTS`) plus a small, named set
# of top-level files — never an arbitrary source file, which is the exact custody boundary
# ADR 0075 drew. Filtered by an extension allowlist (a binary file dropped under `docs/`
# must not be read as text) and a per-file size ceiling (one oversized generated file is
# skipped, the batch still ships).
DOC_MIRROR_EXTENSIONS = (".md", ".mdx", ".txt", ".rst")
DOC_MIRROR_MAX_FILE_BYTES = 1_048_576  # 1 MiB
DOC_MIRROR_TOPLEVEL_PREFIXES = ("readme", "contributing", "changelog")


def discover_doc_mirror_files(clone_dir: Path) -> Tuple[list, Dict[str, Any]]:
    """Walk the recognized documentation roots of an already-materialized clone/checkout
    and return the verbatim text of every qualifying file, for the documentation mirror
    (unit D7, ADR 0075). Runs on the same tree `_build_docs_bridge` already reads, before
    it is deleted — it needs no LLM credentials, so it is safe inside the sandboxed span.

    Scope: `docs_bridge.DEFAULT_DOC_ROOTS` (recursively, minus `EXCLUDED_DOC_DIRS`) plus
    top-level README*/CONTRIBUTING*/CHANGELOG* files. Extension allowlist
    (`DOC_MIRROR_EXTENSIONS`); a file over `DOC_MIRROR_MAX_FILE_BYTES` or one that is not
    valid UTF-8 is skipped, not read.

    Returns `([{"path": <repo-relative posix>, "text": <verbatim>}, ...], stats)`.
    """
    from agent_core.context import docs_bridge

    seen: Dict[str, Path] = {}
    for root_name in docs_bridge.DEFAULT_DOC_ROOTS:
        root_dir = clone_dir / root_name
        if not root_dir.is_dir():
            continue
        for path in root_dir.rglob("*"):
            if not path.is_file():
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
        if path.suffix.lower() not in DOC_MIRROR_EXTENSIONS:
            continue
        if not path.name.lower().startswith(DOC_MIRROR_TOPLEVEL_PREFIXES):
            continue
        seen.setdefault(path.name, path)

    files: list = []
    skipped_oversize = 0
    skipped_unreadable = 0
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

    stats = {
        "files": len(files),
        "skipped_oversize": skipped_oversize,
        "skipped_unreadable": skipped_unreadable,
    }
    return files, stats


class RepoOnboarderError(RuntimeError):
    pass


class RepoOnboarder:
    """Ephemeral repo onboarding — phase-d/06 D1/D2.

    Unlike Phase 0's `scripts/bootstrap_repo.py` dev sandbox (forks to the operator's own
    GitHub account, injects a synthetic breaking change, hardcodes a developer's git
    identity), this clones plainly, indexes against an isolated
    `codebase-memory-mcp` storage root, and deletes both — no fork, no durable copy, no
    fixture data. It builds the map in-process via
    `agent_core.context.codebase_map_project` (ADR 0056 §5 — no subprocess into a
    `scripts/` path, so it runs from a no-checkout install).
    """

    def run(
        self,
        repo_url: Optional[str] = None,
        scan_root: str = "src",
        product_rules_override: Optional[str] = None,
        on_progress: Optional[ProgressCallback] = None,
        derive_baseline: Optional[Callable[[Path, Dict[str, Any]], Dict[str, Any]]] = None,
        run_interview: Optional[Callable[[Path, Dict[str, Any]], Dict[str, Any]]] = None,
        report_docs_mirror: Optional[Callable[[Path, Dict[str, Any]], Dict[str, Any]]] = None,
        credential: Optional[Tuple[str, str]] = None,
        repo_path: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Runs the checklist steps in order, calling `on_progress(step, status, detail)`
        after each one (spec-plan.md Implementation Plan step 2 — per-step progress).
        `step` is one of "repo_reachable", "map_built", "product_rules", "docs_bridge",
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

        `repo_path`, when given (unit X3 / ADR 0070 §4 — `agent-cli onboard --repo-path`),
        onboards an existing local checkout: the clone step is skipped entirely and the
        checkout is **not** deleted afterwards. Exactly one of `repo_url` / `repo_path`."""
        if not (repo_url or repo_path):
            raise RepoOnboarderError("onboarding needs one of repo_url or repo_path")
        local_checkout = repo_path is not None
        clone_dir = Path(repo_path).resolve() if local_checkout else Path(tempfile.mkdtemp(prefix="onboard-clone-"))
        home_override = Path(tempfile.mkdtemp(prefix="onboard-home-"))
        try:
            materialized = self.materialize(
                clone_dir=clone_dir,
                home_override=home_override,
                scan_root=scan_root,
                repo_url=repo_url,
                local_checkout=local_checkout,
                product_rules_override=product_rules_override,
                on_progress=on_progress,
                credential=credential,
            )
            return self._finish(
                materialized,
                on_progress=on_progress,
                derive_baseline=derive_baseline,
                run_interview=run_interview,
                report_docs_mirror=report_docs_mirror,
            )
        finally:
            if not local_checkout:
                shutil.rmtree(clone_dir, ignore_errors=True)
            shutil.rmtree(home_override, ignore_errors=True)

    def materialize(
        self,
        *,
        clone_dir: Path,
        home_override: Path,
        scan_root: str = "src",
        repo_url: Optional[str] = None,
        local_checkout: bool = False,
        product_rules_override: Optional[str] = None,
        on_progress: Optional[ProgressCallback] = None,
        credential: Optional[Tuple[str, str]] = None,
    ) -> Dict[str, Any]:
        """Clone-or-checkout, generate the codebase map, and build the docs bridge — the
        span unit X3 / ADR 0070 §5 sandboxes for a `hosted` connection. Does **not** create
        or delete `clone_dir` / `home_override`; the caller owns their lifecycle (`run()`
        in-process, or the sandboxed worker subprocess for the hosted path). Exactly one of
        `repo_url` / `local_checkout=True` (with `clone_dir` already the checkout)."""
        notify = on_progress or (lambda step, status, detail: None)
        home_override.mkdir(parents=True, exist_ok=True)

        if local_checkout:
            if not clone_dir.is_dir():
                err = f"--repo-path {clone_dir} is not a directory"
                notify("repo_reachable", "error", {"error": err})
                raise RepoOnboarderError(err)
            notify("repo_reachable", "done", {"local_checkout": True})
        else:
            try:
                self._clone(repo_url, clone_dir, credential=credential)
            except Exception as exc:
                secrets = [credential[1]] if credential else ()
                notify("repo_reachable", "error", {"error": redact_git_output(str(exc), secrets)})
                raise
            notify("repo_reachable", "done", {})

        if product_rules_override and not local_checkout:
            rules_path = clone_dir / "constitution" / "product" / "product-rules.md"
            rules_path.parent.mkdir(parents=True, exist_ok=True)
            rules_path.write_text(product_rules_override, encoding="utf-8")

        try:
            map_path = self._generate_map(clone_dir, scan_root, home_override)
            map_data = json.loads(map_path.read_text(encoding="utf-8"))
        except Exception as exc:
            notify("map_built", "error", {"error": redact_git_output(str(exc))})
            raise
        map_detail = {
            "files": len(map_data.get("files", [])),
            "edges": len(map_data.get("edges", [])),
            "endpoints": len(map_data.get("endpoints", [])),
            "entities": len(map_data.get("entities", [])),
        }
        notify("map_built", "done", map_detail)

        rules_file = clone_dir / "constitution" / "product" / "product-rules.md"
        notify("product_rules", "done", {"found": rules_file.is_file()})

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
        }

    def _finish(
        self,
        materialized: Dict[str, Any],
        *,
        on_progress: Optional[ProgressCallback] = None,
        derive_baseline: Optional[Callable[[Path, Dict[str, Any]], Dict[str, Any]]] = None,
        run_interview: Optional[Callable[[Path, Dict[str, Any]], Dict[str, Any]]] = None,
        report_docs_mirror: Optional[Callable[[Path, Dict[str, Any]], Dict[str, Any]]] = None,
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
            notify("derive_baseline", "done", baseline_detail)
        if run_interview is not None:
            # Unit D6 (tasks/02, ADR 0071 §2): best-effort, unlike `derive_baseline` —
            # nothing in this spec requires onboarding to hard-fail without the
            # interview, and it must not change `derive_baseline`'s behavior in any way
            # (Review Note 7).
            try:
                interview_detail = run_interview(clone_dir, map_data)
                notify("interview", "done", interview_detail)
            except Exception as exc:  # noqa: BLE001 - best-effort, never fails onboarding
                notify("interview", "error", {"error": redact_git_output(str(exc))})
        if report_docs_mirror is not None:
            # Unit D7 (tasks/02, ADR 0075): best-effort like the interview — discovery
            # needs no LLM credentials, and transport is fail-open-spooled, so a failure
            # here must never fail an onboard.
            try:
                mirror_detail = report_docs_mirror(clone_dir, map_data)
                notify("mirror_docs", "done", mirror_detail)
            except Exception as exc:  # noqa: BLE001 - best-effort, never fails onboarding
                notify("mirror_docs", "error", {"error": redact_git_output(str(exc))})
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

    def _generate_map(self, clone_dir: Path, scan_root: str, home_override: Path) -> Path:
        output_map_path = clone_dir / "codebase-map.json"
        try:
            codebase_map_project.generate_map_file(
                clone_dir,
                output_map_path,
                root=scan_root,
                home_override=str(home_override),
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
