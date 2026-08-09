# Implementation Tracker

Tracks build progress against the plan. Phased so each phase is independently runnable. Per project rules: minimum that works, reuse what exists, no YAGNI.

---

## Locked MVP Decisions

| Decision | Choice |
|---|---|
| LLM providers in MVP | `copilot` (vscode.lm) + `local` (Ollama/etc.) + `none` (deterministic). Cursor/Claude Code/Augment deferred to `coding-tool-bridge` shell-delegate path post-MVP. |
| Graph storage | JSON on disk (`.vscode/kg/graph.json`). No custom binary format for MVP. |
| First languages | TypeScript / JavaScript via tree-sitter. |
| Doc integration | Local markdown only for MVP. Confluence/Notion sync is a later phase. |

---

## Phase 0 — First Vertical Slice (the only thing we build first)

Goal: prove the full chain end-to-end with the thinnest possible path. If this works, every other ingester is "another node type" and every UI piece is "another consumer."

```
tree-sitter parse 1 .ts file
    → create File + Function nodes + DEFINES + CONTAINS edges
    → write to .vscode/kg/graph.json
    → read back via QueryService
    → render a hover card on that function showing its node + edges
```

### Slice tasks

- [x] VS Code extension scaffold (`package.json`, `extension.ts`, activate on workspace open)
- [x] `.vscode/kg/` directory init + JSON graph store (NodeStore, EdgeStore, simple indexes)
- [x] ~~tree-sitter TS parser wrapper~~ → used VS Code native `executeDocumentSymbolProvider` instead (no tree-sitter dependency; free File/Function/Class nodes). Regex for imports.
- [x] Ingester coordinator: parse-on-save for a single file
- [x] QueryService: `nodeByPath(path)` + `symbolAt(path,line)` + `traverse(edgeType, depth)`
- [x] Hover provider: show node summary + inbound/outbound edges for symbol under cursor
- [x] Manual test path ready: compile clean, no lint errors, emits `out/`. See testing notes below.

**Exit criteria:** open a TS file in a test workspace, save, hover a function, see its callers/imports from the local JSON graph. No LLM, no git, no build, no REST server yet.

**How to test in VS Code:**
1. Open this folder in VS Code, press `F5` to launch Extension Development Host.
2. In the host window, open any `.ts` file with functions/imports.
3. Save the file (triggers ingestion). Run `Knowledge Graph: Show Stats` to confirm nodes/edges > 0.
4. Hover a function → hover card shows `Node: Function: <name>` + inbound (Defined/imported by) and outbound (Defines/imports/contains) edges.
5. Inspect `.vscode/kg/graph.json` to confirm persistence.

**Note on "callers":** true call-graph edges (`CALLS`) are deferred to Phase 1. Phase 0 hover shows `DEFINES`/`CONTAINS`/`IMPORTS` edges — i.e. who defines/imports the symbol, not who invokes it.

---

## Phase 1 — Core Ingesters (only after Phase 0 is green)

- [x] Git ingester — `child_process` `git log` (last 500), Commit/Author nodes, `MODIFIED_BY`/`AUTHORED_BY`/`INTRODUCED` edges. **Commit classification deferred to Phase 3** (stored as `unknown`); `FIXED_IN` edges deferred with it.
- [x] Build output ingester — VS Code Diagnostics API → `BuildEvent` nodes + `BROKE_IN` edges, reconciled live on `onDidChangeDiagnostics`.
- [x] IDE context ingester — in-memory `IdeSessionIngester` tracking active file, open files, cursor, last edit. **Not persisted to graph.json** (per decision).
- [x] Document ingester — local markdown via regex → `Document` nodes, `DOCUMENTS`/`REFERENCES` edges. LLM-inferred doc-code alignment deferred to Phase 3.
- [x] Wired into coordinator (markdown saves → DocumentIngester) + `extension.ts` + 2 new commands (`Ingest Git History`, `Ingest All Markdown Docs`).
- [x] Compiles clean, no lint errors.

