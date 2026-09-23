# Task 01: Brief storage (migration 0065) and the intake producer

**Spec:** [The Feature Brief](../spec-plan.md) — Implementation Plan step 1 · Session A, task 1 of 2
**Depends on:** Nothing. Every decision this task needs is closed — [ADR 0194](../../../../../decisions/0194-the-feature-brief-is-one-living-dossier-scoped-document-drafted-in-the-persona-passs-own-call-and-stored-as-one-json-column-on-dossiers.md)
§1/§2 (storage, sections, producer, fail-open), Verified Decisions 1–2.

## ⚠️ Before you start — address these first

**1. Record the test baseline before your first edit.** `uv sync --extra dev --extra monitoring
&& uv run pytest` — the repo baseline is **691 passed** (CLAUDE.md §8). Any failure after your
first edit is yours; do not inherit confusion about it.

**2. This is the session's one migration.** If you find yourself writing a second revision, stop —
the spec's grouping rule allows one migration per session, and every later task reads this column
without migrating anything.

**3. There are no forks in this task.** Where a step reads like a choice, it isn't:

- The storage is **one JSON column on `dossiers`** — not a table, not a packet. If a step tempts
  you toward `packets` or a new table, re-read [ADR 0194](../../../../../decisions/0194-the-feature-brief-is-one-living-dossier-scoped-document-drafted-in-the-persona-passs-own-call-and-stored-as-one-json-column-on-dossiers.md)
  §1 and the spec's Review Note 1.
- The producer is **the existing persona call, widened** — not a second class-A call. If you are
  adding a `build_llm_client(...)` call site, you have drifted (ADR 0114 §1).

**4. Two traps specific to this task:**

- **The persona half and the brief half must fail independently.** One `try/except` wrapping the
  whole widened reply means a malformed `brief` discards a perfectly good persona set (or the
  reverse). Parse and store the two halves separately; each gets its own error string (spec
  Review Note 2).
- **`db.py` re-exports every accessor by name, once per backend.** A new store function added to
  `db_sqlite.py` but missing from one of `db.py`'s two import lists fails only at runtime, only
  on one backend (guardrail A7). Add all three together.

**5. Do not add tests unless asked (K7).** Run the existing suite; verify with the scratch script
in the steps (delete it after — Verified Decision 9).

---

## Steps

1. **Migration `0065_dossier_feature_brief`:** one Alembic revision adding the nullable
   `feature_brief_json` column (`TEXT`) to `dossiers`, backend-neutral ops, both dialects.
   `NULL` for every existing row — never backfilled (the `work_kind`/`request_text` precedent).
2. **Store + append accessors, all three files together** (`db.py`, `db_sqlite.py`,
   `db_postgres.py`):
   - `get_dossier_feature_brief(conn, org_id, dossier_id) -> Optional[dict]` — parsed JSON or
     `None`; a corrupt row returns `None` (logged), never raises into a render.
   - `set_dossier_feature_brief(conn, org_id, dossier_id, brief: dict) -> bool` — the intake
     draft write (v1).
   - `append_dossier_feature_brief(conn, org_id, dossier_id, entry: dict) -> Optional[dict]` —
     the guarded read-modify-write: reads the current brief, refuses a missing one (`None` —
     there is nothing to append to; an intake failure is not healed by later appends), bumps
     `version`, stamps `appended_at`, appends `entry` to `appends[]`, writes. On a concurrent
     version bump, retry once, then return `None` and let the caller log — never block, never
     raise into the resolve path (ADR 0195 §3).
3. **Widen the persona pass** (`agent_core/agents/product_understanding.py`):
   `compute_required_personas`'s prompt gains the brief instruction — write (a) what this feature
   means from a product-expert's point of view, (b) the block/seam keys it likely touches with
   one line of why, (c) the feature decisions the requester/PM need to make, phrased as
   questions, options only where genuinely choosing — and its reply contract gains an optional
   `brief` object (`meaning`, `touches.block_keys`/`seam_keys`/`repos`/`note`,
   `decisions_needed[]`, `sources[]`). The existing persona-set keys are untouched.
4. **Store the brief in the `open-dossier` job** (`agent_core/cli/dossier.py::
   _compute_and_store_required_personas`): parse the reply's two halves independently; on a
   well-formed brief, assemble the stored shape (`version: 1`, `drafted_at`, `drafted_run_id`,
   the four sections) and `set_dossier_feature_brief`; on any brief failure set `brief_error`
   in the dossier's meta claims via `merge_dossier_meta` (the `suggestion_error` shape) and
   leave the column `NULL`. Record `brief_error: None` on success. The run report's footer
   gains the failure line exactly as `suggestion_error`/`sequence_error`/`heading_error` do.
5. **Verify (scratch script, deleted after):**
   - Run migration `0065` up on a scratch SQLite DB; `PRAGMA table_info(dossiers)` shows
     `feature_brief_json`, nullable; pre-existing rows are `NULL`.
   - `set_dossier_feature_brief` → `get_dossier_feature_brief` round-trips the five-section
     shape; `append_dossier_feature_brief` bumps `version` 1→2 and stamps the entry; an append
     against a `NULL` brief returns `None` without writing.
   - Simulate a reply with a valid persona set and a malformed `brief`: the persona set is
     stored, `brief_error` is set, the column stays `NULL`, and the `open-dossier` run report
     carries the failure line.

## Evaluation Criteria

- [ ] `ls agent_monitoring/migrations/versions/ | grep 0065` → exactly one new revision; no
      other revision added this session.
- [ ] `uv run pytest` → **691 passed** (or 691 + N only if tests were explicitly asked for —
      they were not), exit 0.
- [ ] The scratch script's four checks (round-trip, version bump, NULL-append refusal,
      independent half failure) all print their expected values.
- [ ] `grep -n "get_dossier_feature_brief\|set_dossier_feature_brief\|append_dossier_feature_brief"
      agent_monitoring/db.py` shows the re-export **twice** (once per backend import list);
      both `db_sqlite.py` and `db_postgres.py` define all three.
- [ ] `grep -n "brief_error" agent_core/cli/dossier.py` shows the fail-open storage and the
      report-footer line; `grep -n "feature_brief" agent_monitoring/packet_types.py` shows
      **no matches** (Review Note 1).

## Close the loop

Append one dated entry to `docs/status/phase-b-implementation-log.md` (the spec lane's diary —
name this stream `agent-context` in it): date, spec, task, Steps done by number, every criterion
met or named-not-verified with why, pytest before/after, files touched, and exactly where
`tasks/02` starts. Do not write the stream ledger (one diary entry, ADR 0066), do not write a
`direction-wedge.md` line (no direction change in a build task).
