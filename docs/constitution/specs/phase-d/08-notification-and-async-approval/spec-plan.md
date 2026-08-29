# Spec Plan: Notification & Async Approval Surface

**Phase:** D — Product Surfaces
**Sequence:** D3
**Depends on:** [01-accounts-orgs-and-repo-connections](../01-accounts-orgs-and-repo-connections/spec-plan.md), [03-actor-chain-and-attribution](../03-actor-chain-and-attribution/spec-plan.md), [04-workspace-shell-and-navigation](../04-workspace-shell-and-navigation/spec-plan.md)
**Reference pattern:** Slack — inbox/thread grammar, and a decision actionable where the message arrives
**Status:** `built` · 2026-08-24 · unit P4 · `tasks/01` (email routed per org member, notify-and-link only, D1) + `tasks/02` (digest scheduler, PR rejection write-back per [ADR 0013](../../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md), notification-preferences UI) both built and verified; steps 5–6 (Slack app, signed callbacks) permanently out of scope per D1. Unit **P4

---

## Start here

- All six open decisions are closed (Verified Decisions D1–D6 below). D5 was already resolved
  2026-08-23 (root R3). D1–D4, D6 were closed 2026-08-24.
- **v1 scope, in one sentence:** notify-and-link only (no actions from the notification itself),
  email as the one real per-user-routed channel, Slack stays today's unchanged single-webhook
  broadcast with a deep link appended, PR comment gains the ADR 0013 rejection write-back — link to
  the app only, no inline action links. Per-user Slack routing, Slack interactivity, and
  approve/reject-from-notification are explicitly deferred, not cut — they need a Slack OAuth app,
  which is real integration work this session chose not to open yet.
- **`tasks/01` is done and verified (2026-08-24)** — see
  [phase-d-implementation-log.md](../../../../status/phase-d-implementation-log.md)'s dated entry.
  Implementation Plan steps 1–4 (preferences/delivery schema via Alembic migration
  `0009_notification_preferences`, recipient resolution + dedupe in `notifications.py`, the email
  channel) are built: `agent_monitoring/migrations/versions/0009_notification_preferences.py`,
  new functions in `db_sqlite.py`/`db_postgres.py`/`db.py`, `agent_core/integrations/email.py`, and
  `notify_approval_created`'s rewrite. Verified against real infrastructure, not mocks: a real
  SQLite DB migrated through `init_db`, a real throwaway Postgres container migrated to the same
  head, and a real (if minimal, hand-rolled) TCP SMTP server actually receiving the sent messages —
  see the task file's Evaluation Criteria for exactly what each check covers.
