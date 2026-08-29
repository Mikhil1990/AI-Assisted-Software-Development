import json
import logging
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, Optional

logger = logging.getLogger(__name__)

META_REPO_ROOT = Path(__file__).resolve().parent.parent.parent

ProgressCallback = Callable[[str, str, Dict[str, Any]], None]


class RepoOnboarderError(RuntimeError):
    pass


class RepoOnboarder:
    """Ephemeral repo onboarding — phase-d/06 D1/D2.

    Unlike `DeploymentAgent` (Phase 0's guinea-pig test-fixture pipeline: forks to the
    operator's own GitHub account, injects a synthetic breaking change, hardcodes a
    developer's git identity), this clones plainly, indexes against an isolated
    `codebase-memory-mcp` storage root, and deletes both — no fork, no durable copy, no
    fixture data. It calls the same map-generation script `DeploymentAgent`'s pipeline
    uses (`scripts/codebase_memory_to_codebase_map.py`), not a second implementation.
    """

    def run(
        self,
        repo_url: str,
        scan_root: str = "src",
        product_rules_override: Optional[str] = None,
        on_progress: Optional[ProgressCallback] = None,
        derive_baseline: Optional[Callable[[Path, Dict[str, Any]], Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """Runs the checklist steps in order, calling `on_progress(step, status, detail)`
        after each one (spec-plan.md Implementation Plan step 2 — per-step progress).
        `step` is one of "repo_reachable", "map_built", "product_rules", "derive_baseline",
        "docs_bridge"; `status` is "done" or "error".

        `derive_baseline`, when supplied (unit D1 / ADR 0048 step 6a — the org-scoped
        job-queue invocation passes it, standalone CLI use does not), is called
        `derive_baseline(clone_dir, codebase_map)` after the product-rules step and before
        the clone is deleted. It draws sections 01/03/12 via the input-gated
        `BaselineDeriver`; it **raises** when no LLM credentials are configured, which
        fails onboarding (Verified Decision D11 — a "successful" onboard with a silently
        empty baseline is the worse state)."""
        notify = on_progress or (lambda step, status, detail: None)
        clone_dir = Path(tempfile.mkdtemp(prefix="onboard-clone-"))
        home_override = Path(tempfile.mkdtemp(prefix="onboard-home-"))
        try:
            try:
                self._clone(repo_url, clone_dir)
            except Exception as exc:
                notify("repo_reachable", "error", {"error": str(exc)})
                raise
            notify("repo_reachable", "done", {})

            if product_rules_override:
                rules_path = clone_dir / "constitution" / "product" / "product-rules.md"
                rules_path.parent.mkdir(parents=True, exist_ok=True)
                rules_path.write_text(product_rules_override, encoding="utf-8")

            try:
                map_path = self._generate_map(clone_dir, scan_root, home_override)
                map_data = json.loads(map_path.read_text(encoding="utf-8"))
            except Exception as exc:
                notify("map_built", "error", {"error": str(exc)})
                raise
            map_detail = {
                "files": len(map_data.get("files", [])),
                "edges": len(map_data.get("edges", [])),
                "endpoints": len(map_data.get("endpoints", [])),
                "entities": len(map_data.get("entities", [])),
            }
            notify("map_built", "done", map_detail)

            rules_file = clone_dir / "constitution" / "product" / "product-rules.md"
            if rules_file.is_file():
                notify("product_rules", "done", {"found": True})
            else:
                notify("product_rules", "done", {"found": False})

            if derive_baseline is not None:
                try:
                    baseline_detail = derive_baseline(clone_dir, map_data)
                except Exception as exc:
                    notify("derive_baseline", "error", {"error": str(exc)})
                    raise
                notify("derive_baseline", "done", baseline_detail)

            try:
                docs_detail = self._build_docs_bridge(clone_dir)
            except Exception as exc:
                notify("docs_bridge", "error", {"error": str(exc)})
                docs_detail = {"error": str(exc)}
            else:
                notify("docs_bridge", "done", docs_detail)

            return {
                "repo_url": repo_url,
                "scan_root": scan_root,
                **map_detail,
                "docs_bridge": docs_detail,
                "codebase_map": map_data,
            }
        finally:
            shutil.rmtree(clone_dir, ignore_errors=True)
            shutil.rmtree(home_override, ignore_errors=True)

    def _clone(self, repo_url: str, clone_dir: Path) -> None:
        result = subprocess.run(
            ["git", "clone", "--depth", "1", repo_url, str(clone_dir)],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise RepoOnboarderError(f"Failed to clone {repo_url}: {result.stderr or result.stdout}")

    def _generate_map(self, clone_dir: Path, scan_root: str, home_override: Path) -> Path:
        output_map_path = clone_dir / "codebase-map.json"
        cmd = [
            sys.executable,
            str(META_REPO_ROOT / "scripts" / "codebase_memory_to_codebase_map.py"),
            str(clone_dir),
            "-o",
            str(output_map_path),
            "--root",
            scan_root,
            "--home-override",
            str(home_override),
        ]
        result = subprocess.run(cmd, cwd=str(META_REPO_ROOT), capture_output=True, text=True)
        if result.returncode != 0:
            raise RepoOnboarderError(
                f"Failed to generate codebase-map.json: {result.stderr or result.stdout}"
            )
        logger.info(result.stdout.strip())
        return output_map_path

    def _build_docs_bridge(self, clone_dir: Path) -> Dict[str, int]:
        """Indexes the cloned repo's own doc roots (constitution/incidents/docs, if
        present) against the map just generated — the bridge DB lives inside `clone_dir`
        and is deleted with it (D1: no durable server-side artifact beyond the map)."""
        from agent_core.context import docs_bridge

        return docs_bridge.build_index(clone_dir)
