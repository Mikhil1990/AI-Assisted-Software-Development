> Part of [roadmap/implementation-plan.md](implementation-plan.md) — split out 2026-08-22 so an agent can read one section instead of the whole ledger.

# Phase 3: "Production Diagnostics & Remediation" SKUs (Cases 3, 8 & 9)

> **Sequenced behind [Phase D](phase-d-product-surfaces.md) as of 2026-08-23**
> ([ADR 0014](../../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md)). The SRE inbox this phase assumes is a *view inside* Phase D's Inbox location, not a screen of its own.
> Phase D builds the shell, the identity model and the inbox once, so this phase adds a view
> rather than a product. Do not spec a standalone surface here.

**Goal:** Connect live runtime and error observations directly to automated code fixes.

### Case 8: Prod UX Error Digest (Observability Watcher)
*   **Workflow:** Watch observability logs (Sentry/Datadog) -> Generate a weekly frontend error trend digest.
*   **Colleague Focus:** Build the Frontend Runtime Agent to parse API error trends and trace them back to specific routes.
*   **User Focus:** Schedule the ingestion script and format the error digest report for the operator inbox.

### Case 3: Post-Incident RCA (SRE Root Cause Analysis)
*   **Workflow:** Incident alert triggers -> Incident Learning Agent matches the incident timeline against recent deployments and git history -> Produces a root-cause report + recommended constitution policy guardrail.
*   **Colleague Focus:** Connect incident logs to code diffs. Produce the RCA reasoning prompt.
*   **User Focus:** Integration with incident alert systems (e.g., PagerDuty) and design the policy update approval flow.

### Case 9: "Fix It For Me" (Automatic Patch Proposals)
*   **Workflow:** An approved RCA or error finding is selected -> Code Correction Agent generates a patch branch -> Opens a fix PR.
*   **Colleague Focus:** Build the Code Correction Agent to execute narrow, targeted file edits that solve specific error outputs.
*   **User Focus:** Ensure these fixes follow the "Constitutional Implementation Mode" to prevent any code drift or architectural bloat.

