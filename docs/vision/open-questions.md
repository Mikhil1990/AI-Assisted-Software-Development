Split out of [objective.md](objective.md) on 2026-08-22 to keep that document to the
platform's actual shape — these are unresolved judgment calls and debate, not the objective
itself. Not tracked gaps (those live in
[status/current-implementation.md](../status/current-implementation.md) and
[roadmap/implementation-plan.md](../roadmap/implementation-plan.md)) — these are the
open questions that bear on the platform's framing, kept here because they would change
direction if answered differently, not a general risk list.

---

### Monetization × enterprise SDLC adoption, with a focus on MCP

1. **No pricing/monetization model is written down anywhere in this document**, despite
   this section's own header naming monetization as the goal. Is the paid product the
   hosted Model B / Phase B backend (multi-tenant SaaS), a licensed/enterprise tier of an
   MCP server, support-and-integration services on top of an open core, or something else?
   This determines which layer (SDK core vs. hosted backend vs. MCP packaging) is worth
   building next — right now nothing in the plan is sequenced *because* it earns money,
   only because it unblocks the next feature.
   **Working precedent found 2026-08-12:** [GrapeRoot](https://github.com/kunal12203/GrapeRoot)
   (1,016 stars, ~6 months old) runs exactly one version of this split today — an Apache-2.0
   CLI launcher (open) wrapping a proprietary graph-engine package sold via PyPI, installed
   across 12 different AI coding tools with one command. Not a hypothetical shape to weigh;
   a real, currently-operating comparable for "open launcher, closed/paid engine."
   **Two more concrete pricing comparables, also found 2026-08-12:** Macroscope's usage-based
   pricing is fully itemized, not just "usage-based" in the abstract — $0.01/Agent-credit
   (1,000 free/month/workspace), $0.05/KB for code review (min $0.50/review), $0.05/commit
   for status updates, with default spend caps ($10/review, $50/PR) and $100 free credit to
   start; no per-seat fee at all. Spiderbrain instead gates a free core tool behind a paid
   "Pro" tier for team-shared "Blueprints" (shared graph/context config) and hosted memory
   encryption — monetizing *team collaboration and security posture* on top of an otherwise-
   free single-user tool, a third distinct shape from GrapeRoot's proprietary-engine split.
   **Parked 2026-08-22:** still no decision — deliberately left open, not a prerequisite for the
   wedge. Revisit once there are real users to price for.
2. **The wedge distributes as a Claude Code plugin only.** `codebase-memory-mcp` — the
   tool this platform already depends on for code-graph queries — proves that a single
   MCP server reaches 43 different agent client surfaces (Cursor, Windsurf, Copilot, etc.)
   with one build, not just one editor's plugin ecosystem. Enterprises standardizing SDLC
   agents don't standardize on one client. Should Change Impact Analysis / Incident
   Learning / Code Correction (read-only query and propose-only actions, not the
   apply/test/push step) also ship as MCP tools, not just Claude Code skills — and does
   that supersede the plugin distribution or sit alongside it?
3. **If MCP becomes the distribution surface, does the differentiation still read as
   differentiated at the point of discovery?** [objective.md](objective.md)'s own "Strategic
   differentiators" section names the incident-learning/governance loop as the
   moat, not generic code intelligence — but an MCP marketplace listing competes on tool
   names and one-line descriptions, the same shelf `codebase-memory-mcp` already occupies
   for code graphs. Losing on discoverability against a well-funded, single-purpose,
   already-trusted competitor is a real risk this document doesn't currently address.
   **Resolved 2026-08-22, see [ADR 0011](../decisions/0011-multi-tool-plugin-distribution-mcp-scoped-to-agents.md):**
   questions #2 and #3 no longer apply to the primary distribution path. Distribution is plugins for
   popular coding tools (Claude Code, Cursor, Codex, and similarly popular tools), not a single MCP
   server reaching every client — MCP is scoped to individual agents shipping as MCP tools, not the
   ecosystem-wide surface. The discoverability risk in #3 still applies, narrower, to whichever
   individual agents get an MCP wrapper — that set is not yet decided.
4. **Enterprises installing an MCP server broadly expect the trust/security packaging
   `codebase-memory-mcp` itself demonstrates** — signed and checksummed releases, SLSA 3,
   OpenSSF Scorecard, every release artifact scanned and published with a 0/N-malicious
   VirusTotal result. Nothing in this platform's delivery layer addresses supply-chain
   trust signals today. Is that a blocker to monetizing an MCP-distributed path directly,
   or something a hosted SaaS wrapper (Model B) can absorb instead — i.e. sell the hosted
   version to enterprises and let the local/MCP path stay lower-trust-bar, open-source-only?
   **Resolved 2026-08-22:** the hosted SaaS (Model B) absorbs trust/security packaging. The
   local/plugin-distributed path stays lower-trust-bar, open-source-only — not a blocker to plugin
   distribution. Consistent with question #1's monetization split remaining otherwise undecided.

### Comparable-tool patterns worth weighing (found 2026-08-12, via GrapeRoot)

5. **Push vs. pull context delivery.** `codebase-memory-mcp` and this platform's own
   agents are both "pull": an agent calls a tool on demand and explores. GrapeRoot is
   "push": it ranks and pre-loads the relevant files into the prompt *before* the model
   sees the question, using a graph plus a per-session memory of what's been read/edited/
   queried — no exploration turns spent. `ProductUnderstandingAgent` already does a
   one-shot version of this (scopes context to modified files before the Change Impact
   LLM call), but doesn't persist or compound across turns/runs the way GrapeRoot's does.
   Worth asking directly: does our per-PR/per-diff analysis shape even benefit from a
   compounding session cache the way an interactive IDE assistant does, or is push-style
   pre-loading solving a problem (many-turn interactive sessions) we don't have?
   **Parked 2026-08-22:** deliberately not resolved now. Current behavior is confirmed as the
   intended near-term shape — per-PR/per-diff analysis based on that PR's diff, not a compounding
   cross-session cache. Kept here as a problem to revisit later, not abandoned.
6. **No mechanism updates the Product Constitution from agent activity.** [objective.md](objective.md)'s
   own Product Understanding Agent responsibilities already name "update knowledge
   from PRs, incidents, and feature releases" as a goal, but nothing implements it —
   `constitution/product/product-rules.md` today is a static file a human edits by hand.
   GrapeRoot's `context-store.json` (persistent decisions/tasks/facts that evolve per
   project across sessions, separate from its code graph) is a concrete, working pattern
   for closing this gap, not just aspirational prose. Cost/implementation sizing of this
   is deliberately not assessed here yet — noted as a pattern to weigh, not a build decision.

