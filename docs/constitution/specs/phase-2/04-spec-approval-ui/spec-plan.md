# Spec Plan: Spec Approval UI ("Approve and Build")

**Phase:** 2 — AI-Powered Specs & Code Generation
**Case:** 4 — the approval half the wedge deliberately skipped
**Depends on:** [01-feature-planning-agent](../01-feature-planning-agent/spec-plan.md), [phase-b/03-approval-inbox](../../phase-b/03-approval-inbox/spec-plan.md)
**Status:** `built` · 2026-08-24 · `feature_spec_build` approval type, approve-triggers-build via `enqueue_job`, inline spec/task-file renderer, approve/reject only

**Where this screen goes:** [phase-d/04](../../phase-d/04-workspace-shell-and-navigation/spec-plan.md)'s
extension rule — a `feature_spec_build` approval type in **Inbox**, not a fifth top-level location.

---

## ⚠️ Start here — how to run this spec

**Do not implement from this page.** It is the contract. The work is in
[`tasks/`](tasks/), in order, and **each task file opens with its own
"Before you start" block naming what to settle before the first edit.** Read that block first.

| Order | Task | Settle before starting |
|---|---|---|
| 1 | [01 — `feature_spec_build` Approval Type](tasks/01-feature-spec-approval-type.md) | ✅ **Done 2026-08-24.** `FeatureSpecBuildApproval` model, `create_feature_spec_build_approval` (both backends + `db.py` router), created unconditionally by `cmd_plan` on a `planned` result, verified against a live `agent-cli plan` run |
| 2 | [02 — Approve Triggers the Build](tasks/02-approve-triggers-build.md) | ✅ **Done 2026-08-24.** `_approve_feature_spec_build_approval` submits via `enqueue_job("build", ...)`, matching ADR 0024's call shape; `approvals.job_id` added (migration `0011`); reject given its own no-PR branch (shared with `code_correction_patch`) since the task file's claim that reject "already works generically" was stale — the generic fallthrough assumes a `pr_url`, which this type doesn't have |
| 3 | [03 — Spec Renderer, Approve/Reject Only](tasks/03-spec-renderer.md) | ✅ **Done 2026-08-24.** `Approvals.tsx` renders `spec_markdown` and `task_file_content` inline for `feature_spec_build`; no edit affordance; the inbox route is already gated by `App.tsx`'s identity boot (401 → sign-in), so no separate auth change was needed |

---

## Problem

Case 4 ends with a PM reading a generated spec and clicking "Approve and Build." Today the
handoff from planning to build is a human running `agent-cli build` — which is fine for the
builder and unusable for a PM.

This is a smaller gap than it looks: Phase B already ships an approval inbox with pending
items, approve/reject actions, reject-reason capture, and a resume path that continues an
agent run after approval. What is missing is an approval **type** for specs.

---

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | A `feature_spec_build` approval type | ❌ Not built | `approvals.type` is already free-text — additive, no schema reshape (same as `code_correction_patch` was) |
| 2 | Render the spec plan + task file for review in the UI | ✅ Built (task 03, 2026-08-24) | `Approvals.tsx` renders `spec_markdown` and `task_file_content` alongside the existing patch-diff renderer |
| 3 | Approve → trigger the build | ✅ Built (task 02, 2026-08-24) | The resume-on-approve mechanism already exists in `agent_monitoring/api.py` for patch approvals |
| 4 | Reject with a reason | — | Already built generically for every approval type |
| 5 | Edit-before-approve | ❌ Out of v1 scope | Deferred to v2 per Verified Decision 3 — not a gap |
| 6 | Notification to the approver | 🟡 Partial | Slack incoming-webhook nudge exists for new approvals; no routing/targeting |
| 7 | RBAC — a PM approves specs, not patches | ❌ Not built | See [phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md); there are no roles at all today |

---

## Existing System Fit

The approval machinery this extends is fully built. The `code_correction_patch` type is the
precedent to copy **exactly**; a second resume path is the regression this spec must avoid.
**Updated during implementation (2026-08-24)** — line numbers below drift, read the functions
fresh; call shapes now carry `org_id`/`resolved_by`/`actor_user_id` per phase-d/01's auth model.

| Concern | Existing module | What you call |
|---|---|---|
| Create an approval carrying a payload | `agent_monitoring/db_sqlite.py`, `db_postgres.py` | `create_patch_approval(conn, run_id, patch_data_json)` — copy this shape for a new typed creator |
| Create a plain approval | same | `create_approval(conn, run_id, type_, pr_url, persona=None)` — `type_` is free text, so a new type is additive |
| Approve dispatch | `agent_monitoring/api.py` | `approve_approval(conn, org_id, approval_id, resolved_by, actor_user_id=None)` — branches on `approval["type"]`; add a branch, do not add a route |
| Type-specific resume | `agent_monitoring/api.py` | `_approve_patch_approval(conn, approval, org_id, resolved_by)` — the template: parse `patch_data`, act, resolve, chain |
| Reject with reason | `agent_monitoring/api.py` | `reject_approval(conn, org_id, approval_id, reason, resolved_by, actor_user_id=None)` — already generic across all types |
| Resolve | `agent_monitoring/db_sqlite.py`, `db_postgres.py` | `resolve_approval(conn, approval_id, status, reason=None, resolved_by=None)` |
| Notify | `agent_monitoring/notifications.py` | `notify_approval_created(approval_type, run_id, pr_url="", detail="", conn=None, org_id=None, approval_id=None)` |
| Rules source | `agent_core/context/codebase_map.py` | `ProductRules(rules_path)`; `extract_rules_for_files(files)` |

