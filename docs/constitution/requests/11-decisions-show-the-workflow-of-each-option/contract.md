# Contract — request 11

Written by the decider ([brief](../decider.md)) from request.md + statements.md + evidence.md only.
One page. The writer expands it into ADRs, specs and task files and never re-decides it; a gap or
conflict goes back to the decider.

**Date:** 2026-10-12 · **Statements covered:** #1–#30 (#1–#23 read back ✓ 2026-10-12; #24–#26 read back ✓ 2026-10-12; #27–#30 read back ✓ 2026-10-12)

## Decisions

| # | Decision | Why | Rejected alternative | Weight |
|---|---|---|---|---|
| C1 | A question or sign-off opens in a large centred panel over the dimmed request page; full screen below 768 px | #15–#16, ADR 0262 §1 | a side sheet; the dock grown in place | ADR 0262 |
| C2 | The corner dock is the launcher only; a tab click or a "Waiting on you" link opens the panel; Later and Esc close it back to the dock | ADR 0262 §2; evidence 2nd pass item 3 | the dock as the answer surface (ADR 0219 §2) | ADR 0262 |
| C3 | The panel opens only on the person's own click — never on load, poll or after a tab resolves | ADR 0262 §3 | auto-open on arrival | ADR 0262 |
| C4 | The diagram is always visible; switching the viewed option switches the diagram and its two lines; on open, option A is viewed, nothing chosen | ADR 0262 §4–§5; #4 | a "See workflow" button; opening on the recommended option | ADR 0262 |
| C5 | Several questions: one at a time, "Question x of N", Back / Next, one Send for all | ADR 0262 §6; evidence item 4 | all questions in one scroll | ADR 0262 |
| C6 | Sign-offs use the same panel: document plus a rail (version, risks, open questions, Sign / Send back, headings) from existing data | ADR 0262 §7, §10; evidence item 1 | a questions-only panel | ADR 0262 |
| C7 | "Assigned to <name> · Change" in the footer of every question and sign-off | ADR 0262 §11; #21 | the assignee row at the top of the tab | ADR 0262 |
| C8 | Option shape `{text, recommended, flow?, users?, trade_off?}`; `flow` shown whole as plain text, never cut; fail-open to one column / "No diagram for this option" | ADR 0263 §1–§3 | wrap, cut or drop over-limit diagrams | ADR 0263 |
| C9 | The same model call writes the fields; the rule lives in `GATE_QUESTION_RULES_TEXT`; intake inserts it | ADR 0263 §4–§5 | a second call; SPA-drawn diagrams | ADR 0263 |
| C10 | A spec's open decision carries options; the server copies `options` and `why_blocks` into the question | ADR 0263 §6; evidence (`plan_submissions.py:374`, `:535`) | spec questions stay option-less | ADR 0263 |
| C11 | Mockup sizes, breakpoints, keys, footer and dialog rules as listed in the hand-over §2 | #11–#13 | — | VD (phase-b/97) |
| C12 | Changed lines: the SPA tints every `flow` line that contains "◀", plus the box lines directly above and below it; the words stay too | #24 (D1) | words only; a model-written prefix | VD (phase-b/97) |
| C13 | A viewer who cannot act opens the same panel read-only: controls off, the waiting reason in the footer | #25 (D2); evidence item 2; ADR 0221 §1 | a one-line status, no panel | VD (phase-b/97) |
| C14 | A click on the dimmed page does nothing; only Later, ✕ and Esc close the panel (drafts are safe) | #25 (D3) | close on backdrop click, as the mockup | VD (phase-b/97) |
| C15 | A sign-off rail shows only the facts that exist; with none, it keeps Sign / Send back and the headings | #25 (D4); evidence item 1 | drop to one column | VD (phase-b/97) |
| C16 | No new test (K7) | #25 (D5) | — | VD (phase-b/97) |
| C17 | The question panel has no separate reject verb; "Write my own answer" carries a refusal, sent as the answer | #25; evidence item 4 (the reason "is used as the answer") | keep a reject button beside Send | VD (phase-b/97) |
| C18 | The rail's "Open questions" = pending questions on this request in the sign-off's stage, counted in the SPA from the flow items | #25; evidence item 1 | a new server field | VD (phase-b/97) |
| C19 | "Let AI decide" keeps the app's "AI can decide" wording and meaning (a delegation, ADR 0246 / 0248) | evidence item 4 (`copy.ts:646`) | the mockup's invented wording | VD (phase-b/97) |
| C20 | Claude Code's questions carry options too: `agent-cli ask` takes a questions file with the full option shape (`text`, `recommended`, `flow`, `users`, `trade_off`); `--question` stays for a plain question. CLI and skill only — the route already keeps every key | #27 (E1); evidence 3rd pass item 1 | `ask` stays option-less, one column | VD (phase-b/98) |
| C21 | In the planning reply's line format, an option line may be followed by an indented `users:` line, a `trade_off:` line and a fenced `flow` block, raw text; the parser skips lines inside the fence | #28 (E2); evidence 3rd pass item 6 | switch the question block to JSON | VD (phase-b/98) |
| C22 | Each `## Decisions required` line the Analysis (and full) run writes may carry the same option lines; the row gains `options`; Design carries the row whole; the server keeps `options` on the packet and copies `options` and `why_blocks` into the question | #29 (E3); evidence 3rd pass items 3–5 | options without diagrams | VD (phase-b/98) |

