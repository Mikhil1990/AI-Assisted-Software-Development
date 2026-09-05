import json
import os
from pathlib import Path
from typing import Any, Dict, List, Set

# Unit D9 (tasks/06, ADR 0097 §3): mirrors `agent_core/agents/onboarding.py`'s
# `resolve_repo_profile_dir` / `SDLC_AGENT_SENTINEL` — this file is a standalone
# GitHub Action template with no `agent_core` import (it ships in the Action image,
# imported nowhere in-tree), so the collision-ladder lookup is duplicated here rather
# than shared. Keep the two in sync if the ladder rule ever changes.
_SDLC_AGENT_DIR = ".sdlc-agent"
_SDLC_AGENT_SENTINEL = ".sdlc-agent-runtime"


def resolve_repo_profile_dir(tree_root: Path) -> Path:
    primary = tree_root / _SDLC_AGENT_DIR
    if not primary.exists() or (primary / _SDLC_AGENT_SENTINEL).is_file():
        return primary
    n = 0
    while True:
        suffix = "-vyomgrid" if n == 0 else f"-vyomgrid-{n + 1}"
        candidate = tree_root / f"{_SDLC_AGENT_DIR}{suffix}"
        if not candidate.exists() or (candidate / _SDLC_AGENT_SENTINEL).is_file():
            return candidate
        n += 1


def load_codebase_map(map_path: Path) -> Dict[str, Any]:
    if not map_path.is_file():
        return {}
    try:
        with open(map_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def load_product_rules(rules_path: Path) -> str:
    """Reads the repo profile at `rules_path` (unit D9, ADR 0097 §3 — retargeted from
    the old per-repo rules starter this used to read)."""
    if not rules_path.is_file():
        return ""
    try:
        return rules_path.read_text(encoding="utf-8")
    except Exception:
        return ""


def trace_dependencies(
    modified_files: List[str], edges: List[Dict[str, str]], max_depth: int = 2
) -> Set[str]:
    """Trace 1-hop and 2-hop dependencies (both incoming and outgoing)."""
    related: Set[str] = set()
    current_layer = set(modified_files)

    # Build adjacency list
    adj: Dict[str, List[str]] = {}
    for edge in edges:
        f = edge.get("from")
        t = edge.get("to")
        if f and t:
            adj.setdefault(f, []).append(t)
            adj.setdefault(t, []).append(f)  # Bidirectional traversal for blast radius

    for _ in range(max_depth):
        next_layer = set()
        for node in current_layer:
            for neighbor in adj.get(node, []):
                if neighbor not in related and neighbor not in modified_files:
                    next_layer.add(neighbor)
                    related.add(neighbor)
        current_layer = next_layer
        if not current_layer:
            break

    return related


def extract_rules_for_files(product_rules: str, files: List[str]) -> List[str]:
    """Every line of the repo profile (unit D9, ADR 0097 §3) — against an ~80-line,
    five-section document in which every line is relevant, keyword extraction is worse
    than useless: it can only drop lines a real session needed. `files` is kept for
    call-site compatibility and intentionally unused. No length cap, no
    Guardrails-section fallback — both were silent data loss against a document this
    short."""
    if not product_rules:
        return []
    return product_rules.splitlines()


def get_pu_context(repo_root: Path, modified_files: List[str]) -> Dict[str, Any]:
    map_path = repo_root / "codebase-map.json"
    rules_path = resolve_repo_profile_dir(repo_root) / "AGENTS.md"

    codebase_map = load_codebase_map(map_path)
    product_rules = load_product_rules(rules_path)

    edges = codebase_map.get("edges", [])
    endpoints = codebase_map.get("endpoints", [])
    entities = codebase_map.get("entities", [])

    # Normalize modified files paths relative to repo root or scan root
    root_prefix = codebase_map.get("root", "")
    normalized_modified = []
    for f in modified_files:
        # Strip leading slash or dot slash
        clean_f = f.lstrip("./")
        normalized_modified.append(clean_f)

    related_files = trace_dependencies(normalized_modified, edges, max_depth=2)

    all_scanned_files = set(normalized_modified).union(related_files)

    # Filter endpoints
    relevant_endpoints = []
    for ep in endpoints:
        handler = ep.get("handler_file", "")
        if any(handler in f or f in handler for f in all_scanned_files):
            relevant_endpoints.append(ep)

    # Filter entities
    relevant_entities = []
    for ent in entities:
        file_path = ent.get("file", "")
        if any(file_path in f or f in file_path for f in all_scanned_files):
            relevant_entities.append(ent)

    # Filter edges
    relevant_edges = []
    for edge in edges:
        f = edge.get("from", "")
        t = edge.get("to", "")
        if f in all_scanned_files or t in all_scanned_files:
            relevant_edges.append(edge)

    rules = extract_rules_for_files(product_rules, list(all_scanned_files))

    return {
        "modified_files": normalized_modified,
        "related_files": list(related_files),
        "edges": relevant_edges,
        "endpoints": relevant_endpoints,
        "entities": relevant_entities,
        "rules": rules,
    }
