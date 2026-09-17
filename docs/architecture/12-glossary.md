# 12. Glossary

*arc42 section 12. Terms with a specific meaning in this system — not general software vocabulary.*

| Term | Meaning |
|---|---|
| **The wedge** | The near-term six-agent closed loop + dashboard + HITL — what this `architecture/` folder describes, as distinct from the long-term ~20-agent vision in `../vision/`. |
| **Blast radius** | The set of related files/modules a change touches, computed deterministically from the codebase dependency graph, not by the LLM. |
| **Severity score** | A 🔴/🟡/🟢 bucketed label derived from the most-connected modified file's whole-map degree — part of the blast-radius score. |
| **ContextBus** | The shared, per-run state object passed between agents; persisted as a JSON snapshot for the dashboard's per-agent timeline. |
| **Approval inbox** | The dashboard screen where a pending `ApprovalItem` (patch, PR, or future spec/scope/test/UX gate) is approved or rejected. |
| **HITL gate** | A point in a pipeline where execution pauses and creates an `ApprovalItem` instead of continuing automatically. |
| **Pre-apply HITL gate** | Specifically, the gate after patch generation but before the patch ever touches the repo (`--require-patch-approval`). |
| **Tenant operations** | The client-facing human layer — approves PR reports, specs, fix PRs, their own constitution. Maps to most of the eight personas. |
| **Platform operations** | The internal, vendor-side human layer — approves core prompts, agent templates, eval rollouts. Maps to the Platform Admin persona only. |
| **Constitution** | Lightweight markdown files (`constitution/`) holding product rules and synced docs, read by agents as ground truth. |
| **Model A / Model B / Model A′** *(retired)* | Former deployment trust models: customer-hosted CI (A), vendor-hosted serverless (B), customer-triggered/vendor-compute hybrid (A′). They began as the two PR-review setups (a GitHub Action the customer runs, or our webhook) and became the org field `deployment_model`. **Retired by [ADR 0149](../decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md):** where work runs depends on the kind of work, not a mode — see [06 Scenarios B and H](06-runtime-view.md). The field and its code are still live until unit R19 lands. Older ADRs and `../vision/objective.md` keep the terms as history. |
| **Mode A / Mode B (sessions)** | Not the deployment models above. A **Mode A** session closes a spec's open decisions and writes its task files (no code); a **Mode B** session implements a decision-complete spec. Defined in `CLAUDE.md` §2.1. |
| **`LLMClient` protocol** | The model-agnostic interface every agent depends on; `ClaudeAgentSDKClient` and `UnifiedLLMClient` both implement it. |
| **Persona** | One of the eight named human roles who make HITL decisions — see [../product/personas.md](../product/personas.md). Deliberately not a single generic "human" or "approver." |
| **Dashboard-first** | The architectural decision that the dashboard, not the PR, is the primary decision surface — [ADR 0001](../decisions/0001-dashboard-first-hitl-with-pr-sync.md). |
| **ApprovalItem** | A row in the `approvals` table representing one pending decision. **Not a log entry** — approving one can resume a paused pipeline. See [../product/approval-model.md](../product/approval-model.md). |
| **Gate** | A named approval type (`code_correction_patch`, a future `feature_spec`, …). Adding a gate means adding a `type` value and a screen, never a subsystem. |
| **Pre-apply gate** | The gate after patch generation but before the patch touches the repo (`--require-patch-approval`). |
| **Resume** | What approving a patch gate causes: `apply_and_propose_patch()` runs inside the API request handler. The reason `RepoLock` exists. |
| **`confidence_notes`** | The blind-spot list on a `BlastRadiusScore` — files the dependency graph has no data for. Part of the contract: a deterministic score with unstated blind spots is worse than no score. |
| **Keystone** | A modified or related file that is a whole-map hub by dependency degree. |
| **Detection Mode** | Change Impact Analysis's `coverage` (flag when in doubt) vs. `precision` (flag only on clear evidence) toggle. |
| **Deterministic section** | The fixed block appended after the LLM narrative under `DETERMINISTIC_SECTION_MARKER`, split back off before eval comparison. [ADR 0006](../decisions/0006-deterministic-scoring-split-from-llm-narrative.md) |
| **`RepoLock`** | The lock serializing `apply_and_propose_patch()` across the API's approval-resume path and concurrent CLI runs on one working tree. |
| **Job** | A queued `agent-cli` invocation dispatched by `JobWorkerPool` under global and per-tenant concurrency caps and a wall-clock budget. Rows in the `jobs` table. |
| **Docs↔Code Bridge** | The index mapping `constitution/docs/*.md` sections to the code files they mention (`agent_core/context/docs_bridge.py`). |
| **Sticky PR comment** | One PR comment updated in place across runs, rather than a new comment each time. |
| **Self-check** | Feature Build running Change Impact Analysis against its own diff before opening a draft PR. |
| **Backend router** | The config-selected re-export pattern used for storage (`agent_monitoring/db.py`) and mirrored from the `LLMClient` seam. [ADR 0007](../decisions/0007-storage-backend-router.md) |
| **Layer (docs)** | A `docs/` folder named for volatility and audience. [ADR 0004](../decisions/0004-docs-layered-by-volatility-and-audience.md) |
