# U3 · tasks/02 — Questionnaire v3: only the must-know facts

**Session B.** Stream `agent-context`. One data-only migration (`0055`).

## ⚠️ Before you start

- Read ADR 0140 §1 and §5, ADR 0137 §4 (kept), the spec's VD4–VD6 and Review Notes 2 and 7.
- **Closed:** v3 is exactly VD4's table — do not keep any other v2 field "just in case", do not add one.
  v2 is not edited (stored profiles pin a version). `persona_owners` is gone. Per-category sign-offs stop
  being created; existing ones are left alone.
- Read before editing: `agent_core/ontology/loader.py` (`_ALLOWED_TYPES`, validation, `compute_completeness`,
  `CURRENT_ONTOLOGY_VERSION`), `product_ontology.v2.json`, `0053_product_profiles_ontology_v2.py` (the
  precedent), `product_import._product_input_document`, the code that creates `profile_ratification`
  approvals (`search_graph(name_pattern=".*profile_ratification.*", limit=15)`), `frontend/src/understanding.ts`
  and `copy.ts::optionLabel`.

## Steps

1. Author `agent_core/ontology/product_ontology.v3.json` per VD4. Every field: `question` (still needed —
   the interview reads it as the fact's meaning), `consumed_by` naming a real reader, `detectable` where
   `detect_answers` fills it. The five connect-flow fields get `"asked": false`; the loader accepts the
   key and validates it is boolean.
2. Loader: accept and validate `option_labels` (keys must be a subset of `enum_values`); `CURRENT_ONTOLOGY_VERSION = 3`.
3. Migration `0055_product_profiles_ontology_v3.py` per VD5 (data only, both backends' SQL paths, idempotent
   on re-run). Downgrade sets version back to 2 and deletes only the `parts` rows it wrote.
4. `_product_input_document`: filter answers to keys in the profile's version (ADR 0137 §4).
5. Stop creating per-category `profile_ratification` approvals (remove the creation call; leave the
   approval type and its handler for existing rows).
6. `understanding.ts`: *Confirmed* inputs become "all v3 required facts human-answered" + "no open
   questions" (the open-question count is `0` until tasks/03 supplies it — pass it as an input, don't fake it)
   + "all drafted sections signed". Drafted-stage next action text becomes **Answer questions**.
7. `copy.ts::optionLabel` reads `option_labels` from the ontology instead of its hard-coded map (keep the
   fallback to the raw value).
8. Reconcile: `map/04` (`product_profiles` / ontology rows), ADR-linked lines in `docs/status/agent-context.md`
   are left to the log; update `docs/architecture/blocks/` onboarding page if it lists ontology fields.

## Evaluation Criteria

| # | Criterion | Signal |
|---|---|---|
| 1 | v3 shape is exact | `python3 -c` over v3: required keys == the 7 in VD4, total fields == 18, `persona_owners` absent, every `consumed_by` not starting with `none` |
| 2 | Loader validates | `uv run python -c "from agent_core.ontology import load_ontology; load_ontology(3)"` exit 0; a copy with a bad `option_labels` key raises (one-off command output, not a new test) |
| 3 | Migration moves every profile | before/after: `SELECT ontology_version, count(*) FROM product_profiles GROUP BY 1` → all 3; a fixture profile with a 2-item `repositories` answer now has a `parts` answer with 2 items, `path == ""` |
| 4 | Migration reversible + idempotent | upgrade → downgrade -1 → upgrade exit 0; second upgrade run writes no duplicate `parts` rows |
| 5 | Dropped answers don't reach drafting | fixture with a stored `persona_owners` row: `_product_input_document` output (printed) does not contain it |
| 6 | No new category sign-offs | answer the last required fact in a category locally → `GET /api/approvals` shows no new `profile_ratification` |
| 7 | Suite | `uv run pytest` count ≥ baseline (tests asserting v2 as current may need updating — list each changed test in the log; no new tests), `npx tsc --noEmit` exit 0 |
