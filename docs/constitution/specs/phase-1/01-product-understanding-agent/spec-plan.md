# Spec Plan: Product Understanding Agent

**Phase:** 1 — Change Impact Analysis
**Cases:** 1 (Automated PR Report), 2 (On-Demand IDE Check) — context supplier for both
**Depends on:** Phase 0 Spec 02 (`codebase-map.json`), Phase 0 Spec 03 (`product-rules.md`)
**Blocks:** Every other agent in the loop — all six consume its context
**Status:** `built` · deterministic context supplier for all six agents

---

## Problem

An LLM asked "what breaks if I change this file?" with only a diff in hand will hallucinate
dependencies. It needs **scoped architectural context**: which files import the changed ones,
which endpoints and entities they back, and which product rules govern them — assembled
deterministically before any token is spent.

Product Understanding is that supplier. It is the one agent in the loop that is not primarily
an LLM caller: its Phase 1 contract is to turn *modified file paths* into a *context bundle*.

---

## Planned Scope

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | Index, query and deliver scoped architectural metadata keyed on modified file paths | ✅ Built | `ProductUnderstandingAgent.execute()` loads `codebase-map.json` via `agent_core/context/codebase_map.py` |
| 2 | Traverse dependency edges (1-hop and 2-hop) to find related files | ✅ Built | 2-hop traversal over the map's `edges[]` |
| 3 | Filter endpoints and entities down to the ones the diff actually touches | ✅ Built | `endpoints`/`entities` filtered against modified + related file set |
| 4 | Extract the product rules relevant to those paths | ✅ Built | Excerpts matched out of `constitution/product/product-rules.md` |
| 5 | Publish to a shared context bus the downstream agents read | ✅ Built | `ProductUnderstandingContext` on `agent_core/context/context_bus.py` |
| 6 | Deterministic — no LLM call in the Phase 1 scope | ✅ Built | Holds. Also why `agent-cli context`/`plan-context` can back native skills with no model call |
| 7 | Surface synced external docs (Confluence/Notion) as context | ✅ Built (2026-08-12) | `_load_synced_docs()`, `synced_docs` field; relevance filtering added in Phase C |
| 8 | Deterministic blast-radius score attached to the context | ✅ Built (2026-08-16) | `_compute_blast_radius_score()` — specified separately in [05-deterministic-blast-radius-score](../05-deterministic-blast-radius-score/spec-plan.md) |

---

## Functional Behavior

```
modified file paths (from git diff or PR diff)
  → match nodes in codebase-map.json
  → walk inbound/outbound edges, up to 2 hops   → related_files[]
  → filter map endpoints/entities to that set   → endpoints[], entities[]
  → substring-match product-rules.md sections   → rules[]
  → list constitution/docs/*.md synced pages    → synced_docs[]
  → compute degree-based severity               → blast_radius_score
  → publish ProductUnderstandingContext on the ContextBus
```

Entry points that drive it: `agent-cli review`, `agent-cli impact`, `agent-cli correct`,
`agent-cli plan`, `agent-cli build`, and the deterministic `agent-cli context` /
`agent-cli plan-context` JSON emitters used by the native Claude Code skills.

---

## Contracts

**Input:** `codebase-map.json` at target repo root (schema owned by
[Phase 0 Spec 02](../../phase-0/02-codebase-graph/spec-plan.md)), `product-rules.md` under
`constitution/product/`, and a list of modified paths.

**Output:** `ProductUnderstandingContext` — `modified_files`, `related_files`, `edges`,
`endpoints`, `entities`, `rules`, `synced_docs`, `blast_radius_score`.

**Degradation:** a missing or empty map must not crash the pipeline — it degrades to
modified-files-only context and records a confidence note, since a silent zero-blast-radius
report is worse than a flagged one.

---

## Risks & Open Questions

- Static analysis misses DI-injected and dynamically registered dependencies — the map's known
  limitation, inherited here. Mitigated by confidence notes, not solved.
- A stale `codebase-map.json` silently under-reports. There is no staleness check today.
- Rule extraction is substring matching, not semantic — precise but brittle to rewording.

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Simplicity** | Deterministic graph queries; no LLM, no vector store, no second index |
| **Repo Fit** | Reads the target repo's artifacts; never refactors the target repo |
| **Model-agnostic seam** | Emits data, not prose — so provider choice never affects it ([ADR 0005](../../../../decisions/0005-llmclient-protocol-as-model-agnostic-seam.md)) |

---

## Success Criteria

- [x] Given a modified file, returns ≥1 related file when a map edge exists
- [x] Endpoints/entities are filtered to the diff, not the whole repo
- [x] Runs with no API key and makes no model call
- [x] Missing map produces a clear degraded result, not an exception

---

## Review Notes

When reviewing the implementation against this spec, check: (1) that 2-hop traversal is
still bounded — an unbounded walk on a large map is the obvious regression; (2) that no
LLM client is instantiated anywhere in this agent's path; (3) that `synced_docs` relevance
filtering falls back to unfiltered when no bridge index exists (Phase C contract), rather
than returning empty.
