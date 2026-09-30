# Task 01 — the marks table and its store functions

**Spec:** [phase-b/85](../spec-plan.md) · ADR 0236 §2–§3 · VD5 · session A · **migration `0069_section_claim_checks`**

## ⚠️ Before you start

- This is session A's one migration. `tasks/02` adds none.
- Confirm `0068_repo_docs` is still the head migration (`ls agent_monitoring/migrations/versions/`).
  If a later one exists, stop and renumber this migration in the spec before writing it.
- The marks live in their own table, keyed by section version (owner #32). The sign-off gate's
  `patch_data` and the `wiki_pages` cache are not used; ADR 0236 § Rejected says why.
- `baseline_sections`, `approvals` and `staleness.py` are not touched in this task.
- No test in this task (the one approved test is in `tasks/03`). No commit or push (K8). No model call.

## Steps

1. **Migration.** `agent_monitoring/migrations/versions/0069_section_claim_checks.py`,
   `revision = "0069_section_claim_checks"`, `down_revision = "0068_repo_docs"`. Create
   `section_claim_checks` with exactly VD5's columns, the unique key
   `(baseline_section_id, section_version, docs_fingerprint)` and the index
   `(tenant_id, baseline_section_id)`. `downgrade()` drops the index and the table.
2. **Store functions, all three files together (A7).** Add these to `db_sqlite.py` and `db_postgres.py`
   and re-export them from `db.py`, with VD5's signatures:
   - `insert_section_claim_check` — takes a dict with every column but `id`; generates `id`; returns
     the row;
   - `get_latest_section_claim_check` — newest `checked_at` for `(section, version)`, any fingerprint,
     or `None`;
   - `get_section_claim_check` — exact `(section, version, fingerprint)` or `None`;
   - `set_section_claim_actions` — replaces `claims_json` of one row.

   Every statement filters on `tenant_id = org_id`. `claims_json` and `limits_json` are stored as JSON
   text and returned as text; callers parse.
3. **Docstrings** cite ADR 0234, ADR 0236 and this spec's VD5.

## Evaluation Criteria

1. `ls agent_monitoring/migrations/versions | grep -c 0069_section_claim_checks` prints `1`.
   `db_sqlite.init_db` on a fresh SQLite file creates the table; a Python one-liner over
   `sqlite_master` prints its `CREATE TABLE` and the unique index. The Postgres path is not run: say
   "not verified (owner's harness, VD21 of phase-b/84)" in the log.
2. This grep prints `4` for each file:
   `grep -c "def insert_section_claim_check\|def get_latest_section_claim_check\|def get_section_claim_check\|def set_section_claim_actions" agent_monitoring/db_sqlite.py agent_monitoring/db_postgres.py`.
   `grep -c "section_claim_check\|set_section_claim_actions" agent_monitoring/db.py` is ≥ 4.
3. A scratch script against a temp SQLite DB (not committed) runs four checks. Paste its output.
   - It inserts two rows for one section, version 3, fingerprints `a` then `b`.
   - `get_latest_section_claim_check(…, 3)` returns fingerprint `b`.
   - `get_section_claim_check(…, 3, "a")` returns `a`.
   - The same calls under another `org_id` return `None`.
   - A third insert with `(section, 3, "a")` raises an integrity error.
4. `git diff --stat agent_monitoring/staleness.py agent_core/agents/product_import.py agent_core/baseline_ops.py agent_core/cli/audit.py` prints nothing.

## Close the loop

Append one dated entry to `docs/status/phase-b-implementation-log.md` (stream `agent-context`) per
CLAUDE.md §2.3.1. `map/04-data-contracts.md` gains the table in `tasks/05`, not here. Start `tasks/02`
in the same session only after all four criteria are verified.
