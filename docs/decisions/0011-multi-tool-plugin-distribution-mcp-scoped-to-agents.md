# 0011. Distribution is multi-tool plugins; MCP is scoped to individual agents, not the ecosystem surface

**Status:** Accepted — **Reversed in part by [ADR 0252](0252-design-ends-with-an-evidence-page-claude-code-checks-it-against-the-code-in-a-local-mode-a-and-reports-back-one-way.md):** no Cursor or Codex plugins; Claude Code only. MCP-for-individual-agents part is untouched.
**Date:** 2026-08-22

## Context

[ADR 0008](0008-local-first-distribution-via-claude-code-plugin.md) picked the Claude Code plugin as
the near-term distribution surface and left "whether these agents should also ship as MCP tools"
unresolved. [vision/objective.md](../vision/objective.md) § Open Questions framed this as a binary:
plugin-only vs. an MCP server reaching every client the way `codebase-memory-mcp` reaches 43 of them
with one build — and flagged the risk that on an MCP marketplace, this platform's actual differentiator
(the incident-learning/governance loop) competes on tool names and one-line descriptions against a
well-funded, single-purpose, already-trusted competitor occupying the same shelf.

## Decision

Two distribution mechanisms, scoped differently, not one general MCP rollout:

- **Plugins, for popular coding tools** — Claude Code first, then Cursor, Codex, and similarly popular
  tools. Each tool gets its own thin plugin/wrapper; a secondary tool's plugin may ship a reduced
  feature set relative to the primary Claude Code plugin rather than requiring feature parity before
  it can ship.
- **MCP, scoped to individual agents** — specific agents may be exposed as MCP tools for
  programmatic/tool-level access. MCP is explicitly **not** the platform's ecosystem-wide distribution
  mechanism — it is not the plan for reaching every agent client surface the way `codebase-memory-mcp`
  does. This directly resolves vision Open Questions #2–#3 for the primary distribution path; the
  discoverability risk in #3 still applies narrowly to whichever individual agents get MCP wrappers,
  scoped smaller than it was when MCP was being weighed as the whole platform's surface.

Which agents get an MCP wrapper, and the exact feature-parity bar per plugin, is deliberately left
undefined — this records the direction, not a full spec.

## Consequences

- Resolves the "unresolved" MCP line in [0008](0008-local-first-distribution-via-claude-code-plugin.md)
  § Consequences.
- `claude_plugin/` stays the reference implementation; a Cursor/Codex plugin is new packaging work, not
  a new agent implementation — same seam discipline as [0005](0005-llmclient-protocol-as-model-agnostic-seam.md)
  (no agent logic may assume Claude Code specifically is the caller) already requires.
- Defers, rather than answers, which specific agents (if any) get MCP wrappers and when — that is a
  future decision, not implied by this one.
- Supply-chain trust packaging for a directly-distributed MCP server (vision Open Question #4) is
  addressed separately — see the resolution recorded in
  [vision/objective.md](../vision/objective.md) § Open Questions.

## Amendment (2026-09-08) — plugin reach narrowed by ADR 0031

[ADR 0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md) narrows this ADR's
distribution framing: the **org connection** is the unit, so no capability may be reachable only
through one vendor's plugin — the plugin(s) are tool-agnostic means. MCP stays scoped to individual
agents, exactly as decided here.
