# 0029. Desktop-app and mobile-app sessions are restricted to the docs lane

**Status:** Accepted
**Date:** 2026-08-27

## Context

The repo is now also registered as a project in the Claude Code desktop app, so
sessions can be started from the desktop app and — via cloud sessions — from mobile.
This is wanted for continuity (resume the right stream, cleaner hand-offs) and for
running work while away from the local machine.

Two facts constrain what those sessions can safely do:

1. **The code lane depends on local-only infrastructure.** `/tech-change` and spec
   Mode B are built around the `codebase-memory-mcp` graph (impact analysis, "what
   breaks if I touch this", the `map/` join) and the `docs_sync` / `docs_bridge_refresh`
   hooks. The graph is a local single-writer SQLite database (N2, [ADR 0010](0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md));
   the cloud session environment has neither the graph nor the hooks. A code change
   made there runs blind to the very checks the constitution requires.
2. **The work naturally splits into streams that don't need to share a session** —
   frontend UI/UX, agent context management, deployment, stakeholder sync — plus the
   spec-lane decision work. All of that is docs-shaped: it ends at questions, ADRs,
   specs, or `docs/` edits.

## Decision

**Sessions started from the desktop app or a mobile/cloud session run the docs lane
only** — `/product-change` and spec Mode A (decision & task synthesis). They never
edit source under `agent_core/`, `agent_monitoring/`, `cloud_deployment/`,
`claude_plugin/`, `vscode_extension/`, or `scripts/`.

- The code lane (`/tech-change`, spec Mode B) runs in the local VS Code extension
  only, where the graph and hooks are present.
- Work is organised into four streams, each with a ledger under `docs/status/`
  (`frontend-ux.md`, `agent-context.md`, `deployment.md`, `stakeholder-sync.md`),
  plus `docs/status/backlog.md` as the queue. A session declares its stream, reads
  that ledger first, and appends to it before ending.
- Sessions run **sequentially**, not in parallel — a queue is sufficient and avoids
  contention on the shared graph DB and the shared ledgers.
- App sessions must not run `index_repository`; graph maintenance stays local.

This is an operational extension of N17 (never generate code in discovery/synthesis),
not a change to it: N17 already blocks code in Mode A, and this says the apps also
don't do the Code lane.

## Rejected alternatives

- **Allow code-lane work from the apps when the change "looks small".** The
  distinction the constitution draws is about whether the impact checks ran, not the
  diff size; a small diff through an untracked seam is exactly the failure `map/` and
  the graph exist to catch.
- **Replicate the graph and hooks into the cloud session environment.** Real cost for
  a capability (async code generation) the project does not currently want — code
  changes here are deliberately human-paced and locally verified.
- **Parallel app sessions across streams.** The shared single-writer graph DB and the
  shared `docs/status/` ledgers make concurrent writers a merge-conflict source for
  no throughput gain at this project's size; a sequential queue is simpler.

## Consequences

- App/mobile sessions are useful for planning, decisions, spec synthesis, UX copy,
  deployment runbooks, and stakeholder-facing summaries — and produce branches the
  local side reviews and merges.
- The next session's context is carried by the stream ledger + `backlog.md` +
  `CLAUDE.md`, not by the app's session history (which is an index to those, not a
  substitute).
- A cloud session's hand-off must state that the graph and hooks were absent, so the
  local session knows to re-run impact checks on anything code-adjacent.
- `CLAUDE.md` §10 carries the operative rules; this ADR carries the why.
