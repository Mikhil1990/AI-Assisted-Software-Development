# Spec Plan: Spec Approval UI ("Approve and Build")

**Phase:** 2 — AI-Powered Specs & Code Generation
**Case:** 4 — the approval half the wedge deliberately skipped
**Depends on:** [01-feature-planning-agent](../01-feature-planning-agent/spec-plan.md), [phase-b/03-approval-inbox](../../phase-b/03-approval-inbox/spec-plan.md)
**Status:** ❌ Not built — forward spec; the inbox it would extend does exist

**Where this screen goes:** [phase-d/04](../../phase-d/04-workspace-shell-and-navigation/spec-plan.md)'s
extension rule — a `feature_spec` approval type in **Inbox**, not a fifth top-level location.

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
| 1 | A `feature_spec` approval type | ❌ Not built | `approvals.type` is already free-text — additive, no schema reshape (same as `code_correction_patch` was) |
| 2 | Render the spec plan + task file for review in the UI | ❌ Not built | The inbox already renders patch diffs inline; this is a second renderer |
| 3 | Approve → trigger the build | ❌ Not built | The resume-on-approve mechanism already exists in `agent_monitoring/api.py` for patch approvals |
| 4 | Reject with a reason | — | Already built generically for every approval type |
| 5 | Edit-before-approve | ❌ Not built | The genuinely new capability — no approval type today is editable |
| 6 | Notification to the approver | 🟡 Partial | Slack incoming-webhook nudge exists for new approvals; no routing/targeting |
| 7 | RBAC — a PM approves specs, not patches | ❌ Not built | See [phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md); there are no roles at all today |

---

## Existing System Fit

The approval machinery this extends is fully built. The `code_correction_patch` type is the
precedent to copy **exactly**; a second resume path is the regression this spec must avoid.

| Concern | Existing module | What you call |
|---|---|---|
| Create an approval carrying a payload | `agent_monitoring/db_sqlite.py:210` | `create_patch_approval(conn, run_id, patch_data_json)` — copy this shape for a new typed creator |
| Create a plain approval | `agent_monitoring/db_sqlite.py:197` | `create_approval(conn, run_id, type_, pr_url)` — `type_` is free text, so a new type is additive |
| Approve dispatch | `agent_monitoring/api.py:115` | `approve_approval(conn, approval_id)` — branches on `approval["type"]`; add a branch, do not add a route |
| Type-specific resume | `agent_monitoring/api.py:82` | `_approve_patch_approval(conn, approval)` — the template: parse `patch_data`, act, resolve, chain |
| Reject with reason | `agent_monitoring/api.py:133` | `reject_approval(conn, approval_id, reason)` — already generic across all types |
| Resolve | `agent_monitoring/db_sqlite.py:243` | `resolve_approval(conn, approval_id, status, reason=None)` |
| Notify | `agent_monitoring/notifications.py:21` | `notify_approval_created(type, run_id, pr_url=...)` |
| Rules source | `agent_core/context/codebase_map.py:154` | `ProductRules(rules_path)`; `extract_rules_for_files(files)` |

**The resume pattern, from `_approve_patch_approval`:** the approval row carries everything
needed to finish the work in `patch_data` (a JSON blob). On approve, the handler deserializes
it, performs the action, then either `resolve_approval(status="approved")` **and chains the
next approval**, or `resolve_approval(status="<failure>")` with a reason. No live `ContextBus`
is required — this is what makes approvals survive a process restart. Preserve that property.

**Schema note:** `approvals` has columns `id, run_id, type, status, pr_url, reason,
patch_data, created_at, resolved_at` — and **no `tenant_id`**. Any per-tenant behaviour here
needs that column added to both backends first (see the correction noted in
[phase-1/08](../../phase-1/08-multi-tenant-registry/spec-plan.md)).

---

## Functional Behavior (proposed)

```
Feature Planning completes
  → create approval { type: "feature_spec", run_id, spec artifacts }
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

- **Auth is the real blocker.** The dashboard has none and binds to localhost; a PM approving
  from their own machine requires the same auth work that blocks
  [ADR 0012](../../../../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md).
- Edit-before-approve introduces a second author for an artifact the agent will consume —
  the task-file contract has no schema to validate an edited version against.
- Approval fatigue: adding a second mandatory human gate to a loop that already has one.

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

## Payload Shape (`type = "feature_spec"`)

Stored as JSON in `approvals.patch_data`:

```json
{
  "spec_markdown": "# Spec Plan: ...",
  "task_files": [{"path": "tasks/01-....md", "content": "..."}],
  "repo_root": "/srv/eshop",
  "request_summary": "Add saved-cart expiry",
  "build_argv": ["--repo-path", "/srv/eshop", "--spec", "..."]
}
```

`build_argv` is the key field: on approve, the handler submits
`enqueue_job("build", build_argv, tenant_id)` rather than shelling out synchronously — an
approval handler must not block the HTTP request on a full build. This differs deliberately
from `_approve_patch_approval`, which runs inline because applying a patch is fast.

---

## Decisions Required Before Implementation

**STOP.** Per [`99-execution-enforcement.md`](../../../99-execution-enforcement.md) — *"For
ambiguous requests: respond with questions. Not code."* Ask the user; do not pick a default.

| # | Decision | Options | Why it can't be defaulted |
|---|---|---|---|
| 1 | **Is auth in scope here, or a prerequisite?** | Build against the current localhost/no-auth model and accept a PM cannot use it; or block on auth | The spec calls auth *"the real blocker"*. Building the type without auth is buildable and useless for the stated user; blocking means this ships nothing. This is a product call. **Narrowed 2026-08-23:** auth is now owned by [phase-d/01](../../phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md), and [ADR 0014](../../../../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md) sequences Phase D **ahead of Phase 2** — so "block on auth" now means "wait for a scheduled deliverable", not "wait indefinitely". The approval *screen* is also a view inside Phase D's Inbox location ([phase-d/04](../../phase-d/04-workspace-shell-and-navigation/spec-plan.md)), not a screen of its own |
| 2 | **Inline build or enqueue?** | `enqueue_job("build", ...)`; or run inline like the patch handler | Enqueue is recommended above, but **nothing currently submits to the queue automatically** — this would be its first automatic submitter, which is a bigger commitment than it appears |
| 3 | **Is edit-before-approve in v1?** | Yes (needs the `edited_payload` columns and a validation story); or approve/reject only | The spec calls it *"the genuinely new capability"*, and also notes the task-file contract *"has no schema to validate an edited version against"*. Shipping editing without validation lets a human hand the build agent a malformed spec |
| 4 | **What validates an edited spec?** | JSON/markdown schema, agent re-read, or nothing | Follows from 3; unanswerable until 3 is |
| 5 | **Approval fatigue** | Both the spec gate and the existing pre-apply patch gate; or make one conditional | The loop already has one mandatory human gate; this adds a second. The [HITL decision model](../../../../product/hitl-decision-model.md) defines who approves what but not how many gates one change crosses |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Anti-bloat** | Extends the existing inbox; no second approval system |
| **HITL model** | Rows 1–6 of [product/hitl-decision-model.md](../../../../product/hitl-decision-model.md) already define who approves what |

---

## Success Criteria

- [ ] A generated spec appears as a pending approval
- [ ] Approving it starts the build without a CLI invocation
- [ ] Rejecting it captures a reason and builds nothing
- [ ] The approver is authenticated

---

## Review Notes

Nothing to review yet. When picked up: the review question is whether this reuses the
patch-approval resume machinery or grows a parallel one — a second resume path would be the
regression.
