# Knowledge Architecture — where the answer lives

The **retrieval half** of the Product Constitution. Before searching, route. The rule of this
repo is: **graph first, doc slab second, whole-file read last.**

---

## 1. Three indexes, three jobs

| Index | Built by | Answers |
|---|---|---|
| `codebase-memory-mcp` graph (~2.8k nodes / 7.7k edges) | MCP `index_repository` tool **only** | What exists, who calls what, where a symbol is defined — code *and* the 129 `.md` files as `Section` nodes |
| `codebase-map.json` (repo root) | `agent_core/context/codebase_map_project.py`, projecting the graph (`scripts/codebase_memory_to_codebase_map.py` is a thin CLI shim over it — ADR 0056 §5) | The input every **deterministic** score reads (`agent_core/context/codebase_map.py`) |
| `.agent-docs-bridge.db` | `agent_core/context/docs_bridge.py`, refreshed by `scripts/hooks/docs_bridge_refresh.py` on Stop | Which doc sections govern a given source file |
| [map/](map/README.md) | Hand-curated, dated | The **judgment** the raw graph can't hold: which edges are seams, which files form a feature, what a flow means |

`auto_index` is **false** and stays false — several MCP servers share one SQLite DB that
tolerates a single writer. Never re-index from the CLI while a session is open ([ADR 0010](../../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md)).

---

## 2. Code lookup order

```
search_graph(query=..., limit=15)          # always pass limit; default 200 costs ~1.6k tokens
get_code_snippet(qualified_name)           # exact symbol source, cheaper than the file
trace_path(function_name, mode=calls|data_flow)
search_code(pattern, mode="compact", limit=10)
get_architecture(aspects=["overview"])     # skip file_tree
```

`Read` a whole module only when you are about to edit it (and you must Read before editing).

---

## 3. Doc lookup order

`Section` nodes carry the heading and its line number, not the body — that is what makes them
cheap. Route, then slice:

```
search_graph(label="Section", name_pattern=".*[Aa]pproval.*", limit=10)
query_graph("MATCH (s:Section) WHERE s.file_path = 'docs/status/backend-ui.md'
             RETURN s.name, s.start_line ORDER BY s.start_line")
sed -n '<start>,<next-start>p' docs/status/backend-ui.md
```

---

## 4. Domain → document

| Question | Document |
|---|---|
| Why this scope / what's being built now | [docs/status/direction-wedge.md](../../status/direction-wedge.md) |
| Which integrations exist or are missing | [docs/status/connectors.md](../../status/connectors.md) |
| What the backend/UI ships | [docs/status/backend-ui.md](../../status/backend-ui.md) |
| Plugin layout / test / publish flow | [docs/status/plugin-packaging.md](../../status/plugin-packaging.md) |
| What's still open | [docs/status/not-built.md](../../status/not-built.md) |
| Roadmap for one phase | `docs/roadmap/phase-*.md` (index: [implementation-plan.md](../../roadmap/implementation-plan.md)) |
| How the system works (arc42, 12 sections) | [docs/architecture/](../../architecture/01-introduction-and-goals.md) |
| What one agent does | [docs/architecture/blocks/](../../architecture/blocks/README.md) |
| Why a design is the way it is | [docs/decisions/](../../decisions/) — ADRs 0001–0013 |
| Who approves what | [docs/product/hitl-decision-model.md](../../product/hitl-decision-model.md) |
| What each persona sees | [docs/product/dashboard-spec.md](../../product/dashboard-spec.md) |
| An approval as a data structure | [docs/product/approval-model.md](../../product/approval-model.md) |
| The long-term thesis | [docs/vision/](../../vision/objective.md) |
| The questioning/spec framework itself | [docs/constitution/](../00-orchestrator.md) |
| Phase 0/1 specs and task files | [docs/constitution/specs/](../specs/README.md) |

`docs/README.md` is the full map. Prefer one sub-page over a whole ledger.

---

## 5. Docs layering law

Documents live in a folder named for volatility and audience ([ADR 0004](../../decisions/0004-docs-layered-by-volatility-and-audience.md)):

- `architecture/` — how it works; narrative-stable; never inlines build status, it links to `status/`.
- `product/` — who decides what; rarely changes.
- `decisions/` — why; **append-only**.
- `status/` — what's true today; **dated ledgers**, append an entry, never rewrite history, never
  re-argue a decision (link to `decisions/`).
- `roadmap/` — what's next, per phase.
- `vision/` — where this ends up; never written as though built. When it disagrees with
  `architecture/`, **`architecture/` wins**.
- `constitution/` — how to ask, decide and specify (this folder).

Status legend used everywhere: ✅ implemented & runnable · ⚠️ code-complete, needs a live env ·
⬜ not started.

---

## 6. External knowledge

`agent-cli sync-docs` pulls Confluence/Notion pages into local markdown
(`agent_core/integrations/{confluence,notion}.py` + `html_markdown.py`); Product Understanding
lists them as synced docs. Slack (`integrations/slack.py`) is a notification sink, not a source.
Ticketing (Jira/ADO/Linear) and live incident feeds (PagerDuty/Sentry) are **not built** — do not
write code that assumes them.
