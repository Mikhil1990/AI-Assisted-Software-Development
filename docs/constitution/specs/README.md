# Spec Index — all phases

**Last reviewed: 2026-08-28. Build-status rows reconciled 2026-08-29** against the phase-b and
phase-d implementation logs (units P1/P2/P6/S1/S2 built; **D1 `phase-d/10` complete — all three
task files built and verified 2026-08-29, `145 passed`**).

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
[`docs/roadmap/`](../../archive/roadmap/implementation-plan.md) and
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
retired. [`docs/roadmap/implementation-plan.md`](../../archive/roadmap/implementation-plan.md) and its per-phase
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
| 01 | [Guinea Pig Repository Setup](phase-0/01-guinea-pig-repo/spec-plan.md) | ✅ **Built** — `dotnet/eShop` fork setup via `scripts/bootstrap_repo.py` (dev sandbox); connected-org onboarding is `agent-cli onboard-repo` ([ADR 0056](../../decisions/0056-onboarding-is-job-a-only-the-deploy-demo-scaffolding-is-retired.md)) |
| 02 | [Codebase Graph Generation](phase-0/02-codebase-graph/spec-plan.md) | ✅ **Built** — engine **replaced** by `codebase-memory-mcp` ([ADR 0010](../../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md)); map schema unchanged |
| 03 | [Product Constitution Bootstrap](phase-0/03-product-constitution/spec-plan.md) | ✅ **Built** — `product-rules.md` is read on every run by four agents |
| 04 | [Victim Branch & Breaking Change](phase-0/04-victim-branch/spec-plan.md) | ✅ **Built** — now a demo fixture only; eval fixtures superseded its test role |
| 05 | [Local Script Runner](phase-0/05-run-check/spec-plan.md) | ✅ **Built** — **superseded** by `agent-cli`; the Fireworks-specific client was replaced by the `LLMClient` seam |
| 06 | [CI Trigger & Deployment Topology](phase-0/06-ci-trigger/spec-plan.md) | ✅ **Built** — Model A + Model B; live end-to-end run still open |

## Phase B — Agent Monitoring + Human Platform

Backend and UI for the loop. v1 and v1.5 built; governance and telemetry deferred with stated triggers.

