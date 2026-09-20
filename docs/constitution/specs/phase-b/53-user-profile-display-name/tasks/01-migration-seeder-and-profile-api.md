# Task 01: Migration 0061, the seeder, and the profile API

**Spec:** [User profile — display name](../spec-plan.md) — Implementation Plan steps 1–3
**Depends on:** Nothing. Every decision this task needs is closed in
[ADR 0181](../../../../../decisions/0181-the-profile-is-per-user-first-last-and-job-title-derive-the-display-name-and-email-stays-the-stored-record.md)
— D1–D5 in the spec plan's §Decisions Required. There are **no forks** in this task.

## ⚠️ Before you start — address these first

**1. This task owns the one migration this spec is allowed.** Do not add a second revision, and do
not touch any other table. Revision **0061**, `down_revision = "0060_incident_and_signal_records"`,
backend-neutral ops branching on dialect **inside the revision** where needed
([ADR 0019](../../../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md)).

**2. Record the baseline before touching anything.** `uv sync --extra dev --extra monitoring && uv
 run pytest` → **691 passed** as of 2026-09-20. If yours differs, say so before starting rather
 than absorbing it.

**3. Do not add tests unless asked** (K7). Run the existing suite; the seeder behavior gets a
 throwaway-DB walkthrough (step 4), like phase-b/52's legacy-row check.

**4. Two traps specific to this task:**

- **`display_name` is written in the auth callback** (`_app.py:286`, inside
  `_auth_callback_impl`). Dropping the column without moving the seeder breaks *sign-in*, and the
  break only fires on a **first** sign-in (new user), not an existing session — step 3 must land
  with step 2 in the same pass.
- **`db.py` re-exports accessors by name per backend** (`db_sqlite.py` / `db_postgres.py`). A new
  profile accessor added to one backend but not its re-export list fails at import time for one
  backend only.

---

## Steps

1. **Migration 0061.** On `users`: `op.add_column` nullable `Text` for `first_name`, `last_name`,
   `job_title`; drop `display_name` (SQLite needs a batch/table-rebuild path; Postgres
   `DROP COLUMN`). `downgrade()` recreates `display_name` as nullable and drops the three.
   Update the `0002_identity_tables.py` docstring reference only if it names `display_name` as
   current — history stays, current-shape comments get one line pointing at 0061.

2. **Sign-in seeder moves to the new columns.** In `_auth_callback_impl` (`_app.py:286` region):
   on account creation, seed `first_name` / `last_name` from userinfo's `given_name` / `family_name`
   **only** (the `name` claim is no longer consumed); on account **adoption** (email-verified link,
   same function) and on returning sign-in, seed nothing. Seed only-when-null semantics: the
   seeder never overwrites a stored value — first sign-in is the only time all three columns are
   guaranteed null on the create path, so the create call carries the claims and nothing else does.

3. **Profile accessors + route.**
   - `db_sqlite.py` / `db_postgres.py` + `db.py` re-exports: `get_user_profile(conn, user_id)` and
     `update_user_profile(conn, user_id, first_name, last_name, job_title)` (all nullable, trimmed
     server-side).
   - `_me_payload` (shared by `GET /api/me` and `POST /api/session/switch-org` — one identity
     shape, per its docstring): add `email`, `first_name`, `last_name`, `job_title`, and
     `display_name` **computed** as `trim(first_name + " " + last_name)` else null. The payload
     gains a lookup of the user row it already keys on; no second shape is introduced.
   - New `PUT /api/me/profile` → `update_user_profile` on **`identity.user_id` only** — no
     `user_id` in the path, no admin check (ADR 0045 gates org config, not a person's own name).
     Returns the `_me_payload` shape. Bearer-token (PAT) callers may update their own profile too;
     CSRF enforcement follows the existing cookie/bearer split.
   - **Members list contract unchanged:** `api_list_members` still returns `display_name` — now
     computed from first/last (a small shared helper, e.g. `derive_display_name(row)`, used by both
     this and `_me_payload`; never two derivations). Same for any other current reader of
     `users.display_name` — grep for the column across `agent_monitoring/` and route each reader
     through the helper.

4. **Verify, per the Evaluation Criteria.**

## Evaluation Criteria

- `ls agent_monitoring/migrations/versions/` shows `0061_*` exactly once; `alembic` upgrade on a
  scratch SQLite DB succeeds from `0001_baseline` and `downgrade`+`upgrade` round-trips;
  `PRAGMA table_info(users)` shows `first_name`, `last_name`, `job_title` and no `display_name`.
- `grep -rn "display_name" agent_monitoring/db_sqlite.py agent_monitoring/db_postgres.py
  agent_monitoring/api/_app.py` → 0 hits as a *stored column*; remaining hits are only the
  computed helper/output key.
- `grep -rn '"name"' agent_monitoring/api/_app.py` shows the auth seeder no longer consuming the
  `name` claim (existing hits elsewhere, if any, are unrelated).
- `uv run pytest` → exit 0, **691 passed** (count unchanged — no tests added).
- Manual walkthrough on a scratch SQLite DB (deleted afterwards), recorded in the log:
  `create_user` with `given_name="Asha"`, `family_name="R"` → `/api/me` returns
  `display_name: "Asha R"`; `PUT /api/me/profile` with `first_name="Asha"`, `last_name="Rao"`,
  `job_title="Staff Engineer"` → `/api/me` returns `display_name: "Asha Rao"` and
  `GET /api/orgs/{org}/members` shows the same `display_name` for that member.
