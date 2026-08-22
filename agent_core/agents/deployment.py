import logging
import subprocess
import sys
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

META_REPO_ROOT = Path(__file__).resolve().parent.parent.parent


class DeploymentAgent:
    """Deployment Agent — onboard a GitHub repository for agent workflows.

    Given a repository URL, runs the full Phase 0 bootstrap pipeline:
    fork/clone, codebase map, product constitution, CI workflow, victim branch.
    """

    def run(
        self,
        repo_url: str,
        clone_dir: Optional[str] = None,
        scan_root: str = "src",
        dry_run: bool = False,
    ) -> int:
        bootstrap_script = META_REPO_ROOT / "scripts" / "bootstrap_repo.py"
        if not bootstrap_script.is_file():
            raise FileNotFoundError(f"Bootstrap script not found: {bootstrap_script}")

        cmd = [sys.executable, str(bootstrap_script), repo_url, "--scan-root", scan_root]
        if clone_dir:
            cmd.extend(["--clone-dir", clone_dir])
        if dry_run:
            cmd.append("--dry-run")

        logger.info("Running deployment pipeline for %s", repo_url)
        result = subprocess.run(cmd, cwd=str(META_REPO_ROOT), check=False)
        return result.returncode
