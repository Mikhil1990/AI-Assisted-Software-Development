# Work order — codebase-memory-MCP findability & doc↔code linkage

**Status:** ready to execute · **Source:** review of 2026-06 session (this file is a scratch hand-off
work order, not a `docs/` ledger — do not index, reconcile, or link it; delete after the last session
closes). **Streams:** `agent-context` throughout.

**Decisions already made (do not re-open; recorded here because the requester delegated them):**

- **D1 — No renames across seams.** The top-level name collisions between
  `agent_monitoring/db_sqlite.py` / `db_postgres.py` and the per-cloud adapters/runners are
  intentional seam parallelism. They are *documented*, not renamed (renaming would be a K1 seam
  change for zero findability gain). Non-seam new top-level symbols should use unique domain nouns —
  convention text lands in Session 3.
- **D2 — The map schema MAY grow a symbol level, via ADR.** Session 2 starts by drafting ADR 0133
  and presents it for ratification before writing code. No symbol work happens without the ratified
  ADR.
- **D3 — Tests authorized.** K7's ask-first is satisfied by the requester's delegation: new tests are
  authorized **only** for the two behaviors that have zero existing coverage (directory-node filter,
  symbol emission). Do not add tests anywhere else.
- **D4 — Route-handler fix is verify-first.** If cbm Route nodes carry no handler identity, item 2 is
  skipped and its absence is recorded in the map's `limitations` — no workaround, no heuristic
  source-parsing.
- **D5 — Drift check is a standalone script, not a Stop hook.** Manual/CI invocation; the Stop hook's
  15 s budget is not spent on it.

**Do first in every session:** read `CLAUDE.md` §2.3 and §3, the last two entries of
`docs/status/direction-wedge.md`, and `docs/status/agent-context.md`'s newest entry. Record the test
baseline before the first edit: `uv sync --extra dev --extra monitoring && uv run pytest` —
**669 passed** is the expected baseline; say so if it differs.

**Never:** re-index the graph from the CLI (N2 — map *regeneration* only queries the existing project
and is safe; `index_repository` is not in any session below), commit or push unasked (K8), create a
branch (N18), edit anything between `<!-- BEGIN/END GENERATED -->` markers.

---

## Session 1 — projector hygiene + drift check (items 1, 2, 5)

Files: `agent_core/context/codebase_map_project.py`, new `scripts/map_drift_check.py`,
regenerated `codebase-map.json`. No schema change, no ADR needed.

### 1a. Stop directory pseudo-nodes entering the map

**Evidence (verified):** 12 directory paths (`agent_core`, `agent_core/cli`,
`agent_monitoring/api`, …) exist as map "files"; 131 edges touch them. They enter because package
imports resolve to the package path, and the edge loop's `files.setdefault(path, …)` materializes
them. In `.agent-docs-bridge.db` the two noisiest link targets are directories
(`agent_core/cli` → 1,810 section links; `agent_monitoring/api` → 1,698), and they inflate
`compute_degrees()` / keystone scores / `trace_dependencies()`.

**Change.** In `build_map()`, filter out paths that are directories on disk:

- Thread the real checkout root into `build_map` as a new parameter (e.g. `repo_path: Path`).
  Callers already have it: `main()` has `repo_path`, `generate_map_file()` has `repo_path`.
  ⚠️ Do **not** reuse the existing `root` parameter for this — it is the map's `root` metadata
  field (`"src"` in one call path), not the checkout path.
- The predicate is `(repo_path / path).is_dir()` — **not** a suffix check. `Path("Dockerfile").suffix`
  is `""`, so suffix logic would wrongly drop legitimate non-code files (`Dockerfile`, `alembic.ini`,
  `docs/diagrams/*.mmd`) that must stay as `kind: "file"`.
- Apply the predicate in three places: the `File`-node loop, the edge loop (both endpoints, before
  `files.setdefault`), and nowhere else — endpoints/entities were verified to have no directory
  `file_path` today, but guarding the edge loop is what stops them recurring.
