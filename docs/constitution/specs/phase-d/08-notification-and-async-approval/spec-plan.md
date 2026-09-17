# Spec Plan: Notification & Async Approval Surface



**Status:** `built` · 2026-08-24 · unit P4 · `tasks/01` (email routed per org member, notify-and-link only, D1) + `tasks/02` (digest scheduler, PR rejection write-back per [ADR 0013](../../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md), notification-preferences UI) both built and verified; steps 5–6 (Slack app, signed callbacks) permanently out of scope per D1. Unit **P4

---

## Start here

- Provides per‑user email notifications for approvals with user‑configurable delivery preferences.
- Supports immediate delivery for approvals and hourly digest for other events.
- Adds a PR‑comment rejection write‑back and a simple notification‑preferences UI.
- Slack remains a single‑webhook broadcast; no actionable buttons are included in v1.
- Enables the HITL gate to reach the right people without flooding channels.

---

## Review Notes

When picked up: verify the callback contains no approval logic and that signature verification
cannot be disabled by configuration. This is the one surface in Phase D where a bug approves
code changes.

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| D1 | **Notify-and-link only for v1** — no approve/reject action inside the notification itself, on any channel. No Slack app, no interactivity endpoint, no signed callbacks in this spec. Matches the minimal-slice pattern the rest of Phase D already took ([07](../07-vscode-surface-parity/spec-plan.md) D1 paste-only PAT over device-code; [06](../06-onboarding-and-first-run/spec-plan.md) no roles beyond its one narrow exception). Approve/reject-from-notification is deferred to a follow‑on spec once routing itself is proven, and belongs alongside [phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md) items 4–6 (SLA/escalation/Teams), which already assume a Slack app exists | User | 2026-08-24 |
| D2 | **Email ships first**, with real per‑user routing. Slack stays exactly as it is today — the existing single‑webhook broadcast (`agent_core/integrations/slack.py`), unchanged except for a deep link appended to the message — no per‑user Slack routing until D1's deferred Slack app exists. PR comment gains the [ADR 0013](../../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md) rejection write‑back (already decided, not yet built) | User | 2026-08-24 |
| D3 | *Constrained by [phase-d/01](../01-accounts-orgs-and-repo-connections/spec-plan.md) D1 (generic OIDC)*: per‑user, authenticated linking is the direction, not email‑match or admin‑configured mapping. **Resolved for v1's actual channel set (D2):** for email, the account's own OIDC‑verified email *is* the authenticated link — no separate linking flow, since it's the same identity the user already logged in with. Slack needs no per‑user link in v1 because D2 keeps Slack as an unrouted broadcast. A per‑user Slack link (via a Slack OAuth app) is deferred alongside D1's Slack app work | User | 2026-08-24 |
| D5 | **Everyone in the org**, consistent with [phase-d/01](../01-accounts-orgs-and-repo-connections/spec-plan.md) D6 (no roles in v1, anyone in the org has full access) | User | 2026-08-23 |
| D6 | **Link to the app only** — no inline approve/reject action links in the PR comment. Consistent with D1 (no action‑from‑notification anywhere in v1) and avoids exposing approval affordances to anyone with PR‑comment access, a materially wider audience than an org member | User | 2026-08-24 |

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

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
