# Spec Plan: Notification & Async Approval Surface

**Phase:** D — Product Surfaces
**Sequence:** D3
**Depends on:** [01-accounts-orgs-and-repo-connections](../01-accounts-orgs-and-repo-connections/spec-plan.md), [03-actor-chain-and-attribution](../03-actor-chain-and-attribution/spec-plan.md), [04-workspace-shell-and-navigation](../04-workspace-shell-and-navigation/spec-plan.md)
**Reference pattern:** Slack — inbox/thread grammar, and a decision actionable where the message arrives
**Status:** ❌ Not built — forward spec

---

## Problem

The approval inbox is pull-based by design: `agent_monitoring/notifications.py` fires a
best-effort Slack message when an approval is created, and its own docstring says *"Approvals
stay pull-based (the operator can always check /approvals) whether or not this fires."* That is
correct for one operator who is already watching. It does not survive the org that
[01](../01-accounts-orgs-and-repo-connections/spec-plan.md) creates:

- The nudge goes to **one** webhook URL from `SLACK_WEBHOOK_URL` — a single channel, no routing,
  no targeting, no per-person preference.
- It carries a label and a run id. The recipient must switch to a browser, find the item, and
  decide there.
- It has no dedupe or threading: a run producing several approvals produces several unrelated
  messages.
- There is no email, no Teams, and no PR-side signal on the rejection path — which
  [ADR 0013](../../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md) already
  decided should exist.

A human gate that only works if someone is already looking at the dashboard is not a gate; it is
a queue that fills up. This spec makes the notification the third surface — an approval must be
actionable from wherever it reaches the human.

---

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | Route a notification to the right people, not one channel | ❌ Not built | Needs org membership from [01](../01-accounts-orgs-and-repo-connections/spec-plan.md) |
| 2 | Per-user delivery preferences | ❌ Not built | Which events, which channel, how immediate |
| 3 | Immediate vs digest | ❌ Not built | Digest is what makes a chatty loop tolerable |
| 4 | **Approve / reject from the notification itself** | ❌ Not built | The spec's central claim |
| 5 | Dedupe and threading per run | ❌ Not built | One run's approvals belong on one thread |
| 6 | Slack delivery | 🟡 Partial | One incoming webhook, no per-user targeting (`agent_core/integrations/slack.py`) |
| 7 | Email delivery | ❌ Not built | The only channel that needs no prior integration |
| 8 | PR comment as a notification surface | 🟡 Partial | Approval already writes back ([ADR 0001](../../../../decisions/0001-dashboard-first-hitl-with-pr-sync.md)); rejection is decided but unbuilt ([ADR 0013](../../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md)) |
| 9 | Teams / other channels | ❌ Not built | [phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md) item 6 |
| 10 | Escalation and SLA timers | — | **Out of scope.** [phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md) items 4–5, behind its trigger — routing to a person is the prerequisite this spec supplies |
| 11 | Team routing rules | — | Out of scope — needs roles ([phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md) item 3, [ADR 0003](../../../../decisions/0003-persona-based-approval-routing.md)) |

---

## Existing System Fit

| Concern | Existing module | State |
|---|---|---|
| Notification entry point | `agent_monitoring/notifications.py:21` | `notify_approval_created(approval_type, run_id, pr_url="", detail="")` — the one hook that exists |
| Slack client | `agent_core/integrations/slack.py` | `slack_client_from_env()`, `post_message()`; no-ops without `SLACK_WEBHOOK_URL` |
| Label map | `agent_monitoring/notifications.py` `_LABELS` | Two types mapped; unknown types get a generic label |
| Approval creation | `agent_monitoring/db_sqlite.py:197,210` | `create_approval`, `create_patch_approval` |
| Approve / reject | `agent_monitoring/api.py:332,347` | Generic; the endpoints a notification action would call |
| Resolution | `agent_monitoring/db_sqlite.py:243` | `resolve_approval(conn, approval_id, status, reason=None)` — gains an actor in [03](../03-actor-chain-and-attribution/spec-plan.md) |
| PR write-back | [ADR 0001](../../../../decisions/0001-dashboard-first-hitl-with-pr-sync.md) | Approval syncs to the PR; rejection is [ADR 0013](../../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md), unbuilt |
| Error tolerance precedent | `notifications.py` docstring | Never raises; matches the JSONL/SQLite dual-write tolerance — **preserve this** |

