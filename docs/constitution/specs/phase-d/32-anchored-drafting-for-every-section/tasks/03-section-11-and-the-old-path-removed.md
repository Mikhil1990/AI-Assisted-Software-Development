# Task 03 — §11, the old path removed, and close-out

**Spec:** [phase-d/32](../spec-plan.md) · **ADR:** [0170](../../../../../decisions/0170-every-agent-drafted-baseline-section-is-an-anchored-change-list-applied-through-one-shape-agnostic-core.md)
**Session:** A, last of three. **Migration:** none.

## ⚠️ Before you start

- Task 02's Evaluation Criteria are met.
- §10 has no adapter and must not gain one (ADR 0170 §6). The conformance rule for future producers
  is ADR 0170 §6. It is recorded there, not restated in code.

## Steps

1. §11 prompt → `prompt_version: 5`, with the same contract change and its `incident_files`
   `realized_by` wording kept.
2. Delete `_parse_derived` and the whole-section branch of `derive`.
   `cli/reporting.derive_and_report_baseline_section`: when `text is None`, post nothing.
3. Tests (VD5), then the full `uv run pytest`.
4. Live `Follow-up` check (VD6).
5. Close the loop: implementation-log entry, `map/` rows, Status → built,
   `scripts/spec_status_rollup.py`.

## Evaluation Criteria

1. `uv run pytest` exits 0. Report the count against 681.
2. `grep -n "_parse_derived" agent_core` → no match.
3. `BaselineDeriver(...).derive("10", {})` raises `BaselineDeriverError`.
4. `git diff --stat` touches only `baseline_deriver.py`, `baseline_ops.py`, `product_import.py`,
   `cli/reporting.py`, `prompts/baseline/{01,03,05,11,prose-repair}`, the test file and docs.
5. `uv run python scripts/spec_status_rollup.py --check` exits 0 after the Status flip.
