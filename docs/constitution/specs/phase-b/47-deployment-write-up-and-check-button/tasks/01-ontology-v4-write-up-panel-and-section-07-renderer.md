# tasks/01 — ontology v4, the cloud-read proposal, the write-up panel, and the §07 renderer

**Stream `deployment`. One data-only migration (both backends) — the session's one.** Backend:
`agent_core/ontology/` (v4 file, loader version), `agent_monitoring/migrations/versions/` (one
migration), `agent_monitoring/api/_app.py` / `_helpers.py` (proposal + confirm routes), the §07
renderer beside `derive_section_05_from_roster`. Frontend: the Settings → Cloud write-up panel and
the Product-tab summary.

## ⚠️ Before you start

- Read [ADR 0172](../../../../../decisions/0172-baseline-section-07-is-a-cloud-read-human-confirmed-write-up-rendered-by-code-and-deployment-checking-is-view-only.md)
  in full, plus the spec's §Verified Decisions and §Review Notes. **Closed, not choices:** §07 is
  rendered by deterministic code, never an LLM (VD, ADR 0172 §2); the read proposes, only a person's
  confirm writes (VD2); admin or `sre_ops` confirms, any member views (VD3); the panel lives in
  Settings → Cloud (ADR 0165).
- Read `agent_core/ontology/loader.py` (field types, `_ALLOWED_ITEM_TYPES`, `UNKNOWN_ANSWER`) and
  `product_ontology.v3.json`'s `parts` field — the `record_list` template. Read migration
  `0055_product_profiles_ontology_v3.py` — the migration this one mirrors.
- Read `derive_section_05_from_roster` and how its output lands in `baseline_sections`
  (ADR 0092 §4), and the section→persona map in `_helpers.py` for the `sre_ops` §07 owner.
- Read how the cloud read is invoked today (`agent_core/cli/pipeline.py::cmd_pipeline_audit`,
  `infra_audit`) — the proposal route calls the same read functions directly, not the CLI, and not
  the DevOps narration.
- `uv sync --extra dev --extra monitoring && uv run pytest` — record the count before the first edit;
  do not add tests (K7). Do not commit (K8). Do not touch source outside this task's files without
  saying so.

## Steps

1. **Ontology v4.** Add `product_ontology.v4.json`: the v3 fields unchanged plus the `deployment`
   category with the two `record_list` fields exactly as VD1 specifies (keys, types, enums,
   required flags, questions in plain words). `consumed_by` on both fields names the §07 renderer
   and the `pipeline-status` job. Bump `CURRENT_ONTOLOGY_VERSION` to 4. The loader needs no new
   capability — `record_list` and `list` item fields already exist.
2. **Data-only migration** (next free number, both backends, idempotent, reversible like `0055`):
   every `product_profiles.ontology_version` → 4; no DDL; no answer rows touched; downgrade → 3.
3. **Cloud-read proposal.** A route (admin or `sre_ops` gated, org- and product-scoped) that runs
   the pipeline read and the infra read through the R12 grant / `cloud_credentials` seam for the
   product's connected cloud and returns **proposed** `pipelines` and `cloud_pieces` answers mapped
   straight from the structured read results — no LLM in the mapping. It writes nothing.
4. **Confirm route.** Writing `pipelines` / `cloud_pieces` answers goes through the existing
   profile-answer save path, gated to admin or the `sre_ops` holder. On save, re-render §07 (step 5)
   so the section and its staleness move with the answers.
5. **§07 renderer.** Deterministic code that renders the confirmed answers into the §07
   `baseline_sections` row — same trigger and storage path as `derive_section_05_from_roster`
   (ADR 0092 §4): a new answer set produces a new content-hash version and stales the `sre_ops`
   signature; the prose names each pipeline's system, name, trigger, branch, environments in order,
   run time, where results are seen, who to ask, and each cloud piece's kind and purpose; fields
   answered "I don't know" appear in plain words as not yet captured. No products confirmed → no §07
   row (absent = not yet derived, not empty text).
6. **Write-up panel** in Settings → Cloud, next to the cloud access panel: the confirmed lists, a
   **Read the cloud** button (runs step 3, shows the proposal for confirm/correct/edit), the
   confirm action (step 4), and "I don't know" states as everywhere else. Members see it read-only
   (ADR 0166 §2 pattern: state in words, no fake control). A read-only summary lands on the Product
   tab linking to the panel.

## Evaluation Criteria

Verify with real signals, not self-report:

- `uv run pytest` passes with no new tests added; count recorded before/after in the log.
- The loader loads v4 fail-loud: a `record_list` item with a nested `record_list` or an unknown
  item type raises (existing validation, exercised by importing v4 in a `uv run python -c` check).
- The migration runs on both backends (`uv run alembic upgrade head` against SQLite and the Postgres
  path used by CI): every profile row reports `ontology_version=4`, zero answer rows changed
  (row counts before/after), second run is a no-op, downgrade returns every profile to 3.
- With a seeded test product: the proposal route returns pipelines/pieces matching a stubbed read
  result and performs no writes (answer rows unchanged after the call); the confirm route writes and
  a member's confirm is refused (403).
- After confirming two pipelines (one `merge_to_main`, one `manual`): a §07 `baseline_sections` row
  exists whose text names both pipelines' fields word-for-word from the answers; changing an answer
  bumps the version and stales the `sre_ops` signature; the Product tab shows the summary.
- Same answers re-confirmed → identical §07 text (no diff), no version bump.
