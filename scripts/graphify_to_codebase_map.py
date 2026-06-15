#!/usr/bin/env python3
"""Normalize Graphify graph.json → Phase 0 codebase-map.json schema."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _node_label(node: dict[str, Any]) -> str:
    return node.get("id") or node.get("label") or node.get("name") or ""


def _node_file(node: dict[str, Any]) -> str | None:
    for key in ("file", "path", "source", "location", "source_file"):
        val = node.get(key)
        if isinstance(val, str) and val:
            return val
    meta = node.get("metadata") or {}
    if isinstance(meta, dict):
        for key in ("file", "path", "source_file"):
            val = meta.get(key)
            if isinstance(val, str) and val:
                return val
    return None


def _is_endpoint(node: dict[str, Any]) -> bool:
    label = node.get("label", "")
    fpath = _node_file(node) or ""
    # In C# / eShop, endpoints are methods in Controllers or Apis files
    is_method = label.startswith(".") and label.endswith("()")
    in_api_or_controller = "apis/" in fpath.lower() or "controllers/" in fpath.lower() or "quickstart/" in fpath.lower()
    return is_method and in_api_or_controller


def _is_entity(node: dict[str, Any]) -> bool:
    label = node.get("label", "")
    fpath = _node_file(node) or ""
    # In C# / eShop, entities are classes in Model/Models/Entities/DTOs folders
    is_class = not label.startswith(".") and not label.endswith(".cs")
    in_model_or_entity = "model/" in fpath.lower() or "models/" in fpath.lower() or "entities/" in fpath.lower() or "dtos/" in fpath.lower() or "dto/" in fpath.lower()
    return is_class and in_model_or_entity


def convert(graphify_path: Path, root: str = "src/") -> dict[str, Any]:
    raw = json.loads(graphify_path.read_text(encoding="utf-8"))
    nodes: list[dict[str, Any]] = raw.get("nodes") or raw.get("vertices") or []
    links: list[dict[str, Any]] = raw.get("links") or raw.get("edges") or []

    files_map: dict[str, dict[str, Any]] = {}
    endpoints: list[dict[str, Any]] = []
    entities: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []

    node_by_id = {_node_label(n): n for n in nodes if _node_label(n)}

    for node in nodes:
        fpath = _node_file(node)
        if fpath and fpath not in files_map:
            files_map[fpath] = {
                "path": fpath,
                "kind": node.get("type", "file"),
                "exports": [],
                "imports": [],
            }
        label = _node_label(node)
        if _is_endpoint(node):
            endpoints.append(
                {
                    "route": label,
                    "method": node.get("method", "GET"),
                    "handler_file": fpath or "",
                    "handler_symbol": label,
                }
            )
        if _is_entity(node) and fpath:
            entities.append(
                {"name": label, "file": fpath, "type": "entity", "fields": node.get("fields") or []}
            )

    for link in links:
        src = link.get("source") or link.get("from") or ""
        tgt = link.get("target") or link.get("to") or ""
        if isinstance(src, dict):
            src = _node_label(src)
        if isinstance(tgt, dict):
            tgt = _node_label(tgt)
        etype = link.get("type") or link.get("kind") or "relates"
        src_file = _node_file(node_by_id.get(src, {})) if src in node_by_id else None
        tgt_file = _node_file(node_by_id.get(tgt, {})) if tgt in node_by_id else None
        from_path = src_file or src
        to_path = tgt_file or tgt
        if from_path and to_path:
            edges.append({"from": from_path, "to": to_path, "type": etype})

    return {
        "version": "1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": root,
        "source": str(graphify_path),
        "limitations": [
            "Heuristic adapter from Graphify graph.json; review endpoints/entities manually.",
            "DI-injected dependencies may not appear as static edges.",
        ],
        "files": sorted(files_map.values(), key=lambda x: x["path"]),
        "edges": sorted(edges, key=lambda x: (x["from"], x["to"])),
        "endpoints": endpoints,
        "entities": entities,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("graphify_json", type=Path, help="Path to graphify-out/graph.json")
    parser.add_argument("-o", "--output", type=Path, default=Path("codebase-map.json"))
    parser.add_argument("--root", default="src/", help="Scan root recorded in map")
    args = parser.parse_args()

    if not args.graphify_json.is_file():
        print(f"error: not found: {args.graphify_json}", file=sys.stderr)
        return 1

    result = convert(args.graphify_json, root=args.root)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(
        f"wrote {args.output}: "
        f"{len(result['files'])} files, {len(result['edges'])} edges, "
        f"{len(result['endpoints'])} endpoints, {len(result['entities'])} entities"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
