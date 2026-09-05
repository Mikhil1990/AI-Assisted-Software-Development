# Task 03 — the four roster tables; retire `section_correspondence_edges`

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D8 · **Governing ADR:** [0093](../../../../../decisions/0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md) · **Migration:** `0041`

## ⚠️ Before you start

- Read ADR 0093 in full — **§1** (a seam is a node, one provider, and the platform never stores the
  schema), **§3** (why the authored section↔section link is cut), **§4** (the five links) and **§5**
  (the unknown-consumer rule). Read ADR 0092 §3 for why none of these rows is ever signed.
- Read `agent_monitoring/migrations/versions/0024_section_correspondence_edges.py`'s docstring
  **before** dropping the table — it already declares itself a disposable projection, which is what
  makes this retirement safe rather than a data loss.
- Record `uv run pytest` before your first edit. Expected **≥558 passed**.
- Read: `db_sqlite.py`'s `section_correspondence_edges` store functions and their Postgres mirrors;
  every reader of them (`grep -rn "correspondence" --include=*.py --include=*.tsx .`);
  `api_ingest_baseline_section`'s `correspondence` handling; and
  [phase-d/11](../../11-correspondence-edges/spec-plan.md) so you know what is being replaced.
- **Task 01 must be done first** — these tables are keyed by `product_id`, which does not exist yet
  otherwise.
- **None of these four tables gets a `status`, a `version`, a `ratified_by`, or a
  `ratified_against_version` column** — not even nullable, not even unread (Review Note 2).

## Steps

1. **Migration `0041_product_roster`,** both backends, chained from `0040`:
   - `product_blocks` — `id`, `tenant_id`, `product_id`, `block_key`, `name`, `purpose`,
     `kind` (`service｜app｜library｜datastore｜job｜external`), `owner_persona`, `describing_section`
     (the arc42 section this row belongs to — `'05'` today), `created_at`, `updated_at`.
     `UNIQUE(product_id, block_key)`.
   - `product_seams` — `id`, `tenant_id`, `product_id`, `seam_key`, **`provider_block_key`** (exactly
     one, `NOT NULL`), `contract_kind`, `identifier`, `owner_persona`, `stability`, `relationship`,
     `describing_section`, `created_at`, `updated_at`. `UNIQUE(product_id, seam_key)`.
   - `seam_consumers` — `id`, `tenant_id`, `product_id`, `seam_key`, `consumer_block_key`,
     **`evidence`** (`derived｜declared｜unknown`, `NOT NULL`), `created_at`, `updated_at`.
     `UNIQUE(product_id, seam_key, consumer_block_key)`.
   - `block_realizations` — `id`, `tenant_id`, `product_id`, `repo_connection_id`, `block_key`,
     `path`, `source`, `created_at`, `updated_at`.
     `UNIQUE(product_id, repo_connection_id, block_key, path)`.
   - **drop `section_correspondence_edges`** and its two indexes.
   - `product_id` index on each new table. No FK to `product_profiles` beyond the column (matching
     how the rest of the schema treats `tenant_id`).
2. **Store functions, both backends** — list/upsert/delete per table, all taking `product_id` and
   `tenant_id`, all plain CRUD. Add `list_seams_with_consumers(conn, tenant_id, product_id)` returning
   each seam with its consumer rows, because that join is what level 1 reads and writing it once stops
   four call sites inventing it.
3. **Delete the correspondence machinery.** Remove the `section_correspondence_edges` store functions
   from both backends, their exports in `db.py`, the `correspondence` field on the baseline-ingest
   request model and its handling in `api_ingest_baseline_section`, and any SPA reference. `grep -rn
   "section_correspondence" --include=*.py --include=*.ts --include=*.tsx .` must come back empty
   outside `docs/` and the dropping migration.
4. **Read/write routes** under `/api/products/{product_id}/` — `blocks`, `seams`,
   `seams/{seam_key}/consumers`, `realizations`. Org-scoped auth exactly as the baseline routes are;
   `product_id` must belong to the caller's org or `404`.
5. **The unknown rule, at the serialization boundary.** Any response carrying a seam includes a
   derived `consumers_state` of `known` or `unknown`, and when `unknown` the consumer list is
   accompanied by the literal text **`unknown consumers — human check`**. A seam whose consumer rows
   are all `evidence != 'unknown'` and empty is the *only* case that may report *no consumers*.
   Implement this once, in the serializer, not per route.
6. **The grain rule of thumb goes in the code as a comment, not as a check.** Put *one block = one
   deployable thing, or one datastore, or one external system* in the `product_blocks` module
   docstring, with a pointer to ADR 0093 §2 saying it is deliberately unenforced.
7. **Map + docs.** `map/04-data-contracts.md` gains four rows and loses
   `section_correspondence_edges`; `map/05-surface-map.md` gains the routes.
   [phase-d/11](../../11-correspondence-edges/spec-plan.md)'s Status-line prose gains a superseded
   note pointing at ADR 0093 (edit the Status line, then run the rollup — never hand-edit a generated
   block).

## Evaluation Criteria

- `uv run alembic upgrade head` succeeds on both backends; head is `0041_product_roster`.
- `grep -rn "section_correspondence" --include=*.py --include=*.ts --include=*.tsx .` returns hits
  **only** in `agent_monitoring/migrations/versions/` and `docs/`.
- `grep -nE "\b(status|version|ratified_by|ratified_against_version)\b"` over the four new
  `create_table` blocks in `0041_product_roster.py` returns **nothing**.
- Inserting two `product_seams` rows with the same `(product_id, seam_key)` raises an integrity error;
  a seam row cannot be written without `provider_block_key`.
- `GET /api/products/{id}/seams` for a seam with one `evidence='unknown'` consumer row returns
  `consumers_state == "unknown"` and a body containing `unknown consumers — human check`; the same
  seam with an empty, all-`declared` consumer list returns `consumers_state == "known"`.
- A `product_id` belonging to another org returns `404` on every new route.
- `uv run pytest` at or above the recorded baseline.

## Out of scope

Populating any of these tables (`tasks/04`). §05's prose (`tasks/05`). `dossier_touches` (`tasks/06`).
Any staleness logic — moving a roster row stales §05 through the **unmodified** D3 path once
`tasks/05` lands, and nothing here computes staleness.

## Close the loop

One dated entry in `docs/status/phase-d-implementation-log.md` (stream `agent-context` named in it) —
Steps, criteria and signals, pytest before/after, files touched, `map/` rows updated, and where
`tasks/04` starts. No stream-ledger entry, no `direction-wedge.md` line.
