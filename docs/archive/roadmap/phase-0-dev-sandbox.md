> Part of [roadmap/implementation-plan.md](implementation-plan.md) — split out 2026-08-22 so an agent can read one section instead of the whole ledger.

# Phase 0: Bootstrapping the Dev Sandbox & Product Understanding
**Goal:** Establish PR Review (offline from PR link) and Deployment (onboard from repo URL) entry points, plus Product Understanding as context supplier.
*(Refer to [`phase-0-bootstrapping.md`](phase-0-bootstrapping-flows.md) for exact flows.)*

*   **Dev sandbox:** `python scripts/bootstrap_repo.py <repo-url>` — invoked directly by a developer; forks, builds the map, drafts the constitution, writes a CI workflow, creates a victim branch. The `agent-cli deploy` subcommand that used to wrap this was **removed** ([ADR 0056](../../decisions/0056-onboarding-is-job-a-only-the-deploy-demo-scaffolding-is-retired.md)); this script is an internal dev-sandbox tool only — not an onboarding path, not packaged. Connected-org onboarding is `agent-cli onboard-repo`.
*   **PR Review Agent:** `agent-cli review --pr-url` — offline PR review with merge recommendation (PU + CIA pipeline).
*   **CI mode:** `agent-cli impact` or GitHub Action — runs on checked-out repo in customer CI.

