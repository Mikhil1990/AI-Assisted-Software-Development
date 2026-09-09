# Knowledge Architecture — where the answer lives

The **retrieval half** of the Product Constitution. Before searching, route. The rule of this
repo is: **graph first, doc slab second, whole-file read last.**

---

## 1. Three indexes, three jobs

| Index | Built by | Answers |
|---|---|---|
| `codebase-memory-mcp` graph (~12k nodes / 32k edges) | MCP `index_repository` tool **only** | What exists, who calls what, where a symbol is defined — code *and* the 129 `.md` files as `Section` nodes |
| `codebase-map.json` (repo root) | `agent_core/context/codebase_map_project.py`, projecting the graph (`scripts/codebase_memory_to_codebase_map.py` is a thin CLI shim over it — ADR 0056 §5) | The input every **deterministic** score reads (`agent_core/context/codebase_map.py`) |
| `.agent-docs-bridge.db` | `agent_core/context/docs_bridge.py`, refreshed by `scripts/hooks/docs_bridge_refresh.py` on Stop | Which doc sections govern a given source file |
| [map/](map/README.md) | Hand-curated, dated | The **judgment** the raw graph can't hold: which edges are seams, which files form a feature, what a flow means |

`auto_index` is **false** and stays false — never re-index *this repo's own project* from the
CLI while a session is open ([ADR 0010](../../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md),
guardrails N2). On cbm 0.10.x the account daemon coordinates writes, so onboarding is free to
index a *customer* repo into the ambient store as its own project (and `delete_project`s it
after) — [ADR 0111](../../decisions/0111-cbm-0-10-x-account-daemon-retires-onboarding-cache-isolation.md).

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

**Moved.** The domain→document routing table is [CLAUDE.md §6](../../../CLAUDE.md), the single
authored copy ([ADR 0066](../../decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md)).
The copy that used to sit here had gone stale — it still said "ADRs 0001–0013" when 66 existed, and
still routed "what each persona sees" to `dashboard-spec.md` without saying it was superseded. That
is exactly the drift one authored copy prevents.

`docs/README.md` maps the docs tree. **Never route to [`docs/archive/`](../../archive/README.md)** —
it holds superseded material only.

---

## 5. Docs layering law

Documents live in a folder named for volatility and audience ([ADR 0004](../../decisions/0004-docs-layered-by-volatility-and-audience.md)):

- `architecture/` — how it works; narrative-stable; never inlines build status, it links to `status/`.
- `docs/product/` — who decides what (personas, HITL gates); rarely changes. Not this folder
  (`constitution/product/` is the coding workshop).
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
