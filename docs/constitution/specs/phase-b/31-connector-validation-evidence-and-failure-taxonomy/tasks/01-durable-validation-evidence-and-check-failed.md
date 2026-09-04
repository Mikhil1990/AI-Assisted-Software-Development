# R13 · tasks/01 — Durable validation evidence and the `check_failed` status

## ⚠️ Before you start

- Read [ADR 0081](../../../../../decisions/0081-connector-validation-evidence-is-durable-and-failures-are-classified.md)
  §1, §2, §4 and §6 in full, and this spec's [§Review Notes](../spec-plan.md#review-notes) 1, 2, 4, 6, 10.
- **This is a schema change on both backends.** `org_cloud_grants` was created by migration `0031`
  with a `CheckConstraint` over the status values; adding `check_failed` is a constraint change, not
  a string change. The latest revision is `0032_azure_grant_scope_bindings`; yours is `0033`.
- **Postgres cannot currently reach `0032` from scratch** — a fresh `alembic upgrade head` fails at
  `0016_run_cost_and_prompt_telemetry` because `alembic_version.version_num` is `VARCHAR(32)` and
  four revision ids are 33–34 characters. That defect predates this unit. Production runs SQLite and
  is unaffected. **Do not fix it here** — write your migration correctly for both backends, verify on
  SQLite, and record the Postgres gap as unverified.
- **Keep the revision id ≤ 32 characters** so you do not deepen that problem.
- Record the baseline first: `uv sync --extra dev --extra monitoring && uv run pytest`. The spec
  records `512 passed` (2026-09-03). If yours differs, say so before starting.
- **No classification logic in this task.** `tasks/02` owns the taxonomy. This task stores whatever
  the validators return today and adds the storage the classes will later occupy.
- **No panel redesign.** `CloudGrantCard` renders stored evidence in its existing shape. R14 owns
  layout.
- K7 applies: ask before adding tests. This task changes a persistence contract, so tests are very
  likely warranted — ask up front rather than mid-task.

## Steps

1. **Migration `0033`.** Additive columns on `org_cloud_grants` for the stored outcome: the checks
   array, the warnings array, `write_capable_roles`, the top-level failure class (nullable until
   `tasks/02` populates it), the provider's raw text, and the actor who ran the validation. Arrays
   serialize as JSON text, matching how the repo already stores structured blobs. Rewrite the status
   `CheckConstraint` to admit `check_failed`. Verify `upgrade` and `downgrade` both run on SQLite.

2. **Store functions, both backends.** Widen `set_org_cloud_grant_validation` in
   `agent_monitoring/db.py` and `agent_monitoring/db_postgres.py` to accept and write the full
   outcome under one call with one signature. `get_org_cloud_grant` and `list_org_cloud_grants`
   return the stored evidence, deserialized. A grant with no stored evidence returns empty
   structures, never `None` masquerading as an empty check list.

3. **`check_failed` at the boundary.** In `POST …/cloud-grants/{cloud}/validate`, separate the two
   failure sources: an exception raised inside our own process (missing optional SDK, unreachable
   endpoint we own, serialization failure, anything unhandled) persists `check_failed`; anything the
   customer's cloud answered continues to persist `invalid` or `pending`. **The discriminator must be
   structural** — where the exception was raised — not a string match on its message.

4. **Preserve prior evidence across a `check_failed`.** A `check_failed` write updates status,
   platform-error text and timestamp, and leaves the previously stored checks/warnings intact with
   their own earlier `last_validated_at`. Both timestamps are readable from the row.

5. **Read route.** `GET …/cloud-grants` and the single-grant read return the stored evidence. Nothing
   is withheld — every field is a reference, an identifier or lifecycle state (playbook §3).

6. **Render from storage.** `CloudGrantCard` in
   [`Settings.tsx`](../../../../../../agent_monitoring/frontend/src/pages/Settings.tsx) reads
   checks/warnings/`write_capable_roles` from the grant row rather than from the validate response's
   transient body. Three-state `checked` rendering (pass / fail / *not verifiable from here*) is
   driven by the stored `checked` flag. The over-privilege warning renders **beside the badge**, not
   inside a collapsible section, and it must render for AWS and GCP (prose warnings) as well as Azure
   (`write_capable_roles`) — see Review Note 2.

7. **`check_failed` copy.** A `check_failed` grant reads as our problem, offers a retry, and does not
   route the customer back to their console.

8. Reconcile every doc section the `docs_sync` hook names, plus
   [`map/04-data-contracts.md`](../../../../product/map/04-data-contracts.md) (the `CloudGrant` shape)
   and [`map/05-surface-map.md`](../../../../product/map/05-surface-map.md) §6.1.

## Evaluation Criteria

1. `uv run alembic upgrade head` then `downgrade -1` both exit 0 on SQLite; `alembic heads` shows one
   head; the revision id is ≤ 32 characters.
2. `sqlite3 <db> ".schema org_cloud_grants"` shows the new columns and a status constraint listing
   exactly `pending`, `active`, `invalid`, `check_failed`, `revoked`.
3. A validate against a stub returning two checks, one warning and one `write_capable_roles` entry,
   followed by a **fresh** `GET …/cloud-grants`, returns all three — byte-equal to the validate
   response's corresponding fields.
4. `grep -n "write_capable_roles" agent_monitoring/db.py agent_monitoring/db_postgres.py` returns a
   hit in each — the field is written by both backends, not only the one production uses.
5. An injected exception raised **inside our process** during validate persists `status="check_failed"`
   and leaves the grant's prior `checks` non-empty. Show the row before and after.
6. An injected provider `403` persists `status="invalid"` (or `pending`), **never** `check_failed`.
   These two criteria are the pair; demonstrate both in the same run.
7. `uv run pytest` — report the count before and after. No test count regression.
8. `cd agent_monitoring/frontend && npx tsc -b && npm run build` exits 0.
9. `grep -rn "checks\|warnings" agent_monitoring/frontend/src/pages/Settings.tsx` shows the card
   reading them from the grant object, and no remaining component-state copy of a validate response
   used for rendering.
10. `grep -rniE "schedule|cron|interval|apscheduler|every_" agent_core/cloud_credentials.py agent_monitoring/api.py | grep -i "grant\|validat"` returns **nothing**. Review Note 6.
11. The implementation-log entry records which criteria were verified on SQLite only, and states the
    Postgres path as unverified with the `0016` reason.

## Out of scope for this task

The taxonomy and any classification (`tasks/02`), the AWS names and signed URL (`tasks/03`), the
panel redesign (R14), the LLM pass (R15), a validation history table, writing `revoked`.
