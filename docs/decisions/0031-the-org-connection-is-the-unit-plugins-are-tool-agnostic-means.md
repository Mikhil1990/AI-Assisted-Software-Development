# 0031. The organization connection is the unit; plugins are tool-agnostic means, not the product

**Status:** Accepted — **Reversed in part by [ADR 0252](0252-design-ends-with-an-evidence-page-claude-code-checks-it-against-the-code-in-a-local-mode-a-and-reports-back-one-way.md) (2026-10-18 owner ruling):** Claude Code is the only supported coding tool; the "no capability reachable only through one vendor's plugin" rule no longer holds. The org connection as the unit stands.
**Date:** 2026-08-27
**Builds on:** [0030](0030-hosted-web-app-is-the-product-plugin-is-a-support-surface.md).
**Narrows:** [0011](0011-multi-tool-plugin-distribution-mcp-scoped-to-agents.md) — plugin *reach* is
reaffirmed; plugin-as-identity is rejected.

## Context

[ADR 0030](0030-hosted-web-app-is-the-product-plugin-is-a-support-surface.md) made the hosted web app
the product and the local plugin its runtime, but left packaging open: it recorded "an organization team
plugin bundled with a Claude team licence" as a *candidate shape* under
[open question #1](../vision/open-questions.md).

Two things about that candidate needed separating, because they were being read as one idea:

1. **The organization connection** — a customer's org exists in the hosted platform, and their local
   execution surfaces belong to that org.
2. **A bundled Claude team licence** — a commercial convenience that might ride along with (1).

Conflating them would attach the product to one vendor's coding tool. That contradicts the platform's
own thesis: [vision/product-vision.md §2](../vision/product-vision.md) says coding tools "plug in
**underneath** as executors — they are inputs to the platform, not the product," and §8 says the platform
is explicitly *not* a coding tool. [ADR 0011](0011-multi-tool-plugin-distribution-mcp-scoped-to-agents.md)
already chose multi-tool plugin distribution (Claude Code, Cursor, Codex, and similarly popular tools)
over a single-client bet, for the same reason.

## Decision

**The organization connection is the unit of the product, and it is the only thing that has to be won.**

- **An org team plugin is the packaging.** Local execution surfaces are provisioned to an
  **organization**, as part of that org's connection to the platform — not sold, licensed, or adopted as
  a standalone developer tool. This settles the packaging half of ADR 0030's *Deliberately not decided*
  item 2: the org team plugin **is decided**.
- **Coding tools are means, not the solution, and the product attaches to none of them.** Which editor
  or agent client a developer uses is their choice and is expected to change. The platform must be able
  to reach a customer through whichever tool they already use; being unable to serve an org because they
  standardised on a different client is a product failure, not a customer problem. Concretely: no
  capability may be reachable *only* through one vendor's plugin, and nothing in `agent_core` may assume
  a particular client is the caller (already binding via
  [ADR 0005](0005-llmclient-protocol-as-model-agnostic-seam.md) and
  [ADR 0008](0008-local-first-distribution-via-claude-code-plugin.md)).
- **A bundled Claude licence is additional, never the mechanism.** Including an individual Claude licence
  with an org's subscription is a commercial convenience that may or may not be offered. It is **not**
  how access is granted, not how identity works, and not a dependency. If it never happens, nothing about
  this decision changes.

## Rejected alternatives

- **Bundle the Claude team licence as the packaging mechanism** — i.e. "you buy the platform, you get
  Claude, that's the offer." Rejected: it makes one vendor's licence terms a dependency of our product's
  commercial model, and re-attaches the platform to a single coding tool that the thesis explicitly
  treats as a swappable executor.
- **Keep the plugin as an individually-adopted developer tool with an optional org upgrade.** Rejected:
  it makes the individual the unit of adoption when the product's value — personas, shared approval
  state, a decision graph — only exists at org scope. A single developer with a plugin cannot use the
  thing the platform is.
- **Claude Code only, for now, and generalise later.** Rejected on the same grounds ADR 0011 rejected
  the single-MCP-surface bet: enterprises do not standardise on one client, and retrofitting
  tool-agnosticism after building against one client's assumptions is the expensive order.

## Consequences

- [Open question #1](../vision/open-questions.md) (monetisation) narrows again: the unit of sale is an
  **org connection to the hosted platform**, with local execution provisioned to that org. Price,
  tiering, and whether a licence is bundled remain open; *what is being sold* no longer is.
- **Plugin parity becomes a real requirement, not an aspiration.** [ADR 0011](0011-multi-tool-plugin-distribution-mcp-scoped-to-agents.md)'s
  multi-tool distribution stops being "eventually" and becomes the shape the org offering assumes. Today
  only the Claude Code plugin exists ([status/plugin-packaging.md](../status/plugin-packaging.md)) and it
  is unpublished — that is now a gap against a decision, not just an unbuilt item.
- The VS Code extension ([phase-d/07](../constitution/specs/phase-d/07-vscode-surface-parity/spec-plan.md))
  is re-read in this light: it is not "the IDE surface," it is *one* client surface, and its session model
  is the template for others.
- Does not decide pricing, tiers, seat counts, or whether a licence is bundled.
- Does not change [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md): execution stays
  local and the hosted app still never holds a durable clone of customer code.
