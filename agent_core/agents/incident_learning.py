import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from agent_core.agents.base import BaseAgent
from agent_core.context.codebase_map import CodebaseMap
from agent_core.context.context_bus import ContextBus, IncidentRecord
from agent_core.git_context import run_command
from agent_core.integrations.observability.base import query_observability
from agent_core.models.tenant import AzureEnvironment, TenantEnvironment

logger = logging.getLogger(__name__)

FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n(.*)$", re.DOTALL)


def _parse_postmortem(path: Path) -> Optional[Dict[str, Any]]:
    """Parse a postmortem markdown file with YAML frontmatter into a dict."""
    try:
        text = path.read_text(encoding="utf-8")
    except Exception as e:
        logger.warning("Failed to read postmortem %s: %s", path, e)
        return None

    match = FRONTMATTER_RE.match(text)
    if not match:
        logger.warning("Postmortem %s has no YAML frontmatter, skipping", path)
        return None

    try:
        frontmatter = yaml.safe_load(match.group(1)) or {}
    except yaml.YAMLError as e:
        logger.warning("Failed to parse frontmatter in %s: %s", path, e)
        return None

    if not isinstance(frontmatter, dict) or "title" not in frontmatter:
        logger.warning("Postmortem %s frontmatter missing required 'title' field, skipping", path)
        return None

    frontmatter["body"] = match.group(2).strip()
    return frontmatter


def _tenant_env_for_observability(provider: str, binding: str) -> Optional[TenantEnvironment]:
    """Build a `TenantEnvironment` in-process from a postmortem's own fields — no org id, no
    tenant-registry lookup, mirroring `agent_core/cli/_common.py::_tenant_env_for_cloud`'s
    shape (ADR 0124 §2). Only Azure Monitor needs a binding today; `None` for an unrecognized
    provider is not an error — `query_observability` itself raises the descriptive `ValueError`."""
    if provider == "azure":
        return TenantEnvironment(
            tenant_id="local",
            cloud_provider="azure",
            azure=AzureEnvironment(log_analytics_workspace_id=binding or None),
        )
    if provider in ("aws", "gcp"):
        return TenantEnvironment(tenant_id="local", cloud_provider=provider)
    return None


def _files_from_commit(repo_root: Path, commit: str) -> List[str]:
    code, out, _ = run_command(["git", "show", "--name-only", "--pretty=format:", commit], repo_root)
    if code != 0:
        logger.warning("Could not resolve files for commit %s", commit)
        return []
    return [line.strip() for line in out.splitlines() if line.strip()]


class IncidentLearningAgent(BaseAgent):
    """Incident Learning Agent.

    MVP: ingests postmortems from a local markdown folder (`<repo>/incidents/*.md`),
    resolves which files each incident's root cause touched (either from the
    postmortem's own `files` frontmatter, or by looking up the referenced fix/break
    commit via git), and correlates that against the current set of modified/related
    files so downstream agents (Change Impact Analysis) can cite past incidents on
    code that has caused trouble before.
    """

    def __init__(self, incidents_dir: Optional[Path] = None):
        super().__init__(llm_client=None)
        self.incidents_dir = incidents_dir

    def execute(self, context: ContextBus) -> None:
        repo_root = Path(context.metadata.get("repo_root", ".")).resolve()
        incidents_dir = self.incidents_dir or (repo_root / "incidents")

        if not incidents_dir.is_dir():
            context.past_incidents = []
            return

        candidate_files = set(context.modified_files)
        if context.product_understanding:
            candidate_files.update(context.product_understanding.modified_files)
            candidate_files.update(context.product_understanding.related_files)
        candidate_basenames = {Path(f).name for f in candidate_files}

        # ADR 0125 VD8: same load/degrade shape as ProductUnderstandingAgent — a
        # missing or edge-less map means graph-adjacency matching contributes
        # nothing this run, not an exception.
        codebase_map = CodebaseMap(repo_root / "codebase-map.json")
        has_graph = bool(codebase_map.data.edges)

        records: List[IncidentRecord] = []
        blind_spots: List[str] = []
        for postmortem_path in sorted(incidents_dir.glob("*.md")):
            data = _parse_postmortem(postmortem_path)
            if not data:
                continue

            files = list(data.get("files") or [])
            commit = str(data.get("commit") or "")
            if not files and commit:
                files = _files_from_commit(repo_root, commit)

            if not files:
                blind_spots.append(
                    f"postmortem '{data.get('title', postmortem_path.stem)}' ({postmortem_path.name}) has no "
                    "'files' frontmatter and no resolvable 'commit' — it cannot be correlated against this diff."
                )
                continue

            match_basis: Dict[str, str] = {}
            for f in files:
                if f in candidate_files:
                    match_basis[f] = "exact_path"
                elif Path(f).name in candidate_basenames:
                    match_basis[f] = "basename"
                elif has_graph and candidate_files & codebase_map.trace_dependencies([f], max_depth=1):
                    match_basis[f] = "graph_neighbor"
            matched = sorted(match_basis)
            if not matched:
                continue

            title = str(data.get("title", postmortem_path.stem))
            enrichment: Optional[dict] = None
            provider = data.get("observability_provider")
            ref = data.get("observability_ref")
            if provider and ref:
                tenant_env = _tenant_env_for_observability(
                    str(provider), str(data.get("observability_binding") or "")
                )
                try:
                    signal = query_observability(str(provider), str(ref), tenant_env=tenant_env)
                    enrichment = signal.to_postmortem_dict()
                except Exception as exc:  # noqa: BLE001 - ADR 0124 §3: enrichment failure is a blind spot, never an exception
                    blind_spots.append(
                        f"postmortem '{title}' ({postmortem_path.name}) named observability "
                        f"provider '{provider}' but enrichment failed: {exc}"
                    )

            records.append(
                IncidentRecord(
                    title=title,
                    date=str(data.get("date", "")),
                    severity=str(data.get("severity", "")),
                    summary=str(data.get("summary", "")) or data.get("body", "")[:280],
                    files=files,
                    commit=commit,
                    postmortem_path=str(postmortem_path),
                    matched_files=matched,
                    match_basis=match_basis,
                    enrichment=enrichment,
                )
            )

        context.past_incidents = records
        if blind_spots:
            context.metadata["incident_blind_spots"] = blind_spots
