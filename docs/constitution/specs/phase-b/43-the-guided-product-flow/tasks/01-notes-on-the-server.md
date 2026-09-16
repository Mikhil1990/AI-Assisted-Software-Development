# U5 · tasks/01 — Notes on the server, send-back withdraws them, and the product can be renamed

**Session A.** Stream `frontend-ux`. **Backend only — no SPA file is edited. No migration. Nothing under
`agent_core/` is edited.** Two store functions in both backends, two routes, a few lines in the
existing send-back branch, the `db.py` dispatch for the two functions — plus one rename store function per
backend and one admin-only rename route (ADR 0146).

## ⚠️ Before you start

- Read [ADR 0145](../../../../../decisions/0145-product-is-one-five-step-guided-flow-a-derived-section-is-changed-by-a-note-the-model-reads.md)
  §2 and §3 in full, and the spec's evidence table, VD5, VD7, VD8, VD10, VD14 and Review Notes 1–4, 8 and 10. Read [ADR 0146](../../../../../decisions/0146-the-product-name-is-its-own-fact-seeded-from-the-org-name-once-renamed-by-an-admin.md) in full.
- **Closed, not choices:** a note **is** a `product_questions` row (VD5) — no `product_notes` table, no
  migration, no new column. It is created **already answered** in one insert, never created `open`
  and answered in a second call (Review Note 1). Notes are allowed on `01`, `03`, `12` only. Any org
  member may write or withdraw one. Send-back withdraws on the **server**, inside the existing
  `section_ratification` reject branch — not in the SPA.
- **`agent_core/` is out of scope.** The note reaches drafting through the existing `clarifications`
  path (`product_import.py::_load_product_inputs`, `answered` + no `fact_key`). If anything seems to
  need a drafting change, stop and say so.
- Read before editing: `agent_monitoring/db_sqlite.py` `create_product_questions` / `resolve_product_question`
  (~3010–3100) and their Postgres twins (`db_postgres.py` ~2200–2270); `agent_monitoring/db.py`'s two
  dispatch lists (~146/185 and ~367/406); `_app.py` `api_list_product_questions` /
  `api_answer_product_question` (~2880–2924, copy their tenant and CSRF dependencies exactly);
  `_helpers.py` reject path (~3931–3948) and `_approve_section_ratification` (~3148, for how
  `patch_data` carries `baseline_section_id`). Check the migration head is still `0056` — do not add one.
- Do **not** run `pytest` or `vitest` — the user runs tests later. Mark test counts **owed by the user**.

## Steps

1. **Store, SQLite.** `create_product_note(conn, org_id, product_id, *, arc42_section, text, answered_by)`
   inserts one row exactly as VD5 lists (`moment='note'`, `question='Note on section NN — <label>'`,
   `evidence='arc42_section:NN'`, `options_json='[]'`, `source_repo_ids_json='[]'`, `fact_key` NULL,
   `status='answered'`, `answer_text`, `answered_by`, `answered_at`=now, `prompt_version='note-v1'`),
   returns the row. The section label comes from one server-side map for `01｜03｜12` (reuse an existing
   arc42 label map in `agent_monitoring/` if one exists; otherwise a three-entry dict beside the function).
   `withdraw_product_notes(conn, org_id, product_id, *, note_id=None, arc42_section=None, withdrawn_by)`
   moves rows with `moment='note' AND status='answered'` (and the given id or `evidence='arc42_section:NN'`)
   to `dismissed`, stamping `answered_by`/`answered_at`; returns the moved rows. Raise `ValueError` unless
   exactly one of `note_id` / `arc42_section` is given.
2. **Store, Postgres.** The same two functions, same behaviour, in `db_postgres.py` (Review Note 3).
3. **Dispatch.** Add both names to both lists in `agent_monitoring/db.py`.
4. **Routes** in `_app.py`, beside the questions routes, same dependencies (`require_org_csrf_header`,
   `_require_product`):
   - `POST /api/products/{product_id}/notes` body `{arc42_section: str, text: str}` → `201` the row.
     `422` when `arc42_section ∉ {01,03,12}` or `text.strip()` is empty or longer than 2000 characters.
   - `POST /api/products/{product_id}/notes/{note_id}/withdraw` → `200` the row; `404` when no active
     note with that id exists for this product in the caller's org (Review Note 8).
