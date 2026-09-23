# Task 01 — The per-persona register and the on-demand rule

**Spec:** [phase-b/69](../spec-plan.md) · **ADRs:** [0203](../../../../../decisions/0203-a-question-is-worded-for-the-person-who-answers-it-in-their-own-register-never-in-code-terms-for-a-business-persona.md), [0204](../../../../../decisions/0204-questions-are-asked-when-the-work-needs-them-from-any-stage-to-any-stakeholder-and-only-a-blocking-question-pauses-its-work.md) §1–§2, §4 · **Session:** A (first of two) · **Depends on:** U16 built · **Migration:** none

## ⚠️ Before you start

1. **Read ADR 0203 and ADR 0204 §1–§2, §4 in full.** These points are decided and not open for a
   build session:
   - **Wording is fixed at the producing call.** The register goes into the prompt the model
     reads. Nothing rewords a question when it is displayed (ADR 0203 §3, Review Note 2).
   - **"Ask at most 2-3" is gone**, not relaxed. It is replaced by the on-demand rule in VD3,
     word for word.
   - **A question without a `blocking` marker is blocking.** The parser never rejects a question
     for a missing or malformed marker.
   - **The QA invariant stays.** In every routing row, `qa_test_owner` is admitted only
     `test_adequacy`.
2. Read this spec's VD1–VD5 and Review Notes 1–2.
3. Read the code this task changes:
   - `agent_monitoring/personas.py`: `GATE_QUESTION_PERSONAS` (~line 174), `_GATE_QUESTION_FULL_ROW`
     and `GATE_QUESTION_ROUTING` (~lines 186–198, including the U17 comment on `build`),
     `_validate_gate_question_routing` (~line 202), and `GATE_QUESTION_RULES_TEXT` (~line 254);
   - `scripts/render_agent_rules.py`, which reads `GATE_QUESTION_RULES_TEXT` with
     `ast.literal_eval`, so the constant must stay a plain string literal;
   - `agent_core/agents/feature_planning.py`: `SHARED_RULES` (line 23) and the tag parser
     (~lines 300–311 inside `_parse_plan_output`);
   - `claude_plugin/skills/feature-planning/SKILL.md`: line 3 (front matter), line 99 (inside the
     rendered block) and line 154.
4. **Test baseline:** `uv sync --extra dev --extra monitoring && uv run pytest`. Record the count
   and state any difference from the spec's expectation before your first edit. Add no new tests
   (K7).

## Steps

1. **The register.** Add `PERSONA_QUESTION_REGISTER: Dict[str, str]` to `personas.py`, next to
   `GATE_QUESTION_PERSONAS`, with one entry for every persona in that set (VD1). Each value is one
   paragraph: who the person is, the words they use, the words they never see, and what a good
   question to them looks like. The four business personas' entries each contain, word for word,
   *"Never name a code identifier, field, table, enum, file, library or refactor."*
2. **The import-time checks.** In `_validate_gate_question_routing`, add two checks that raise
   `ValueError` with the offending persona named:
   - every persona in `GATE_QUESTION_PERSONAS` has a `PERSONA_QUESTION_REGISTER` entry;
   - every persona key appears in `GATE_QUESTION_RULES_TEXT`.
3. **The rendered rules.** Add the register lines to `GATE_QUESTION_RULES_TEXT` by hand, one line
   per persona, each a condensed form of its dict entry (VD2). Keep the constant a plain string
   literal: no f-string, no concatenation, no `.format`.
4. **The routing rows** (VD4). Add `"intake": dict(_GATE_QUESTION_FULL_ROW)`. Change `"build"` to
   `dict(_GATE_QUESTION_FULL_ROW)`. Rewrite the U17 comment above `build`: a Claude Code session
   asks through `POST /api/runtime/questions` (ADR 0204 §1), and the hosted QE job still only
   records its questions (spec 67 VD12). Leave the QA-only invariant check untouched.
5. **The on-demand rule** (VD3). In `feature_planning.py` `SHARED_RULES`, replace the
   "Progressive clarification … ask at most 2-3 targeted questions" bullet with the VD3 text,
   word for word. Make the same replacement in `feature-planning/SKILL.md` line 3 (the front-matter
   description, reworded so it no longer promises "at most 2-3") and line 154. Then regenerate the
   rendered block (line 99): `uv run python scripts/render_agent_rules.py`.
6. **The parser** (VD5). In the tag parser in `_parse_plan_output`, accept one optional trailing
   marker after the `[persona|kind]` tag: `[blocking]` sets `blocking: true`, and
   `[assumed: <option>]` sets `blocking: false` and `assumed_option: "<option>"`. When there is
   no marker, or the marker cannot be read, set `blocking: true`, leave `assumed_option` unset,
   and keep the question. Strip the marker from the stored question text.
7. **Docs reconcile.** `map/04` (or whichever map file carries the question payload contract):
   the two new optional keys. Reconcile whatever the `docs_sync` hook names.

## Evaluation Criteria

1. **The renderer agrees.** `uv run python scripts/render_agent_rules.py --check` exits 0 (paste
   the output).
2. **The cap is gone.** `grep -rn "at most 2-3" agent_core claude_plugin` returns 0 matches.
3. **The module imports.** `uv run python -c "import agent_monitoring.personas as p;
   print(sorted(p.PERSONA_QUESTION_REGISTER) == sorted(p.GATE_QUESTION_PERSONAS),
   sorted(p.GATE_QUESTION_ROUTING))"` prints `True ['build', 'intake', 'level-2', 'plan']`.
4. **The check bites.** Temporarily delete one register entry, run the import from criterion 3,
   and paste the `ValueError` naming that persona. Revert, and show `git diff --stat
   agent_monitoring/personas.py` unchanged from before the experiment.
5. **The business register carries the ban.** A one-line Python check that the sentence in Step 1
   appears in each of the four business personas' entries prints `4`.
6. **The parser defaults.** In a scratch REPL (not a new test), `_parse_plan_output` on a reply with
   three questions (no marker, `[blocking]`, `[assumed: keep it]`) returns `blocking` values
   `True, True, False` and `assumed_option` `None, None, "keep it"` (paste the output). A
   question with a garbled marker is kept, with `blocking: True`.
7. **Nothing else moved.** The `uv run pytest` count equals the baseline. `git status` shows no
   migration file.
