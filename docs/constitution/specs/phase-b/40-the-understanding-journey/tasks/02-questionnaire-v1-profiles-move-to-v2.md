# U2 · tasks/02 — Every v1 product profile moves to questionnaire v2

**Session A — second.** `tasks/01`'s criteria must be verified in the log first. **This is session A's one
migration.**

## ⚠️ Before you start

- Read ADR 0134 §4 and the spec's VD9, Review Note 9.
- **VD9 is closed.** One Alembic data migration, both backends. Not an admin button, not a lazy upgrade on
  read, not "leave v1".
- Read `agent_monitoring/migrations/versions/0051_repo_github_installation_id.py` (the latest; take the next
  number), `agent_core/ontology/product_ontology.v1.json` and `.v2.json`, `loader.py` completeness, and
  `_helpers.py` `_maybe_open_profile_ratification_gates`.
- Confirm from the two JSON files that every v1 `field_key` exists in v2. If one does not, **stop** — VD9's
  "no answer rows change" would be false.

## Steps

1. New migration `0052_product_profiles_ontology_v2.py`: `upgrade()` runs
   `UPDATE product_profiles SET ontology_version = 2 WHERE ontology_version = 1`; `downgrade()` is a no-op
   whose docstring says which rows were v1 is not recorded. No DDL.
2. No change to answer rows, approvals, or `CURRENT_ONTOLOGY_VERSION`.
3. `map/04-data-contracts.md` `product_profiles` row: all profiles are v2 from this migration on.

## Evaluation Criteria

| # | Criterion | Signal |
|---|---|---|
| 1 | Every v1 key exists in v2 | the one-line Python diff of field keys over both JSON files → `only v1: set()` |
| 2 | Migration upgrades a v1 row and leaves answers identical | scratch SQLite at head−1 with one v1 profile + 3 answers: `alembic upgrade head` → `ontology_version = 2`; `SELECT field_key, value_json, version FROM product_profile_answers` identical before/after (both pasted) |
| 3 | Completeness now scores v2 | `GET …/profile/completeness` on that profile: `build_and_test` required total 0, `repositories` in `missing_required` |
| 4 | Idempotent | a second `alembic upgrade head` → no error, no row change |
| 5 | Postgres | ran it, or stated not run and why, in the log |
| 6 | Suite unchanged | `uv run pytest` count equals `tasks/01`'s after-count |
