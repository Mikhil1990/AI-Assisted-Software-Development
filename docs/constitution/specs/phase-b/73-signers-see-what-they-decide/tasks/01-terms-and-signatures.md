# tasks/01 (session A) — terms from both producers, and the signature map

**Stream `agent-context`. No migration.** Touches `agent_core/agents/product_understanding.py`,
`agent_core/cli/dossier.py`, `agent_core/agents/feature_planning.py`, `agent_core/cli/plan_build.py`,
`agent_monitoring/api/_app.py`.

## ⚠️ Before you start

- Read the spec's VD1–VD4, VD14 and Review Notes 1–3, 8. ADR 0213 §2, ADR 0212 §4.
- Read `product_understanding.py::compute_required_personas` (`:456-620`) — copy the existing
  `brief`/`brief_error` independent-parse pattern for `terms`.
- Read `dossier.py::_compute_and_store_required_personas` (`:288-332`) — it already calls
  `merge_dossier_meta` twice; follow the same shape.
- Read `feature_planning.py`'s `DEFAULT_SYSTEM_PROMPT` and `_parse_risks` (`:208-231`, `:303-313`).
- Read `plan_build.py:455-505` — the optional-key pattern for `feature_spec_payload`.
- Read `_app.py::api_ratify_dossier_section` (`:5267-5310`) in full.
- Record the test baseline. Do not add tests (K7).

## Steps

1. `compute_required_personas` gains a third independent output, `terms` (list of `{term, meaning,
   source}`; drop any entry with no `source`). Add `terms`/`terms_error` to the empty and real return
   dicts; extend the prompt to ask for it, sourced from the product §12 glossary already in
   `product_profile`/`mirrored_docs`, or `"new to this product"`.
2. `_compute_and_store_required_personas` merges `{"terms": terms or [], "terms_error": terms_error}`
   into dossier meta beside the existing `brief_error` merge.
3. Feature Planning's Format B gains `## Terms`, parsed by a new `_parse_terms` mirroring
   `_parse_risks`, dropping unsourced entries; add `terms: List[dict]` to `FeaturePlanResult`.
4. `plan_build.py`: `if result.terms: feature_spec_payload["terms"] = result.terms` beside the
   existing `if result.risks:` line — omitted, never `[]`, when empty.
5. In `api_ratify_dossier_section`, right after `sections[section] = "ratified"` and inside the same
   connection block, build `signature = {artifact_kind, artifact_id: dossier_id, version, signed_by:
   identity.email or "unknown", signed_at: <now, UTC ISO>}` and merge it into dossier meta under
   `section_signatures[section]`, never clobbering another section's entry. `version` = the current
   `section_artifacts[section].version` if already computable server-side at this point, else a
   write-timestamp placeholder — do not block this step on tasks/02's SPA wiring.
6. Confirm `merge_dossier_meta` is backend-agnostic (one function, not a per-backend copy) before
   assuming any `db_sqlite.py`/`db_postgres.py` edit is needed; correct this task's Touches list if not.

## Evaluation Criteria

Scratch script, fake `LLMClient` for both agents, temp DB, one org/product with a §12 glossary term
("widget"), one dossier.

1. `uv run pytest` identical before/after.
2. Malformed `terms` in a `compute_required_personas` reply still returns a good `required_personas`
   and `brief`; `terms` comes back `[]`.
3. A reply with one sourced and one unsourced term entry → stored `terms` has exactly 1 entry.
4. A Feature Planning reply with `## Terms` (one sourced, one unsourced) → `feature_spec_payload`'s
   `terms` has exactly 1 entry; a reply with no `## Terms` heading → key absent, never `[]`.
5. Ratifying `"12"` on a `pending_review` dossier writes `section_signatures["12"]` with all five
   fields non-null; `sections["12"] == "ratified"` unchanged, and an existing reader of that string
   (e.g. `_maybe_open_closing_gate`) still works unmodified.
6. Ratifying `"11"` then `"12"` leaves both keys in `section_signatures`, unmodified by each other.
7. `git diff --stat` matches this task's Touches list.

## Close the loop

Append one dated entry to `docs/status/phase-b-implementation-log.md` (steps, criteria + signals,
test counts, files, where tasks/02 starts). Update `map/` rows the `docs_sync` hook names. Do not
flip the spec Status line.