### From the 2026-08-12 session (docs graph, connectors, native rewrite)

7. **Is the Docs↔Code Bridge Index (Phase C) worth building now**, or should it wait for a
   concrete failure case — an agent giving a wrong or incomplete answer specifically
   because it couldn't see a doc-to-code link — before spending the (now understood to be
   small) effort to build it?
   **Moot — built 2026-08-16:** this question was overtaken by events; see
   [roadmap/phase-c-docs-code-bridge.md](../roadmap/phase-c-docs-code-bridge.md). Left here, marked
   resolved, rather than deleted, so the original judgment call stays visible.
8. **The wedge still has no defined "proven itself" threshold.** Every long-term-phase
   item in [objective.md](objective.md) and the implementation plan is gated on "once the wedge has real
   users," but nothing specifies what that means concretely — N real runs, one external
   adopter, a specific measured outcome. Left deliberately undefined as of 2026-08-12 at
   the user's choice, but it will eventually block a real go/no-go on the long-term phases
   without one.
   **Reaffirmed 2026-08-22:** stays deliberately undefined, by choice — not an oversight.
9. **Native-path monitoring parity is an accepted gap, not a decision.** The 2026-08-12
   native SDK skill rewrite means change-impact/code-correction runs invoked as Claude
   Code skills don't appear in the Phase B run history/approval inbox — only the
   subprocess-based `agent-cli impact`/`agent-cli correct` paths do. Fine while usage is
   low; worth revisiting once native invocation is the common path, not the exception.

### From the 2026-08-22 session (standalone dashboard app)

10. **Does the standalone, tool-agnostic dashboard (see [objective.md](objective.md) §0) compete
    with or subsume Phase B's single-tenant backend/UI (`agent_monitoring/`)?** Phase B was built
    to remove operator friction for *this platform's own* six agents. If the standalone app's
    connector model treats those six agents as just one more source alongside Claude Code, Cursor,
    and Copilot sessions, Phase B's UI may become the first connector's reference implementation
    rather than a separate product. Not resolved — flagged because it changes what "Phase B v2"
    means once written down.
