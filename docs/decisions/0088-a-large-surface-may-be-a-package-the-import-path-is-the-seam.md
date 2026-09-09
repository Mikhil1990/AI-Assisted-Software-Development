# 0088. A large surface may be split into a package or folder; the import path, not the file, is the seam

**Status:** Accepted (applied to `cloud_credentials`, `ConnectCloud` and `Settings` on 2026-09-04)
**Date:** 2026-09-04
**Unit:** — (maintenance; no unit) · stream `deployment`
**Bound by:** [ADR 0010](0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md) — the graph is
regenerated from the tree, so a layout change is a graph change and must be re-indexed and re-projected.

## Context

Three first-party source files had grown past the point where anyone could hold them in their head:

| File | Lines | What was in it |
|---|---|---|
| `agent_core/cloud_credentials.py` | 2,416 | AWS + GCP + Azure templates, adapters, validators, failure tables |
| `agent_monitoring/frontend/src/components/ConnectCloud.tsx` | 1,932 | 21 inner components |
| `agent_monitoring/frontend/src/pages/Settings.tsx` | 1,252 | 10 unrelated panels |

Splitting them is layout, not design — but it is not free, and the repo has two standing rules that
pull against it. `A5` says extend an existing module before creating a file, and the guardrails name
"splitting files aggressively" as high-risk. Both exist to stop a small feature spraying itself
across six files. Neither was written about a 5,000-line surface, and reading them as a prohibition
on ever splitting one is how a file gets to 5,000 lines.

The real question a split raises is **what the seam is**. If the seam is the file, then turning a
file into a package breaks every caller, every doc row, every test that patches a module attribute,
and every `map/` entry. If the seam is the *import path*, a split is invisible to all of them.

## Decision

**A surface may be reorganised from one file into a package (Python) or a folder with an `index.tsx`
(SPA), provided the module specifier callers already use resolves to the same thing afterwards.**
Concretely:

1. **The public import path does not change.** `agent_core.cloud_credentials` stays importable and
   its `__init__.py` re-exports the entire previous surface — including private names that tests
   reach for (`_ADAPTERS`, `_AZURE_PROBES`). `components/ConnectCloud` and `pages/Settings` stay
   valid specifiers because the folder carries an `index.tsx`.
2. **The console entry point does not change.** `agent-cli = "agent_core.cli:main"` and
   `create_app` remain what they were; a package split may not move either.
3. **A split invents nothing.** No new framework, no new service, no new abstraction over the
   modules it produces (`N9`). If a split would only work by introducing a shared shape that a
   decision elsewhere rejects, the split stops at that boundary — which is why
   `CloudGrantCard.tsx` stays 670 lines: playbook §4 and
   [ADR 0082](0082-the-connect-flow-is-a-durable-delegable-server-side-record.md) §6 keep the three
   clouds as three flows, not one parameterised column.
4. **A split is not a licence to edit.** It moves lines; it does not rewrite them. Anything that
   changes behaviour is a separate change under `/tech-change`.
5. **`map/` moves with the files** (`§3.1`) — a path in the implementation graph that no longer
   exists is worse than no path at all, because it is trusted.

### What this does *not* license

This is not a general instruction to split files. `A5` still governs everything below the pain line,
and two surfaces are explicitly excluded:

- **`db_sqlite.py` / `db_postgres.py` (2,980 / 2,962 lines)** stay as they are. `S5` requires every
  store function to exist in both with the same signature; splitting one without the other is a
  runtime failure on one backend only, which the test suite would not necessarily catch. They may be
  split only **as a pair, along identical entity boundaries, in one change**.
- **`scripts/spec_status_rollup.py`** stays one stdlib-only file — `map/02` forbids it importing the
  rest of the repo, and it runs as a Stop hook.

## Consequences

- Three surfaces became 7, 10 and 11 modules. The largest first-party files are now
  `agent_monitoring/api.py` (5,736) and `agent_core/cli.py` (5,028), both untouched here.
- **Tests that patch a module attribute must name the module that owns the function.**
  `monkeypatch.setattr(pkg, "helper", …)` stops working once `helper` moves into `pkg.sub`, because
  the caller resolves the name in `pkg.sub`'s namespace — a re-export on `__init__` is not the name
  it looks up. One test needed this (`_azure_arm_get`). **This is the main cost of splitting
  `cli.py`, where 31 such patches across 12 test files exist**, and it is why that split is not
  bundled here.
- **Tests that read source by file path must widen to the directory.** Two did:
  `test_cloud_query_readonly.py` (the [ADR 0061](0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md)
  §5 read-only grep) and `test_connect_cloud_panel.py`. Both now glob, so a module added to either
  surface later is covered without anyone remembering to add a row — a small strengthening.
  Where such a test slices *between* two symbols, the slice is only meaningful inside the one module
  declaring both ends; concatenation order across a folder is arbitrary.
- The SPA's lazy chunks are still emitted at unchanged sizes, but two are now named `index-<hash>.js`
  rather than after the surface, because Vite names a chunk after its entry module's filename. This
  is cosmetic and affects only the readability of `dist/`.
- The codebase-memory graph must be re-indexed and `codebase-map.json` re-projected (`S8`), since
  every moved symbol's `file_path` changed.
