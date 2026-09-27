# Request 04 — Every dossier step is a state with a defined input and output document, and questions wait their turn

**State:** `open` — only the owner flips this to accepted
**Opened:** 2026-09-26 · **Stream:** `frontend-ux` · **Governing ADR:** [0209](../../../decisions/0209-the-unit-of-work-is-the-owners-request-statements-are-captured-verbatim-and-read-back-before-decisions-close.md)

## Objective

"we seriously need artifacts at each gate maybe we need to define artifacts persona and before after
what would be those documents... instead of persona lets define the state" (statement #1), and
questions from other stakeholders stop "popping up left and right of the live gate" (statement #2).

## Scenario — the done condition

> I open a request and see its gates top to bottom, the live one open. When something needs me, a
> corner pop-up shows my question or sign-off, short and in my language, and nothing moves to the
> next gate until everyone required has answered and signed.

(decider drafted; owner agreed verbatim 2026-09-26, statement #20)

**Shown on:** app.vyomgrid.com after deploy — one new feature request and one new bug request in the owner's org, walked from intake to release readiness (decider proposes — tick at read-back)
**Walk:** (a) a persona attached to both requests sees only that request's items in the pop-up of each; (b) a question raised against an already-signed stage locks the live stage until answered; (c) a question for a later stage is nowhere until that stage goes live; (d) Implementation does not start while any pre-implementation question is open; (e) a stage with two required signers does not move until both sign, and the admin can sign either; (f) the bug's suggested stage path (e.g. no Design) is shown at intake and confirmed at Triage (decider proposes — tick at read-back)

Scenario: the owner's words. Shown on / Walk: the owner's if given at Open, else `decider proposes`;
the decider fills them and the owner ticks them at read-back. Nothing to watch → `command output`.
It closes only when shown on **Shown on**, covering **Walk**, and accepted by the owner; tests never close it.

## Steps (specs under this request)

| Spec | The part of the scenario it moves | Status |
|---|---|---|
| S1 [phase-b/74](../../specs/phase-b/74-stage-table-and-sequence-engine/spec-plan.md) | one server stage table; `request_sequence` reads it | decisions closed 2026-09-26 (read-back done); ready to schedule |
| S2 [phase-b/75](../../specs/phase-b/75-stage-handover-and-section-signatures/spec-plan.md) | a section's row waits for its own artifact; Approve refuses an empty one; a stage's gate is derived from all its sections | decisions closed 2026-09-26; ready to schedule |
| S3 [phase-b/76](../../specs/phase-b/76-stage-path-at-intake/spec-plan.md) | AI-suggested stage path at intake, confirmed at Triage | `tasks/01` (server) built 2026-09-28, uncommitted, not deployed; `tasks/02` (SPA) next |
| S4 [phase-b/77](../../specs/phase-b/77-split-planning-analysis-then-design/spec-plan.md) | Analysis run, then Design run reading the signed Analysis handover | decisions closed 2026-09-27; ready to schedule |
| S5 [phase-b/78](../../specs/phase-b/78-build-chain-as-stages/spec-plan.md) | Implementation's PR-must-exist check, Verification confirmed build-ordered, Release readiness reads the merge ledger + closing go/no-go | decisions closed 2026-09-27; ready to schedule |
| S6 [phase-b/79](../../specs/phase-b/79-question-stage-tags-and-ordering/spec-plan.md) | stage tag on every question; left locks, right absent, Implementation line, all blocking, registers extend to handovers | decisions closed 2026-09-27; ready to schedule |
| S7 [phase-b/80](../../specs/phase-b/80-request-page-sequence/spec-plan.md) | read-only top-to-bottom gate blocks, live expanded, the action footer removed | `tasks/01` built 2026-09-27; blocks **re-keyed per stage** 2026-09-27 (VD6 — one block per served stage, sign-offs inside their stage, persona strip removed), uncommitted — **still not deployed** (a separate deploy step) |
| S8 [phase-b/81](../../specs/phase-b/81-request-corner-pop-up/spec-plan.md) | every question and sign-off answered from one corner pop-up, tabbed, scoped to the request | `tasks/01`+`tasks/02` built 2026-09-27, uncommitted, **not deployed** |
| S9 [phase-b/82](../../specs/phase-b/82-stage-turn-engine/spec-plan.md) | turns follow the stages: every signer of the live stage at once, later stages wait; skipped stages pass; an answered earlier-stage question re-opens the sign-offs AI picks ([ADR 0220](../../../decisions/0220-stages-hand-out-turns-an-answered-earlier-stage-question-re-opens-the-sign-offs-ai-picks-and-the-ordering-pass-is-retired.md)) | `tasks/01`+`tasks/02` built 2026-09-27, uncommitted, **not deployed**; no `pytest` run (owner) |
| S10 [phase-b/83](../../specs/phase-b/83-request-flow-controller/spec-plan.md) | the corner pop-up is the only action surface (every item, not just the viewer's), one flow controller feeds it, questions name their stage; hosted planning runs Analysis first so §12 can be signed; refusals in the reader's register ([ADR 0221](../../../decisions/0221-the-corner-pop-up-is-a-requests-only-action-surface-hosted-planning-runs-analysis-first-and-every-request-refusal-is-worded-in-the-readers-register.md)) | built 2026-09-28 (both tasks; uncommitted, not deployed — hosted walk and browser walk owed after deploy) |

**Not yet covered:** nothing — S1–S10 are all specced (S10, phase-b/83, added 2026-09-27 for the deployed-app defects #46–#49); S1–S9 are built (S7, S8 and S9 not yet
deployed; S9 added 2026-09-27 to build ADR 0216 §4's turn-taking, which S2 never picked up). S1's slice of ADR 0216 (§1–§2) reviewed and closed 2026-09-26; S2's slice (§3–§5) reviewed
and closed the same day (see ADR 0216's second Review section); S3's slice of ADR 0217 (§1, §2, §4)
reviewed and closed 2026-09-27; S4's slice of ADR 0217 (§3) reviewed and closed the same day (see ADR
0217's second Review section); S5's slice of ADR 0216 (§2's Implementation/Release readiness rows)
reviewed and closed 2026-09-27 (see ADR 0216's third Review section); S6's slice of ADR 0218 (all of
§1-§7) reviewed and closed 2026-09-27 (see that ADR's Review section); S7's slice of ADR 0219 (§1) and
S8's slice (§2-§5) both reviewed and closed 2026-09-27 (see that ADR's two Review sections).

## Checks and corrections

| date | demo/correction | what was shown or reported (owner's words) | result or cause | kind → step returned to | log entry |
|---|---|---|---|---|---|
| 2026-09-27 | correction | #46, #47, #48, #49 (deployed app, two screenshots in `evidence/`) | pop-up listed only the viewer's items; hosted `level-2` always ran full planning, so §12 had no acceptance criteria; `target_stage` never rendered; no single owner of "what can I act on" | defect → new step S10 (phase-b/83) | 2026-09-27 Request 04 step S10 |

## Files

- [statements.md](statements.md) · [evidence.md](evidence.md) · [contract.md](contract.md)
