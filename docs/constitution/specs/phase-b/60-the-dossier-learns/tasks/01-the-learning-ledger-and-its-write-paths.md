# tasks/01 — the learning ledger and its write paths

**Stream `agent-context`. One migration (`0063`) — the spec's only migration. Three store files +
one migration + two API files: `agent_monitoring/migrations/versions/0063_dossier_learnings.py`,
`db.py`, `db_sqlite.py`, `db_postgres.py`, `api/_helpers.py`, `api/_app.py`.** No new module, no
prompt, no SPA change (that is tasks/02), no packet change (that is tasks/03).

## ⚠️ Before you start

- Read [ADR 0189](../../../../../decisions/0189-the-dossier-learns-one-append-only-dossier-learnings-ledger-feeds-the-later-cards-planning-reruns-and-the-build.md)
  in full, and the spec's §Verified Decisions and §Review Notes. **Closed, not choices:** the
  ledger is a table (VD1), `origin_id` is a structured reference never prose (VD2), promotion is a
  human verb whose 409 is `dossier closed` only (VD8, Review Note 2), a learning write never fails
  a resolution (VD7), and exactly four events write it — no fifth `planning_answer` event.
- Read the migration pattern: any recent paired migration (e.g. `0062_dossier_title.py`) — note
  the **both-backends** structure and how the postgres DDL mirrors the sqlite DDL.
- Read the store-function pattern in `db_sqlite.py` / `db_postgres.py` (the `recommendations`
  pair, `create_recommendation` / `list_recommendations`, is the closest precedent) and how
  `db.py` re-exports the pair (guardrail A7; never import `db_sqlite`/`db_postgres` outside
  `db.py`, N5).
- Read `api_send_back_dossier_section` (`_app.py:5120`) — the ledger write sits beside the
  existing `section_sent_back` meta write, from the same strings; the section stays
  `pending_review` (Review Note 1).
- Read the shared resolve dispatch in `_helpers.py` (`LEGAL_DECISIONS` at `:5114`, the
  conditions_json write at `:5305`, and the `_approve_dossier_gate` / reject/kill/recycle family
  around it) to find the **one** choke point every dossier-bound gate resolution passes through —
  the ledger writes live there, not in each route.
