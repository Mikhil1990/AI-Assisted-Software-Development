# Spec Plan: Approval Inbox

**Status:** `built` · reject reasons persisted; single-operator

**Phase:** B — Agent Monitoring + Human Platform
**Version:** v1 — ✅ built 2026-08-10
**Depends on:** [01-run-history-store](../01-run-history-store/spec-plan.md), [02-read-api](../02-read-api/spec-plan.md)
**Blocks:** [04-pre-apply-hitl-gate](../04-pre-apply-hitl-gate/spec-plan.md), [phase-2/04-spec-approval-ui](../../phase-2/04-spec-approval-ui/spec-plan.md)

---

## Problem

Before this, a Code Correction PR was an ordinary GitHub notification, and approving it meant
bare `gh pr merge` commands. There was no list of what was waiting on a human, and rejecting
something recorded nothing about why.

That second part is not a convenience: "why was this overridden" is the entire input to any
future Feedback Intelligence work, and it was being thrown away.

---

## Planned Scope

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | `ApprovalItem` created when Code Correction opens a PR | ✅ Built | `cmd_correct` hooks on `CodeCorrectionResult.status == "proposed"` with a `pr_url` |
| 2 | `GET /api/approvals` | ✅ Built | |
| 3 | `POST /api/approvals/{id}/approve` → `gh pr merge` | ✅ Built | |
| 4 | `POST /api/approvals/{id}/reject` → `gh pr close` | ✅ Built | |
| 5 | **Reject requires a reason**, persisted not discarded | ✅ Built | Explicitly in scope for v1 after the 2026-08-10 gap review |
| 6 | Free-text `type` column so new approval types don't reshape the schema | ✅ Built | Paid off immediately — `code_correction_patch` was added additively |
| 7 | Slack nudge on new approvals | ✅ Built (2026-08-12) | `agent_core/integrations/slack.py` + `notifications.py::notify_approval_created()`, wired into all three creation sites; no-op unless `SLACK_WEBHOOK_URL` is set |
| 8 | Pull-based, single-operator | ✅ Built | Matches the current trust model; **the** tracked gap vs. the full Human Platform spec, not an oversight |
| 9 | RBAC / multi-user / routing / SLA | ❌ Not built | See [10-governance-and-rbac](../10-governance-and-rbac/spec-plan.md) |
| 10 | Rejection writes back to the PR as a blocker | ❌ Not built | Decided 2026-08-22, [ADR 0013](../../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md) |

---

## Functional Behavior

```
agent proposes  → ApprovalItem { run_id, type, status: pending, pr_url | patch_data }
                → Slack nudge (best effort)
operator opens the inbox
  approve → type-specific action (merge PR, or apply a patch — see spec 04)
  reject  → reason required → persisted → gh pr close (for PR-type items)
```

Approval remains **pull-based** by design: the notification is a nudge, never the mechanism.

---

## Contracts

- The agent never merges; the inbox does, on a human action. That boundary is the reason the
  inbox exists.
- `approvals.type` is free-text on purpose — new gates extend it, they don't reshape it.
- Reject reasons are durable data, not UI ephemera.

---

## Risks & Open Questions

- One operator, no authentication, no ownership: anyone with localhost access can approve
  anything.
- Rejection is invisible outside the inbox — the PR author learns nothing ([ADR 0013](../../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md)).
- No SLA or staleness signal on items sitting pending.

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **HITL model** | [product/hitl-decision-model.md](../../../../product/hitl-decision-model.md) defines who approves what |
| **Persona routing** | [ADR 0003](../../../../decisions/0003-persona-based-approval-routing.md) |
| **Dashboard-first** | [ADR 0001](../../../../decisions/0001-dashboard-first-hitl-with-pr-sync.md) |

---

## Success Criteria

- [x] A proposed PR appears as a pending item
- [x] Approve merges; reject closes and stores a reason
- [x] Reject with no reason is refused
- [x] A new approval type can be added without a schema change
- [ ] Rejection is visible to the PR author

---

## Review Notes

Check that the reason requirement is enforced server-side, not just in the form — the JSON
API is a separate client and the constraint has to hold there too.
