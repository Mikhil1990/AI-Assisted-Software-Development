# Spec Index — all phases

**Last reviewed: 2026-08-28.**

> **Phases are retired as a plan.** Work is now organised as a flat catalog of independent units —
> [ADR 0041](../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md),
> catalog at [roadmap/unit-catalog.md](../../roadmap/unit-catalog.md). **This file remains the
> authority on build status**; the phase groupings below are historical grouping, not scheduling.
> Every spec here maps to a unit in the catalog's [spec mapping table](../../roadmap/unit-catalog.md#spec-mapping)
> — specs are never renumbered.

One **spec plan** per shippable capability, grouped by the phase that owns it. Written per
[`constitution/90-spec-synthesizer.md`](../90-spec-synthesizer.md).

**Two kinds of spec live here — read the status mark first, it tells you which you have:**

| Kind | Which specs | What it is | Sections |
|---|---|---|---|
| **Review baseline** | ✅ Built / ✅ Superseded | Retrospective record of a shipped capability. The code is the source of truth; this explains *why* it is shaped that way | Problem, Planned Scope, Functional Behavior, Contracts, Risks, Review Notes |
| **Build spec** | ❌ Not built / 🟡 Partial | Executable instructions for work not yet done, plus `tasks/` files | The above **plus** Existing System Fit, API Contract, Data Changes, Implementation Plan, and **Decisions Required Before Implementation** |

Phase 0's specs also carry `tasks/` files; those were written retrospectively as review
baselines, not build instructions.

### If you are a coding tool executing a build spec

1. **Read `Existing System Fit` before writing anything.** It names the exact modules,
   signatures, and file:line anchors to reuse. Most of these capabilities are smaller than they
   look because the machinery already exists — a duplicate mechanism is the failure mode.
2. **Stop at `Decisions Required Before Implementation` and ask the user.** Those questions are
   deliberately unresolved. Per
   [`99-execution-enforcement.md`](../99-execution-enforcement.md): *"For ambiguous requests:
   respond with questions. Not code."* Guessing at these points is what the section exists to
   prevent.
3. Then follow `Implementation Plan` step by step, and check each `tasks/` file's
   **Evaluation Criteria** before calling a step done.

## How to read a spec here

Each spec states its **planned intent** — what the phase set out to deliver, from
[`docs/roadmap/`](../../roadmap/implementation-plan.md) and
[`docs/vision/minimum-viable-cases.md`](../../vision/minimum-viable-cases.md) — followed by a
**Planned Scope** table marking every requirement:

| Mark | Meaning |
|---|---|
| ✅ Built | Shipped; the Evidence column names the module or command |
| ✅ Superseded | Delivered, then replaced by a more general mechanism (named in Evidence) |
| 🟡 Partial | Partly delivered; the gap is stated |
| ❌ Not built | Not delivered — deliberately deferred, or open |

Each spec ends with **Review Notes**: what to check when reviewing the implementation against
it, including the invariants that would break silently.

**Phase naming:** 0, 1, 2, 3, 4 were the use-case SKU phases; **B**, **C** and **D** were platform
phases sequenced outside that numbering. That two-axis split is exactly why no phase was independently
schedulable, and it is what [ADR 0041](../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md)
retired. [`docs/roadmap/implementation-plan.md`](../../roadmap/implementation-plan.md) and its per-phase
files are kept as the historical record of what each phase set out to deliver; **what to pick up next
comes from [roadmap/unit-catalog.md](../../roadmap/unit-catalog.md)**.

**Status ledgers live elsewhere.** These specs record what a capability *is*; for what changed
when, see [`docs/status/`](../../status/current-implementation.md). For why a design is the way
it is, see [`docs/decisions/`](../../decisions/).

---

## Phase 0 — Bootstrapping the Dev Sandbox

Delivered. Status tables reviewed 2026-08-23 — several mechanisms here have been superseded
while their contracts survive unchanged.

| # | Spec | Status |
|---|------|--------|
| 01 | [Guinea Pig Repository Setup](phase-0/01-guinea-pig-repo/spec-plan.md) | ✅ Built — `dotnet/eShop` fork; onboarding now automated via `agent-cli deploy` |
| 02 | [Codebase Graph Generation](phase-0/02-codebase-graph/spec-plan.md) | ✅ Built — **engine replaced** by `codebase-memory-mcp` ([ADR 0010](../../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md)); map schema unchanged |
| 03 | [Product Constitution Bootstrap](phase-0/03-product-constitution/spec-plan.md) | ✅ Built — `product-rules.md` is read on every run by four agents |
| 04 | [Victim Branch & Breaking Change](phase-0/04-victim-branch/spec-plan.md) | ✅ Built — now a demo fixture only; eval fixtures superseded its test role |
| 05 | [Local Script Runner](phase-0/05-run-check/spec-plan.md) | ✅ Built — **superseded** by `agent-cli`; Fireworks-specific client replaced by the `LLMClient` seam |
| 06 | [CI Trigger & Deployment Topology](phase-0/06-ci-trigger/spec-plan.md) | ✅ Built — Model A + Model B; live end-to-end run still open |

