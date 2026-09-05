# Task 06 — re-scope dossiers to the product, and add `dossier_touches`

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D8 · **Governing ADR:** [0094](../../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §2 · **Migration:** `0042`

## ⚠️ Before you start

- Read ADR 0094 §2 and §5, and [ADR 0040](../../../../../decisions/0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md)
  (the dossier is the work object — it is **re-scoped here, not replaced**).
- **Tasks 01 and 03 must be done first.** `product_id` and the roster keys must exist.
- Record `uv run pytest` before your first edit. Expected **≥558 passed**.
- Read: `agent_monitoring/migrations/versions/0007_dossier_persona_gates.py` (the table as built);
  every dossier store function in both backends; `api/_app.py`'s dossier routes;
  `api/_helpers.py::_maybe_open_closing_gate`, `_require_persona_claim`, `_dossier_claims`;
  `agent_core/cli/`'s `cmd_open_dossier`; `agent_monitoring/frontend/src/pages/Dossier.tsx`.
- **`sections_json`, `claims_json` and the five gates are unchanged.** This task changes the dossier's
  *scope* and adds a *sibling table*. A diff that touches the gate set has drifted into
  `tasks/07`/`08` or has broken ADR 0094 §7.

## Steps

1. **Migration `0042_dossier_product_scope`,** both backends, chained from `0041`:
   - add `dossiers.product_id TEXT`, backfill from each dossier's `repo_connection_id` → org →
     `product_profiles.id` (same resolution as `0040`; reuse it rather than re-deriving it), make it
     `NOT NULL`, index it, and **drop `repo_connection_id`**. There is no unique constraint on
     dossiers, so no collision pass is needed — say so in the docstring.
   - create `dossier_touches` — `id`, `tenant_id`, `dossier_id`, `target_type`
     (`block｜seam｜section`), `target_key`, **`kind`** (`predicted｜actual`), `source`, `created_at`.
     `UNIQUE(dossier_id, target_type, target_key, kind)`; index on `dossier_id`.
   - create `dossier_handoffs` — `id`, `tenant_id`, `dossier_id`, `repo_connection_id`,
     `document_json`, **`section_05_version`** (`INTEGER NOT NULL` — the `baseline_sections` version
     of `"05"` the document was cut from), `created_at`. `UNIQUE(dossier_id, repo_connection_id)`;
     index on `dossier_id`. **The hand-off is a stored document, not a message**
     ([ADR 0094](../../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
     §3) — `tasks/07` writes it once at level-1 approval and never regenerates it on read. Creating
     the table here is what keeps this unit's migration budget at three.
2. **Store functions, both backends** — dossier functions take `product_id` where they took
   `repo_connection_id`; add `add_dossier_touches`, `list_dossier_touches(dossier_id, kind=None)`,
   `put_dossier_handoff`, `get_dossier_handoff(dossier_id, repo_connection_id)`,
   `list_dossier_handoffs(dossier_id)`. `add_dossier_touches` is idempotent on its unique key;
   `put_dossier_handoff` **refuses to overwrite an existing row** — a hand-off is cut once.
3. **`predicted` and `actual` never overwrite each other.** They are separate rows distinguished by
   `kind`. A writer that upserts across `kind` has destroyed the only comparison the benchmark has.
4. **Routes.** Dossier create/list take or resolve `product_id`. Add
   `GET /api/dossiers/{id}/touches` (optionally filtered by `kind`). Keep the existing dossier routes'
   paths so `tasks/07`–`09` and the SPA are not rewritten twice.
5. **`cmd_open_dossier` and the SPA** stop passing a repo connection as the dossier's scope. A dossier
   may still *reference* connections through `block_realizations`; it is no longer *keyed* by one.
6. **Map + docs.** `map/04-data-contracts.md` gains `dossier_touches` and updates the `dossiers` row;
   `map/05-surface-map.md` updates the dossier routes.

## Evaluation Criteria

- `alembic upgrade head` succeeds on both backends; head is `0042_dossier_product_scope`; a fixture
  with two connections in one org, each holding a dossier, ends with **both** dossiers on the same
  `product_id` and **neither deleted**.
- `grep -n "repo_connection_id" ` returns no hit inside any dossier store function in either backend.
- Writing a `predicted` touch and then an `actual` touch for the same `(dossier, target_type,
  target_key)` leaves **two** rows; `list_dossier_touches(id, kind="predicted")` and
  `kind="actual"` each return one.
- `add_dossier_touches` called twice with the same rows leaves the row count unchanged.
- `put_dossier_handoff` for a `(dossier_id, repo_connection_id)` that already has a row **raises**
  rather than overwriting, and the stored `section_05_version` is unchanged.
- The five existing dossier gates open, assign and resolve exactly as before — run the existing
  dossier tests unmodified; `git diff` shows `DOSSIER_GATE_SECTION` and `_maybe_open_closing_gate`
  untouched.
- `uv run pytest` at or above the recorded baseline.

## Out of scope

Anything that *writes* touches (`tasks/07` writes `predicted`, `tasks/09` writes `actual`). The level-1
gate. The `seam_change` type. The counter. Any change to the dossier's gate set or to `claims_json`.

## Close the loop

One dated entry in `docs/status/phase-d-implementation-log.md`, stream `agent-context` named in it —
Steps, criteria and signals, pytest before/after, files touched, `map/` rows, and where `tasks/07`
starts. No stream-ledger entry, no `direction-wedge.md` line.
