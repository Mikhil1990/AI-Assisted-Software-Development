# Task 02 — Digest scheduler, PR rejection write-back, preferences UI

**Spec:** [08 — Notification & Async Approval](../spec-plan.md)
**Covers Implementation Plan steps:** 7 (digest scheduler), 8 (rejection → PR write-back per
ADR 0013), 9 (preferences UI)
**Depends on:** `tasks/01` verified working — this task reads the `notification_preferences` /
`notification_deliveries` tables and the email channel task 01 built.

---

## ⚠️ Before you start

- **`tasks/01` must be done and verified first.** This task adds the digest path on top of the
  immediate-send path task 01 built; it does not re-derive recipient resolution or the email
  client.
- **Rejection write-back is a comment, not an action.** Per D1/D6, nothing about this task adds a
  clickable approve/reject to the PR — it is symmetric to the *existing* approval write-back
  ([ADR 0001](../../../../../decisions/0001-dashboard-first-hitl-with-pr-sync.md)), which already
  posts a comment/status-check on approval. Read that existing approval-side code path first (in
  `agent_monitoring/api.py`'s approve handler and whatever GitHub-sync helper it calls) and mirror
  it for rejection — do not design a new write-back mechanism.
- **The digest scheduler is a periodic sweep, not a new service.** Check
  `agent_core/orchestrator.py` for how existing periodic/background work runs in this codebase
  before adding a new process, cron entry, or task queue — per the anti-bloat limits
  (`99-execution-enforcement.md`: no new queues, no new services without approval). If the existing
  orchestrator has no periodic-job mechanism at all, stop and say so rather than introducing one —
  that would be a seam (K1) worth an ADR, not a default.
- **Preferences UI is additive to the existing Settings surface**
  ([04](../../04-workspace-shell-and-navigation/spec-plan.md)) — check
  `agent_monitoring/frontend/src/pages/` for the current Settings page/route before adding a new
  top-level route.
- Record the test baseline before your first edit: `uv sync --extra dev --extra monitoring && uv
  run pytest` (should match task 01's closing count).

---

## Steps

1. **Digest scheduler**: a function that, for each user with a `frequency="digest"` preference row
   (or the D4 default for any `event_type` other than `approval`, which defaults to digest), gathers
   `notification_deliveries` rows since their last digest send and emails one summary. Wire it into
   whatever periodic mechanism `agent_core/orchestrator.py` already runs on (confirm exact
   mechanism during Steps — do not guess the interval; if the spec/ADR trail doesn't name one, ask).
2. **Rejection write-back**: extend the reject path (`agent_monitoring/api.py`'s
   `reject_approval`/`api_reject`) to post a PR comment marking the item as a blocker, reusing the
   same GitHub-sync helper the approval path already calls, per
   [ADR 0013](../../../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md). Comment
   text includes the rejection reason and reads as clearly blocking (not merely informational), per
   the ADR's consequences section. **Link to the app only** (D6) — no action affordance in the
   comment.
3. **Preferences UI**: a Settings sub-page listing the user's `notification_preferences` rows (or
   the defaults, if none exist) per event type/channel, with a control to set frequency
   (immediate/digest) and enable/disable a channel. Calls `GET`/`PUT /api/me/notification-preferences`
   (new route, thin wrapper over the `db_sqlite.py`/`db_postgres.py` functions from task 01 — no new
   approval logic, per the spec's API Contract section).

---

## Evaluation Criteria

- `uv run pytest` passes with the same or higher count than task 01's closing baseline.
- A user with a digest preference set and two approval events recorded since their last digest
  receives exactly one email containing both, when the scheduler runs (verified by invoking the
  scheduler function directly in a test, not by waiting on a real interval).
- Rejecting an approval whose run has a PR posts a comment on that PR readable as a blocker
  (verified against a real or recorded GitHub API call, matching how the existing approval
  write-back path is already tested) and contains the rejection reason. The comment contains no
  approve/reject link or button.
- `GET /api/me/notification-preferences` returns the caller's rows (empty list is valid — means "all
  defaults"); `PUT` upserts one and a subsequent `GET` reflects it.
- The Settings UI page renders the current preferences and a change persists across a reload.
- `git diff --stat` shows no changes to `agent_monitoring/db_sqlite.py` schema beyond what task 01
  already added — this task reads/writes existing tables, it does not migrate new ones.