- **`tasks/02` is done and verified (2026-08-24)** — Implementation Plan steps 7–9 (digest scheduler,
  PR rejection write-back, preferences UI). Step 1 (digest scheduler) hit a real seam first: no
  periodic/scheduled-job mechanism existed anywhere in the codebase, and the task file's own
  instruction was to stop rather than invent one (K1). [ADR 0023](../../../../decisions/0023-digest-scheduler-is-a-thread-in-the-existing-process.md)
  resolved it — a second daemon thread (`agent_core/orchestrator.py::DigestScheduler`), structurally
  identical to the existing `JobWorkerPool`, started/stopped from the same `agent-cli serve` lifespan.
  Step 2 (rejection write-back) found the codebase already closed the PR with a comment on
  rejection — more than [ADR 0013](../../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md)
  actually decided (comment only, PR stays open); fixed to `gh pr comment` instead of `gh pr close`.
  Step 3 (preferences UI) is a new `Notifications` section on `Settings.tsx`, calling the new
  `GET`/`PUT /api/me/notification-preferences` routes. Implementation Plan steps 5–6 (Slack app +
  signed callback) remain **not** in either task file — D1 took them out of this spec's v1 scope
  entirely; they belong to a follow-on spec once notify-and-link is proven.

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
| 1 | Route a notification to the right people, not one channel | ✅ Built (email only) | `tasks/01`, 2026-08-24 — every org member ([01](../01-accounts-orgs-and-repo-connections/spec-plan.md), D5), email channel only per D2; Slack stays the old unrouted broadcast |
| 2 | Per-user delivery preferences | ✅ Built | `tasks/01` — `notification_preferences` table; `tasks/02` — `Settings` UI + `GET`/`PUT /api/me/notification-preferences` to set them |
| 3 | Immediate vs digest | ✅ Built | `tasks/01` reads the preference and queues non-immediate sends; `tasks/02` — `DigestScheduler` ([ADR 0023](../../../../decisions/0023-digest-scheduler-is-a-thread-in-the-existing-process.md)) delivers them hourly, one bundled email per user |
| 4 | ~~**Approve / reject from the notification itself**~~ | — | **Out of scope for v1** (D1) — notify-and-link only |
| 5 | Dedupe per run | ✅ Built | `tasks/01` — one run = one email per recipient, not one per approval. No message-thread update-in-place (that needs a channel that supports it, which v1's don't) |
| 6 | Slack delivery | 🟡 Partial (unchanged) | Still one incoming webhook, no per-user targeting (`agent_core/integrations/slack.py`) — D2 keeps this as-is for v1 |
| 7 | Email delivery | ✅ Built | `tasks/01` — `agent_core/integrations/email.py`, stdlib SMTP, no new dependency |
| 8 | PR comment as a notification surface | ✅ Built | Approval writes back ([ADR 0001](../../../../decisions/0001-dashboard-first-hitl-with-pr-sync.md)); `tasks/02` built rejection write-back per [ADR 0013](../../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md) — `gh pr comment` (not `gh pr close`), reason included, no action link (D6) |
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
| 1 | ✅ Preferences + delivery tables | `agent_monitoring/db_sqlite.py`, `db_postgres.py`, migration `0009_notification_preferences` | Both backends — done and verified `tasks/01`, 2026-08-24. No channel-identity table needed (D3: email uses `users.email` directly) |
| 2 | ✅ Recipient resolution from org membership + preferences | `agent_monitoring/notifications.py` | Done `tasks/01` — replaces the single-webhook assumption for email; Slack stays the unrouted broadcast per D2 |
| 3 | ✅ Delivery record with dedupe | `notifications.py` | Done `tasks/01` — one run = one email per recipient, not one per approval. No threading built (`external_ref` column reserved, unused) — threading only matters once a channel supports updating a message in place, which v1's channels don't |
| 4 | ✅ Email channel | `agent_core/integrations/email.py` | Done `tasks/01` — stdlib `smtplib`, no new dependency |
| 5 | ~~Slack app with interactivity~~ | — | **Out of scope for this spec's v1** (D1) — no action-from-notification anywhere means no interactivity endpoint is needed. Would belong to a follow-on spec |
| 6 | ~~Signed callback → identity mapping → existing approve/reject~~ | — | **Out of scope for this spec's v1** (D1), same reasoning as step 5 |
| 7 | ✅ Digest scheduler | `agent_core/orchestrator.py::DigestScheduler`, `notifications.py::run_digest_pass`, `api.py` lifespan | Done `tasks/02`, 2026-08-24 — hit a K1 seam (no periodic mechanism existed); resolved by [ADR 0023](../../../../decisions/0023-digest-scheduler-is-a-thread-in-the-existing-process.md) |
| 8 | ✅ Rejection → PR write-back per [ADR 0013](../../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md) | `agent_monitoring/api.py::reject_approval` | Done `tasks/02`, 2026-08-24 — found the codebase already did `gh pr close --comment`, which over-reached the ADR (closes the PR); fixed to `gh pr comment` (no close) |
| 9 | ✅ Preferences UI | `frontend/src/pages/Settings.tsx`, `api.ts`, `types.ts`, `agent_monitoring/api.py` | Done `tasks/02`, 2026-08-24 — `Notifications` section under Settings per [04](../04-workspace-shell-and-navigation/spec-plan.md) |

### The invariant to encode in code, not prompt

The callback **must not** contain approval logic. It verifies the signature, maps to a platform
identity, and calls `/api/approvals/{id}/approve|reject`. Any branch that resolves an approval
inside the callback is a second, unaudited gate.

---

## Decisions Required Before Implementation

**None — decision-complete.** All six rows below are closed; see Verified Decisions.

