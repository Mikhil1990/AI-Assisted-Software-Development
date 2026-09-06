# Task 01 — the `packets` table, the envelope, and `dossier_handoffs` folded in

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D10 · **Governing ADR:** [0099](../../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md) §1/§2/§3 · **Migration:** one — **the only migration in this spec**

## ⚠️ Before you start

- Read ADR 0099 **§1** (the envelope, field by field), **§2** (a packet is not an approval) and **§3**
  (the fold and the six types).
- Read the spec's **Review Notes 4 and 5** — both are about this task and both describe regressions
  that a passing test suite will not catch.
- Read, in the source: migration `0042_dossier_product_scope.py` (which created `dossier_handoffs`),
  `db_sqlite.py::put_dossier_handoff` / `get_dossier_handoff` / `list_dossier_handoffs`, their
  `db_postgres.py` twins, and their re-exports in `agent_monitoring/db.py`.
- **This is one migration.** Creating `packets`, moving the `dossier_handoffs` rows and dropping that
  table are one revision. Determine the current Alembic head first (`uv run alembic heads`) and revise
  from it — the number is assigned against the real head, expected `0044`.
- Record `uv run pytest` before your first edit. Expected **≥558 passed**.
- **The write-once rule is not yours to relax.** D8 decided it; this task carries it across.

## Steps

1. **Create `packets`** with exactly ADR 0099 §1's envelope: `id`, `tenant_id`, `type`, `version`,
   `producer`, `produced_by`, `signed_by`, `signed_at`, `signed_against`, `subject_type`, `subject_id`,
   `repo_connection_ids` (JSON array), `payload_json`, `supersedes`, `status`, `created_at`.
   Index `(tenant_id, subject_type, subject_id, type)` and `(tenant_id, type, status)`.
   `status` is `draft｜signed｜superseded｜withdrawn`; `producer` is `agent｜customer_upload｜absent`.
2. **Migrate every `dossier_handoffs` row into `packets`** as `type='repo_handoff'`,
   `subject_type='dossier'`, `subject_id=<dossier_id>`, `repo_connection_ids=[<repo_connection_id>]`,
   `payload_json=<document_json>`, **`signed_against=<section_05_version>`**, `producer='agent'`,
   `status='signed'`, `created_at` preserved. Then **drop `dossier_handoffs`** and its index.
3. **`downgrade()` restores `dossier_handoffs`** and moves the `repo_handoff` rows back, restoring
   `section_05_version` from `signed_against`. Round-tripping must lose nothing.
4. **Write the store functions** in `db_sqlite.py` and `db_postgres.py`, identical in both:
   `create_packet`, `get_packet`, `list_packets` (by subject, by type, by connection), `sign_packet`,
   `supersede_packet`, `withdraw_packet`. Re-export from `agent_monitoring/db.py`.
5. **Enforce write-once for `repo_handoff` in `create_packet`** — a second `repo_handoff` for the same
   `(subject_id, repo_connection_id)` raises `ValueError` with D8's message intact (ADR 0094 §3).
   Every other type may have several versions.
6. **Repoint every existing caller** of `put_dossier_handoff` / `get_dossier_handoff` /
   `list_dossier_handoffs` — the level-1 approve handler, the hand-off route, the SPA's data source —
   at the new functions. Keep the route contract of
   `GET /api/dossiers/{id}/handoffs/{connection_id}` **byte-identical in its response shape**,
   including the version stamp field name the SPA reads.
7. **Docs.** `map/04-data-contracts.md` gains the `packets` envelope and loses `dossier_handoffs`;
   `docs/product/approval-model.md` gains a line saying a packet is a separate object from an approval
   and pointing at ADR 0099 §2.

## Evaluation Criteria

- `uv run alembic upgrade head` then `uv run alembic downgrade -1` then `upgrade head` again completes
  clean, and a `repo_handoff` row seeded before the first upgrade has the **same** `signed_against` and
  the **same** `payload_json` after the round trip. Show the three commands and their output.
- A `dossier_handoffs` table no longer exists: `uv run python -c "..."` inspecting
  `sqlite_master`/`information_schema` returns no such table, and
  `grep -rn "dossier_handoffs" agent_monitoring/ agent_core/ --include=*.py` matches **only** inside
  the migration file.
- `create_packet` called twice for the same `(dossier, repo_connection)` with `type='repo_handoff'`
  raises `ValueError`; called twice with `type='feature_spec'` creates two rows with `version` 1 and 2.
  A test asserts both.
- A hand-off written before this task's migration, fetched through
  `GET /api/dossiers/{id}/handoffs/{connection_id}` after it, returns the **original** §05 version and a
  response body whose keys are unchanged from D8's contract. Diff the JSON keys against the pre-change
  response and show they match.
- The six `status` values and three `producer` values are each round-trippable through both backends —
  a parametrised test over `db_sqlite` and `db_postgres` (the latter skipped without a live PG, and
  **say so** if it skips).
- `uv run pytest` at or above the recorded baseline.

## Out of scope

The type registry and declared shapes (`tasks/02`). Any route that creates a packet other than
`repo_handoff`. Provenance semantics beyond storing the field (`tasks/03`). Yellow (`tasks/04`).
Any admission check anywhere — that is unit **D11**.

## Close the loop

One dated entry in `docs/status/phase-d-implementation-log.md`, stream `agent-context` named in it —
Steps, criteria and their real signals, pytest before/after, files touched, `map/04` updated, and where
`tasks/02` starts. **No second migration in this spec** — if a later task reaches for
`alembic revision`, that is a decision changing, not a detail.