5. **Send-back withdraws.** In the reject path's `section_ratification` branch, **after**
   `_require_section_ratification_approver` and `db.resolve_approval` (Review Note 4): read
   `baseline_section_id` from `patch_data`, load the section, and call
   `db.withdraw_product_notes(conn, org_id, section["product_id"], arc42_section=section["arc42_section"], withdrawn_by=resolved_by)`
   when the section has a `product_id`. No active notes = no-op. No job is enqueued.
   `profile_ratification` and every other type are untouched.
6. **Product rename (VD14).** `rename_product_profile(conn, org_id, product_profile_id, name)` in both
   backends + `db.py` dispatch; `PATCH /api/products/{product_id}` body `{name}` mirroring
   `PATCH /api/orgs/{org_id}` (`_app.py:384`): trim, empty → `422`, `_require_org_admin` → member `403`,
   another org's product → `404`. Updates `product_profiles.name` only (Review Note 10).
7. **Map.** `map/05-surface-map.md`: the three new routes, and the reject route's new side effect.
   `map/04-data-contracts.md`: the note row shape on `product_questions` (VD5).

## Evaluation Criteria

Verify against a scratch SQLite DB (`AGENT_MONITORING_DB_PATH`) and a running `agent-cli serve` or a
`TestClient` in a scratch script that is **deleted afterwards** (K7). Paste real output for each.

| # | Criterion | Signal |
|---|---|---|
| 1 | No migration, no drafting change | `git diff --stat` lists no file under `agent_monitoring/migrations/` or `agent_core/`. Paste it. |
| 2 | A note is born answered | `POST …/notes {"arc42_section":"01","text":"We've pivoted to B2B"}` → `201`; the row shows `moment:"note"`, `status:"answered"`, `fact_key:null`, `evidence:"arc42_section:01"`. Paste the body. |
| 3 | It never enters the queue | `GET …/questions?status=open` does **not** contain the note id. Paste the ids. |
| 4 | It reaches drafting unchanged | In a Python shell against the scratch DB, `product_import._load_product_inputs(conn, org_id, product_id)["clarifications"]` contains `{"question": "Note on section 01 — …", "answer": "We've pivoted to B2B"}`. Paste it. |
| 5 | Bad input refused | `arc42_section:"05"` → `422`; `text:"   "` → `422`; 2001 characters → `422`. Paste the three status codes. |
| 6 | Withdraw works and is scoped | Withdraw the note → `200`, `status:"dismissed"`; criterion 4's call no longer contains it; a second withdraw → `404`; withdrawing it with another org's cookie → `404`. |
| 7 | Withdraw never touches real questions | Seed an answered non-note question with no `fact_key`; `withdraw_product_notes(…, arc42_section="01")` leaves it `answered`. Paste before/after status (Review Note 2). |
| 8 | Send-back withdraws the section's notes only | Two notes on `01`, one on `03`; open a `section_ratification` on §01; reject it with a reason → both `01` notes `dismissed`, the `03` note still `answered`. Paste the three statuses. |
| 9 | A refused send-back withdraws nothing | Reject the same kind of gate as a user the approver check refuses (e.g. an `sre_ops`-gated case, or simulate) → error status, notes still `answered`. If no refusable case can be constructed locally, say so plainly. |
| 10 | Both backends | `grep -n "def create_product_note\|def withdraw_product_notes" agent_monitoring/db_sqlite.py agent_monitoring/db_postgres.py` shows four definitions; the same grep for `def rename_product_profile` shows two. Postgres run-time behaviour is **not verified** unless a Postgres is available — say which. |
| 11 | Rename works, admin-only | Admin `PATCH /api/products/{id} {"name":"  VyomGrid  "}` → `200`, `name:"VyomGrid"`; `{"name":"   "}` → `422`; member → `403`; another org → `404`. Paste the four status codes. |
| 12 | Org name untouched | the org's entry in `GET /api/orgs` has the same name before and after the rename; `GET /api/orgs/{org_id}/products/{product_id}/profile` shows the new name. Paste both. |
| 13 | Static checks | `uv run python -c "import agent_monitoring.api._app"` exit 0. `pytest` **owed by the user**. |

## Close the loop

One dated entry in `docs/status/phase-b-implementation-log.md` naming stream `frontend-ux`, the Steps done,
each criterion's signal, test counts owed by the user (carry `1 failed, 668 passed, 12 skipped`), files
touched, the `map/04` / `map/05` rows edited, and that session B starts next. Every section the
`docs_sync` hook names. `uv run python scripts/spec_status_rollup.py --check` exit 0. Leave the spec
Status line at `decisions-closed`. Do not start tasks/02. K7, K8, N18.
