# Technical Architecture Plan: Codebase Knowledge Graph — VS Code Plugin (MVP)

## Audience

This document is written for both the engineering team building the system and non-technical stakeholders who need to understand scope, decisions, and expected outcomes.

---

## 1. Goal

Build a VS Code plugin that constructs a persistent, machine-understandable knowledge graph of a software project from local sources only — no external service integrations required.

The graph connects code, git history, workspace documents, IDE context, and build output into a single unified model that can be queried to answer questions that no single tool can currently answer.

---

## 2. What Problem This Solves

Engineers repeatedly reconstruct context that already exists in their local workspace. They ask questions such as:

- Why does this component exist?
- Which commit introduced this behavior?
- Which docs relate to this module?
- What changed recently in this area?

Current tools answer these questions in isolation. This plugin answers them by traversing relationships across all local information sources simultaneously.

---

## 3. Data Sources (MVP Scope)

The MVP ingests local sources as primary inputs and supports optional external API bridges for enterprise documentation (e.g., Confluence/Notion) and multi-repository workspaces.

| Source | Type | What is captured |
|---|---|---|
| **Git Repositories** | Local | Commits, branches, file change history, authorship, tags (supports multi-repo workspaces) |
| **Workspace Files** | Local | Source code, markdown docs, config files, `.env` structure, OpenAPI specs, `.proto` files |
| **Enterprise Wiki (Confluence/Notion)** | Optional API Sync | Documents, requirements, release notes, architecture diagrams (fetched via background API connector) |
| **IDE Context** | Local | Currently open files, cursor position, recent edits, active branch |
| **Build Output & Logs** | Local | Compiler errors, build success/failure, test results, lint output |

---

## 4. Knowledge Graph Model

### 4.1 What Is a Knowledge Graph Here

A knowledge graph is a set of typed **nodes** (entities) connected by typed **edges** (relationships). Unlike a relational database, traversal across relationships is a first-class operation. 

To support system integrations across repositories and align them with business architecture, our model includes first-class support for **Repositories**, **Features**, and **API/Integration Interfaces**.

### 4.2 Node Types

```
WorkspaceRoot
    Repository         — A git repository within the workspace (supporting multi-repo layouts)
        Package
            File
                Class
                Function
                Variable
                ImportStatement
    Commit
        CommitFile     — File touched by a commit
    Document           — Markdown files, README, ADR, or fetched Confluence/Notion pages
    BuildEvent         — Local build run with pass/fail status
    IDESession         — Current open files, cursor position, active workspace state
    Symbol             — Cross-file or cross-repository symbol reference
    Feature            — High-level business capability or requirement (e.g., "User Auth", "Checkout")
    APIInterface       — API routes, gRPC methods, or pub/sub message topics (cross-repo connectors)
```

### 4.3 Edge Types

| Edge | From | To | Meaning |
|---|---|---|---|
| `BELONGS_TO` | Repository → WorkspaceRoot | | Repository belongs to the current workspace |
| `CONTAINS` | Package → File | | File belongs to package |
| `DEFINES` | File → Class / Function | | File defines the symbol |
| `CALLS` | Function → Function | | Static call relationship |
| `IMPORTS` | File → File | | Import/require dependency |
| `MODIFIED_BY` | File → Commit | | Commit touched this file |
| `AUTHORED_BY` | Commit → Author | | Person who wrote commit |
| `DOCUMENTS` | Document → File / Class / Function / Feature | | Doc references code artifact or business feature |
| `INTRODUCED` | Commit → File / Function | | First time this artifact appeared |
| `BROKE_IN` | BuildEvent → File | | File implicated in build failure |
| `ACTIVE_IN` | IDESession → File | | File open in current session |
| `REFERENCES` | Document → Document | | Doc links to another doc |
| `IMPLEMENTED_BY` | Feature → Commit / File / Function | | Business feature mapped to specific commits or code elements |
| `CALLS_API` | Function → APIInterface | | Outbound API request, gRPC client invocation, or queue publish |
| `EXPOSES_API` | Function → APIInterface | | Inbound API router endpoint, gRPC server method, or queue subscription |

### 4.4 Design Principle

