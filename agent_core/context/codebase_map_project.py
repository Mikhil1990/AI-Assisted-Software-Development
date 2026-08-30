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


def run_tool(binary: str, tool: str, timeout: int = 1800, home_override: Optional[str] = None, **flags: str) -> Any:
    """Run one `codebase-memory-mcp cli <tool>` call and return its parsed JSON result.

    The binary writes progress lines (`level=info msg=...`) to the same stream, so the
    result is the last line that parses as JSON.

    `home_override`, when set, runs the subprocess with `HOME` pointed at that directory —
    the binary resolves its cache root relative to `$HOME` (confirmed against the installed
    binary: `~/.cache/codebase-memory-mcp`), so this is how a caller gets an isolated,
    per-invocation store instead of the real `$HOME`'s shared one (see phase-d/06 Verified
    Decision D2). The binary does not create that cache directory itself — a fresh `$HOME`
    with nothing under it fails `list_projects` with "cannot read cache directory" instead
    of returning an empty list (confirmed live), so this pre-creates it every call.
    """
    cmd = [binary, "cli", tool]
    for key, value in flags.items():
        if value is None:
            continue
        cmd += ["--" + key.replace("_", "-"), str(value)]
    env = None
    if home_override:
        Path(home_override, ".cache", "codebase-memory-mcp").mkdir(parents=True, exist_ok=True)
        env = {**os.environ, "HOME": home_override}
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
    for line in reversed((proc.stdout or "").strip().splitlines()):
        try:
            return json.loads(line)
        except ValueError:
            continue
    raise GeneratorError(
        f"no JSON result from `{' '.join(cmd)}` (exit {proc.returncode}): "
        f"{(proc.stderr or proc.stdout or '').strip()[:400]}"
    )


def server_running(binary: str) -> bool:
    """True when an MCP server holds the graph DB open (a bare-binary process).

    Indexing from here while a server is live gives the SQLite graph two writers and
    corrupts it — the failure ADR 0010 records. `cli ...` calls carry extra argv, so an
    exact full-cmdline match identifies servers only.

    This check is process-table-wide, not `$HOME`-scoped — it cannot tell an isolated
    `home_override` run apart from a server on the real `$HOME`'s DB. Callers using
    `home_override` skip this check entirely (see `main()`): a freshly created, per-job
    `$HOME` has no DB yet for any server to hold open, so the collision this guards
    against is provably impossible there.
    """
    try:
        proc = subprocess.run(["pgrep", "-x", "-f", binary], capture_output=True, text=True, timeout=5)
        return bool(proc.stdout.strip())
    except Exception:
        return True                      # cannot tell -> assume yes and refuse to index


def find_project(binary: str, repo_path: Path, home_override: Optional[str] = None) -> Optional[str]:
    # Cold start plus lock contention with a running server can make even a listing slow.
    listing = run_tool(binary, "list_projects", timeout=300, home_override=home_override)
    target = str(repo_path.resolve())
    for project in listing.get("projects", []):
        if str(Path(project.get("root_path", "")).resolve()) == target:
            return project.get("name")
    return None


def rows(binary: str, project: str, query: str, home_override: Optional[str] = None) -> List[List[Any]]:
    return run_tool(binary, "query_graph", project=project, query=query, home_override=home_override).get("rows", [])


def build_map(binary: str, project: str, root: str, home_override: Optional[str] = None) -> Dict[str, Any]:
    files: Dict[str, Dict[str, Any]] = {}
    for (path,) in rows(binary, project, "MATCH (f:File) RETURN f.file_path AS path", home_override=home_override):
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
        for src, dst in rows(binary, project, query, home_override=home_override):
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
        home_override=home_override,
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
        home_override=home_override,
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
    home_override: Optional[str] = None,
    mode: str = "fast",
    reindex: bool = False,
) -> Path:
    """Resolve the codebase-memory-mcp binary, find the project for `repo_path`, build the
    map for `root`, write JSON to `output_path`, return it. Raises GeneratorError on any
    failure. This is what RepoOnboarder and bootstrap_repo.py call — no subprocess back
    into a scripts/ path.

    When `home_override` is set the server-liveness guard is skipped (a fresh per-job
    `$HOME` has no DB for any server to hold open — see `main()` / phase-d/06 D2).
    """
    repo_path = Path(repo_path).resolve()
    if not repo_path.is_dir():
        raise GeneratorError(f"not a directory: {repo_path}")

    home_str = str(home_override) if home_override is not None else None
    try:
        resolved = resolve_binary(binary)
        project = find_project(resolved, repo_path, home_override=home_str)

        if project is None or reindex:
            if not home_str and server_running(resolved):
                what = "re-index" if project else "index"
                raise GeneratorError(
                    f"refusing to {what} while a codebase-memory-mcp server is running — "
                    "two writers corrupt the graph DB (ADR 0010)."
                )
            run_tool(resolved, "index_repository", repo_path=str(repo_path), mode=mode,
                     home_override=home_str)
            project = find_project(resolved, repo_path, home_override=home_str)
            if project is None:
                raise GeneratorError(f"indexing did not register a project for {repo_path}")

        data = build_map(resolved, project, root, home_override=home_str)
    except subprocess.TimeoutExpired as exc:
        raise GeneratorError(str(exc)) from exc

    output_path = Path(output_path)
    output_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return output_path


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
                        help="Index even when an MCP server is live (risks corrupting the graph)")
    parser.add_argument("--home-override",
                        help="Run codebase-memory-mcp with HOME set to this directory instead of the "
                             "real one, giving it an isolated storage root (phase-d/06 D2). A fresh "
                             "override directory has no DB for any server to hold open, so the "
                             "server-liveness guard below is skipped when this is set.")
    args = parser.parse_args()

    repo_path = args.repo_path.resolve()
    if not repo_path.is_dir():
        print(f"error: not a directory: {repo_path}", file=sys.stderr)
        return 2

    try:
        binary = resolve_binary(args.binary)
        project = args.project or find_project(binary, repo_path, home_override=args.home_override)

        if project is None or args.reindex:
            if not args.home_override and server_running(binary) and not args.force:
                what = "re-index" if project else "index"
                print(f"error: refusing to {what} while a codebase-memory-mcp server is running — "
                      "two writers corrupt the graph DB (ADR 0010). Close the Claude Code session, "
                      "or pass --force if you are certain no server holds this project.",
                      file=sys.stderr)
                return 3
            run_tool(binary, "index_repository", repo_path=str(repo_path), mode=args.mode,
                      home_override=args.home_override)
            project = args.project or find_project(binary, repo_path, home_override=args.home_override)
            if project is None:
                raise GeneratorError(f"indexing did not register a project for {repo_path}")

        data = build_map(binary, project, args.root, home_override=args.home_override)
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
