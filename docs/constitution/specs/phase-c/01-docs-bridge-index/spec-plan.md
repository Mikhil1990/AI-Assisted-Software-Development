# Spec Plan: Docs↔Code Bridge Index

**Phase:** C — Docs↔Code Bridge
**Status:** ✅ Built 2026-08-16
**Depends on:** `codebase-map.json` (Phase 0 Spec 02), Incident Learning's postmortem parsing
**Blocks:** [02-relevance-filtered-context](../02-relevance-filtered-context/spec-plan.md), [03-docs-sync-hooks](../03-docs-sync-hooks/spec-plan.md)

---

## Problem

Go from "this file" to "the docs that explain why it's shaped this way" — ADRs, product
rules, postmortems, and the Confluence/Notion pages `agent-cli sync-docs` pulls into
`constitution/docs/`.

**The scoping correction is the important part of this spec's history.** An earlier version
assumed `codebase-memory-mcp` was closed-source and proposed building a whole second docs
graph. Checking the actual repo showed it already parses Markdown into the graph: headings
are `Section` nodes with `qualified_name`/`file_path`/`start_line`/`end_line`, linked to their
`File` node, with BM25 and semantic search already covering them.

What was actually missing was much smaller: `Section` nodes are graph **islands** — in-degree
and out-degree 0 for every one sampled. There was no edge type for "this doc section mentions
this file." A postmortem's `files:` frontmatter, a product rule scoped to specific files, a
synced page discussing a module by name — all invisible to the graph, even though the path
information already existed in our own frontmatter parsers.

---

## Planned Scope

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | Parse Markdown into heading-delimited sections | ✅ Built | `agent_core/context/docs_bridge.py::parse_sections()` — **deviation:** the original plan assumed `agent-cli index-docs` could call `search_graph(label="Section")` to enumerate sections for free. That tool is only reachable from inside a Claude Code conversation over MCP — not a Python library a standalone CLI can import — so the small piece actually needed (a regex over `#`–`######`) is reimplemented directly. A few lines either way |
| 2 | Resolve file mentions per section | ✅ Built | `resolve_file_mentions()` — explicit `files:` frontmatter wins when present; otherwise substring-match the section body against `codebase-map.json`'s known files, by full path or basename |
| 3 | Small separate SQLite table, not a second graph | ✅ Built | `doc_sections` / `doc_section_files` at `<repo>/.agent-docs-bridge.db`, keyed on `(doc_section_qualified_name, code_file_path)` — sibling to `db_sqlite.py`'s no-migration-framework pattern |
| 4 | `agent-cli index-docs --repo-path <path>` | ✅ Built | Walks `constitution/`, `incidents/`, `docs/` for `*.md` |
| 5 | Idempotent — replace per doc, don't accumulate stale rows | ✅ Built | |
| 6 | **Not** built on `manage_adr` | ✅ (correctly rejected) | It is a single per-project ADR document with a sections query mode — not a multi-document store, so it cannot hold many postmortems/rule files/synced pages as distinct entries |

---

## Functional Behavior

```
agent-cli index-docs
  → walk constitution/, incidents/, docs/ for *.md
  → parse_sections()        → heading-delimited sections
  → resolve_file_mentions() → frontmatter files:, else substring vs. codebase-map.json
  → rewrite bridge rows for each doc (idempotent)
```

---

## Contracts

The bridge is keyed on `(doc_section_qualified_name, code_file_path)` — a plain join table,
deliberately not a graph. It is a **projection**, rebuildable from the docs at any time, which
is why losing it is never a data-loss event.

---

## Risks & Open Questions

- Substring matching produces false positives on common basenames (`utils.py`, `api.py`).
- The index goes stale silently — nothing detects that a doc changed since it was built.
- Section granularity is per-heading, so a long section resolves to a wide file set.

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Simplicity** | A join table on top of an existing capability — not a second graph system |
| **Anti-bloat** | Scope shrank by an order of magnitude once the assumption was actually checked |

---

## Success Criteria

- [x] A postmortem with `files:` frontmatter links to exactly those files
- [x] A section mentioning a file by basename links to it
- [x] Re-running replaces rather than accumulates rows
- [ ] Staleness is detectable

---

## Review Notes

The correction in this spec's history is the reusable lesson: verify a dependency's actual
capabilities before designing around an assumed limitation. When reviewing, check that
`resolve_file_mentions()` still gives explicit frontmatter precedence over substring
matching — inverting that would flood the index with weak matches.
