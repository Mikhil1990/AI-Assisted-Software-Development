# Task 03 — A clarifying question may offer answer options

**Spec:** [The plain-language layer and agent-proposed options](../spec-plan.md) · unit **A7** · session **B** (with `04`)
**Migration:** none. The `planning_question` payload rides `approvals.patch_data`, as it does today.

## ⚠️ Before you start

- Read [ADR 0114](../../../../../decisions/0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
  §4; [ADR 0108](../../../../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md)
  §1, §3, §6, §9 **in full**; and the spec's **VD8, VD9, VD12** and **Review Notes 2, 6, 8**.
- **Verify session A (`01` + `02`) is complete and its criteria met before starting session B.**
- **Read first:** `agent_core/agents/feature_planning.py` — the Format A block in
  `DEFAULT_SYSTEM_PROMPT` (line ~52), `_QUESTION_LINE_RE` (line ~88), `QUESTION_PERSONA_VOCABULARY`
  and the `clarify_match` loop in `_parse_plan_output` (line ~109–131); then
  `agent_core/cli/plan_build.py::_open_planning_question_gates` (line ~476) for how `questions` reach
  `patch_data`.
- **The parser is the trap** (Review Note 2). That loop strips every line and treats **any** line
  beginning with `-` as a new question. An indented `- option` becomes a fourth question with its own
  persona routing. **Choose a marker the existing loop already ignores** and keep the question lines
  exactly as they are today.
- **This task changes what a question *offers*, never how it is routed, resolved or resumed.**
  `approvals.persona`, the VD4 assignment chain, the `answers` payload, the 422 on approving without
  answers and the 422 on `recycle` are all unchanged.

## Steps

1. **Format A gains optional answer options.** Each question line keeps its exact current form —
   `- [persona] <question>` — and may be followed by option lines using a marker the current parser
   skips, one option per line, with at most one marked as the agent's recommendation. Instruct the
   model: offer options **only** when the question has a small set of plausible answers (two to four);
   omit them entirely for an open-ended question; never offer an option it would not accept as an
   answer. Keep this in `DEFAULT_SYSTEM_PROMPT`'s Format A block — it is output mechanics, not
   `SHARED_RULES` (VD12, Review Note 6).
2. **`_parse_plan_output` attaches options to the question above them.** Each question entry gains an
   **optional** `options` key: a list of `{"text": str, "recommended": bool}`. A question with no
   option lines keeps exactly the shape it has today — `{question, persona}`, **no `options` key**.
3. **The model's mistakes degrade, they never break.** More than one option marked recommended ⇒ keep
   the **first**, unmark the rest, log a warning naming the question. An option line before any
   question ⇒ skipped with a warning. An empty option ⇒ skipped. The parse never raises and no
   question is ever dropped, mirroring the existing out-of-vocabulary-persona discipline.
4. **`_open_planning_question_gates` passes questions through unchanged.** It already writes
   `patch_data.questions` verbatim, so options ride along with no edit — confirm this rather than
   adding a transform, and keep the payload keys exactly as they are (Review Note 8).
5. **Nothing about resolution changes.** No edit to `_approve_planning_question`,
   `_reject_planning_question`, `ApproveRequest.answers`, the 422s, or the re-invocation path.

## Evaluation Criteria

1. **A legacy Format A response parses identically** (Review Note 2 — verify this FIRST). Parse a
   response with three plain questions on `main` and on your branch; paste both `questions` lists and
   a `diff` showing **no output** (three entries, no `options` key on any).
2. **An option line never becomes a question.** Parse a response with **two** questions, the first
   carrying three option lines. Paste `questions`: exactly **two** entries — not five — with the
   options attached to the first.
3. **Options parse with at most one recommendation.** Paste the first question's `options`: three
   entries, exactly one with `recommended: true`.
4. **Two recommendations degrade to the first, loudly.** Feed a question whose options mark two as
   recommended. Paste the parsed options (**one** `recommended: true`, and it is the first) and the
   warning line naming the question.
5. **A stray option line before any question is skipped with a warning**, and the questions that
   follow still parse. Paste the result and the log line.
6. **The options reach `patch_data`.** Run a dossier-bound `agent-cli plan` against a stub returning
   criterion 2's response. Paste the opened approval's `patch_data.questions` showing the options, and
   confirm the other keys (`dossier_id`, `round`, `planning_replay_action`, `planning_replay_argv`)
   are unchanged in name and shape.
7. **Routing is unchanged.** Same run: paste `persona` and `assigned_to` for each opened approval and
   show they match what the same stub produced before this task (run it on `main` first and paste
   both).
8. **The resolve contract is unchanged** (VD9). Against the running API: `approve` a
   `planning_question` with **no** answers ⇒ **422** (paste the response body); `recycle` it ⇒ **422**;
   `approve` with answers ⇒ **200** and the planning job re-enqueued. Paste all three.
9. **The shared rule block is untouched.** `git diff -- agent_core/agents/feature_planning.py | grep -c '^[-+].*SHARED_RULES'`
   ⇒ **0**, and `uv run python scripts/render_agent_rules.py --check` exit code ⇒ **0**.
10. **Nothing structural was added.** `git status --porcelain alembic/versions/` ⇒ empty; no new
    approval type, no new store function (paste `git diff --stat -- agent_monitoring/db_sqlite.py agent_monitoring/db_postgres.py` ⇒ empty).
11. **Test suite.** `uv run pytest` — real count against the baseline. No new tests (K7).
