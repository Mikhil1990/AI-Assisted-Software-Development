# Task 02 — ontology v2: repository roles and per-repo build/test

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D8 · **Governing ADR:** [0095](../../../../../decisions/0095-the-onboarding-interview-learns-repository-roles-and-per-repo-build-and-test.md) · **Migration:** none

## ⚠️ Before you start

- Read ADR 0095 in full, and [ADR 0071](../../../../../decisions/0071-the-product-ontology-is-an-authored-schema-the-onboarding-interview-is-llm-run.md)
  §1/§4 (the ontology is **authored**, the interview may never invent, rename or drop a field, and
  `org_runtime_config`/`repo_connections` stay authoritative for the facts they own).
- **This task adds no migration and no column.** `product_profiles` and `product_profile_answers` are
  untouched. If you reach for `alembic revision`, you have taken one of ADR 0095's rejected
  alternatives.
- Record `uv run pytest` before your first edit. Expected **≥558 passed**.
- Read, before writing: `agent_core/ontology/product_ontology.v1.json` (the whole file);
  `agent_core/ontology/loader.py` — `_ALLOWED_TYPES`, `_parse`, `_artifact_path`, `Field`,
  `compute_completeness`, `UNKNOWN_ANSWER`; and whatever runs the interview
  (`run_and_report_onboarding_interview` and its caller in `agent_core/cli/`).
- **`product_ontology.v1.json` stays on disk and keeps loading.** Profiles pinned to `ontology_version
  = 1` must behave byte-identically after this task (Review Note 12).

## Steps

1. **`record_list` type.** Add `"record_list"` to `_ALLOWED_TYPES`. A `record_list` field declares an
   `item_fields` list whose entries carry the same `key` / `label` / `question` / `type` / `required`
   shape as a top-level field. Extend `_parse`'s **fail-loud** validation over item fields — duplicate
   item key, missing `question`, invalid item type — and give `Field` an `item_fields` attribute that
   `to_dict()` round-trips. Item types are restricted to the scalar types (no nested `record_list`).
2. **Author `agent_core/ontology/product_ontology.v2.json`.** Copy v1, set `"version": 2`, and:
   - add to the `repositories_and_access` category a field `repositories`, `type: "record_list"`,
     `required: true`, `consumed_by: "agent_core.agents.onboarding (import order); unit D9 (repo
     profile)"`, whose `item_fields` are `url` (string, required), `role` (enum, required,
     `["backend","frontend","database","other"]` — **exactly these four**), `build_command` (string,
     required), `test_command` (string, required);
   - flip `build_command`, `test_command`, `package_manager` and `primary_language` to
     `"required": false` and extend each one's `help` to say it is the monorepo shorthand and that
     the per-repo answer wins where both are present.
   - Leave every other field, key and question **unchanged** — the interview may not drop a field.
3. **Completeness.** Teach `compute_completeness` one rule and no more: a `record_list` counts as
   answered when its value is a list with **≥1 item** and every item has a non-empty, non-`UNKNOWN_ANSWER`
   value for each `required` item field. An incomplete item is reported in `missing_required` as
   `"<field_key>[<index>].<item_key>"`. The function stays pure, deterministic, uncached and
   DB-free (ADR 0071 VD7).
4. **New profiles pin v2.** Wherever `get_or_create_org_product_profile` supplies
   `ontology_version` for a *new* profile, it becomes the current authored version (2). **Existing
   profiles are not re-pinned and are not backfilled.**
5. **The interview asks it.** The LLM-run interview must ask `repositories` as a repeated question
   (how many repositories, then per repository: url, role, build command, test command) and store one
   answer row whose `value_json` is the list of objects. It may not invent item keys.
6. **Derived import order, as a suggestion.** Add a pure helper — next to the ontology loader, not in
   the API layer — that takes the `repositories` answer and returns the order
   `backend* → database* → frontend* → other*`, stable within each group by the order answered. It
   returns a suggestion; `tasks/04` is what presents it and lets a human reorder.
7. **Docs.** `docs/help/onboarding.md` gains the multi-repo sequence (list every repository and its
   role first, then connect them in the derived order). Reconcile whatever the `docs_sync` hook names.

## Evaluation Criteria

- `load_ontology(1)` and `load_ontology(2)` both succeed; `load_ontology(2).field("repositories").type
  == "record_list"` and its item `role` enum is exactly `["backend","frontend","database","other"]`.
- A malformed v2 with a duplicate item key, or an item field with no `question`, raises at
  `load_ontology` time — not at first use.
- `compute_completeness(load_ontology(2), answers)` where `repositories` holds two items and the
  second is missing `test_command` reports `"repositories[1].test_command"` in `missing_required`;
  with both items complete it reports neither.
- `compute_completeness(load_ontology(1), <today's fixture answers>)` returns a result **identical**
  to the pre-task result — a v1-pinned profile is unaffected.
- The order helper returns `[api, worker, db, web]` for roles `[backend, database, frontend, backend]`
  answered as `[api, db, web, worker]` — backends first in answer order, then database, then frontend.
- `git diff --stat` shows **no** new file under `agent_monitoring/migrations/versions/` and no change
  to `0029_product_profile.py`.
- `agent_core/ontology/product_ontology.v1.json` still exists and is byte-identical.
- `uv run pytest` at or above the recorded baseline.

## Out of scope

The import itself (`tasks/04`) — this task produces the answers and the order *helper*, nothing that
onboards. The repo-profile document that consumes per-repo build/test (unit **D9** — do not start it,
and do not re-decide the field shape it inherits). Any change to `product_profile_answers`.

## Close the loop

One dated entry in `docs/status/phase-d-implementation-log.md` — spec, this task file, Steps done,
criteria and their real signals, pytest before/after, files touched, and where `tasks/03` starts.
Stream `agent-context`, named in that entry. No stream-ledger entry, no `direction-wedge.md` line.
