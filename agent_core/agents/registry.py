"""Derived agent registry (spec: phase-d/02, D1).

`get_agent_registry` walks `agent_core/agents/` for its module inventory — adding or
removing an agent module changes the registry with no other code touched. The per-agent
skill path and architecture-blocks link are also discovered by directory/file existence,
not hand-listed. Only the HITL row mapping is curated (linking to specific rows in
docs/product/hitl-decision-model.md inherently requires judgment) — an agent module with
no entry in `_HITL_ROWS` simply gets an empty list, per D1's "record as absent, not an
error."

No prose description is stored anywhere here (D1) — callers link out to the
architecture-blocks page and the HITL doc instead of restating what an agent does.
"""

import pkgutil
from pathlib import Path
from typing import List, Optional, TypedDict

from agent_core import cli_config

_AGENTS_DIR = Path(__file__).parent
_REPO_ROOT = _AGENTS_DIR.parent.parent
_SKILLS_DIR = _REPO_ROOT / "claude_plugin" / "skills"
_BLOCKS_DIR = _REPO_ROOT / "docs" / "architecture" / "blocks"

HITL_DOC_PATH = "docs/product/hitl-decision-model.md"

_EXCLUDE_MODULES = {"__init__", "base", "registry"}

_HITL_ROWS = {
    "change_impact": [7],
    "code_correction": [8, 9],
    "feature_planning": [1, 2, 3, 4],
    "feature_build": [5, 6],
    # Track C (ADR 0061). R6 (Infrastructure read) opens no gate. R7 adds the cloud-change
    # gate (HITL row 11, ADR 0063). The DevOps re-run/author gate (R8/R9) reuses row 11;
    # the SRE digest (R10) opens no gate.
    "infrastructure": [11],
    "devops": [11],
    "sre": [],
}


class AgentRegistryEntry(TypedDict):
    name: str
    skill_path: Optional[str]
    architecture_blocks_link: Optional[str]
    hitl_doc: str
    hitl_rows: List[int]
    provider: str
    model: Optional[str]


def _iter_agent_module_names() -> List[str]:
    return sorted(
        m.name
        for m in pkgutil.iter_modules([str(_AGENTS_DIR)])
        if m.name not in _EXCLUDE_MODULES
    )


def _skill_path(name: str) -> Optional[str]:
    kebab = name.replace("_", "-")
    return f"claude_plugin/skills/{kebab}/" if (_SKILLS_DIR / kebab).is_dir() else None


def _architecture_blocks_link(name: str) -> Optional[str]:
    kebab = name.replace("_", "-")
    matches = sorted(_BLOCKS_DIR.glob(f"{kebab}*.md")) if _BLOCKS_DIR.is_dir() else []
    return f"docs/architecture/blocks/{matches[0].name}" if matches else None


def get_agent_registry(repo_root: Optional[Path] = None) -> List[AgentRegistryEntry]:
    """Every module in `agent_core/agents/` (excluding `__init__`, `base`, and this
    module), each with its skill path (or null), architecture-blocks link (or null),
    HITL doc rows, and resolved model/provider (D5 — via the same
    `cli_config.load_config(repo_root, agent=<name>)` path the CLI itself uses)."""
    root = repo_root or _REPO_ROOT
    entries: List[AgentRegistryEntry] = []
    for name in _iter_agent_module_names():
        config = cli_config.load_config(root, agent=name)
        entries.append(
            AgentRegistryEntry(
                name=name,
                skill_path=_skill_path(name),
                architecture_blocks_link=_architecture_blocks_link(name),
                hitl_doc=HITL_DOC_PATH,
                hitl_rows=_HITL_ROWS.get(name, []),
                provider=config.provider,
                model=config.model,
            )
        )
    return entries
