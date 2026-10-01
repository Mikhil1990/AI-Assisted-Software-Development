# Task 01 — Risks get a criterion; the direct submit keeps the list

**Spec:** [phase-b/89](../spec-plan.md) · VD1–VD5 · contract rows A1–A4, N2–N4 · session A · no migration

## ⚠️ Before you start

- Read VD1–VD5 and Review Notes 1, 2, 5 and 7.
- **A risk names its criterion in the same Analysis reply** (ADR 0240). Only the Analysis prompt asks
  for it. The all-in-one prompt, the Design prompt, `SHARED_RULES` in `feature_planning.py` and the
  `feature-planning` SKILL.md are not edited.
- **A risk is never dropped for a bad or missing `criterion`.** Only the number is removed. A risk is
  dropped only for a missing `source` (ADR 0208 §2).
- **The QE prompt's rules are generated.** Edit `SHARED_RULES` in `qa_engineering.py`, then render.
- **Record the "before" signals before your first edit**, on the unchanged code, and paste them into
  the implementation log. Criteria 5–7 compare against them:
  - the number of `LLMClient` calls in one stub-model Analysis run (`level-2`, Analysis phase) and one
    stub-model `qe-draft` run;
  - the key set of that `qe-draft` run's `test_plan` payload;
  - the `feature_spec` payload key sets of one stub all-in-one `plan` run and one stub `level-2` run
    whose replies name no risks.
- Verify on a local stack (scratch SQLite, `agent-cli serve`, built SPA) with a stub `LLMClient`
  returning fixed text, as phase-b/87 session B did (phase-b implementation log, 2026-10-01). If a
  `qe-draft` run cannot draft locally for want of a GitHub credential, call `QAEngineeringAgent`
  directly with the stub and the same inputs, and say so in the log.
- No new test (K7). No commit (K8).

## Steps

1. `agent_core/agents/feature_planning.py`, `ANALYSIS_SYSTEM_PROMPT`'s `## Risks` block (`:164-168`):
   change the line format to `"- <risk> — why: <why> — source: <source> — criterion: <N>"` and add
   VD2's sentence verbatim. No other prompt changes.
2. Same file, the parser (VD3, Review Notes 1 and 2):
   - `_RISK_LINE_RE` (`:323`) gets an optional trailing `— criterion: (\d+)` group, and the `source`
     group stops before it;
   - `_parse_risks` (`:381`) adds `criterion` as an `int` only when the group matched;
   - `_parse_plan_output` (`:600-623`) removes `criterion` from any risk outside
     `1..len(acceptance_criteria)`, with one warning naming the risk, and keeps the risk.
3. `agent_core/agents/qa_engineering.py`: append VD5's sentence, verbatim, to the first bullet of
   `SHARED_RULES` (`:33`). Run `uv run python scripts/render_agent_rules.py --write`, then `--check`.
4. `agent_core/cli/native.py`, `cmd_submit_plan` (`:460`, body `:495-501`): read the spec file once;
   set `acceptance_criteria` per VD1 using the imported `ACCEPTANCE_CRITERIA_RE` and
   `_parse_acceptance_criteria`. Nothing else in the body changes.
5. `docs/constitution/product/map/04-data-contracts.md`: the `FeaturePlanResult` row (`:51`) and the
   U21 risks paragraph (`:955-968`) name the optional `criterion` (1-based, ADR 0240).
   `docs/constitution/product/map/05-surface-map.md`: the `submit-plan` row says `acceptance_criteria`
   is parsed from the spec's `## Acceptance Criteria` list, `[]` without it.
6. Append the session's entry to `docs/status/phase-b-implementation-log.md` (CLAUDE.md §2.3.1).

## Evaluation Criteria

1. **(A1)** The Analysis prompt asks for one criterion per risk and a `criterion` number on each risk.
   Proven by grep of the Analysis prompt text:
   - `grep -c "Every risk you name must be checked by one of your acceptance criteria" agent_core/agents/feature_planning.py` → `1`;
   - `grep -c "— criterion: <N>" agent_core/agents/feature_planning.py` → `1`;
   - print the rendered `ANALYSIS_SYSTEM_PROMPT` with `python -c` and paste the `## Risks` block; print
     `DEFAULT_SYSTEM_PROMPT`'s `## Risks` block and show it is unchanged from `git show HEAD:`.
2. **(A2)** On a stub-model Analysis run whose reply has 2 risks, each stored risk carries a
   `criterion` that is within range. The stub reply holds 3 acceptance criteria and 2 risks with
   `— criterion: 1` and `— criterion: 3`. Paste the run's `feature_spec` payload: `risks[*].criterion`
   ∈ 1..len(`acceptance_criteria`). Then one more stub run whose second risk says `— criterion: 9`:
   paste the payload showing that risk kept, with no `criterion`, and the warning log line.
3. **(A3)** Design copies `acceptance_criteria` and `risks` (with `criterion`) byte-for-byte. Sign the
   criterion-2 Analysis packet, run a stub Design (`plan --phase design --analysis-packet-id`), and
   paste the comparison of the Analysis vs Design packet: both keys equal (`json.dumps(...,
   sort_keys=True)` of each key, compared with `==` → `True`, `True`).
4. **(A4)** Direct submit of a spec with a 3-item `## Acceptance Criteria` list stores 3 criteria; one
   without the list stores `[]`. Run `agent-cli submit-plan` twice against the local `serve`, once
   with a spec file holding a 3-bullet `## Acceptance Criteria` list and once with a spec file without
   the heading. Paste each stored packet's `acceptance_criteria`: length `3`, then `0`.
5. **(N2)** No new model call: Analysis and QE each still make one call per run. The stub's call count
   for one Analysis run and one QE draft, after the change, equals the "before" count (paste both).
6. **(N3)** `test_plan` payload keys stay `cases`, `coverage_notes`, `plain_summary`. The stub
   `qe-draft` packet key set after the change equals the "before" set (paste both).
7. **(N4)** All-in-one `plan` and `level-2` without risks still write the same keys; no migration. The
   `feature_spec` key sets of both stub runs after the change equal the "before" sets (paste both),
   and `git status --porcelain agent_monitoring/migrations` prints nothing.
8. `uv run python scripts/render_agent_rules.py --check` exits `0`, and
   `grep -c "begins its \`source\` with \`Acceptance criterion <N>\`" agent_core/prompts/test_plan/system.md` → `1`.