Every relationship is directional and typed. New edge types can be added without changing the graph engine. The schema is open — new node and edge types are introduced as new data sources are added.

---

## 5. Graph Engine — Adapting Understand Anything Patterns

### 5.1 Strategy: Copy and Adapt Core Patterns via AI

Instead of a full codebase fork, we will build a clean, custom repository from scratch. We will use AI coding assistants to port, copy, and adapt specific structural logic, configuration formats, and prompt schemas directly from the open-source **Understand Anything** plugin (MIT licensed). This keeps our extension extremely lightweight, fast, and free from any legacy monorepo boilerplate.

What we will copy and adapt from Understand Anything (using AI assistance):

| Component | UA Source | What It Gives Us |
|---|---|---|
| Tree-sitter parsing pipeline | `scan-project.mjs`, language extractors | File, class, function, import extraction — deterministic, multi-language |
| Graph schema | `knowledge-graph.json` format | Node and edge structure we extend with new types |
| `file-analyzer` agent | `agents/file-analyzer.md` | LLM summaries and semantic tags per file |
| `architecture-analyzer` agent | `agents/architecture-analyzer.md` | Architectural layer assignment |
| `article-analyzer` agent | `agents/article-analyzer.md` | Markdown doc entity and relationship extraction |
| Incremental update logic | Fingerprint-based change detection | Re-analyze only changed files, not full re-scan |
| Graph batching | `batch-graphs.py` | Parallel file analysis (20-30 files per batch) |

What we build on top:

- **Git Ingester [Extended]** — commit history, authorship, LLM commit classification, supporting multi-repository workspace indexing (new)
- **Build Output Ingester [New]** — build events linked to implicated files (new)
- **IDE Context Ingester [New]** — live session tracking (new)
- **Integration Contract Ingester [New]** — parses OpenAPI/Swagger specifications, `.proto` gRPC files, and queue/event configs to identify boundaries, routes, and client-server edges across repositories
- **Confluence / Notion API Sync Connector [New]** — polls cloud documentation spaces/folders, translates HTML/rich-text to local-cached markdown files, and pipes them directly into our document parsing stream
- **Extended Graph Schema** — new node types (`Repository`, `Commit`, `BuildEvent`, `IDESession`, `Feature`, `APIInterface`) and edge types (`BELONGS_TO`, `CALLS_API`, `EXPOSES_API`, `IMPLEMENTED_BY`)
- **The Three UI Components** — inline annotations, impact panel, session sidebar (new)
- **LLM Provider Config / Coding Tool Bridge** — pluggable routing layer (new, see Section 8)

### 5.2 Core Components

```
GraphStore
├── NodeStore       — stores nodes by id, type, properties
├── EdgeStore       — stores edges by source, type, target
├── IndexStore      — secondary indexes (by type, by file path, by symbol name)
└── ChangeLog       — append-only record of all mutations (enables undo / replay)

GraphEngine
├── Traversal       — depth-first and breadth-first edge walking
├── Pattern Match   — find subgraph patterns (e.g. "file modified in last 3 commits")
└── Query Builder   — composable query API used by the plugin and AI layer

GraphIO
├── Serializer      — write graph to disk in binary or JSON format
└── Deserializer    — load graph from disk into memory on startup
```

### 5.3 Storage

The graph is persisted to disk inside the workspace at `.vscode/kg/` (gitignored by default) as JSON for the MVP — the same proven format Understand Anything uses:

```
.vscode/kg/
    graph.json      — nodes and edges (single readable file for MVP)
    indexes/
        by_type.idx
        by_path.idx
        by_symbol.idx
    changelog.log   — append-only mutation log
```

JSON is debuggable and sufficient for MVP scale. A custom binary format is deferred until a measured performance wall justifies it.

### 5.4 Incremental Updates

The graph is not rebuilt from scratch on every file save. Instead:

1. A file watcher detects changes to specific files.
2. Only the affected nodes and their edges are removed and re-ingested.
3. The `ChangeLog` records the delta, enabling rollback.

This keeps re-indexing sub-second for single file changes.

---

## 6. Data Ingestion Layer

