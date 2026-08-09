# Codebase Knowledge Graph — VS Code Extension

> **Relational Intelligence Layer for Multi-Repository Software Engineering**

The **Codebase Knowledge Graph** is a VS Code extension that builds and maintains a local, persistent, machine-understandable knowledge graph of your software project. 

By adapting and implementing core parsing patterns from the open-source **Understand Anything** parser engine, this plugin connects source code structure (AST), multi-repository integration boundaries (OpenAPI/gRPC contracts), temporal Git history (commit classification), build failure patterns, active IDE session signals, and cloud documentation (Confluence/Notion) into a single, unified relational model.

Unlike isolated tools that show code structure alone, this extension brings the graph directly to you—annotating your active files, displaying pre-change blast radius reviews, and serving as a high-fidelity local memory cache that any active coding assistant (Cursor, Copilot, Claude Code, Augment, and local models) can query.

---

## 🚀 Key Features

*   **Multi-Repository Interface Mapping**: Automatically matches OpenAPI/Swagger paths and Protobuf/gRPC services across isolated codebases. If Repo A calls an endpoint exposed in Repo B, the graph bridges them.
*   **Inline Editor Annotations (Gutter & Hover)**: View last commit type, inbound callers, active build issues, and linked Confluence sections right inside your code editor without context switching.
*   **Impact Preview Panel**: Select a function before saving or opening a PR to instantly compute its blast radius, related documentation, Git risk signals, and LLM-synthesized change summaries.
*   **Session-Aware Sidebar**: A lightweight, real-time updated panel that tracks your active editor file, automatically displaying contextual callers, callees, active build bugs, and relevant ADRs.
*   **Bidirectional LLM Bridge**: 
    *   *Outbound Delegation*: Route code parsing and commit classification through whatever tool you already run (Cursor, GitHub Copilot, Claude Code local daemon, Augment Code, or local Ollama endpoints).
    *   *Inbound Queries*: Launches a local secure server on port `9998`, allowing CLI agents and coding terminals to pull rich contextual subgraphs to feed their prompts.
*   **Cloud Documentation Sync**: Seamlessly synchronize folders from Confluence or Notion. HTML/Rich-text is cached locally as Markdown and mapped directly to business `Feature` or `APIInterface` nodes.

---

## 📂 Repository Structure

The project is structured as a VS Code Extension monorepo designed for lightweight extension host execution and high-performance graph traversals.

```text
codebase-knowledge-graph/
├── .vscode/                 # Extension launch and run configurations
├── agents/                  # [Reused from UA] LLM Prompt templates and system instructions
│   ├── file-analyzer.md     # Ingests source code to extract semantic summaries and layers
│   ├── article-analyzer.md  # Parses documentation for entity-to-code alignment
│   └── commit-classifier.md # [New] Prompt schema for categorizing git commits
├── src/                     # Extension TypeScript Source Code
│   ├── extension.ts         # Extension entry point, command palette registry, and life-cycle hooks
│   ├── graph/               # Core Graph Engine and Local Store
│   │   ├── nodeStore.ts     # CRUD for Node records and metadata
│   │   ├── edgeStore.ts     # Directed relational edge tracking
│   │   ├── indexStore.ts    # Memory-optimized indices (by path, symbol, type)
│   │   └── changeLog.ts     # Append-only ledger supporting mutations and rollback rollplays
│   ├── ingestion/           # Data Source Ingestion Layer
│   │   ├── coordinator.ts   # Task scheduler, file watcher delegation, and fingerprint delta indexes
│   │   ├── astIngester.ts   # [Reused] Tree-sitter pipeline wrapping multi-language symbol extraction
│   │   ├── gitIngester.ts   # [New] Multi-repo Git history indexer and commit message parser
│   │   ├── contractIngester.ts # [New] OpenAPI, gRPC Proto, and Pub/Sub event contract matcher
│   │   ├── buildIngester.ts # [New] VS Code compiler task listener and error-to-node linker
│   │   ├── sessionIngester.ts # [New] Gutter focus, editor transitions, and active line tracker
│   │   └── confluenceSync.ts # [New] Local caching OAuth engine for cloud-wiki sync
│   ├── bridge/              # Bidirectional LLM and External Tool Interface
│   │   ├── llmClient.ts     # Pluggable routing interface for outbound completions
│   │   ├── queryService.ts  # Traversal and pattern-matching evaluation engine
│   │   └── restServer.ts    # Secure Port 9998 localhost endpoint for inbound queries
│   └── ui/                  # Webviews and Editor Decorations
│       ├── annotations.ts   # Gutter icons and editor hover-card providers
│       ├── sidebar.ts       # React-based active session context sidebar panel
│       └── impactPanel.ts   # Change preview and blast radius visualization container
├── package.json             # Extension manifest and contribution point definitions
├── kg.config.json.example   # Template for local workspace-level configuration
└── tsconfig.json            # TypeScript compiler configuration options
```

### Structure Deep Dive

*   **`src/graph/`**: The core of the relational database. It is memory-mapped for zero-latency lookups. The `changeLog` ensures that if you edit a file, the plugin does not rebuild the entire graph—it reverses the previous transaction log delta for that file path and applies the new AST delta in under 100ms.
*   **`src/ingestion/`**: Manages data flow. To support multi-repository architectures, the `gitIngester` and `contractIngester` operate above the single directory level. They map individual files to their parent `Repository` nodes and tie them across boundary protocols.
*   **`src/bridge/`**: Translates user questions or file anchors into graph traversals. The `restServer` listens on port `9998`, translating requests like `GET /query?anchor=src/auth.ts` into a compressed relational text block that CLI agents (like Claude Code) can read in milliseconds.

