# Task 01 — The experience entry: a terminal close, a `kill`, and every `recycle` write one row

**Spec:** [phase-d/27](../spec-plan.md) · unit **D18** · stream `agent-context`
**Governing ADR:** [0112](../../../../../decisions/0112-skills-are-compiled-from-completed-work-one-product-digest-one-product-wiki-per-agent-unsigned-skills.md) §2, §3
**Migration:** **one** — `0049_experience_entries`. This is one of the spec's two migrations, and
`tasks/02` carries the other. **They are never in the same session.**
**Session:** **A**, this task alone — the migration is why it is not grouped with `02`.

## ⚠️ Before you start

- Read [ADR 0112](../../../../../decisions/0112-skills-are-compiled-from-completed-work-one-product-digest-one-product-wiki-per-agent-unsigned-skills.md)
  §2 and §3 in full, and the spec's **Verified Decisions** VD1, VD2, VD5, VD6 and **Review Notes 1, 3, 5, 8**.
- Record the baseline: `uv sync --extra dev --extra monitoring && uv run pytest`. The spec expects
  **653 passed, 12 skipped**. If yours differs, say so before your first edit.
- Read, do not modify: `agent_monitoring/api/_helpers.py` `_approve_dossier_gate` (`:2477`),
  `resolve_approval_decision` and `LEGAL_DECISIONS` / `_DECISION_STATUS` / `_REASON_REQUIRED_DECISIONS`
  (`:3344–3370`), `_regenerate_recycled_packet` (`:3410`), and `db.close_dossier`
  (`agent_monitoring/db_sqlite.py:1694`, `db_postgres.py:2539`).
- Read [migration 0047](../../../../../../agent_monitoring/migrations/versions/0047_dossier_work_request.py)
  and [0048](../../../../../../agent_monitoring/migrations/versions/0048_run_provenance.py) for the
  additive-column house style, and `0044_packets_table.py` for the `create_table` + index house style.
- **Settled, do not re-open:** the verb set (D12 — no verb is added or changed); the taxonomy
  (`dossiers.work_kind`, VD4 — no second one); "one digest per product" (VD1 — no agent partition
  column); `hold` and abandoned runs are excluded (VD6).
- **Nothing reads these rows in this task.** `tasks/03` is the first reader. Do not add a route, a
  compile, or a skill change here.

## Steps

1. **Write `agent_monitoring/migrations/versions/0049_experience_entries.py`** (`down_revision =
   "0048_run_provenance"`), creating one table `experience_entries`:

   | Column | Type | Notes |
   |---|---|---|
   | `id` | Text, PK | |
   | `tenant_id` | Text, not null | `org_id ≡ tenant_id` (VD12). **The only scope column.** |
   | `dossier_id` | Text, not null | the completed execution |
   | `work_kind` | Text, not null | copied from `dossiers.work_kind` at write time — the ADR 0104 vocabulary, not a new one (VD4) |
   | `event` | Text, not null | exactly one of `closed｜killed｜recycled` |
   | `decision` | Text, nullable | the `approvals.decision` verb that produced it, when there was one |
   | `reason` | Text, nullable | the reviewer's mandatory reason for `killed`/`recycled` |
   | `conditions_json` | Text, nullable | JSON array, from `approvals.conditions` |
   | `payload_json` | Text, not null | JSON: the derived snapshot (Step 3 / Step 4) |
   | `sequence` | Integer, not null | monotonic per `(tenant_id, dossier_id)`, so recycles keep their order |
   | `occurred_at` | Text, not null | ISO-8601 UTC |

   Indexes: `(tenant_id, work_kind, occurred_at)` and `(tenant_id, dossier_id, sequence)`.
   `downgrade()` drops the table. **No column on any existing table, no backfill** — there is no
   historical experience and inventing one would be fabricated evidence
   ([0048](../../../../../../agent_monitoring/migrations/versions/0048_run_provenance.py)'s stated
   reasoning, reused).
   **No signature column anywhere** (VD10).

