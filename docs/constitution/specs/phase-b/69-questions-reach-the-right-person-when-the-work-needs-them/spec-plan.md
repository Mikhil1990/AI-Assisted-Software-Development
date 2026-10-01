# Spec Plan: Questions reach the right person, in their own words, when the work needs them

**Status:** `partial` · 2026-10-01 · unit U19 · decisions closed 2026-10-01; session A built (`tasks/01`+`02`, phase-b log 2026-09-24); **session B built 2026-10-01, uncommitted** (`tasks/03` Steps 1–6; route/bucket verified against a scratch DB, build passes). **Not verified:** the full `uv run pytest` (owner said not to run), `agent-cli ask` against a live `serve`, the §01/§03 counts card in a browser, Postgres. Flips to `built` when those are recorded · no migration · (B was `tasks/03`, which now carries the §01/§03 counts; `tasks/04` retired — dialog half by [ADR 0211](../../../../decisions/0211-the-inbox-and-home-show-one-row-per-request-every-decision-but-close-for-good-happens-inside-the-request.md)), no migration · ADRs [0203](../../../../decisions/0203-a-question-is-worded-for-the-person-who-answers-it-in-their-own-register-never-in-code-terms-for-a-business-persona.md)–[0206](../../../../decisions/0206-the-briefs-decisions-this-feature-needs-become-routed-questions-there-is-one-question-channel.md)
**Request:** [01-open-dossier](../../../requests/01-open-dossier/request.md) — [ADR 0209](../../../../decisions/0209-the-unit-of-work-is-the-owners-request-statements-are-captured-verbatim-and-read-back-before-decisions-close.md)
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** U19 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) · **Stream:** `agent-context` (session C is `frontend-ux`)
**Depends on:** U16 (phase-b/66, built — routing table, tagged questions, the thread component), U15 (the Feature Brief). Independent of U18.
**Governing ADRs:** [0203](../../../../decisions/0203-a-question-is-worded-for-the-person-who-answers-it-in-their-own-register-never-in-code-terms-for-a-business-persona.md) (amends 0199) · [0204](../../../../decisions/0204-questions-are-asked-when-the-work-needs-them-from-any-stage-to-any-stakeholder-and-only-a-blocking-question-pauses-its-work.md) (amends 0197 §2, spec 67 VD12) · [0205](../../../../decisions/0205-a-question-reaches-its-person-as-a-focused-dialog-that-opens-on-their-next-visit-one-question-at-a-time.md) (supersedes 0197 §6's "no new modal") · [0206](../../../../decisions/0206-the-briefs-decisions-this-feature-needs-become-routed-questions-there-is-one-question-channel.md) (amends 0194) · [0197](../../../../decisions/0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md) · [0198](../../../../decisions/0198-a-gate-question-answer-replays-when-the-producer-can-re-run-and-appends-to-the-brief-when-it-cannot-and-auto-coverage-never-answers-a-question.md) · [0106](../../../../decisions/0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md) · [0151](../../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md)

## Start here (Mode B sessions)

| Session | Task files | Reads first |
|---|---|---|
| **A** | [`tasks/01-the-register-and-on-demand-rules.md`](tasks/01-the-register-and-on-demand-rules.md) → [`tasks/02-the-briefs-decisions-open-as-questions.md`](tasks/02-the-briefs-decisions-open-as-questions.md) | ADRs 0203, 0204 §1–§2, 0206; U16's implementation-log entry |
| **B** | [`tasks/03-claude-code-asks-and-resumes.md`](tasks/03-claude-code-asks-and-resumes.md) — the only task file left (steps 1–5 the ask route; step 6 the §01/§03 counts, folded in from the old `tasks/04`) | ADR 0204 §3; ADR 0218 §6; this spec's VD7–VD9, VD11 |
| ~~**C**~~ | ~~`tasks/04`~~ — **folded into session B 2026-10-01**: the dialog half was retired by [ADR 0211](../../../../decisions/0211-the-inbox-and-home-show-one-row-per-request-every-decision-but-close-for-good-happens-inside-the-request.md) and built as U38 (phase-b/81); the §01/§03 counts became `tasks/03` step 6 | — |

Each task's Evaluation Criteria are verified in full before the next task starts. **No migration in
any session.** Everything new rides on existing columns: the question payload in the approval, the
brief's JSON column, and the run and ready-work shapes.

## Problem

The owner, 2026-09-24:

- A business stakeholder was shown technical questions and could do nothing with them.
- Questions come up at any time, for any stakeholder before or after the work, not only mid-build.
- What is needed is a focused dialog, like Claude Code's in-the-moment question.
- Questions should be asked one at a time, when needed, and framed by what the answer changes.

## Existing System Fit

- **The routing table** is `GATE_QUESTION_ROUTING` in `agent_monitoring/personas.py`. It has the
  rows `plan`, `level-2` and `build` (QA only), an import-time invariant, and
  `GATE_QUESTION_RULES_TEXT`, which is rendered into the prompts by `scripts/render_agent_rules.py`.
- **The only place a gate opens** is `plan_submissions._open_planning_question_gates`, which
  applies the routing check (422), dedup and the assignment chain.
- **The tag parser** is `agent_core/agents/feature_planning.py` around line 300. It degrades an
  out-of-vocabulary persona or kind to unset.
- **The brief** is drafted by `ProductUnderstandingAgent`'s persona pass
  (`product_understanding.py:66`, the `decisions_needed[].for`) and stored by
  `agent_core/cli/dossier.py:374` `set_dossier_feature_brief`. It is rendered by `Dossier.tsx`
  `FeatureBriefLead` (lines 409–421).
- **Ready-work** is `plan_submissions.ready_work()`, exposed as `GET /api/runtime/ready-work`,
  with the buckets `ready`, `sent_back`, `fix_ready` and `waiting_on_questions`.
- **The thread component** is the `hasQuestionThread` branch in `Approvals.tsx:491` onward. The
  app shell is `App.tsx`, with `ToastProvider` and the `<Outlet/>` at line 160.

## Decisions Required

All rows closed 2026-09-24 by owner rulings. None may be re-opened by a build session.

| # | Decision | State |
|---|---|---|
| 1 | ~~How a question is worded for the person answering it~~ | closed — [ADR 0203](../../../../decisions/0203-a-question-is-worded-for-the-person-who-answers-it-in-their-own-register-never-in-code-terms-for-a-business-persona.md) |
| 2 | ~~When questions are asked, and by which stages~~ | closed — [ADR 0204](../../../../decisions/0204-questions-are-asked-when-the-work-needs-them-from-any-stage-to-any-stakeholder-and-only-a-blocking-question-pauses-its-work.md) §1–§2 |
| 3 | ~~What waits while a question is open~~ | closed — ADR 0204 §4 (owner: pause only if it blocks) |
| 4 | ~~How a question reaches its person~~ | closed — [ADR 0205](../../../../decisions/0205-a-question-reaches-its-person-as-a-focused-dialog-that-opens-on-their-next-visit-one-question-at-a-time.md) (owner: opens on the next visit) |
| 5 | ~~The brief's "decisions this feature needs"~~ | closed — [ADR 0206](../../../../decisions/0206-the-briefs-decisions-this-feature-needs-become-routed-questions-there-is-one-question-channel.md) (owner: one channel) |
| 6 | ~~Notifications (email/Slack) for a waiting question~~ | closed — parked by the owner (P3, "not urgent"); not in this spec |

## Verified Decisions

1. **`PERSONA_QUESTION_REGISTER: Dict[str, str]`** goes in `personas.py`, keyed by every
   persona in `GATE_QUESTION_PERSONAS`. Each value is one paragraph: who the person is, the words
   they use, the words they never see, and what a good question to them looks like. The four
   business personas' entries each contain the sentence *"Never name a code identifier, field,
   table, enum, file, library or refactor."* An import-time check in
   `_validate_gate_question_routing` raises if any persona in `GATE_QUESTION_PERSONAS` lacks an
   entry.
2. **The rendered rules.** `GATE_QUESTION_RULES_TEXT` stays a plain string literal, because
   `render_agent_rules.py` reads it with `ast.literal_eval`. Its register lines are authored by
   hand, one line per persona matching the dict, and a new import-time check asserts that every
   persona key appears in the text. The same discipline already applies to its persona|kind
   pairs.
3. **The on-demand rule replaces "at most 2-3".** In `feature_planning.py` `SHARED_RULES`, the
   "Progressive clarification … ask at most 2-3 targeted questions" bullet becomes: *"Ask at the
   point where the answer changes what you produce next, and not before. Never ask what a later
   stage will know better. Mark each question `blocking` if you cannot produce this artifact
   without its answer; otherwise state your working assumption, mark it `assumed`, and carry
   on."* The same text is changed in the two places it appears in
   `claude_plugin/skills/feature-planning/SKILL.md` (the front-matter description and line 154),
   and the rendered block regenerates.
4. **Routing rows.** `GATE_QUESTION_ROUTING` gains `"intake": dict(_GATE_QUESTION_FULL_ROW)`, and
   `"build"` becomes `dict(_GATE_QUESTION_FULL_ROW)`. The U17 comment on `build` is rewritten to
   say that a Claude Code session asks through `POST /api/runtime/questions`, and that the hosted
   QE job still only records (ADR 0204 §1). The QA-only invariant stays unchanged: in every row,
   `qa_test_owner` is admitted only `test_adequacy`.
5. **The question shape, with no migration.** Each question dict inside the approval payload
   gains the optional keys `blocking: bool` and `assumed_option: str | None`. A question without
   `blocking` reads as blocking (ADR 0204 §4). The parser accepts a trailing `[blocking]` or
   `[assumed: <option>]` marker after the tag. When the marker is missing, it defaults to
   `blocking: true` and never rejects the question.
6. **Intake opening (ADR 0206 §2).** In `agent_core/cli/dossier.py`, immediately after
   `set_dossier_feature_brief`, each tagged `decisions_needed` item is converted to the question
   shape. The call is `_open_planning_question_gates(conn, org_id, run_id, dossier_id,
   questions, replay_action=None, replay_argv=None, stage="intake")` through the sanctioned lazy
   import. It is wrapped in `try/except`: any exception, including a 422 routing mismatch, is
   logged into dossier meta as `intake_question_error` and never raised. `for:` in the prompt
   becomes `persona` plus `kind`.
7. **The ask route.** `POST /api/runtime/questions`, authenticated by PAT or cookie, submit
   authority (ADR 0151), with the body `{dossier_id, stage, questions:[{text, persona, kind,
   options?, blocking, assumed_option?}]}`. `stage` must be a key of `GATE_QUESTION_ROUTING`,
   otherwise 422. The route calls `_open_planning_question_gates` with `replay_action=None`, and
   returns `{"opened": [approval_id…]}`. It does not open a second code path.
8. **`agent-cli ask`** takes `--dossier-id`, `--stage` (default `build`), and repeatable
   `--question "<[persona|kind] text>"` with the optional `--blocking` / `--assume <option>`.
   It posts to the route through `hosted_client` and prints the JSON reply. The
   `feature-build/SKILL.md` step reads: *"When you reach a point where a product or business
   answer changes what you write next, run `agent-cli ask`. If it blocks, tell the developer
   what you are waiting on and who has it, then stop that piece of work. Check `agent-cli
   ready-work` at the start of the next session."*
9. **The asker, and the `answered_questions` bucket.** Approvals have no asker column
   (`db.create_planning_question_approval(conn, run_id, patch_data_json, persona, assigned_to,
   tenant_id)` carries no initiator), so the asker goes into the existing `patch_data`, with no
   migration. `_open_planning_question_gates` gains a keyword-only
   `asked_by: Optional[str] = None`, written into `patch_data` beside `dossier_id`. The ask route
   passes `identity.user_id`. Planning and intake pass the run's or the dossier's `initiated_by`
   when it is known, else `None`. `ready_work()` adds the bucket `answered_questions`:
   `planning_question` approvals resolved in the last 14 days whose `patch_data.asked_by` equals
   the caller. It does **not** use `_mine()`'s admin widening (`_mine()` returns True for every
   admin, which would hand an admin everyone's answers). Each entry is `{approval_id, dossier_id,
   stage, question, answer, differs_from_assumption}`. The flag is true only when
   `assumed_option` is set and the chosen option differs from it. The 14-day window is a module
   constant, not a setting.
10. **The dialog (session C).** `components/QuestionDialog.tsx` is mounted once inside the
    authenticated shell in `App.tsx`. It fetches `GET /api/approvals?assigned_to=me&status=pending`
    once per page navigation and filters to `type === "planning_question"`. It sorts blocking
    questions first, then the oldest. It renders the existing thread, extracted from
    `Approvals.tsx` into a shared component and moved, not copied. **Later** writes the approval
    id into `sessionStorage` and nothing else.
11. **The §01/§03 cards.** `FeatureBriefLead` replaces the `decisions_needed` list with
    "*N questions open · M answered* — view", counting only the questions whose `persona` is the
    section's accountable persona (`_helpers.SECTION_ACCOUNTABLE_PERSONA`). The link goes to the Inbox
    filtered to that dossier. A brief whose items carry the old `for:` key still renders its
    list as stored (read-compat, no backfill).

    **Note 2026-09-25 (VD10, VD11):** [ADR 0211](../../../../decisions/0211-the-inbox-and-home-show-one-row-per-request-every-decision-but-close-for-good-happens-inside-the-request.md) supersedes ADR 0205 §2. There is no self-opening dialog — questions are answered on the request page only, in its "Waiting on you" section, and the Inbox shows one row per request. VD10 is withdrawn (`tasks/04`'s dialog steps are not built); VD11 stands, but its "view" link goes to the request page's `#waiting-on-you` section instead of the Inbox. Owner statements #17–#22 (request 01).

    **Note 2026-10-01 (VD5, VD7, VD8, VD9, VD11 — Mode A correction):** [ADR 0218](../../../../decisions/0218-a-question-for-an-earlier-stage-locks-the-live-stage-a-question-for-a-later-stage-does-not-exist-until-it-and-every-question-blocks.md) §6 retired `blocking` and `assumed_option` (the trailing-marker parse is already removed). Wherever VD5, VD7, VD8, VD9 say `blocking`, `--blocking`, `--assume`, `assumed_option` or `differs_from_assumption`, those are struck: every question blocks, and the `answered_questions` entry is `{approval_id, dossier_id, stage, question, answer}`. The ask route, `agent-cli ask`, the bucket and the `feature-build` step are still unbuilt and kept (owner, statement #24); the skill step drops "if it blocks". VD11 stands (statement #25). Session A is built; sessions B and C are folded into one task file, `tasks/03` (session B).

    **Note 2026-10-01 (owner, request 01 statement #27 — [ADR 0243](../../../../decisions/0243-a-specs-own-open-decisions-are-asked-through-the-one-question-channel-and-hold-its-sign.md)):** the one question channel now also carries the spec's own `decisions_required` rows — each becomes a question to its owner (`origin: "decisions_required"`, target stage `analysis` or `design`), a row already asked is never re-asked, the §11/§12 ratify, the packet sign and mark-ready return 409 naming any still open, and an answer moves the row to `decisions_verified` on every draft spec of the request. Review #11.

## Scope boundary — not in this spec

- Email or Slack notification of a waiting question (parked, P3).
- The QE agent opening gates. It still only records (spec 67 VD12).
- Any change to how an answer is replayed (ADR 0198 stands).

## Review Notes

1. **A technical question shown to a business persona is the defect this spec exists for.** The
   structural guard is the routing check, and every new opening path (intake, the ask route) goes
   through `_open_planning_question_gates`. A path that bypasses it is a regression, even if it
   "works".
2. **No render-time rewording** (ADR 0203 §3). Do not add a model call that "simplifies" a
   question when it is displayed.
3. **Intake must not fail over a question** (VD6). A broken tag costs the question, never the
   brief.
4. **The dialog is not a second answer path** (ADR 0205 §1). It posts to the same approve and
   reject routes with the same payload, and the thread component is moved, not duplicated.
5. **Nothing polls.** The dialog fetches on navigation; Claude Code reads `ready-work` at the
   start of a session.
6. **Admins are not prompted with other people's questions** in the dialog (ADR 0205 §2).
