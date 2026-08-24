# Task 02: Approve Triggers the Build

**Spec:** [Spec Approval UI](../spec-plan.md) — Implementation Plan steps 4–5, Verified Decisions 2

---

## ⚠️ Before you start

- Depends on Task 01 (`FeatureSpecBuildApproval`, `create_feature_spec_build_approval`).
- Verified Decision 2 closed the enqueue-vs-inline question: submit via
  `enqueue_job("build", build_argv, org_id)` — the same function and call shape ADR 0024
  established for the ticketing webhook. Do not run the build inline.
- Read `approve_approval` and `_approve_patch_approval` fresh in `agent_monitoring/api.py` before
  writing code — their real signatures are `(conn, org_id, approval_id, resolved_by,
  actor_user_id=None)` and `(conn, approval, org_id, resolved_by)` respectively, not the line
  numbers this task file's earlier draft cited (those have moved). `approve_approval` already
  branches on `approval["type"]`; add `"feature_spec_build"` as a third branch alongside
  `"code_correction_patch"` and `DOSSIER_GATE_TYPES`.
- `org_id`/`resolved_by`/`actor_user_id` already arrive from the authenticated caller —
  `api_approve` (the route) resolves them from `Identity` via `Depends(require_csrf_header)`
  before calling `approve_approval`. Nothing new to wire for auth here.
- **`--task-file` is not in the approval's stored `build_argv_extra`** (Task 01, by design — the
  original `task.md` on disk can't be trusted to still hold this content by approval time). This
  task must write `task_file_content` to a fresh path before enqueueing.

---

## Steps

1. Add `_approve_feature_spec_approval(conn, approval, org_id, resolved_by)` to
   `agent_monitoring/api.py`, modelled on `_approve_patch_approval` but submitting via
   `enqueue_job` instead of acting inline.
2. Register it as a `type` branch in `approve_approval`.
3. Parse the approval's `patch_data` into `FeatureSpecBuildApproval`. Write `task_file_content` to
   `Path(repo_root) / "feature-plans" / "approved" / f"{approval['id']}.md"` (creating the
   `approved/` directory if needed) — a fresh, approval-scoped file, not a reuse of the original
   `task.md`.
4. Build `build_argv = ["--task-file", str(written_path)] + build_argv_extra` and call
   `enqueue_job("build", build_argv, org_id)`. Return as soon as the job is queued — do not wait
   for the build to finish.
5. `approvals` has no `job_id` column today (confirmed against the schema — `id, run_id, type,
   status, pr_url, reason, patch_data, created_at, resolved_at, tenant_id`). Add one via an
   Alembic migration (both backends, per ADR 0019) — an additive nullable `job_id TEXT`, following
   the precedent of migration `0003_tenant_scoping_backfill.py`'s style. Resolve the approval
   `approved` and record the resulting `job_id` on the row.
6. On `enqueue_job` failure, resolve with a distinct status (not `"approved"`) and a reason,
   following `_approve_patch_approval`'s failure handling line for line; mark the run failed.
7. Reject already works generically — confirm it captures a reason and builds nothing for this
   type too (no type-specific reject path needed).

---

## Evaluation Criteria

- Approving a pending `feature_spec` approval (authenticated) returns before any build work
  completes, with a `job_id` recorded on the resolved approval row.
- A fresh file exists at `feature-plans/approved/<approval_id>.md` under the approval's
  `repo_root`, containing exactly the approval's stored `task_file_content`.
- The queued job, once picked up by `JobWorkerPool`, runs `agent-cli build` with
  `--task-file <that fresh path>` plus every flag from `build_argv_extra`.
- Forcing `enqueue_job` to fail resolves the approval with a status other than `"approved"` and a
  reason, and the associated run is marked failed — not left pending.
- Rejecting a pending `feature_spec` approval with a reason resolves it `rejected`, persists the
  reason, and writes no file and submits no job.
- `uv run pytest` passes at the same or higher count than the recorded baseline.
