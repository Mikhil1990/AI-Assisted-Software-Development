# 0222. The server computes the request's one clickable item, and refuses anything else

**Status:** Accepted — owner rulings 2026-09-28 (request 04 statements #66–#70); read-back owed
before this ADR closes.
**Date:** 2026-09-28
**Request:** [04-dossier-states-and-question-order](../constitution/requests/04-dossier-states-and-question-order/request.md) — statements #64, #66–#70
**Extends:** [ADR 0221](0221-the-corner-pop-up-is-a-requests-only-action-surface-hosted-planning-runs-analysis-first-and-every-request-refusal-is-worded-in-the-readers-register.md) §1 (the pop-up's `canAct` rule); [ADR 0219](0219-the-request-page-is-a-read-only-top-to-bottom-gate-sequence-and-every-action-is-taken-in-a-corner-pop-up-scoped-to-that-request.md) §2 (all actions live in the pop-up).
**Narrows:** [ADR 0220](0220-stages-hand-out-turns-an-answered-earlier-stage-question-re-opens-the-sign-offs-ai-picks-and-the-ordering-pass-is-retired.md) §1 — a live stage's several concurrent signers stay several rows in `request_sequence.live_steps` (unchanged), but the request's clickable surface offers only the first of them, by the owner's explicit ruling in this session (#70). `request_sequence` itself is not amended; this ADR adds a stricter presentation layer on top of it.
**Spec:** [phase-b/83](../constitution/specs/phase-b/83-request-flow-controller/spec-plan.md) VD10

## Context

The owner tested spec phase-b/83's deployed build (commit `8eb519f`) and found two defects
(statement #64):

1. The Business-terms section card still carries an assignee picker on the page itself — the one
   control ADR 0221 §1's "no action controls anywhere on the page" rule missed.
2. More than one item could show a live button, and a button could be live before its precondition
   was real: a sign-off was clickable while the request's background processing was still running,
   and the Business-Stakeholder §01 sign-off was clickable before its spec existed.

The root cause of (2), found reading `requestFlowController` (`agent_monitoring/frontend/src/pages/requestFlow.ts`):
`isNotYetLive` (the sequence-turn check) was applied only to direct-ratify sections (§11/§12).
Gate-backed sections (§01, §03, §10) opened purely on `gate?.status === "pending"`, never checking
whether that section's stage was actually live — so §01 could render before Triage's turn. Separately,
nothing on the `Dossier` payload named a job still in flight for this request, beyond the two
level-1-scoped `required_personas_pending`/`signoff_order_pending` flags — a queued `level-2`,
`plan --phase design`, `qe-draft` or `qa-check` job left no trace the client could read.

Whether to fix this by tightening the client's own checks, or by having the server name the one
correct answer, is a seam question (K1): it changes the `Dossier` response shape and adds a new
refusal path. Asked directly (#66), and the follow-up on whether ADR 0220's "several signers live
at once within a stage" should stay concurrent given the owner's "never more than 1" (#70).

## Decision

1. **The server computes the one item a request may ever show as clickable**, plus why every other
   pending item waits (#66). `GET /api/dossiers/{id}` gains two fields:
   - `next_action: {item_id, kind} | null` — the one item, or `null` if nothing is currently
     actionable.
   - `waiting: {item_id, reason_code, ...} | null` — names the item that would otherwise be
     `next_action` and why it isn't, when applicable.
   Exactly one is non-null, or both are null when nothing is pending at all. The client's
   `requestFlowController` carries no rule of its own: `canAct = item.id === next_action?.item_id
   && (isAdmin || mine)`; every other item gets a plain-words `waitingReason`. This closes the §01
   gap directly (the missing turn check), rather than inventing a missing-artifact rule for a
   section that never had one.
2. **At most one item is ever offered, even within a live stage with several concurrent signers**
   (#70). ADR 0220 §1's "every required signer of the live stage is live at once, in any order"
   still governs `request_sequence.live_steps` — several rows can be `"live"` there, unchanged. This
   ADR adds a second, stricter layer on top for the clickable surface only: among a live stage's
   concurrent `live_steps`, `compute_request_action_state` picks the first by the same `_order` the
   onboarding pass already stores per sequenced signer (`_SIGNOFF_ORDER`, ADR 0185 §2) — the "AI
   decides order" the owner referred to. The rest wait their turn behind it. No new ADR for this;
   the owner asked for it folded into this one, in this session.
3. **"Background work still running" is a queued or running job that names this dossier** — matched
   by `--dossier-id` in its argv (`open-dossier`, `plan`, `qe-draft`, `qa-check`), or for `level-2`
   (which names only a handoff packet) by that packet's own `subject_id` — plus the two existing
   `*_pending` flags, which remain the level-1-scoped case they always were (#67). While one is in
   flight, `next_action` is `null` and `waiting.reason_code = "job_running"`.
4. **"The thing to sign is missing" reuses the server's own ratify guards exactly as they stand**
   (`section_artifact_ready`) — never a new rule invented for a section that has none (#68). §12
   needs `feature_spec.acceptance_criteria`; §11 needs the spec and its build task file; §10 needs
   the test plan and build evidence. §01 and §03 have no artifact precondition today (§03
   auto-ratifies through the PM's level-1 approval, ADR 0151 §1) — their apparent "missing artifact"
   bug was always the turn-order gap decision 1 closes, not a missing check to add.
5. **The server refuses an out-of-turn action, not only hides the button** — the same rule as
   above, checked again on `POST /approvals/{id}/approve` (via `_require_current_turn`) and on
   `POST /dossiers/{id}/sections/{section}/ratify` (the job-running case; the existing sequence
   check there already covered turn order). The refusal is worded through `REQUEST_REFUSALS`
   (ADR 0221 §3) under a new key, `out_of_turn`.
6. **`level_1_decision`, while pending, is the one action** — nothing in the pop-up is clickable
   until it resolves (unchanged from spec phase-b/83 VD1's existing rule; `next_action.kind` can be
   `"level_1_decision"`, a case the pop-up's own item list never contains, so every pop-up item
   naturally falls to "waiting" while it is pending).
7. **A pending question about the live stage (or an earlier, still-open one) is the one action**
   ahead of that stage's own signers — the ADR 0218 §2/§5 lock already means the signer waits on the
   answer, not the reverse.

## Rejected alternatives

- **The SPA derives `next_action` from `section_artifacts` and the sequence, client-side** — rejected
  in #66: it re-creates a copy of server rules in the SPA, the R19-orphan failure mode ADR 0221 §1
  already named for a related case.
- **A separate ADR amending ADR 0220 §1's concurrent-signers rule** — rejected in #70; the owner
  asked for the single-clickable-item rule folded into this session's ADR instead, since
  `request_sequence`'s own state (several `live_steps`) is untouched — only the presentation layer
  picks one.
- **Inventing a new artifact precondition for §01/§03** to explain the reported bug — rejected in
  #68; the real defect was the missing turn check, and a section with no must-exist artifact today
  should not gain an invented one as a side effect of this fix.

## Consequences

- `Dossier.next_action`/`Dossier.waiting` are new response fields every reader of the dossier
  payload should treat as the one source for "can I click this" — `map/05-surface-map.md`'s request
  page paragraph is updated to name them.
- The assignee picker moves from `SectionCard` (the page) into `SignoffTabBody` (the pop-up),
  admin-only, closing the last page-level control ADR 0221 §1 left standing.
- `level-2`'s dossier linkage for the "job running" check goes through its handoff packet, not a
  direct `--dossier-id` argv entry — if that packet linkage ever changes shape, `_running_job_for_dossier`
  needs a matching update.
- No migration: every input `compute_request_action_state` reads already exists (approvals, jobs,
  sections, claims). No new tests were added this session (K7); a scratchpad fixture script against
  a real `TestClient` + local SQLite DB verified the job-running, turn-order and artifact-missing
  paths (see the implementation log).

**2026-09-28 review note:** the `stage_question` branch's own pick among several pending questions
for the live stage had not been implementing §2's tie-break — it picked `list_approvals`'
`created_at DESC` order (newest first), not `_signoff_rank`. Fixed the same way the `live_steps`
branch already worked: `compute_request_action_state` now sorts stage-question candidates by
`(_signoff_rank(persona), created_at)` before taking the first. Diagnosed and fixed against
production dossier `229ee667` (request 04 statement #70; `docs/status/frontend-ux.md` 2026-09-27).
Regression test added this session (K7 test (a)):
`tests/agent_monitoring/test_request_action_state_stage_question_order.py`.

**2026-10-03 correction note:** on a sequenced request at Release readiness,
`compute_request_action_state` returned no `next_action` while the closing go/no-go was pending.
Release readiness has `signers: []` (ADR 0230 §6), so the `live_steps` loop never named it; the
page showed no "Approve (go/no-go)" button and `_require_current_turn` would refuse the approve.
Fixed in the same function: when the live stage is `release_readiness` and no stage question is
pending, the pending `feature_scope` on the run is the next action, as the §01 item
(`section-01`, matching `_expected_next_action_id` and the SPA). No artifact check — the PR goal
review never holds the close (ADR 0230 §6); the `job_running` wait still applies, and
`pr-goal-review` is not one of `_DOSSIER_ARGV_JOB_ACTIONS`. Legacy requests already worked. This
restores ADR 0094 §7's second stop; no decision changed. Found on production dossier `8940eade`
(`docs/status/frontend-ux.md` 2026-10-03).
