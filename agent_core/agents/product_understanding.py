import re
from pathlib import Path
from typing import Dict, List, Optional

import yaml

from agent_core.agents.base import BaseAgent
from agent_core.context.context_bus import ContextBus, ProductUnderstandingContext
from agent_core.context.codebase_map import CodebaseMap, ProductRules
from agent_core.models.client import LLMClient

_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)


def _load_synced_docs(docs_dir: Path) -> List[Dict[str, str]]:
    """List docs synced via `agent-cli sync-docs` (Confluence/Notion -> local markdown),
    surfacing just title/source/url per doc — not filtered by relevance to the current
    diff, since these are freeform knowledge-source pages, not graph-traceable code."""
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
    return docs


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
    ):
        super().__init__(llm_client)
        self.map_path = map_path
        self.rules_path = rules_path
        self.docs_dir = docs_dir

    def execute(self, context: ContextBus) -> None:
        """Resolve product understanding context for modified files and update the context bus."""
        # 1. Resolve paths
        repo_root = Path(context.metadata.get("repo_root", ".")).resolve()
        map_file = self.map_path or (repo_root / "codebase-map.json")
        rules_file = self.rules_path or (repo_root / "constitution" / "product" / "product-rules.md")
        docs_dir = self.docs_dir or (repo_root / "constitution" / "docs")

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

        # 7. Construct and save the context
        context.product_understanding = ProductUnderstandingContext(
            modified_files=normalized_modified,
            related_files=list(related_files),
            edges=[edge.model_dump(by_alias=True) for edge in relevant_edges],
            endpoints=[ep.model_dump() for ep in relevant_endpoints],
            entities=[ent.model_dump() for ent in relevant_entities],
            rules=rules,
            synced_docs=_load_synced_docs(docs_dir),
        )