| # | Spec | Status |
|---|------|--------|
| 01 | [Run History Store](phase-b/01-run-history-store/spec-plan.md) | ✅ **Built** — SQLite dual-write beside the JSONL trail |
| 02 | [Monitoring Read API](phase-b/02-read-api/spec-plan.md) | ✅ **Built** — `/api/*` read API. Originally localhost-only with **no auth**; hosted auth arrived with phase-d/01 and the anonymous path was retired by phase-b/12 |
| 03 | [Approval Inbox](phase-b/03-approval-inbox/spec-plan.md) | ✅ **Built** — reject reasons persisted; single-operator |
| 04 | [Pre-Apply HITL Gate](phase-b/04-pre-apply-hitl-gate/spec-plan.md) | ✅ **Built** — pauses before the repo is touched |
| 05 | [Eval / Regression Harness](phase-b/05-eval-harness/spec-plan.md) | ✅ **Built** — drift detection only; nothing runs it automatically |
| 06 | [Server-Rendered UI v1](phase-b/06-web-ui-v1/spec-plan.md) | ✅ **Built** — kept as the SPA's rollback path |
| 07 | [React/Vite SPA Frontend](phase-b/07-spa-frontend/spec-plan.md) | ✅ **Built** — mounted at `/app`; tenant switcher open |
| 08 | [Postgres / Supabase Backend](phase-b/08-postgres-backend/spec-plan.md) | ✅ **Built** — opt-in behind the storage router ([ADR 0007](../../decisions/0007-storage-backend-router.md)) |
| 09 | [Orchestrator — Job Queue, Locking, Retry](phase-b/09-orchestrator-job-queue/spec-plan.md) | ✅ **Built** — complete queue with locking and retry. The "nothing submits to it automatically" gap is **closed** — the ADO ticketing webhook, `SchedulerLoop`'s cron and the GitHub PR webhook all enqueue |
| 10 | [Governance, RBAC & Escalation](phase-b/10-governance-and-rbac/spec-plan.md) | ✅ **Built 2026-08-29** (unit **S1**, `137 passed`) — [ADR 0045](../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md). Binary `admin｜member` role on `org_members` (migration `0014`, earliest member backfilled to admin), `_require_org_admin` on the six org-config mutation routes + `PUT …/members/{user_id}`, `/me` exposes the caller's per-org `role`, SPA hides admin-only controls. Planned-scope items 3–8 (routing, SLA, escalation, extra channels, console) stay deferred as units S2–S6 |
| 11 | [Cost, Token & Prompt-Version Telemetry](phase-b/11-cost-and-prompt-telemetry/spec-plan.md) | ✅ **Built 2026-08-29** (unit **P6**, `142 passed`) — [ADR 0046](../../decisions/0046-cost-and-prompt-version-telemetry-what-v1-captures-and-its-deliberate-gaps.md). SDK-engine runs get real cost + tokens from `ResultMessage`; legacy-engine gets tokens only (`cost_usd` null — no rate table, deliberate); native gets nulls + optional `POST /api/runs` passthrough. One `prompt_hash` per run over the four LLM-calling primaries' effective prompt. Additive nullable columns, Alembic `0016`. `GET /api/stats.total_cost_usd` + `RunDetail.tsx` line + Activity "Total spend". **Open:** one live-model end-to-end run (no credentials in the build env) |
| 12 | [Retire the Anonymous Local Auth Path](phase-b/12-retire-anonymous-local-path/spec-plan.md) | ✅ **Built 2026-08-29** (unit **P1**) — task 01 deleted `local` mode; task 02 provisioned Auth0 (tenant `vyomgrid`); task 03 cut `app.vyomgrid.com` over — hosted-only build deployed, prod Key Vault secrets populated, `AGENT_MONITORING_AUTH_MODE` removed from `main.bicep` + App Service, anonymous `/api/*` → `401`, `/auth/login` → Auth0 |
| 13 | [Native Skill Runs Reach Run History](phase-b/13-native-skill-runs-reach-history/spec-plan.md) | ✅ **Built 2026-08-29** (unit **P2**) — task 01 `POST /api/runs` (bearer PAT, server-stamps `initiated_by`/`tenant_id`); task 02 `agent-cli report-run` + `agent_core/hosted_client.py` + fail-open `~/.agent-platform/spool/runs.jsonl`; task 03 wired the "report the run" step into all four native SKILL.md files (plugin `0.5.0`), verified end to end against a live local `agent-cli serve`. Closes the build half of [open question #9](../../vision/open-questions.md) |
| 14 | [`assigned_to` and the Per-Person Approval Queue](phase-b/14-per-person-approval-queue/spec-plan.md) | ✅ **Built 2026-08-29** (unit **S2**, `140 passed`) — migration `0015_approvals_assigned_to`. `approvals.assigned_to` populated for the three dossier persona gates (`feature_scope`/`feature_spec`/`test_coverage`) from `dossiers.claims_json` at gate creation + backfilled on `POST /api/dossiers/{id}/claim`; `GET /api/approvals?assigned_to=me` filters to the caller. Non-dossier gate types, an oversight view of another user's queue, and any SPA change were out of scope (VD1/VD3/VD4) |
| 15 | [Persona Slot Assignment per Feature](phase-b/15-persona-slot-assignment/spec-plan.md) | ✅ **Built 2026-08-30** (unit **S3**) — [ADR 0050](../../decisions/0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md). Second link of S1→S3→S6. `tasks/01` (backend) + `tasks/02` (`Dossier.tsx`) built and verified — `pytest 147` (+2 tests), frontend `tsc -b && vite build` clean. `POST /api/dossiers/{id}/assignments` (admin-only) reuses `dossiers.claims_json` (no migration); `_require_assigned_or_substitute` admits the assignee or any org admin (tier-1b substitute, inferred flag); `POST .../claim` + `DossierClaimRequest` + `claimDossierPersona` + the SPA claim row deleted. Persona eligibility and third-party delegation **deferred** (ADR 0050 §3–4). **Unverified:** the in-app two-account walkthrough (`tasks/02` step 6) — needs a live OIDC deployment. |
| 16 | [Publish the Runtime Distribution](phase-b/16-publish-runtime-distribution/spec-plan.md) | ✅ **Built 2026-08-30** (unit **R2**, `152 passed`) — Mode B complete. The release + install half shipped as **`v0.6.0`** (`tasks/03` first pass); the outstanding done-condition — "installs *and runs* from published source on a machine with no local checkout" — was closed by **[phase-b/18](phase-b/18-onboarding-is-job-a-only/spec-plan.md) (unit R4) `tasks/03`** once `agent-cli deploy` was retired in favour of `agent-cli onboard-repo` ([ADR 0056](../../decisions/0056-onboarding-is-job-a-only-the-deploy-demo-scaffolding-is-retired.md)). Locked pair re-cut as **`v0.6.1`** (commit `2fc98fe`); marketplace `source.ref`/`source.sha` repointed. Verified **green on a clean no-checkout `python:3.12-slim-trixie` container** against the published tag + marketplace: `claude plugin marketplace add`/`install` (→ plugin `0.6.1`, enabled), `pip install "agent-platform @ git+…@v0.6.1"` (→ `agent_core` `0.6.1`, no `deploy` subcommand), `agent-cli doctor` (per-prereq FAIL / all-OK), **`agent-cli onboard-repo` no-checkout → exit 0 + map summary JSON** (`files 6, edges 3, entities 23` on `github.com/benjaminp/six`), one `change-impact` run → impact report → run in `GET /api/runs` with `initiated_by` (host `agent-cli serve` + minted PAT). [ADR 0052](../../decisions/0052-runtime-distribution-is-a-private-org-scoped-marketplace.md) + [ADR 0054](../../decisions/0054-connected-orgs-get-read-access-to-the-monorepo-for-runtime-resolution.md) (orgs get monorepo read access — VD8). No migration. |
| 17 | [Persona Coverage Fallback: Admin-Enabled Auto](phase-b/17-persona-coverage-fallback/spec-plan.md) | ✅ **Built 2026-08-30** (unit **S6**, `152 passed`) — [ADR 0053](../../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md) (implements ADR 0038 tier 3). **Closes the S1 → S3 → S6 chain.** All three tasks built in one session: migration `0020_dossier_persona_delegations` (both backends), admin-only `POST｜DELETE /api/dossiers/{id}/auto-delegations` + `auto_delegations` on `GET`, the `agent-cli auto-persona-decision` job (fail-closed, resolves through `approve_approval`/`reject_approval` as the enabling admin), the two enqueue triggers, and the `Dossier.tsx` auto toggle + distinct auto-resolution render. `pytest` 147 → 152; frontend build clean. Tier 2 (paid consultant) and third-party delegation **deferred with a record** (ADR 0053 §1). Auto covers the three approvals-backed gates only; sections 11/12 deferred (ADR 0053 §3). Unverified: live Postgres, a real LLM provider call (stub only), the in-app two-account walkthrough. |
| 18 | [Onboarding is Job A Only; Retire the `deploy` Demo Scaffolding](phase-b/18-onboarding-is-job-a-only/spec-plan.md) | ✅ **Built 2026-08-30** (unit **R4**, `152 passed`) — Mode B complete (`tasks/01`–`03`), decisions [ADR 0056](../../decisions/0056-onboarding-is-job-a-only-the-deploy-demo-scaffolding-is-retired.md). `agent-cli deploy` / `cmd_deploy` / `DeploymentAgent` deleted; the codebase-map projector relocated to `agent_core/context/codebase_map_project.py` (in-process `generate_map_file`, `scripts/` shim retained); `bootstrap_repo.py` relabelled dev-sandbox-only; ~15 stale `deploy` references repointed to `agent-cli onboard-repo`. `tasks/03` verified the whole runtime **green on a clean no-checkout `python:3.12-slim-trixie` container** against the published locked pair **`v0.6.1`** (commit `2fc98fe`, tag pushed, marketplace `source.ref`/`sha` repointed): marketplace add/install (→ `0.6.1`), `pip install @v0.6.1` (no `deploy`), `agent-cli doctor` all-OK, **`agent-cli onboard-repo` no-checkout → exit 0 + map summary JSON** (`files 6, edges 3, entities 23`) — the criterion unit R2 could not meet — and one `change-impact` run reaching `GET /api/runs` with `initiated_by`. This also flipped **[phase-b/16](phase-b/16-publish-runtime-distribution/spec-plan.md) (unit R2)** to `built`. No migration; `agent_core` gained one relocated module and lost `agent_core/agents/deployment.py`. |
| 19 | [Webhook Receiver Packaging](phase-b/19-webhook-receiver-packaging/spec-plan.md) | 🟡 **Partial 2026-08-30** (unit **R1**, `161 passed`) — Mode A closed ([ADR 0058](../../decisions/0058-the-webhook-receiver-packages-as-one-function-per-cloud-with-multiple-routes.md) one-function-per-cloud + [ADR 0060](../../decisions/0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md) catcher-only-in-customer-cloud + VD1–VD4). **`tasks/01`–`02` implemented** — contract table `map/05` §6.1, manifest `webhook-bundle.json`, `map/03`/`phase-1/07` reconciled (`01`); `agent-cli package-webhook --cloud azure｜gcp｜aws`, the per-cloud ADO route on all three entry points, `enqueue_webhook_job` → `POST /api/jobs` via `hosted_client.post_job` (`02`); pytest 161, no new tests (K7). **`tasks/03` is the only step left** — live deploy against real cloud credentials + a signed-webhook `200` check, a separate session; it flips this line to `built`. |
| 20 | [Webhook Request-Path De-blocking](phase-b/20-webhook-request-path-deblocking/spec-plan.md) | ✅ **Built 2026-08-30** (unit **R3**, `161 passed`) — Mode A + Mode B complete (`tasks/01` + `tasks/02`), decisions [ADR 0059](../../decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md) (builds on [0024](../../decisions/0024-ticketing-webhook-is-first-auto-submitter-to-job-queue.md) / [0026](../../decisions/0026-github-pr-webhook-enqueues-instead-of-running-inline.md) / [0057](../../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)). Shared `adapters/_webhook_queue.py::enqueue_webhook_job` + `WEBHOOK_FANOUT_ORG`; GitHub PR path routed through it; `_handle_push` enqueues one `reindex-push` fan-out job (new `agent-cli reindex-push` worker command) instead of doing the `repo_connections` lookup; ADO handler enqueues `plan --from-ticket` and `cmd_plan` does the `get_ticket` fetch worker-side (thin-signal prefix moved into `cli._ticket_to_request_text`). No migration, no new `jobs` status, no new agent/adapter. Unverified: a live cloud webhook delivery end-to-end (no deployed HTTP entrypoint yet — unit R1). |
| 21 | [Infra Live Query — All Clouds](phase-b/21-infra-live-query-all-clouds/spec-plan.md) | ✅ **Built 2026-08-30** (unit **R6**, `189 passed`) — Mode B complete (`tasks/01` + `tasks/02`), decisions [ADR 0061](../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md) + VD1–VD5. `integrations/cloud_query.query_live_resources` dispatch (Azure/AWS/GCP adapters, each a lazy SDK import, read-only by construction — one `list`/`get`/`describe`); `infra_audit.run_live_inventory`; `agent-cli infra-audit --cloud {azure,gcp,aws} [--question <t>] [--region …]` → `agents/infrastructure.py::InfrastructureAgent` narration grounded only in the structured read → `create_audit_report(kind="infra")` in Activity (no gate). Composes `InfraDigestAgent` unchanged for the phase-4/02 scheduled-drift path. 7 Track C `ContextBus` fields; `cloud_deployment/README.md` § Track C read-only-role table; registry/skill/block for `infrastructure`; `map/0{1..5}` (F20a, §R12a). **Unverified:** no live query against a real Azure/AWS/GCP subscription — no customer read-only credential (phase-4/02 VD3); AWS/GCP adapters import cleanly + make one `list` call structurally but are not run against a real account. |
| 22 | [Infra Change Proposals](phase-b/22-infra-change-proposals/spec-plan.md) | ✅ **Built 2026-08-30** (unit **R7**, `212 passed`) — Mode B complete (`tasks/01` + `tasks/02`), decisions [ADR 0061](../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md) + VD1–VD7 + one seam decided mid-session ([ADR 0063](../../decisions/0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md) — the SRE/Ops approver is an org-scoped `org_personas` slot, not a per-dossier claim; VD6 corrected: `approvals.type`, payload in `patch_data`). `ChangeProposal` (`cloud_ops/proposal.py`, `validate()` rejects shell-string / non-CLI / missing-`expected_check` commands) + `InfrastructureAgent.propose_change`; `agent-cli infra-propose` (read → propose → IaC check → optional **draft** PR via `github_pr.open_draft_pr` → `hosted_client.post_cloud_proposal`); `agent-cli infra-verify` + `cloud_ops/verify.run_expected_checks` (read-only, `pass｜fail｜unverified`, never a silent pass). Hosted: migration `0023_org_personas`, `POST｜GET /api/orgs/{id}/personas` (admin-only), `POST /api/cloud-proposals` → one `approvals` row `type="cloud_change"` assigned to the org SRE/Ops slot (earliest admin substitute), `POST /api/cloud-proposals/{id}/verification`, `GET /api/approvals/{id}`; approving runs nothing (no on-approve hook). `_HITL_ROWS["infrastructure"]=[11]`, HITL doc row 11, `map/0{1..5}` reconciled. **Unverified:** no real cloud/CI account (no customer read-only credential, phase-4/02 VD3) — all criteria stub-verified; no SPA screen for `org_personas` (routes only; `frontend-ux` follow-up); postgres `org_personas` helpers mirror sqlite but only sqlite runs in the suite. |
| 23 | [Pipeline Read + Re-run Proposal](phase-b/23-pipeline-read-and-rerun/spec-plan.md) | ✅ **Built 2026-08-30** (unit **R8**, `233 passed`) — Mode B complete (`tasks/01` + `tasks/02`), decisions [ADR 0061](../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md) + VD1–VD4, no new seam. `integrations/pipeline_query.py` frozen interface (`Pipeline`/`PipelineRun` dataclasses, `list_pipelines`/`recent_runs` route on `system`) + per-system adapters `pipeline_query_{github,azure,aws}.py` (`GET`/`list_*` only — grep-enforced); `agents/devops.py::DevOpsAgent` (`execute` narration + `propose_rerun` deterministic `ChangeProposal`); `agent-cli pipeline-audit` (→ `create_audit_report(kind="pipeline")`, no gate) + `agent-cli pipeline-rerun-proposal` (→ `ChangeProposal` with literal `gh run rerun` / `az pipelines run` / `aws codepipeline start-pipeline-execution` command text for a human → `post_cloud_proposal` → R7's `cloud_change` SRE/Ops gate, reused; no new gate). `gh` added to `cloud_ops/proposal.py::_CLOUD_CLIS`. `_HITL_ROWS["devops"]=[11]`, skill `claude_plugin/skills/devops/SKILL.md` + `docs/architecture/blocks/devops.md`, `map/0{1,2,3,5}` + `cloud_deployment/README.md` reconciled. **Unverified:** no real GitHub/ADO/AWS CI account (no customer read credential, phase-4/02 VD3) — every criterion stub-verified; no `--trigger`/`--now` flag exists (VD3). |
| 24 | [New-Pipeline Authoring](phase-b/24-new-pipeline-authoring/spec-plan.md) | ✅ **Built 2026-08-30** (unit **R9**, `239 passed`) — Mode B complete (`tasks/01`), decisions [ADR 0061](../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md) + VD1–VD3, no new seam. `DevOpsAgent.author_pipeline(repo_root, system, section_07)` — `_detect_build` reads the repo's real build (pyproject/pytest/uv, `package.json` `scripts.test`, ruff, Dockerfile — VD2), `_render_pipeline` emits the definition deterministically as a dict → `yaml.safe_dump` (always valid YAML; undetermined build ⇒ checkout+test skeleton + rationale note, not a guess); LLM only refines `rationale`. `ChangeProposal.iac_patch` = the new file (`.github/workflows/ci.yml` / `azure-pipelines.yml` / `buildspec.yml`), `commands[]` = the human enable step (empty for GitHub; `az pipelines create` / `aws codebuild create-project` text for Azure/AWS). `agent-cli pipeline-author` (`--system` + `--repo-path`/`--section-07`/`--open-pr`/`--dry-run`) → `--open-pr` = **draft** PR via `github_pr.open_draft_pr` → `post_cloud_proposal` → R7's `cloud_change` SRE/Ops gate. **No `--deploy`/`--apply` flag** (VD3). `map/0{1,2,3,5}` reconciled; D4/D5 seams in `blocks/devops.md`. **Unverified:** the authored pipeline actually running in a CI system (out of scope — authoring only); no real CI account. |
| 25 | [SRE Reliability-Posture Digest](phase-b/25-sre-reliability-posture/spec-plan.md) | ✅ **Built 2026-08-30** (unit **R10**, `260 passed`) — Mode B complete (`tasks/01` + `tasks/02`), decisions [ADR 0061](../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md) + VD1–VD4, no new seam. `agent_core/sre_digest.py::collect_signals` — deterministic no-LLM `SignalBundle` of five `SubSignal`s each `present`/`absent` (VD3): cloud inventory + drift (R6), recent pipeline runs (R8), latest `audit_reports` `kind="compliance"` (phase-4/01, consumed not re-run), incident postmortems. `agent_core/agents/sre.py::SREAgent` narrates `## Reliability Posture` / `## Risks` (source + `low｜medium｜high`) / `## Check Before Release`; **proposes nothing** — no `commands`, no `ChangeProposal`, no gate (`_HITL_ROWS["sre"]=[]`). `agent-cli sre-digest` → `create_audit_report(kind="reliability")`, approvals table untouched (asserted). tasks/02: D4 §11 sign-off consumption seam documented in `blocks/sre.md` + `unit-catalog.md` D4 entry (D4 builds no sign-off object here); consolidated `test_track_c_surface_issues_no_mutating_call` scans the whole Track C surface (cloud_ops, `*_resource_query.py`, `pipeline_query*.py`, `agents/{infrastructure,devops,sre}.py`, `sre_digest.py`) and fails on an injected verb (verified + reverted); "Track C … unbuilt" hedge removed from `map/01`. skill `claude_plugin/skills/sre/SKILL.md` + `docs/architecture/blocks/sre.md`; `map/0{1,2,3,5}` reconciled. **Unverified:** no real cloud/CI account (phase-4/02 VD3) — all criteria stub-verified; D4 itself is unbuilt (seam only). |
| 26 | [Recommendations as a Distinct Record Type](phase-b/26-recommendations-as-record-type/spec-plan.md) | ✅ **Built 2026-08-30** (unit **S4**) — [ADR 0062](../../decisions/0062-recommendations-are-their-own-record-type-never-an-approval-row.md). Combined Mode A + Mode B in one session (the phase-b/19/20 precedent — a trivial deterministic slice whose product decisions were already carried by [ADR 0037](../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)). `recommendations` table (Alembic `0021`), `POST｜GET /api/approvals/{id}/recommendations`, `recommendations` map on `GET /api/dossiers/{id}`, a distinct SPA block per gate. `pytest 161 → 165` (+4 tests, K7 approved up front); frontend `tsc -b && vite build` clean. **Unverified:** the in-app multi-account walkthrough — same live-OIDC-deployment gap as S3/S6. |
| 27 | [Queue Aging, Colour Bands, and Urgency With a Stated Reason](phase-b/27-queue-aging-and-urgency/spec-plan.md) | ✅ **Built 2026-08-30** — unit S5. Combined Mode A + Mode B in one session (the phase-b/19/20/26 precedent — a deterministic, no-LLM slice whose product decisions are already carried by [ADR 0035](../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)'s 2026-08-27 amendment). Three additive `approvals` columns (Alembic `0022`), `age_days` on `GET /api/approvals`, `POST /api/approvals/{id}/urgency` (reason required → `400`), urgency fields + age band rendered in `Approvals.tsx`. `pytest 177 → 182` (+5 tests, K7 approved up front); frontend `tsc -b && vite build` clean. **Unverified:** the in-app multi-account walkthrough — same live-OIDC-deployment gap as S3/S4/S6. |
| 28 | [Hosted Webhook PR-Review HITL Gate](phase-b/28-hosted-webhook-hitl-gate/spec-plan.md) | ✅ **Built 2026-08-31** (unit **R11**) — `tasks/01` + `tasks/02` · pytest **272 → 280** (+8, K7 granted). Mode A + Mode B. [ADR 0064](../../decisions/0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md) (product shape: gate governs the outward PR signal, posts one comment on the human decision, never blocks merge) + VD1–VD8. The hosted `impact-pr` worker job runs PU → CIA then `cli.cmd_impact_pr` opens a pending `pr_review` `approvals` row (unassigned, assessment in `patch_data`) and completes the run `success` — **no PR comment**; `_approve_pr_review` / the `pr_review` reject branch enqueue `agent-cli impact-pr-publish --decision {approve,reject}` → `pipeline.run_model_b_pr_publish` posts the one sticky comment (approve = assessment under an approved header; reject = ADR 0013 blocking comment + reason). `create_pr_review_approval` both backends; **no Alembic migration**; no Check Run / commit status / merge block. **Unverified:** a live cloud PR delivery end-to-end — no deployed receiver yet (unit R1 `tasks/03`); the `tenant_id` ↔ hosted `org_id` gap (unit P7) — a gate whose tenant has no hosted org is created but invisible. |
| 29 | [Provider-agnostic Repository Access & Local-first Onboarding](phase-b/29-provider-agnostic-repo-access/spec-plan.md) | ✅ **Built 2026-09-01** (unit **X3**) — stream `deployment` · [ADR 0070](../../decisions/0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md). **UNIT X3 COMPLETE — all three task files built, X1 unblocked.** `tasks/01` (URL validation + redaction) and `tasks/02` (credential dispatch + `GIT_ASKPASS`) built 2026-09-01; `tasks/03` (local-first default, the shared onboard/reindex gate, HTTP onboarding-state reporting + fail-open spool, `--repo-path`/`agent-cli onboard`, push-webhook-vs-local, and Step 8 — `RepoOnboarder` split into `materialize`/`_finish` so the hosted clone/index/docs-bridge span runs inside `agent_core/sandbox.py`, derivation after, unsandboxed) built the same day. pytest 312→341 across all three tasks. Not verified: a live private-repo clone against a real GitHub/ADO account (no provider credentials in the build environment — the unit's done-condition is verified by construction + unit tests instead), and the Postgres migration roundtrip (no PG instance available). |
| 30 | [Customer-granted Cloud Access](phase-b/30-customer-granted-cloud-access/spec-plan.md) | ❌ **Not built** — decisions closed 2026-09-02, **amended 2026-09-03**; ready to schedule · unit R12 · stream `deployment` · [ADR 0078](../../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md) + [ADR 0079](../../decisions/0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md) + [ADR 0080](../../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md), VD1–VD9 + VD6a. Five task files in dependency order; `tasks/01` (issuer + grant record) gates the other four. Test baseline at close of Mode A: **377 passed** (2026-09-01). |

## Phase C — Docs↔Code Bridge

| # | Spec | Status |
|---|------|--------|
| 01 | [Docs↔Code Bridge Index](phase-c/01-docs-bridge-index/spec-plan.md) | ✅ **Built 2026-08-16** — a join table, not a second graph |
| 02 | [Relevance-Filtered Doc Context](phase-c/02-relevance-filtered-context/spec-plan.md) | ✅ **Built 2026-08-16** — falls back to unfiltered when un-indexed |
| 03 | [Docs Sync Hooks](phase-c/03-docs-sync-hooks/spec-plan.md) | ✅ **Built** — `scripts/hooks/`; applies to this repo, not to onboarded target repos |

## Phase D — Product Surfaces

The human-facing product as one platform with three surfaces: a hosted web app you sign into,
a VS Code extension rendering the same entity model, and a notification channel an approval can
be actioned from. Per [ADR 0014](../../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md);
roadmap in [phase-d-product-surfaces.md](../../archive/roadmap/phase-d-product-surfaces.md).

**Phase D no longer exists as a phase (2026-08-28).** ADR 0014's product claim — one platform, three
surfaces — stands; its "sequenced ahead of Phases 2, 3 and 4" framing is retired with the phase model
([ADR 0041](../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md), which
closes [open question #20](../../vision/open-questions.md)). Eight of the ten specs below are built or
feature-complete; unit **D1** (`phase-d/10`) is **complete — all three task files built and verified
2026-08-29 (`145 passed`)**; unit **P5** (`phase-d/09`, Mode B — `tasks/03`, the session-open trigger;
[ADR 0049](../../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md);
under active development in a separate session as of 2026-08-29) have work left. They have no
residual claim to be built together or first.

Scope here is **feature and workflow, not visual design**.

*D1 — identity*

| # | Spec | Status |
|---|------|--------|
| 01 | [Accounts, Organizations & Repo Connections](phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md) | ✅ **Built 2026-08-23** — all three tasks complete (see [docs/status/phase-d-implementation-log.md](../../status/phase-d-implementation-log.md) for the four dated session entries and what each verified). The Settings screens (task 03 step 3) sit under a flat nav link, not the four-location shell — [phase-d/04](phase-d/04-workspace-shell-and-navigation/spec-plan.md) is what builds that shell and has not been scheduled yet. |
| 02 | [Agent Registry & Capability Card](phase-d/02-agent-registry-and-capability-card/spec-plan.md) | ✅ **Built 2026-08-23** — task 01 complete, all Evaluation Criteria verified; see [phase-d-implementation-log.md](../../status/phase-d-implementation-log.md) |
| 03 | [Actor Chain & Attribution Trail](phase-d/03-actor-chain-and-attribution/spec-plan.md) | ✅ **Built 2026-08-23** — see [phase-d-implementation-log.md](../../status/phase-d-implementation-log.md) |

*D2 — the surface*

| # | Spec | Status |
|---|------|--------|
| 04 | [Workspace Shell & Navigation Model](phase-d/04-workspace-shell-and-navigation/spec-plan.md) | ✅ **Built 2026-08-23** — the entity model and the four locations both surfaces render |
| 05 | [Command Center — Multi-Run Fleet View](phase-d/05-command-center-fleet-view/spec-plan.md) | ✅ **Built 2026-08-26** (unit **P3**) — decisions closed 2026-08-24; `tasks/01` (backend: unified feed) and `tasks/02` (sessions 2a and 2b: SSE transport + fleet view page replacing `Dashboard`+`RunList`, row controls, persisted view state, command palette) all implemented 2026-08-24; build/typecheck/pytest verified at the time. The four live-browser Evaluation Criteria that two prior sessions had to defer (no browser-automation tool available) were verified 2026-08-26 by bootstrapping Playwright (Python package, pointed at the host's existing `google-chrome-stable`, isolated in a scratch venv — not added to project deps) against a real `agent-cli serve` process on a fresh SQLite DB: SSE-driven row updates with no manual reload (and the documented polling fallback when `EventSource` is forced closed client-side), pause/ resume working from row controls, cancel gated behind an actual `window.confirm()` (dismiss leaves the job un-cancelled, accept moves it to History), filter/grouping state and scroll position both surviving a real page reload via the same URL, and ⌘K opening the command palette with working run/agent search and navigation. See [phase-d-implementation-log.md](../../status/phase-d-implementation-log.md)'s dated entry for the full method and per-criterion evidence. Spec complete, no open work. |
| 06 | [Onboarding & First-Run Experience](phase-d/06-onboarding-and-first-run/spec-plan.md) | ✅ **Built 2026-08-24** — task 01 (connect, ephemeral indexing, checklist, product-rules bootstrap) and task 02 (Feature Dossier schema, sequencing job, persona-gated ratification, dossier/ratification UI, webhook re-index, staleness indicator, next-steps handoffs) both built and verified |

*D3 — reach*

| # | Spec | Status |
|---|------|--------|
| 07 | [VS Code Surface Parity](phase-d/07-vscode-surface-parity/spec-plan.md) | ✅ **Built 2026-08-24** — `tasks/01`–`03` all done: sign-in/PAT session/status-bar count, approval inbox/actioning, in-flight runs, deep links, entry points beyond the palette |
| 08 | [Notification & Async Approval Surface](phase-d/08-notification-and-async-approval/spec-plan.md) | ✅ **Built 2026-08-24** (unit **P4**) — `tasks/01` (email routed per org member, notify-and-link only, D1) + `tasks/02` (digest scheduler, PR rejection write-back per [ADR 0013](../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md), notification-preferences UI) both built and verified; steps 5–6 (Slack app, signed callbacks) permanently out of scope per D1. Unit **P4 |
| 09 | [Session & Organizational Context Memory](phase-d/09-session-and-org-context-memory/spec-plan.md) | ✅ **Built 2026-08-30** (unit **P5**) — `tasks/01`+`tasks/02` built 2026-08-24 (D1–D6); `tasks/03` — the dossier-binding trigger (D7/D8) + two-stage digest (D9) + `AGENT_REPO_ROOT` seam (D10) — built and verified 2026-08-30 ([ADR 0049](../../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md)): `sessions.dossier_id`/`input_digest` (migration `0019`), `api_open_dossier` opens the bound session, the closing go/no-go gate closes it + writes the Stage-1 deterministic digest inline, and enqueues the input-gated `write-session-digest` Stage-2 job (fail-open). Greenfield / multi-dossier / ad-hoc sessions remain deferred (ADR 0049 §1). |

*D4 — the document layer (new specs, not part of the original Phase D)*

| # | Spec | Status |
|---|------|--------|
| 10 | [The Baseline Object & the `Section` Entity](phase-d/10-baseline-object-and-section-entity/spec-plan.md) | ✅ **Built 2026-08-29** (unit **D1**, `145 passed`) — [ADR 0047](../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md) + [ADR 0048](../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md). All three task files built and verified: `tasks/03` (`BaselineDeriver` + `input_digest` input-gate, Alembic `0017`/`0018`), `tasks/01` (schema, store, `POST /api/baseline/sections`, `agent-cli report-baseline`, incl. step 6a onboarding derivation of 01/03/12), `tasks/02` (dossier derivation of 11/10, the `section_ratification` gate + version-match guard + `409` on a stale gate, the `GET …/baseline[/{section}]` routes, the display-only `Settings.tsx::BaselinePanel`). Postgres + live-model stub-verified only. First link of the D1→D3 / D1→D4 / D1→D5 chains |
| 11 | [Correspondence Edges](phase-d/11-correspondence-edges/spec-plan.md) | ✅ **Built 2026-08-30** (unit **D2**) — tests `267` · Mode A + Mode B (`tasks/01`, Steps 1–8) both closed. Migration `0024`; `section_correspondence_edges` written in the runtime as a byproduct of baseline derivation, ingested on `POST /api/baseline/sections`, queryable both directions (forward + the reverse doc→code query phase-c/02 never built). Postgres + live-model onboarding unverified in-room. **D3 (`phase-d/12`) is now unblocked.** |
| 12 | [Staleness Propagation](phase-d/12-staleness-propagation/spec-plan.md) | ✅ **Built 2026-08-30** (unit **D3**) — tests `272` · Mode A + Mode B (`tasks/01`, Steps 1–8) both closed. Migration `0025`; the signed section text is snapshotted onto the ratification record, a deterministic `recompute_section_staleness` flags stale ratifications on a real version bump and opens a fresh gate per persona, `GET /api/approvals/{id}/delta` renders the prose diff + current artifacts, minimal SPA markers. Nothing enforces (ADR 0039). Postgres unverified in-room. **The D1 + D2 → D3 chain is now closed.** |
| 13 | [The Product Ontology & the Onboarding Interview](phase-d/13-product-ontology-and-onboarding-interview/spec-plan.md) | ✅ **Built 2026-09-01** (unit **D6**, `377 passed`) — decisions closed 2026-09-01 · stream `agent-context` · [ADR 0071](../../decisions/0071-the-product-ontology-is-an-authored-schema-the-onboarding-interview-is-llm-run.md) + [ADR 0077](../../decisions/0077-one-product-profile-per-org-auto-provisioned-org-is-the-product-boundary.md). `tasks/01` (Planned Scope 1–4) and `tasks/02` (Planned Scope 5–8) **built and verified 2026-09-01**. `tasks/03` (Planned Scope 9–10: admin checklist + progress surface, prerequisite surfacing, onboarding sequence, and — closing the `tasks/02` open item — one product profile per org auto-provisioned and wired into `cmd_onboard_repo`) **built and verified 2026-09-01**. `repo_connections` write-through for the `repo_urls` field remains deferred (Planned Scope row 7 🟡). SPA not live-browser verified (no browser automation in the build sandbox) — `npm run build` + `pytest` green. See `docs/status/phase-d-implementation-log.md` for all three entries. |
| 14 | [Release Sign-off](phase-d/14-release-signoff/spec-plan.md) | ✅ **Built 2026-09-01** (unit **D4**, `343 passed`) — stream `agent-context` · [ADR 0073](../../decisions/0073-release-evidence-attaches-to-a-ratification-gate-it-never-merges-into-the-sections-text.md), [ADR 0074](../../decisions/0074-a-section-ratification-gate-opened-for-a-persona-slot-is-gated-to-that-slots-holder.md). `tasks/01` implemented and verified — see [phase-d-implementation-log.md](../../status/phase-d-implementation-log.md), entry "phase-d/14 (unit D4), tasks/01". |
| 15 | [The Documentation Mirror](phase-d/15-documentation-mirror/spec-plan.md) | ✅ **Built 2026-09-01** (unit **D7**, `364 passed`) — [ADR 0075](../../decisions/0075-the-documentation-mirror-holds-a-durable-verbatim-copy-of-customer-docs-a-named-exception-to-adr-0015.md). Both task files built and verified 2026-09-01 — `tasks/01` (table, store, ingest, CLI report path, cascade delete), `tasks/02` (`RepoOnboarder` discovery wiring into `cmd_onboard_repo` + the sandboxed hosted path, the two `GET` read routes). See the phase-d implementation log. |
| 16 | [Vision Section for a Greenfield Product](phase-d/16-vision-section-for-greenfield/spec-plan.md) | ✅ **Built** — decisions closed 2026-09-01 · unit D5 · stream `agent-context` · [ADR 0076](../../decisions/0076-vision-sections-are-baseline-sections-rows-authored-not-derived.md). Two task files, both **built and verified 2026-09-01** — see the phase-d implementation log. |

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
| 01 | [Product Understanding Agent](phase-1/01-product-understanding-agent/spec-plan.md) | ✅ **Built** — deterministic context supplier for all six agents |
| 02 | [Change Impact Analysis Agent](phase-1/02-change-impact-agent/spec-plan.md) | ✅ **Built** — `agent_core/agents/change_impact.py` |
| 03 | [PR Impact Report (Case 1)](phase-1/03-pr-impact-report/spec-plan.md) | ✅ **Built** — local + Model A paths; Model B path see [07-serverless-webhook-adapters](phase-1/07-serverless-webhook-adapters/spec-plan.md) |
| 04 | [On-Demand IDE Check (Case 2)](phase-1/04-ide-on-demand-check/spec-plan.md) | ✅ **Built 2026-08-17** — `vscode_extension/`; not published to the Marketplace |
| 05 | [Deterministic Blast-Radius Score](phase-1/05-deterministic-blast-radius-score/spec-plan.md) | ✅ **Built 2026-08-16** — [ADR 0006](../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md) |
| 06 | [Detection Mode Toggle](phase-1/06-detection-mode-toggle/spec-plan.md) | ✅ **Built 2026-08-16** — coverage vs. precision |
| 07 | [Serverless Webhook Adapters (Model B)](phase-1/07-serverless-webhook-adapters/spec-plan.md) | ✅ **Built** — Azure, GCP and AWS adapters over two shared handlers, each cloud function exposing `POST /github-webhook` + `POST /ado-webhook` (unit R1 / [ADR 0058](../../decisions/0058-the-webhook-receiver-packages-as-one-function-per-cloud-with-multiple-routes.md); the ADO route + `agent-cli package-webhook` bundler built 2026-08-30, phase-b/19 `tasks/02` — live per-cloud deploy is that spec's `tasks/03`). Request-path blocking I/O removed 2026-08-30 (unit R3 / [ADR 0059](../../decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md), spec [phase-b/20](phase-b/20-webhook-request-path-deblocking/spec-plan.md)) |
| 08 | [Multi-Tenant Registry & Scope](phase-1/08-multi-tenant-registry/spec-plan.md) | ✅ **Built 2026-08-31** (unit **P7**, `312 passed`) — Mode A done ([ADR 0065](../../decisions/0065-the-hosted-org-is-the-tenant-runtime-routing-config-is-served-from-the-hosted-db.md) + VD1–VD6); all four task files implemented 2026-08-31 — hosted-DB `org_runtime_config` store + migration `0026` (`01`); `GET /api/runtime/tenant-config` + `TenantRegistry` dual-source (`02`); fail-loud load + `tenant_id ≡ org_id` validation (`03`); credential-free `GET /api/tenants` + onboarding sequence in `docs/status/deployment.md` (`04`); pytest 280 → 312. The hosted `org` is the tenant (`org_id ≡ tenant_id`); per-org runtime routing config moved off `config/tenants.json` into a hosted-DB store served over the API and cached per run (ADR 0015); the JSON file stays the local-dev / self-hosted fallback. Decision 3 (`approvals.tenant_id`) was closed by migration `0003` (phase-d/01). **Task 04 deviation:** the SPA tenant switcher was already shipped as the org switcher (`org_id ≡ tenant_id`, ADR 0018 `components/Nav.tsx`); no `RunList.tsx` free-text filter exists to replace. The GitHub-App-installation auto-provisioning flow (Planned Scope item 7) is a distinct future unit (ADR 0065 §4 / VD5). |

## Phase 2 — Specs & Code Generation (Cases 4 & 5)

Pulled forward into the wedge, scoped deliberately narrower than the original SaaS framing.

| # | Spec | Status |
|---|------|--------|
| 01 | [Feature Planning Agent](phase-2/01-feature-planning-agent/spec-plan.md) | ✅ **Built 2026-08-16** — scoped narrower than Case 4 as originally written |
| 02 | [Feature Build Agent](phase-2/02-feature-build-agent/spec-plan.md) | ✅ **Built 2026-08-16** — draft PR only, never merges |
| 03 | [Ticketing Intake](phase-2/03-ticketing-intake/spec-plan.md) | ✅ **Built 2026-08-24** — tasks 01–03 all done and verified; ADO Boards only, not wired to a deployed HTTP endpoint |
| 04 | [Spec Approval UI](phase-2/04-spec-approval-ui/spec-plan.md) | ✅ **Built 2026-08-24** — `feature_spec_build` approval type, approve-triggers-build via `enqueue_job`, inline spec/task-file renderer, approve/reject only |

## Phase 3 — Production Diagnostics & Remediation (Cases 3, 8, 9)

Cases 3 and 9's agents were pulled forward into the wedge; their live-ingestion triggers were not.
01, 02 and 05 are built; 03 is deferred and 04 is on hold.

| # | Spec | Status |
|---|------|--------|
| 01 | [Incident Learning Agent](phase-3/01-incident-learning-agent/spec-plan.md) | ✅ **Built** — `agent_core/agents/incident_learning.py`; local postmortems only |
| 02 | [Code Correction Agent](phase-3/02-code-correction-agent/spec-plan.md) | ✅ **Built** — tests gate the push, a human gates the merge |
| 03 | [Live Incident Ingestion](phase-3/03-incident-alert-ingestion/spec-plan.md) | ❌ **Not built** — deferred until a customer needs it — the agent exists, the live trigger does not |
| 04 | [Prod UX Error Digest (Case 8)](phase-3/04-frontend-error-digest/spec-plan.md) | ⏸ **On hold 2026-08-24** — Decision 1 closed 2026-08-24 (hold); decisions 2–6 not yet asked — reopening restarts Mode A at Decision 2. The scheduler half of its blocker was built by phase-4/03; the real-production-traffic half stands |
| 05 | [RCA → Policy Guardrail Flow](phase-3/05-policy-guardrail-flow/spec-plan.md) | ✅ **Built 2026-08-24** — `agent-cli propose-guardrail` + the guarded write path — the loop's feedback edge from RCA back into policy |
| 06 | [Observability Connector Family](phase-3/06-observability-connector-family/spec-plan.md) | ✅ **Built 2026-09-01** (unit **A6**, `377 passed`) — stream `agent-context` · [ADR 0068](../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md), [ADR 0072](../../decisions/0072-a6-ships-no-inbound-receiver-the-first-alert-route-is-a2.md). All four tasks built and verified 2026-09-01. `tasks/01` (`base.py` three types + `to_postmortem_dict`, frozen `query_observability` dispatch, Azure Monitor / App Insights KQL adapter, read-only grep test, `azure-observability` extra, `AzureEnvironment.log_analytics_workspace_id`). `tasks/02` (CloudWatch `filter_log_events` adapter, `aws` dispatch branch, `aws-observability` extra). `tasks/03` (GCP Error Reporting `gcp_errors.py` — `ErrorStatsServiceClient.list_events` adapter, `gcp` dispatch branch, `gcp-observability` extra). `tasks/04` (Supabase `supabase_logs.py` — one read-only parameterized `SELECT` via `psycopg`, `supabase` dispatch branch reusing the existing `supabase` extra, fixture + `_map_response`, family-wide read-only test finalized over all four adapters with an added SQL-mutation-statement check). Ships no inbound receiver (ADR 0072). |

## Phase 4 — Operational & Compliance Audits (Cases 6 & 7)

The shared scheduler blocker (03) is resolved. 01 and 03 are done; 02 is decision-complete for a
template-only slice, not yet built.

| # | Spec | Status |
|---|------|--------|
| 01 | [Compliance & Architecture Audit](phase-4/01-architecture-compliance-audit/spec-plan.md) | ✅ **Built 2026-08-25** — both tasks complete, see [phase-4-implementation-log.md](../../status/phase-4-implementation-log.md) |
| 02 | [Infra & Messaging Digest](phase-4/02-infra-health-digest/spec-plan.md) | ✅ **Built 2026-08-25** — Both tasks done 2026-08-25. Task 01 (template-only slice) and Task 02 (Azure live-query, presence/absence drift) built and verified same day. See [phase-4-implementation-log.md](../../status/phase-4-implementation-log.md) |
| 03 | [Scheduled Audit Runner](phase-4/03-scheduled-audit-runner/spec-plan.md) | ✅ **Built 2026-08-25** — all four tasks complete, see [phase-4-implementation-log.md](../../status/phase-4-implementation-log.md) |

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