Each data source has a dedicated **Ingester**. Ingesters marked **[reused]** are adapted from Understand Anything. Ingesters marked **[new]** are built by us.

### 6.1 Source Code Ingester [reused — UA `file-analyzer` + tree-sitter]

- Tree-sitter parses source into a concrete syntax tree; same input always produces same output
- Extracts: files, classes, functions, imports, call sites, inheritance (scoped under its parent `Repository` node)
- Nodes created: `File`, `Class`, `Function`, `ImportStatement`, `Symbol`
- Edges created: `DEFINES`, `CALLS`, `IMPORTS`, `CONTAINS`
- Runs on file save events; incremental via fingerprint change detection

### 6.2 Document Ingester [reused — UA `article-analyzer` + Extended]

- Parses markdown files; extracts headings, wikilinks, explicit code references
- Supports local files, architectural docs (C4, ADRs), and Confluence/Notion pages (synchronized locally via our Confluence Connector)
- LLM layer (via configured provider) adds implicit doc-to-code alignment and maps documentation sections directly to high-level `Feature` or `APIInterface` nodes
- Nodes created: `Document`, `Feature`
- Edges created: `DOCUMENTS`, `REFERENCES`, `MAPS_TO_FEATURE`
- Runs on document save or background sync events

### 6.3 Git Ingester [new — Extended]

- Uses `simple-git` or `child_process` calls to `git log`, `git diff`, `git show` across all repositories in the current multi-root workspace
- LLM layer classifies each commit as: `bug-fix`, `feature`, `refactor`, `chore`, `hotfix`
- **Feature Alignment**: Parses issue/user story references (e.g., `#123`, `AB#123` for Azure DevOps, `[US-456]`, `[FEAT-78]`) from commit messages. Links the `Commit` to a `Feature` node representing that work item. If the `Feature` node doesn't exist, a placeholder is created and populated via doc/commit summaries.
- **Work-Item Enrichment (Phase 4)**: An Azure DevOps connector pulls the referenced work items (PBI, Bug, User Story, Feature, Task) from the ADO REST API and enriches the matching `Feature` nodes with title, state, type, area path, and web URL — so the `Feature` node is no longer just a placeholder.
- Nodes created: `Commit`, `CommitFile`, `Author`, `Feature`
- Edges created: `MODIFIED_BY`, `AUTHORED_BY`, `INTRODUCED`, `FIXED_IN` (bug-fix commits only), `IMPLEMENTED_BY` (Feature → Commit)
- Runs on plugin activation and after each local commit across active repositories

### 6.4 Build Output Ingester [new]

- Reads VS Code Task output and terminal streams (problem matchers)
- Parses error/warning lines to extract implicated file paths and line numbers
- LLM layer optionally summarizes the error to infer which architectural contract was violated
- Nodes created: `BuildEvent`
- Edges created: `BROKE_IN`
- Runs after each build task completes

### 6.5 IDE Context Ingester [new]

- Hooks into VS Code `window.onDidChangeActiveTextEditor`, `workspace.onDidChangeTextDocument`, and `selection` events
- Captures: currently open files, active file, cursor line/column, recent edit positions, active repository
- Nodes created: `IDESession`
- Edges created: `ACTIVE_IN`
- Updates in real time; does not write to disk until session ends

### 6.6 Integration Contract Ingester [new]

- Parses contract specifications inside workspace directories:
  - **OpenAPI / Swagger (`.json`, `.yaml`)**: Extracts route methods and paths (e.g., `POST /orders`).
  - **Protobuf / gRPC (`.proto`)**: Extracts packages, services, and method names (e.g., `UserService.GetUser`).
  - **Pub/Sub event configs (JSON, YAML, code-level annotations)**: Extracts message topic/queue names.
- When an outbound HTTP client request or gRPC stub call in Repo A is detected (e.g., calling `http://orders-service/orders` or invoking a gRPC client method), we link that call site to the respective `APIInterface`.
- When an inbound router endpoint or gRPC handler in Repo B is detected (e.g., routing `app.post('/orders', ...)` or implementing a gRPC service), we link that controller function to the same `APIInterface`.
- Nodes created: `APIInterface`
- Edges created: `CALLS_API` (outbound call site), `EXPOSES_API` (inbound controller/handler)
- This connects code *across* separate repositories through their integration contracts!