**Decisions locked for Phase 1:** git depth = last 500 commits; build source = VS Code Diagnostics API (not task output); IDE session = in-memory only; git access = raw `child_process` (no simple-git dep).

---

## Phase 2 — Cross-Repo + UI

- [x] Integration contract ingester — OpenAPI (JSON + minimal YAML) + Protobuf/gRPC `.proto` + AsyncAPI (JSON + minimal YAML) → `APIInterface` nodes; code scan for express-style route declarations (`EXPOSES_API`), HTTP client calls (`CALLS_API`), and pub/sub SDK calls across common brokers (Azure Service Bus / Event Grid, kafkajs, amqplib/RabbitMQ, NATS, AWS SNS/SQS) plus a conservative `topic:`/`queue:` literal catch-all. Publish = `CALLS_API`, subscribe = `EXPOSES_API`; inferred async interfaces are marked `inferred: true` with `broker` set so a human can confirm them per repo.
- [x] Multi-repo workspace support + `Repository` + `WorkspaceRoot` nodes — per-folder `git log`, `BELONGS_TO` edges from each File to its Repository (and Repository → WorkspaceRoot). Store path still `.vscode/kg/` in the first folder.
- [x] Impact preview panel — webview (beside editor) showing callers, outbound deps, related docs, API interfaces, build failures, recent commits, and a change-risk rating derived from commit volume + bug-fix ratio.
- [x] Session-aware sidebar — `codebaseKg.sessionSidebar` TreeView in the Explorer, auto-refreshing on active editor / save / diagnostics changes; shows active file, callers, callees, docs, recent commits, build failures, API interfaces, and session open files.

**Decisions locked for Phase 2:** no new deps (YAML/protobuf via focused regex, JSON native); APIInterface keys are `openapi:<METHOD> <path>` / `grpc:<Service>.<Method>`; inferred API nodes (from code, no spec) are marked `inferred: true`; only HTTP method+path is matched across repos (cross-repo linking happens when two repos emit the same key).

---

## Phase 3 — Integration Bridges

- [x] LLM provider bridge: `none` (deterministic) + `local` (OpenAI-compatible HTTP) + `copilot` (`vscode.lm`) + `coding-tool-bridge` (shell-delegate for Cursor/Claude/Augment CLI)
- [x] Commit classification via LLM bridge — label each Commit `bug-fix / feature / refactor / chore / hotfix`; add `FIXED_IN` edges from bug-fix commits to implicated files
- [x] Local REST server on port 9998 (loopback only) — `/query?anchor=…&depth=…`, `/query/bug-hotspots?days=…`, `/symbol?name=…`, `/stats`
- [x] VS Code extension exports API for inter-extension queries (`query`, `querySymbol`, `getContextMap`, `stats`)
- [x] `coding-tool-bridge` shell-delegate (Cursor/Claude/Augment via CLI)

**Decisions locked for Phase 3:** no new deps (HTTP via Node 18 global `fetch`, REST server via built-in `http`); `vscode.lm` used opportunistically with runtime guard (falls back to `none` on older VS Code); commit classification runs in batches (≤25 commit messages per LLM call) to bound token cost; REST server binds `127.0.0.1` only and rejects non-loopback connections.

---

## Phase 4 — Doc & Work-Item Sync (post-MVP)

- [x] Azure DevOps work-item sync — pull PBI / Bug / User Story / Feature / Task work items referenced in commit messages (and/or via WIQL query); enrich `Feature` nodes with title, state, type, area, URL; link to commits via `IMPLEMENTED_BY`
- [x] Confluence API sync — pull pages from configured spaces, convert storage-format HTML to Markdown, cache under `.vscode/kg/cache/confluence/`, feed into Document ingester; credentials in VS Code `secrets` vault
- [ ] Notion sync — deferred (Confluence first; Notion API shape is similar and can reuse the cache+ingest pipeline)
- [ ] C4 / Mermaid architectural doc parsing — deferred (lower value than ADO + Confluence for our environment; revisit)