## Steps and acceptance criteria

| Step (spec/task) | Moves the scenario how | # | Acceptance — what must be true | Proven by (command / demo) |
|---|---|---|---|---|
| phase-b/97 tasks/01 | "I open a question … I see the full question and its options, and beside them a diagram" | A1 | A dock tab click and a "Waiting on you" link each open the panel; page load and a poll never do | Playwright, local stack |
| | | A2 | A 3-question gate shows "Question 1 of 3", Back / Next; Next is always active; Send is off until all 3 have an answer; one Send sends all 3 | Playwright, local stack |
| | | A3 | A question whose options carry `flow` shows option A's diagram on open, nothing chosen; ↑/↓ or a click on B shows B's diagram and lines | Playwright, local stack |
| | | A4 | A question with no `flow` opens one column (640 px), no empty box | Playwright, local stack |
| | | A5 | An option click puts the exact option text in the answer; the server records `recommendation` / `other_option` | the approval's `answer_sources` after Send |
| | | A6 | Lines with "◀" and their box neighbours are tinted; the diagram is plain text (`white-space: pre`, no HTML) | Playwright, DOM check |
| | | A7 | A viewer who cannot act sees the panel with controls off and the waiting reason | Playwright, second identity |
| | | A8 | At 390 px the panel is full screen, the diagram sticks to the top and does not overflow, the footer stays on screen | Playwright screenshots vs `mockup/shots/` |
| | | A9 | `npx tsc --noEmit` and `npm run build` exit 0 | command output |
| phase-b/97 tasks/02 | "A sign-off opens in the same large panel" | A10 | A sign-off opens in the panel with the document and a rail that scroll separately; the rail shows version, risks, open questions, Sign / Send back, headings | Playwright, local stack |
| | | A11 | Footer shows "Assigned to <name> · Change" on questions and sign-offs; Change opens the picker (and Auto on a sign-off) | Playwright, admin identity |
| | | A12 | Help, `map/01`/`03`/`05` name the panel, not the corner pop-up; ADR 0219 and 0221 carry a dated note to ADR 0262 | `grep -rn "corner pop-up" docs/help docs/constitution/product/map` → 0 hits |
| | | A13 | The owner opens today's questions and a sign-off in the panel on app.vyomgrid.com | owner demo after the owner's deploy |
| phase-b/98 tasks/01 | "beside them a diagram of the workflow if I pick that option" | A14 | Intake, Feature Planning (Analysis and Design rounds) and the Analysis open decisions write `flow` / `users` / `trade_off` for a 3+ step flow change, none for a wording question | stub-model runs + one real run's stored `patch_data` |
| phase-b/98 tasks/02 | "a question from a spec's open decisions" | A15 | A spec's open-decision question carries options and `why_blocks`; a Claude Code `ask` question carries options | the question's `patch_data` |
| phase-b/98 tasks/03 | the closing proof | A16 | No run fails at its output ceiling in the first live runs | the ADR 0260 per-call log line |
| | | A17 | The scenario shown on app.vyomgrid.com covering Walk (1)–(5) | owner demo |

## Out of scope

- The AI's context gap ("Intake asks people what the code knows") — parked in the backlog.
- Everything listed under "Not wanted" in the hand-over prompt §4 (no See-workflow button, no column per option, no back-filling old questions, no second model call).
