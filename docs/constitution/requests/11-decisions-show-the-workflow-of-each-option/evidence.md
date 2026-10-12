# Evidence — request 11

Written by the evidence worker ([brief](../evidence-worker.md)). Facts only, never decisions.
Every item carries a `path:line` reference. Quotes of the owner go to statements.md, not here.
The request's own folder is never evidence.

**Gathered:** 2026-10-12 · **By:** Claude Code (VS Code) · claude-opus-5-5 — opening pass only; the
frontend facts were read from code, not seen in a browser. A full evidence pass is still owed.

## SCENARIO TODAY

| Scenario step | What happens today | `path:line` |
|---|---|---|
| I open a question on a request | It opens in the corner dock: fixed bottom-right, `w-[min(26rem,…)]` (416 px), content in a `max-h-[70vh]` box that scrolls | `agent_monitoring/frontend/src/pages/Dossier.tsx:1575`, `:1609` |
| I see the full question and its options | In a question tab the order is: assignee row → earlier learnings → unsigned brief lead → the whole brief log → the question card last | `agent_monitoring/frontend/src/pages/Dossier.tsx:2780`, `:2790`, `:2817`, `:2818` |
| …and beside them a diagram of each option | No diagram. An option is `{ text, recommended }` only | `agent_monitoring/frontend/src/pages/Approvals.tsx:696` |
| When I switch the option the diagram changes | An option only fills the answer box; nothing is preselected (unit A7) | `agent_monitoring/frontend/src/pages/Approvals.tsx:1337` |
| A sign-off opens in the same large panel | A sign-off tab renders `SignoffTabBody` in the same 416 px dock | `agent_monitoring/frontend/src/pages/Dossier.tsx:1277`, `:1625` |

## KNOWN

- One approval holds several questions for one persona (`patch_data.questions[]`), one gate per
  persona — `agent_monitoring/plan_submissions.py:184`.
- Dock tab labels are cut at `max-w-[12rem]` — `agent_monitoring/frontend/src/pages/Dossier.tsx:1591`.
- Production numbers, from the prod snapshot of 2026-10-12 (`~/.cache/vyomgrid-spec96/snap.db`,
  read-only, operator-only; no row is copied here):
  - 109 question gates, 112 questions; by stage: intake 67, level-2 28, plan 10.
  - Since recommendations exist (ADR 0239), 25 answers have a recorded source: 18 took the
    recommendation, 3 "AI can decide", 4 own words.
  - Question text length: median 171 characters, p90 333, max 532.
  - 7 questions come from a spec's open decisions (`origin: decisions_required`). They carry no
    options and no recommendation. All 3 since 2026-10-02 were answered "AI can decide".
- The mockup (invented content), kept in this request's `mockup/` folder (copied from
  `~/.cache/vyomgrid-hitl-mockup/`): `index.html`, source `src.html`, 41 screenshots in `shots/` at 1440, 1024, 768 and 390 px, light and dark. Measured
  with Playwright: no diagram overflows at any width; option text 15 px; option text at most
  ~417 px wide at 1440 (about 55 characters a line); the footer stays on screen at 390 px. What it
  shows beyond the starting layout:
  - the "recommended" tag sits inside the option text, top right;
  - the one-column layout starts below 900 px; from 600 to 899 px the Users / Trade-off lines sit
    beside the diagram;
  - on a phone the question scrolls away and the diagram sticks to the top; the diagram font
    shrinks so 48 characters fit (~11 px at 390 px);
  - the diagram box keeps one height per question (its longest diagram), so nothing jumps;
  - the sign-off rail adds a list of the document's own headings; the document and the rail
    scroll on their own; on a phone the rail is one line at the top and Sign / Send back sit in
    the footer;
  - Next is always active; Send is disabled until each question has an answer; keys 1–4 are
    ignored while the person types.

