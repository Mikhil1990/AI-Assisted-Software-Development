# 0215. agent-cli reuses whatever cbm an org already has, and bundles its own as the fallback

**Status:** Accepted — decided 2026-09-25 (owner ruling, ahead of the 2026-09-26 new-org test).
**Date:** 2026-09-25
**Builds on:** [ADR 0111](0111-cbm-0-10-x-account-daemon-retires-onboarding-cache-isolation.md)
(the 0.10.x account daemon refuses a second writer against a different cache dir — the reason
reuse beats spawning our own), [ADR 0010](0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md)
(cbm is the one map-generation engine).

## Context

`agent-cli` shells out to `codebase-memory-mcp` (cbm) to build `codebase-map.json`
(`agent_core/context/codebase_map_project.py`). Until now it assumed a specific cbm was on the
machine — this repo's own dev box runs 0.10.8, and `run_tool()` already tries JSON output first
and falls back to `_parse_row_table()` for the 0.10.x text-table format (behavior-detected, not
version-gated — that part predates this ADR and is kept).

A brand-new customer org's machine may have no cbm at all, an older 0.9.x install (JSON-only,
no `_parse_row_table` needed), or its own 0.10.x install with its own account daemon already
holding a cache directory. ADR 0111 established that on 0.10.x a second process against a
*different* cache dir is refused outright, not merely wasteful — so `agent-cli` starting its own
bundled cbm blind, without first trying the org's, would break on exactly the machines ADR 0111
already describes.

## Decision

1. **Behavior, never a version string.** `resolve_binary()` never branches on `cbm --version`.
   `run_tool()`'s existing JSON-then-row-table fallback already is the behavior check; this ADR
   only adds *which binary* gets called, not how its output is read.

2. **Binary resolution order**, in `codebase_map_project.resolve_binary_with_reason()`:
   a. `--binary` (explicit) or `CODEBASE_MEMORY_MCP_BIN` (env) — an operator override. Honored
      even if it turns out broken, so a bad override fails loudly at first use instead of being
      silently skipped.
   b. The org's own `codebase-memory-mcp` on `PATH`, if a cheap liveness check (`--version`,
      no daemon contact, no store I/O) succeeds. Preferred over our bundled copy so we never
      start a second account daemon against a second cache dir (ADR 0111).
   c. The copy bundled in `agent-cli`'s own venv, next to `sys.executable` — the console script
      pip installs alongside `agent-cli` when `codebase-memory-mcp` is a declared dependency.

3. **Bundle cbm as a pinned base dependency.** `pyproject.toml` declares
   `codebase-memory-mcp==0.10.8` — the same pin `Dockerfile:33` already carries for the hosted
   image — so every `agent-cli` install carries a working cbm even when the target machine has
   none. Not an extra: every install needs *a* cbm to onboard a repo at all, so there is no
   scenario where a customer wants `agent-cli` without one.

4. **`agent-cli doctor` verifies, not just locates.** It reports which cbm it picked — path,
   version, and which tier of the order above picked it — and where a `--repo-path` is given,
   runs one real `query_graph` against that repo's indexed project and confirms the result
   parses. A binary that merely exists on `PATH` but cannot answer a live query is reported as a
   failure, with one command to fix it, not silently accepted.

## Consequences

- `codebase_map_project.DEFAULT_BINARY_CANDIDATES` and the old `~/.local/bin/codebase-memory-mcp`
  hardcoded guess are removed — that guess is now subsumed by tier (c), which is guaranteed to
  exist rather than assumed.
- `resolve_binary()` keeps its old signature and return type (a path string) for every existing
  caller; `resolve_binary_with_reason()` is additive, used by `doctor` and anywhere else that
  needs to say *why* a binary was picked, not just which one.
- The org's PATH copy is reused rather than started twice — no behavior change on this dev
  machine, where `~/.local/bin/codebase-memory-mcp` (0.10.8) is what tier (b) already finds.
- `pyproject.toml` gains a base (non-extra) dependency; a fresh `uv sync` / `pip install
  agent-platform` now also installs `codebase-memory-mcp==0.10.8` unless the org's own copy on
  `PATH` is what actually gets used at runtime.
- `agent-cli onboard-repo` remains the only path from a fresh repo to `codebase-map.json` —
  retiring it is out of scope here; see the hand-off for the gap this leaves.
- `map/02-module-graph.md` and `map/05-surface-map.md`'s `doctor` row are updated to describe
  the new resolution order and the live-query check.
