# Task 02 — An answer says whether it was the recommendation (closes the spec)

**Spec:** [phase-b/88](../spec-plan.md) · VD3–VD8 · contract rows A4–A8 · session A · no migration

## ⚠️ Before you start

- `tasks/01`'s criteria are verified and logged.
- Read VD3–VD8 and Review Notes 2–5 and 7.
- **The server sets the source, by exact match.** The approve request body stays `{answers}`. Nothing
  parses free text, and nothing trims or lowercases (Review Note 5).
- **There is no delegation record.** `answer_sources` and `answered_as_substitute` are keys on
  `patch_data` (ADR 0239 §2, VD7).
- **Never touched:** sign-off gates, the `auto-persona-decision` job, product (onboarding) questions,
  ADR 0218's stage lock (VD8).
- The demo runs on app.vyomgrid.com **after a deploy the owner asks for** (K8). Do not push to deploy
  on your own.
- No new test (K7). No commit (K8).

## Steps

1. `agent_monitoring/api/_helpers.py`:
   - add `answer_sources(questions, answers)` per VD3, next to `_append_gate_question_brief`;
   - write `answer_sources` and, when it applies, `answered_as_substitute` in
     `_approve_planning_question` (`:5967`), `_reject_planning_question` (`:6129`) and
     `_resolve_duplicate_questions` (`:6111`, against the sibling's own questions, copying the
     source's substitute flag — Review Notes 2 and 3);
   - make `_append_gate_question_brief` (`:5936-5940`) and `_append_answer_lines` (`:6147-6155`) write
     VD5's three line forms, and `A: <text>` when `answer_sources` is absent.
2. `agent_monitoring/runtime_context.py:257-263`: add `answer_sources` and `resolved_by` to each
   `intake_answers` entry.
3. `agent_core/cli/run_inputs.py:241-244`: pass `resolved_by` in the approval dict and
   `answer_sources` in the payload dict to `_append_answer_lines` (Review Note 4).
4. `agent_monitoring/frontend/src/copy.ts`: add an `ANSWER_SOURCE` block with VD4's three strings and
   the ` (as substitute)` suffix.
5. `agent_monitoring/frontend/src/pages/Approvals.tsx`, resolved branch (`:1266-1267`): render VD4's
   line under each answer from `patch_data.answer_sources[i]` and `answered_as_substitute`. Render
   nothing when `answer_sources` is absent.
6. `docs/constitution/product/map/04-data-contracts.md`: on the `planning_question` row (`:332`), drop
   `blocking`/`assumed_option` (retired by ADR 0218, Review Note 7) and add
   `answer_sources?: ["recommendation"|"other_option"|"own_words"]` and `answered_as_substitute?`. In
   the A7 paragraph (`:343-347`), note ADR 0239's every-question rule. The brief row (`:796`) gets
   `options?: [{text, recommended}]`.
7. Build the SPA.

## Evaluation Criteria

On the local stack unless named otherwise. Screenshot each browser criterion into the implementation
log.

1. **(A4)** Approving with the recommended option's text records source `recommendation`, another
   option `other option`, anything else `own words`. Through the running API
   (`POST /api/approvals/{id}/approve`), approve three seeded questions:
   - one with the recommended option's text;
   - one with another option's text;
   - one with that option's text edited by one character.

   Paste each row's `patch_data`: `answer_sources` reads `["recommendation"]`, `["other_option"]`,
   `["own_words"]`. Also paste:
   - a rejected question, whose `answer_sources` is `["own_words"]`;
   - a linked sibling, whose sources are computed from its own questions.
2. **(A5)** The answered card shows "Recommendation accepted — <name>, <date>", "Picked an option —
   <name>, <date>" or "Own words", and an admin substitute shows "(as substitute)". In the browser,
   with two accounts (the assignee, and an org admin who is not the assignee):
   - the assignee's accepted recommendation shows `Recommendation accepted — <assignee name>, <date>`;
   - their other-option answer shows `Picked an option — …`;
   - their typed answer shows `Own words`;
   - the admin's answer on a question assigned to someone else ends ` (as substitute)`;
   - an old row with no `answer_sources` shows no line.
3. **(A6)** The brief log and the re-run answers file carry the source line:
   - the request page's brief log shows all three forms:
     `A (recommendation accepted by …)`, `A (option picked by …)`, `A (own words, …)`;
   - the `--clarifying-answers` file written by `_maybe_resume_planning` for the same run shows the
     same three forms (paste it);
   - `agent-cli plan-context` with the request's ids prints them in `intake_answers` (paste the lines).
     No line reads `by None`.
4. **(A7)** Sign-off cards and the auto job are unchanged:
   - `git diff --stat` shows no change to `agent_core/cli/dossier.py`'s `cmd_auto_persona_decision` or
     to any sign-off resolver in `_helpers.py`;
   - `agent-cli auto-persona-decision` on a dossier with a pending question for that persona prints
     `"skipped": "pending gate question for persona"`.
5. The approve request schema is unchanged: `git diff` shows no change to `ApproveRequest` or
   `DecisionRequest` in `_helpers.py`.
6. Docs and generated views:
   - `grep -c "answer_sources" docs/constitution/product/map/04-data-contracts.md` ≥ `1`;
   - `grep -c "assumed_option" docs/constitution/product/map/04-data-contracts.md` → `0`;
   - `uv run python scripts/render_agent_rules.py --check` and
     `uv run python scripts/spec_status_rollup.py --check` both exit `0`.
7. The SPA build exits `0` with no TypeScript errors.
8. **(A8)** The scenario demo on **Shown on** (app.vyomgrid.com after the owner's deploy → a request
   page's question cards and its brief log), covering **Walk** 1–6, watched by the owner:
   1. an open-ended intake question shows one proposed answer marked recommended;
   2. a multiple-choice Analysis question shows its options, one marked;
   3. accept the recommendation on one, and type your own answer on another;
   4. both resolved cards and the brief show which was which;
   5. an admin answering as substitute is shown as a substitute;
   6. a sign-off card has no recommendation to accept.

   The owner's words go in request 07's Checks and corrections table. When they accept, the spec's
   Status flips to `built`.
