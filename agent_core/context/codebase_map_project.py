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
import time
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Dict, List, Optional, Tuple

_VERSION_RE = re.compile(r"(\d+\.\d+\.\d+)")

# Symbol-to-symbol relationships that mean "these two files are coupled". Projected onto
# file pairs; CodebaseMap.trace_dependencies() walks them undirected and ignores the type.
EDGE_TYPES = ("CALLS", "IMPORTS", "USAGE")

# cbm exits 1 with this marker when no daemon accepted the client inside its internal 30 s
# window, having touched nothing. On the hosted box that is the normal state: no daemon runs, so
# each call starts a one-shot one that must claim `budget_mb=463` on a box with ~364 MB free and
# needs ~25 s of the 30 s to do it — a `list_projects` against an *empty* store measured 29.9 s
# there (agent-context.md § 2026-09-16). So the call after `index_repository` is the one that
# fails: it asks while the index's own graph is still resident. A minute is chosen to outlast
# that — the previous process exits and its memory comes back — not to ride out a millisecond
# race. Retrying is the cheap half of the fix; the real fix is a warm daemon and more RAM.
DAEMON_BUSY_MARKER = "could not accept this client"
DAEMON_BUSY_BACKOFF = (60, 60)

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


_TEST_SEGMENTS = {"test", "tests", "__tests__", "spec"}


def is_test_path(path: str) -> bool:
    p = PurePosixPath(path)
    name = p.name
    return (
        bool(_TEST_SEGMENTS & set(p.parts[:-1]))
        or name.startswith("test_")
        or re.search(r"_test\.[^.]+$", name) is not None
        or re.search(r"Test\.[^.]+$", name) is not None
    )


class GeneratorError(RuntimeError):
    pass


def binary_version(path: str) -> Optional[str]:
    """`<path> --version`'s version number, or `None` if it can't be run. No daemon contact,
    no store I/O — safe to call as a liveness probe, not just for display."""
    try:
        proc = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=10)
    except Exception:
        return None
    match = _VERSION_RE.search((proc.stdout or "") + (proc.stderr or ""))
    return match.group(1) if match else None


def _venv_bundled_binary() -> Optional[str]:
    """The `codebase-memory-mcp` console script installed next to this interpreter — present
    when it is a declared `pyproject.toml` dependency of the running `agent-cli` install
    (ADR 0215 tier c, the guaranteed fallback)."""
    candidate = Path(sys.executable).parent / "codebase-memory-mcp"
    return str(candidate) if os.access(candidate, os.X_OK) else None


def resolve_binary_with_reason(explicit: Optional[str] = None) -> "tuple[str, str]":
    """Pick the codebase-memory-mcp binary to shell out to, and say why (ADR 0215):

    (a) `explicit` (the `--binary` flag) or `CODEBASE_MEMORY_MCP_BIN` — an operator override,
        used even if it later turns out broken, so a bad override fails loudly at first use
        rather than being silently skipped;
    (b) the org's own copy on `PATH`, if a cheap `--version` liveness check succeeds — reused
        so `agent-cli` never starts a second cbm account daemon against a second cache dir
        (0.10.x allows one per machine per cache dir; ADR 0111);
    (c) the copy bundled in this venv, next to `sys.executable` — pinned in `pyproject.toml`,
        guaranteed present.
    """
    if explicit:
        return explicit, "--binary flag"
    env_override = os.environ.get("CODEBASE_MEMORY_MCP_BIN", "")
    if env_override:
        return env_override, "CODEBASE_MEMORY_MCP_BIN override"
    on_path = shutil.which("codebase-memory-mcp")
    if on_path and binary_version(on_path) is not None:
        return on_path, "found on PATH"
    bundled = _venv_bundled_binary()
    if bundled:
        return bundled, "bundled in agent-cli's venv"
    raise GeneratorError(
        "codebase-memory-mcp not found: no --binary given, CODEBASE_MEMORY_MCP_BIN is unset, "
        "nothing answers on PATH, and no bundled copy sits next to this interpreter. "
        "Run `pip install codebase-memory-mcp` (or reinstall agent-cli, which bundles it — "
        "see ADR 0215)."
    )


