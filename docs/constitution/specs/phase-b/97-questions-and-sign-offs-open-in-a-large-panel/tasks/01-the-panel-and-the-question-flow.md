# Task 01 — The dock becomes a launcher; questions open in the large panel, one at a time

**Spec:** [phase-b/97](../spec-plan.md) · VD1–VD9, VD11–VD14, VD16, VD17, VD19, VD20 · session A · no migration · SPA only

## ⚠️ Before you start

- Read the spec's Verified Decisions and all thirteen Review Notes now, not at review time.
- Open `mockup/index.html` in a browser and click through it; keep `mockup/shots/` beside you. The layout
  is the target. Where a VD differs (VD13 read-only viewers, VD14 dimmed page, VD17 no reject, VD19 "AI can
  decide"), the VD wins.
- Read before editing: `pages/Dossier.tsx:1517`–`:1645` (`NotYoursNote`, `RequestActionDock`), `:2744`–`:2840`
  (`RequestDecisionCard`), `:3320`–`:3340` (`openInDock`); `pages/Approvals.tsx:684`–`:731` (question parse),
  `:1272`–`:1370` (question thread), `:1600`–`:1640` (footer); `pages/requestFlow.ts:105`–`:195`.
- Nothing under `agent_core/`, no route, no migration. No new test (K7). No commit (K8).

## Steps

1. **Option type.** Widen the question option type in `Approvals.tsx:696` to
   `{ text: string; recommended: boolean; flow?: string; users?: string; trade_off?: string }`.
   Unknown keys are ignored. Nothing else in the parse changes.
2. **Dock as launcher.** `RequestActionDock` keeps its tab strip, its `id="request-dock"`, its
   poll-safety effect and its collapse button. Its body no longer renders the question or sign-off
   content. A tab click sets the active id and opens the panel. `openInDock` opens the panel for that id.
   Nothing else opens it (Review Note 6).
3. **The panel shell** (one component, mounted once inside `DossierPage`, state in the page instance):
   a fixed backdrop + centred dialog with VD1 widths, VD2 breakpoints and VD11 dialog rules. The backdrop
   does not close it (VD14). Header: the item label and ✕. Later and Esc close it and return focus to the
   dock tab.
4. **Question layout.** For a `question` item, in this order: the question text in full; the option rows
   (VD5) with "Write my own answer" and the "AI can decide" row (VD8, VD19); the diagram column (VD4, VD6,
   VD12) when any option of this question has `flow`; then, folded at the bottom, the earlier learnings,
   the unsigned brief lead (with its "Unsigned context — not part of what you sign" label) and the brief log.
   An option with no `flow`, when another option has one, shows "No diagram for this option". `users` and
   `trade_off` show as two lines under the diagram when present.
5. **One at a time.** "Question x of N", progress dots, Back / Next (always active), "Send N answers"
   disabled until every answer has text (VD7, VD9). Choosing an option sets that question's answer to
   `opt.text` verbatim; "AI can decide" sets `AI_DECISION.buttonAnswer`; the textarea sets own words. Send
   calls the same `DecisionActions` approve path with `answers[]` as today. Drafts persist per approval id
   in the page instance (VD20).
6. **Keys.** VD7: ↑/↓ view + focus, 1–N choose, both ignored in a textarea/input.
7. **Read-only viewers.** When `canAct` is false, VD13.
8. **Phone.** Below 768 px full screen; VD3 sticky diagram and font; footer always on screen.
9. **Fixture.** In `test/visual/story.tsx` `?view=dossier`, add one pending approval with 3 questions:
   Q1 four options each with a `flow` (one containing "◀ new" inside a box), `users`, `trade_off`; Q2 a
   `flow` over 48 columns wide; Q3 no options' `flow`. Add a second pending approval assigned to another
   user. This is harness data, not a test.
10. Append the implementation-log entry (`docs/status/phase-b-implementation-log.md`, stream `frontend-ux`).

## Evaluation Criteria

Local stack for 2–8: the real `uvicorn agent_monitoring.api:create_app --factory` on a scratch SQLite DB
migrated by Alembic, a session cookie from `auth.create_session_token`, Playwright on
`/app/orgs/local/dossiers/<id>` (recipe: `docs/status/phase-b-implementation-log.md:12920`–`:12927`). Seed
the scratch DB with the same three questions as Step 9 in one `planning_question` approval's `patch_data`.

1. `cd agent_monitoring/frontend && npx tsc --noEmit && npm run build` — both exit 0. **(A9)**
2. On page load the panel is absent (`[role=dialog]` count 0), and still 0 after two poll intervals (6 s).
   A dock tab click → count 1; Esc → 0 and focus is on that dock tab; a "Waiting on you" link click → 1.
   **(A1)**
3. The panel shows "Question 1 of 3". With no answers, Next is enabled and "Send 3 answers" is disabled;
   after answering all three, Send is enabled; one click sends one request whose `answers` has length 3.
   **(A2)**
4. On open, Q1's diagram label reads "If you pick A: …" and no option row has the chosen state; ArrowDown
   → the label reads "If you pick B: …" and the diagram text equals option B's `flow`; a click on C →
   "You picked C: … · your answer". **(A3)**
5. Q3 (no `flow`) renders a dialog no wider than 640 px and no element with the diagram-box role/class.
   **(A4)**
6. Choose the recommended option on Q1, another option on Q2, type own words on Q3, Send; the approval's
   stored `answer_sources` is `["recommendation", "other_option", "own_words"]`. **(A5)**
7. In Q1's diagram, every line containing "◀" and its box neighbours carry the tint class; the diagram
   box has computed `white-space: pre`; a `flow` containing `<b>x</b>` renders the literal characters (no
   `<b>` element). **(A6)**
8. Signed in as a member who is not assigned, the second approval opens in the panel with 0 enabled option
   buttons, 0 textareas, no Send, and the waiting line in the footer; ArrowDown still changes the diagram.
   **(A7)**
9. Screenshots at 1440, 1024, 768 and 390 px, light and dark, of states `q1-a-viewed`, `q1-b-chosen`,
   `q2-long-b-viewed`, `q3-no-diagram`, saved next to and compared by name with `mockup/shots/`
   (`<width>-<theme>-<state>.png`); the owner-visible differences are listed in the log. At 390 px:
   the dialog fills the viewport, the diagram's `top` stays 0 after scrolling the question, the footer's
   bottom ≤ viewport height, and `document.documentElement.scrollWidth` ≤ 390. **(A8)**
10. Review Notes 2, 4, 5, 9, 12 and 13 each checked once and the result written in the log.