- Leave `is_mappable()` unchanged (it answers "is this path in the mapped tree", a different
  question).

**Test (authorized per D3):** one unit test for the predicate + `build_map` filtering, using a tmp
tree with a real subdirectory and a real extension-less file (`Dockerfile`) — asserting the
directory is dropped and `Dockerfile` is kept.

### 1b. Populate `handler_symbol` with the real handler (verify-first, D4)

**Current defect:** `codebase_map_project.py` line ~241 sets `"handler_symbol": route` — the one
symbol-level field in the map stores the URL path (e.g. `"/"`), so the map carries zero true
symbol-level identity.

**Step 1 — verify the prerequisite before editing anything:** run the MCP `get_graph_schema` tool
(this is a read; allowed) and inspect a `Route` node. If (and only if) it carries a handler function
name, add that field to the `query_graph` in `build_map()`'s endpoint loop and store it in
`handler_symbol`. If it does not, **stop this item**, add a line to the map's `limitations` list
stating handler identity is unavailable from the graph, and note it in the ledger entry. Do not
parse source files to synthesize it.

### 1c. Deterministic drift check — `scripts/map_drift_check.py`

Standalone CLI, style-matched to `scripts/spec_status_rollup.py`: `--repo` (default `.`),
exit `0` clean / `1` drift / `2` usage error, prints one line per finding, no Stop-hook wiring (D5).

Checks, in order:

1. Every `files[].path` in `codebase-map.json` exists under the repo root **and is not a directory**.
2. Every `edges[].from` / `edges[].to` appears in `files[]` (no dangling endpoints).
3. Every `doc_section_files.file_path` in `.agent-docs-bridge.db` exists on disk.
4. *(Warn-only, exit stays 0)* bridge `file_path`s that are not in the map's file set — expected to
   be empty; a warning here means the bridge and map disagree.

Use `agent_core/context/codebase_map.py::CodebaseMap` and `docs_bridge.py`'s
`resolve_db_path()` for path resolution — do not re-implement either.

**Test:** none beyond the existing suite (D3 scope is spent on 1a).

### 1d. Regenerate and verify

```bash
uv run python scripts/codebase_memory_to_codebase_map.py . -o codebase-map.json
uv run python scripts/map_drift_check.py
```

Regeneration is query-only (finds the existing project; never indexes — N2 safe). Expected,
from today's counts: `files` 863 → **851** (12 directories dropped), `edges` 2,956 → **≤ 2,825**
(131 dir-touching edges dropped; ≤ because some may be duplicate `(src,dst)` pairs already
collapsed). Keystone degrees will shift — re-derive, no expected value. Then rebuild the bridge:
`uv run python scripts/hooks/docs_bridge_refresh.py` (or let the Stop hook do it), and confirm the
bridge's top linked targets are now real files, not directories. Run the full suite.

**Doc reconciliation for this session:** whatever the `docs_sync` hook names when
`codebase_map_project.py` is edited; plus `docs/constitution/product/map/04-data-contracts.md` §6
if the regenerated map's shape/counts are described there. **Ledger:** one dated entry in
`docs/status/agent-context.md` (this is a non-spec session — stream ledger only, never the
implementation log).

---

## Session 2 — symbol-level map + `path.py::Symbol` doc links (item 4) — ADR GATED

**Gate (D2):** this session's first deliverable is **ADR 0133** (next free number — verified,
latest is 0132) in `docs/decisions/`, provisionally titled *"codebase-map.json carries a
symbol-level index and the docs bridge resolves `path.py::Symbol` mentions."* Content: why file-level
linkage is the ceiling on doc↔code relevance (the bridge can tie a doc to `codebase_map.py` but not
to `CodebaseMap.trace_dependencies`), the additive schema change, backward compatibility, and the
rejected alternative (calling the MCP from Python — impossible from `agent_core`, per the
`docs_bridge.py` module docstring). **Present it for ratification. Implement nothing until ratified.**

