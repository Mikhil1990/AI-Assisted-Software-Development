# Task 02 — Planning and the QE job write the feature's risks

**Spec:** [phase-b/71](../spec-plan.md) · **ADR:** [0208](../../../../../decisions/0208-a-features-risks-start-from-product-incidents-and-are-filled-in-for-the-feature-at-spec-writing-and-after-the-build.md) §2–§3 · **Session:** B (stream `agent-context`) · **Depends on:** U18 (phase-b/68) built, including `agent_core/prompts/test_plan/` · **Migration:** none

## ⚠️ Before you start

1. **U18 is built.** `cli/qe_draft.py` exists, and the QE prompt lives in
   `agent_core/prompts/test_plan/`. If either is missing, stop: this task's QE half has nowhere
   to go.
2. **Read ADR 0208 §2–§3 and ADR 0114.** These points are decided and not open for a build
   session:
   - **No new model call.** Risks come from the planning reply and the QE reply that already run.
   - **A risk without a `source` is dropped at parse time**, with a warning, never raised.
   - **Feature risks never reach the product §11.** `baseline_deriver.py` is not touched.
   - **Planning risks are signed with the spec. QE risks are not signed**, because they live in the
     brief.
3. Read this spec's VD3–VD7 and Review Notes 1, 2 and 4.
4. Read the code this task changes:
   - `agent_core/agents/feature_planning.py`: `SHARED_RULES`, the output format block (~lines
     60–95), `_parse_alternatives` (line 164) and `_parse_plan_output` (line 249);
   - `agent_core/context/context_bus.py::FeaturePlanResult` (line 149);
   - `agent_core/cli/plan_build.py`: `feature_spec_payload` (~line 476);
   - `agent_monitoring/plan_submissions.py` (~lines 328, 440), the native payload carry;
   - `agent_core/agents/qa_engineering.py::QeAgent.draft` and its prompt in
     `agent_core/prompts/test_plan/`;
   - `agent_core/cli/qe_draft.py`, at its brief append.
5. **Test baseline:** `uv run pytest`. Record the count. Add no new tests (K7).

## Steps

1. **Planning's output.** Add the optional `## Risks` section to the output format and the VD4
   rule to `SHARED_RULES`. Add `RISKS_RE` and `_parse_risks` shaped like `_parse_alternatives`,
   and `FeaturePlanResult.risks: List[Dict[str, str]] = Field(default_factory=list)`. Parse it
   in the `planned` branch of `_parse_plan_output`. Drop entries without a source (VD3).
2. **Carried into the payload.** In `plan_build.py`, set `feature_spec_payload["risks"]` only
   when non-empty, in both `cmd_plan` and `cmd_level_2` (they share the builder). In
   `plan_submissions.py`, carry `risks` the same way `plain_summary` is carried for a native plan.
3. **The native skill.** Run `uv run python scripts/render_agent_rules.py` so the
   `feature-planning` skill gets the rule. Add the `## Risks` section to the skill's own output
   instructions and the plan-submission body it sends, if the skill builds that body itself.
4. **QE's reply.** Add `risks` to the QE prompt's JSON shape and rules (derived from the diff,
   each naming its source), and add a new prompt input carrying the product's §11 text. Return
   `risks` from `QeAgent.draft` (default `[]`), dropping entries without a source.
5. **QE's brief append.** In `cmd_qe_draft`, read the product's baseline §11 text for the prompt
   and write `"risks": [...]` into the existing brief append entry. No other write.
6. **Docs reconcile.** `map/04` (the `feature_spec` payload key and the brief entry key),
   `docs/architecture/blocks/` (Feature Planning and QE outputs), and whatever the `docs_sync` hook
   names.

## Evaluation Criteria

1. **Planning parses.** In a scratch REPL (not a new test), `_parse_plan_output` on a planned reply
   with a `## Risks` section of three lines, one missing its source, returns `risks` of length 2
   (paste the output). A reply with no `## Risks` section returns `[]`.
2. **Signed with the spec.** Run `agent-cli plan` against a stub LLM whose reply carries two risks
   on a temp DB. The `feature_spec` packet's payload holds `risks` with 2 entries (paste it). A
   reply with none produces a payload without the `risks` key.
3. **QE writes to the brief only.** Run `agent-cli qe-draft` with the LLM stub returning two risks.
   The newest `test_coverage` brief entry carries `risks` with 2 entries, the `test_plan` payload
   has no `risks` key, and the prompt the stub received contains the §11 text (paste all three).
4. **The product §11 is untouched.** `git diff --stat` does not list
   `agent_core/context/baseline_deriver.py` (or wherever `baseline_deriver.py` lives), and
   `grep -rn "risks" agent_core/context/baseline_deriver.py` returns 0 matches.
5. **Renderers agree.** `uv run python scripts/render_agent_rules.py --check` exits 0, and
   `claude plugin validate --strict claude_plugin` passes.
6. **The card shows it.** With `tasks/01` built, the dossier from criterion 2 shows the two risks
   under "Risks found while writing the spec" (screenshot).
7. **Nothing else moved.** The `uv run pytest` count equals the baseline. `git status` shows no
   migration file.
