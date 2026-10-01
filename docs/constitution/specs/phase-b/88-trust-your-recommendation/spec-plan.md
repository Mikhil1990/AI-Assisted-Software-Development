# Spec Plan: A real "trust your recommendation" — every question carries one recommendation, and an answer says whether it was it

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **U45** — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Governing ADRs:** [0239](../../../../decisions/0239-every-question-carries-one-recommendation-and-an-answer-records-whether-it-was-the-recommendation-a-human-still-answers.md)
(every question carries one recommendation; an answer records its source; a human still answers) · amends
[0114](../../../../decisions/0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md) §4(a) and
[0206](../../../../decisions/0206-the-briefs-decisions-this-feature-needs-become-routed-questions-there-is-one-question-channel.md) §1.
**Status:** `partial` · 2026-10-01 · unit U45 · session A code-complete (`tasks/01` + `tasks/02` steps all done, uncommitted, no migration, no new test). **Open:** the owner demo (`tasks/02` criterion 8, waiting for owner deploy). **Not verified (owner said stop tests, statements #11–#12):** the full `uv run pytest` (baseline 691), the stub-model intake runs and browser screenshots (`tasks/01` 1-run half, 2–4; `tasks/02` 1–3), the live `auto-persona-decision` skip (`tasks/02` 4b)
**Request:** [07-trust-your-recommendation](../../../requests/07-trust-your-recommendation/request.md)

This spec moves the whole of request 07's scenario: *"I open a request with a waiting question and see
the agent's recommended answer on it. I click it, approve, and the answered question then says I
accepted the recommendation. The brief carries the recommended answer's words, not 'I trust your
recommendation'."*

The contract is request 07's [contract.md](../../../requests/07-trust-your-recommendation/contract.md):
C1–C8, with C4 and C5 amended 2026-10-01 by statement #8, and acceptance rows A1–A8. Nothing here
re-decides it.

---

## Start here

| Session | Task files | Migration | What it leaves working |
|---|---|---|---|
| A | `tasks/01` → `tasks/02` | none | intake and planning questions each carry one recommended answer, in one option shape; every answer records whether it was the recommendation, another option or the person's own words; the answered card, the brief, the re-run answers file and the context bundle all say which |

Order is strict: `tasks/01` → `tasks/02`. `tasks/01`'s Evaluation Criteria are verified in full before
`tasks/02` starts.

**Test baseline:** CLAUDE.md §8 records `691 passed`. The owner runs the full suite once at the end
(owner preference). A session records the count it finds and says so if it differs. **No new test**
(K7).

**Deploy:** pushing to `main` deploys app.vyomgrid.com, never without the owner asking (K8). The demo
(`tasks/02` last criterion) runs after a deploy the owner asks for.

**Postgres:** no store function is added. Every one this spec calls exists on both backends:
`update_approval_patch_data`, `resolve_approval`, `find_planning_question_approvals`, `get_dossier`,
`append_dossier_feature_brief`.

---

## Problem

Request 07's evidence, from a production snapshot taken 2026-10-01:

- Intake questions (the brief's `decisions_needed`) carry options only "when genuinely choosing", as
  bare strings with no recommended mark (`agent_core/agents/product_understanding.py:77`, `:122`,
  `:248-249`). 0 of 50 intake questions in prod had a recommendation. All 8 "trust" answers were typed
  on them.
- An answer is a bare string in `patch_data.answers` (`agent_monitoring/api/_helpers.py:5966-5968`).
  It reaches the brief (`:5919-5945`), the re-run answers file and the context bundle (`:6147-6155`,
  shared by `_maybe_resume_planning` and `agent_core/cli/run_inputs.py:241-244`) as
  `A: i trust your recommendation`.
- Nothing records that a person accepted the agent's answer.

## Decisions Required Before Implementation

All closed 2026-10-01 by request 07's contract (owner read-back ✓ 2026-10-01, statements #7 and #9; C4/C5
amended by statement #8).

| # | Decision | Closed by |
|---|---|---|
| ~~1~~ | ~~Does every question carry options and one recommendation?~~ | ~~C1 → ADR 0239 §1; VD1, VD2~~ |
| ~~2~~ | ~~What "trust your recommendation" records~~ | ~~C2 → ADR 0239 §2; VD3~~ |
| ~~3~~ | ~~Who may, and where never~~ | ~~C3 → ADR 0239 §3; VD3 (substitute), VD8~~ |
| ~~4~~ | ~~What the person sees afterwards~~ | ~~C4 (amended #8) → VD4~~ |
| ~~5~~ | ~~What the next run receives~~ | ~~C5 (amended #8) → VD5~~ |
| ~~6~~ | ~~Old rows~~ | ~~C6 → VD6~~ |
| ~~7~~ | ~~Ledger corrections~~ | ~~C7 → correction-ledger entry 2026-10-01~~ |
| ~~8~~ | ~~Size~~ | ~~C8 → VD7~~ |

## Verified Decisions

- **VD1 — One rule, every producer** (C1). Append this bullet to `GATE_QUESTION_RULES_TEXT`
  (`agent_monitoring/personas.py:362`). It is the text intake (`product_understanding.py:16`), the
  three planning prompts (`feature_planning.py:61`, `:140`, `:215`) and the `feature-planning`
  SKILL.md generated block all read.

  > - Give every question your one recommended answer. For a question with a small set of plausible
  >   answers, offer two to four and mark exactly one as recommended. For an open-ended question,
  >   offer exactly one: the answer you would give, marked as recommended. Never offer an answer you
  >   would not accept. A person still answers; your recommendation is never chosen for them.

  Then make the format-specific text agree:
  - In each of the three Format A blocks (`feature_planning.py:69-73`, `:148-152`, `:225-229`),
    replace "Offer options ONLY when the question has a small set of plausible answers; leave an
    open-ended question with none" with "An open-ended question gets exactly one option line: your
    proposed answer, marked ` (recommended)`".
  - In the intake JSON schema (`product_understanding.py:77`), `options` becomes
    `[{"text": "<an answer>", "recommended": <true for exactly one>}]`.
  - The sentence at `product_understanding.py:122-123` ("carries options only where you are genuinely
    offering a choice — never pad it with a false-choice list") becomes "carries options per the
    question rules above — never pad a choice question with a false-choice list".

  Then run `uv run python scripts/render_agent_rules.py --write` and `--check` (ADR 0106).
- **VD2 — Intake parses to the planning shape** (C1). `_clean_decision_needed`
  (`product_understanding.py:248-249`) emits `options: [{text, recommended}]`:
  - a dict with a non-empty `text` keeps `recommended` as a bool;
  - a bare string becomes `{text, recommended: false}`;
  - an empty entry is dropped;
  - when more than one is marked, the first is kept and the rest unmarked, with the same warning
    `feature_planning.py:715-729` logs.

  A question with no options keeps no `options` key and still opens (degrade, never reject).
  `dossier.py:470` passes options through unchanged.
- **VD3 — The source, set by the server** (C2, C3). One helper in `agent_monitoring/api/_helpers.py`,
  `answer_sources(questions, answers) -> List[str]`. For each answer it returns `"recommendation"`
  when the text equals (`==`, no normalising) the `text` of that question's option marked
  recommended, `"other_option"` when it equals another option's `text`, and `"own_words"` otherwise.
  Every writer of `patch_data["answers"]` also writes `patch_data["answer_sources"]` from this helper,
  in the same order:
  - `_approve_planning_question` (`:5967`);
  - `_reject_planning_question` (`:6129`) — the reason is the answer;
  - `_resolve_duplicate_questions` (`:6111`), computed against the sibling's **own** questions.

  The same writers set `patch_data["answered_as_substitute"] = True` when `resolved_by` is neither
  `approval["assigned_to"]` nor the dossier's claim holder for `approval["persona"]`
  (`dossier_persona_claims`). That is the ADR 0045 admin branch of `_require_persona_or_admin`
  (`_helpers.py:2749-2771`). Otherwise the key is absent. A sibling copies its source's flag. The
  client sends nothing new; the approve body stays `{answers}`.
- **VD4 — What the answered card says** (C4, amended #8). In `Approvals.tsx`'s resolved branch
  (`:1266-1267`), under each answer, one line from `copy.ts` (new `ANSWER_SOURCE` block):
  - `recommendation` → `Recommendation accepted — <name>, <date>`
  - `other_option` → `Picked an option — <name>, <date>`
  - `own_words` → `Own words`
  - with `answered_as_substitute` → the line ends ` (as substitute)`.

  `<name>` is `memberName(members.get(resolved_by), resolved_by)` and `<date>` is the card's existing
  resolved-at formatter (`:1550`). A row with no `answer_sources` shows no line. The open card is
  unchanged: the recommended option keeps its badge and still only fills the answer box.
- **VD5 — What the next run receives** (C5, amended #8). `_append_gate_question_brief` and
  `_append_answer_lines` write the answer line by source:
  - `A (recommendation accepted by <resolved_by>): <text>`
  - `A (option picked by <resolved_by>): <text>`
  - `A (own words, <resolved_by>): <text>`
  - with no `answer_sources`, `A: <text>` exactly as today.

  For the bundle to carry it, `runtime_context.py:257-263` adds `answer_sources` and `resolved_by` to
  each `intake_answers` entry. `run_inputs.py:241-244` passes them into `_append_answer_lines`'s
  approval/payload dicts. A typed "I trust your recommendation" is stored and passed as `own_words`;
  nothing parses it.
- **VD6 — No backfill** (C6). Old rows keep their bare answers and show no source line.
- **VD7 — No migration** (C8). `answer_sources` and `answered_as_substitute` are keys on the existing
  `approvals.patch_data` JSON.
- **VD8 — Not touched** (C3). Sign-off gates, the `auto-persona-decision` job (its pending-question
  refusal at `agent_core/cli/dossier.py:759` stays), product (onboarding) questions, ADR 0218's
  stage lock, and the approve route's request body.

## Existing System Fit

- **Reused:** `GATE_QUESTION_RULES_TEXT` as the one rule home; the option shape and multi-mark repair
  from `feature_planning.py`; `_require_persona_or_admin`'s existing admin branch; `memberName`; the
  three existing answer writers; `_append_answer_lines`, already shared by the replay and the bundle.
- **New:** one helper (`answer_sources`) and one `copy.ts` block. No module, route, table or column.
- **Changed:** `personas.py`, `feature_planning.py` (three prompt blocks), `product_understanding.py`,
  `_helpers.py`, `runtime_context.py`, `run_inputs.py`, `Approvals.tsx`, `Dossier.tsx`, `types.ts`,
  `copy.ts`, the `feature-planning` SKILL.md (generated), and `map/04`.

## Blast radius

- **Prompts:** intake and every planning call change text, so `effective_prompt_hash` moves (expected).
  More questions now carry options, so a Format A reply has more option lines.
- **Option shape:** intake options become objects.
  - The request page's brief "Decisions" list reads them (`Dossier.tsx:523`).
  - So does the `FeatureBrief` type (`types.ts:914`).
  - The brief JSON in the bundle passes them whole.
- **Answer lines:** the brief, the replay answers file and the bundle's `CLARIFYING_ANSWERS` slot
  gain a parenthetical on new rows only.
- **Not touched:** see VD8.

## Review Notes — regressions that pass a naive reading of the criteria

1. **`Dossier.tsx:523` joins options as strings.** With object options it would print
   `[object Object]`. It must print each option's `text`, and a legacy string as itself.
2. **Siblings are matched against their own questions.** `_resolve_duplicate_questions` maps answers
   by `duplicates_question_index`. Computing sources from the answered row's questions would mislabel
   a sibling whose options differ.
3. **Reject writes sources too.** `_reject_planning_question` replaces `answers` with the reason. A
   source list left from nowhere, or missing, would make the card show the wrong line or none.
4. **The bundle path is a second caller of `_append_answer_lines`.** It builds the approval dict
   itself (`run_inputs.py:242`). Forgetting `resolved_by` there prints `by None`.
5. **Exact match only.** Do not trim, lowercase or fuzzy-match. The option button fills the box with
   `opt.text` verbatim, and an edited text is the person's own words.
6. **The SKILL.md block is generated.** Edit `GATE_QUESTION_RULES_TEXT`, never the SKILL.md block, then
   `--write`.
7. **`map/04` row for `planning_question` is already stale.** It still describes `blocking` and
   `assumed_option`, which ADR 0218 retired. Reconcile the row to today's payload while adding
   `answer_sources` and `answered_as_substitute`.

## Boundaries and deferrals (recorded, not decided here)

- A standing or batch "trust the agent" setting, and any auto answering (C3; ADR 0198 §3).
- Product (onboarding) questions already store `answer_option` separately; untouched.
- #8 (the spec waits for its questions) and U19's remaining sessions: their own specs.
- Backfilling old answers (C6).

## Contract coverage

| Contract row | Acceptance # | Task file | Evaluation criterion # |
|---|---|---|---|
| C1 | A1 | `tasks/01` | 1 |
| C1 | A2 | `tasks/01` | 2 |
| C1 | A3 | `tasks/01` | 3 |
| C2 | A4 | `tasks/02` | 1 |
| C3, C4 | A5 | `tasks/02` | 2 |
| C5 | A6 | `tasks/02` | 3 |
| C3, C8 | A7 | `tasks/02` | 4 |
| Scenario | A8 | `tasks/02` | 8 |

8 rows, matching the contract's 8 acceptance rows (A1–A8).

## Constitutional Alignment

- No new service, datastore, table, column or route (N9), and no migration.
- The product-shape change (every question carries a recommendation; what an answer records) is
  carried by ADR 0239 (K1).
- Only a human decision ratifies (ADR 0035): the recommendation only fills the box, and a person
  approves.
- Behavioural rules are authored once and rendered into the skill (ADR 0106).
- No new test (K7).
