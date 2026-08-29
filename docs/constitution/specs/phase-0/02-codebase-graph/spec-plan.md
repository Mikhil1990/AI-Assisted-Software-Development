# Spec Plan: Codebase Graph Generation (`graphify`)

**Status:** `built` · engine **replaced** by `codebase-memory-mcp` ([ADR 0010](../../../../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md)); map schema unchanged

> **⚠️ Engine superseded 2026-08-22.** This spec was written around the Graphify VS Code
> extension/CLI (sections "Existing System Fit", "Input", D-04 below still describe it, kept as
> the planning record). The generator is now `codebase-memory-mcp` +
> `scripts/codebase_memory_to_codebase_map.py` — see "Generator behavior" below and
> [ADR 0010](../../../../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md).
> The `codebase-map.json` schema this spec defines is unchanged and still authoritative.

**Phase:** 0 — Bootstrapping  
**itemList:** #3 (graphify Mapping Tool)  
**Depends on:** Spec 01 (guinea pig cloned)  
**Blocks:** Spec 03 (Product Constitution merge), Spec 05 (`run_check.py` PU context)

---

## Implementation Status (reviewed 2026-08-23)

**✅ Delivered; engine replaced, schema unchanged.** The `codebase-map.json` this spec defines
is still the single input every deterministic score in the platform reads. What changed is only
what fills it.

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | `codebase-map.json` at repo root (D-05) | ✅ Built | Decision holds; every consumer expects this path |
| 2 | Mandatory `edges` / `endpoints` / `entities` sections | ✅ Built | Schema unchanged since Phase 0 |
| 3 | **Graphify as the generator (D-04)** | ✅ Superseded 2026-08-22 | `codebase-memory-mcp` + `scripts/codebase_memory_to_codebase_map.py` — [ADR 0010](../../../../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md). graphify is deleted. One engine, not two |
| 4 | Adapter requires no LLM key | ✅ Improved | The Graphify path needed a Fireworks provider config; the adapter needs none |
| 5 | Deterministic — same input, same map | ✅ Built | Given a fixed index |
| 6 | Rerunnable / regenerable | ✅ Built | `--reindex`; refuses to run while a Claude Code session holds the graph DB open, since two writers corrupt it |
| 7 | Run during onboarding | ✅ Built | `scripts/bootstrap_repo.py::generate_codebase_map()` |
| 8 | Degree/keystone computation over the map | ✅ Built (2026-08-16) | Not foreseen here — see [phase-1/05](../../phase-1/05-deterministic-blast-radius-score/spec-plan.md) |
| 9 | Known limitations documented (DI, dynamic registration) | 🟡 Partial | Surfaced at runtime as `confidence_notes` rather than in the map file |
| 10 | Staleness detection | ❌ Not built | A stale map silently under-reports blast radius |

> The sections below that describe Graphify (Existing System Fit, Input, D-04) are kept as the
> planning record. "Generator behavior" documents the engine actually in use.

---

## Problem

The Product Understanding Agent needs a **structural memory** of the guinea pig repo: files, import edges, API routes, and database/model entities. Phase 0 requires a machine-readable artifact (e.g. `codebase-map.json`) generated from the cloned repository before any LLM agent runs.

---

## Existing System Fit

- Phase 0 doc references a `graphify` tool/extension — **no implementation exists yet** in this workspace.
- Agent logic will **consume** the map; generation can live in the guinea pig repo or a small script copied into it during bootstrap.
- [`docs/vision/components/product-understanding-agent.md`](../../../../vision/components/product-understanding-agent.md): Phase 0 needs only a **static graph**, not full ingestion pipelines.

Prefer: minimal custom generator over new frameworks (Simplicity Guardrails).

---

## Functional Behavior

### Input

- Root path: `src/` in **dotnet/eShop** (service `.csproj` folders)
- Graphify indexes C# via Tree-sitter (classes, methods, imports, call graphs)

### Output

Primary artifact: **`codebase-map.json`** at **guinea pig repo root** (verified D-05).

**Source tool:** Graphify VS Code extension / CLI (see D-04). Graphify emits `graphify-out/graph.json` and `GRAPH_REPORT.md`; a thin **adapter script** normalizes Graphify output into `codebase-map.json` at repo root.

Minimum schema:

```json
{
  "version": "1",
  "generated_at": "ISO-8601",
  "root": "backend/",
  "files": [
    {
      "path": "app/models/user.py",
      "kind": "model",
      "exports": ["User", "UserCreate"],
      "imports": ["app.core.db", "sqlmodel"]
    }
  ],
  "edges": [
    { "from": "app/api/routes/users.py", "to": "app/models/user.py", "type": "imports" }
  ],
  "endpoints": [
    { "path": "/api/v1/users/", "method": "GET", "handler_file": "app/api/routes/users.py", "handler_symbol": "read_users" }
  ],
  "entities": [
    { "name": "User", "file": "app/models/user.py", "fields": ["email", "is_active"] }
  ]
}
```

Exact fields may vary by stack; **edges**, **endpoints**, and **entities** are mandatory sections.

### Generator behavior (codebase-memory-mcp + adapter)

Superseded the Graphify pipeline on 2026-08-22 — see
[ADR 0010](../../../../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md).
The map schema below is unchanged; only the engine that fills it changed.

1. **Index the target repo** (done for you by step 2 when the repo is not indexed yet):
   ```bash
   codebase-memory-mcp cli index_repository --repo-path <repo> --mode fast
   ```
2. **Run the adapter** from the meta-repo:
   ```bash
   python scripts/codebase_memory_to_codebase_map.py <repo> -o <repo>/codebase-map.json --root <scan_root>
   ```
   It resolves the graph project from the repo path, queries `File` / `CALLS` / `IMPORTS` /
   `USAGE` / `Route` / `Class`, and writes the map. No LLM call and no API key — unlike the
   Graphify path, which needed a Fireworks provider config.
3. Commit `codebase-map.json` at the repo root.

`scripts/bootstrap_repo.py::generate_codebase_map()` runs exactly this during onboarding.

### Regeneration

- Manual: re-run the adapter; it re-queries the current index and rewrites the map.
- Stale index: add `--reindex` (refuses to run while a Claude Code session holds the graph
  DB open — two writers corrupt it; pass `--force` only when certain no server is live).
- The map is deterministic given an index: same graph in, same map out.

---

## Open Decisions — VERIFY BEFORE IMPLEMENTATION

| ID | Question | Options | Recommended |
|----|----------|---------|-------------|
| D-04 | Graphify implementation | A: safishamsi/graphify @ `tools/graphify`, B: Custom AST | **A** ✓ |
| D-04b | Cursor + CLI | `.cursor/rules/graphify.mdc`; `uv run --directory tools/graphify graphify` | Verified ✓ |
| D-05 | Output file location | A: repo root `codebase-map.json`, B: `constitution/product/` | **A** ✓ |
| D-06 | Include test files in graph? | Yes / No | **No** for v1 (reduce noise) |

**Checkpoint:** D-04 and D-05 must be verified before writing the generator.

---

## Infra/Operational Requirements

- Runs locally on developer machine and in CI (later Spec 06) — no cloud
- Single Python script acceptable even if guinea pig is Node (generator lives in agent tooling copied to fork)

---

## Risks

- Static analysis misses DI-injected dependencies and dynamic endpoint registration — document in `limitations[]`.
- eShop microservices may produce large graphs — initial index scoped to `src/` API projects only.
- Graphify output schema may differ from target schema — adapter must be tested (Task 03).

---

## Implementation Plan

1. [`tasks/01-define-map-schema.md`](tasks/01-define-map-schema.md)
2. [`tasks/02-implement-generator.md`](tasks/02-implement-generator.md)
3. [`tasks/03-run-and-validate-output.md`](tasks/03-run-and-validate-output.md)

---

## Constitutional Alignment

| Constitution | Alignment |
|--------------|-----------|
| **Simplicity** | One script, one JSON file — no graph DB |
| **Anti-bloat** (`99-execution-enforcement.md`) | ≤3 new files in guinea pig fork for this spec |
| **Repo Fit** | Generator reads guinea pig structure; does not refactor guinea pig code |

---

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|---------------|------|
| D-04 | safishamsi/graphify @ `tools/graphify` | User | 2026-06-13 |
| D-04b | Cursor rule: `.cursor/rules/graphify.mdc`; CLI via `uv run --directory tools/graphify graphify` | Agent | 2026-06-13 |
| D-05 | Repo root `codebase-map.json` | User | 2026-06-13 |
| D-06 | _pending_ | | |

---

## Success Criteria

- [ ] `codebase-map.json` exists at agreed path (D-05)
- [ ] JSON validates against agreed schema (Task 01)
- [ ] At least 20 `edges` and 5 `endpoints` across eShop `src/` services
- [ ] Generator is rerunnable with identical inputs producing stable output (sorted keys/files)
- [ ] Known limitations documented in JSON or adjacent README snippet