| # | Decision | Options | Why it can't be defaulted |
|---|---|---|---|
| ~~1~~ | ~~**Is approve-from-notification in v1?**~~ **RESOLVED 2026-08-24** | Yes (needs a Slack app + signed callbacks); or notify-and-link only | The spec's whole value versus its whole risk. Notify-and-link is a fraction of the work and keeps every decision behind the web session |
| ~~2~~ | ~~**Which channels ship first?**~~ **RESOLVED 2026-08-24** | Email; Slack; PR comment; some combination | Email needs no integration and reaches everyone; Slack is where the team already is and needs an app; PR comment reuses a built path |
| ~~3~~ | ~~**How is a channel identity mapped to a platform user?**~~ **RESOLVED 2026-08-24** | Slack OAuth per user; email match; admin-configured mapping | Email matching is easy and spoofable; per-user OAuth is correct and adds an onboarding step |
| ~~4~~ | ~~**Default frequency**~~ **RESOLVED 2026-08-24** | Immediate for approvals, digest for everything else; all digest; all immediate | Determines whether the gate is respected or ignored. Wrong defaults teach people to mute the channel |
| ~~5~~ | ~~**Who is notified without roles?**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | Everyone in the org; the run initiator only; org-configured list | Roles are deferred ([phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md)). "Initiator only" is quiet but wrong for a gate whose point is a *second* pair of eyes |
| ~~6~~ | ~~**Does the PR comment carry action links?**~~ **RESOLVED 2026-08-24** | Yes; or link to the app only | Anyone who can comment on the PR can see the link — a materially wider audience than an org member |

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|---------------|------|
| D1 | **Notify-and-link only for v1** — no approve/reject action inside the notification itself, on any channel. No Slack app, no interactivity endpoint, no signed callbacks in this spec. Matches the minimal-slice pattern the rest of Phase D already took ([07](../07-vscode-surface-parity/spec-plan.md) D1 paste-only PAT over device-code; [06](../06-onboarding-and-first-run/spec-plan.md) no roles beyond its one narrow exception). Approve/reject-from-notification is deferred to a follow-on spec once routing itself is proven, and belongs alongside [phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md) items 4–6 (SLA/escalation/Teams), which already assume a Slack app exists | User | 2026-08-24 |
| D2 | **Email ships first**, with real per-user routing. Slack stays exactly as it is today — the existing single-webhook broadcast (`agent_core/integrations/slack.py`), unchanged except for a deep link appended to the message — no per-user Slack routing until D1's deferred Slack app exists. PR comment gains the [ADR 0013](../../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md) rejection write-back (already decided, not yet built) | User | 2026-08-24 |
| D3 | *Constrained by [phase-d/01](../01-accounts-orgs-and-repo-connections/spec-plan.md) D1 (generic OIDC)*: per-user, authenticated linking is the direction, not email-match or admin-configured mapping. **Resolved for v1's actual channel set (D2):** for email, the account's own OIDC-verified email *is* the authenticated link — no separate linking flow, since it's the same identity the user already logged in with. Slack needs no per-user link in v1 because D2 keeps Slack as an unrouted broadcast. A per-user Slack link (via a Slack OAuth app) is deferred alongside D1's Slack app work | User | 2026-08-24 |
| D4 | **Immediate for approvals, digest for everything else.** The option the spec names as the one that keeps the HITL gate respected; all-immediate risks the "channel becomes noise and the gate gets ignored" failure the spec's Risks section calls out, all-digest defeats the point of a time-sensitive gate | User | 2026-08-24 |
| D5 | **Everyone in the org**, consistent with [phase-d/01](../01-accounts-orgs-and-repo-connections/spec-plan.md) D6 (no roles in v1, anyone in the org has full access) | User | 2026-08-23 |
| D6 | **Link to the app only** — no inline approve/reject action links in the PR comment. Consistent with D1 (no action-from-notification anywhere in v1) and avoids exposing approval affordances to anyone with PR-comment access, a materially wider audience than an org member | User | 2026-08-24 |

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

These were written for the spec's original full scope; D1 narrowed v1 to notify-and-link only, so
two no longer apply to this spec at all (struck through — they belong to the deferred
approve-from-notification follow-on, not to a `tasks/02` gap):

- [ ] ~~An approver who never opens the dashboard can still approve or reject, with a reason~~ —
  **out of scope for v1** (D1); notify-and-link only
- N/A — "every notification-driven resolution is attributed to a verified human" has no
  notification-driven resolution to attribute in v1, since none exists (D1)
- [x] One run's approvals arrive as one notification per recipient, not several — verified `tasks/01`
  2026-08-24 (dedupe check against `notification_deliveries`). Not literally "one thread": no v1
  channel supports updating a sent message in place, so this is "one email," not a thread with
  updates — the practical equivalent given the channels D2 chose
- [x] A channel outage degrades to the pull-based inbox with no run affected — verified `tasks/01`:
  no SMTP config is a no-op, not an exception; Slack's existing no-op behavior is unchanged. Neither
  notification path can raise into the caller
- [ ] ~~A forged callback cannot resolve an approval~~ — **out of scope for v1** (D1); there is no
  callback to forge
- [x] A digest-frequency recipient receives exactly one bundled email per scheduler pass, not one
  per event — verified `tasks/02`, 2026-08-24: two approval events queued for one digest user
  produced one email containing both, a second pass with nothing queued sent zero
- [x] Rejecting an approval whose run has a PR posts a comment readable as a blocker, containing the
  reason, with no approve/reject affordance — verified `tasks/02`, 2026-08-24, against a real
  `TestClient` request with `_run_gh` intercepted: `gh pr comment` (not `pr close`) called with the
  reason in the body and no markdown action link
- [x] `GET`/`PUT /api/me/notification-preferences` round-trips and the Settings UI renders/persists
  it — verified `tasks/02`, 2026-08-24, against a real running `uvicorn` server (not `TestClient`)
  serving the built SPA at `/app`: GET empty → PUT digest → GET reflects it across a second request

---

## Review Notes

When picked up: verify the callback contains no approval logic and that signature verification
cannot be disabled by configuration. This is the one surface in Phase D where a bug approves
code changes.
