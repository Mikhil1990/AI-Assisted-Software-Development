# Task 01: `feature_spec_build` Approval Type

**Spec:** [Spec Approval UI](../spec-plan.md) — Implementation Plan steps 1–3, Verified Decisions 1

---

## ⚠️ Before you start

- **The approval-reading side, not creation, is where Verified Decision 1 (auth) bites.**
  `cmd_plan` is a CLI/queued-job action, not an HTTP request — it has no session to check. The
  routes this new type flows through (`GET /api/approvals`, `POST .../approve`,
  `POST .../reject`) already resolve the caller through phase-d/01's `Identity` dependency
  generically (`agent_monitoring/api.py`'s `get_identity`/`require_csrf_header`) — confirm that's
  still true, but there is no new auth wiring to add for a free-text `type` value.
- `approvals.type` is free text and `patch_data` is untyped JSON — no migration is needed to add
  this type. Do not add one.
- Verify the current signatures before writing code — `create_patch_approval`,
  `approve_approval`, and `notify_approval_created` have all changed since this spec's Payload
  Shape section was first drafted (now `org_id`/`resolved_by`/`actor_user_id`-aware). Read them
  fresh rather than trusting this task file's prose for exact call shapes.
- **The type value is `feature_spec_build`, not `feature_spec`.** `"feature_spec"` is already
  taken — `DOSSIER_GATE_TYPES` in `agent_monitoring/api.py` uses it for the Feature Dossier's PM
  ratification gate on section 03 (`_open_dossier_scope_and_spec_gates`, ADR 0022), same persona
  (`product_manager`), completely different mechanism (`_approve_dossier_gate`, no `build_argv`,
  no build). Reusing the string would silently misroute both types through the wrong handler.
  This was caught and fixed during this same implementation session — grep for `"feature_spec"`
  before adding anything new here to confirm the collision hasn't crept back.

---

## Steps

1. Add a `FeatureSpecBuildApproval` model to `agent_core/context/context_bus.py` with the fields in
   the spec's **Payload Shape** section (`spec_markdown`, `task_file_content`, `repo_root`,
   `request_summary`, `build_argv_extra`), beside the existing `FeaturePlanResult`. Note
   `task_file_content` is singular — `FeaturePlanResult.task_file` is one file, not an array.
2. Add `create_feature_spec_build_approval(conn, run_id, spec_json)` to both `agent_monitoring/db_sqlite.py`
   and `agent_monitoring/db_postgres.py`, copying `create_patch_approval`'s shape exactly.
3. **The approval is created in `cmd_plan` (`agent_core/cli.py`), not inside
   `FeaturePlanningAgent`.** Agents stay pure (`execute(context)` only); DB/approval creation is
   the CLI command's job — this is exactly the pattern `cmd_build` already uses for
   `feature_build_pr` (created unconditionally when `result.status == "proposed"` and a PR
   exists). In `cmd_plan`, after `spec_path`/`task_path` are written and `result.status ==
   "planned"`, unconditionally create a `feature_spec_build` approval carrying `result.spec_plan`,
   `task_file_text` (the version with the ticket marker appended, if present — the same text
   already written to `task_path`), `str(repo_root)`, a short `request_summary` (e.g. the first
   line of `feature_request`), and `build_argv_extra = ["--repo-path", str(repo_root)]`.
4. Do not populate `--task-file` here — Task 02 writes the stored content fresh at approval time
   and adds that flag itself (see the spec's Payload Shape section for why).
5. Call `notify_approval_created("feature_spec_build", run_id, conn=conn, org_id=..., approval_id=...)`,
   matching the signature `notify_approval_created` actually has today (`agent_monitoring/notifications.py`).

---

## Evaluation Criteria

- `FeatureSpecBuildApproval` round-trips through `model_dump_json()` / `model_validate_json()` with no
  field loss.
- `create_feature_spec_build_approval` exists in both `db_sqlite.py` and `db_postgres.py` with matching
  signatures, mirroring `create_patch_approval`.
- Running `agent-cli plan` end-to-end on a fixture request (`status == "planned"`) leaves exactly
  one pending `feature_spec_build` approval row, with `task_file_content` matching the text written to
  `task_path` (ticket marker included, if present) and `build_argv_extra` containing
  `--repo-path`. A `needs_clarification` result creates no approval.
- `GET /api/approvals?status=pending` (authenticated) returns the new row; the same call without a
  valid session returns `401`/`403`, not the row.
- `uv run pytest` passes at the same or higher count than the recorded baseline.
