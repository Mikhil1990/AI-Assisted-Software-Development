# Request 11 — Decisions show the workflow of each option

**State:** `open`
**Opened:** 2026-10-12 · **Stream:** `frontend-ux` (panel) · `agent-context` (the option fields) · **Governing ADR:** [0209](../../../decisions/0209-the-unit-of-work-is-the-owners-request-statements-are-captured-verbatim-and-read-back-before-decisions-close.md)

## Objective

"only make sure that its so easy to grasp that they can make decisions easily" (statement #1), and
"each time i switch between option the ascii diagram chnages based on option and ascii diagram explain s what the workflow will be if that option is selected i ebelieve that ascii diagram is the key" (statement #4).

## Scenario — the done condition

> "I open a question on a request, I see the full question and its options, and beside them a
> diagram of the workflow if I pick that option; when I switch the option the diagram changes; I
> answer without scrolling past anything else. A sign-off opens in the same large panel." —
> drafted in the design session, owner agreed 2026-10-12 (#13, #14)

**Shown on:** app.vyomgrid.com after the owner's deploy, on the page of one real request (decider proposed; owner agreed 2026-10-12, #14)
**Walk:** (1) a gate with 3 questions; (2) a question with no diagram; (3) a question from a spec's open decisions; (4) a sign-off; (5) a phone (decider proposed; owner agreed 2026-10-12, #14)

It closes only when shown on **Shown on**, covering **Walk**, and accepted by the owner; tests never close it.

**Design reference — implement it this way (#13):** the clickable mockup the owner accepted on
2026-10-12 (#12, #13), kept here for the specs and the build: [mockup/index.html](mockup/index.html)
(one self-contained file — open it in a browser), its readable source [mockup/src.html](mockup/src.html)
(the font is the SPA's `assets/inter-latin.woff2`), and 41 screenshots in [mockup/shots/](mockup/shots/)
named `<width>-<theme>-<state>.png`. Invented content only. What it shows is listed in
[evidence.md](evidence.md#known). It supersedes request 04's "corner pop-up shows my question or
sign-off" (#13); the corner dock stays only as the launcher.

## Steps (specs under this request)

| Spec | The part of the scenario it moves | Status |
|---|---|---|
| [phase-b/97](../../specs/phase-b/97-questions-and-sign-offs-open-in-a-large-panel/spec-plan.md) | "I open a question … I see the full question and its options, and beside them a diagram"; "A sign-off opens in the same large panel" — the panel, the dock as launcher, the diagram column for `flow` | partial 2026-10-12 — built, uncommitted; the owner's demo waits for a deploy |
| [phase-b/98](../../specs/phase-b/98-each-option-carries-its-workflow-diagram/spec-plan.md) | "beside them a diagram of the workflow if I pick that option; when I switch the option the diagram changes" — the AI writes `flow` / `users` / `trade_off`; spec decisions and Claude Code questions carry options; the closing Walk demo | partial 2026-10-12 — `tasks/01` + `tasks/02` built in one session (uncommitted); `tasks/03` (live runs, the Walk) waits for the owner's deploy and `/release-pair` 0.7.5 |

**Not yet covered:** nothing — phase-b/98 tasks/03 carries the closing Walk demo (1)–(5). Contract: [contract.md](contract.md).

## Checks and corrections

| date | demo/correction | what was shown or reported (owner's words) | result or cause | kind → step returned to | log entry |
|---|---|---|---|---|---|

## Files

- [statements.md](statements.md) · [evidence.md](evidence.md) · [contract.md](contract.md)
