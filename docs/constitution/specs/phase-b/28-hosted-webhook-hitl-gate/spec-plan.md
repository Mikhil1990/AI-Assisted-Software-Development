# Spec Plan — Hosted Webhook PR-Review HITL Gate

**Unit:** [R11](../../../../roadmap/unit-catalog.md#r11--hosted-webhook-pr-review-hitl-gate--stream-deployment) · **Track R — Runtime & reach (Role A, the inbound receiver)** · **Stream:** `deployment`
**Status:** `built` · 2026-08-31 · unit R11 · `tasks/01` + `tasks/02` · pytest **272 → 280** (+8, K7 granted). Mode A + Mode B. [ADR 0064](../../../../decisions/0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md) (product shape: gate governs the outward PR signal, posts one comment on the human decision, never blocks merge) + VD1–VD8. The hosted `impact-pr` worker job runs PU → CIA then `cli.cmd_impact_pr` opens a pending `pr_review` `approvals` row (unassigned, assessment in `patch_data`) and completes the run `success` — **no PR comment**; `_approve_pr_review` / the `pr_review` reject branch enqueue `agent-cli impact-pr-publish --decision {approve,reject}` → `pipeline.run_model_b_pr_publish` posts the one sticky comment (approve = assessment under an approved header; reject = ADR 0013 blocking comment + reason). `create_pr_review_approval` both backends; **no Alembic migration**; no Check Run / commit status / merge block. **Unverified:** a live cloud PR delivery end-to-end — no deployed receiver yet (unit R1 `tasks/03`); the `tenant_id` ↔ hosted `org_id` gap (unit P7) — a gate whose tenant has no hosted org is created but invisible.

**Depends on / inherits:** [phase-1/07](../../phase-1/07-serverless-webhook-adapters/spec-plan.md) (the Model B PR path), [phase-b/09](../09-orchestrator-job-queue/spec-plan.md) (job queue + lifecycle), [phase-b/20](../20-webhook-request-path-deblocking/spec-plan.md) (`enqueue_webhook_job`), [phase-d/08](../../phase-d/08-notification-and-async-approval/spec-plan.md) (async approval + ADR 0013 rejection write-back), [phase-d/01](../../phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md) (hosted auth, org scoping).

---

## Start here

**What this spec does.** Turns the hosted GitHub-PR path from *analysis-and-report* into
*analysis-and-gate*, the shape [ADR 0012](../../../../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md)
decided in 2026-08 and [ADR 0026](../../../../decisions/0026-github-pr-webhook-enqueues-instead-of-running-inline.md)
named as the next piece.

1. The `impact-pr` worker job runs PU → CIA as it does today, then — **instead of posting the
   sticky PR comment** — writes a pending `approvals` row (`type = "pr_review"`) carrying the
   assessment, and completes the run `success`.
2. The row appears in the dashboard inbox, **unassigned, visible to every org member** (ADR 0064
   §4). Any member approves or rejects it.
3. The decision enqueues a small `impact-pr-publish` worker job that posts **one** sticky PR
   comment: on approve, the assessment under an approved header; on reject, the
   [ADR 0013](../../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md) blocking
   comment with the reason. **Nothing is posted to the PR before the decision.**
4. The platform **never blocks the merge** (ADR 0064 §3). An org that wants an unresolved/rejected
   review to gate a merge wires that itself (branch protection, label, practice).

**Why it exists.** [ADR 0064](../../../../decisions/0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md).
Two flows with different human contracts under one architecture — the local path gates, the
hosted path does not.

**The decisions are all closed** (§ Verified Decisions + ADR 0064). In particular:
- gate lives in the **worker** (`impact-pr` job), never the catcher (VD1; ADRs 0059/0060);
- new `approvals.type = "pr_review"`, assessment in the existing `patch_data` column, **no
  migration** (VD2);
- the decision enqueues a **follow-on `impact-pr-publish` job** to do the GitHub write — the
  request handler makes no GitHub call (VD3; ADR 0059);
- **GitHub PR path only** — push and ADO ticket are out of scope (VD4);
- the run completes `success` when it parks at the gate; the `approvals` row is the live object,
  mirroring `feature_spec_build` (VD5; ADR 0064 §1, agreed with the user 2026-08-31);
- **comment only** — no Check Run, no commit status, no merge block (VD6; ADR 0064 §2–3);
- **no timeout / no fallback to auto-posting** — an unactioned gate sits `pending` (VD7; ADR 0039).

| Task | Session ends with | Stream |
|---|---|---|
| [01 — the gate: worker parks, decision publishes](tasks/01-gate-worker-and-publish.md) | `run_model_b_pr_pipeline` creates a `pr_review` approval instead of commenting; `create_pr_review_approval` in both backends; `impact-pr-publish` action + `cmd_impact_pr_publish` + `run_model_b_pr_publish`; `approve_approval` / `reject_approval` `pr_review` branches enqueue it; tests. `uv run pytest` ≥ baseline. | `deployment` |
| [02 — doc + map reconciliation, Status flip](tasks/02-doc-and-map-reconcile.md) | `06-runtime-view.md` Scenario E/G, `11-risks…`, `not-built.md` rows, `map/01`/`map/03`/`map/05`, `phase-1/07` Functional Behavior all reconciled to analysis-and-gate; this Status line → `built`. | `deployment` |

**Test baseline:** record `uv sync --extra dev --extra monitoring && uv run pytest` before the
first edit. Expected **272 passed** (2026-08-31 HEAD, after units D2/D3 / phase-d/11–12). New
handler/route tests are in scope (K7 — asked and granted at synthesis); the count rises, surface
it.

**Migration note:** this spec adds **no Alembic revision**. The D2/D3 work took the schema to head
`0024`-era; a later session's `phase-d` migrations are unaffected. If synthesis discovers a column
is genuinely needed, **stop** and raise it — it changes the collision picture.

---

## Review Notes

Read these now, not at review time.

1. **The `impact-pr` job still completes `success`.** Parking at the gate is not a failure and not
   a new job status. The run is `success`, the `approvals` row is `pending`. This is the
   `feature_spec_build` precedent (`plan` job succeeds; the approval carries the state) —
   `agent_monitoring/api.py::_approve_feature_spec_build_approval`. Do **not** invent an
   `awaiting_approval` run or job state.
2. **Nothing is posted to the PR by `impact-pr`.** Delete the `upsert_sticky_pr_comment` call and
   the `comment_action` plumbing from `run_model_b_pr_pipeline`'s success path. If you find
   yourself keeping "post an informational comment now", re-read ADR 0064 §1 — that is the
   behaviour being removed.
3. **`reject_approval`'s generic fallthrough already posts an ADR 0013 blocking comment** via
   `_run_gh(["pr", "comment", …])`. That path uses the `gh` CLI and a `pr_url`. Model B has **no
   `gh` auth** in the worker and needs a GitHub App installation token. Add an explicit
   `approval["type"] == "pr_review"` branch **before** the generic fallthrough that enqueues
   `impact-pr-publish --decision reject` and records the reason — do not route `pr_review` through
   the `gh` path.
4. **The publish job re-derives everything from the approval payload.** `patch_data` JSON carries
   `{repo_full_name, pr_number, tenant_id, action, run_id, report}`. `cmd_impact_pr_publish` looks
   up the tenant via `TenantRegistry.lookup_by_tenant_id` (as `cmd_impact_pr` already does),
   exchanges the GitHub App token, and calls `upsert_sticky_pr_comment` once. It takes
   `--approval-id` and `--decision {approve,reject}` only.
5. **Approve resolves the approval before the publish job runs**, exactly like
   `_approve_feature_spec_build_approval`: `resolve_approval(status="approved", job_id=<publish
   job id>)`. If `enqueue_job` raises, mark the approval `enqueue_failed` and complete the run
   `failed` — same handling. A publish job that later fails is a visible failed job in Activity
   with captured stderr; the approval stays `approved`. This asymmetry is accepted (the
   `feature_spec_build` precedent) — note it, do not build a reconciliation loop.
6. **Unassigned means `persona = NULL`, `assigned_to = NULL`.** No `_HITL_ROWS` entry (this is not
   a persona gate). `list_approvals` already returns unassigned rows to every member; S5's
   `age_days` and urgency fields ride along for free via `SELECT *`.
7. **No merge block, no Check Run, no commit status.** If a step reaches for the GitHub Checks or
   Statuses API, stop — ADR 0064 §2 rules it out for v1.
8. **Scope is `run_model_b_pr_pipeline` only.** Do not touch `cmd_plan` / the ADO path, the push
   fan-out, `agent-cli review` (Model A on-demand), or the `PRReviewAgent`.

---

## Problem

Scenario E in [06-runtime-view.md](../../../../architecture/06-runtime-view.md) — the hosted
webhook path — runs the same PU → CIA pipeline as a local run but posts a sticky PR comment and
records a run with **no human waiting in a dashboard**.
[ADR 0012](../../../../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md) decided
this must change; [ADR 0026](../../../../decisions/0026-github-pr-webhook-enqueues-instead-of-running-inline.md)
moved the run onto the job queue (so it is now visible in Fleet View / the inbox's activity feed)
but explicitly deferred the gate: *"Building it will mean the `impact-pr` job creates a pending
`approvals` row and pauses before any future patch/push step."* Model B has no patch/push step, so
[ADR 0064](../../../../decisions/0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md)
re-aimed the gate at the outward PR signal: post nothing until a human decides.

The auth prerequisite ADR 0012 named is built (phase-d/01). The queue-and-visibility prerequisite
is built (ADR 0026). This unit is the gate itself.

---

## Existing System Fit

| Reuse | Where | For |
|---|---|---|
| `run_model_b_pr_pipeline` | `agent_core/pipeline.py` | The PU → CIA run; its tail (`upsert_sticky_pr_comment` + `complete_run`) is what changes |
| `cmd_impact_pr` / `impact-pr` parser | `agent_core/cli.py` (~L806, ~L3560) | The worker entry point; `impact-pr-publish` sits beside it, same `--tenant-id` re-derivation |
| `TenantRegistry.lookup_by_tenant_id` | `agent_core/models/tenant*.py` | Re-derive the tenant in the publish job (already used by `cmd_impact_pr`) |
| `get_installation_token` / `upsert_sticky_pr_comment` | `agent_core/integrations/github_app.py` / `github_api.py` | The one GitHub write, in the publish job |
| `_patch_approval_sink` pattern (`monitoring_db.get_connection()` + `create_*_approval` + `notify_approval_created`) | `agent_core/cli.py:71` | How a worker job creates an approval row |
| `create_patch_approval(conn, run_id, patch_data_json)` | `db_sqlite.py` / `db_postgres.py` | The shape `create_pr_review_approval` copies (type + `patch_data` JSON, no new columns) |
| `_approve_feature_spec_build_approval` | `agent_monitoring/api.py:576` | The exact template for "resolve the approval, `enqueue_job`, handle `enqueue_failed`" |
| `approve_approval` / `reject_approval` type dispatch | `agent_monitoring/api.py:833` / `:861` | Where the `pr_review` branches go |
| `reject_approval` generic ADR 0013 comment block | `agent_monitoring/api.py:904` | The blocking-comment text to reuse (rendered by the publish job, not `gh`) |
| `AgentHistoryEngine.start_run` / `complete_run` | `agent_monitoring/history.py` | Unchanged — run still starts and completes `success` |
| `list_approvals` / inbox / S5 `age_days` | `agent_monitoring/api.py`, `Approvals.tsx` | The unassigned `pr_review` row renders with no SPA change |

---

## Functional Behavior

1. **PR event → `impact-pr` job** (unchanged): catcher validates, filters, resolves tenant,
   `enqueue_webhook_job("impact-pr", argv, org_id=tenant_id)`.
2. **`impact-pr` worker job:** exchange GitHub App token, fetch diff, run PU → CIA → `report`.
   Then: open a monitoring-DB connection, `create_pr_review_approval(conn, run_id, pr_url,
   json.dumps({repo_full_name, pr_number, tenant_id, action, run_id, report}))`,
   `notify_approval_created("pr_review", run_id, detail=…)`, `complete_run(status="success")`.
   **No PR comment.** Empty-diff / no-modified-files short-circuits exactly as today (run
   `skipped`, no approval).
3. **Inbox:** `GET /api/approvals` returns the `pr_review` row (`persona`/`assigned_to` null,
   `age_days` + urgency fields present). Any org member sees it.
4. **`POST /api/approvals/{id}/approve`:** `pr_review` branch → `resolve_approval(status="approved",
   job_id=<id>)`, `enqueue_job("impact-pr-publish", ["--approval-id", id, "--decision",
   "approve"], org_id)`. `enqueue_failed` handled as `_approve_feature_spec_build_approval` does.
5. **`POST /api/approvals/{id}/reject`** (reason required — existing `400`): `pr_review` branch →
   `resolve_approval(status="rejected", reason=…)`, `record_run_complete(run_id,
   status="rejected")`, `enqueue_job("impact-pr-publish", ["--approval-id", id, "--decision",
   "reject"], org_id)`.
6. **`impact-pr-publish` worker job:** load the approval, parse `patch_data`, re-derive tenant,
   exchange token, `upsert_sticky_pr_comment(...)` once — approve: `report` under
   `"## ✅ Change Impact — reviewed and approved"`; reject: the ADR 0013 blocking block + reason,
   then `report`. Exits non-zero (visible failed job) on any GitHub error.
7. **No decision:** the row stays `pending` forever; S5 aging bands surface it. Nothing posts.

---

## API Contract

**No new routes. No changed route shapes.** `POST /api/approvals/{id}/approve` and
`/reject` gain internal handling for `type == "pr_review"`; their request/response bodies,
status codes (`reject` still `400` on an empty reason), and auth are unchanged.

`GET /api/approvals` / `GET /api/approvals/{id}` return the `pr_review` row with the standard
approval shape (`persona: null`, `assigned_to: null`, `patch_data` carrying the review JSON,
`age_days`, urgency fields).

New **worker-facing** `agent-cli` surface (enqueued only, never an operator command, takes no
credentials of its own): `impact-pr-publish --approval-id <id> --decision {approve,reject}`.

---

## Data Changes

**None.** New `approvals.type` value `"pr_review"` (the column is free text). The review
assessment is stored in the existing `approvals.patch_data` column as JSON — the
`create_patch_approval` precedent ([map/04](../../../../constitution/product/map/04-data-contracts.md)
§4, `patch_data` = "the worker's resume point"). No new column, **no Alembic revision**, no backfill.

---

## Infra / Operational Requirements

- The `impact-pr` and `impact-pr-publish` jobs run in the **hosted** worker (ADR 0060), which
  already has monitoring-DB access and the GitHub App credentials via `SecretResolver` /
  `TenantEnvironment`. The customer-cloud catcher is unchanged.
- The `impact-pr` job's `org_id` is the Model B `tenant_id`. If that does not correspond to a real
  hosted `org_id` (the **P7** gap, [ADR 0026](../../../../decisions/0026-github-pr-webhook-enqueues-instead-of-running-inline.md)),
  the gate is created but no member's inbox shows it. R11 does **not** wait on P7 (ADR 0064
  consequences); the assumption is recorded in Risks.

---

## Risks

| Assumption / risk | Handling |
|---|---|
| A current Model B run now posts nothing to the PR until a human acts. | Deliberate (ADR 0012 / ADR 0064 §1). Safe — no external org connected (ADR 0033). Called out in ADR 0064 and `not-built.md`. |
| Model B `tenant_id` ≠ hosted `org_id` (P7). | Gate still created; assessment preserved in the run record + approval payload. R11 notes the dependency, does not block on it. |
| Publish job fails after the approval is `approved` → PR has no comment though the inbox says approved. | Accepted asymmetry (the `feature_spec_build` precedent). The failed publish job is visible in Activity with stderr; a member can re-trigger by re-approving is **not** built — a follow-up may add a retry. Noted, not solved. |
| Someone merges the PR in GitHub while the gate is `pending`. | Harmless (ADR 0064 §5) — the platform never claimed merge authority. The gate can still be resolved (posts a late comment) or left. |
| `patch_data` JSON is large (full CIA report). | Same size class as `code_correction_patch` payloads already stored there. No new limit. |

---

## Implementation Plan

| # | Step | Task |
|---|---|---|
| 1 | `db_sqlite.py` + `db_postgres.py`: `create_pr_review_approval(conn, run_id, pr_url, review_data_json) -> str` — `INSERT` with `type='pr_review'`, `pr_url`, `patch_data=review_data_json`, `persona=NULL`, `assigned_to=NULL` (copy `create_patch_approval`). Re-export from both `db.py` blocks. | 01 |
| 2 | `agent_core/pipeline.py::run_model_b_pr_pipeline`: replace the `upsert_sticky_pr_comment` + `comment_action` tail with `create_pr_review_approval(...)` + `notify_approval_created("pr_review", …)`; `complete_run(status="success", report=report)` (drop `comment_action`). Return `{"status": "queued_for_review", "approval_id": …, "run_id": …}`. Empty-diff path unchanged. | 01 |
| 3 | `agent_core/cli.py`: `cmd_impact_pr_publish(args)` + `run_model_b_pr_publish(...)` in `pipeline.py` — load approval (`monitoring_db.get_approval` needs `org_id`; thread `--tenant-id` or read it from `patch_data`), parse payload, `lookup_by_tenant_id`, `get_installation_token`, `upsert_sticky_pr_comment` once with the approve/reject body. Non-zero exit on GitHub error. `add_parser("impact-pr-publish")` with `--approval-id` (required) + `--decision` (`choices=["approve","reject"]`, required). | 01 |
| 4 | `agent_monitoring/api.py::approve_approval`: `if approval["type"] == "pr_review": return _approve_pr_review(...)`. `_approve_pr_review` mirrors `_approve_feature_spec_build_approval` — `enqueue_job("impact-pr-publish", ["--approval-id", approval["id"], "--decision", "approve"], org_id)`, `resolve_approval(status="approved", job_id=…)`, `enqueue_failed` handling. | 01 |
| 5 | `agent_monitoring/api.py::reject_approval`: add `"pr_review"` to the early explicit-branch group **or** a dedicated branch **before** the generic `gh pr comment` fallthrough — `resolve_approval(status="rejected", reason=…)`, `record_run_complete(run_id, "rejected", …)`, `enqueue_job("impact-pr-publish", […, "--decision", "reject"], org_id)`. **Not** the `_run_gh` path. | 01 |
| 6 | `agent_monitoring/notifications.py`: ensure `"pr_review"` is an accepted approval kind for `notify_approval_created` (add to whatever type map / copy table it keys on). | 01 |
| 7 | Tests (K7 — granted at synthesis). `tests/` — `run_model_b_pr_pipeline` creates a `pending` `pr_review` approval and posts **no** comment (stub `upsert_sticky_pr_comment`, assert not called); approve → approval `approved` + one `impact-pr-publish` job enqueued with `--decision approve`; reject with reason → `rejected` + job with `--decision reject`; reject without reason → `400`; `run_model_b_pr_publish` approve/reject each call `upsert_sticky_pr_comment` once with the right header; `enqueue_failed` path. | 01 |
| 8 | `06-runtime-view.md` Scenario E rewritten to analysis-and-gate; Scenario G note (rejection reaches the PR) updated for the Model B mechanism; `11-risks-and-technical-debt.md` "two human contracts" entry closed. | 02 |
| 9 | `not-built.md` rows 44 + 87 (hosted webhook HITL gate) struck as built, dated; `direction-wedge.md` already carries the Mode A entry — add the build entry at close. | 02 |
| 10 | `map/01-feature-map.md` (F-row for the Model B PR path → gate), `map/03-runtime-flows.md` (Scenario E flow), `map/05-surface-map.md` (§1 `impact-pr-publish` row; §6.1 note the gate); `phase-1/07` Functional Behavior + scope rows for the PR path. | 02 |
| 11 | `docs/status/phase-b-implementation-log.md` + `docs/status/deployment.md` dated entries; flip this Status line to `built`; `uv run python scripts/spec_status_rollup.py --check` clean. | 02 |

---

## Decisions Required Before Implementation

**All answered** — [ADR 0064](../../../../decisions/0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md)
carries the product shape; the rest are implementation-shape Verified Decisions below (mostly
forced by ADRs 0059/0060 and the `feature_spec_build` precedent, no new seam). Kept for the
record; every row struck.

| # | Decision | Resolution |
|---|---|---|
| 1 | ~~Gate in the catcher (enqueue step) or the worker?~~ | **RESOLVED** — worker (`impact-pr` job); the catcher has no DB (VD1; ADRs 0059/0060) |
| 2 | ~~What is the pending row's type and payload?~~ | **RESOLVED** — `type="pr_review"`, assessment JSON in `patch_data`, no migration (VD2) |
| 3 | ~~Does approve act inline or via a follow-on job?~~ | **RESOLVED** — follow-on `impact-pr-publish` worker job; no GitHub call in the request path (VD3; ADR 0059) |
| 4 | ~~Does the gate cover push and ADO ticket paths too?~~ | **RESOLVED** — GitHub PR path only (VD4; ADR 0064) |
| 5 | ~~Who is the gate assigned to?~~ | **RESOLVED** — nobody; unassigned, every org member may resolve (ADR 0064 §4) |
| 6 | ~~What does the decision write back to the PR?~~ | **RESOLVED** — one sticky comment; approve = assessment, reject = ADR 0013 blocking comment + reason; no Check/status/merge-block (VD6; ADR 0064 §2–3) |
| 7 | ~~Behaviour with no approver?~~ | **RESOLVED** — sits `pending`; no timeout, no auto-post fallback (VD7; ADR 0039) |
| 8 | ~~Run/job state while parked at the gate?~~ | **RESOLVED** — run completes `success`; the approval is the live object (VD5; user, 2026-08-31) |

---

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|-------------|------|
| VD1 | **The gate is created by the `impact-pr` worker job, not the catcher.** The customer-cloud catcher only authenticates / parses / filters / resolves-tenant / enqueues (ADR 0059) and has no monitoring-DB access (ADR 0060). The worker runs PU → CIA, then `create_pr_review_approval` + `notify_approval_created` + `complete_run(success)`. | ADRs 0059, 0060; `_patch_approval_sink` precedent | 2026-08-31 |
| VD2 | **New `approvals.type = "pr_review"`; the CIA assessment is stored as JSON in the existing `approvals.patch_data` column.** No new column, **no Alembic revision** (so no collision with the D2/D3 migrations), no backfill. Mirrors `create_patch_approval`. Payload: `{repo_full_name, pr_number, tenant_id, action, run_id, report}`. | `create_patch_approval` / `map/04` §4 `patch_data` contract | 2026-08-31 |
| VD3 | **The decision enqueues a follow-on `impact-pr-publish` worker job** (`--approval-id`, `--decision {approve,reject}`) that does the single GitHub write. The API request handler makes no GitHub call — token exchange stays in the worker. Mirrors `_approve_feature_spec_build_approval` → `enqueue_job`. | ADR 0059; `_approve_feature_spec_build_approval` | 2026-08-31 |
| VD4 | **Scope is the GitHub PR path (`run_model_b_pr_pipeline`) only.** Push → reindex (no decision). ADO ticket → `plan`, whose output already feeds `feature_spec_build` (phase-2/04). `agent-cli review` (Model A on-demand) and `PRReviewAgent` are untouched. | ADRs 0012 / 0026 / 0064; phase-2/04 | 2026-08-31 |
| VD5 | **The `impact-pr` run completes `success` when it parks at the gate; the `approvals` row is the live object.** No `awaiting_approval` run or job status is invented — the `feature_spec_build` precedent (`plan` succeeds, the approval carries the state). | User (agreed with the recommendation), 2026-08-31; `_approve_feature_spec_build_approval` | 2026-08-31 |
| VD6 | **The decision writes exactly one sticky PR comment, and nothing else.** Approve = the assessment under an approved header; reject = the ADR 0013 blocking comment + reason, assessment below. No GitHub Check Run, no commit status, no review-API "request changes", no merge block. An org enforces on its own side if it wants to. | ADR 0064 §2–3; user (Q1, 2026-08-31) | 2026-08-31 |
| VD7 | **A gate nobody actions sits `pending` indefinitely.** No timeout, no escalation, no auto-resolution, and **no fallback to auto-posting the comment**. S5's aging bands surface the wait. A human acting natively in GitHub instead is harmless and leaves the gate `pending`. | ADR 0039; user (Q3, 2026-08-31) | 2026-08-31 |
| VD8 | **The gate row is unassigned** (`persona = NULL`, `assigned_to = NULL`); no `_HITL_ROWS` entry. Every org member may approve/reject from the inbox (ADR 0045 §2). Per-persona routing of a PR review is a later unit if an org asks. | ADR 0064 §4; ADR 0045 §2; user (Q2, 2026-08-31) | 2026-08-31 |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Anti-bloat** | One store helper (`create_pr_review_approval`), one changed pipeline tail, one new worker subcommand, two `approve`/`reject` branches. No new table, no migration, no new route, no new service or queue. |
| **[ADR 0059](../../../../decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md)** | Every GitHub call stays in a worker job. The catcher and the API request handler make none. |
| **[ADR 0006](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md)** | The deterministic CIA block still rides in the assessment as assembled by the existing pipeline; the gate does not blend or re-narrate it. |
| **HITL model** | Approve/reject is a human write against a pending item; no agent decides, no automation resolves. The platform surfaces the decision and never enforces the merge ([ADR 0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)). |
| **Storage seam ([ADR 0007](../../../../decisions/0007-storage-backend-router.md))** | `create_pr_review_approval` paired across both backends, re-exported from `db.py`; no direct SQL in `api.py` or `pipeline.py`. |
| **Verification** | Done-conditions are `pytest` + TestClient status codes + "was `upsert_sticky_pr_comment` called" assertions — external signal only. |

---

## Success Criteria

- [x] `uv run pytest` baseline recorded (272) and reported after (**280**)
- [x] A Model B PR event's `impact-pr` job creates a `pending` `approvals` row `type="pr_review"` (`persona`/`assigned_to` null, `patch_data` carrying the assessment) and **posts no PR comment** — `test_impact_pr_parks_at_gate_and_posts_no_comment` stubs `upsert_sticky_pr_comment` and asserts zero calls
- [x] The `impact-pr` run completes `status="success"`; no `awaiting_approval` state anywhere
- [x] `POST /api/approvals/{id}/approve` on the row → approval `approved`, exactly one `impact-pr-publish` job enqueued with `--decision approve` (`test_approve_pr_review_enqueues_publish_job`)
- [x] `POST /api/approvals/{id}/reject` with a reason → approval `rejected`, run `rejected`, one `impact-pr-publish` job with `--decision reject`; empty reason → `400` (`test_reject_pr_review_*`)
- [x] `run_model_b_pr_publish` calls `upsert_sticky_pr_comment` exactly once — approve body = approved header + assessment; reject body = ADR 0013 blocking text + reason + assessment (`test_run_model_b_pr_publish_*`)
- [x] No Alembic revision added; `alembic heads` unchanged (still `0025_approval_staleness`)
- [x] No GitHub Check Run / commit status / merge-block code anywhere in the diff (`git diff | grep -iE 'check.run|/statuses/'` → only ADR prose)
- [x] `06-runtime-view.md` Scenario E + G, `11-risks…`, `not-built.md` rows 44 + 87, `map/01`/`map/03`/`map/04`/`map/05`, `phase-1/07` all reconciled to analysis-and-gate
- [x] `scripts/spec_status_rollup.py --check` clean; this Status line `built`
