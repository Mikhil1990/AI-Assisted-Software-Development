# Spec Plan: A question or sign-off opens in a large centred panel; the corner dock only lists them

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **U54** (spec 1 of 2) — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Governing ADRs:** [0262](../../../../decisions/0262-a-question-or-sign-off-opens-in-a-large-centred-panel-on-the-persons-click-the-corner-dock-is-only-its-launcher.md) (all eleven decisions) ·
[0263](../../../../decisions/0263-each-question-option-carries-its-workflow-diagram-and-two-lines-written-by-the-same-call-that-writes-the-question.md) §1–§3 (what the panel renders) ·
[0239](../../../../decisions/0239-every-question-carries-one-recommendation-and-an-answer-records-whether-it-was-the-recommendation-a-human-still-answers.md) §2 (answer source by exact text) ·
[0246](../../../../decisions/0246-the-design-run-waits-for-its-questions-a-decision-is-asked-once-and-ai-can-decide-is-a-recorded-delegation.md) D4 / [0248](../../../../decisions/0248-the-ais-pick-and-a-typed-delegation-are-kept-nothing-past-a-cap-is-dropped-and-claude-code-planning-gets-the-design-runs-inputs.md) ("AI can decide") ·
[0219](../../../../decisions/0219-the-request-page-is-a-read-only-top-to-bottom-gate-sequence-and-every-action-is-taken-in-a-corner-pop-up-scoped-to-that-request.md) / [0221](../../../../decisions/0221-the-corner-pop-up-is-a-requests-only-action-surface-hosted-planning-runs-analysis-first-and-every-request-refusal-is-worded-in-the-readers-register.md) (superseded in part by 0262 §11) ·
[0211](../../../../decisions/0211-the-inbox-and-home-show-one-row-per-request-every-decision-but-close-for-good-happens-inside-the-request.md) §5 (no dialog over other pages).
**Status:** `partial` · 2026-10-12 · unit U54 · decisions closed 2026-10-12 (read-back of request 11 #24–#25 ✓) · both task files built in one session, uncommitted, no migration, no new test (`tasks/01` question panel; `tasks/02` sign-off panel, footer assignee, docs). Criteria 1–5 and the screenshot checks verified on a local stack (scratch SQLite, real `uvicorn`, Playwright). **Open:** the owner's demo (`tasks/02` criterion 6 / A13, waits for a deploy the owner asks for). **Not verified:** the Auto checkbox at run time (only `business_stakeholder` is covered, so §11 never shows it), pixel compare of 1024/768 against the mockup, a real model's `flow` (phase-b/98), Postgres (no store change), the four `Dossier.test.tsx` tests (fail, not baselined), the full `uv run pytest`.
**Request:** [11-decisions-show-the-workflow-of-each-option](../../../requests/11-decisions-show-the-workflow-of-each-option/request.md)
**Stream:** `frontend-ux`.
**Evidence:** [request 11 evidence.md](../../../requests/11-decisions-show-the-workflow-of-each-option/evidence.md) (second pass, items 1–10) · **Contract:** [contract.md](../../../requests/11-decisions-show-the-workflow-of-each-option/contract.md) rows C1–C19, A1–A13.
**Design reference — implement it this way:** [mockup/index.html](../../../requests/11-decisions-show-the-workflow-of-each-option/mockup/index.html), source [mockup/src.html](../../../requests/11-decisions-show-the-workflow-of-each-option/mockup/src.html), screenshots [mockup/shots/](../../../requests/11-decisions-show-the-workflow-of-each-option/mockup/shots/) (`<width>-<theme>-<state>.png`). Its content is invented; its layout is the target, except where a VD below says otherwise.

---

## Start here

| Session | Task files | Migration | What it leaves working |
|---|---|---|---|
| **A** | [`tasks/01`](tasks/01-the-panel-and-the-question-flow.md) | none | the dock is a launcher; every question opens in the large panel, one at a time, with the diagram column (when `flow` exists), keys, focus, phone layout and read-only viewers |
| **B** | [`tasks/02`](tasks/02-the-sign-off-panel-the-footer-assignee-and-the-docs.md) | none | sign-offs open in the same panel with the rail; "Assigned to · Change" in the footer of both kinds; help, map and ADR notes reconciled; the owner's demo |

Order is strict: A → B. Each task file's criteria are verified in full before the next starts.
SPA and docs only — nothing under `agent_core/`, no route, no migration.
**Test baseline:** 691 (CLAUDE.md §8). No new test (K7, request 11 #25).

---

## Problem

Today every question and sign-off on a request opens in a 416 px corner dock (`Dossier.tsx:1575`) whose
content box scrolls at 70 % of the screen. The question card comes last, after the assignee row, earlier
learnings, the brief lead and the whole brief log (`Dossier.tsx:2780`–`:2818`). Options are small buttons
that fill a textarea (`Approvals.tsx:1323`–`:1341`). There is no room for a workflow diagram beside an
option, and the owner's objective is that a person "can make decisions easily" (#1) with the diagram as
"the key" (#4).

## Goal and non-goals

**Goal.** On a request page, a person clicks a dock tab or a "Waiting on you" link; a large centred panel
opens; they see the question first, its options in full, and — when the options carry `flow` — the diagram
of the viewed option beside them; they answer every question in the gate and send once. A sign-off opens in
the same panel with the document and a rail.

**Non-goals.** Producers writing `flow` / `users` / `trade_off` (phase-b/98). Any server or route change.
Everything in the hand-over prompt's "Not wanted" list (contract § Out of scope).

## Decisions Required Before Implementation

None open. D1 → VD12 (#24); D2–D5 and the two evidence-raised points → VD13–VD18 (#25).

## Verified Decisions

Mockup-session decisions (owner-accepted, #11, #12, #13):

**VD1 — panel widths.** Max 1000 px for a question whose options carry `flow`; 640 px for a question with
no `flow`; 960 px for a sign-off. Max height 90 % of the screen.
**VD2 — breakpoints.** One column below 900 px (diagram on top of the options). From 600 to 899 px the
Users / Trade-off lines sit beside the diagram. Below 768 px the panel is full screen.
**VD3 — phone.** The question text scrolls away; the diagram sticks to the top. Diagram font:
`clamp(10px, (100vw − 64px) / 48 / 0.602, 13.5px)` (about 11 px at 390 px).
**VD4 — diagram box.** Monospace 13.5 px, line-height 1.12, sunken box, `white-space: pre`, no wrapping;
over-limit text scrolls inside the box (ADR 0263 §2). The box keeps one height per question — the height of
its longest diagram — so nothing jumps when the view changes.
**VD5 — options.** Full-width rows: letter + the full option text (15 px). The "★ recommended" tag floats
inside the text, top right. Viewed = accent outline; chosen = filled, and the letter becomes ✓.
**VD6 — diagram label.** "If you pick B: <short name>" while viewed; "You picked B: <short name> · your
answer" once chosen. `<short name>` is the option text up to its first full stop or 40 characters, whole
words. The label is `aria-live="polite"`.
**VD7 — keys.** ↑/↓ move the view and the focus between option rows; 1–N choose; both are ignored while
focus is in a textarea or input. Focus on a row = view it. Next is always active; only Send is disabled
until every question has an answer.
**VD8 — own answer and AI.** "Write my own answer" opens a textarea in place. The AI row is a quiet row.
Each shows one muted line in the diagram column at the same height ("Your own words — no diagram",
"The AI picks, and the run records it was left to the AI").
**VD9 — footer.** Progress dots (click to jump), "Answered x of N", the key hint (≥ 1024 px only), Back,
Next / "Send N answers". On a phone the footer stays on screen.
**VD10 — sign-off layout.** The document and the rail scroll separately. Rail order: You sign (version) /
Risks (count + titles) / Open questions (count) / Sign / Send back (the reason box opens in the rail) /
"In this document" — the document's headings, the current one marked. On a phone the rail becomes one
line at the top and Sign / Send back fill the footer.
**VD11 — dialog.** `role="dialog"`, `aria-modal="true"`, labelled by the question (or the section name on a
sign-off). Focus moves in and is trapped. Esc / Later return focus to the dock tab that opened it.

Decisions from this session:

**VD12 — changed lines are tinted (#24).** In a `flow`, every line that contains "◀" gets the accent tint,
and so does the line directly above and below it when that line starts with a box corner (`┌` `└`) or a
box side (`│`). The words stay in the text. A plain arrow with "◀" that is not a change is tinted too —
accepted, not a bug.
**VD13 — a viewer who cannot act (#25, evidence item 2).** The same panel opens, read-only: options are
not clickable, no textarea, no Send; the footer shows the controller's `waitingReason`, else the existing
"For <role> — only they or an admin can answer". Viewing (↑/↓, clicking a row) still switches the diagram.
**VD14 — the dimmed page (#25).** A click on the dimmed page does nothing. Only Later, ✕ and Esc close the
panel. This differs from the mockup (`src.html:791`) on purpose: typed drafts are not lost by a stray click.
**VD15 — a rail with missing facts (#25, evidence item 1).** Each rail row shows only when its source exists:
version from `section_artifacts[key].version` (or the gate's `current_artifact_versions`, or §03's newest
`feature_spec` packet version); risks from the same sources §11 already reads, and on §03 the spec
packet's own `risks`; open questions per VD18. With none of them, the rail keeps Sign / Send back and the
headings. The panel never drops to one column for a sign-off.
**VD16 — no new test (#25, K7).**
**VD17 — no separate reject verb on a question (#25, evidence item 4).** The panel's actions are the options,
"Write my own answer", "AI can decide" and Send. A refusal is written as an own answer. The question's
reject route is not called from the panel.
**VD18 — "Open questions" on the rail (#25).** The count of pending question items on this request whose
`stageKey` equals the sign-off's stage, from the same `requestFlowController` items the dock lists. No server field.
**VD19 — "AI can decide" keeps its wording and meaning** (`copy.ts:646`–`:648`, ADR 0246 D4, ADR 0248).
The mockup's "Let AI decide" was invented; the panel uses `AI_DECISION.button` and puts
`AI_DECISION.buttonAnswer` in the answer, exactly as today.
**VD20 — Later keeps drafts.** Answers typed or chosen are kept per approval id in the page instance
(never module-level, never storage) until the page unmounts.

## Existing System Fit

- `RequestActionDock` (`Dossier.tsx:1530`) keeps its tab strip, poll-safety (`:1561`–`:1567`) and
  `requestFlowController` items (`requestFlow.ts:105`). Its body moves into the panel.
- `openInDock` (`Dossier.tsx:3330`) is the one opener the "Waiting on you" links use; it opens the panel.
- The answer path is unchanged: one `DecisionActions` approve with `answers[]`
  (`Approvals.tsx:1626`); the server's `answer_sources` (`_helpers.py:6438`) needs the exact option text.
- `SectionCardBody` (`Dossier.tsx:803`) stays the one render path of a sign-off's content (ADR 0113 §1);
  the panel places it in the document column. `FeatureBriefLead` keeps "Unsigned context — not part of
  what you sign" wherever it sits.
- `level_1_decision` stays out of the dock (`requestFlow.ts:58`).

## Contract coverage

| Contract row | Acceptance # | Task file | Evaluation criterion # |
|---|---|---|---|
| C2, C3 | A1 | tasks/01 | 2 |
| C5 | A2 | tasks/01 | 3 |
| C4, C8 | A3 | tasks/01 | 4 |
| C8 | A4 | tasks/01 | 5 |
| C19, ADR 0239 | A5 | tasks/01 | 6 |
| C12 | A6 | tasks/01 | 7 |
| C13 | A7 | tasks/01 | 8 |
| C1, C11 | A8 | tasks/01 | 9 |
| — | A9 | tasks/01 | 1 |
| C6, C15, C18 | A10 | tasks/02 | 2 |
| C7 | A11 | tasks/02 | 3 |
| ADR 0262 §11 | A12 | tasks/02 | 4 |
| scenario | A13 | tasks/02 | 6 |

13 acceptance rows (A1–A13) → 13 criteria. A14–A17 belong to phase-b/98.

## Review Notes — regressions that pass a naive reading of the criteria

1. An old question (no `flow`) must open in the one-column 640 px panel — not an empty diagram box.
2. Clicking an option must not send anything; only Send does (A7).
3. Next must stay active with unanswered questions; Send must not.
4. Keys 1–N must not choose an option while the textarea has focus.
5. Closing with Later must keep the draft answers for that request in that page session (VD20).
6. The panel must never open on page load, on a poll, or after a tab resolves.
7. A second person's pending tab must not become actionable in the panel (VD13).
8. On a phone the footer must stay on screen and the diagram must not overflow the page at 390 px.
9. `level_1_decision` must stay out of the dock.
10. `flow` is rendered as text nodes only — never `dangerouslySetInnerHTML`, never through markdown.
11. The option click must put the option's text verbatim in the answer — no trim, no added label — or
    the answer source becomes `own_words`.
12. The tab that is active must survive a poll that resolves a different tab (phase-b/81 VD2).
13. No dialog opens on any page other than the request page (ADR 0211 §5).

## Files and map rows Mode B must edit

- `agent_monitoring/frontend/src/pages/Dossier.tsx` — dock, panel, sign-off body placement.
- `agent_monitoring/frontend/src/pages/Approvals.tsx` — the option type gains `flow?`, `users?`,
  `trade_off?`; the question thread's panel rendering.
- `agent_monitoring/frontend/src/copy.ts` — panel strings.
- `agent_monitoring/frontend/src/test/visual/story.tsx` — fixture data with `flow` (harness only, not a test).
- Docs (tasks/02): `docs/help/roles-and-reviews.md:47`, `:207`; `map/05-surface-map.md:308`;
  `map/01-feature-map.md:93`, `:161`, `:188`; `map/03-runtime-flows.md:124`; dated notes on ADR 0219, 0221.

## Constitutional Alignment — contradiction check (2026-10-12)

No seam is touched (K1): SPA and docs only. No closed decision is phrased as a fork. ADR 0219 and 0221 are
amended only by dated notes pointing at ADR 0262 (ADRs are append-only).
