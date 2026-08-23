import json
import logging
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict

logger = logging.getLogger(__name__)

META_REPO_ROOT = Path(__file__).resolve().parent.parent.parent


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

    def run(self, repo_url: str, scan_root: str = "src") -> Dict[str, Any]:
        clone_dir = Path(tempfile.mkdtemp(prefix="onboard-clone-"))
        home_override = Path(tempfile.mkdtemp(prefix="onboard-home-"))
        try:
            self._clone(repo_url, clone_dir)
            map_path = self._generate_map(clone_dir, scan_root, home_override)
            data = json.loads(map_path.read_text(encoding="utf-8"))
            return {
                "repo_url": repo_url,
                "scan_root": scan_root,
                "files": len(data.get("files", [])),
                "edges": len(data.get("edges", [])),
                "endpoints": len(data.get("endpoints", [])),
                "entities": len(data.get("entities", [])),
                "codebase_map": data,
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