## Phase B — Agent Monitoring + Human Platform

Backend and UI for the loop. v1 and v1.5 built; governance and telemetry deferred with stated triggers.

| # | Spec | Status |
|---|------|--------|
| 01 | [Run History Store](phase-b/01-run-history-store/spec-plan.md) | ✅ Built — SQLite dual-write beside the JSONL trail |
| 02 | [Monitoring Read API](phase-b/02-read-api/spec-plan.md) | ✅ Built — `/api/*`, localhost-only, **no auth** |
| 03 | [Approval Inbox](phase-b/03-approval-inbox/spec-plan.md) | ✅ Built — reject reasons persisted; single-operator |
| 04 | [Pre-Apply HITL Gate](phase-b/04-pre-apply-hitl-gate/spec-plan.md) | ✅ Built — pauses before the repo is touched |
| 05 | [Eval / Regression Harness](phase-b/05-eval-harness/spec-plan.md) | ✅ Built — drift detection only; nothing runs it automatically |
| 06 | [Server-Rendered UI v1](phase-b/06-web-ui-v1/spec-plan.md) | ✅ Built — kept as the SPA's rollback path |
| 07 | [React/Vite SPA Frontend](phase-b/07-spa-frontend/spec-plan.md) | ✅ Built — mounted at `/app`; tenant switcher open |
| 08 | [Postgres / Supabase Backend](phase-b/08-postgres-backend/spec-plan.md) | ✅ Built — opt-in behind the storage router ([ADR 0007](../../decisions/0007-storage-backend-router.md)) |
| 09 | [Orchestrator — Job Queue, Locking, Retry](phase-b/09-orchestrator-job-queue/spec-plan.md) | ✅ Built — complete queue; **nothing submits to it automatically** |
| 10 | [Governance, RBAC & Escalation](phase-b/10-governance-and-rbac/spec-plan.md) | ✅ **Built 2026-08-29 ([ADR 0045](../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)); `tasks/01`–`03`, `137 passed`.** Unit **S1** shipped — binary `admin\|member` role on `org_members` (migration `0014`, earliest member backfilled to admin), `_require_org_admin` on the six org-config mutation routes + `PUT …/members/{user_id}`, `/me` exposes the caller's per-org `role`, SPA hides admin-only controls. Planned-scope items 3–8 (routing, SLA, escalation, extra channels, console) stay deferred and are scheduled as units S2–S6. |
| 11 | [Cost, Token & Prompt-Version Telemetry](phase-b/11-cost-and-prompt-telemetry/spec-plan.md) | ✅ **BUILT 2026-08-29 ([ADR 0046](../../decisions/0046-cost-and-prompt-version-telemetry-what-v1-captures-and-its-deliberate-gaps.md)); `tasks/01`–`03`, `142 passed`.** Unit **P6**. SDK-engine runs get real cost + tokens from `ResultMessage`; legacy-engine gets tokens only (`cost_usd` null — no rate table, deliberate); native gets nulls + optional `POST /api/runs` passthrough. One `prompt_hash` per run over the effective prompt of the four LLM-calling primaries (hash-only; PU deterministic, PR-review inherits). Additive nullable columns, Alembic `0016`. `GET /api/stats.total_cost_usd` + `RunDetail.tsx` cost/token/hash line + Activity "Total spend". Evaluation Engine + Fireworks-vs-Claude side-by-side stay OUT. **Open:** one live-model end-to-end run (no credentials in the build env). |
| 12 | [Retire the Anonymous Local Auth Path](phase-b/12-retire-anonymous-local-path/spec-plan.md) | ✅ **built 2026-08-29** ([phase-b-implementation-log.md](../../status/phase-b-implementation-log.md)): task 01 deleted `local` mode (tests 122→126); task 02 provisioned Auth0 (tenant `vyomgrid`, apps `vyomgrid-prod`/`vyomgrid-local`); task 03 cut `app.vyomgrid.com` over — hosted-only build deployed, prod Key Vault secrets populated, `AGENT_MONITORING_AUTH_MODE` removed from `main.bicep` + App Service, anonymous `/api/*` → `401`, `/auth/login` → Auth0. `tenant_id="local"` backfill (VD8) was a no-op (prod DB empty). Unit **P1** |
| 13 | [Native Skill Runs Reach Run History](phase-b/13-native-skill-runs-reach-history/spec-plan.md) | ✅ **built 2026-08-29** ([phase-b-implementation-log.md](../../status/phase-b-implementation-log.md)): task 01 `POST /api/runs` (bearer PAT, server-stamps `initiated_by`/`tenant_id`); task 02 `agent-cli report-run` + `agent_core/hosted_client.py` + fail-open `~/.agent-platform/spool/runs.jsonl`; task 03 wired the "report the run" step into all four native SKILL.md files (plugin `0.4.0`→`0.5.0`), verified end to end against a live local `agent-cli serve` — a native run reaches `GET /api/runs` with `deployment_model="native"`. Unit **P2**; closes the build half of [open question #9](../../vision/open-questions.md) |
| 14 | [`assigned_to` and the Per-Person Approval Queue](phase-b/14-per-person-approval-queue/spec-plan.md) | ✅ **Built 2026-08-29** (`140 passed`; migration `0015_approvals_assigned_to`). Unit **S2**. `approvals.assigned_to` populated for the three dossier persona gates (`feature_scope`/`feature_spec`/`test_coverage`) from `dossiers.claims_json` at gate creation + backfilled on `POST /api/dossiers/{id}/claim`; `GET /api/approvals?assigned_to=me` filters to the caller. Non-dossier gate types, an oversight view of another user's queue, and any SPA change were out of scope (VD1/VD3/VD4). |

## Phase C — Docs↔Code Bridge

| # | Spec | Status |
|---|------|--------|
| 01 | [Docs↔Code Bridge Index](phase-c/01-docs-bridge-index/spec-plan.md) | ✅ Built — a join table, not a second graph |
| 02 | [Relevance-Filtered Doc Context](phase-c/02-relevance-filtered-context/spec-plan.md) | ✅ Built — falls back to unfiltered when un-indexed |
| 03 | [Docs Sync Hooks](phase-c/03-docs-sync-hooks/spec-plan.md) | ✅ Built — this repo's own docs→code→docs loop |

## Phase D — Product Surfaces

The human-facing product as one platform with three surfaces: a hosted web app you sign into,
a VS Code extension rendering the same entity model, and a notification channel an approval can
be actioned from. Per [ADR 0014](../../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md);
roadmap in [phase-d-product-surfaces.md](../../roadmap/phase-d-product-surfaces.md).

**Phase D no longer exists as a phase (2026-08-28).** ADR 0014's product claim — one platform, three
surfaces — stands; its "sequenced ahead of Phases 2, 3 and 4" framing is retired with the phase model
([ADR 0041](../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md), which
closes [open question #20](../../vision/open-questions.md)). The six built specs below are history; the
three unbuilt ones are units **P3**, **P4** and **P5** in the catalog, with no residual claim to be
built together or first.

Scope here is **feature and workflow, not visual design**. Every spec is a build spec and every
one stops at **Decisions Required Before Implementation** — none should be picked up before
those are answered.

*D1 — identity*

| # | Spec | Status |
|---|------|--------|
| 01 | [Accounts, Organizations & Repo Connections](phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md) | ✅ Built 2026-08-23 — **gated the rest of the phase**; closed the "no dashboard authentication" gap below |
| 02 | [Agent Registry & Capability Card](phase-d/02-agent-registry-and-capability-card/spec-plan.md) | ✅ Built 2026-08-23 — the six agents render as registry cards in `/agents` |
| 03 | [Actor Chain & Attribution Trail](phase-d/03-actor-chain-and-attribution/spec-plan.md) | ✅ Built 2026-08-23 — `initiated_by`/`resolved_by`, per-agent `produced_by` stamps, actor filter |

*D2 — the surface*

| # | Spec | Status |
|---|------|--------|
| 04 | [Workspace Shell & Navigation Model](phase-d/04-workspace-shell-and-navigation/spec-plan.md) | ✅ Built 2026-08-23 — the entity model and the four locations both surfaces render |
| 05 | [Command Center — Multi-Run Fleet View](phase-d/05-command-center-fleet-view/spec-plan.md) | ❌ Not built — surface over the built orchestrator. **Blocker closed 2026-08-28**: the "nothing submits to the job queue" gap is gone (ADO webhook, `SchedulerLoop`, PR webhook). Needs a Mode A session; unit **P3** |
| 06 | [Onboarding & First-Run Experience](phase-d/06-onboarding-and-first-run/spec-plan.md) | ✅ Complete 2026-08-24 — task 01 (connect, ephemeral indexing, checklist, product-rules bootstrap) and task 02 (Feature Dossier schema, sequencing job, persona-gated ratification, dossier/ratification UI, webhook re-index, staleness indicator, next-steps handoffs) both built and verified |

*D3 — reach*

| # | Spec | Status |
|---|------|--------|
| 07 | [VS Code Surface Parity](phase-d/07-vscode-surface-parity/spec-plan.md) | ✅ Built 2026-08-24 — `tasks/01`–`03` all done: sign-in/PAT session/status-bar count, approval inbox/actioning, in-flight runs, deep links, entry points beyond the palette |
| 08 | [Notification & Async Approval Surface](phase-d/08-notification-and-async-approval/spec-plan.md) | 🟡 `tasks/01` done — email routed per org member, notify-and-link only (v1 scope, D1); `tasks/02` (digest, PR rejection write-back, preferences UI) written, not built |
| 09 | [Session & Organizational Context Memory](phase-d/09-session-and-org-context-memory/spec-plan.md) | ❌ Not built — Phase C retrieves docs into a run; nothing writes back |

*D4 — the document layer (new specs, not part of the original Phase D)*

| # | Spec | Status |
|---|------|--------|
| 10 | [The Baseline Object & the `Section` Entity](phase-d/10-baseline-object-and-section-entity/spec-plan.md) | 🟡 Decisions closed 2026-08-29 ([ADR 0047](../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md) + [ADR 0048](../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)); `tasks/01` steps 1–5 **built 2026-08-29**, `tasks/03` (deriver) + step 6a + `tasks/02` remain, **Mode B**; unit **D1** — first link of the D1→D3 / D1→D4 / D1→D5 chains; extends phase-d/06 |

**All 53 blocking decisions are collected in
[phase-d/decisions-required.md](phase-d/decisions-required.md)** — they are not 53 independent
questions. Nine root decisions are each asked by several specs; answering those first collapses
about half the register. Start there, not in the individual specs.

**`tasks/` files are written when a spec is scheduled**, not up front — every Phase D spec has
unresolved blocking decisions, and task files written before those are answered would encode
guesses. [01](phase-d/01-accounts-orgs-and-repo-connections/tasks/) has its tasks because it
gates the phase.

---

## Phase 1 — Change Impact Analysis (Cases 1 & 2)

| # | Spec | Status |
|---|------|--------|
| 01 | [Product Understanding Agent](phase-1/01-product-understanding-agent/spec-plan.md) | ✅ Built — deterministic context supplier for all six agents |
| 02 | [Change Impact Analysis Agent](phase-1/02-change-impact-agent/spec-plan.md) | ✅ Built — subprocess and native paths |
| 03 | [PR Impact Report (Case 1)](phase-1/03-pr-impact-report/spec-plan.md) | ✅ Built — live CI validation still open |
| 04 | [On-Demand IDE Check (Case 2)](phase-1/04-ide-on-demand-check/spec-plan.md) | ✅ Built — VS Code extension; not published |
| 05 | [Deterministic Blast-Radius Score](phase-1/05-deterministic-blast-radius-score/spec-plan.md) | ✅ Built — [ADR 0006](../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md) |
| 06 | [Detection Mode Toggle](phase-1/06-detection-mode-toggle/spec-plan.md) | ✅ Built — coverage vs. precision |
| 07 | [Serverless Webhook Adapters (Model B)](phase-1/07-serverless-webhook-adapters/spec-plan.md) | ✅ Built — Azure/GCP/AWS over one handler; deploy packaging manual |
| 08 | [Multi-Tenant Registry & Scope](phase-1/08-multi-tenant-registry/spec-plan.md) | 🟡 Partial — JSON store built; production registry deferred |

## Phase 2 — Specs & Code Generation (Cases 4 & 5)

Pulled forward into the wedge, scoped deliberately narrower than the original SaaS framing.

| # | Spec | Status |
|---|------|--------|
| 01 | [Feature Planning Agent](phase-2/01-feature-planning-agent/spec-plan.md) | ✅ Built — plain-language / document input |
| 02 | [Feature Build Agent](phase-2/02-feature-build-agent/spec-plan.md) | ✅ Built — draft PR only, never merges |
| 03 | [Ticketing Intake](phase-2/03-ticketing-intake/spec-plan.md) | ✅ Built — ADO Boards only; not wired to a deployed HTTP endpoint |
| 04 | [Spec Approval UI](phase-2/04-spec-approval-ui/spec-plan.md) | ✅ Feature-complete 2026-08-24 — `feature_spec_build` approval type, approve-triggers-build via `enqueue_job`, inline spec/task-file renderer, approve/reject only |

## Phase 3 — Production Diagnostics & Remediation (Cases 3, 8, 9)

Cases 3 and 9's agents were pulled forward into the wedge; their live-ingestion triggers were not.
01, 02 and 05 are built; 03 is deferred and 04 is on hold.

| # | Spec | Status |
|---|------|--------|
| 01 | [Incident Learning Agent](phase-3/01-incident-learning-agent/spec-plan.md) | ✅ Built — local postmortems; blind spots surfaced |
| 02 | [Code Correction Agent](phase-3/02-code-correction-agent/spec-plan.md) | ✅ Built — tests gate the push, a human gates the merge |
| 03 | [Live Incident Ingestion](phase-3/03-incident-alert-ingestion/spec-plan.md) | ❌ Deferred — until a customer needs it |
| 04 | [Prod UX Error Digest (Case 8)](phase-3/04-frontend-error-digest/spec-plan.md) | ⏸ On hold — Decision 1 closed 2026-08-24; reopening restarts Mode A at Decision 2. **Row corrected 2026-08-28**: the scheduler half of its blocker was built by phase-4/03 on 2026-08-25; the real-production-traffic half stands |
| 05 | [RCA → Policy Guardrail Flow](phase-3/05-policy-guardrail-flow/spec-plan.md) | ✅ Built 2026-08-24 — `agent-cli propose-guardrail` + the guarded write path. **Row corrected 2026-08-28**: it read `❌ Not built — the loop's missing feedback edge` while the spec's own Status line, [phase-3-implementation-log.md](../../status/phase-3-implementation-log.md) and [direction-wedge.md](../../status/direction-wedge.md) all recorded it complete |

## Phase 4 — Operational & Compliance Audits (Cases 6 & 7)

The shared scheduler blocker (03) is resolved. 01 and 03 are done; 02 is decision-complete for a
template-only slice, not yet built.

| # | Spec | Status |
|---|------|--------|
| 01 | [Compliance & Architecture Audit](phase-4/01-architecture-compliance-audit/spec-plan.md) | ✅ Done 2026-08-25 — first whole-repo consumer, manual `agent-cli audit` (not yet scheduler-wired) |
| 02 | [Infra & Messaging Digest](phase-4/02-infra-health-digest/spec-plan.md) | ✅ Done 2026-08-25 — Task 01 (`agent-cli infra-audit`, Bicep template parsing) and Task 02 (`--live`, Azure live query, presence/absence drift) both built |
| 03 | [Scheduled Audit Runner](phase-4/03-scheduled-audit-runner/spec-plan.md) | ✅ Done 2026-08-25 — all four tasks: `schedules` table, `SchedulerLoop`, REST/CLI, SPA visibility + e2e validation |

---

## Cross-cutting gaps (visible only across specs)

Recorded here because each is a single cause behind several specs' ❌ rows. **Each now has a named
owner** — see the catalog's [gap table](../../roadmap/unit-catalog.md#cross-cutting-gaps-and-which-unit-closes-each),
which is where the owning unit is recorded.

| Gap | Blocks |
|-----|--------|
| **No dashboard authentication** | phase-b/10, phase-b/02, [ADR 0012](../../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md)'s hosted HITL gate, any remote or multi-user use — **built by [phase-d/01](phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md)** 2026-08-23; phase-2/04 no longer blocked (its decisions build against it, see [status/direction-wedge.md](../../status/direction-wedge.md)) |
| **Nothing submits to the job queue** | ~~phase-4/03~~ · ~~phase-d/05~~ — **gap closed 2026-08-28.** Three things now submit automatically: the ADO ticketing webhook, `SchedulerLoop`'s cron, and the GitHub PR webhook (ADRs [0024](../../decisions/0024-ticketing-webhook-is-first-auto-submitter-to-job-queue.md)/[0026](../../decisions/0026-github-pr-webhook-enqueues-instead-of-running-inline.md)). What remains is narrower and is its own unit: phase-1/07's adapters still run synchronously (unit **R3**) |
| **No live end-to-end run against a real repo + real model** | phase-0/01, phase-0/06, phase-1/03, phase-2/01, phase-2/02 |
| **No automatic eval gate** | phase-b/05, phase-b/11 — prompt changes ship unverified |
| ~~**Native-skill runs bypass monitoring**~~ | **✅ closed 2026-08-29** by unit P2 / [phase-b/13](phase-b/13-native-skill-runs-reach-history/spec-plan.md) ([ADR 0044](../../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)) — native runs report to `POST /api/runs` and reach the hosted run history. Cost/token/prompt-version capture for native runs stays with phase-b/11 |
