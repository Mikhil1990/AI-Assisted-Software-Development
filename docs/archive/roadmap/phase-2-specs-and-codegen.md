> Part of [roadmap/implementation-plan.md](implementation-plan.md) — split out 2026-08-22 so an agent can read one section instead of the whole ledger.

# Phase 2: "AI-Powered Specs & Code Generation" SKUs (Cases 4 & 5)
**Goal:** Transition from analysis to active creation, converting business requirements into specifications and then into pull requests.

**2026-08-16: pulled forward into the wedge, and now built** (`agent_core/agents/feature_planning.py`/`feature_build.py`, `claude_plugin/skills/feature-planning|feature-build/`) — ahead of the rest of this phase's SaaS-webhook framing — see [status/current-implementation.md § six-agent closed loop](../../status/current-implementation.md#direction-claude-code-ecosystem-wedge-current-priority). The wedge version of Feature Planning/Build below is deliberately smaller than Cases 4/5 as originally scoped: plain-language input instead of a ticketing webhook, one repo instead of multi-tenant, draft PR requiring human approval instead of an "Approve and Build" UI. The original solo-build reliability risk that kept this phase deferred is addressed by that narrower scope, not by assuming the risk away — Feature Build's own diff still goes through a Change Impact self-check and only ever opens a draft PR, never merged or marked ready for review by the agent itself.

> **"Spec" here means a technical spec + task file for one ticket** — the Feature Planning Agent's
> output, consumed by Feature Build. It is *not* the broader sense used in
> [vision/product-vision.md](../../vision/product-vision.md) and
> [vision/spec-ontology.md](../../vision/spec-ontology.md), where a spec is any persona-owned decision
> document (architecture, quality, deployment, GTM) in a live arc42 set. This phase builds the narrow
> one; the broad one is not scheduled. Same word, different scope — worth checking which is meant
> before acting on either document.

### Case 4: Product Manager Spec Engine (PBI to Technical Spec)
*   **Workflow:** PM inputs a ticket description (Jira/ADO) -> Feature Planning Agent interrogates the Product Constitution -> Outputs a detailed Spec Plan and Task File.
*   **Colleague Focus:** Build the Feature Planning Agent. Standardize its questioning workflow (progressive clarification, no huge questionnaires).
*   **User Focus:** Set up the ticketing system webhooks and design the specification approval UI where the PM can click "Approve and Build."

### Case 5: Move-Fast Code Build (Plan to Draft PR)
*   **Workflow:** Approved Task File -> Feature Build Agent writes code + tests -> Submits a draft PR.
*   **Colleague Focus:** Build the Feature Build Agent to parse Task Files, modify files, write corresponding tests, and run local linter checks.
*   **User Focus:** Manage the workspace lifecycle and automatically trigger CI tests on the newly pushed draft branch.

