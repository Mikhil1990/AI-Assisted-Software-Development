# 0010. codebase-memory-mcp replaces graphify as the `codebase-map.json` generator

**Status:** Accepted — 2026-08-22
**Date:** 2026-08-22

## Context

Two code-graph engines were in the repo doing the same job.

`tools/graphify/` — vendored (379 MB, its own git repo, gitignored) — was the Phase 0 choice
(Spec 02) for producing `codebase-map.json`: `graphify extract ./src` writes
`graphify-out/graph.json`, and `scripts/graphify_to_codebase_map.py` converts it to the map
schema. `scripts/bootstrap_repo.py::run_graphify_extraction` drives that during repo
onboarding, and it requires a `~/.graphify/providers.json` configured with a Fireworks key —
an LLM call in the middle of what is otherwise a static-analysis step.

Separately, `codebase-memory-mcp` indexes this repo continuously (~3.7k nodes / 8.6k edges,
`auto_index`/`auto_watch` on) and is already the day-to-day code-discovery tool. It carries
everything the map schema needs: `File` nodes, `CALLS`/`IMPORTS`/`USAGE` edges between
symbols that each know their `file_path`, `Route` nodes with an HTTP method, and `Class`
nodes.

Keeping both meant maintaining two indexes of the same tree, one of which cost 379 MB and an
API key. The stale root `codebase-map.json` (generated 2026-06-27 with paths rooted at
`agent_core/`, zero overlap with the repo's tracked files) is evidence of what the
duplicated, manually-regenerated pipeline actually produces in practice: drift nobody notices
until something downstream reads it — in this case the Phase C docs↔code bridge, which
silently resolved 108 file mentions instead of the full set.

`codebase-memory-mcp`'s MCP tools are only reachable inside a Claude Code conversation, so
they cannot be imported by `agent_core` at runtime (this is the same dead end recorded in
`agent_core/context/docs_bridge.py`'s module docstring). Its **CLI** (`codebase-memory-mcp cli
<tool>`) can be shelled out to exactly the way `bootstrap_repo.py` shells out to graphify
today, which is what makes the swap possible without changing any consumer.

## Decision

`codebase-map.json` **stays** — the schema is the seam, the engine behind it is not.
[ADR 0006](0006-deterministic-scoring-split-from-llm-narrative.md) requires every number a
human sees to be computed from this file; nothing about that changes.

The producer changes: `scripts/codebase_memory_to_codebase_map.py` shells out to
`codebase-memory-mcp cli index_repository` and `cli query_graph`, and emits the identical
schema (`files`, `edges`, `endpoints`, `entities`). `scripts/bootstrap_repo.py` calls it
instead of `run_graphify_extraction()`. `tools/graphify/`, `scripts/graphify_to_codebase_map.py`,
and the stray `graphify-out/` output directories are deleted.

Mapping from the knowledge graph to the map schema:

| Map field | Graph source |
|---|---|
| `files` | `File` nodes (path + extension) |
| `edges` | `CALLS` / `IMPORTS` / `USAGE` edges, projected from symbol → symbol onto file → file |
| `endpoints` | `Route` nodes (`name` = path, `method`, owning file) |
| `entities` | `Class` nodes (name, file) |

## Consequences

- **The `codebase-memory-mcp` binary becomes an onboarding prerequisite**, replacing the
  vendored graphify checkout and its Fireworks provider config. One install, no API key.
- **Map generation stops making an LLM call.** It is now pure static analysis, which is
  strictly better alignment with ADR 0006 — the map feeding deterministic scores is itself
  deterministic and reproducible.
- **379 MB and a second index leave the tree.**
- **Fidelity shifts.** graphify's endpoint/entity detection was heuristic and self-described
  as "review manually"; the graph's `Route` and `Class` nodes are extracted structurally.
  Edge *types* differ in name (`CALLS`/`IMPORTS`/`USAGE` rather than graphify's labels);
  `CodebaseMap.trace_dependencies()` treats edges as an undirected adjacency list and ignores
  the type, so blast radius is unaffected.
- **Single-writer rule applies.** The generator runs `cli index_repository`, which must never
  execute against a project whose MCP server is live in a Claude session — two writers corrupt
  the SQLite graph. The script therefore skips indexing when the project is already indexed
  and only re-indexes on an explicit `--reindex`.
- Spec 02 (`specs/phase-0/02-codebase-graph/spec-plan.md`) described the graphify pipeline as
  the generator; it is updated to describe this one. The `graphify` sections of
  `docs/vision/item-list.md` were already marked legacy/deferred and stay as history.

---

## Amendment — 2026-09-10 (narrowed by [ADR 0111](0111-cbm-0-10-x-account-daemon-retires-onboarding-cache-isolation.md))

The **single-writer rule** above and the generator's skip-indexing-when-a-server-is-live
guard rest on the cbm **0.9.0** model, where `cli index_repository` wrote the SQLite graph
directly. cbm **0.10.x** introduced an exclusive **account daemon** that coordinates all
writes to the shared store — `cli index_repository` against a *distinct* project is now
daemon-mediated, so the "two writers corrupt the graph" hazard no longer applies to the
onboarding path (which indexes a customer repo as its own project). Per ADR 0111,
onboarding stops isolating its cache and indexes into the ambient store.

This does **not** repeal `guardrails.md` N2. Re-indexing *this repo's own project* while a
live MCP session serves it stays discouraged and goes through the MCP `index_repository`
tool, not the CLI. The decision text above is unchanged (N13).