- Read `_require_assigned_or_substitute` and how persona-checked routes resolve the owning persona
  (ADR 0151 §2's shape) — the promotion route reuses it on the *attached gate's* owning persona.
- Record the test baseline first (`uv sync --extra dev --extra monitoring && uv run pytest`).
  Do not add tests (K7) — verify with a scratch script + temp DB (see Evaluation Criteria).

## Steps

1. **The migration.** `0063_dossier_learnings.py`, both backends, creating
   `dossier_learnings` exactly as ADR 0189 §1's table: `id` PK · `dossier_id` · `tenant_id` ·
   `origin_kind` · `origin_type` · `origin_id` · `event` · `text` · `author_persona` ·
   `author_user_id` · `created_at` · `visibility` (default `'org'`). Index on
   `(tenant_id, dossier_id)` — read path 3a/3d is one query per dossier read. No UPDATE/DELETE
   helper is written for this table, ever (append-only by construction).
2. **The store pair.** `create_dossier_learning(conn, org_id, dossier_id, *, origin_kind,
   origin_type, origin_id, event, text, author_persona, author_user_id, visibility="org")` and
   `list_dossier_learnings(conn, org_id, dossier_id)` (newest first), added to `db_sqlite.py`,
   `db_postgres.py` **and** re-exported from `db.py` in the same step.
3. **The `sent_back` write.** In `api_send_back_dossier_section`, beside the existing meta write:
   one `create_dossier_learning` call — `origin_kind="section"`, `origin_type=<section>`,
   `origin_id=<dossier_id>` (the send-back's record *is* the dossier claim; reference the
   dossier), `event="sent_back"`, `text=<reason>`, author from the identity. Same transaction
   semantics as the meta write; a ledger failure is logged, never a 500 on the send-back itself
   (VD7).
4. **The `rejected` and `approved_with_conditions` writes.** In the one dispatch choke point every
   dossier-bound gate resolution passes: on `reject`/`kill` with a reason → `event="rejected"`,
   `text=<reason>`; on `approve_with_conditions` with stored conditions →
   `event="approved_with_conditions"`, `text` = the conditions rendered to the same string the
   approval's own payload carries, with the structured conditions remaining in `conditions_json`
   where they are today (the ledger's `text` is the human-readable carry; the approval row stays
   the source of record). `origin_kind="gate"`, `origin_type=<gate type>`, `origin_id=<approval
   id>`, `author_persona` from the gate's owning persona, `author_user_id` = `resolved_by`. Writes
   only for **dossier-bound** gates (`dossier_id` present) — a `pr_review` or `code_correction_*`
   gate writes nothing.
5. **The promotion route.** `POST
   /api/dossiers/{dossier_id}/recommendations/{recommendation_id}/promote`, CSRF-protected:
   membership + the ADR 0151 §2 check on the *owning persona of the gate the recommendation is
   attached to* (or org-admin substitute) — `403` otherwise; `404` unknown recommendation or
   dossier; `409` when the dossier is **closed** (VD8 — nothing else 409s); a bearer/PAT caller is
   refused `403` like every deciding route (ADR 0151 §4). On success: one `create_dossier_learning`
   — `origin_kind="recommendation"`, `origin_type` = the attached approval's gate type,
   `origin_id=<recommendation id>`, `event="recommendation_promoted"`, `text` = the
   recommendation's `body` **verbatim**, `author_persona`/`author_user_id` = the *promoter*'s.
   **The recommendations row is never read-modified, moved or deleted** (Review Note 3). Idempotency:
   a second promotion of the same recommendation writes a second entry (append-only; the reader
   dedupes nothing — repeated promotion is visible, human, and rare).
6. **Nothing else.** No read route in this task (tasks/02 owns the `learnings` key), no packet
   field, no SPA, no planning flag, no digest change. `git diff --stat` shows the six named files
   only.

## Evaluation Criteria

Verify with a scratch script against a temp SQLite DB and real `TestClient` calls (real functions,
real rows, no mocks of the module under test); delete the scratch after. Record the pytest counts
before/after (identical — no tests added) and the migration's up/down output.

1. **Baseline unchanged.** `uv run pytest` before and after gives identical counts. Report both
   numbers and the migration `upgrade`/`downgrade` exit 0 on a scratch DB.
2. **Send-back learns.** Send a §12 section back with a reason → one `dossier_learnings` row:
   `event="sent_back"`, `origin_kind="section"`, `origin_type="12"`, the reason **verbatim** in
   `text`, the actor in `author_user_id` — and the section status is still `pending_review`, the
   meta write byte-identical to today's.
3. **Resolve learns.** Resolve a dossier-bound gate `reject` with a reason → one `rejected` row
   referencing the approval id; resolve another `approve_with_conditions` with conditions → one
   `approved_with_conditions` row; resolve a third plain `approve` → **no** row. A `pr_review`
   resolution (no dossier) writes nothing.
4. **Promotion is a verb.** As the owning persona: promote a recommendation → one
   `recommendation_promoted` row whose `text` is the body verbatim and whose `origin_id` is the
   recommendation id — and the `recommendations` row is unchanged (diff the row before/after and
   show it identical). As a non-owner member: `403`. On a closed dossier: `409`. With a
   bearer-token caller: `403`.
5. **Append-only.** The store pair exposes no update/delete; a second promotion produces a second
   row; `list_dossier_learnings` returns newest-first in both backends (run the scratch against
   the postgres store too, or state plainly why it could not be run in this session).
6. **A learning write never fails a resolution.** With the ledger write forced to raise (scratch
   monkey-patch), the send-back route and the resolve dispatch still return their normal
   successful responses, and the failure is logged — no 500 reaches the client.
7. **Diff scope.** `git diff --stat` shows the migration + `db.py` + `db_sqlite.py` +
   `db_postgres.py` + `_helpers.py` + `_app.py` only.
