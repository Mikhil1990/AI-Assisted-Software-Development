import logging
import tempfile
from pathlib import Path
from typing import Optional, Tuple
from urllib.parse import urlparse

import requests

from agent_core.agents.change_impact import ChangeImpactAnalysisAgent
from agent_core.agents.product_understanding import ProductUnderstandingAgent
from agent_core.cli_config import truncate_diff
from agent_core.context.context_bus import ContextBus
from agent_core.models.client import UnifiedLLMClient

logger = logging.getLogger(__name__)


def fetch_artifact(uri: str, dest: Path) -> Path:
    """Download or copy a tenant artifact (codebase map, constitution) to a local path."""
    parsed = urlparse(uri)
    if parsed.scheme in ("http", "https"):
        resp = requests.get(uri, timeout=60)
        resp.raise_for_status()
        dest.write_bytes(resp.content)
        return dest
    if parsed.scheme == "file":
        source = Path(parsed.path or parsed.netloc)
    else:
        source = Path(uri)
    if not source.is_absolute():
        source = Path.cwd() / source
    if not source.is_file():
        raise FileNotFoundError(f"Artifact not found: {uri} (resolved: {source})")
    dest.write_bytes(source.read_bytes())
    return dest


def prepare_tenant_artifacts(
    codebase_map_uri: str,
    constitution_uri: str,
) -> Tuple[Path, Path, tempfile.TemporaryDirectory]:
    """Fetch tenant artifacts into a temporary directory; caller must keep temp_dir alive."""
    temp_dir = tempfile.TemporaryDirectory(prefix="agent-tenant-")
    base = Path(temp_dir.name)
    map_path = fetch_artifact(codebase_map_uri, base / "codebase-map.json")
    rules_path = fetch_artifact(constitution_uri, base / "product-rules.md")
    return map_path, rules_path, temp_dir


def run_change_impact_pipeline(
    context: ContextBus,
    llm_client: UnifiedLLMClient,
    map_path: Optional[Path] = None,
    rules_path: Optional[Path] = None,
) -> str:
    """Run PU → CIA pipeline and return the impact report."""
    pu_agent = ProductUnderstandingAgent(llm_client, map_path=map_path, rules_path=rules_path)
    pu_agent.execute(context)

    cia_agent = ChangeImpactAnalysisAgent(llm_client)
    cia_agent.execute(context)

    return context.change_impact_report or "No change impact report generated."


def build_context_from_pr(
    diff: str,
    modified_files: list,
    metadata: dict,
    repo_root: Optional[str] = None,
) -> ContextBus:
    return ContextBus(
        git_diff=truncate_diff(diff),
        modified_files=modified_files,
        metadata={"repo_root": repo_root or ".", "pr": metadata},
    )