### 6.7 Confluence / Notion API Sync Connector [new]

- Pulls documentation from enterprise wikis if credentials and page IDs are provided in `kg.config.json`
- Converts Confluence pages/Notion databases under a specified root ID into structured Markdown files on disk inside the local `.vscode/kg/cache/` folder (gitignored)
- Feeds these synchronized Markdown files into the **Document Ingester** to automatically connect them to code elements and feature nodes
- Runs on demand or via a scheduled background interval (e.g., daily)
- Credentials are encrypted and stored in VS Code's native `ExtensionContext.secrets` vault (no raw tokens written to configuration files)

### 6.8 Azure DevOps Work-Item Sync Connector [new]

- Enriches the `Feature` placeholder nodes created by the Git Ingester's ticket-ref parsing (e.g., `AB#123`) with real work-item data from the Azure DevOps REST API
- Pulls PBI, Bug, User Story, Feature, and Task work items by ID (the set of IDs referenced in recent commit messages) and/or via a configurable WIQL query
- Populates `Feature` node properties: `title`, `state`, `workItemType`, `areaPath`, `assignedTo`, `url`; sets the node label to the work-item title
- Maintains `IMPLEMENTED_BY` edges (Feature → Commit) so traversals can walk Requirement → Commit → File → Function
- Authentication uses an Azure DevOps Personal Access Token (PAT) via HTTP Basic (`:PAT`); org, project, and optional WIQL come from `kg.config.json`; the PAT is stored in the VS Code `secrets` vault
- Runs on demand (command) after git ingestion, or on a scheduled interval

---

## 7. VS Code Plugin Architecture

```
Extension Host (Node.js)
├── Activation Entry Point      — registers commands, watches, event hooks
├── Ingestion Coordinator       — schedules and dispatches ingesters
├── Graph Engine (local)        — core graph store and traversal
├── Query Service               — exposes graph query API to UI and AI layer
├── AI Bridge                   — serializes graph subgraphs for LLM context injection
└── Webview Panel               — hosts the session-aware sidebar and impact panel

VS Code UI
├── Command Palette Commands    — trigger queries and re-index
├── Status Bar Item             — shows graph node count / last index time
├── Inline Editor Annotations   — gutter decorations and hover cards (see Section 7.1)
├── Impact Preview Panel        — pre-change risk summary (see Section 7.2)
└── Session-Aware Sidebar       — auto-surfacing relevant graph nodes (see Section 7.3)
```

### 7.1 Inline Editor Annotations

Inline annotations appear directly inside the code editor without requiring the developer to open a separate panel or dashboard.

**Gutter decoration** — a small icon beside each function or class showing:
- Last commit type (bug fix / feature / refactor) and how long ago
- Number of inbound callers
- Whether this symbol has an associated build failure

**Hover card** — on hover over a function or file, a compact card showing:
- Last commit message and author
- Linked doc (if any `DOCUMENTS` edge exists)
- Build failure count in the last 30 days
- Number of callers and callees

This keeps context in place. Engineers never need to leave the file they are reading.

### 7.2 Impact Preview Panel

Triggered manually before saving a file or before opening a pull request.

The panel shows a pre-change risk summary for the symbol or file currently under the cursor:

```
Impact Preview — src/auth/token.ts → refreshToken()

Callers (3):
  src/middleware/guard.ts → validateToken()
  src/routes/user.ts → loginHandler()
  src/jobs/session.ts → renewSession()

Related docs (1):
  docs/auth-design.md — section: Token Lifecycle

Git risk signals:
  8 commits in last 30 days — 6 classified as bug-fix
  2 build failures implicating this file in last 14 days

LLM summary:
  This function is frequently changed and has a high bug-fix commit ratio.
  Callers span middleware, routes, and background jobs.
  Changes here carry high blast radius.
```

This is only possible because our graph combines code structure, git commit classification, and build failure history. No existing tool produces this from local sources.

### 7.3 Session-Aware Relevance Sidebar

A sidebar panel that automatically surfaces the graph nodes most relevant to the developer's current activity — no search or manual navigation required.

