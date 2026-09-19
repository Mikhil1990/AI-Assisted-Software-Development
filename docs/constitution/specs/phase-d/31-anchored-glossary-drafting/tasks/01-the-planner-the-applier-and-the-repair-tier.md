# Task 01 — The planner, the applier and the repair tier for §12

**Spec:** [phase-d/31](../spec-plan.md) · **ADR:** [0169](../../../../../decisions/0169-baseline-section-12-is-drafted-as-an-anchored-change-list-applied-by-code.md)
**Session:** A (the only one). **Migration:** none. **New tests:** yes, requested (VD7).

---

## ⚠️ Before you start

- Read ADR 0169 and this spec's Review Notes 1–5.
- Read `agent_core/baseline_deriver.py::BaselineDeriver.derive` / `_parse_derived` and
  `agent_core/agents/product_import.py::derive_product_sections_from_inputs._derive_one`.
- Note: `upsert_baseline_section` does not bump the version when the content hash is identical.
  Review Note 1 depends on this.

## Steps

1. §12 prompt: `agent_core/prompts/baseline/12/system.md` → `prompt_version: 6`. It keeps the
   content rules and changes the output contract to ops. `user.md` gains `{{PRIOR_SECTION}}`.
2. Repair prompt: `agent_core/prompts/baseline/12-repair/{system,user}.md` (`prompt_version: 1`).
3. `baseline_deriver.py`: `ANCHORED_SECTIONS`, `_parse_glossary`, `_validate_ops`,
   `_ops_grounded_in`, `_apply_ops`, and `BaselineDeriver(llm_client, repair_client=None)`
   with `derive(section, doc, prior_text=None)`. `DerivedSection` gains `passes`, and `text` may
   be `None`.
4. `product_import.py`: the `repair_client` kwarg, resolved from `baseline_ops_repair` when it is
   not passed. `_derive_one` passes `prior_text`, skips the write when `text is None`, and writes
   telemetry rows fail-open.
5. Config: the `baseline_ops_repair` key goes in both config files.
6. Tests in `tests/agent_core/test_baseline_deriver.py`.

## Evaluation Criteria

1. `uv run pytest` exits 0. The count is the baseline plus the new cases.
2. Empty `ops` on a stored table → `derive(...).text == prior_text` (byte-identical).
3. keep/add/amend/drop → the new rows are applied, stored rows keep their order, untouched rows
   are byte-identical, and the added rows are at the end.
4. A `drop` with no evidence, and an add with an unevidenced `backticked` identifier → rejected,
   and the table is unchanged.
5. A well-formed planner reply → the repair client is called 0 times.
6. A malformed reply → the repair client is called exactly once, and its grounded ops are
   applied (disposition `repaired`).
7. A repair that invents an op → `text is None` (disposition `unusable`).
8. In `_derive_one` against SQLite, an `unusable` §12 leaves `text`, `input_digest` and `version`
   unchanged and writes a `baseline_draft:12` telemetry row.
9. `uv run python scripts/spec_status_rollup.py --check` exits 0 after the Status flip.