---

## 🔌 How It Works (The Relational Flow)

```text
 ┌───────────────┐   ┌────────────────┐   ┌───────────────┐   ┌───────────────┐
 │ Source Code  │   │  Git History   │   │  API & gRPC   │   │  Confluence   │
 │ (Tree-Sitter) │   │ (Commit logs)  │   │   Contracts    │   │  (Cloud Sync) │
 └───────┬───────┘   └───────┬────────┘   └───────┬───────┘   └───────┬───────┘
         │                   │                    │                   │
         ▼                   ▼                    ▼                   ▼
 ┌────────────────────────────────────────────────────────────────────────────┐
 │                        Data Ingestion Layer (src/ingestion/)               │
 └──────────────────────────────────────┬─────────────────────────────────────┘
                                        │
                                        ▼
 ┌────────────────────────────────────────────────────────────────────────────┐
 │                     Query & Traversal Service (src/bridge/)                │
 │                     - Exposes Local REST Server on Port 9998               │
 └──────────────────────────────────────┬─────────────────────────────────────┘
                                        │
                         ┌──────────────┴──────────────┐
                         ▼                             ▼
              ┌─────────────────────┐       ┌─────────────────────┐
              │  Active Editor UI   │       │  External Assistant │
              │ - Gutter & Hovers   │       │ (Cursor/Claude Code)│
              │ - Session Sidebar   │       │ - Subgraph context  │
              │ - Impact Preview    │       │   injected to chat  │
              └─────────────────────┘       └─────────────────────┘
```

---

## 🛠️ Installation & Setup

### Prerequisites

*   **VS Code** v1.85.0 or higher.
*   **Node.js** v18.0.0 or higher.
*   **Git** CLI configured in your system path.

### Development Installation (From Source)

To install and debug the extension locally:

1.  Clone the repository:
    ```bash
    git clone https://github.com/your-org/codebase-knowledge-graph.git
    cd codebase-knowledge-graph
    ```
2.  Install dependencies:
    ```bash
    npm install
    ```
3.  Open the workspace in VS Code:
    ```bash
    code .
    ```
4.  Press `F5` to open a new VS Code window in **[Extension Development Host]** mode. Open any multi-repository directory or workspace to begin testing.

---

## ⚙️ Configuration (`kg.config.json`)

To configure your graph engine, place a `kg.config.json` file in the root of your workspace (or configure them globally in VS Code's `settings.json`):

```json
{
  "codebaseKg.llm": {
    "provider": "cursor",
    "model": "claude-3-5-sonnet",
    "localEndpoint": "http://localhost:11434"
  },
  "codebaseKg.multiRepo": {
    "enabled": true,
    "scanDepth": 2,
    "directories": ["./frontend", "./backend-api", "./auth-service"]
  },
  "codebaseKg.confluence": {
    "enabled": true,
    "host": "your-org.atlassian.net",
    "spaceKeys": ["ARCH", "PROD"],
    "syncInterval": "24h"
  }
}
```

### Provider Integration Overview

*   **`cursor`**: Outbound LLM calls are routed directly to Cursor's active AI model via the Cursor VS Code Extension API.
*   **`copilot`**: Outbound LLM calls are routed to GitHub Copilot's Language Model API (`vscode.lm`).
*   **`claude-code`**: Requests are sent to the local Claude Code CLI daemon.
*   **`augment`**: Requests are processed via Augment Code's context extension engine.
*   **`local`**: Invokes local completion models via Ollama, LM Studio, etc. (uses `localEndpoint`).
*   **`none`**: Fully deterministic mode. Commit classification defaults to `unknown`, file summaries are omitted, and cross-file mapping runs strictly via tree-sitter. (Fastest, zero-token cost).

---

## 🔗 Bidirectional Assistant API

Our extension provides a bidirectional pipeline letting other terminal and chat-based assistants query our local graph to augment their memory.

### Local REST Server (Port 9998)

If running a CLI-based tool like **Claude Code**, you can dynamically request graph context to inject into your prompt using standard curl commands:

```bash
# Query the impact preview / blast-radius of modifying a file
curl http://localhost:9998/query?anchor=src/auth/token.ts&depth=2

# Fetch all code files modified by bug-fix commits in the last 14 days
curl http://localhost:9998/query/bug-hotspots
```

### VS Code Inter-Extension Exports

If you are developing or customizing another extension (e.g., Continue, custom chat panel), import our API directly:

```typescript
const codebaseKgExt = vscode.extensions.getExtension("sldc.codebase-knowledge-graph");
if (codebaseKgExt) {
  const kgAPI = codebaseKgExt.exports;
  const contextMap = await kgAPI.querySymbol("refreshToken");
  
  // Use the pre-computed relationship context to hydrate your LLM prompt
  console.log(contextMap.toMarkdownString());
}
```

---

## 🔒 Security & Privacy

*   **100% Local Processing**: Your source code, Git history, build logs, and active session paths are processed entirely on your local machine. No code is ever uploaded to external databases.
*   **Encrypted Secrets**: Confluence/Notion cloud sync credentials are encrypted and stored in your operating system's keychain via VS Code’s native `ExtensionContext.secrets` API. No plain-text passwords or API tokens are written to configuration files.
*   **Localhost-Bound REST Server**: The Query REST server (Port `9998`) strictly binds to loopback `127.0.0.1`. It rejects any inbound traffic from outside your local host, securing your graph from external network snooping.

---

## 📄 License

This project is licensed under the **MIT License** — feel free to fork, modify, and extend! See [LICENSE](LICENSE) for details.
