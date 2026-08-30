> Part of [roadmap/implementation-plan.md](implementation-plan.md) — split out 2026-08-22 so an agent can read one section instead of the whole ledger.

# Phase 4: "Operational & Compliance Audits" SKUs (Cases 6 & 7)

> **Sequenced behind [Phase D](phase-d-product-surfaces.md) as of 2026-08-23**
> ([ADR 0014](../../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md)). The audit digest and violation scorecard this phase assumes render as run/approval types inside Phase D's Activity and Inbox locations, not as a screen of its own.
> Phase D builds the shell, the identity model and the inbox once, so this phase adds a view
> rather than a product. Do not spec a standalone surface here.

**Goal:** Run scheduled, high-level checks against infrastructure and code quality guidelines to detect architectural drift.

### Case 6: Compliance & Architecture Audit (Weekly Health Check)
*   **Workflow:** Weekly cron job runs -> Backend Architecture Agent scans the entire codebase against the Product Constitution -> Generates a compliance report.
*   **Colleague Focus:** Build the Architecture Audit prompts. Ensure it detects violations of your repository's technology decision boundaries.
*   **User Focus:** Design the scheduler trigger and output the clean violation scorecard to the Human Platform Inbox.

### Case 7: Infra & Messaging Digest (Platform Health)
*   **Workflow:** Daily scan -> Infrastructure Agent inspects IaC templates and cloud resources (queues, event hubs, drift) -> Generates an operational health digest.
*   **Colleague Focus:** Build the cloud-agnostic Infrastructure Agent prompts.
*   **User Focus:** Wrap these scripts into lightweight Azure Functions triggered via cron/timer bindings, verifying multi-trigger support.