---

## Functional Behavior (proposed)

```
An approval is created
  → resolve recipients from org membership + per-user preferences
  → deliver on each recipient's channel, threaded under this run
       Slack: "Code Correction patch awaiting pre-apply approval · repo X · started by Ana"
              [Approve] [Reject] [Open]
  → Ben clicks Approve in Slack
       → verified as Ben, mapped to his platform identity
       → POST /api/approvals/{id}/approve, attributed to Ben (spec 03)
       → the thread updates: "Approved by Ben · 14:22"; other recipients see it resolved
  → Reject → prompts for a reason → recorded → pushed to the PR per ADR 0013
  → digest users get one message at their interval instead
```

---

## API Contract (proposed)

| Method | Path | Purpose |
|---|---|---|
| `GET`/`PUT` | `/api/me/notification-preferences` | Per-user channel and frequency settings |
| `POST` | `/api/notifications/callback/{channel}` | Inbound action from a channel (Slack interactivity, signed email link) |
| `POST` | `/api/approvals/{id}/approve` \| `/reject` | **Unchanged** — the callback maps to the identity and calls these |

**No approval logic in the callback.** It authenticates the actor, maps to a platform identity,
and calls the same endpoint the web calls. A second approval path is the regression.

---

## Data Changes

- `notification_preferences` — `(user_id, event_type, channel, frequency)`
- `notification_deliveries` — `(id, approval_id|run_id, user_id, channel, external_ref,
  status, sent_at)`; `external_ref` is what makes threading and dedupe possible
- Channel identity mapping — a user's Slack/email address per org (or a column on `users`)

Both backends, per [ADR 0007](../../../../decisions/0007-storage-backend-router.md).

---

## Contracts (proposed)

- **Notifications never raise and never block a run.** The existing docstring's tolerance is the
  standard; a channel outage degrades to pull-based, exactly as today.
- **The inbox stays authoritative.** Notifications are a delivery mechanism, never the record.
  If they all fail, [04](../04-workspace-shell-and-navigation/spec-plan.md)'s Inbox is complete
  and correct.
- **Actions from a channel are authenticated and attributed.** An unverified click must not
  resolve an approval — that would be an unauditable gate, which defeats the HITL model.
- **One approval, one decision.** Concurrent clicks from two channels resolve once; the loser
  is told it is already resolved.
- **Threading is per run**, so a multi-approval run reads as one conversation.

---

## Risks & Open Questions

- **An actionable notification is a remote approval endpoint.** It is the highest-risk surface
  in Phase D: a forged callback approves a code patch. Signature verification and identity
  mapping are not optional details.
- Slack incoming webhooks are one-way. Interactive buttons require a Slack app with an
  interactivity endpoint — materially more than the current integration.
- Notification volume: the six-agent loop plus a pre-apply gate can produce several approvals
  per PR. Without digest and threading, the channel becomes noise and the gate gets ignored — a
  worse failure than no notification, because it looks like it is working.
- Routing to *people* without roles means routing to everyone in the org. Honest, and loud.

---

## Implementation Plan

