# Spec Plan: Relevance-Filtered Doc Context

**Phase:** C — Docs↔Code Bridge
**Status:** ✅ Built 2026-08-16
**Depends on:** [01-docs-bridge-index](../01-docs-bridge-index/spec-plan.md), Phase 1 Spec 01 (Product Understanding)

---

## Problem

When Confluence/Notion sync shipped, `ProductUnderstandingContext.synced_docs` listed *every*
synced page — title, source, URL — unfiltered by relevance to the diff, because freeform pages
aren't graph-traceable the way code is. That gap was called out when the field was first
built, and the bridge index is what closes it.

This is the consumer half of Phase C: the index is only worth building if something reads it.

---

## Planned Scope

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | Filter `synced_docs` to docs the bridge links to the diff's files | ✅ Built | `docs_bridge.docs_relevant_to_files()` consumed by `_load_synced_docs()` |
| 2 | **Fall back to unfiltered** when no index exists for the repo | ✅ Built | Rather than silently hiding everything — no hard dependency on having run `index-docs` first |
| 3 | Cover modified **and** related files, not just modified | ✅ Built | Uses the PU-derived set |
| 4 | Verified end to end | ✅ Built | A doc mentioning a modified file is returned; an unrelated doc is filtered out; an un-indexed repo falls back as designed |
| 5 | Extend to ADRs and product rules as first-class context | 🟡 Partial | The index covers `constitution/`, `incidents/` and `docs/`; the PU consumer path is `synced_docs`-shaped |
| 6 | Reverse direction — from a doc section to its implementing code | ❌ Not built | The table supports the query; nothing asks it |

---

## Functional Behavior

```
Product Understanding assembles context
  → bridge index exists for this repo?
       yes → synced_docs = docs linked to modified ∪ related files
       no  → synced_docs = every synced doc   ← original behavior, preserved
```

The fallback is the design decision worth keeping: a filter that fails closed would make the
agent *less* informed on any repo that hadn't run `index-docs`, turning an optimization into a
regression.

---

## Contracts

Filtering is best-effort enrichment. Nothing downstream may require the index to exist —
Product Understanding must produce valid context either way.

---

## Risks & Open Questions

- A stale index filters against yesterday's doc set, and the fallback doesn't trigger because
  an index technically exists — this is the failure mode the fallback does *not* cover.
- Precision inherits the bridge's substring matching.
- The reverse query (doc → code) is the one this repo's own `/tech-change` workflow would
  most benefit from, and nothing uses it yet.

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Simplicity** | A filter over an existing field; no new context type |
| **Execution Enforcement** | Degrades to the previous behavior rather than to empty |

---

## Success Criteria

- [x] A relevant doc is returned; an irrelevant one is not
- [x] An un-indexed repo behaves exactly as it did before Phase C
- [ ] A stale index is detected rather than trusted

---

## Review Notes

Verify the fallback still exists and still means *unfiltered*, not *empty*. A well-meaning
change to "return nothing when the index is missing" would be a silent context regression
that no test would catch.
