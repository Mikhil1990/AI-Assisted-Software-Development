# Task 02 — The work request and its kind

**Spec:** [The work request and its kind](../spec-plan.md) · unit **D15** · session **B1** (with `01`)
**Migration:** **one — `0047`. This is the only migration in the whole spec.**

## ⚠️ Before you start

- **`tasks/01`'s Evaluation Criteria must be met and verified before you begin.** A session that
  reaches this migration with the roster unverified has already failed (CLAUDE.md §2).
- Read [ADR 0104](../../../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
  §1, §2, §6, plus the spec's **VD3, VD4, VD9, VD11** and **Review Notes 1, 2, 4, 6, 8**.
- **Settle first — what this task does NOT do.** It creates the request *object* and the surface that
  raises it. It does **not** feed the kind to the LLM pass and does **not** touch the level-1 gate;
  both are `tasks/03`. Do not "wire it up while I'm here" — `03` has its own criteria, and the prompt
  change is the riskiest edit in the spec.
- **The vocabulary is closed and stated here, once** (VD4):
  `feature · enhancement · bug · incident · security · tech_debt · hotfix · compliance · other`.
- **`other` is a first-class value, not a validation failure** (Review Note 4). It stores, it renders,
  it seeds nothing extra. No 422, no nudge, no silent coercion to `feature`.
- **Nothing computes the kind** (VD4). No inference from the write-up, no mapping from an ADO ticket's
  own type field (Review Note 2). A request created by an ingress carries **no** kind until a human
  sets one at level-1, which is `tasks/03`.
- Existing migrations end at `0046_feature_scores.py`. Read the two most recent for this repo's Alembic
  conventions (`agent_monitoring/migrations/versions/`), and handle **both** the SQLite and Postgres
  backends (`agent_monitoring/db_sqlite.py`, `db_postgres.py`).

## Steps

1. **Migration `0047`** — three columns on `dossiers`:
   - `work_kind TEXT` — one of the nine values, or `NULL` for a request that has none yet
   - `request_text TEXT` — the requester's free-text write-up
   - `requested_by TEXT` — the user id of whoever raised it

   **Nullable, all three.** Every existing dossier row predates this task and must keep working. There
   is **no backfill**: an old dossier has no write-up and never will, and inventing one would be a
   fabricated record.
2. **The vocabulary constant.** `WORK_KINDS` in `agent_monitoring/api/_helpers.py`, frozen-dispatch
   style — a lookup that raises `ValueError` naming the nine legal values, matching
   `packet_types.get_packet_type_spec`'s shape. **No dict mapping a kind to personas, gates or stages**
   (VD3, Review Note 1). This constant is a vocabulary and nothing else.
3. **Store and read.** `db.create_dossier` gains the three values in both backends; `get_dossier`
   returns them; `GET /api/dossiers/{id}` exposes them.
4. **`POST /api/orgs/{org_id}/repos/{repo_id}/dossiers`** — `DossierOpenRequest` gains a **required**
   `request_text` and a **required** `work_kind`; `pr_url` becomes **optional** (VD11). `requested_by`
   comes from the acting `Identity`, never from the body.
   - Membership, **not** admin: `_require_org_membership` is what this route already calls and is
     correct. Any persona raises a request (ADR 0104 §1). Do not add an admin check.
   - An unknown `work_kind` is a 422 whose detail names the nine legal values.
5. **A PR-less request lands in the existing partial state** (Review Note 6). `cmd_open_dossier`
   already handles a dossier with no PR — sections 11 and 10 go to `waiting_for_pr`. Confirm that path
   is reached when `pr_url` is absent and that nothing goes to `error`. **Read it; do not rewrite it.**
6. **An intake surface that is not repo settings.** The only caller today is a button in
   `agent_monitoring/frontend/src/pages/Settings/ReposSection.tsx`, which is not where anyone goes to
   report a bug. Add a **Raise a request** entry point in the workspace shell
   ([ADR 0018](../../../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)'s
   four-location nav — put it where the shell already puts creation actions; **do not invent a fifth
   location**) opening a form with exactly: a textarea, a kind dropdown, an optional PR URL, and an
   optional repo selector.
   - **A dropdown and a textarea** (Review Note 8). No stage picker, no persona orderer, no step
     editor. If you find yourself drawing one, re-read VD1.
   - Leave the Settings button working. Removing a working surface is not in scope.
7. **Reconcile the doc sections the `docs_sync` hook names** — at minimum
   `docs/constitution/product/map/04-data-contracts.md` (a schema change),
   `map/05-surface-map.md` (a changed route contract) and `docs/status/backend-ui.md`.

## Evaluation Criteria

1. **The migration applies and reverses on a real database.** Against a scratch SQLite file:
   `alembic upgrade head`, `alembic downgrade -1`, `alembic upgrade head` — each exiting 0. Paste the
   three commands and their output.
2. **The three columns exist and are nullable.**
   `sqlite3 <db> "PRAGMA table_info(dossiers)"` shows `work_kind`, `request_text`, `requested_by`, each
   with `notnull=0`. Paste it.
3. **An existing row survives.** Take a dossier row created before the migration, upgrade, and
   `GET /api/dossiers/{id}` returns **200** with the three fields `null`. Paste the response body.
4. **The route requires the two new fields and no longer requires a PR.** Three real calls, bodies and
   status codes pasted: `{request_text, work_kind}` with **no** `pr_url` ⇒ **201**; a body missing
   `work_kind` ⇒ **422**; `work_kind: "banana"` ⇒ **422** whose detail names all nine legal values.
5. **`other` works end to end.** `{request_text, work_kind: "other"}` ⇒ 201, and
   `GET /api/dossiers/{id}` returns `"work_kind": "other"`. Not a 422, not coerced.
6. **A PR-less request reaches `waiting_for_pr`, not `error`.** Open one and show its `sections_json`:
   sections `11` and `10` read `waiting_for_pr`, and **no** section reads `error`.
7. **No kind→persona mapping exists anywhere.**
   `grep -rn "hotfix\|tech_debt\|compliance" --include=*.py agent_core/ agent_monitoring/` returns only
   the vocabulary constant, its validation, and comments — **no dict literal keyed on a work kind**.
   Paste the output.
8. **Nothing computes a kind.** `grep -rn "work_kind" --include=*.py agent_core/` shows the ingress
   paths (`cmd_plan --from-ticket`, the webhook handlers) setting it nowhere. Paste the output.
9. **The intake form exists and is reachable outside Settings.** `npm run build` in
   `agent_monitoring/frontend` exits 0. Paste the new route/component path plus a screenshot or the
   rendered element list showing textarea + dropdown + optional PR field — and nothing resembling a
   stage or step editor.
10. **Test suite.** `uv run pytest` — report the real count against `tasks/01`'s closing count. No new
    tests (K7); fix any assertion that legitimately breaks on the changed route signature and say so in
    the log.
