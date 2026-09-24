# Contract — request 02

Decided by the owner in the session prompt of 2026-09-24 (statements #16–#27) and the two plan
files it names. No ADR (#6, #19). One page.

**Date:** 2026-09-24 · **Statements covered:** #1–#29

## Decisions

| # | Decision | Why | Rejected alternative | Weight |
|---|---|---|---|---|
| C1 | One brief per step: opener.md, decider.md, writer.md, course-correction.md, beside evidence-worker.md. CLAUDE.md §2.3 stays the builder's brief | #11, #16 | A builder.md: a second copy of §2.3 would drift | VD |
| C2 | Correction mode is started by the owner; no failure log during a build; it reads the folder plus linked log entries | #1, #17 | A failure log kept during the build | VD |
| C3 | One row per correction in request.md's Checks-and-corrections table | #2, #18 | A new history.md per request | VD |
| C4 | Four kinds and "a new spec only if the contract gains a step" live once in README § Correct, pointed to from course-correction.md | #6, #19 | ADR 0211 (#3, superseded) | VD |
| C5 | Shown on and Walk are optional at Open; if absent the decider proposes them and the owner ticks them at read-back; `command output` when nothing is watchable; once ticked no step changes them (amended 2026-09-24: owner, statement #28–#29) | #7, #20, #28, #29 | Owner must always state them at Open: not every change has a place to watch (#28) | VD |
| C6 | The writer adds a Contract coverage table, 1 acceptance row → 1 task criterion; the last task includes the demo on Shown on | #8, #21 | Acceptance carried in prose | VD |
| C7 | Spec 72's missing checks recorded as one back-filled row in request 01; 72 untouched | #9, #22 | Editing spec 72 | VD |
| C8 | Every handed-over item gets done / queued (where) / accepted by owner before new work, in the four briefs, the table and CLAUDE.md §2.3.1 | #24 | Leaving it to the log | VD |

## Steps and acceptance criteria

| Step | Moves the scenario how | # | Acceptance — what must be true | Proven by (command / demo) |
|---|---|---|---|---|
| This session's edits | templates and briefs exist | 1 | templates ≤40 lines, briefs ≤70, each brief has Reads/Writes/Never/Format and the handover rule | `wc -l`, `grep -c` (agent-context 2026-09-24 entry) |
| Next request opened under the briefs | the process is used for real | 2 | owner to state, with the Scenario | the demo on Shown on, owner to state |

## Out of scope

- Unit U22, the hosted app, SPA, API, any spec or task file (#5).
