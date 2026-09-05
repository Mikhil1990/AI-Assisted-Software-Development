import re
from pathlib import Path
from typing import Dict, List, Optional

import yaml

from agent_core.agents.base import BaseAgent
from agent_core.context import docs_bridge
from agent_core.context.context_bus import BlastRadiusScore, ContextBus, ProductUnderstandingContext
from agent_core.context.codebase_map import CodebaseMap, ProductRules
from agent_core.models.client import LLMClient

_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)

# Severity bucket thresholds for BlastRadiusScore.severity_score (whole-map degree of the
# most-connected modified file) — kept as module constants so they're one place to tune.
_SEVERITY_HIGH_DEGREE = 10
_SEVERITY_MEDIUM_DEGREE = 3


def _compute_blast_radius_score(
    codebase_map: CodebaseMap,
    normalized_modified: List[str],
    related_files: set,
    map_file: Path,
) -> BlastRadiusScore:
    """Deterministic (no LLM) blast-radius/severity score plus keystone flags and
    confidence notes, derived purely from codebase-map.json's dependency edges."""
    confidence_notes: List[str] = []
    if not map_file.is_file():
        confidence_notes.append(f"codebase-map.json not found at {map_file} — blast-radius score is graph-blind (all zeros).")
    elif not codebase_map.data.edges:
        confidence_notes.append("codebase-map.json has zero dependency edges — blast-radius score is graph-blind (all zeros).")

    degrees = codebase_map.compute_degrees()
    severity_score = max((degrees.get(f, 0) for f in normalized_modified), default=0)
    if severity_score >= _SEVERITY_HIGH_DEGREE:
        severity_label = "🔴 High"
    elif severity_score >= _SEVERITY_MEDIUM_DEGREE:
        severity_label = "🟡 Medium"
    else:
        severity_label = "🟢 Low"

    for f in normalized_modified:
        if degrees.get(f, 0) == 0 and codebase_map.data.edges:
            confidence_notes.append(f"no dependency-graph edges found for '{f}' in codebase-map.json — its blast radius may be undercounted.")

    all_scanned = set(normalized_modified) | related_files
    keystones_touched = [k for k in codebase_map.get_keystones() if k["file"] in all_scanned]

    return BlastRadiusScore(
        blast_radius=len(related_files),
        severity_score=severity_score,
        severity_label=severity_label,
        keystones_touched=keystones_touched,
        confidence_notes=confidence_notes,
    )


def _load_synced_docs(docs_dir: Path, repo_root: Optional[Path] = None, relevant_files: Optional[set] = None) -> List[Dict[str, str]]:
    """List docs synced via `agent-cli sync-docs` (Confluence/Notion -> local markdown),
    with title/source/url per doc.

    Relevance filtering (Phase C, docs/archive/roadmap/implementation-plan.md § Docs<->Code Bridge
    Index): if the Docs<->Code Bridge Index has been built for this repo
    (`agent-cli index-docs`), only return docs the bridge actually links to
    `relevant_files` — closing the "unfiltered by relevance" gap this field originally
    shipped with. If the bridge hasn't been indexed yet, falls back to the original
    unfiltered behavior (list every synced doc) rather than silently hiding everything."""
    if not docs_dir.is_dir():
        return []
    docs = []
    for path in sorted(docs_dir.glob("*.md")):
        try:
            text = path.read_text(encoding="utf-8")
        except Exception:
            continue
        match = _FRONTMATTER_RE.match(text)
        if not match:
            continue
        try:
            frontmatter = yaml.safe_load(match.group(1)) or {}
        except yaml.YAMLError:
            continue
        if not isinstance(frontmatter, dict):
            continue
        docs.append(
            {
                "title": str(frontmatter.get("title", path.stem)),
                "source": str(frontmatter.get("source", "")),
                "url": str(frontmatter.get("url", "")),
                "path": str(path),
            }
        )

    if not repo_root or relevant_files is None:
        return docs

    relevant_doc_paths = docs_bridge.docs_relevant_to_files(repo_root, relevant_files)
    if relevant_doc_paths is None:  # bridge index not built yet for this repo
        return docs

    return [
        d for d in docs
        if str(Path(d["path"]).resolve().relative_to(repo_root.resolve())) in relevant_doc_paths
    ]


