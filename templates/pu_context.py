import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Set


def load_codebase_map(map_path: Path) -> Dict[str, Any]:
    if not map_path.is_file():
        return {}
    try:
        with open(map_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def load_product_rules(rules_path: Path) -> str:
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
    """Extract relevant rule lines or sections from product-rules.md matching file keywords."""
    if not product_rules:
        return []

    lines = product_rules.splitlines()
    relevant_rules = []
    
    # Simple keyword extraction from file names
    keywords = set()
    for f in files:
        name = Path(f).stem.lower()
        # Split by common delimiters
        for part in re.split(r"[._\-]", name):
            if len(part) > 3:
                keywords.add(part)

    # Extract sections or lines containing keywords
    current_section = []
    section_title = ""
    in_section = False

    for line in lines:
        if line.startswith("#"):
            if current_section and any(kw in "".join(current_section).lower() or kw in section_title.lower() for kw in keywords):
                relevant_rules.extend(current_section)
            current_section = [line]
            section_title = line
            in_section = True
        elif in_section:
            current_section.append(line)
        else:
            if any(kw in line.lower() for kw in keywords):
                relevant_rules.append(line)

    if current_section and any(kw in "".join(current_section).lower() or kw in section_title.lower() for kw in keywords):
        relevant_rules.extend(current_section)

    # If no specific rules matched, return the Guardrails section as fallback
    if not relevant_rules:
        guardrails_section = []
        capture = False
        for line in lines:
            if "guardrail" in line.lower() and line.startswith("#"):
                capture = True
            elif line.startswith("#") and capture:
                break
            if capture:
                guardrails_section.append(line)
        return guardrails_section

    return relevant_rules[:100]  # Limit size


def get_pu_context(repo_root: Path, modified_files: List[str]) -> Dict[str, Any]:
    map_path = repo_root / "codebase-map.json"
    rules_path = repo_root / "constitution" / "product" / "product-rules.md"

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