- Every model-written question producer reads one rules text, `GATE_QUESTION_RULES_TEXT` —
  `agent_monitoring/personas.py:367`: Feature Planning `agent_core/agents/feature_planning.py:68`,
  `:154`, `:332`; QE `agent_core/agents/qa_engineering.py:51`; Claude Code's skills through
  `scripts/render_agent_rules.py:85`. **Intake is the exception:** it imports the text
  (`agent_core/agents/product_understanding.py:18`) and its prompt says "per the question rules
  above" (`:155`), but the text is never inserted into the prompt.
- Spec-decision questions are built by the server from the spec's `decisions_required` rows: only
  `question`, `persona`, `target_stage`, `origin` are copied; `why_blocks` is not —
  `agent_monitoring/plan_submissions.py:374`–`:398`.
- Feature Planning's questions are a line format, not JSON: a question line
  `[persona|kind|target_stage] text`, then one `* option (recommended)` line per option —
  `agent_core/agents/feature_planning.py:523`–`:524` (`_OPTION_LINE_RE`, `_RECOMMENDED_SUFFIX_RE`),
  parsed in `_parse_plan_output` `:833`, options built at `:897`. A multi-line diagram has no place
  in this format today.
- Intake keeps only `text` and `recommended` from each option and drops any other key —
  `agent_core/agents/product_understanding.py:273`–`:289`.
- The server copies only `question`, `owner_persona`, `why_blocks` from each open
  `decisions_required` row — `agent_monitoring/plan_submissions.py:535` (`_ledger_rows`).
- Claude Code's `agent-cli ask` takes `--question "[persona|kind] text"` only; it sends no options
  and no recommendation — `agent_core/cli/native.py:655`–`:683`, `agent_core/cli/_main.py:924`.
- The answer's source (ADR 0239 §2) is set by exact text match against the options —
  `agent_monitoring/api/_helpers.py:6449`.
- Docs that name the corner pop-up or the dock: `docs/help/roles-and-reviews.md`,
  `docs/constitution/product/map/01-feature-map.md`, `03-runtime-flows.md`, `05-surface-map.md`.

### Second pass — 2026-10-12, session 1 (`frontend-ux`), items 1–8 of the hand-over prompt

Read from code and the mockup source; nothing seen in a browser this pass.

1. **Sign-off rail facts, per item that reaches the dock.** The dock lists one sign-off per open
   section from the server's `section_signers` — §01, §03, §10 (an `approvals` gate:
   `feature_scope`, `feature_spec`, `test_coverage`) and §11, §12 (direct-ratify, no approvals row:
   `direct_ratify` is `kind == "section"`) — `agent_monitoring/frontend/src/pages/requestFlow.ts:27`,
   `:31`–`:40`, `:117`–`:139`; `agent_monitoring/api/_helpers.py:2017`–`:2023`.
   - **Version:** each section's artifact carries `version` and `last_signed {version, at, by}` —
     `agent_monitoring/frontend/src/types.ts:776`–`:782`; a gate carries `current_artifact_versions`
     against its `artifact_refs` — `types.ts:135`–`:141`; §03's spec is the newest `feature_spec`
     packet's `version` — `pages/Dossier.tsx:266`–`:269`.
   - **Risks:** shown on §11 only — the spec packet's `risks` and the after-build QE `risks`, as two
     `FeatureRiskLayer`s — `pages/Dossier.tsx:853`, `:865`, `:983`–`:1004`. The §03 packet carries the
     same `risks` field (`:853` reads it off that packet) but §03's card does not show them.
   - **Open questions:** no field counts them for a sign-off. The server lists a stage's still-open
     spec-decision questions (`spec_decision_questions`) and refuses a sign-off while they are open —
     `agent_monitoring/api/_helpers.py:1982`, `:2000`–`:2014` (`spec_decision_questions`, `open_spec_decisions`). The SPA already holds every pending question on
     the request with its stage (`requestFlow.ts:140`–`:160`, `stageKey`).
   - **Direct-ratify sections (§11, §12)** have no approvals row; Sign / Send back are the page's own
     ratify / send-back calls — `pages/Dossier.tsx:1418`–`:1461`. They still carry a version
     (`section_artifacts`), and §11 carries risks.
   - **A sign-off with no packet:** §03 without a spec shows "No spec yet …" — `pages/Dossier.tsx:940`–`:950`.
