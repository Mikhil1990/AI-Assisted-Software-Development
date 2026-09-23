# Task 02 — The remaining U17 review fixes (F2, F3, F6), and closing F1, F4, F5 and F7 on the record

**Spec:** [phase-b/68](../spec-plan.md) · **ADR:** none new. These are defects against decisions already made (spec 67 VD1, VD12; ADR 0106; ADR 0199 Consequences) · **Depends on:** `tasks/01` verified in full · **Migration:** none

## ⚠️ Before you start

1. None of these is a decision. Each one fixes a gap between a closed decision and the code:

   | Finding | What the code does | The closed decision it breaks |
   |---|---|---|
   | F2 | The QE question goes only into the brief append. The packet's `coverage_notes` is stored verbatim, without it. | Spec 67 VD12: the question is folded into the brief append **and** `coverage_notes`. |
   | F3 | `agent_core/prompts/test_plan/` does not exist, so the QE agent runs on its inline default prompt. That prompt does not carry `GATE_QUESTION_RULES_TEXT`. | Spec 67 VD1 (the prompt directory); ADR 0199 Consequences ("future producers inherit the rule for free" through the rendered block, ADR 0106). |
   | F6 | The `ui_touching.py` row in `map/02` still says it "mirrors `plan_build._derive_test_cases_from_patch`", which was deleted by U17. | The map must match the code (CLAUDE.md §3.1). |
   | F1, F4, F5, F7 | Closed by `tasks/01` (the job reads the composed log, writes under one org id, has no QE block in `cmd_build` and joins the marker by dossier). | This task only records them as closed. |

2. **The implementation log is append-only.** The U17 entry lists `agent_core/prompts/test_plan/`
   under "Files touched" but it was never created. **Do not edit that entry.** Correct it in this
   session's new entry.
3. Read `scripts/render_agent_rules.py`, the `AgentRules` entry for `feature_planning`, which
   shows how `extra_const="GATE_QUESTION_RULES_TEXT"` is rendered. Also read
   `agent_core/agents/qa_engineering.py` (`DEFAULT_SYSTEM_PROMPT`, and the prompt-file loading
   around line 161).

## Steps

1. **F3, the prompt directory.** Create `agent_core/prompts/test_plan/system.md` and
   `user_template.md`:
   - The system prompt is today's `DEFAULT_SYSTEM_PROMPT` plus a generated block holding
     `GATE_QUESTION_RULES_TEXT`, rendered by `scripts/render_agent_rules.py`. Add a render target
     for this file; do not hand-copy the text (ADR 0106).
   - The user template keeps the four placeholders: `{{SPEC_PAYLOAD}}`, `{{PATCH}}`, `{{BRIEF}}`
     and `{{TEST_LAYOUT}}`.
   - Keep `DEFAULT_SYSTEM_PROMPT` in the module as the fallback when the file is missing, and
     render the same block into it too, so the two prompts never differ on the question rules.
2. **F2, the question goes into `coverage_notes`.** In `cmd_qe_draft`, when `draft["question"]` is
   non-empty, the packet's `coverage_notes` becomes
   `f'{draft["coverage_notes"]}\n\nQuestion for the signer: {draft["question"]}'`. That is the
   same wording the brief append uses.
3. **F6, the map row.** In `map/02`, change the `ui_touching.py` row so it no longer mentions
   `_derive_test_cases_from_patch` and states what the module does today.
4. **The log.** Add one entry to `docs/status/phase-b-implementation-log.md` for this session. It
   covers both tasks and includes a "Correction to the 2026-09-23 U17 entry" paragraph: the prompt
   directory was not created by U17; it was created here. It also records F1, F4, F5 and F7 as
   closed by `tasks/01`, each with the criterion that verified it.

## Evaluation Criteria

1. **F3.** `ls agent_core/prompts/test_plan/` lists `system.md` and `user_template.md`.
   `uv run python scripts/render_agent_rules.py --check` exits 0.
   `grep -c "Tag each clarifying question" agent_core/prompts/test_plan/system.md` returns 1.
2. **F3, the file is actually read.** With a stub LLM that captures `system_prompt`, one
   `QeAgent.draft` call receives a prompt that contains the rendered rules block (paste the
   first line of the block from the captured prompt).
3. **F2.** A stub draft with `question = "Is the retry path in scope?"` produces a packet whose
   `coverage_notes` ends with `Question for the signer: Is the retry path in scope?` (paste the
   payload).
4. **F6.** `grep -rn "_derive_test_cases_from_patch" docs/constitution/product/map/` returns 0
   matches.
5. **The log.** The new entry exists and has the correction paragraph. `git diff` on the log
   shows only added lines, with no line of the 2026-09-23 entry changed.
6. **Close.** The `uv run pytest` count is unchanged. The spec's Status line reads `built`, and
   `uv run python scripts/spec_status_rollup.py --write` has been run.