def resolve_binary(explicit: Optional[str] = None) -> str:
    return resolve_binary_with_reason(explicit)[0]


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

    A refused accept (`DAEMON_BUSY_MARKER`) is retried on `DAEMON_BUSY_BACKOFF`; every other
    failure raises on the first attempt, so a real error — a project that does not exist, a
    query cbm rejects — still fails fast instead of waiting out two more backoffs.
    """
    cmd = [binary, "cli", tool]
    for key, value in flags.items():
        if value is None:
            continue
        cmd += ["--" + key.replace("_", "-"), str(value)]
    for delay in (*DAEMON_BUSY_BACKOFF, None):
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            # A healthy call answers in ~1.5 s against a warm daemon and ~4-7 s when it has to
            # start one (the hosted image); a watcher re-index of another project does not slow
            # it (agent-context.md § 2026-09-15). A timeout therefore means cbm itself is stuck
            # — unlike a refused accept, waiting only spends the same window again.
            raise GeneratorError(
                f"codebase-memory-mcp did not answer `cli {tool}` within {timeout} s — its "
                "background daemon (`codebase-memory-mcp --cbm-daemon-internal`) looks stuck, "
                "not busy. Restarting that daemon unblocks it, but it also serves every open "
                "Claude session's graph tools on this machine."
            ) from exc
        for line in reversed((proc.stdout or "").strip().splitlines()):
            try:
                return json.loads(line)
            except ValueError:
                continue
        table = _parse_row_table(proc.stdout or "")
        if table is not None:
            return table
        detail = (proc.stderr or proc.stdout or "").strip()
        if delay is None or DAEMON_BUSY_MARKER not in detail:
            raise GeneratorError(
                f"no JSON result from `{' '.join(cmd)}` (exit {proc.returncode}): "
                f"{detail[:400]}"
            )
        time.sleep(delay)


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
    # 60 s is ~9x a cold daemon start; past it cbm is stuck, so fail fast (run_tool names why).
    # The listing is paged (50 per page by default) — walk every page.
    target = str(repo_path.resolve())
    offset = 0
    while True:
        listing = run_tool(binary, "list_projects", timeout=60, offset=offset)
        projects = listing.get("projects", [])
        for project in projects:
            if str(Path(project.get("root_path", "")).resolve()) == target:
                return project.get("name")
        if not listing.get("has_more") or not projects:
            return None
        offset += len(projects)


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

    # All three types in one query, not one query per type. On the hosted box no cbm daemon is
    # running, so every `rows()` call starts a one-shot daemon that claims the whole `budget_mb`
    # and takes ~25 s of the 30 s a client gets to be accepted (prod evidence, agent-context.md
    # § 2026-09-16). Two fewer calls is ~50 s and two fewer budget claims off every onboard.
    edges: Dict[tuple, Dict[str, str]] = {}
    precedence = {edge_type: i for i, edge_type in enumerate(EDGE_TYPES)}
    query = (
        f"MATCH (a)-[r:{'|'.join(EDGE_TYPES)}]->(b) "
        "WHERE a.file_path IS NOT NULL AND b.file_path IS NOT NULL "
        "RETURN type(r) AS type, a.file_path AS src, b.file_path AS dst"
    )
    for edge_type, src, dst in rows(binary, project, query):
        # Same-file coupling tells blast radius nothing — the file is already in the diff.
        if src == dst or not is_mappable(src) or not is_mappable(dst):
            continue
        # A pair coupled by several types is labelled by the first in EDGE_TYPES, as it was when
        # this ran type by type — graph row order must not decide what the projection says.
        current = edges.get((src, dst))
        if current is None or precedence[edge_type] < precedence[current["type"].upper()]:
            edges[(src, dst)] = {"from": src, "to": dst, "type": edge_type.lower()}
        for path in (src, dst):
            files.setdefault(path, {"path": path, "kind": "code", "exports": [], "imports": []})

    # cbm 0.10.8 leaves a Route's own file empty and links the registering function to it
    # (CALLS); that function's file is the handler file (spec phase-b/91 VD1).
    handlers: Dict[Tuple[str, str], List[str]] = {}
    for route, method, file_path in rows(
        binary, project,
        "MATCH (f)-[e]->(r:Route) WHERE (f:Function OR f:Method) AND f.file_path IS NOT NULL "
        "RETURN r.name AS route, r.method AS method, f.file_path AS file",
    ):
        if is_mappable(file_path) and not is_test_path(file_path):
            handlers.setdefault((route, (method or "GET").upper()), []).append(file_path)

    endpoints = []
    for route, method, file_path in rows(
        binary, project,
        "MATCH (r:Route) RETURN r.name AS route, r.method AS method, r.file_path AS file",
    ):
        if not route or (file_path and not is_mappable(file_path)):
            continue
        method = (method or "GET").upper()
        if not file_path and handlers.get((route, method)):
            file_path = min(handlers[(route, method)], key=lambda f: (len(f), f))
        endpoints.append({
            "route": route,
            "method": method,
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
    """Resolve the codebase-memory-mcp binary, get a project for `repo_path`, build the
    map for `root`, write JSON to `output_path`, return it. Raises GeneratorError on any
    failure. This is what RepoOnboarder and bootstrap_repo.py call — no subprocess back
    into a scripts/ path.

    Runs against the ambient, daemon-coordinated store (ADR 0111). cbm 0.10.x's daemon is
    the sole write-coordinator, so there is no server-liveness guard here.

    `cleanup_project=True` is for a **throwaway copy** (onboarding's ephemeral clone): the
    path is new every run, so it is indexed straight away, the project name is taken from
    the `index_repository` result, and exactly that project is deleted once the map is
    built, best-effort. It never calls `list_projects` — that listing grows with every
    concurrent onboard, can hang (cbm #1195) and can omit indexed projects (cbm #1115).

    Without it (a checkout that is kept, e.g. `onboard-repo --repo-path` or
    bootstrap_repo.py), an existing project for the path is reused and never deleted — it
    may be the one a live Claude session is serving (guardrails N2).
    """
    repo_path = Path(repo_path).resolve()
    if not repo_path.is_dir():
        raise GeneratorError(f"not a directory: {repo_path}")

    resolved = resolve_binary(binary)
    if cleanup_project:
        # index_repository may legitimately take up to 1800 s on a large repo, so prove cbm
        # answers at all first — a stuck daemon then fails in 60 s, not 30 min. A made-up
        # project name makes this a cheap "not found" reply (on stderr, exit 1): any reply
        # counts, only a timeout fails.
        try:
            run_tool(resolved, "index_status", timeout=60, project="onboarding-health-check")
        except GeneratorError as exc:
            if isinstance(exc.__cause__, subprocess.TimeoutExpired):
                raise
        project = _index(resolved, repo_path, mode)
        stuck = False
        try:
            data = build_map(resolved, project, root)
        except GeneratorError as exc:
            # A stuck cbm would hang the delete for another full timeout too.
            stuck = isinstance(exc.__cause__, subprocess.TimeoutExpired)
            raise
        finally:
            if not stuck:
                _delete_project(resolved, project)
    else:
        project = find_project(resolved, repo_path)
        if project is None or reindex:
            project = _index(resolved, repo_path, mode)
        data = build_map(resolved, project, root)

    output_path = Path(output_path)
    output_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return output_path


def _index(binary: str, repo_path: Path, mode: str) -> str:
    """`index_repository` and return the project name its result carries."""
    result = run_tool(binary, "index_repository", repo_path=str(repo_path), mode=mode)
    project = result.get("project") if isinstance(result, dict) else None
    if not project:
        raise GeneratorError(f"indexing did not register a project for {repo_path}: {str(result)[:300]}")
    return project


def _delete_project(binary: str, project: str) -> None:
    """Best-effort `delete_project`. Never raises — an onboarding run that produced a map
    must not fail on a store-cleanup hiccup, and a left-behind throwaway project is
    harmless (its path is never used again)."""
    try:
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
            project = _index(binary, repo_path, args.mode)

        data = build_map(binary, project, args.root)
    except GeneratorError as exc:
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