Once ratified, in the same session:

### 2a. Projector emits symbols

- Verify the graph's function-node label and fields via `get_graph_schema` (label may be `Function`
  or `Callable` — use what the schema says). Add one `query_graph` to `build_map()`:
  `MATCH (f:<Label>) RETURN f.name AS name, f.file_path AS file`, deduped on `(file, name)`,
  mappable non-directory files only.
- Map schema addition: `"symbols": [{"name": ..., "file": ..., "kind": "function"}]`, sorted by
  `(file, name)`. Bump `"version": "1"` → `"2"`. This is backward-compatible: every consumer
  (`CodebaseMapData`, `extra="ignore"`) ignores unknown keys — verify with the existing suite, and
  say so in the ledger entry.
- Update `docs/constitution/product/map/04-data-contracts.md` §6 (`codebase-map.json`) — this is a
  contract change; the map row **must** be reconciled in the same session.

### 2b. Bridge resolves symbol mentions

In `agent_core/context/docs_bridge.py`:

- Extend `resolve_file_mentions()` (or add a sibling `resolve_symbol_mentions()`) to also scan section
  bodies for `path.py::Symbol` patterns — the convention already used throughout `CLAUDE.md` — where
  `path.py` is a known map file and `Symbol` matches a `symbols[]` entry for that file.
- Extend `_frontmatter_files()` handling with a parallel `symbols:` frontmatter key (same precedence:
  explicit frontmatter beats text scanning).
- Storage: new table `doc_section_symbols(qualified_name, file_path, symbol, PRIMARY KEY
  (qualified_name, file_path, symbol))` in `init_db()`, written in `build_index()`, pruned with the
  same per-doc replace logic. Extend `docs_relevant_to_files()` to union the symbol table's matches.
- The `docs_sync` hook *consuming* symbol-level links is explicitly **out of scope** — follow-up.
- Tests authorized here (D3): symbol-mention resolution and the `symbols:` frontmatter path, in
  `tests/agent_core/` beside `test_docs_bridge_sessions.py`.

**Verify:** regenerate the map, rebuild the bridge, then show real output: at least one doc section
that previously linked only to a file now carries a symbol-level link (e.g. a `CLAUDE.md` section
mentioning `codebase_map.py::ProductRules`). Run the full suite. Reconcile the hook-named doc
sections. One dated `agent-context.md` ledger entry.

---

## Session 3 — naming & findability convention (items 3, 6) — docs only, `/product-change` lane

No code. Route as a product-change; write it once, link from the others:

1. `docs/constitution/product/product-rules.md` — under §7 (Change Impact Hints): the convention per
   D1 — seam-parallel adapters (db_sqlite/db_postgres, per-cloud runners/adapters/observability)
   **intentionally** share top-level names; do not "de-duplicate" them, and do not rename across a
   seam without an ADR (K1). New top-level symbols outside seams take unique, domain-noun names;
   single-letter/generic helper names (`_h`, `_app`) stay test-only. Safe to edit: `ProductRules`
   returns every line, so added lines flow through unchanged.
2. `docs/constitution/product/skills-handbook.md` — one paragraph pointing the spec/skill-writing
   skills at the same naming rule, so new surfaces are born findable.

Reconcile whatever the hook names; one dated stream-ledger entry; delete this work-order file.

---

## Verification checklist (all sessions)

- [ ] Baseline recorded before first edit (`uv run pytest`, expect 669 passed) and after each session
- [ ] Real output pasted for every criterion above — none self-reported
- [ ] `codebase-map.json` regenerated via the shim only (no `index_repository` anywhere — N2)
- [ ] Bridge rebuilt; directory targets gone from `doc_section_files`
- [ ] `map/04-data-contracts.md` §6 reconciled (Session 2)
- [ ] `agent_context` stream ledger: exactly one dated entry per session, never the implementation log
- [ ] No commit, no push, no branch (K8, N18)
- [ ] Session 2 halted at the ADR ratification gate if unratified
