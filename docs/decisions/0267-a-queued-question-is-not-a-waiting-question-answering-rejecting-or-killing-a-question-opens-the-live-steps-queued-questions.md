# 0267. A queued question is not a waiting question; answering, rejecting or killing a question opens the live step's queued questions

**Status:** Accepted — owner-directed code-lane change 2026-10-13
**Date:** 2026-10-13
**Stream:** `agent-context`
**Request:** none — owner-directed bug fix (the ADR 0209 §1 exception).
**Amends:** [ADR 0258](0258-a-stalled-stage-is-derived-on-read-and-the-owner-restarts-it-from-the-last-passed-gate.md) §2 (what counts as "something to answer") and §3 (what Restart starts), [ADR 0246](0246-the-design-run-waits-for-its-questions-a-decision-is-asked-once-and-ai-can-decide-is-a-recorded-delegation.md) N6 / D2 (unchanged hold, one more opener).

## Problem

Request `055e2167-…` on app.vyomgrid.com (a tech-debt request, opened 2026-10-12) stopped after its
intake question was answered. Activity showed nothing running. The Inbox showed nothing to do. The
request page showed no stall.

The request held its two `level-2` jobs (ADR 0242). Since ADR 0246 N6, a question **queued** for
Analysis also holds them — it opens when Analysis goes live. Only `flush_pending_stage_questions` opens a
queued question, and only `_open_next_sequence_step` calls it. Answering, rejecting or killing a question
did not call it. So when the last intake question closed, Analysis went live, but its queued question
never opened. The held jobs waited for a question that nobody could see.

The stall check (ADR 0258 §2) counted a queued question and a held run as "something to answer". A queued
question has no card, so nobody can answer it. The check was blind to this state, and Restart refused.

The same hole was on the Design side: the packet Sign route (and the §12 ratify, which opens the next step
before it signs) held the Design run on a queued Design question and opened nothing.

## Decision

1. **One step advances the live stage:** `advance_live_stage` opens the live step's gate and queued
   questions (`_open_next_sequence_step`), then releases the held `level-2` jobs and the held Design run if
   nothing holds them now. It is idempotent — a second call opens and queues nothing.
2. **It runs after every act that can change what is live or what holds a run:** answering, rejecting or
   killing a question, and signing an Analysis spec (the packet Sign route and the §12 ratify). After a sign
   it is best-effort: a failure is logged and never fails the sign.
3. **A queued question is not a waiting question.** In the stall check, "something to answer" is a
   **pending question card** on the request. A held run or a queued question with no card, no job and
   nothing to sign is a stall: reason "Questions for this step were never opened", `can_restart: true`.
4. **Restart covers it.** For that stall, `POST /api/dossiers/{id}/restart-stage` runs `advance_live_stage`
   instead of re-queueing a run. It never starts a held run past its question. The ADR 0258 §3 rules stay:
   the packet signer or an org admin, 409 unless stalled now, never signs, withdraws, edits or answers.
   Afterwards a card is open or a job is queued, so a second call is a 409.

The hold rule itself (ADR 0242, ADR 0246 N6 / D2) is unchanged: a queued question still holds the run.

## Rejected alternatives

- **Drop N6 (queued questions stop holding the run).** Rejected: the owner chose "Analysis waits for
  answers" (ADR 0242, ADR 0246). The fix is to open the question, not to skip it.
- **A poller that finds stuck requests.** Rejected by ADR 0039 and ADR 0068 — the stall stays derived on read.
- **Re-queue `level-2` directly on Restart.** Rejected: it starts Analysis past a question the owner wants answered first.

## Consequences

- Requests already stuck in this state do not repair themselves. Each needs one **Restart** click once
  this change is deployed. Request `055e2167-…` is one.
- Intake and Triage still have no stall check (ADR 0258 Consequences). A request whose `open-dossier` job
  failed or was cancelled stays silent. The owner kept this out of scope on 2026-10-13.
- The Restart check-and-act is not atomic across instances, as ADR 0258 already says.