- As the developer opens or edits a file, the sidebar re-queries the graph anchored at that file
- Displays: callers, callees, recent commits, linked docs, build events, and related open files in the current session
- Ordered by relevance score (LLM-weighted by recency, edit frequency, and build signal)
- Updates within 1 second of file navigation

The sidebar replaces the "go find it in the dashboard" workflow. The graph comes to the developer rather than requiring the developer to go to the graph.

---

## 8. LLM and Coding Tool Integration Bridge

### 8.1 Purpose

Our plugin is designed to operate seamlessly alongside and inside existing developer ecosystems. Rather than acting as another isolated tool, it functions as a **relational intelligence layer** that integrates with any coding tools or LLM agents you currently run. 

This integration is bidirectional:
1. **Outbound Delegation (LLM tasks)**: The plugin routes semantic tasks (e.g., commit classification, file summarization, build error intent analysis) through whatever active LLM tool or endpoint the developer is using (Cursor, GitHub Copilot, Claude Code, Augment Code, Continue, local Ollama, etc.).
2. **Inbound Graph Queries (Context injection)**: The plugin exposes an open API so that external AI assistants, chat interfaces, and CLI tools can query the graph and pull rich, cross-repo relational context to answer developer queries.

### 8.2 Outbound LLM Configuration

Configured in VS Code settings (`settings.json`) or a workspace-level `kg.config.json` file:

```json
{
  "codebaseKg.llm": {
    "provider": "cursor",
    "localEndpoint": "",
    "model": "",
    "codingToolBridge": {
      "type": "vscode-api | http | shell-delegate",
      "command": "",
      "customHeaders": {}
    }
  }
}
```

| `provider` value | What happens | MVP? |
|---|---|---|
| `copilot` | Outbound LLM calls are routed to GitHub Copilot's Language Model API (`vscode.lm`). | ✅ |
| `local` | LLM calls are sent directly to a local, OpenAI-compatible completion server (Ollama, LM Studio, vLLM) via `localEndpoint`. | ✅ |
| `none` | All LLM-based enrichment is disabled; the graph runs in deterministic-only mode (zero token cost, fully local, fast). | ✅ |
| `cursor` | Delegated to Cursor's model. Implementation path to be verified; if no public extension API exists, routed via `coding-tool-bridge` shell-delegate instead. | Later |
| `claude-code` | Delegated to Claude Code's local CLI daemon via the shell-delegate bridge. | Later |
| `augment` | Delegated to Augment Code via the shell-delegate bridge. | Later |
| `coding-tool-bridge` | Generic shell/HTTP bridge for any CLI coding assistant (Cursor CLI, Claude Code, Augment, Continue, custom). | Later |

### 8.3 Ingestion and Query Flow

All internal components call a single interface, `LLMClient`. The provider config determines how this client resolves queries:

```
 Ingest / UI / AI Bridge
          │
          ▼
    LLMClient (Interface)
          │
  ┌───────┴───────────────────────────────────────────────────────┐
  │ provider = "cursor"              → Direct Cursor Extension API│
  │ provider = "copilot"             → vscode.lm Extension API    │
  │ provider = "claude-code"         → Claude Code Local Daemon   │
  │ provider = "augment"             → Augment Context Extension  │
  │ provider = "local"               → OpenAI HTTP Endpoint       │
  │ provider = "coding-tool-bridge"  → Custom WebSocket / Shell   │
  │ provider = "none"                → Graceful Fallback (No LLM) │
  └───────────────────────────────────────────────────────────────┘
```