2. **A viewer who cannot act** sees the same tab with every control off, and one line where the
   controls would be: the waiting reason, else "For <role> — only they or an admin can answer" —
   `pages/Dossier.tsx:1414`–`:1417`, `:1517`–`:1522`, `:2828`. On a question the option buttons, the
   textarea and the decision footer are off or hidden (`pages/Approvals.tsx:1309`, `:1329`, `:1357`,
   `:1606`); the assignee row shows only when the viewer can act (`pages/Dossier.tsx:2779`).
   `canAct` / `waitingReason` come from one controller; at most one item is live —
   `requestFlow.ts:105`–`:187`.
3. **Every place that opens or focuses the dock:** (a) a dock tab click — `pages/Dossier.tsx:1580`–`:1591`;
   (b) the "Waiting on you" links, through `openInDock` (sets the tab, un-collapses, focuses the tab) —
   `:3330`–`:3334`, `:3416`–`:3424`. No URL hash or query opens it; `#request-dock` is only the link's
   `href` and is prevented (`:3419`–`:3421`). The active tab is reseated only when the item set changes
   (poll safety) — `:1561`–`:1567`.
4. **Several questions in one approval** render as one list; each has "AI can decide", one button per
   option, and a textarea — `pages/Approvals.tsx:1279`–`:1366`. An option click puts `opt.text`
   verbatim into that question's answer (`:1332`); "AI can decide" puts the literal "AI can decide"
   (`:1312`, `copy.ts:646`–`:648`). One Send (`DecisionActions`, `answers={answerDraft}`) sends all
   answers together and is blocked until every answer has text — `:1626`–`:1631`. The question gate
   also offers the reject verb, whose reason "is used as the answer" — `:1613`–`:1618`. The server sets
   each answer's source by exact match, AI delegation first — `agent_monitoring/api/_helpers.py:6438`–`:6456`.
5. **`level_1_decision` is still out of the dock:** `pageDecisionGates` drops it —
   `pages/requestFlow.ts:56`–`:59`.
6. **Docs that name the pop-up / dock:** `docs/help/roles-and-reviews.md:47`, `:207`;
   `docs/constitution/product/map/05-surface-map.md:308`; `map/01-feature-map.md:93`, `:161`, `:188`;
   `map/03-runtime-flows.md:124`. `docs/architecture/workflows/` and `docs/architecture/06*` do not name it.
7. **Finding the changed lines of a diagram in real data.** ADR 0263 §1 asks the model to mark the
   changed step in words ("◀ new"). The mockup tints lines it wrote with a leading `!`, an authoring
   marker the AI will not write — `mockup/src.html:339`–`:346`, `:662`. So in real data the only
   signal is the text "◀" inside a line; the mockup also uses "◀" for an arrow that is not a change
   (`" Backend refuses the batch ◀─────┐"`, `src.html:374`).
8. **Local checks of the request page.** Two recipes exist: (a) the visual harness — `?view=dossier`
   renders the real `DossierPage` against fixed data with `fetch` replaced, no server —
   `agent_monitoring/frontend/src/test/visual/story.tsx:1`–`:6`, `:122`, `:368`; run by
   `npm run test:visual` (Playwright, `package.json:11`); (b) a live stack — scratch SQLite migrated by
   Alembic, `uvicorn agent_monitoring.api:create_app --factory`, a cookie from
   `auth.create_session_token`, Playwright on `/app/orgs/local/dossiers/<id>` —
   `docs/status/phase-b-implementation-log.md:12920`–`:12927`.
9. **No migration.** Questions and options live in the approval's `patch_data` JSON, parsed in the
   SPA — `pages/Approvals.tsx:703`–`:713`; a new `flow` key needs no schema change.
10. **Mockup closing rule:** a mousedown on the dimmed page closes the panel, same as Later —
   `mockup/src.html:791`; Esc too — `:768`.

### Third pass — 2026-10-12, session 2 (`agent-context`), for phase-b/98

Read from code; nothing run.

