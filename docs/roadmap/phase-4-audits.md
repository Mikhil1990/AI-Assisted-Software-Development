> Part of [roadmap/implementation-plan.md](implementation-plan.md) — split out 2026-08-22 so an agent can read one section instead of the whole ledger.

# Phase 4: "Operational & Compliance Audits" SKUs (Cases 6 & 7)
**Goal:** Run scheduled, high-level checks against infrastructure and code quality guidelines to detect architectural drift.

### Case 6: Compliance & Architecture Audit (Weekly Health Check)
*   **Workflow:** Weekly cron job runs -> Backend Architecture Agent scans the entire codebase against the Product Constitution -> Generates a compliance report.
*   **Colleague Focus:** Build the Architecture Audit prompts. Ensure it detects violations of your repository's technology decision boundaries.
*   **User Focus:** Design the scheduler trigger and output the clean violation scorecard to the Human Platform Inbox.

### Case 7: Infra & Messaging Digest (Platform Health)
*   **Workflow:** Daily scan -> Infrastructure Agent inspects IaC templates and cloud resources (queues, event hubs, drift) -> Generates an operational health digest.
*   **Colleague Focus:** Build the cloud-agnostic Infrastructure Agent prompts.
*   **User Focus:** Wrap these scripts into lightweight Azure Functions triggered via cron/timer bindings, verifying multi-trigger support.

