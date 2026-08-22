# Spec Plan: Codebase Graph Generation (`graphify`)

**Phase:** 0 — Bootstrapping  
**itemList:** #3 (graphify Mapping Tool)  
**Depends on:** Spec 01 (guinea pig cloned)  
**Blocks:** Spec 03 (Product Constitution merge), Spec 05 (`run_check.py` PU context)

---

## Problem

The Product Understanding Agent needs a **structural memory** of the guinea pig repo: files, import edges, API routes, and database/model entities. Phase 0 requires a machine-readable artifact (e.g. `codebase-map.json`) generated from the cloned repository before any LLM agent runs.

---

## Existing System Fit

- Phase 0 doc references a `graphify` tool/extension — **no implementation exists yet** in this workspace.
- Agent logic will **consume** the map; generation can live in the guinea pig repo or a small script copied into it during bootstrap.
- [`docs/vision/components/product-understanding-agent.md`](../../../docs/vision/components/product-understanding-agent.md): Phase 0 needs only a **static graph**, not full ingestion pipelines.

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

### Generator behavior (Graphify + adapter)

1. **Run Graphify** on eShop guinea pig (see [`tools/graphify/INSTALL.md`](../../../tools/graphify/INSTALL.md)):
   ```bash
   uv run --directory tools/graphify graphify extract ./src --no-cluster
   ```
   Outputs: `graphify-out/graph.json`, `GRAPH_REPORT.md`
2. **Run adapter** from meta-repo:
   ```bash
   python scripts/graphify_to_codebase_map.py graphify-out/graph.json -o codebase-map.json
   ```
3. Commit `codebase-map.json` at repo root; reference `GRAPH_REPORT.md` in product constitution.

### Regeneration

- Manual: Graphify re-index → adapter → diff `codebase-map.json`
- In Cursor: `/graphify ./src` then re-run adapter
- After code edits: `graphify update ./src` (AST-only, no API cost)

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
