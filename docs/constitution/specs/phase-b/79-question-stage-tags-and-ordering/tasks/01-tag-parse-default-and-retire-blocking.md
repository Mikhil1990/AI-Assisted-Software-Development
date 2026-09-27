# Task 01 — tag every question with `target_stage`, parse it, default it, retire `blocking`

**Spec:** [phase-b/79](../spec-plan.md) · **Unit:** U36 · **Request:** 04, step S6

## ⚠️ Before you start

- Read the spec plan's **Start here** and **Verified Decisions VD1, VD2, VD7** in full before
  touching any file — the tag format and the default table are decided; do not re-derive them.
- Read [ADR 0218](../../../../../decisions/0218-a-question-for-an-earlier-stage-locks-the-live-stage-a-question-for-a-later-stage-does-not-exist-until-it-and-every-question-blocks.md)'s
  Review section (2026-09-27) — it names the exact lines this task touches.
- Record the test baseline (`uv sync --extra dev --extra monitoring && uv run pytest`) before your
  first edit and report the real count.
- `target_stage` is a **second, new field**, never a repurposing of the existing `stage` key on a
  question payload (that field names the producing mechanism — `plan`/`level-2`/`intake`/`build` —
  and is untouched by this task).
- This task writes no new 422 and no new refusal path — an unknown or absent `target_stage` degrades
  to a default (VD2) or a logged warning (VD1), the same permissive shape persona/kind unknowns
  already use. Do not add validation stricter than that.

## Steps

1. **Extend the question tag grammar.** In `agent_core/agents/feature_planning.py`'s parser
   (`_QUESTION_LINE_RE` and the tag-splitting logic around lines 619-635), widen the existing
   `persona|kind` partition to a three-way `persona|kind|target_stage` split. An absent third field
   leaves `target_stage` unset (to be defaulted in step 3); an out-of-vocabulary one (not a
   `REQUEST_STAGES` key) is logged the same way an out-of-vocabulary persona/kind already is and left
   unset — never raised.
2. **Thread the same third field through `product_understanding.py`'s `decisions_needed` extraction**
   (around line 125-231) — the intake brief's own question parser, which builds the dicts
   `dossier.py:466-476` later maps into `_open_planning_question_gates`' argument list. Add
   `target_stage` alongside `persona`/`kind` there, same degrade-on-unknown behavior.
3. **Apply VD2's default table** in one shared helper (used by both parsers and by
   `_open_planning_question_gates`, not duplicated): `intake`→`intake`; `plan` with
   `phase=analysis`→`analysis`; `plan` with `phase=design` or `level-2`→`design`; `build`→
   `implementation`. Every question with no explicit `target_stage` gets this value, never a blank.
4. **Carry `target_stage` onto the stored payload.** `_open_planning_question_gates`
   (`agent_monitoring/plan_submissions.py:96`) already writes `stage`, `questions`, etc. onto
   `patch_data` per persona group — add `target_stage` onto each question dict inside `questions`
   (it is per-question, not per-group: two questions in the same persona group can target different
   stages). No change yet to what the function *does* with the value — task 02 adds that.
5. **Retire `blocking`/`assumed_option` outright (VD7).** Delete: `_TRAILING_BLOCKING_RE`,
   `_TRAILING_ASSUMED_RE`, and the `blocking`/`assumed_option` locals and branches in
   `feature_planning.py`'s parser (lines ~326-330, ~609-650); the `"blocking"` key
   `product_understanding.py:231` writes; the `"blocking": d.get("blocking", True)` line in
   `agent_core/cli/dossier.py:471`'s intake question-building. Leave everything else in those
   functions untouched — this is a deletion, not a rewrite.
6. **Update the rules text the prompts render** (`GATE_QUESTION_RULES_TEXT`, `personas.py:345-377`, and
   the analogous format-instruction text in `feature_planning.py`'s prompt strings around lines 62-63,
   141-142, 214-215) to show the model the new three-part tag format `[persona|kind|target_stage]` and
   the seven admissible `target_stage` values, and to drop any mention of `[blocking]`/
   `[assumed: ...]` markers.

## Evaluation Criteria

1. A fixture question line `[tech_lead|technical|verification] <text>` parses to a dict carrying
   `target_stage="verification"`, `persona="tech_lead"`, `kind="technical"`.
2. A fixture question line `[tech_lead|technical] <text>` (no third field) parses with
   `target_stage` unset at parse time, then resolves to VD2's default for the call's own producing
   mechanism (e.g. `"design"` for a `plan`/`phase=design` call) once the default helper runs.
3. A fixture question line `[tech_lead|technical|not_a_stage] <text>` parses with `target_stage` left
   unset (falls through to VD2's default) and a warning is logged naming `not_a_stage` — never a
   raised exception.
4. `grep -rn '"blocking"\|assumed_option\|_TRAILING_BLOCKING_RE\|_TRAILING_ASSUMED_RE'
   agent_core/agents/feature_planning.py agent_core/agents/product_understanding.py
   agent_core/cli/dossier.py` returns nothing.
5. `uv run pytest` passes at the recorded baseline count (this task adds no ordering behavior, so no
   pre-existing test should need to change beyond any that asserted on the now-deleted `blocking` key
   — name any such test explicitly rather than silently editing it away).
