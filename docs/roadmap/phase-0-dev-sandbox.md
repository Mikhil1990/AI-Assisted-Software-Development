> Part of [roadmap/implementation-plan.md](implementation-plan.md) — split out 2026-08-22 so an agent can read one section instead of the whole ledger.

# Phase 0: Bootstrapping the Dev Sandbox & Product Understanding
**Goal:** Establish PR Review (offline from PR link) and Deployment (onboard from repo URL) entry points, plus Product Understanding as context supplier.
*(Refer to [`phase-0-bootstrapping.md`](../vision/phase-0-bootstrapping.md) for exact flows.)*

*   **Deploy Agent:** `agent-cli deploy --repo-url` — fork, graphify map, constitution, CI workflow, victim branch.
*   **PR Review Agent:** `agent-cli review --pr-url` — offline PR review with merge recommendation (PU + CIA pipeline).
*   **CI mode:** `agent-cli impact` or GitHub Action — runs on checked-out repo in customer CI.