**Decisions locked for Phase 4:** Azure DevOps auth = PAT via Basic (`:PAT`), org/project/area from `kg.config.json`; commit-message ticket refs parsed as `AB#\d+` (ADO), `#\d+` (generic), `[A-Z]+-\d+` (Jira-style) → `Feature` placeholder nodes, enriched by ADO sync; Confluence Cloud auth = `email:apiToken` Basic, Space ID(s) from config; no HTML→MD dependency (focused converter for headings/lists/code/links/tables); cached MD reuses the existing Document ingester so cloud docs get `DOCUMENTS`/`REFERENCES` edges to code automatically.

---

## Phase 5 — SDLC Context Pipeline

Goal: fetch the right slice of the graph for a specific SDLC operation and hand it to a coding tool as context. Deterministic — reads the pre-built graph only; no LLM inside the plugin.

- [x] Operation-aware context recipes (`src/bridge/operationContext.ts`):
  - `feature-doc` — Feature props + implementing commits + touched files/symbols + APIs + linked docs + related features in area
  - `pbi` — existing work items in area + bug-fix hotspots + API surfaces + recent commits
  - `tech-spec` — dependents/deps + full API contract + **cross-repo callers/exposers** + docs + commits + build failures
  - `plan-task` — blast radius + change risk + related work items + blocking build failures + dependency chain
  - `update-docs` — for changed files (last commit / session): docs that `DOCUMENTS` them + features implemented + API interfaces possibly shifted
- [x] REST routes `GET /context/<operation>?...` on port 9998
- [x] VS Code command `Knowledge Graph: Build SDLC Context` → quick-pick operation → resolve anchor → preview panel with Copy button
- [x] Extension exports API `buildContext(operation, params)`

**Decisions locked for Phase 5:** one module with one builder per operation (no abstract framework); anchor resolved from active editor (tech-spec/plan-task), Feature quick-pick (feature-doc/pbi), or last-commit files (update-docs); cross-repo blast radius surfaced for API-anchored specs; handoff = clipboard + REST + exports (the coding tool's own LLM does the reasoning). **Query-based area resolution:** `pbi` and `feature-doc` accept a free-text `query` (e.g. the PBI description); an **LLM-assisted preprocessor** (small model via the configured `LLMClient`) normalizes it to lowercase search terms + an optional candidate area, handling synonyms/root forms ("credential recovery" → "auth", "password"). The deterministic scorer then matches those terms against Feature haystacks (title + areaPath + related file/api labels); the LLM's area hint is confirmed against real `areaPath` values before use. With `llm.provider: "none"` the preprocessor falls back to a simple tokenizer, so the pipeline stays fully deterministic and zero-token. Exposed via `?query=` on REST and a "Describe it (type a query)" quick-pick option in the VS Code command.

---

## Status

**Current phase:** Phase 5 (SDLC Context Pipeline) — code complete, pending live test.
**Next action:** after ingesting git + ADO + Confluence (Phases 1–4), run `Knowledge Graph: Build SDLC Context` → pick an operation. For **Feature Document / PBI**, pick a work item (or Esc to use the most recent) → get a context block → Copy → paste into Cursor/Copilot chat to draft the doc/PBI. For **Technical Specification / Plan Task**, anchor on the active file or an API interface → the block includes cross-repo callers/exposers and change risk. For **Update Docs (after impl)**, choose last-commit or session files → get the list of docs/features/APIs to review. Terminal agents can `curl "http://127.0.0.1:9998/context/tech-spec?anchor=<absPath>&line=<n>"` or `/context/feature-doc?anchor=ADO-123` or `/context/update-docs`. Other extensions can call `api.buildContext(operation, params)`.