**The resume pattern, from `_approve_patch_approval`:** the approval row carries everything
needed to finish the work in `patch_data` (a JSON blob). On approve, the handler deserializes
it, performs the action, then either `resolve_approval(status="approved")` **and chains the
next approval**, or `resolve_approval(status="<failure>")` with a reason. No live `ContextBus`
is required — this is what makes approvals survive a process restart. Preserve that property.

**Schema note:** `approvals` has columns `id, run_id, type, status, pr_url, reason, patch_data,
created_at, resolved_at, tenant_id` (added by revision `0003`) and `persona` (added by revision
`0007`, ADR 0022). No `job_id` column — Task 02 adds one via Alembic migration.

**Type-collision warning, found during implementation:** `"feature_spec"` is already used by
`DOSSIER_GATE_TYPES` (`agent_monitoring/api.py`) for the Feature Dossier's PM ratification gate
on section 03 (`_open_dossier_scope_and_spec_gates`, ADR 0022) — same persona
(`product_manager`), a completely different mechanism. This spec's type is
**`feature_spec_build`**. Grep for `"feature_spec"` before adding any new approval type near this
one to confirm the collision hasn't crept back.

---

## Functional Behavior (proposed)

```
Feature Planning completes
  → create approval { type: "feature_spec_build", run_id, spec artifacts }
  → PM opens the inbox, reads spec + task file
  → Approve → apply the same resume pattern patch approvals use → agent-cli build
  → Reject  → reason captured, run marked rejected, nothing built
```

---

## API Contract

**No new approval routes.** The existing generic endpoints already serve this type:

| Method | Path | Change |
|---|---|---|
| `GET` | `/api/approvals?status=pending` | None — returns the new type once rows exist |
| `POST` | `/api/approvals/{id}/approve` | Add a `type` branch inside `approve_approval`, not a route |
| `POST` | `/api/approvals/{id}/reject` | None — already generic |

One genuinely new route, needed only if edit-before-approve is in scope:

| `PATCH` | `/api/approvals/{id}/payload` | `{payload: {...}}` → `200` | Replaces the stored payload on a **pending** approval only; `409` otherwise |

---

## Data Changes

**No schema change.** `approvals.type` is free text and `patch_data` is an untyped JSON TEXT
column — exactly how `code_correction_patch` was added without a migration. This spec adds a
new `type` value and a new payload shape inside `patch_data`, nothing more.

If edit-before-approve ships, add `edited_at TEXT` and `edited_payload TEXT` to `approvals` in
**both** `db_sqlite.py` and `db_postgres.py` — keep the original agent-authored payload
alongside the human-edited one. Overwriting the original destroys the provenance needed to
evaluate whether the agent's output was any good.

---

## Contracts (proposed)

Follow the `code_correction_patch` precedent exactly: persist the artifacts on the approval
row, resume from the persisted data (no live `ContextBus` required), and chain any subsequent
approval rather than merging steps.

---

## Risks & Open Questions