#### The `coding-tool-bridge` Sub-Types:
- **`vscode-api`**: Resolves LLM requests by firing inter-extension messages to other registered VS Code Extensions (e.g., calling Continue's registered query API).
- **`http`**: Forwards prompts to any developer-configured endpoint (useful if running a custom team LLM gateway).
- **`shell-delegate`**: Fires a shell command (e.g., `my-ai-tool-cli prompt "..."`) and reads standard output. This ensures compatibility with literally **any** CLI coding tool.

### 8.4 Bidirectional Integration: Exposing the Graph to Existing Assistants

To let your existing coding assistants (e.g., Cursor Composer, custom terminal agents) utilize our graph's relationship maps, the plugin launches a secure local **Graph Access Server** and exposes VS Code extension entry points.

```
┌─────────────────────────────────┐
│     Your Active AI Assistant    │ (e.g. Cursor, Claude Code, Augment, etc.)
└────────────────┬────────────────┘
                 │ (1) Sends a NL or structured query (e.g., "what files broke in the last build?")
                 ▼
┌─────────────────────────────────┐
│  VS Code Extension Host (Local)  │
│  └─ Local HTTP Server (Port 9998)
│  └─ Extension Command API       │
└────────────────┬────────────────┘
                 │ (2) Executes query against our local QueryService & Traversal engine
                 ▼
┌─────────────────────────────────┐
│     Codebase Knowledge Graph     │ (Combines Code structure + Git + Build + Session)
└─────────────────────────────────┘
```

#### How External Tools Query Us:
1. **Via VS Code Extension API**:
   Any other VS Code extension can request a pre-computed context map:
   ```typescript
   const kgExtension = vscode.extensions.getExtension("sldc.codebase-knowledge-graph");
   if (kgExtension) {
     const api = kgExtension.exports;
     const contextMap = await api.query("src/auth/token.ts");
     // Returns structured markdown describing commits, callers, and build status!
   }
   ```
2. **Via Local REST Server**:
   A lightweight, gitignored HTTP server runs inside VS Code on port `9998` (only accessible from localhost):
   ```bash
   curl http://localhost:9998/query?anchor=src/auth/token.ts
   ```
   This returns a serialized context block that any external terminal script or agent can directly inject into their LLM prompts.

### 8.5 What LLM Is Used For (per provider call)

| Task | Ingester | LLM Input | LLM Output |
|---|---|---|---|
| Commit classification | Git Ingester | Commit message + diff summary | Label: `bug-fix / feature / refactor / chore` |
| File semantic summary | Source Code Ingester (from UA) | File content + parsed structure | Plain-English summary, tags, layer |
| Implicit doc-code alignment | Document Ingester | Doc section + nearby function names | Confidence-scored `DOCUMENTS` edges |
| Build error intent | Build Output Ingester | Compiler error message | Which contract was violated |
| Subgraph context injection | AI Bridge | Graph traversal result | Structured text context for LLM prompt |
| Session relevance ranking | Session Sidebar | Open files + graph subgraph | Ranked list of relevant nodes |

### 8.6 Deterministic Fallback

If `provider` is `none` or the configured provider is unavailable, every LLM task falls back gracefully:

- Commit classification → label defaults to `unknown`
- File summaries → omitted from graph (structural facts still present)
- Doc-code alignment → only explicit markdown links/references used
- Build error intent → raw error message stored as-is
- Session relevance ranking → ranked by recency only (no LLM weighting)

The graph remains fully functional in deterministic-only mode. LLM enrichment is additive, not required.

---

## 9. AI Integration Layer

### 9.1 Purpose

The knowledge graph is the persistent memory that AI assistants currently lack. Instead of asking the LLM to reconstruct relationships from raw files every time, the AI bridge extracts a relevant subgraph and injects it as structured context.

### 9.2 How It Works

```
User asks a question in the AI chat panel
        ↓
AI Bridge receives the question
        ↓
Query Service runs a graph traversal anchored at the relevant file/function/commit
        ↓
Returns a subgraph (nodes + edges) relevant to the question
        ↓
Subgraph is serialized to a compact text format and prepended to the LLM prompt
        ↓
LLM answers with full relational context, not just file content
```

### 9.3 Context Format (Injected into LLM)

```
[KNOWLEDGE GRAPH CONTEXT]
- File: src/auth/token.ts
  - Defined by: Package auth
  - Functions: generateToken(), validateToken(), refreshToken()
  - Called by: src/middleware/guard.ts → validateToken()
  - Last modified: commit a3f9b2 ("fix token expiry edge case") — 2 days ago
  - Documented by: docs/auth-design.md (section: Token Lifecycle)
  - Build failure: BuildEvent#42 — line 34 type error (3 days ago)
[END KNOWLEDGE GRAPH CONTEXT]
```

This gives the LLM factual, pre-computed relational context rather than requiring it to infer relationships from raw code.

### 9.4 SDLC Context Pipeline

The graph's value is realized when its facts are fetched in the right shape for a specific SDLC operation and handed to a coding tool (Cursor, Copilot, Claude Code, etc.) as context. Rather than a single generic context block, the plugin provides **operation-aware context recipes** — each traverses a different slice of the graph and serializes it for that operation.

```
SDLC operation (feature-doc | pbi | tech-spec | plan-task | update-docs)
        ↓
Anchor resolution (feature ref | active file/symbol | changed files | API)
        ↓
Graph traversal recipe (operation-specific edges and node types)
        ↓
Serialized context block (markdown, optimized for the operation)
        ↓
Handoff → coding tool prompt  (clipboard / REST / extension API)
```

| Operation | Anchor | What the recipe fetches | Used for |
|---|---|---|---|
| `feature-doc` | Feature (work item ref / area) | Feature props (title/state/type/URL from ADO), implementing commits, touched files & key symbols, exposed/called APIs, linked docs, related features in the same area | Writing a feature/document from existing implementation evidence |
| `pbi` | Feature / area / "new" | Existing work items in the area, bug-fix hotspots, API surfaces involved, recent commits | Drafting a new PBI with awareness of the current landscape |
| `tech-spec` | File / Function / APIInterface | Inbound dependents, outbound deps, full API contract details, **cross-repo callers/exposers** of the same API, related docs, recent commits, build failures | Producing a technical specification before implementation |
| `plan-task` | File / Function / APIInterface | Blast radius (importers), change risk (commit volume + bug-fix ratio), related work items, blocking build failures, dependency chain | Planning/scoping a task before coding |
| `update-docs` | Changed files (last commit or session) | Docs that `DOCUMENTS` each changed file, features implemented by the touching commits, API interfaces whose contract may have shifted | Reviewing which docs/features/APIs need updating after implementation |

**Cross-repo emphasis:** for `tech-spec` and `plan-task` anchored on an `APIInterface`, the recipe additionally walks `CALLS_API` / `EXPOSES_API` across all repositories to surface the true blast radius (e.g., "Repo A calls this API; Repo B exposes it — changing it affects both").

**Handoff mechanisms (deterministic; no LLM inside the plugin):**
1. **VS Code command** `Knowledge Graph: Build SDLC Context` → quick-pick the operation → resolve anchor → open a preview panel with a **Copy** button → paste into Cursor/Copilot chat.
2. **REST routes** `GET /context/<operation>?...` on port 9998 for terminal agents / Claude Code.
3. **Extension exports API** `buildContext(operation, params)` for other VS Code extensions.

The pipeline is deterministic: it only reads the pre-built graph. LLM enrichment (commit classification, doc-code alignment) happens during **ingestion**; the pipeline just fetches and shapes.

---

## 10. Query API (Internal)

The `QueryService` exposes composable query methods used by the Webview, AI Bridge, and Command Palette.

```typescript
// Examples of the internal query API shape

graph.query()
  .nodesOfType("File")
  .where("path", contains, "auth/")
  .traverse("CALLS", direction.outbound, depth(2))
  .result();

graph.query()
  .node(fileNode)
  .traverse("MODIFIED_BY")
  .traverse("AUTHORED_BY")
  .result();  // → who has modified this file and when

graph.query()
  .nodesOfType("BuildEvent")
  .where("status", eq, "failed")
  .traverse("BROKE_IN", direction.outbound)
  .result();  // → which files have been implicated in failures
```

---

## 11. MVP Deliverables

The MVP is scoped to produce a working VS Code plugin that satisfies the following:

| # | Deliverable | Source | Description |
|---|---|---|---|
| 1 | Graph Engine extension | Built on UA schema | NodeStore, EdgeStore, IndexStore, extended with multi-repository, Feature, and APIInterface types |
| 2 | Source Code Ingester | Reused from UA | Files, functions, imports, call edges via tree-sitter |
| 3 | Document Ingester | Reused from UA + Ext | Markdown files, headings, explicit and LLM-inferred links to code, supporting synchronized Confluence markdown cache |
| 4 | Git Ingester | New | Multi-repo commits, authorship, LLM commit classification, feature issue alignment (linking commits to parent Feature nodes) |
| 5 | Integration Contract Ingester | New | Parses OpenAPI, Protobuf/gRPC, and Pub/Sub queue configurations to draw integration edges across repositories |
| 6 | Confluence / Notion Connector | New | Lightweight sync script that pulls cloud pages, caches them locally as Markdown, and imports them |
| 7 | Build Output Ingester | New | Failed build events linked to implicated files |
| 8 | IDE Context Ingester | New | Open files, active file, recent edits, `ACTIVE_IN` edges |
| 9 | Coding Tool LLM & Query Bridge | New | Configurable `LLMClient` supporting Cursor, Copilot, Claude Code, Augment Code, Ollama, custom HTTP/Shell completions, and local HTTP REST / Extension API for inbound queries |
| 10 | Query Service | New | Composable cross-repository traversal API for internal and external assistant use |
| 11 | AI Bridge | New | Subgraph extraction and structured context injection via configured LLM / Coding Tool |
| 12 | Inline Editor Annotations | New | Gutter icons and hover cards showing commit type, callers, build failures, linked wiki docs |
| 13 | Impact Preview Panel | New | Pre-change risk summary combining callers, docs, git signals, and build history |
| 14 | Session-Aware Sidebar | New | Auto-surfacing relevant graph nodes based on current open file and edit activity |
| 15 | Command Palette + Status Bar | New | Re-index trigger, manual Confluence sync, graph stats, last indexed time |

---

## 12. What Is Explicitly Out of Scope for MVP

- Full real-time multi-developer cloud sync of graph stores (we use a fast, gitignored local `.vscode/kg/` database first)
- Direct integration with non-web/non-standard proprietary protocols (un-configured queue formats, closed-source protocols)
- Automatic code refactoring across multi-repo boundaries (we generate impact reviews and context, but do not execute cross-repo edits automatically)
- Heavy visual rendering of the complete system graph in a dedicated heavy webview (we prioritize the lightweight Session-Aware Sidebar and inline editor annotations)

---

## 13. Key Technical Decisions

| Decision | Choice | Reason |
|---|---|---|
| Base codebase | Custom built from scratch (with UA ported components) | Reuses specific Tree-sitter configurations and agent prompt patterns from UA via AI tools without codebase bloating or carrying fork boilerplate |
| Graph storage | JSON on disk (`.vscode/kg/graph.json`) for MVP | Debuggable, proven by UA; binary deferred until a measured perf wall justifies it |
| Cross-repo mapping | Interface contract parsing (OpenAPI / gRPC) + Shared ticket IDs | Connects isolated codebases deterministically without complex dynamic runtimes |
| Documentation integration | Sync cloud pages to local markdown cache | Simplifies ingestion pipeline (always parses Markdown) while seamlessly integrating Confluence/Notion |
| LLM integration (MVP scope) | `copilot` (vscode.lm) + `local` (Ollama etc.) + `none` (deterministic). Cursor/Claude Code/Augment deferred to `coding-tool-bridge` shell-delegate path post-MVP | Only integrate providers with a documented, callable API; avoid promising integrations we cannot verify |
| Inbound Assistant access | Local REST API + VS Code Extension exports | Lets existing AI tools (Cursor, Continue, terminal agents) leverage our graph's context out-of-the-box |
| Incremental update | UA's fingerprint change detection + new watchers for git/build/IDE | Re-processes only what changed |
| Plugin activation | On workspace open | Graph is ready before first query |

---

## 14. Open Questions

- What is the best synchronization schedule for Confluence pages to avoid rate limiting or API token exhaustion on large spaces?
- Should the C4 architectural structures be defined purely in Mermaid within docs, or support standard C4 DSL parsing?
- What security measures should we implement on our local REST server (Port 9998) to ensure only authorized local IDE scripts can query the codebase knowledge graph?
- Should the `Feature` node mapping support automatic sync with Jira/Azure DevOps APIs in a later phase, or is commit message ticket parsing sufficient for the MVP?
