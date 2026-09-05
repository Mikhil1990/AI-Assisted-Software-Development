# Task 01 — lift `baseline_sections` from repo-connection scope to product scope

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D8 · **Governing ADR:** [0092](../../../../../decisions/0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md) §1/§2/§6 · **Migration:** `0040`

## ⚠️ Before you start

- Read the spec's **Start here** and **Review Notes** in full, and ADR 0092 **§2 in particular** — it
  is the table of what ADR 0047 keeps. Everything in that table except §3's scoping is untouched by
  this task; if you find yourself changing the content-hash rule, the `observed`/`ratified` split, the
  coverage rule or the `approvals`-based ratification, you have drifted.
- **This task does not add a table.** It re-keys one. The four roster tables are `tasks/03`.
- Record `uv run pytest` before your first edit. Expected **≥558 passed**.
- Read, before writing: `agent_monitoring/migrations/versions/0017_baseline_sections.py` and
  `0018_baseline_section_input_digest.py` (what the table is now); `db_sqlite.py::upsert_baseline_section`,
  `get_baseline_section`, `get_baseline_sections`, `get_baseline_section_by_id`,
  `ratify_baseline_section` and their Postgres mirrors; `db.py::get_or_create_org_product_profile`
  (ADR 0077 — the **only** `product_id` resolver); `api/_app.py::api_ingest_baseline_section` and the
  two baseline GET routes; `agent_monitoring/staleness.py` (read it to confirm for yourself that it
  needs **no** change — it joins on `baseline_section_id`, not on scope).
- **`get_or_create_org_product_profile` is the resolver. Do not write a second one**, and do not add
  a `repo_connections → product_profiles` foreign key (ADR 0092 rejected alternatives).
- The current Alembic head is `0039_founder_links`.

## Steps

1. **Migration `0040_baseline_sections_product_scope`.** In one revision, for both backends:
   - add `baseline_sections.product_id TEXT` (nullable during the migration);
   - **backfill**: for each distinct `repo_connection_id`, resolve the owning `org_id` from
     `repo_connections`, then the org's earliest `product_profiles.id` — creating one if absent, with
     the same name/`ontology_version` semantics `get_or_create_org_product_profile` uses. Write it to
     every row of that connection;
   - **collision pass**, before any constraint change: group rows by `(product_id, arc42_section)`.
     For each group of size > 1:
     - if **two or more** rows have `status = 'ratified'` → **`raise` and fail the migration**, with a
       message naming the `org_id`, the `arc42_section` and every colliding row id. Do not delete
       anything, do not continue.
     - otherwise keep the single `ratified` row if there is one, else the row with the highest
       `version` (ties broken by latest `updated_at`); delete the others and **print each deleted row's
       id, section and version** to the migration's output.
   - make `product_id` `NOT NULL`, drop the old
     `UniqueConstraint(repo_connection_id, arc42_section)` and its index, add
     `UniqueConstraint(product_id, arc42_section)` plus `idx_baseline_sections_product`, and **drop
     `repo_connection_id`**.
   - `downgrade()` is not required to restore the dropped rows; say so in the docstring.
2. **Store functions, both backends.** Replace the `repo_connection_id` parameter with `product_id` on
   `upsert_baseline_section`, `get_baseline_section`, `get_baseline_sections`. `get_baseline_section_by_id`
   and `ratify_baseline_section` key on `id` and change only if they select on the dropped column.
   **The bodies otherwise do not change** — the content-hash no-op collapse, the `input_digest` gate,
   the `status != 'observed'` guard and the `version` bump rule are all correct and stay.
3. **Ingest route.** `POST /api/baseline/sections` keeps its request shape except that
   `repo_connection_id` becomes optional-and-ignored for scoping: resolve `product_id` server-side from
   `identity.org_id` via `get_or_create_org_product_profile`. A body that names a repo connection the
   caller does not own must still 404 exactly as it does today (keep that check; it is an
   authorization check, not a scoping one).
4. **Read routes.** Add `GET /api/products/{product_id}/baseline` and
   `GET /api/products/{product_id}/baseline/{arc42_section}`; the existing
   `GET /api/orgs/{org_id}/repos/{repo_id}/baseline*` routes resolve the org's product and return the
   same rows — keep them working rather than breaking every existing caller in one step.
5. **Runtime caller.** `agent-cli report-baseline` (and whatever in `agent_core/` assembles its
   payload) stops sending a scoping `repo_connection_id`. Check `agent_core/` for any other producer.
6. **Frontend.** Any SPA call site that passes a repo connection to a baseline read now reads through
   the org's product; there is one product per org, so no picker is added.
7. **Map + docs.** Update `docs/constitution/product/map/04-data-contracts.md` (the
   `baseline_sections` row) and `map/05-surface-map.md` (the routes). If the `docs_sync` hook names
   other sections, that list is the reconcile set.

## Evaluation Criteria

- `uv run alembic upgrade head` from a clean DB succeeds on **both** backends; `alembic heads` shows
  one head, `0040_baseline_sections_product_scope`, chained from `0039_founder_links`.
- A fixture DB with one org, two repo connections, each with a `'01'` row where **exactly one** is
  `ratified`: after upgrade, `SELECT COUNT(*) FROM baseline_sections WHERE arc42_section='01'` is
  `1`, and the surviving row is the ratified one with its `ratified_against_version` unchanged.
- The same fixture with **both** rows `ratified`: `alembic upgrade head` exits **non-zero**, the error
  text contains the org id, `'01'`, and both row ids, and `SELECT COUNT(*)` afterwards is still `2` —
  nothing was deleted.
- `grep -n "repo_connection_id" agent_monitoring/db_sqlite.py agent_monitoring/db_postgres.py` returns
  no hit inside any `baseline_section` function.
- Two repo connections in one org, both onboarded end to end, leave **one** `'01'` row.
- `agent_monitoring/staleness.py` is **unchanged** (`git diff --stat` shows it untouched), and D3's
  existing staleness tests pass without modification.
- `uv run pytest` at or above the recorded baseline.

## Out of scope

The four roster tables and dropping `section_correspondence_edges` (`tasks/03`). §05 (`tasks/05`).
The dossier re-scope (`tasks/06`). Any change to `recompute_section_staleness`, to the ratification
gate, or to `BaselineDeriver`.

## Close the loop

Append **one** dated entry to `docs/status/phase-d-implementation-log.md` naming the spec, this task
file, the Steps completed, each Evaluation Criterion and the real signal that met it, the pytest count
before and after, the files touched, and exactly where `tasks/02` starts. Name the stream
(`agent-context`) in that entry. **Do not** also write the stream ledger, and **do not** write
`direction-wedge.md` — nothing about direction changed. Flip the spec-plan `**Status:**` line only
when the last task is done, then run `uv run python scripts/spec_status_rollup.py --write`.