- **Resolved:** auth was the real blocker; [phase-d/01](../../phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md)
  and [ADR 0020](../../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md)
  close it (see Verified Decisions #1).
- **Deferred, not a v1 risk:** edit-before-approve (and the validation story it would need) is out
  of v1 scope (see Verified Decisions #3–4).
- **Resolved:** approval fatigue is not a v1 risk — the two gates are for different personas at
  different pipeline stages (see Verified Decisions #5).

---

## Implementation Plan

| # | Step | Files touched | Done when |
|---|---|---|---|
| 0 | Resolve the open decisions with the user | — | Answers recorded in this spec |
| 1 | Define the payload shape as a Pydantic model | `agent_core/context/context_bus.py` | Model serializes to/from the `patch_data` JSON blob |
| 2 | Typed creator helper in both backends | `agent_monitoring/db_sqlite.py`, `db_postgres.py` | Mirrors `create_patch_approval`'s signature and body |
| 3 | Emit the approval at the end of the producing agent run | `agent_core/agents/` (the owning agent) | A completed run leaves exactly one pending approval |
| 4 | Add the `type` branch to `approve_approval` | `agent_monitoring/api.py` | Approving performs the action and resolves the row |
| 5 | Chain or complete on success; resolve with a failure status on error | `agent_monitoring/api.py` | Failure resolves as a distinct status, never `"approved"` |
| 6 | Render the payload in the inbox | `agent_monitoring/frontend/src/` | Reviewer can read the artifact without leaving the page |
| 7 | Notification | `agent_monitoring/notifications.py` | `notify_approval_created` called with the new type |

**File-count check:** no new module. Every step edits a file that already exists — inside
`99-execution-enforcement.md`'s limits, and the reason this capability is cheaper than it looks.

### The invariant to encode in code, not prompt

Follow `_approve_patch_approval` line for line on failure handling: when the post-approval
action fails, resolve with a **distinct** status and a reason, and mark the run failed. An
approval that reads `approved` when nothing happened is worse than an error.

---

## Payload Shape (`type = "feature_spec_build"`)

**Corrected against the built code** (`FeaturePlanResult` in `context_bus.py`, `cmd_plan`/
`cmd_build` in `cli.py`): Feature Planning produces exactly **one** task file, not an array, and
`agent-cli build` takes `--task-file <path>` — there is no `--spec` flag. **The type is
`feature_spec_build`, not `feature_spec`** — that string was already taken by the Feature
Dossier's PM ratification gate on section 03 (`DOSSIER_GATE_TYPES` in `agent_monitoring/api.py`,
ADR 0022) by the time this spec was implemented; same persona, unrelated mechanism, discovered
and fixed during the same implementation session that wrote this section. Stored as JSON in
`approvals.patch_data`:

```json
{
  "spec_markdown": "# Spec Plan: ...",
  "task_file_content": "## Task File\n...",
  "repo_root": "/srv/eshop",
  "request_summary": "Add saved-cart expiry",
  "build_argv_extra": ["--repo-path", "/srv/eshop"]
}
```

`build_argv_extra` deliberately excludes `--task-file`: the path it would point to
(`<repo_root>/feature-plans/task.md`, from `cmd_plan`'s `--output-dir` default) can't be trusted
to still hold this exact content by approval time — another `plan` run could have overwritten it,
or a human could have edited the file on disk. On approve (Task 02), the handler writes the
approval's stored `task_file_content` fresh to a dedicated path
(`<repo_root>/feature-plans/approved/<approval_id>.md`), prepends `--task-file <that path>` to
`build_argv_extra`, and submits the result via `enqueue_job("build", build_argv, org_id)` — an
approval handler must not block the HTTP request on a full build. This differs deliberately from
`_approve_patch_approval`, which runs inline because applying a patch is fast.

---

## Decisions Required Before Implementation

None — see **Verified Decisions** below.

---

## Verified Decisions

| # | Decision | Answer | Basis |
|---|---|---|---|
| 1 | Is auth in scope here, or a prerequisite? | **In scope — require it.** The screen requires an authenticated session; no localhost/no-auth fallback. | [phase-d/01](../../phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md) (accounts/orgs/auth) shipped 2026-08-23; [ADR 0020](../../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md) defines the cookie-session model the dashboard now has. The spec's "real blocker" is resolved — Success Criteria item 4 ("the approver is authenticated") is now buildable, not aspirational. |
| 2 | Inline build or enqueue? | **`enqueue_job("build", build_argv, tenant_id)`**, per the spec's own Payload Shape section. | [ADR 0024](../../../../decisions/0024-ticketing-webhook-is-first-auto-submitter-to-job-queue.md) (2026-08-24) already established this pattern for auto-submission from a webhook context — this spec is a second caller of the same mechanism, not a new commitment. |
| 3 | Is edit-before-approve in v1? | **No — approve/reject only.** Ships the smaller surface that matches `code_correction_patch` exactly. | User decision, 2026-08-24. Editing (new `edited_at`/`edited_payload` columns, a `PATCH /api/approvals/{id}/payload` route, and a validation story) is deferred to v2. |
| 4 | What validates an edited spec? | **Moot for v1** — falls away with Decision 3, not defaulted. Re-open when editing is scheduled. | Follows from 3. |
| 5 | Approval fatigue — one gate or two? | **Two separate, unconditional gates.** The spec-approval gate (PM, after planning) and the patch-approval gate (Developer, after build) both stand. | [HITL decision model](../../../../product/hitl-decision-model.md) rows 4 and 8 already treat these as different personas at different pipeline stages, not one person double-gated — confirmed by user, 2026-08-24. |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Anti-bloat** | Extends the existing inbox; no second approval system |
| **HITL model** | Rows 1–6 of [product/hitl-decision-model.md](../../../../product/hitl-decision-model.md) already define who approves what |

---

## Success Criteria

- [x] A generated spec appears as a pending approval
- [x] Approving it starts the build without a CLI invocation
- [x] Rejecting it captures a reason and builds nothing
- [x] The approver is authenticated

---

## Review Notes

**Task 03 (2026-08-24):** the inbox route (`/orgs/:orgId/approvals`) was already gated by
`App.tsx`'s identity boot — every route waits on `fetchMe()` and renders `SignInScreen` on a 401
before any route content mounts, and `GET /api/approvals` already requires `get_identity`. No
separate auth change was needed for this task's Step 2; verified by reading the existing code, not
a live unauthenticated request (same sandbox limitation noted in phase-d/05's task 02 entries — no
listening port available in this environment). The review question from task 01/02 (does this
reuse the patch-approval resume machinery, or grow a parallel one) was answered in task 02: yes,
`_approve_feature_spec_build_approval` is a sibling branch, not a parallel mechanism — no
regression there.
