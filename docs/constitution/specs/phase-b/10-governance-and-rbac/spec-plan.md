# Spec Plan: Governance, RBAC & Escalation Routing

**Phase:** B — Agent Monitoring + Human Platform
**Version:** v2+ — ❌ deferred, with a stated trigger
**Depends on:** [03-approval-inbox](../03-approval-inbox/spec-plan.md), [02-read-api](../02-read-api/spec-plan.md) (auth)

---

## Problem

The rest of the [Agent Human Platform](../../../../vision/components/agent-human-platform.md)
spec's checklist: RBAC, team routing rules, SLA tracking on pending approvals, an escalation
router, and notification channels beyond the Slack nudge.

This spec exists to record *why* none of it is built, because "deferred" without a reason
reads like an oversight. Every item on the list assumes more than one person might approve,
own, or escalate an item:

- RBAC has nothing to scope without multiple roles.
- An escalation router has nothing to route to without a team structure.
- SLA tracking is only actionable once someone is paged when a timer lapses.

None of that exists. Today's inbox is explicitly single-operator and pull-based.

---

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | Authentication on the dashboard | ❌ Not built | **The prerequisite for everything else here**, and separately blocks [ADR 0012](../../../../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md) |
| 2 | Roles and permissions | ❌ Not built | |
| 3 | Team routing rules | ❌ Not built | Persona routing is designed ([ADR 0003](../../../../decisions/0003-persona-based-approval-routing.md)), not implemented |
| 4 | SLA tracking on pending approvals | ❌ Not built | |
| 5 | Escalation router | ❌ Not built | |
| 6 | Notification channels beyond Slack | 🟡 Partial | Slack incoming-webhook nudge exists; Teams/email do not |
| 7 | Tenant isolation enforcement | ❌ Not built | `tenant_id` is on every row and enforced by nothing |
| 8 | Supervision console | ❌ Not built | Phase B v1 ships an inbox, not a console |

---

## Trigger condition

Worth building once **either**:

- a second real **approver** exists — note the external tester is a *user* of the agents, not
  a co-approver in the inbox, so she does not meet this bar; **or**
- the approval backlog becomes large or slow enough that "pull-based, one operator" stops
  being sufficient on its own.

Writing the trigger down is the point. Without it, this either gets built speculatively or
deferred indefinitely by default.

---

## Contracts (proposed)

Auth first, everything else after. Roles without authentication are decoration. Once auth
exists, the natural sequence is: identity → roles → routing → SLA → escalation, since each
depends on the one before.

---

## Risks & Open Questions

- The no-auth constraint is now blocking four separate things (hosted HITL gate, remote
  approval, PM-facing spec approval, multi-user). It may be worth building auth on its own
  merits before any governance feature needs it.
- Persona routing is designed in an ADR that has no implementation — a design that ages
  without feedback.

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Simplicity** | Refuses to build role machinery for one operator |
| **Execution Enforcement** | Deferral is recorded with an explicit trigger, not left implicit |

---

## Success Criteria

- [ ] A user authenticates before seeing any run
- [ ] A caller cannot read or act on another tenant's items
- [ ] An approval routes to a role, not to whoever opens the page

---

## Review Notes

Nothing to review yet. The thing to watch in *other* specs: any code that treats `tenant_id`
as an authorization boundary today would be a real vulnerability, since nothing authenticates
the caller.
