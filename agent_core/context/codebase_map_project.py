#!/usr/bin/env python3
"""Generate `codebase-map.json` from a codebase-memory-mcp knowledge graph.

Replaces the graphify pipeline (`graphify extract` -> `graphify_to_codebase_map.py`) per
[ADR 0010](docs/decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md).
The map schema is unchanged — it is the seam every deterministic score is computed from
(ADR 0006) — only the engine behind it changed.

This module lives under `agent_core/` (relocated from `scripts/` per
[ADR 0056](docs/decisions/0056-onboarding-is-job-a-only-the-deploy-demo-scaffolding-is-retired.md)
§5) so `agent-cli onboard-repo` can build the map in-process from a no-checkout install.
`RepoOnboarder` and `scripts/bootstrap_repo.py` call `generate_map_file()`;
`scripts/codebase_memory_to_codebase_map.py` is a thin CLI shim over `main()`.

codebase-memory-mcp's MCP tools are only reachable inside a Claude Code conversation, so
this shells out to its CLI (`codebase-memory-mcp cli <tool> --flag value`) exactly the way
`bootstrap_repo.py` used to shell out to graphify.

Graph -> map schema:
    files      <- File nodes
    edges      <- CALLS / IMPORTS / USAGE, projected from symbol->symbol onto file->file
    endpoints  <- Route nodes
    entities   <- Class nodes

Usage:
    python scripts/codebase_memory_to_codebase_map.py /path/to/repo -o codebase-map.json
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULT_BINARY_CANDIDATES = (
    os.environ.get("CODEBASE_MEMORY_MCP_BIN", ""),
    "codebase-memory-mcp",
    str(Path.home() / ".local" / "bin" / "codebase-memory-mcp"),
)

# Symbol-to-symbol relationships that mean "these two files are coupled". Projected onto
# file pairs; CodebaseMap.trace_dependencies() walks them undirected and ignores the type.
EDGE_TYPES = ("CALLS", "IMPORTS", "USAGE")

CODE_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs", ".java", ".cs"}

# Paths that are not part of the mapped tree: the graph's pseudo-nodes for unresolved
# externals ("<python-builtins>"), tool caches, and vendored dependency trees.
EXCLUDED_DIRS = ("node_modules/", "graphify-out/", "__pycache__/")


def is_mappable(path: str) -> bool:
    if not path or path.startswith("<"):
        return False
    if path.startswith(".") or "/." in path:
        return False
    return not any(part in path for part in EXCLUDED_DIRS)


class GeneratorError(RuntimeError):
    pass


def resolve_binary(explicit: Optional[str]) -> str:
    for candidate in (explicit,) + DEFAULT_BINARY_CANDIDATES:
        if not candidate:
            continue
        found = shutil.which(candidate) or (candidate if os.access(candidate, os.X_OK) else None)
        if found:
            return found
    raise GeneratorError(
        "codebase-memory-mcp not found. Install it, or pass --binary /path/to/codebase-memory-mcp "
        "(it replaced the vendored graphify checkout — see ADR 0010)."
    )


_ROW_TABLE_HEADER = re.compile(r"^rows:\s+(\d+)\s+\(cols:\s*(.*?)\)\s*$")


def _parse_row_table(stdout: str) -> Optional[Dict[str, Any]]:
    """Parse codebase-memory-mcp >= 0.10 `cli query_graph` output into `{columns, rows}`.

    The flag-based CLI no longer emits JSON for `query_graph`; it prints a fixed-shape
    text table to stdout (progress goes to stderr)::

        rows: 2  (cols: src dst)
          a/b.py  a/c.py
          a/b.py  a/d.py
        total: 2

    A `null` cell renders as a bare `-`, which we map back to `None`. Column values in
    the map queries (file paths, route paths, class names) never contain spaces, so a
    whitespace split on each data line is unambiguous. Returns `None` when `stdout` is
    not this table, so the caller can fall back to JSON parsing.
    """
    lines = (stdout or "").splitlines()
    header_idx = next(
        (i for i, ln in enumerate(lines) if _ROW_TABLE_HEADER.match(ln.strip())), None
    )
    if header_idx is None:
        return None
    match = _ROW_TABLE_HEADER.match(lines[header_idx].strip())
    columns = match.group(2).split()
    rows: List[List[Any]] = []
    for ln in lines[header_idx + 1:]:
        if ln.strip().startswith("total:"):
            break
        if not ln.startswith("  ") or not ln.strip():
            continue
        cells: List[Any] = [None if tok == "-" else tok for tok in ln.strip().split()]
        rows.append(cells)
    return {"columns": columns, "rows": rows}


def run_tool(binary: str, tool: str, timeout: int = 1800, **flags: str) -> Any:
    """Run one `codebase-memory-mcp cli <tool>` call and return its parsed result.

    Most tools (`list_projects`, `index_repository`) still emit a JSON result line —
    the binary writes progress to stderr, so the result is the last stdout line that
    parses as JSON. `query_graph` (>= 0.10) instead prints a text row-table, which
    `_parse_row_table` turns back into `{"columns": [...], "rows": [[...]]}`.

    Every call runs against the ambient store. cbm 0.10.x's account daemon is the sole
    write-coordinator, so the isolated-per-job `HOME` override phase-d/06 D2 used is both
    unnecessary and refused by the daemon — see
    [ADR 0111](docs/decisions/0111-cbm-0-10-x-account-daemon-retires-onboarding-cache-isolation.md).
    """
    cmd = [binary, "cli", tool]
    for key, value in flags.items():
        if value is None:
            continue
        cmd += ["--" + key.replace("_", "-"), str(value)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    for line in reversed((proc.stdout or "").strip().splitlines()):
        try:
            return json.loads(line)
        except ValueError:
            continue
    table = _parse_row_table(proc.stdout or "")
    if table is not None:
        return table
    raise GeneratorError(
        f"no JSON result from `{' '.join(cmd)}` (exit {proc.returncode}): "
        f"{(proc.stderr or proc.stdout or '').strip()[:400]}"
    )


def server_running(binary: str) -> bool:
    """True when an MCP server holds the graph DB open (a bare-binary process).

    Used only by `main()` — the CLI that regenerates *this* repo's own map — to refuse a
    re-index of the project a live Claude session is serving (guardrails N2). `cli ...`
    calls carry extra argv, so an exact full-cmdline match identifies servers only.

    The in-process onboarding path (`generate_map_file`) does not consult this: on cbm
    0.10.x the account daemon serializes all writes, and onboarding only ever indexes a
    distinct, ephemeral target-repo project — never this one (ADR 0111).
    """
    try:
        proc = subprocess.run(["pgrep", "-x", "-f", binary], capture_output=True, text=True, timeout=5)
        return bool(proc.stdout.strip())
    except Exception:
        return True                      # cannot tell -> assume yes and refuse to index


def find_project(binary: str, repo_path: Path) -> Optional[str]:
    # Cold start plus lock contention with a running server can make even a listing slow.
    listing = run_tool(binary, "list_projects", timeout=300)
    target = str(repo_path.resolve())
    for project in listing.get("projects", []):
        if str(Path(project.get("root_path", "")).resolve()) == target:
            return project.get("name")
    return None


def rows(binary: str, project: str, query: str) -> List[List[Any]]:
    return run_tool(binary, "query_graph", project=project, query=query).get("rows", [])


def build_map(binary: str, project: str, root: str) -> Dict[str, Any]:
    files: Dict[str, Dict[str, Any]] = {}
    for (path,) in rows(binary, project, "MATCH (f:File) RETURN f.file_path AS path"):
        if not is_mappable(path):
            continue
        suffix = Path(path).suffix
        files[path] = {
            "path": path,
            "kind": "code" if suffix in CODE_SUFFIXES else "file",
            "exports": [],
            "imports": [],
        }

    edges: Dict[tuple, Dict[str, str]] = {}
    for edge_type in EDGE_TYPES:
        query = (
            f"MATCH (a)-[r:{edge_type}]->(b) "
            "WHERE a.file_path IS NOT NULL AND b.file_path IS NOT NULL "
            "RETURN a.file_path AS src, b.file_path AS dst"
        )
        for src, dst in rows(binary, project, query):
            # Same-file coupling tells blast radius nothing — the file is already in the diff.
            if src == dst or not is_mappable(src) or not is_mappable(dst):
                continue
            edges.setdefault((src, dst), {"from": src, "to": dst, "type": edge_type.lower()})
            for path in (src, dst):
                files.setdefault(path, {"path": path, "kind": "code", "exports": [], "imports": []})

    endpoints = []
    for route, method, file_path in rows(
        binary, project,
        "MATCH (r:Route) RETURN r.name AS route, r.method AS method, r.file_path AS file",
    ):
        if not route or (file_path and not is_mappable(file_path)):
            continue
        endpoints.append({
            "route": route,
            "method": (method or "GET").upper(),
            "handler_file": file_path or "",
            "handler_symbol": route,
        })

    entities = []
    for name, file_path in rows(
        binary, project, "MATCH (c:Class) RETURN c.name AS name, c.file_path AS file",
    ):
        if name and is_mappable(file_path):
            entities.append({"name": name, "file": file_path, "type": "class", "fields": []})

    return {
        "version": "1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": root,
        "source": f"codebase-memory-mcp:{project}",
        "limitations": [
            "Edges are symbol-level CALLS/IMPORTS/USAGE projected onto file pairs.",
            "Entities are class declarations; ORM/schema fields are not extracted.",
            "DI-injected and reflective dependencies do not appear as static edges.",
        ],
        "files": sorted(files.values(), key=lambda f: f["path"]),
        "edges": sorted(edges.values(), key=lambda e: (e["from"], e["to"], e["type"])),
        "endpoints": sorted(endpoints, key=lambda e: (e["route"], e["method"])),
        "entities": sorted(entities, key=lambda e: (e["file"], e["name"])),
    }


def generate_map_file(
    repo_path: Path,
    output_path: Path,
    root: str = "src",
    *,
    binary: Optional[str] = None,
    mode: str = "fast",
    reindex: bool = False,
    cleanup_project: bool = False,
) -> Path:
    """Resolve the codebase-memory-mcp binary, find the project for `repo_path`, build the
    map for `root`, write JSON to `output_path`, return it. Raises GeneratorError on any
    failure. This is what RepoOnboarder and bootstrap_repo.py call — no subprocess back
    into a scripts/ path.

    Runs against the ambient, daemon-coordinated store (ADR 0111). No server-liveness
    guard: every caller here indexes a distinct, throwaway target-repo project — never
    this repo's own — and cbm 0.10.x's daemon is the sole write-coordinator.

    `cleanup_project=True` deletes the project from the store once the map is built,
    best-effort. The onboarding path sets it: the target repo lives in an ephemeral clone
    dir and the store should not accumulate a row per onboarded customer repo.
    """
    repo_path = Path(repo_path).resolve()
    if not repo_path.is_dir():
        raise GeneratorError(f"not a directory: {repo_path}")

    resolved: Optional[str] = None
    try:
        resolved = resolve_binary(binary)
        project = find_project(resolved, repo_path)

        if project is None or reindex:
            run_tool(resolved, "index_repository", repo_path=str(repo_path), mode=mode)
            project = find_project(resolved, repo_path)
            if project is None:
                raise GeneratorError(f"indexing did not register a project for {repo_path}")

        data = build_map(resolved, project, root)
    except subprocess.TimeoutExpired as exc:
        raise GeneratorError(str(exc)) from exc
    finally:
        if cleanup_project and resolved is not None:
            _cleanup_project(resolved, repo_path)

    output_path = Path(output_path)
    output_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return output_path


def _cleanup_project(binary: str, repo_path: Path) -> None:
    """Best-effort `delete_project` for the project rooted at `repo_path`. Never raises —
    an onboarding run that produced a map must not fail on a store-cleanup hiccup, and a
    left-behind project row is harmless (it is re-resolved by root path next time)."""
    try:
        project = find_project(binary, repo_path)
        if project:
            run_tool(binary, "delete_project", timeout=120, project=project)
    except Exception:
        pass


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repo_path", type=Path, help="Repository to map")
    parser.add_argument("-o", "--output", type=Path, default=None,
                        help="Output path (default: <repo_path>/codebase-map.json)")
    parser.add_argument("--root", default=".", help="Value for the map's `root` field")
    parser.add_argument("--project", help="Graph project name (default: resolved from repo path)")
    parser.add_argument("--binary", help="Path to the codebase-memory-mcp binary")
    parser.add_argument("--mode", default="fast", choices=("fast", "moderate", "full"),
                        help="Index mode used when the repo has to be indexed first")
    parser.add_argument("--reindex", action="store_true",
                        help="Re-index before generating, even if the project is already indexed")
    parser.add_argument("--force", action="store_true",
                        help="Index even when an MCP server is live (guardrails N2 — re-indexing "
                             "this repo's own project while a session serves it is needless churn)")
    args = parser.parse_args()

    repo_path = args.repo_path.resolve()
    if not repo_path.is_dir():
        print(f"error: not a directory: {repo_path}", file=sys.stderr)
        return 2

    try:
        binary = resolve_binary(args.binary)
        project = args.project or find_project(binary, repo_path)

        if project is None or args.reindex:
            if server_running(binary) and not args.force:
                what = "re-index" if project else "index"
                print(f"error: refusing to {what} while a codebase-memory-mcp server is running "
                      "(guardrails N2). Re-index this repo's own project through the MCP "
                      "index_repository tool, or pass --force for an unrelated project.",
                      file=sys.stderr)
                return 3
            run_tool(binary, "index_repository", repo_path=str(repo_path), mode=args.mode)
            project = args.project or find_project(binary, repo_path)
            if project is None:
                raise GeneratorError(f"indexing did not register a project for {repo_path}")

        data = build_map(binary, project, args.root)
    except (GeneratorError, subprocess.TimeoutExpired) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    output = args.output or (repo_path / "codebase-map.json")
    output.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(
        f"wrote {output}: {len(data['files'])} file(s), {len(data['edges'])} edge(s), "
        f"{len(data['endpoints'])} endpoint(s), {len(data['entities'])} entity(ies)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
