# Evidence — request 07

Written by the evidence worker ([brief](../evidence-worker.md)). Facts only, never decisions.
Every item carries a `path:line` reference. Quotes of the owner go to statements.md, not here.
The request's own folder is never evidence.

**Gathered:** 2026-10-01 · **By:** Claude Code · claude-opus-5-5 (same session as opener and decider)

Production figures below come from a read-only snapshot taken 2026-10-01 13:28 UTC with
`uv run agent-cli proddb --keep-db <scratchpad>/snap.db` (CLAUDE.md §6 route), queried with
`sqlite3 mode=ro`. The snapshot is a session scratch file, not in the repo; it is cited as
`proddb 2026-10-01`.

## SCENARIO TODAY

The scenario is `owner to state`, so these rows follow the flow item #13 describes: a question is
asked, shown, answered, recorded, and read back.

| Flow step | What happens today | `path:line` |
|---|---|---|
| Intake asks (brief's "decisions needed") | The brief prompt asks for `options` "only when genuinely choosing between named options"; options are a plain string list with **no recommended mark**. Each tagged item opens a `planning_question` gate at stage `intake`. | `agent_core/agents/product_understanding.py:77`, `:122`, `:248-249`; `agent_core/cli/dossier.py:454-471` |
| Analysis / Design / plan asks | The planning prompt allows 2–4 options per question with **at most one** marked ` (recommended)`, and none for an open-ended question. Parsed to `{text, recommended}`. | `agent_core/agents/feature_planning.py:69-73`, `:651-657` |
| One gate per persona opens | `_open_planning_question_gates` writes `{dossier_id, asked_by, round, stage, questions, planning_replay_*}` to `approvals.patch_data`. No options/recommendation field is added at open time; options ride inside each question dict. | `agent_monitoring/plan_submissions.py:98-215` (payload `:198-207`) |
| Question shown | The card shows the question, one button per option with a "recommended" badge on the marked one, and an empty free-text box. A button only **fills** the box; it never submits or preselects. | `agent_monitoring/frontend/src/pages/Approvals.tsx:1270-1312`; the request page reuses the same card, `agent_monitoring/frontend/src/pages/Dossier.tsx:69`, `:1473` |
| Answer submitted | Approve without `answers` is a 422. The answers are stored as a **list of strings** on `patch_data.answers`; who/when are `resolved_by`/`resolved_at`. Nothing records whether the text came from an option, which option, or whether it was the recommended one. | `agent_monitoring/api/_helpers.py:5948-5972` |
| Answer passed on | The answer is appended to the Feature Brief as `Q: … / A: <text>` and, for a producer that can re-run, replayed as a `--clarifying-answers` file built from the same strings. | `agent_monitoring/api/_helpers.py:5919-5945`, `:6147-6155`, `:6262-6351` |
| Answer shown afterwards | A resolved card shows the stored answer string as plain text, or "No answer recorded". | `agent_monitoring/frontend/src/pages/Approvals.tsx:1266-1267` |

## KNOWN

**Question fields today**

- A gate question is a dict `{question, persona, kind, target_stage, options?}`; `blocking` was retired by ADR 0218 §6 (spec phase-b/79, built). — `docs/decisions/0218-a-question-for-an-earlier-stage-locks-the-live-stage-a-question-for-a-later-stage-does-not-exist-until-it-and-every-question-blocks.md:39`, `:130-138`; `docs/constitution/specs/phase-b/79-question-stage-tags-and-ordering/spec-plan.md:1-3`
- There is an options field on planning questions (`options: [{text, recommended}]`) — `agent_core/agents/feature_planning.py:651-657`; the SPA type is `options?: { text: string; recommended: boolean }[]` — `agent_monitoring/frontend/src/pages/Approvals.tsx:671`.
- There is no separate "recommended option" field; the recommendation is a boolean on one option. — `agent_core/agents/feature_planning.py:655-657`
- Intake questions (the brief's `decisions_needed`) carry `options` as a list of strings, with no recommended flag; the intake prompt does not ask for one. — `agent_core/agents/product_understanding.py:77`, `:122`, `:248-249`; `agent_core/cli/dossier.py:470`
- ADR 0114 §4(a) closed the option rule: the agent may mark **one** option as its recommendation and **may never preselect it**; the answer box starts empty and a human still answers. — `docs/decisions/0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md:101-109`
- ADR 0204 §4's `assumed_option` / `differs_from_assumption` (a non-blocking question carrying an assumed option) was retired with `blocking` by ADR 0218. — `docs/decisions/0204-questions-are-asked-when-the-work-needs-them-from-any-stage-to-any-stakeholder-and-only-a-blocking-question-pauses-its-work.md:82-85`, `:104`; `docs/decisions/0218-…-every-question-blocks.md:133-138`
- ADR 0206 §1 shapes intake items `{question, persona, kind, options?, blocking}` and opens them through the one question channel at stage `intake`. — `docs/decisions/0206-the-briefs-decisions-this-feature-needs-become-routed-questions-there-is-one-question-channel.md:27-40`
- ADR 0203: a question, and per ADR 0218 §7 its options, are worded in the answering persona's register. — `docs/decisions/0203-a-question-is-worded-for-the-person-who-answers-it-in-their-own-register-never-in-code-terms-for-a-business-persona.md:1`; `docs/decisions/0218-…-every-question-blocks.md:40-44`

**How an answer is stored and shown**

- Planning-question answers are free text, stored as `patch_data.answers: [str]`. — `agent_monitoring/api/_helpers.py:5966-5968`
- The brief append and the replay file carry the answer string only. — `agent_monitoring/api/_helpers.py:5936-5940`, `:6147-6155`
- The other question channel, product questions (onboarding), stores `answer_option` and `answer_text` as separate columns plus `answered_by`. — `agent_monitoring/db_sqlite.py:3417-3425`, `:3466-3485`; UI `agent_monitoring/frontend/src/pages/product/questions.tsx:49-53`

**Delegation records that exist, and what they cover**

- ADR 0035: "Only a human decision ratifies. Agent output is never a signature, however confident." — `docs/decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md:24`
- ADR 0045 §5: the admin is the first substitute decider; a substitute decision is attributed to the admin and flagged as a substitution. It is a person standing in for a person, not an agent. — `docs/decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md:83-97`
- ADR 0053: "auto" is a standing per-persona, per-feature admin delegation in `dossier_persona_delegations`; a job asks the model for a verdict and resolves the gate with `resolved_by = enabling admin`, recording `{auto, enabled_by, model, verdict, rationale, recommended_at}` on `patch_data`. It covers `feature_scope`, `feature_spec`, `test_coverage` only. — `docs/decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md` §2–§5; `agent_monitoring/db_sqlite.py:2092`, `:2108`; `agent_core/cli/dossier.py:683-770`
- ADR 0198 §3: auto coverage **never answers a question** — the auto job refuses while a gate question for that persona is pending, because "a model answering it on the human's behalf is a materially different act". — `docs/decisions/0198-a-gate-question-answer-replays-when-the-producer-can-re-run-and-appends-to-the-brief-when-it-cannot-and-auto-coverage-never-answers-a-question.md:83-96`; code `agent_core/cli/dossier.py:759`
- ADR 0062: a `recommendations` table holds advice on a pending approval ("advice, never a signature"); it is a separate record type, not an approval row. — `docs/decisions/0062-recommendations-are-their-own-record-type-never-an-approval-row.md:1`; `agent_monitoring/db_sqlite.py:2601-2631`
- No existing record covers "the answerer chose to accept the agent's recommendation". — searched `agent_monitoring/api/_helpers.py` (`_approve_planning_question`), `agent_monitoring/db_sqlite.py`, `agent_core/cli/dossier.py`; grep for `trust`/`delegat` in `agent_monitoring/` and `agent_core/` finds only the ADR 0053 auto path and cloud delegation panels.

**What the incident's questions looked like (request `422e003c`, proddb 2026-10-01)**

- The audit entry (2026-09-30) states #13 but does not quote the questions. — `docs/status/product-brain-and-repo-docs-correction.md:73-74`
- The request had 10 question rows: 6 at `intake`, 4 at `level-2`. — proddb 2026-10-01, `approvals.type='planning_question'`
- All 6 intake questions had **no options**. Five were answered by the owner in free text: "i trust your judgement" (product_manager), "i trust your recommendation" ×3 (ux_designer, domain_expert, security_compliance), "I will trust your recommendation on this" (tech_lead). One (qa_test_owner) was killed 2026-09-27. — proddb 2026-10-01
- The five "trust" answers went into the brief verbatim as `A: i trust your recommendation` etc. — proddb 2026-10-01, `dossiers.feature_brief_json.appends`
- The intake questions were open-ended, e.g. "What should the explanation screen say before the phone asks for SMS access…" (ux), "Which senders should count as banking or payment… and how do we tell…" (domain_expert), "How should the SMS collector plug into the collection path…" (tech_lead). The product_manager question named two choices in its own text ("same pause switch… or its own separate control"). — proddb 2026-10-01
- All 4 `level-2` questions had 3 options with one marked recommended. Three were answered by clicking an option; in each, the answer string equals the recommended option's text. One (security_compliance, the Android default-SMS-handler question) was killed. — proddb 2026-10-01
- The spec was signed at 22:16:59; the intake "trust" answers arrived 22:18:07–22:21:47. — `docs/status/product-brain-and-repo-docs-correction.md:57-58`; proddb 2026-10-01 `resolved_at`

**Across all of production (proddb 2026-10-01, 87 question rows)**

- `intake`: 50 questions, 2 with options (plain strings), 0 with a recommended option; all 8 answers containing "trust" are at intake.
- `level-2`: 28 questions, 25 with options, 22 with a recommended option; 8 answers equal the recommended option's text.
- `plan`: 3 questions, all with a recommended option, all 3 answered with it.
- no `stage` (older rows): 6 questions, all with a recommended option, none answered with it.

**Which questions have an obvious recommendation**

- The planning prompt itself splits questions into "a small set of plausible answers" (options, at most one recommended) and "open-ended" (no options). — `agent_core/agents/feature_planning.py:69-73`
- In `422e003c`, the four `level-2` questions were multiple-choice with a recommendation; the intake questions asked for wording, a list, or a design ("what should the screen say", "which senders"), with no options. — proddb 2026-10-01
- The level-2 recommended options that were picked assumed an existing collector path ("SMS is a second producer on the same path"; "The existing collector path already dedups"), which the audit found the docs claimed but the code did not back. — proddb 2026-10-01; `docs/status/product-brain-and-repo-docs-correction.md:33-41`

**Interaction with #8 / ADR 0218 and #11 / ADR 0206**

- ADR 0218 (built, spec phase-b/79): every question blocks; an earlier-stage question locks the whole live stage until answered; later-stage questions do not exist until that stage. Status: Proposed, §1–§7 reviewed and closed for spec S6. — `docs/decisions/0218-…-every-question-blocks.md:3`, `:29-39`
- So a delegated answer, whatever it records, is what unlocks a stage under ADR 0218. — `docs/decisions/0218-…-every-question-blocks.md:31-38`
- ADR 0206 / U19 is **partly built**: session A (`tasks/01` + `tasks/02`) is logged as built on 2026-09-24, and the intake opener (`dossier.py:454`) and `asked_by` (`plan_submissions.py:133`) carry U19 markers. — `docs/status/phase-b-implementation-log.md:12764`; `agent_core/cli/dossier.py:454-471`; `agent_monitoring/plan_submissions.py:133-135`

## UNKNOWN

- How the SPA renders an intake question whose `options` are plain strings: the card reads `opt.text` / `opt.recommended` (`Approvals.tsx:1288-1291`), so a string option may show an empty button. Not run in a browser. — searched `Approvals.tsx:671`, `:1273-1297`; `product_understanding.py:248-249`
- What the Design/Analysis model did with a brief line `A: i trust your recommendation` (whether it treated it as "use your own choice"). No run transcript was read. — searched proddb `approvals`, `dossiers.feature_brief_json`; no LLM transcript store checked
- Whether any non-owner person has answered a question in production (all `422e003c` answers are `mikhil.shetty@vyomgrid.com`). Not counted across orgs. — proddb 2026-10-01

## CONFLICTING

- #11 / ADR 0206 is called "decided, not built, 3 Mode B sessions waiting" — `docs/status/product-brain-and-repo-docs-correction.md:156-157`, and the spec Status line reads `decisions-closed`, ready to schedule — `docs/constitution/specs/phase-b/69-questions-reach-the-right-person-when-the-work-needs-them/spec-plan.md:3` · vs · session A logged as built 2026-09-24 — `docs/status/phase-b-implementation-log.md:12764`, with U19 code in `agent_core/cli/dossier.py:454` and `agent_monitoring/plan_submissions.py:133`.
- Item #13 says "Questions carry no options" — `docs/status/product-brain-and-repo-docs-correction.md:73` · vs · planning questions carry options with one recommended (`feature_planning.py:69-73`; 31 of 87 prod rows). True for intake questions only (0 of 50 recommended, proddb 2026-10-01).
- ADR 0206 §1's intake item shape includes `blocking` — `docs/decisions/0206-…-one-question-channel.md:29` · vs · ADR 0218 §6 retires `blocking` — `docs/decisions/0218-…-every-question-blocks.md:39`. (The incident's intake rows still carry `"blocking": false`, proddb 2026-10-01; they predate spec 79's build on 2026-09-27.)

## NEED MORE EVIDENCE

Written by the decider. The worker answers each item in place, below it, then marks it `answered`.