2. **Add store functions to both backends** (`agent_monitoring/db_sqlite.py`,
   `agent_monitoring/db_postgres.py`, exported through `agent_monitoring/db.py`):
   `write_experience_entry(...)`, `list_experience_entries(conn, org_id, *, work_kind=None,
   since_sequence=None, limit=None)`, and `next_experience_sequence(conn, org_id, dossier_id)`.
   Same signature shape and `org_id`-first convention as the neighbouring dossier functions.

3. **Write the `closed` and `killed` entries at the terminal boundary.** In
   `agent_monitoring/api/_helpers.py`, at the branch that already calls
   `db.close_dossier(conn, org_id, dossier["id"])` (`:2496`), write one `event='closed'` row whose
   `payload_json` is derived from rows that already exist — the dossier's `work_kind`, `request_text`,
   ratified sections and their signers, the resolved gate types and their verbs, this dossier's runs
   (`runs.dossier_id`), and the D8 drift classifications. Add the equivalent `event='killed'` write on
   the `kill` branch of `resolve_approval_decision` when the killed subject is a dossier.
   **Write nothing for `hold`** (Review Note 3 — key on the verb, not on "decision is not null"), and
   nothing for a run that never reached a terminal state (VD6).

4. **Write the `recycled` entry when the recycle fires — before regeneration.** In
   `resolve_approval_decision`'s recycle dispatch, write the `event='recycled'` row **before**
   `_regenerate_recycled_packet` is called, capturing the packet's pre-regeneration
   `type`/`version`/`producer`/`payload_json` digest, the approval type, the reviewer's reason, and the
   current `sequence`. Ordering is load-bearing: regeneration destroys the state the reviewer refused
   (Review Note 1).

5. **Make every write best-effort.** Wrap each in the narrow try/except the close path already uses for
   the D8 benchmark bookkeeping, log at `warning`, and continue. **A failure to record experience may
   never fail a close, a kill, or a recycle** (Review Note 5).

6. **Reconcile the docs the `docs_sync` hook names**, and add the `map/04-data-contracts.md` row for
   `experience_entries`. **No new tests unless asked** (K7); run the existing suite.

## Evaluation Criteria

1. `uv run alembic upgrade head` succeeds from the pre-`0049` baseline on SQLite, and `alembic
   downgrade -1` then `upgrade head` round-trips. Paste both exit codes.
2. `sqlite3 <db> ".schema experience_entries"` shows **exactly** the eleven columns in Step 1 and both
   indexes — **no agent column** (VD1), **no signature column** (VD10).
3. `grep -n "experience_entries" agent_monitoring/migrations/versions/*.py | wc -l` returns rows from
   `0049` only — no other migration touches it.
4. `grep -rn "work_kind" agent_monitoring/db_sqlite.py` shows the value is **copied from `dossiers`**,
   and `grep -rn "feature\|incident\|tech_debt" agent_monitoring/db_sqlite.py | grep -i "experience"`
   returns **nothing** — no vocabulary is re-declared (VD4).
5. In `agent_monitoring/api/_helpers.py`, the line number of the `event='recycled'` write is **less
   than** the line number of the `_regenerate_recycled_packet` call in the same branch. State both
   numbers (Review Note 1).
6. `grep -n "hold" agent_monitoring/api/_helpers.py` shows no `hold` path reaching
   `write_experience_entry` (VD6).
7. Every `write_experience_entry` call site is inside a `try`/`except` that logs and continues —
   assert by reading each call site and quoting it. Zero call sites may propagate (Review Note 5).
8. Nothing reads `experience_entries`: `grep -rn "list_experience_entries" --include=*.py . | grep -v
   db_ | wc -l` returns **0**.
9. `uv sync --extra dev --extra monitoring && uv run pytest` — report the real count against the
   baseline. Expected unchanged (no new tests, K7).