| # | Step | Files touched | Done when |
|---|---|---|---|
| 0 | Resolve the decisions below | — | Answers recorded here |
| 1 | Preferences + delivery + channel-identity tables | `agent_monitoring/db_sqlite.py`, `db_postgres.py` | Both backends |
| 2 | Recipient resolution from org membership + preferences | `agent_monitoring/notifications.py` | Replaces the single-webhook assumption |
| 3 | Delivery record with `external_ref`, threading and dedupe | `notifications.py` | One run = one thread; no duplicate sends |
| 4 | Email channel | `agent_core/integrations/` | The channel that needs no prior setup |
| 5 | Slack app with interactivity | `agent_core/integrations/slack.py` | Buttons post back to the callback |
| 6 | Signed callback → identity mapping → existing approve/reject | `agent_monitoring/api.py` | An unsigned or unmapped callback is rejected |
| 7 | Digest scheduler | `agent_core/orchestrator.py` consumers | Digest users get one message per interval |
| 8 | Rejection → PR write-back per [ADR 0013](../../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md) | the PR-sync path | Rejection is visible on the PR as a blocker |
| 9 | Preferences UI | `frontend/src/pages/` | Under Settings, per [04](../04-workspace-shell-and-navigation/spec-plan.md) |

### The invariant to encode in code, not prompt

The callback **must not** contain approval logic. It verifies the signature, maps to a platform
identity, and calls `/api/approvals/{id}/approve|reject`. Any branch that resolves an approval
inside the callback is a second, unaudited gate.

---

## Decisions Required Before Implementation

**STOP.** Ask; do not default.

| # | Decision | Options | Why it can't be defaulted |
|---|---|---|---|
| 1 | **Is approve-from-notification in v1?** | Yes (needs a Slack app + signed callbacks); or notify-and-link only | The spec's whole value versus its whole risk. Notify-and-link is a fraction of the work and keeps every decision behind the web session |
| 2 | **Which channels ship first?** | Email; Slack; PR comment; some combination | Email needs no integration and reaches everyone; Slack is where the team already is and needs an app; PR comment reuses a built path |
| 3 | **How is a channel identity mapped to a platform user?** *(constrained, not fully resolved — see Verified Decisions)* | Slack OAuth per user; email match; admin-configured mapping | Email matching is easy and spoofable; per-user OAuth is correct and adds an onboarding step |
| 4 | **Default frequency** | Immediate for approvals, digest for everything else; all digest; all immediate | Determines whether the gate is respected or ignored. Wrong defaults teach people to mute the channel |
| 5 | ~~**Who is notified without roles?**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | Everyone in the org; the run initiator only; org-configured list | Roles are deferred ([phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md)). "Initiator only" is quiet but wrong for a gate whose point is a *second* pair of eyes |
| 6 | **Does the PR comment carry action links?** | Yes; or link to the app only | Anyone who can comment on the PR can see the link — a materially wider audience than an org member |

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|---------------|------|
| D3 | *Constrained by [phase-d/01](../01-accounts-orgs-and-repo-connections/spec-plan.md) D1 (generic OIDC)*: per-user, authenticated linking is the direction (the OIDC-based analog of "Slack OAuth per user"), not email-match or admin-configured mapping. The exact per-channel flow is left to this spec's scheduling | User | 2026-08-23 |
| D5 | **Everyone in the org**, consistent with [phase-d/01](../01-accounts-orgs-and-repo-connections/spec-plan.md) D6 (no roles in v1, anyone in the org has full access) | User | 2026-08-23 |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **HITL model** | [product/hitl-decision-model.md](../../../../product/hitl-decision-model.md) defines who approves what; this reaches them |
| **PR sync** | [ADR 0001](../../../../decisions/0001-dashboard-first-hitl-with-pr-sync.md) and [ADR 0013](../../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md) — one PR-sync channel, extended, not duplicated |
| **Anti-bloat** | Callbacks call the existing approve/reject endpoints; no second approval path |
| **Error tolerance** | Notifications never break a run — the existing `notifications.py` standard |

---

## Success Criteria

- [ ] An approver who never opens the dashboard can still approve or reject, with a reason
- [ ] Every notification-driven resolution is attributed to a verified human
- [ ] One run's approvals arrive as one thread, not several messages
- [ ] A channel outage degrades to the pull-based inbox with no run affected
- [ ] A forged callback cannot resolve an approval

---

## Review Notes

When picked up: verify the callback contains no approval logic and that signature verification
cannot be disabled by configuration. This is the one surface in Phase D where a bug approves
code changes.
