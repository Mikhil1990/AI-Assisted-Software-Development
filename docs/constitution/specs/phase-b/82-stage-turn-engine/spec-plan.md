# Spec Plan: turns follow the SDLC stages — every signer of the live stage at once, an answered earlier-stage question re-opens the sign-offs AI picks

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **U39** — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Request:** [04-dossier-states-and-question-order](../../../requests/04-dossier-states-and-question-order/request.md), step **S9**.
**Governing ADRs:** [0216](../../../../decisions/0216-a-request-moves-through-stages-one-gate-per-stage-and-a-gate-opens-only-on-its-complete-handover.md) §4 (built here, not re-argued) ·
[0220](../../../../decisions/0220-stages-hand-out-turns-an-answered-earlier-stage-question-re-opens-the-sign-offs-ai-picks-and-the-ordering-pass-is-retired.md) (this session's rulings) · 0218 (question lock, extended) · 0219 (page + pop-up, unchanged).
**Supersedes:** spec phase-b/74 VD2 ("relabel, never reorder" — S1-scoped; ends here by ADR 0216 §4) and ADR 0185 §1–§2.
**Status:** `built` · 2026-09-27 · unit U39 · `tasks/01`+`tasks/02` built in one session, uncommitted, not deployed; no new tests and no `pytest` run at the owner's instruction ("dont run new test focus on implementation") — compile/import/`tsc` verified only, see the implementation log.

---

## Start here

| Session | Task files | Migration | Notes |
|---|---|---|---|
| one (done 2026-09-27) | `tasks/01` → `tasks/02` | none | Mode A compressed into the same session at the owner's request; rulings are ADR 0220 + VD1–VD8 below |

Test baseline: last recorded `686 passed / 3 failed / 12 skipped` (the 3 are pre-existing cbm daemon-contention onboarding tests). Not re-run this session.

## Verified Decisions

- **VD1 (a) — shape.** `request_sequence` keeps `{sequenced, steps, live}` and adds `live_steps` (every live signer of the live stage) and `live_stage`. `live` = `live_steps[0]`, so readers that only ask "is anything live" are untouched. One source.
- **VD2 — one notion of "passed".** `stage_gate_passed` is split into pure helpers over the approvals list (`_stage_locked`, `_stage_skipped`, `_stage_signers_passed`); `request_sequence` reads the same helpers, so its `live_stage` and `current_live_stage_key` agree. Layer order kept: question lock → skip → Release readiness bespoke branch → signer loop.
- **VD3 (b) — opening a stage.** `_open_next_sequence_step` opens every live gate-kind signer's gate at once; each only when no pending row of its type exists (idempotent). Conditional signers (UX, security) are in the live set only when in the ratified set. One flush site, now for `live_stage`.
- **VD4 (c) — artifacts.** A section whose must-exist artifact is not ready is live but waiting for its artifact; the existing Approve/ratify refusals (`section_artifact_ready`) stay the guard.
- **VD5 — skipped stages** (ADR 0220 §2, #42). First reader of `stage_path` (76 VD5/VD8 said "no reader yet"; the owner approved reading it). `ratified` else `proposed`; Intake/Triage/Release never skipped; sections of a skipped stage marked `not_required` at level-1 (sequenced requests only).
- **VD6 (f) — legacy requests unchanged** (#39). The legacy branch and the flush-all branch are untouched.
- **VD7 (e) — ordering pass retired** (#41). `_compute_and_store_signoff_order` makes no model call; it stores the default order as the "sequenced" flag and clears `sequence_pending` in the same write.
- **VD8 (g) — Triage's §03.** Still signed by the level-1 decision (ADR 0151 §1); no turn of its own.
- **VD9 (d) — "waiting on" several people.** `request_summary.waiting_on` gains `personas`; `user_ids` is the union of live signers; Sessions reads "Waiting on N people".
- **VD10 — strict Implementation** (ADR 0220 §4, #38). Implementation passes on `pr_url` plus the newest `ui_review` row approved, or no `ui_review` row at all. `cmd_build` opens the next step after creating `feature_build_pr`; `_approve_ui_review` opens it after a UI review is signed.
- **VD11 — newest row decides** for section-less gates (`ux_intent`, `security_review`, `ui_review`), never "any approved" — needed so a sent-back or re-opened gate holds its stage.
- **VD12 — re-sign** (ADR 0220 §3, #43/#44). On an answered (approved) `planning_question` targeting Analysis/Design/Verification where someone already signed: `resign_pending[stage]` locks the stage, a `resign-pick` job asks the model which of the signed personas sign again (fail-closed: all), then `reopen_stage_signoffs` flips sections to `pending_review` (old signature kept in `section_signatures_history`), opens fresh `ux_intent`/`security_review` rows, releases the lock and re-runs the sequence. A rejected/killed question triggers nothing.

## Review Notes

1. **Build-window race (accepted).** `cmd_build` writes `pr_url` before it decides on `ui_review`; another trigger landing in those seconds could see Implementation passed and open QA early. Not closed here.
2. **A stuck re-sign lock.** If the `resign-pick` job never runs (worker down), the stage stays locked. The job itself is fail-closed on model errors.
3. **Triage is the level-1 step then the business stakeholder's scope gate** — after scope is agreed, the domain expert is live only once §01 is signed (or the business stakeholder was not attached).
4. **Release readiness** is never a turn; the closing gate still opens from `_maybe_open_closing_gate`, which now also waits while `live_stage` is set and is not `release_readiness`.

## Evaluation Criteria

See each task file.