def _load_session_digests(digests_dir: Path, repo_root: Path, relevant_files: set) -> List[Dict[str, object]]:
    """List session digests (Phase D spec 09, task 02) materialized by
    `docs_bridge.materialize_session_digests()` under `<repo_root>/session-digests/`,
    relevance-filtered through the same `docs_bridge.docs_relevant_to_files()` bridge
    `_load_synced_docs` uses above — one retrieval path, no second index (spec-plan.md
    Contracts, ADR 0010's "one engine, not two" reasoning).

    Unlike `_load_synced_docs`, a missing bridge index degrades to *no digests* here
    rather than *unfiltered digests* (Before-you-start: "for digests specifically, to
    'no digests' rather than erroring") — an unindexed digest has no evidence it is
    relevant to this run's files at all, whereas synced docs predate the bridge and
    default to being shown."""
    if not digests_dir.is_dir():
        return []
    digests = []
    for path in sorted(digests_dir.glob("*.md")):
        try:
            text = path.read_text(encoding="utf-8")
        except Exception:
            continue
        match = _FRONTMATTER_RE.match(text)
        if not match:
            continue
        try:
            frontmatter = yaml.safe_load(match.group(1)) or {}
        except yaml.YAMLError:
            continue
        if not isinstance(frontmatter, dict):
            continue
        digests.append(
            {
                "title": str(frontmatter.get("title", path.stem)),
                "session_id": str(frontmatter.get("session_id", path.stem)),
                "reviewed": bool(frontmatter.get("reviewed", False)),
                "path": str(path),
            }
        )

    relevant_doc_paths = docs_bridge.docs_relevant_to_files(repo_root, relevant_files)
    if relevant_doc_paths is None:  # bridge index not built yet for this repo
        return []

    return [
        d for d in digests
        if str(Path(d["path"]).resolve().relative_to(repo_root.resolve())) in relevant_doc_paths
    ]


class ProductUnderstandingAgent(BaseAgent):
    """Product Understanding Agent.

    Indexes, queries, and delivers scoped architectural metadata and product rules
    based on modified file paths.
    """

    def __init__(
        self,
        llm_client: Optional[LLMClient] = None,
        map_path: Optional[Path] = None,
        rules_path: Optional[Path] = None,
        docs_dir: Optional[Path] = None,
        digests_dir: Optional[Path] = None,
    ):
        super().__init__(llm_client)
        self.map_path = map_path
        self.rules_path = rules_path
        self.docs_dir = docs_dir
        self.digests_dir = digests_dir

    def execute(self, context: ContextBus) -> None:
        """Resolve product understanding context for modified files and update the context bus."""
        # 1. Resolve paths
        repo_root = Path(context.metadata.get("repo_root", ".")).resolve()
        map_file = self.map_path or (repo_root / "codebase-map.json")
        if self.rules_path is not None:
            rules_file = self.rules_path
        else:
            # Unit D9 (tasks/06, ADR 0097 §3): the retargeted destination — the
            # collision-resolved repo profile. The old per-repo rules starter this used
            # to point at is no longer written by onboarding at all (ADR 0096 §1).
            from agent_core.agents.onboarding import resolve_repo_profile_dir

            rules_file = resolve_repo_profile_dir(repo_root) / "AGENTS.md"
        docs_dir = self.docs_dir or (repo_root / "constitution" / "docs")
        digests_dir = self.digests_dir or (repo_root / docs_bridge.SESSION_DIGESTS_ROOT)

        # 2. Load codebase map and product rules
        codebase_map = CodebaseMap(map_file)
        product_rules = ProductRules(rules_file)

        # 3. Normalize modified files to match map paths (map root is often "src")
        map_root = (codebase_map.data.root or "").strip("/")
        normalized_modified = []
        for f in context.modified_files:
            clean_f = f.lstrip("./")
            if map_root and clean_f.startswith(f"{map_root}/"):
                clean_f = clean_f[len(map_root) + 1 :]
            normalized_modified.append(clean_f)

        # 4. Trace dependencies (1-hop and 2-hop)
        related_files = codebase_map.trace_dependencies(normalized_modified, max_depth=2)
        all_scanned_files = set(normalized_modified).union(related_files)

        # 5. Filter relevant endpoints, entities, and edges
        relevant_endpoints = codebase_map.get_relevant_endpoints(all_scanned_files)
        relevant_entities = codebase_map.get_relevant_entities(all_scanned_files)
        relevant_edges = codebase_map.get_relevant_edges(all_scanned_files)

        # 6. Extract relevant product rules
        rules = product_rules.extract_rules_for_files(list(all_scanned_files))

        # 7. Deterministic blast-radius/severity score (graph-degree-based, not an LLM guess)
        blast_radius_score = _compute_blast_radius_score(codebase_map, normalized_modified, related_files, map_file)

        # 8. Construct and save the context
        context.product_understanding = ProductUnderstandingContext(
            modified_files=normalized_modified,
            related_files=list(related_files),
            edges=[edge.model_dump(by_alias=True) for edge in relevant_edges],
            endpoints=[ep.model_dump() for ep in relevant_endpoints],
            entities=[ent.model_dump() for ent in relevant_entities],
            rules=rules,
            synced_docs=_load_synced_docs(docs_dir, repo_root=repo_root, relevant_files=all_scanned_files),
            session_digests=_load_session_digests(digests_dir, repo_root=repo_root, relevant_files=all_scanned_files),
            blast_radius_score=blast_radius_score,
        )
