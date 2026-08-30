# Block: Product Understanding Agent

*Level 3 of [../05-building-block-view.md](../05-building-block-view.md). Code:
`agent_core/agents/product_understanding.py`.*

## Purpose

The repo knowledge substrate every other agent reads. It answers "what does this diff touch, what
else depends on it, what rules govern it, and how connected is it?" — **without calling an LLM.**

## Trigger

Runs first in every pipeline. Also reachable standalone as `agent-cli context` (JSON, no LLM) and
`agent-cli plan-context` (scoped to a feature request instead of a diff).

## Inputs

| Input | Source |
|---|---|
| Modified file list | `ContextBus.modified_files`, from `git_context.resolve_impact_diff()` |
| `codebase-map.json` | Built from the `codebase-memory-mcp` graph by `agent_core/context/codebase_map_project.py` (ADR 0010; relocated from `scripts/` per ADR 0056 §5, with a CLI shim kept at `scripts/codebase_memory_to_codebase_map.py`) |
| `constitution/product/product-rules.md` | `ProductRules` |
| `constitution/docs/*.md` | Synced from Confluence/Notion by `agent-cli sync-docs` |

## Output — `ContextBus.product_understanding`

`ProductUnderstandingContext`: `modified_files`, `related_files`, `edges`, `endpoints`, `entities`,
`rules`, `synced_docs`, `blast_radius_score`.

## Algorithm

1. Normalize modified paths against the map.
2. Walk dependency edges to `related_files` (bounded by `trace_dependencies`' max depth).
3. Attach the endpoints/entities those files define.
4. Select matching product rules.
5. `_compute_blast_radius_score()` — **deterministic**:
   - `blast_radius` = count of reachable related files (co-failure reach).
   - `severity_score` = highest whole-map degree (in+out) among modified files (impact-if-it-fails).
   - `severity_label` = bucketed 🔴/🟡/🟢 at degree thresholds `_SEVERITY_HIGH_DEGREE = 10` /
     `_SEVERITY_MEDIUM_DEGREE = 3` — module constants, deliberately one place to tune.
   - `keystones_touched` = modified/related files that are whole-map hubs.
   - `confidence_notes` = **blind spots** — files the graph has no data for. This is the agent
     stating what it doesn't know, and it is the input a persona needs most when judging whether to
     trust a score.
6. `_load_synced_docs()` lists relevant `constitution/docs/*.md`, narrowed via
   `context/docs_bridge.py` when the index exists.

## HITL

Produces no approval of its own. Everything a persona later decides on is downstream of the numbers
this block computes — which is exactly why they must stay LLM-free
([ADR 0006](../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md)).

## Known gaps

- Synced docs are listed unfiltered unless the docs-bridge index has been built (`agent-cli index-docs`).
- The severity thresholds are global constants, not per-repo calibrated — a small repo and a
  monorepo are scored on the same degree scale.
- `codebase-map.json` is a build artifact; nothing detects that it has gone stale relative to `HEAD`.