1. **The ask route already keeps options.** `POST /api/runtime/questions` copies every key of each
   question dict into the stored question — `agent_monitoring/api/_app.py:1843`–`:1847`; its body
   doc names `options?` — `agent_monitoring/api/_helpers.py:461`–`:464`. Only the CLI drops them:
   `agent-cli ask` builds `{question, persona, kind}` from `--question` — `agent_core/cli/native.py:671`–`:679`.
   So a Claude Code question carries no recommendation today either.
2. **The QE agent opens no question gate.** Its reply has one optional `question` string
   (`agent_core/agents/qa_engineering.py:59`, `:287`), appended to the coverage notes as
   "Question for the signer" — `agent_core/cli/qe_draft.py:217`–`:218`. It has no options.
   (Answers the UNKNOWN below.)
3. **The Design run does not write `decisions_required`.** The Analysis prompt
   (`agent_core/agents/feature_planning.py:198`) and the legacy full prompt (`:110`) write them, one
   line each, `- [persona] <question> — blocks: <why>` (regex `:496`, parser `_parse_decisions` `:668`).
   The Design prompt has no such heading (`:348`–`:375`); Design carries the Analysis rows forward
   as whole dicts through `resolve_carried_decisions` — `agent_core/cli/plan_build.py:725`–`:730`.
   Neither is JSON.
4. `FeaturePlanResult.decisions_required` is typed `List[Dict[str, str]]` —
   `agent_core/context/context_bus.py:182`; `questions` is already `List[Dict[str, Any]]` (`:159`).
5. The server reduces each open row to exactly `question`, `owner_persona`, `why_blocks` as strings —
   `agent_monitoring/plan_submissions.py:331`–`:337` (`_ledger_rows`), used at `:535` and on the
   supersede carry at `:553`. `_ask_spec_decisions` builds `{question, persona, target_stage, origin}`
   only — `:385`–`:398`.
6. The clarify loop takes any stripped line that starts with "-" as a new question —
   `agent_core/agents/feature_planning.py` `_parse_plan_output` (the `line.startswith("-")` branch
   after `:877`). A diagram line that starts with "-" would be read as a question.
7. Claude Code's `submit-plan` sends no `decisions_required` — `agent_core/cli/native.py:601`–`:610`.
8. `scripts/render_agent_rules.py` renders `GATE_QUESTION_RULES_TEXT` into the skills and the QE
   prompt file (`:80`–`:86`); plugin and wheel are at 0.7.4 — `claude_plugin/.claude-plugin/plugin.json:3`,
   `pyproject.toml:7`. The planning and intake keys carry `max_tokens` 32000 — `config/local.json`
   (ADR 0160).

## UNKNOWN

- Whether the panel layout holds with real production questions (max 532 characters) — the mockup
  uses invented text up to ~230 characters. Searched: the mockup only.
- How box-drawing characters render in the fonts customers have (SF Mono, Menlo, Consolas). The
  screenshots used DejaVu Sans Mono, where `▼` leaves a small gap under `│`. Searched: the
  screenshots only.
- ~~Whether the QE agent asks questions at all~~ — answered in the third pass, item 2: it opens no
  question gate.
- ~~Where the sign-off rail's facts come from~~ — answered in the second pass, item 1.

## CONFLICTING

- The scenario of request 04 says "a corner pop-up shows my question or sign-off" —
  `docs/constitution/requests/04-dossier-states-and-question-order/request.md` · vs · this
  request's drafted scenario, where a question and a sign-off open in a large centred panel.
- ADR 0263 §5 says the shared rules reach Claude Code "through the rendered skills" —
  `docs/decisions/0263-…md` §5 · vs · `agent-cli ask` can carry no options, so a Claude Code
  question cannot carry a diagram even when the skill tells it to draw one —
  `agent_core/cli/native.py:679`. **Resolved 2026-10-12 (#27):** `agent-cli ask` gains options;
  the route already keeps them (third pass, item 1).

## NEED MORE EVIDENCE

Written by the decider. The worker answers each item in place, below it, then marks it `answered`.
