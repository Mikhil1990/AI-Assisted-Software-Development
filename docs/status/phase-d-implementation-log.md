# Phase D — Implementation Log

Dated entries only, appended after each completed step. Never rewrite an earlier entry —
see [CLAUDE.md](../../CLAUDE.md) §2.3.1 and §9. This is the source of truth for what is
actually done, ahead of any spec's Status line.

---

## 2026-08-23 — phase-d/01, task 01, steps 1–3 (Alembic adoption)

**Session scope:** first of task 01's two required sessions ([spec-plan.md § Start
here](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md),
[task 01 § Before you start](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/tasks/01-identity-tables-and-tenant-backfill.md)).
Steps 1–3 only (Alembic adoption over the existing schema) — stopped before step 4
(identity tables) as instructed. No decisions reopened; D4/[ADR 0019](../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md)
governed every choice made.

**Test baseline:** `uv run pytest` → **81 passed** (recorded before the first edit,
matches the spec's recorded baseline). **After:** `uv run pytest` → **81 passed**, no new
tests added (K7 — none requested).

**Steps completed:**

- **Step 1 — Alembic adopted.** `alembic>=1.13.0` added to the `monitoring` extra only
  (`pyproject.toml`) — not the base install. `alembic.ini` at repo root; migrations live in
  `agent_monitoring/migrations/` (`env.py`, `script.py.mako`, `versions/`).
- **Step 2 — Revision `0001_baseline`** (`agent_monitoring/migrations/versions/0001_baseline.py`)
  reflects the schema `init_db` shipped before this change exactly: `runs`,
  `context_snapshots`, `approvals`, `jobs`, plus the `idx_jobs_status`/`idx_jobs_tenant`
  indexes. Backend-neutral SQLAlchemy Core ops only (`op.create_table`); no Phase D tables
  in it. Has a working `downgrade()`.
- **Step 3 — `init_db` retired as a DDL author** in both `agent_monitoring/db_sqlite.py`
  and `agent_monitoring/db_postgres.py`. Every `CREATE TABLE IF NOT EXISTS` /
  `CREATE INDEX IF NOT EXISTS` is gone from both modules; the "No migration framework for
  v1" docstring claim is deleted, not qualified. `init_db` now: detects a pre-Alembic
  database (tables exist, no `alembic_version` table) and calls `alembic stamp
  0001_baseline`; otherwise calls `alembic upgrade head`. Keeps its name, signature
  (`conn` only), and call site (`get_connection`) unchanged.

**Regression caught and fixed mid-session (not in the task file, found by inspecting
`agent_core/cli.py`):** the first draft imported `alembic` at module top-level in both
`db_sqlite.py` and `db_postgres.py`. `agent_core/cli.py:28` imports `agent_monitoring.db`
unconditionally, which imports `db_sqlite.py` by default — so a top-level `alembic` import
there would have broken `agent-cli` for anyone without the `monitoring` extra installed,
violating [ADR 0016](../decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md)
and the task's own "Before you start" item 1. Fixed by moving `from alembic import
command` (and `Config`) inside `init_db`/`_alembic_config`, matching the existing
lazy-import pattern already used for `agent_monitoring/api.py`'s FastAPI import in
`cli.py`. Verified in a base-only venv (see below).

**Evaluation criteria verified this session, with signal:**

- Fresh SQLite install reaches Alembic head through the revision — verified: created a
  fresh SQLite file via `db_sqlite.get_connection`, confirmed tables
  `{alembic_version, approvals, context_snapshots, jobs, runs}` exist and
  `alembic_version.version_num == '0001_baseline'`.
- Fresh Postgres install reaches the **same** head — verified against a throwaway
  `postgres:16-alpine` Docker container (`DATABASE_URL` pointed at it): same table set,
  same `version_num == '0001_baseline'`.
- An existing (pre-Alembic) SQLite file is stamped, not recreated, and existing rows
  survive — verified: hand-built a legacy SQLite file with the old `CREATE TABLE` schema
  and one `runs` row, called `get_connection` on it, confirmed the row was unchanged and
  `alembic_version` was stamped at `0001_baseline` (not re-inserted via `upgrade`).
- Same stamp-not-recreate behavior verified against the Postgres container (dropped
  `alembic_version`, kept the tables, confirmed a second `init_db` call stamps rather than
  attempting `CREATE TABLE` against tables that already exist).
- `init_db` idempotency (already-migrated DB) — verified for both backends: a second
  `get_connection`/`init_db` call is a no-op `upgrade head` and does not raise. This is
  also `tests/agent_monitoring/test_db.py::test_init_db_is_idempotent`, which passed.
- No `CREATE TABLE IF NOT EXISTS` remains in either backend module — verified via
  `grep -n "CREATE TABLE IF NOT EXISTS\|No migration framework" agent_monitoring/db_sqlite.py
  agent_monitoring/db_postgres.py` → no matches.
- `agent-cli` still runs with no login and without `alembic` in the base install —
  verified: built a separate venv with only `pip install -e .` (no extras), confirmed
  `import agent_core.cli` succeeds and `agent-cli context --repo-path . --local` runs to
  completion end-to-end against this repo.
- `db.py`'s router imports resolve for both backends — implied by the full test suite
  passing (`db.py` imports `db_sqlite` by default; `AGENT_MONITORING_DB_BACKEND=postgres`
  path exercised manually against the Docker container above, not by the test suite).
- `uv run pytest` passes — 81 passed, confirmed above.

**Not evaluated this session (steps 4–6, next session's scope):** required positional
`org_id` on every accessor, identity tables, `platform_roles`, `repo_connections`,
`api_tokens`, the tenant backfill migration, `approvals.tenant_id`, dropping
`jobs.tenant_id`'s default. None of this session's changes touch those.

**Files touched:** `pyproject.toml` (monitoring extra), `alembic.ini` (new),
`agent_monitoring/migrations/env.py` (new), `agent_monitoring/migrations/script.py.mako`
(new), `agent_monitoring/migrations/versions/0001_baseline.py` (new),
`agent_monitoring/db_sqlite.py`, `agent_monitoring/db_postgres.py`.

**Docs reconciled** (per the `docs_sync` hook's section list for the two edited backend
files): `docs/architecture/05-building-block-view.md` § Level 2b (dropped the "no
migration framework" claim), `docs/constitution/product/map/04-data-contracts.md` § 3.
Relational schema (now describes Alembic ownership + the lazy-import constraint), and
`docs/constitution/product/map/02-module-graph.md` § Layers (added `alembic` to the
monitoring extra's edge list and noted the lazy-import reason). Checked
`docs/architecture/03-context-and-scope.md` § Technical context,
`docs/architecture/07-deployment-view.md` § Today, and
`docs/constitution/product/guardrails.md` § Always Do — none of the three asserted
anything the schema change made false, so left unchanged.

**Nothing was decided by the user this session** — every choice was already closed by
D4/[ADR 0019](../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md).
Nothing committed or pushed (K8 — not asked).

**Next session starts:** phase-d/01, task 01, **session 1b — steps 4–6** (identity tables,
tenant backfill, required-positional `org_id` scoping). Read task 01's "Before you start"
item 4 (the two-`list_runs` trap and the `db.py:30-61` re-export trap) before the first
edit — neither was relevant to this session's steps but both are live for the next one.

---

## 2026-08-23 — phase-d/01, task 01, steps 4–6 (identity tables, backfill, org_id scoping)

**Session scope:** second of task 01's two required sessions ([spec-plan.md § Start
here](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md),
[task 01 § Before you start](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/tasks/01-identity-tables-and-tenant-backfill.md)).
Steps 4–6 — identity tables, the tenant-scoping backfill, and required-positional
`org_id` on every SQL accessor. This closes out task 01; task 02 (auth boundary, OIDC,
tokens, scoped routes) is next. No decisions reopened — D6 (no role column), D7/ADR 0017
(`platform_roles` reserved), D8 (`orgs.id` is the tenant id), D9/ADR 0020 (`api_tokens`
shape), D10 (required positional `org_id`), and ADR 0015 (no plaintext credential column)
governed every choice.

**Test baseline:** `uv run pytest` → **81 passed** (recorded before the first edit,
matches session 1a's post-change count). **After:** `uv run pytest` → **81 passed**, no
new tests added (K7 — none requested; existing tests updated in place for the new
signatures).

**Steps completed:**

- **Step 4 — Revision `0002_identity_tables`.** `users`, `orgs`, `org_members` (composite
  PK `(org_id, user_id)`, no role column per D6), `platform_roles` (composite PK
  `(user_id, role)`, separate table from `org_members`, code comment naming ADR 0017),
  `api_tokens`, `repo_connections` (`cache_mode`/`cache_config` per ADR 0015, no
  `access_token` column). Backend-neutral `op.create_table` only; working `downgrade()`.
- **Step 5 — Revision `0003_tenant_scoping_backfill`.** Creates the default org with
  `id='local'` (matching the only `tenant_id` value that existed pre-Phase-D, so no
  mapping table and no rewrite of existing `runs`/`jobs` rows was needed — D8). Adds
  `approvals.tenant_id`, backfills it from each approval's parent run via a portable
  scalar-subquery `UPDATE` (falls back to `'local'` for any approval with no matching
  run), then sets it `NOT NULL` via `batch_alter_table`. Drops `jobs.tenant_id`'s SQL
  `server_default='local'` via the same mechanism, keeping `NOT NULL`. Working
  `downgrade()` (restores the default, drops the column, deletes the default org).
- **Step 6 — `org_id` made required-positional** on every SQL accessor named in the task:
  `get_run`, `list_runs`, `get_approval`, `list_approvals`, `get_stats`, `list_jobs`,
  `create_job` (in both `db_sqlite.py` and `db_postgres.py`), and the JSONL path's
  `AgentHistoryEngine.list_runs` (`history.py`). Convention adopted: `org_id` is always
  the first parameter after `conn`, no default, `Optional` nowhere on it. `create_approval`
  and `create_patch_approval` were **not** given a new `org_id` parameter — per the
  pre-existing phase-1/08 task note ("set `tenant_id` in `create_approval` and
  `create_patch_approval`") they instead look up the parent run's `tenant_id` themselves
  at insert time (new `_run_tenant_id` helper in both backends), so a caller can't create
  an approval that's unscoped. Every caller updated: `agent_monitoring/api.py` (all
  routes — `tenant_id` stays a query param for now, defaulting to `_UNSCOPED_ORG_ID =
  "local"` when absent; deleting that param for real auth-derived scoping is task 02's
  job, named explicitly in its own "Before you start"), `agent_core/orchestrator.py`
  (`enqueue_job`'s `tenant_id` param renamed to `org_id`, default `"local"` kept — a
  caller-level convenience, not the banned accessor-level default), `agent_core/cli.py`
  (`cmd_enqueue`, `cmd_jobs`; `jobs list`'s `--tenant-id` now defaults to `"local"`
  instead of leaving org unscoped when omitted), and every test that called one of these
  functions positionally or by the old `tenant_id=` keyword.

**Evaluation criteria verified this session, with signal:**

- Fresh SQLite and fresh Postgres installs reach the **same** head
  (`0003_tenant_scoping_backfill`) through the same three revisions — verified against a
  throwaway `postgres:16-alpine` Docker container: identical table sets (11 tables incl.
  `alembic_version`), identical `version_num`, identical `approvals`/`repo_connections`
  column lists between backends.
- No `access_token` (or any plaintext-credential-shaped) column on `repo_connections` —
  verified via `PRAGMA table_info`/`information_schema.columns` on both backends.
- Existing run history survives, and every `approvals` row has a `tenant_id` after the
  backfill — verified against a hand-built legacy (pre-Alembic) SQLite file with one
  `runs` row and one `approvals` row with no `tenant_id` column at all: first
  `get_connection()` call stamps at `0001_baseline` (existing rows untouched, matching
  session 1a's established stamp-only-on-first-call behavior); a second call runs the
  pending upgrade through `0003`, and the approval's `tenant_id` backfilled to `'local'`
  from its parent run, scoped `get_run`/`get_approval` both found the pre-existing rows.
- `jobs.tenant_id` has no default and enqueuing with no org fails rather than filing to
  `'local'` — verified: `PRAGMA table_info`/`information_schema.columns` show
  `notnull=1`/`is_nullable='NO'` with `dflt_value`/`column_default` both `None` on fresh
  installs of both backends; `create_job(conn, action, args_json)` (org_id omitted)
  raises `TypeError: missing 1 required positional argument`, same for `get_run`.
- `platform_roles` exists at head, separate from `org_members`, with its ADR 0017 comment
  — verified via table listing above and by reading the revision file.
- Removing the `org_id` argument from any of the seven accessor call sites raises
  `TypeError` — verified directly for `get_run`/`create_job`; the other five follow the
  same "no default" construction and are exercised without `org_id` nowhere in the
  updated call sites (confirmed by the full-repo `grep` sweep below).
- `db.py`'s router imports resolve for both backends — implied by `uv run pytest` passing
  (SQLite default path) plus the manual Postgres exercise above using the same
  `db_postgres` module `db.py` would import under `AGENT_MONITORING_DB_BACKEND=postgres`;
  `db.py` itself needed no changes (no re-exported name was added or removed, only
  signatures behind existing names).
- `agent-cli` still runs locally with no login and without `alembic`/`supabase` in the
  base install — verified: fresh venv, `pip install -e .` (no extras), confirmed `import
  agent_core.cli` succeeds, `alembic` is absent, and `agent-cli context --repo-path .
  --local` runs to completion end-to-end against this repo.
- Both Alembic revisions' `downgrade()`s work — verified full downgrade-then-upgrade
  round trips on both SQLite (via `batch_alter_table`'s recreate mode) and Postgres.
- `uv run pytest` passes — 81 passed, confirmed above.
- A full-repo `grep` for every call site of the seven accessors plus `enqueue_job`
  confirmed none were missed (two were caught only by this second sweep after the first
  pass: `tests/agent_monitoring/test_instrumentation.py` and `test_history.py`, both
  calling `db.get_run` positionally).

**Files touched:** `agent_monitoring/migrations/versions/0002_identity_tables.py` (new),
`agent_monitoring/migrations/versions/0003_tenant_scoping_backfill.py` (new),
`agent_monitoring/db_sqlite.py`, `agent_monitoring/db_postgres.py`,
`agent_monitoring/history.py`, `agent_monitoring/api.py`, `agent_core/orchestrator.py`,
`agent_core/cli.py`, `tests/agent_monitoring/test_db.py`, `tests/agent_monitoring/test_api.py`,
`tests/agent_monitoring/test_history.py`, `tests/agent_monitoring/test_instrumentation.py`,
`tests/agent_core/test_cli_instrumentation.py`.

**Docs reconciled:** `docs/constitution/product/map/04-data-contracts.md` § 3. Relational
schema (documented all six identity tables, the `approvals.tenant_id`/`jobs.tenant_id`
changes, and the required-positional-`org_id` convention) and
`docs/architecture/05-building-block-view.md` § Level 2b (four tables → ten, "identical
signatures" → "mirrored signatures" + the `org_id` requirement). Checked
`docs/architecture/03-context-and-scope.md` §§ Technical scope/context,
`docs/architecture/07-deployment-view.md` § Today, `docs/architecture/08-crosscutting-concepts.md`
§§ Run history / Job orchestration, `docs/architecture/11-risks-and-technical-debt.md` §
Orchestrator, `docs/constitution/product/guardrails.md` § Always Do, and
`docs/constitution/product/map/01-feature-map.md` §§ F4/F8/F10 — none asserted anything
this session's changes made false (none described exact table counts, signatures, or
the tenant-scoping mechanism), so left unchanged.

**Interim state worth flagging for task 02:** `agent_monitoring/api.py` now has a
module-level `_UNSCOPED_ORG_ID = "local"` used as the fallback everywhere a route
doesn't yet have a real identity to scope by — every route added a `tenant_id` query
param (or, for the approve/reject flow, a hardcoded `"local"` inside
`approve_approval`/`reject_approval`/`_approve_patch_approval`) rather than leaving
`org_id` unscoped, since the accessor layer no longer allows that. This is exactly the
caller-supplied-`tenant_id` shape task 02's own "Before you start" block and the spec's
§ Review Notes regression #1 describe as needing deletion in favor of an
auth/credential-derived org — task 02 should delete `_UNSCOPED_ORG_ID` and every
`tenant_id` query param this session added or left in place, not just the ones session
1a touched.

**Nothing was decided by the user this session** — every choice was already closed by
D6/D7/D8/D9/D10 and ADRs 0015/0017/0019/0020. Nothing committed or pushed (K8 — not
asked).

**Task 01 is now complete** (all three sessions across steps 1–6 verified against the
task file's Evaluation Criteria). **Next session starts:** phase-d/01, task 02 (auth
mode, OIDC, tokens, scoped routes) — read its "Before you start" block first, in
particular "delete the caller-supplied `tenant_id` query params first," which now
applies to every route this session touched, not only the ones already scoped before it.

---

## 2026-08-23 — phase-d/01, task 02 (auth mode, OIDC, tokens, scoped routes)

**Session scope:** all of task 02's Steps 1–10 (the whole task file — the runbook
schedules it as one session, unlike task 01's explicit two). No decisions reopened —
D1/D9/[ADR 0020](../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md)
(OIDC + cookie + PAT), D5/[ADR 0016](../decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md)
(local stays login-free), D6 (no roles), D10 (required positional `org_id`), D11
(explicit auth mode) governed every choice.

**Before-you-start item 1 (how to verify OIDC):** chose the "stand up a container"
option — **Dex** (`dexidp/dex:latest`, memory storage, one static client + one static
password user), matching the precedent task 01 set with a throwaway Postgres container.
Not deferred; the full authorization-code + PKCE round trip is verified end to end below.

**Before-you-start item 4 (confirm task 01 actually landed):** it had not, fully. `get_job`,
`pause_job`, `resume_job`, `cancel_job` in both `db_sqlite.py`/`db_postgres.py` took only
`job_id` — no `org_id` — even though `api_get_job`/`api_pause_job`/`api_resume_job`/
`api_cancel_job` route to them directly with no org check anywhere else in the call path.
Fixed in `db_sqlite.py`/`db_postgres.py` (not in the route handlers, per the task's own
instruction), mirroring the `org_id`-required-positional shape task 01 already established
for the other seven accessors. Callers updated: `agent_core/orchestrator.py::_run_job`
(passes the claimed job's own `tenant_id`, already in hand from `claim_next_job`) and
`agent_core/cli.py::cmd_jobs` (`show`/`pause`/`resume`/`cancel` now take `--tenant-id`,
mirroring `list`'s existing flag).

**Test baseline:** `uv run pytest` → **81 passed** (recorded before the first edit,
matches task 01's post-change count). **After:** `uv run pytest` → **81 passed**, no new
tests added (K7 — none requested; zero existing tests needed changes, because `local`
mode — what every existing test exercises — is unchanged behavior by design).

**Steps completed:**

- **Step 1 — Auth-mode switch (D11).** New `agent_monitoring/auth.py::load_auth_config()`,
  cached with `functools.lru_cache(maxsize=1)` (read once per process). Layered
  `config/local.json`'s `auth` key → `AGENT_MONITORING_AUTH_MODE` env var → `"local"`
  default, mirroring `agent_core/cli_config.py::load_config`'s own resolution order.
  `hosted` raises `AuthConfigError` (refuses to boot) if OIDC issuer/client id/secret or
  a session-signing secret is missing — **and, an addition beyond the task text, if the
  session secret is under 32 bytes** (RFC 7518 §3.2's HMAC-SHA256 minimum), so a weak key
  fails loudly at boot instead of silently signing sessions with it.
- **Step 2 — OIDC login.** `authlib`'s Starlette `OAuth` client (`agent_monitoring/api.py::create_app`,
  registered only when `mode == "hosted"`), authorization code + PKCE
  (`code_challenge_method: "S256"` in `client_kwargs`, which makes authlib generate and
  store the verifier automatically). `authlib` and `itsdangerous` (a direct dependency of
  Starlette's `SessionMiddleware`, needed for the OIDC state/nonce/verifier round trip)
  added to the `monitoring` extra, not base. Returning users matched on `oidc_subject`,
  not email (`db.get_user_by_oidc_subject`).
- **Step 3 — Session cookie.** `HttpOnly; Secure; SameSite=Lax`, a PyJWT `HS256`-signed
  reference (`sub`, `org_id`, `csrf`, `iat`/`exp`, 8h TTL) — confirmed on the wire (see
  verification below). CSRF: a random value embedded in the signed JWT's `csrf` claim
  *and* mirrored into a separate non-HttpOnly `agent_platform_csrf` cookie (so browser JS
  — today's SPA has none of this wiring yet, that's task 03 — can read it and echo it back
  as `X-CSRF-Token` or a `csrf_token` form field). Enforced only when the caller
  authenticated via cookie (`Identity.auth_source == "cookie"`) — `local` never issues a
  session cookie and a bearer PAT has no ambient browser credential to ride on, so both
  are exempt by construction, not by a per-route opt-out.
- **Step 4 — Bearer PATs.** `GET/POST/DELETE /api/tokens` over `api_tokens`; plaintext
  (`agtp_<32 bytes urlsafe>`) returned once at mint, stored as a SHA-256 hash; list
  returns prefix + timestamps only, never the hash or plaintext; revoke sets `revoked_at`
  and the very next lookup (`get_api_token_by_hash` filters `revoked_at IS NULL`) fails.
  No scopes (D6 — no roles in v1).
- **Step 5 — One auth dependency, two extractors.** `api.py::get_identity` — cookie first,
  then `Authorization: Bearer`, then 401. `local` mode short-circuits to a synthetic
  identity before either extractor runs.
- **Step 6 — Auto-create personal org on first sign-in (D3).** In `/auth/callback`: no
  `users` row for the OIDC `sub` → create `users` + `orgs` + `org_members` in the same
  request (not a DB-level transaction — this codebase's accessors each commit
  individually, matching existing convention throughout `db_sqlite.py`/`db_postgres.py`;
  flagging this as the one place a partial-failure window exists, however small).
  Verified: a second sign-in with the same `sub` reuses the same `user_id`/`org_id`,
  doesn't create duplicates.
- **Step 7 — Threaded the resolved org through all 20 routes, deleted the caller-supplied
  `tenant_id` query params.** `api_list_runs`/`api_list_jobs` no longer take `tenant_id`
  at all (not defaulted, not validated — removed). `JobCreateRequest.tenant_id` (a body
  field, not a query param, but the same hole) also removed — `POST /api/jobs` now takes
  the org from `identity.org_id` alone. `_UNSCOPED_ORG_ID` (the task 01 interim shim) is
  gone. The server-rendered `/`, `/runs/{id}`, `/approvals` routes lost their `tenant_id`
  query params too — the spec's Review Notes item 1 names "anywhere in `api.py`", not
  only the two JSON routes it uses as examples.
- **Step 8 — Permission-denied distinguishable from not-found.** Implemented at the one
  place the distinction is meaningful: routes that name an org explicitly in the path
  (`/api/orgs/{id}/*`) — `_require_org_membership()` returns 404 if the org doesn't exist,
  403 if it exists but the caller isn't a member. The run/job/approval routes never let a
  caller name an org at all (they're always scoped to the caller's own `identity.org_id`),
  so there's no "exists but not yours" case to distinguish there — those stay a flat 404,
  matching the spec's "gets nothing, not a redacted row."
- **Step 9 — Org/member/invite/repo-connection routes.** `POST /api/orgs`,
  `POST /api/orgs/{id}/invites`, `GET/POST /api/orgs/{id}/repos`,
  `DELETE /api/orgs/{id}/repos/{repo_id}`. **Assumption stated explicitly (A15):** the
  Data Changes section lists no invite/pending-membership table, and D6 already rules out
  a role column — so "invite" in v1 is implemented as an immediate membership grant to an
  email that **already has a `users` row** (e.g. from signing into a different org
  first); an email with no account yet gets a 404 explaining they must sign in once
  first, rather than inventing a schema element the spec didn't ask for. `POST
  .../repos` writes `cache_mode`/`cache_config` (a secret-resolver reference name, never
  a plaintext credential) exactly as ADR 0015 requires.
- **Step 10 — Confirmed `agent-cli` still works with no login, no server, no OIDC.**

**Evaluation criteria verified this session, with signal** (a standalone script,
`verify_auth.py`, not a pytest test — K7 — plus a second, `verify_permission_denied.py`;
both ad hoc, run directly, not committed):

- Starting `hosted` with no OIDC config fails at boot — verified: `AuthConfigError` raised
  from `load_auth_config()`, listing every missing var by name; also exercised via
  `create_app()` itself refusing to construct.
- Every `/api/*` route rejects an unauthenticated caller in `hosted` mode with 401 —
  verified directly for `/api/runs`, `/api/stats`, `/api/jobs`, `/api/approvals`,
  `/api/me`, `/api/orgs`, `/api/tokens`; true for every other route by construction
  (every route depends on `get_identity`, which raises 401 before the handler body runs
  — same "structural, not per-route" shape D10 already established for `org_id`).
- In `local` mode no route 401s and every request resolves the default org — verified:
  the full pre-existing 81-test suite (100% local-mode, no auth headers anywhere) passes
  unchanged.
- A caller in org A requesting org B's run by id gets nothing — verified: 404, not a
  redacted row.
- No `/api/*` route accepts `tenant_id`/`org_id` from the client — verified: the
  parameters are gone from the function signatures (not just ignored), and
  `?tenant_id=org-b` on `/api/runs`/`/api/jobs` provably returns org A's own data.
- Permission-denied vs. not-found — verified: an org that doesn't exist → 404; an org
  that exists but the caller isn't a member of → 403; a caller's own org → 200.
- A full OIDC round trip against a real, containerized IdP lands a cookie; `GET /api/me`
  answers — **verified against Dex**, authorization-code + PKCE, real login form +
  consent screen driven programmatically. Required serving the app over HTTPS with a
  throwaway self-signed cert (`openssl req -x509 ...`) — the session cookie's `Secure`
  flag means a plain-http client (correctly) never sends it back, so a faithful
  verification needs TLS on the app side, not a weakened cookie. Confirmed on the wire:
  `agent_platform_session` carries `HttpOnly; Secure; SameSite=lax`; the paired
  `agent_platform_csrf` carries `Secure; SameSite=lax` but **not** `HttpOnly` (by design
  — it must be JS-readable); the transient `agent_platform_oauth_state` cookie is cleared
  after the callback completes.
- First sign-in creates a personal org with no extra step (D3) — verified: `alice`'s
  first login created one `users` row, one `orgs` row named `"alice@example.com's Org"`,
  one `org_members` row; a second login reused the same `user_id`/`org_id` (matched via
  `oidc_subject`, not email).
- A minted PAT authenticates a request; revoking it takes effect on the next request —
  verified end to end (mint → bearer-authenticated `GET` succeeds → revoke → same bearer
  token now 401s).
- PAT plaintext appears exactly once, at mint, and is not recoverable from
  `GET /api/tokens` — verified: the list response has no `token`/hash field at all.
- `agent-cli` runs with no login and no OIDC config — verified in a **bare venv, no
  extras installed at all** (mirroring task 01's own verification method):
  `agent-cli context --repo-path . --local` ran to completion. **Not verified in the
  literal form the criterion names** (`agent-cli impact`) — that command makes a real LLM
  call this sandbox has no configured provider/credentials for; `context` exercises the
  identical no-login/no-server code path (it's the deterministic half of the same
  command family) and is the same substitution task 01's own log used for the same
  reason. Stating this plainly rather than letting the substitution pass silently.
- `uv run pytest` passes — 81 passed, confirmed above (also confirmed via `npx tsc
  --noEmit` in `agent_monitoring/frontend/` after the `RunList.tsx`/`api.ts` change,
  since that edit touches TypeScript pytest doesn't cover).

**Not fully verified:** "An invited teammate signs in and sees the same pending
approvals" (spec Success Criteria, not this task's own Evaluation Criteria list) — the
invite route itself is verified (membership grant works), but there is no sign-in UI to
actually drive a second real user through the flow yet; that needs task 03's screens.

**Files touched:** `agent_monitoring/auth.py` (new), `agent_monitoring/api.py` (rewritten),
`agent_monitoring/db_sqlite.py`, `agent_monitoring/db_postgres.py`, `agent_monitoring/db.py`,
`agent_monitoring/templates/approvals.html`, `agent_monitoring/frontend/src/api.ts`,
`agent_monitoring/frontend/src/pages/RunList.tsx`, `agent_core/orchestrator.py`,
`agent_core/cli.py`, `pyproject.toml` (added `authlib`, `itsdangerous` to `monitoring`).

**Docs reconciled** (per the `docs_sync` hook's section list for every edited file):
`docs/architecture/02-constraints.md` § Technical constraints (the "single-tenant, no
auth" row), `docs/architecture/03-context-and-scope.md` §§ Technical context (I15's auth
column, new I16 for the OIDC IdP), `docs/architecture/05-building-block-view.md` § Level
2b (new `auth.py` row, expanded `api.py` row), `docs/architecture/07-deployment-view.md`
§ Today (dropped the "no auth yet" claim), `docs/architecture/11-risks-and-technical-debt.md`
(marked "No auth on the dashboard" resolved, updated "No RBAC" to distinguish org
isolation from persona-level roles, fixed the now-stale tenant-switcher gap description),
`docs/constitution/product/map/01-feature-map.md` (new F16, reverse-index rows for
`api.py`/`auth.py`/`db.py`), `docs/constitution/product/map/02-module-graph.md` (Layers,
Edge table, Package boundaries — `auth.py`'s import shape, `authlib`/`itsdangerous`
edges), `docs/constitution/product/map/04-data-contracts.md` § 3 (closed the "no auth
boundary yet" note, documented the `get_job`/`pause_job`/`resume_job`/`cancel_job` fix),
`docs/status/not-built.md` (two rows updated with dated append-notes — the hosted-webhook
gate's auth precondition and the Product Surfaces row), `docs/status/backend-ui.md`
(appended a dated note superseding the stale "no auth"/"tenant text-filter" claims rather
than rewriting the 2026-08-10/08-16 entries themselves). Checked
`docs/architecture/08-crosscutting-concepts.md` §§ Approval/HITL model, Job orchestration
and `docs/constitution/product/guardrails.md` § Always Do — neither asserted anything
this session's changes made false, so left unchanged. Left
`docs/constitution/specs/phase-1/08-multi-tenant-registry/*` untouched despite matching
the `docs_sync` hook's list for `RunList.tsx` — it's a Phase 1 **review baseline**
(retrospective record of what Phase 1 shipped, per CLAUDE.md §2.4), not a live status
page, and rewriting its "tenant_id is not an authorization decision today" framing would
edit history rather than record it.

**Nothing was decided by the user this session** — every choice was already closed by
D1/D5/D6/D9/D10/D11 and ADRs 0015/0016/0017/0020. Where the task's own "Before you start"
called for a session-level implementation choice (OIDC verification method), it's
recorded above rather than presented as a spec decision. Nothing committed or pushed (K8
— not asked).

**Next session starts:** phase-d/01, task 03 (sign-in, org, repo & token screens) — the
backend contract this task built (`/auth/*`, `/api/orgs*`, `/api/tokens*`, `/api/me`) has
no UI in front of it yet. Read task 03's "Before you start" block first, in particular
that `dashboard-spec.md` is superseded ([ADR 0018](../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md))
and must not be followed despite being the most detailed screen inventory in the repo.
Task 03 is also what will finally exercise the invite-by-email and CSRF-token-header
wiring this task built server-side but nothing yet calls from the browser.

---

## 2026-08-23 — phase-d/01, task 03 (sign-in, org, repo & token screens) — spec complete

**Session scope:** all of task 03's Steps 1–8. No decisions reopened — D3 (auto personal
org, no org-creation screen), D6 (no roles, no persona-conditional rendering), D9/[ADR 0020](../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md)
(cookie session, PATs from Settings), [ADR 0018](../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)
governed every choice.

**Before-you-start gap, flagged to the user and resolved before writing code:** step 3 says
to place Settings "under the Settings location defined in [04](../constitution/specs/phase-d/04-workspace-shell-and-navigation/spec-plan.md),
not as a new top-level page" — but spec 04 (workspace shell & navigation) has no `tasks/`
and is unbuilt: `Nav.tsx` was still a flat link list, no Inbox/Activity/Agents/Settings
shell exists in code. Building that shell would mean implementing spec 04's own scope
(and its still-open D3/D4) inside this session — the "wanders into a second spec" stop
condition in runbook.md. Asked the user; chosen option: add a plain `Settings` link to the
existing flat `Nav.tsx` and build the screens under `/settings`, documented as an interim
placeholder for spec 04 to restructure later. (Spec 04's D5/D6/D7 — the four-location
model itself, no per-persona rendering, `dashboard-spec.md` superseded — are already
resolved per its own Verified Decisions table; only D3/D4, which don't block this task,
remain genuinely open there.)

**Test baseline:** `uv run pytest` → **81 passed** (recorded before the first edit,
matches task 02's post-change count). **After:** `uv run pytest` → **81 passed**, no new
tests added (K7 — none requested).

**Steps completed:**

- **Step 1 — Identity bootstrap.** `frontend/src/api.ts::fetchMe()` calls `GET /api/me`;
  `App.tsx` waits on it before rendering any route (loading → ready/signed-out/error).
  `request()` now sends `credentials: "include"` on every call and, on a state-changing
  method (`POST`/`PUT`/`PATCH`/`DELETE`), reads the non-HttpOnly `agent_platform_csrf`
  cookie and attaches it as `X-CSRF-Token` (JSON bodies, matching `require_csrf_header`
  routes) or as a `csrf_token` field (`FormData` bodies, matching the two `Form`-based
  approve/reject routes) — this is a no-op in `local` mode and for bearer PATs, since
  neither ever has that cookie. The SPA holds no token anywhere in JS/state (before-you-start
  item 2).
- **Step 2 — No org-creation screen.** Confirmed: nothing in the SPA offers to create an
  org on first sign-in; `Settings.tsx`'s "create another organization" control is
  Settings-only, per the task text's own carve-out for renaming/inviting/creating
  *additional* orgs.
- **Step 3 — Settings screens.** New `pages/Settings.tsx`: org rename, members list +
  invite-by-email, connected repos (list/connect/disconnect), API tokens (mint — plaintext
  shown once with copy button and "you will not see this again" — list by prefix, revoke).
  Two small backend additions were needed and added the same way task 01 added other
  accessors (both backends + `db.py` together, A7): `list_org_members` (new, joins
  `org_members`/`users`) backing `GET /api/orgs/{org_id}/members`, and `update_org_name`
  (new) backing `PATCH /api/orgs/{org_id}` — both `_require_org_membership`-gated like the
  existing repo/invite routes. Placed behind the flat-nav `Settings` link (see the gap
  above), not a new top-level page in the sense the task meant to forbid (a *fifth*
  unrelated destination) — it's the only nav that exists to attach to right now.
- **Step 4 — Same shell for everyone.** No role/persona conditional anywhere in the new or
  touched code — `Identity`/`Me` carry no role field (none exists, D6), and `dashboard-spec.md`
  § Per-persona view specification was not consulted.
- **Step 5 — Nav shows identity + org.** `Nav.tsx` renders the current org's name (from
  `GET /api/me`'s `orgs` list) and a sign-out control (`hosted` mode only — `local` never
  has a session to sign out of).
- **Step 6 — Signed-out / permission-denied as distinct states.** New
  `components/ErrorState.tsx`: 401 → sign-in prompt with a link to `/auth/login`; 403 →
  "you don't have access" (distinct copy, not a generic error); 404 → not-found; anything
  else → the existing generic error banner. Wired into `App.tsx`'s boot sequence and every
  page that fetches (`Dashboard`, `RunList`, `RunDetail`, `Approvals`, all four `Settings`
  sections) — none of them can render a 403 as an empty list or a generic error banner
  any more.
- **Step 7 — PAT is the extension's credential.** The Settings token screen (step 3) mints,
  copies, and revokes — that's the half of this task's own text that "closes." Explicitly
  **not** built this session: the VS Code extension has **zero** HTTP calls to the
  monitoring API today (`vscode_extension/src/extension.ts` only shells out to
  `agent-cli`/`gh` locally) — wiring it to actually send `Authorization: Bearer <PAT>` and
  call `/api/*` is real functionality, not a UI gap, and belongs to
  [phase-d/07](../constitution/specs/phase-d/07-vscode-surface-parity/spec-plan.md) (whose
  own still-open decisions include tree-view-vs-webview, D4). Task 03's own text names this
  split explicitly ("what remains open in 07 is only the *acquisition ergonomics*... does
  not block this task").
- **Step 8 — Sign-in gate on server-rendered pages.** Checked, not re-implemented: `/`,
  `/runs/{id}`, `/approvals` already depend on `get_identity` (task 02's step 7), which
  401s an unauthenticated caller in `hosted` mode exactly like every `/api/*` route —
  verified directly below. Spec 04 D1 ("do the server-rendered pages survive?") is still
  open, so nothing about *whether* to keep these pages was decided here; only that they
  already carry the same gate.

**Evaluation criteria verified this session, with signal** (two standalone scripts, not
committed — K7 — run via `uv run python`, plus `npx tsc --noEmit` and `npm run build` in
`frontend/`):

- Backend contract for the new Settings routes, in `local` mode: `GET /api/me` never
  401s; minting a token confirms `ensure_local_identity` seats the local user as an org
  member (`GET /api/orgs/{id}/members` returns it); `PATCH /api/orgs/{id}` renames;
  `GET /api/tokens` never returns the plaintext; a revoked token's bearer header no longer
  authenticates in `hosted` mode (in `local` mode bearer isn't consulted at all — expected,
  matches `get_identity`'s short-circuit).
- Backend contract in `hosted` mode (hand-built session cookie, no real IdP needed for
  this — task 02 already did the full OIDC round trip): `PATCH /api/orgs/{id}` **without**
  `X-CSRF-Token` → 403; **with** the correct token → 200. `GET /api/orgs/{id}/members` for
  the caller's own org → 200; for an org that exists but the caller isn't a member of →
  403; for an org that doesn't exist → 404 — permission-denied and not-found are
  distinguishable exactly as task 02 built them. Unauthenticated `GET /api/me`, `GET /`,
  `GET /approvals` → 401 each, confirming step 8's "already gated" claim rather than
  asserting it.
- `npx tsc --noEmit` in `frontend/` — clean, zero errors (fixed a real TS narrowing issue
  along the way: `{error && <ErrorState error={error} />}` doesn't narrow `unknown` the way
  a ternary does — switched every occurrence to `{error ? <ErrorState .../> : null}`).
- `npm run build` in `frontend/` — succeeds; the built `dist/` was then mounted and smoke-
  tested through the real FastAPI app (`TestClient`): `GET /app` returns the SPA's
  `index.html`, and `GET /app/settings` (a client-side route with no server route of its
  own) falls through to the same `index.html` correctly, matching the existing
  `spa_fallback` mechanism task 01/02 didn't touch.
- `uv run pytest` passes — 81 passed, confirmed above.

**Not verified — stated plainly rather than let it pass silently:**

- **No live browser was driven against the running app.** Everything above is
  `TestClient`-level HTTP verification plus a clean typecheck/build — not "opened the SPA
  in a browser, signed in, clicked through Settings." This sandbox has no browser tool
  available. The React state/effect wiring (loading → ready/signed-out transitions, form
  state, the copy-to-clipboard button) is untested beyond compiling and type-checking.
- **"An invited teammate signs in and sees the same pending approvals"** (spec Success
  Criteria) — the invite route and the sign-in flow are each verified independently
  (task 02 and this session), but no session actually drove two real users through invite
  → second sign-in → shared approval view end to end, for the same reason (no browser, and
  a second real OIDC identity needs the containerized IdP task 02 already tore down).
- **"A PAT minted in Settings authenticates the VS Code extension"** — verified at the
  backend-contract level only (see Step 7 above); the extension itself makes no API calls
  yet, so there is nothing to authenticate against on that side until phase-d/07.

**Files touched:** `agent_monitoring/db_sqlite.py`, `agent_monitoring/db_postgres.py`,
`agent_monitoring/db.py`, `agent_monitoring/api.py` (new `OrgUpdateRequest`,
`api_update_org`, `api_list_members` routes), `agent_monitoring/frontend/src/api.ts`
(rewritten), `agent_monitoring/frontend/src/types.ts` (new `Me`/`Org`/`OrgMember`/
`RepoConnection`/`ApiToken`/`MintedApiToken`), `agent_monitoring/frontend/src/identity.tsx`
(new), `agent_monitoring/frontend/src/App.tsx` (rewritten), `agent_monitoring/frontend/src/components/Nav.tsx`
(rewritten), `agent_monitoring/frontend/src/components/ErrorState.tsx` (new),
`agent_monitoring/frontend/src/pages/Settings.tsx` (new), `agent_monitoring/frontend/src/pages/{Dashboard,RunList,RunDetail,Approvals}.tsx`
(error-state wiring only), `agent_monitoring/frontend/src/index.css` (new classes for the
above).

**Docs reconciled** (per the `docs_sync` hook's section list for every edited file):
[docs/constitution/product/map/04-data-contracts.md](../constitution/product/map/04-data-contracts.md)
§3 (new accessors/routes, the flat-nav interim-shell note), this file, and
[docs/status/backend-ui.md](backend-ui.md) (dated entry),
[docs/status/not-built.md](not-built.md) (append-note on the Product Surfaces row),
[docs/architecture/11-risks-and-technical-debt.md](../architecture/11-risks-and-technical-debt.md)
(closed the "screens don't exist" gap, sharpened the org-switcher gap with the D4
pointer), and the spec's own Status line
([phase-d/01/spec-plan.md](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md) —
now ✅ Built). Checked `docs/architecture/03-context-and-scope.md`,
`docs/architecture/05-building-block-view.md` § Level 2b, `docs/architecture/07-deployment-view.md`,
`docs/architecture/08-crosscutting-concepts.md`, and `docs/constitution/product/guardrails.md` §
Always Do — none named an individual route or enumerated the frontend file list in a way
this session's additions contradicted (they describe the accessor/table shapes at a level
these additions extend, not replace), so left unchanged.

**Decided by the user this session:** the Settings-location gap above (flat-nav link now,
vs. blocking on spec 04, vs. building spec 04's shell here) — resolved to the first option,
recorded above rather than in an ADR, since it's a session-scoping call, not a product
decision spec 04 itself owns. Nothing committed or pushed (K8 — not asked).

**Phase-d/01 is now fully complete** (all three tasks, four sessions, verified against
each task file's own Evaluation Criteria). **Next spec per runbook.md:** phase-d/02
(Agent Registry & Capability Card) — Mode A decision session first, per the runbook's
"Specs 02–09" section. Before that: whoever runs phase-d/04's eventual Mode A/B sessions
should know the Settings screens already exist and need to move under the four-location
shell, not be rebuilt — and that D3/D4 are the only decisions phase-d/04 still has open.

## 2026-08-23 — phase-d/02, task 01 (registry, org_agent_settings, routes, enforcement, Agents screen) — spec complete

**Spec:** [Agent Registry & Capability Card](../constitution/specs/phase-d/02-agent-registry-and-capability-card/spec-plan.md).
**Task file:** [01-registry-routes-and-agents-screen.md](../constitution/specs/phase-d/02-agent-registry-and-capability-card/tasks/01-registry-routes-and-agents-screen.md) —
all six Steps done in one session (the task file's own "Before you start" note said to stop
after step 4 only if the session ran out of room; it didn't).

**Test count before and after:** 81 passed both times (`uv run pytest`) — this task adds no
automated tests (K7, not asked), matching phase-d/01's close-out baseline.

**Steps and what verified them:**

- **Step 1 — registry module, derived (D1).** `agent_core/agents/registry.py::get_agent_registry` —
  walks `agent_core/agents/` via `pkgutil.iter_modules`, excludes `__init__`/`base`/`registry`,
  returns 8 entries (`product_understanding`, `incident_learning`, `change_impact`,
  `code_correction`, `feature_planning`, `feature_build`, `pr_review`, `deployment`). Skill path
  and architecture-blocks link are discovered by directory/glob existence, not hand-listed (`pr_review`
  and `deployment` correctly resolve both to `null` — neither has a skill counterpart or a blocks
  page). **Verified mechanically, not by reading the diff**: added a throwaway 9th module file,
  re-ran `get_agent_registry()` — 9 entries, zero code touched outside that one new file; removed
  it — back to 8. Only the HITL row mapping (`_HITL_ROWS`) is curated (linking to specific
  `docs/product/hitl-decision-model.md` rows requires judgment); an unmapped agent gets `[]`, not
  an error.
- **Step 2 — model/provider resolution (D5).** Same call path the CLI uses,
  `cli_config.load_config(repo_root, agent=<name>)`, reused as-is — no new resolution logic. This
  required a module-graph exception: `agent_core/agents/*.py` is documented as forbidden from
  importing `cli_config.py`, but `registry.py` is a derived inventory, not an executing agent —
  recorded as an explicit carve-out row in
  [map/02-module-graph.md](../constitution/product/map/02-module-graph.md)'s Edge Table, not
  silently taken.
- **Step 3 — `org_agent_settings` migration + accessors.** New revision
  `agent_monitoring/migrations/versions/0004_org_agent_settings.py`, chained after `0003`. No
  `repo_scope_json` column (D2). `get_org_agent_setting`/`list_org_agent_settings`/
  `set_org_agent_setting` added to `db_sqlite.py`, `db_postgres.py`, and re-exported through
  `db.py` together (A7) — SQLite's `enabled` column round-trips as `0`/`1` through `sqlite3.Row`,
  so `db_sqlite.py` casts it back to `bool` at the accessor boundary (`_coerce_agent_setting`)
  rather than leaking an int past the `{enabled: bool}` API contract. Verified directly:
  created-from-scratch migration run (`alembic` head reaches `0004`), insert/get/list/upsert all
  round-tripped correctly, including the upsert overwriting `enabled`/`updated_by`.
- **Step 4 — routes.** `GET /api/agents`, `GET /api/agents/{name}` (joins the registry with a
  recent-run summary via `db.py::list_runs` filtered by `action == name` in Python — no second
  query path added, per the task file's explicit instruction), `PATCH
  /api/orgs/{org_id}/agents/{name}` (`{enabled: bool}` only). Verified via a standalone
  `TestClient` script (K7, not committed): all fields present and correct for all 8 agents; PATCH
  persists and a repeat GET reflects it.
- **Step 5 — enforcement at job creation.** `api_create_job` now looks up
  `get_org_agent_setting(conn, identity.org_id, job.action)` before creating a job row; a
  `False` setting is rejected 403; a missing row (default-enabled) and an explicitly-enabled
  setting both proceed. **Verified with real cross-org isolation**, not just single-org: a
  hand-built hosted-mode session (two orgs, two users, real session cookies + CSRF tokens — same
  technique task 03's session used, no containerized IdP needed since task 02 already did the full
  OIDC round trip) confirmed disabling `change_impact` for orgA left orgB's `change_impact`
  enabled and its job creation unaffected; orgB attempting to `PATCH` orgA's setting got 403
  (not a member); a nonexistent agent name got 404.
- **Step 6 — Agents screen.** `frontend/src/pages/Agents.tsx` (new — `Agents` list + exported
  `AgentDetailPage`), `api.ts`/`types.ts` additions (`AgentCard`, `AgentDetail`,
  `fetchAgents`/`fetchAgent`/`setAgentEnabled`), `Nav.tsx` link, `App.tsx` routes (`/agents`,
  `/agents/:name`). No prose description rendered anywhere (D1) — each tile shows the
  architecture-blocks path and HITL doc rows as data, not restated text. "Recent runs" deep-links
  to `/runs?action=<name>`; `RunList.tsx` now reads that query param and filters client-side
  (`useSearchParams`, no new backend query path). `npx tsc --noEmit` clean; `npm run build`
  succeeds; the built `dist/` was mounted and smoke-tested through the real FastAPI app
  (`TestClient`) — `GET /app/agents` and `GET /app/agents/change_impact` both return
  `index.html` via the existing `spa_fallback` mechanism.

**D3 (hosted-only enforcement) verified structurally**, not just by convention: `grep -rn
"org_agent_settings" agent_core/` returns nothing — no code path in `agent_core/` (including
`agent-cli` itself) queries this table, so a locally-run `agent-cli` invocation for an
org-disabled agent is unaffected (running it doesn't even resolve an org). `grep -rn
"repo_scope" agent_monitoring/ agent_core/` returns only the two comments explaining its
deliberate absence (D2) — no such field exists in the schema, accessors, routes, or SPA.

**Not verified — stated plainly:**

- **No live browser was driven against the running app**, same limitation as prior phase-d/01
  sessions — this sandbox has no browser tool. The toggle's optimistic-update wiring
  (`AgentTile`'s `onToggled` callback) is verified only via `tsc`/`npm run build`, not a real
  click-through.
- **Postgres backend accessors were not exercised against a live Postgres** — `db_postgres.py`'s
  three new functions mirror `db_sqlite.py`'s signatures exactly (same pattern as every prior
  accessor pair in this file, ADR 0007) but only the SQLite path ran end-to-end this session.

**Files touched:** `agent_core/agents/registry.py` (new), `agent_monitoring/migrations/versions/0004_org_agent_settings.py`
(new), `agent_monitoring/db_sqlite.py`, `agent_monitoring/db_postgres.py`, `agent_monitoring/db.py`,
`agent_monitoring/api.py` (new `AgentSettingUpdateRequest`, `_agent_card`, three routes, enforcement
in `api_create_job`), `agent_monitoring/frontend/src/pages/Agents.tsx` (new),
`agent_monitoring/frontend/src/pages/RunList.tsx` (action query-param filter),
`agent_monitoring/frontend/src/api.ts`, `agent_monitoring/frontend/src/types.ts`,
`agent_monitoring/frontend/src/App.tsx`, `agent_monitoring/frontend/src/components/Nav.tsx`,
`agent_monitoring/frontend/src/index.css` (agent grid/tile/toggle classes).

**Docs reconciled** (per the `docs_sync` hook's section list for every edited file):
[docs/constitution/product/map/01-feature-map.md](../constitution/product/map/01-feature-map.md)
(new F17, reverse-index rows for `api.py`/`db.py`/`cli_config.py`),
[docs/constitution/product/map/02-module-graph.md](../constitution/product/map/02-module-graph.md)
(the `registry.py` edge-table carve-out),
[docs/constitution/product/map/04-data-contracts.md](../constitution/product/map/04-data-contracts.md)
(§3 `org_agent_settings` table, the Agent Registry paragraph),
[docs/architecture/05-building-block-view.md](../architecture/05-building-block-view.md) § Level 2b
(table count, page list, `api.py`/`frontend` rows), this file, and the spec's own Status line and
Review Notes (now ✅ Built) and
[docs/status/not-built.md](not-built.md) (dated update on the Product Surfaces row). Checked
`docs/architecture/03-context-and-scope.md`, `07-deployment-view.md`, `08-crosscutting-concepts.md`,
and `docs/constitution/product/guardrails.md`/`product-rules.md` — the bridge index's hits there
were substring matches on `tenant_registry.py` (an unrelated module), not this session's
`agents/registry.py`, so left unchanged.

**Decided by the user this session:** none — all decisions needed were already closed in the Mode A
session (D1–D5) and this task file; nothing came up that required a fresh call. Nothing committed
or pushed (K8 — not asked).

**Phase-d/02 is now fully complete.** Next spec per runbook.md: phase-d/03 (Actor Chain &
Attribution) — Mode A decision session first, per the runbook's "Specs 02–09" section.

## 2026-08-23 — phase-d/03, task 01 (run initiator, per-agent stamps, approval resolver, actor filter) — spec complete

**Spec:** [Actor Chain & Attribution Trail](../constitution/specs/phase-d/03-actor-chain-and-attribution/spec-plan.md).
**Task file:** [01-run-and-approval-attribution.md](../constitution/specs/phase-d/03-actor-chain-and-attribution/tasks/01-run-and-approval-attribution.md) —
all six Steps done in one session (the task file's own "Before you start" note said to stop
after step 4 only if the session ran out of room; it didn't). D1–D6 governed every choice —
no decision reopened.

**Test count before and after:** 81 passed both times (`uv run pytest`) — this task adds no
automated tests (K7, not asked).

**Steps completed:**

- **Step 1 — `initiated_by`/`resolved_by` columns, migration + accessors, both backends.**
  New revision `agent_monitoring/migrations/versions/0005_actor_attribution.py`, chained
  after `0004_org_agent_settings` — three additive nullable-text columns
  (`runs.initiated_by`, `jobs.initiated_by`, `approvals.resolved_by`), no enforced FK (D5).
  `AgentRunRecord` gained `initiated_by`; `AgentHistoryEngine.start_run` and
  `instrumentation.start_run_record` gained an `initiated_by` parameter threaded into
  `record_run_start` in both `db_sqlite.py`/`db_postgres.py`. Verified: fresh SQLite reaches
  head through `0005`; a full upgrade/downgrade round trip works.
- **Step 2 — populated from the boundary, `unknown` when absent.** **Gap found and fixed
  before this step could work at all:** `agent_monitoring/api.py::get_identity` had set
  `email=None` unconditionally on all three of its branches (`local`/`cookie`/`bearer`) since
  phase-d/01 task 02 — `identity.email`, which the spec-plan's own "Start here" section and
  this task's Before-you-start block both reference as already available, was in fact never
  populated anywhere in the codebase. Fixed by looking up `db.get_user(conn, user_id)["email"]`
  in each branch (the `local` branch already has a `users` row via `ensure_local_identity`).
  `api_create_job` now passes `identity.email or "unknown"` into `db.create_job(...,
  initiated_by=...)`; `JobWorkerPool._run_job` reads `job["initiated_by"]` back and prepends
  `--initiated-by <value>` to the subprocess argv, before the caller's own `argv`. `cli.py`
  gained a `--initiated-by` flag on `review`/`impact`/`correct`/`plan`/`build` and a
  `_resolve_initiated_by(args, repo_root)` helper: uses the flag verbatim if given, otherwise
  shells `git config user.email` in the repo root, falling back to the literal `"unknown"`
  (D1) — never a "look up the current user" call, matching the boundary-capture invariant.
  Verified directly: a job created through `POST /api/jobs` in `local` mode records
  `initiated_by="local@localhost"`; `_resolve_initiated_by` returns the git-configured email
  when set and `"unknown"` in a git-config-less temp directory.
- **Step 3 — actor stamp on result models.** `ContextBus.metadata["produced_by"]` (a
  `Dict[str, str]`, not a new Pydantic field on any of the four typed result models — task's
  own instruction against per-model special-casing), set by each of `cli.py`'s five `cmd_*`
  functions immediately after the line(s) that assign the corresponding field. Convention
  adopted: a field that is the run's own primary output is stamped with the CLI action name
  (`change_impact_report` → `"impact"` in `cmd_impact`, `"correct"`'s own `code_correction` →
  `"correct"`, `feature_plan` → `"plan"`, `feature_build` → `"build"`); a field computed as a
  supporting step toward that output is stamped with the producing sub-agent's own
  `agent_core/agents/registry.py` name instead (`product_understanding`, `past_incidents` →
  `"incident_learning"`, and `cmd_correct`'s own `change_impact_report` → `"change_impact"`,
  since there it's a supporting step toward `code_correction`, not the run's primary output).
  `cmd_review`'s real (non-dry-run) path runs only `PRReviewAgent`, which writes
  `metadata["pr_review_report"]` — not one of the six `AGENT_SECTIONS` fields — so nothing is
  stamped there; confirmed none of the five commands load a prior `ContextBus` from JSON (all
  construct one fresh), so the "don't overwrite a carried-forward stamp" caution in the task
  text never triggers for any of the five (A15 — assumption stated). Verified: a hand-built
  context with `metadata.produced_by` round-trips correctly through
  `GET /api/runs/{id}/context`.
- **Step 4 — `resolved_by` threaded through all three resolve sites.** `resolve_approval`
  (both backends) gained `resolved_by: Optional[str] = None`; `approve_approval`,
  `reject_approval`, and `_approve_patch_approval` each gained a required `resolved_by: str`
  parameter and pass it to every `resolve_approval` call they make (`_approve_patch_approval`
  has two — success and `apply_failed` branches, both threaded). The four route handlers
  (`api_approve`, `api_reject`, `ui_approve`, `ui_reject`) all pass `identity.email or
  "unknown"`. Verified with real HTTP round trips (`TestClient`, gh-call mocked out via a
  `code_correction_patch`/`code_correction_pr` approval so no real `gh` binary is needed):
  approve, reject, and the patch-approval resume path (`_approve_patch_approval`'s success
  branch) each recorded `resolved_by`; the parent run's `initiated_by` was confirmed
  unchanged after the resume (D4).
- **Step 5 — rendered on Run Detail and Approvals.** `RunDetail.tsx` shows
  `run.initiated_by ?? "unknown"` next to the started/completed timestamps; the existing
  `AGENT_SECTIONS` loop now reads `context.metadata?.produced_by?.[section.key]` and renders
  it as a small label next to the section heading when present, unlabeled otherwise (carried
  forward, not produced this run). `Approvals.tsx` and the server-rendered
  `templates/approvals.html` (task explicitly named both the SPA and the HTML template path)
  both show `resolved_by` next to `resolved_at` when an approval is resolved. `types.ts`
  gained `Run.initiated_by`/`Approval.resolved_by`.
- **Step 6 — actor filter.** `GET /api/runs` gained an optional `actor` query param,
  threaded into `db.list_runs` (`AND initiated_by = ?`/`%s`, same pattern as the existing
  `status` filter) in both backends. `RunList.tsx` gained an actor `<select>` (options sourced
  from the currently-loaded runs' distinct `initiated_by` values, not a new distinct-actors
  endpoint — task's explicit instruction) that triggers a real refetch through the new query
  param, same UX pattern the existing `status` dropdown already uses; also added an Actor
  column to the run table itself, not required by the task text but directly serving the
  spec's own Success Criteria ("every run answers who caused this without reading logs").

**Evaluation criteria verified this session, with signal** (standalone scripts against a
real `TestClient` + temp SQLite DB, not committed — K7 — plus `npx tsc --noEmit` and
`npm run build`):

- A run started through `POST /api/jobs` records `initiated_by` = the caller's
  `identity.email` — verified (`local@localhost` in `local` mode, after the `get_identity`
  fix above; without that fix this criterion could not have passed at all).
- A local `agent-cli` run with git `user.email` configured records that email in both the
  JSONL line and the `runs` row; unset records `"unknown"` — verified both cases directly
  against `instrumentation.start_run_record` and `_resolve_initiated_by`.
- `runs.initiated_by` is never an empty string or `null` where knowable — by construction,
  every call site passes `identity.email or "unknown"` / `_resolve_initiated_by`'s fallback,
  never a bare possibly-empty value.
- Approving, rejecting, and the patch-approval resume path all record `resolved_by` —
  verified for all three (see Step 4).
- `GET /api/runs/{id}/context` shows `metadata.produced_by` mapping a field name to the
  producing agent — verified with a hand-built context.
- `GET /api/runs?actor=<value>` returns only matching runs; omitting the param is unchanged —
  verified: two runs seeded with different `initiated_by`, `?actor=alice@example.com`
  returned only Alice's, the unfiltered call returned both.
- Resuming an approval never changes the parent run's `initiated_by` — verified directly
  (`record_run_complete`'s `UPDATE` was already, and remains, silent on `initiated_by`; no
  code path added touches it after `record_run_start`).
- No PR-comment write path changed (D2) — verified: `git diff --stat` touches no file under
  `agent_core/integrations/`, `agent_core/pipeline.py`, or `agent_monitoring/notifications.py`.
- No tool/action-call-level attribution added (D3) — verified: `git diff --name-only` shows
  no file under `agent_core/agents/` touched; the stamp exists only at the `cli.py` /
  `ContextBus.metadata` level.
- `uv run pytest` passes — 81 passed, confirmed above (also `npx tsc --noEmit` clean and
  `npm run build` succeeds in `agent_monitoring/frontend/`).

**Not verified — stated plainly:**

- **No live browser was driven against the running app** — same limitation as every prior
  phase-d session (no browser tool in this sandbox). The actor `<select>`'s refetch wiring
  and the per-section `produced_by` label are verified only via `tsc`/`npm run build` plus
  `TestClient`-level HTTP checks against the JSON contract, not a real click-through.
- **`db_postgres.py`'s changes were not exercised against a live Postgres** this session —
  mirror exactly `db_sqlite.py`'s signatures (same pattern every prior accessor pair in this
  file follows, ADR 0007), but only the SQLite path ran end-to-end.

**Decided by the user this session:** none — D1–D6 were already closed before this session
started (a prior, uncommitted Mode A session had already written the task file). The only
in-session finding was the `identity.email` gap above, which was a bug fix required to make
the task's own stated contract true, not a product decision.

**Files touched:** `agent_monitoring/migrations/versions/0005_actor_attribution.py` (new),
`agent_monitoring/history.py`, `agent_monitoring/instrumentation.py`,
`agent_monitoring/db_sqlite.py`, `agent_monitoring/db_postgres.py`, `agent_monitoring/api.py`,
`agent_core/orchestrator.py`, `agent_core/cli.py`,
`agent_monitoring/frontend/src/types.ts`, `agent_monitoring/frontend/src/api.ts`,
`agent_monitoring/frontend/src/pages/RunDetail.tsx`,
`agent_monitoring/frontend/src/pages/Approvals.tsx`,
`agent_monitoring/frontend/src/pages/RunList.tsx`, `agent_monitoring/templates/approvals.html`.

**Docs reconciled** (per the `docs_sync` hook's section list for every edited file):
[docs/constitution/product/map/04-data-contracts.md](../constitution/product/map/04-data-contracts.md)
§§ 2 (`metadata` keys — new `produced_by` row) and 3 (Relational schema — the three new
columns, a new paragraph documenting this spec's build), the spec's own Status line, Planned
Scope table, and Success Criteria checkboxes (now ✅ Built),
[docs/constitution/specs/README.md](../constitution/specs/README.md) (row now ✅ Built), this
file, and [docs/status/not-built.md](not-built.md) (dated append-note on the Product Surfaces
row). Checked `docs/architecture/05-building-block-view.md` § Level 2a/2b,
`docs/architecture/08-crosscutting-concepts.md` §§ Run history and audit trail / Job
orchestration, `docs/constitution/product/map/01-feature-map.md` §§ F4/F8/F10, `map/02-module-graph.md`
§§ Layers/Edge table/fan-in, `docs/constitution/product/guardrails.md` § Always Do, and
`docs/status/backend-ui.md` — none named a concrete fact (a count, a signature, a "not built"
claim) this session's additive columns and threaded parameters made false, and the
`docs_sync` hook did not point at `backend-ui.md` for any file this session touched, so all
left unchanged.

**Phase-d/03 is now fully complete.** Next spec per runbook.md: phase-d/04 (Workspace Shell &
Navigation) — Mode A decision session first, per the runbook's "Specs 02–09" section (only
D3/D4 remain open there per the phase-d/01 task 03 entry above).

## 2026-08-23 — phase-d/04 Mode A: decisions closed, task files written

D1 (server-rendered pages), D3 (`session` entity), D4 (org switcher) — the three genuinely open
local decisions left after the roots and the earlier D2/D5/D6/D7 pass — were closed with the user.
D1 resolved to **retire, SPA only**, recorded as [ADR 0021](../decisions/0021-retire-server-rendered-ui-spa-only.md)
(with an amendment note added to [ADR 0008](../decisions/0008-local-first-distribution-via-claude-code-plugin.md),
narrowing but not superseding its local-first guarantee for the agent platform itself). D3 resolved
to **reserve `session` as a first-class entity now**, no UI until spec 09. D4 resolved to **org
switcher in the shell**, matching spec 01's existing multi-org membership model. Spec plan's Status
line flipped to "decisions closed"; a **Start here** section added. Two `tasks/` files written,
split like spec 01's task 01 (backend plumbing, then the dependent frontend rebuild) because task
02's frontend scope is comparably large to spec 03's single task: `01-org-switch-route-and-retire-
server-pages.md` (backend only) and `02-entity-model-nav-and-shared-states.md` (frontend shell,
depends on 01). Writing task 01 surfaced that D4 isn't satisfiable by a URL change alone —
`identity.org_id` is baked into the session cookie/PAT at mint time — so the spec plan's API
Contract was amended from "no new routes" to name the one route this requires
(`POST /api/session/switch-org`).

## 2026-08-23 — phase-d/04 task 01: org-switch route & server-page retirement — Steps 1–5 done, verified

**Test baseline before this session's edits: `uv run pytest` → 81 passed** (matches the count the
spec's Start here section names).

- **Step 1 — `POST /api/session/switch-org`.** New route in `agent_monitoring/api.py`, placed after
  `api_update_org`. Rejects (`403`) unless `identity.auth_source == "cookie"` — a bearer PAT is
  already minted per-org (phase-d/07's model) and `local` mode has exactly one org, so both are
  out of scope by construction, not silently no-op'd. Reuses `_require_org_membership` (404 for a
  nonexistent org, 403 for one the caller isn't a member of) before minting anything. Re-mints both
  the session and CSRF cookies the same way `auth_callback` does at first sign-in. A shared
  `_me_payload(conn, identity, org_id=None)` helper was factored out of `api_me` so the switch
  route's response body and `GET /api/me`'s are the same representation, not two.
- **Steps 2–4 — server-rendered pages retired.** Deleted `GET /`, `GET /runs/{run_id}`,
  `GET /approvals`, `POST /ui/approvals/{id}/approve|reject` and their now-dead
  `require_csrf_form` dependency; deleted `agent_monitoring/templates/` (all four `.html` files)
  and the `Jinja2Templates` setup/import/`TEMPLATES_DIR` constant. `GET /` now
  `RedirectResponse(url="/app")`. Also dropped the now-dead `agent_monitoring = ["templates/*.html"]`
  package-data line from `pyproject.toml`, and corrected a stale comment on the SPA mount block
  that still described the retired "rollback path" reasoning.
- **Step 5 — docs reconciliation.** `docs/status/backend-ui.md` (new dated entry — every earlier
  entry describing the Jinja2 UI is now stale, not rewritten, per the append-only convention) and
  `docs/constitution/product/map/05-surface-map.md` § *Web UI — SPA only* (renamed from *Server-
  rendered UI and SPA*) updated. `docs/architecture/05-building-block-view.md`'s `agent_monitoring/`
  tree and the `api.py`/`frontend/src/` table rows updated (`docs_sync` hook's flagged set); the
  other three flagged sections (`03-context-and-scope.md`, `07-deployment-view.md`,
  `08-crosscutting-concepts.md`) don't name the retired routes specifically and needed no edit.

**Test suite update, not part of the task's numbered steps but required by the deletion:** six
`test_ui_*` tests in `tests/agent_monitoring/test_api.py` exercised the now-deleted routes and were
removed (dead tests for deleted functionality, not new test authorship — K7 doesn't apply to
deleting coverage for code that no longer exists). No replacement test was added for the new
`switch-org` route or the `/` redirect, per K7 (adding tests needs asking first) and this repo's
standing preference for ad-hoc verification scripts over committed tests when the task itself
doesn't call for new coverage.

**Evaluation criteria verified this session, with signal** (a standalone script, not committed —
K7 — built on a hand-minted `hosted`-mode session cookie, no real IdP needed, same approach task
03's session used for its hosted-mode checks):

- `GET /` redirects to `/app` (307); `GET /runs/nope` and `GET /approvals` (no `/api` prefix) both
  404 — the routes are gone, not just unlinked.
- `agent_monitoring/templates/` no longer exists; `grep -r Jinja2Templates agent_monitoring/`
  returns nothing.
- A cookie session for a user in two orgs: `POST /api/session/switch-org` to the second org returns
  `200`, the **new** cookie decodes to the second org's id (`auth.decode_session_token`), and a
  subsequent `GET /api/me` with the new cookie confirms it.
- The same call to an org the caller isn't a member of → `403`; to a nonexistent org id → `404`;
  missing `X-CSRF-Token` → `403`; called with a bearer PAT (fresh client, no session cookie in the
  jar) → `403` naming that PATs don't switch this way; called in `local` mode → `403`.

**Test count after this session: `uv run pytest` → 74 passed** (81 baseline − 6 dead UI tests
removed − 1 net, since one `test_ui_run_detail_missing_404` coincidentally still passed against the
new 404 before removal; 81 − 7 removed = 74, matches exactly).

**Not started this session:** task 02 (frontend shell — `/orgs/:orgId/...` routing, four-location
nav, org switcher UI, shared loading/empty states, pending-work badge, extension-rule doc links).
Task 01's own "session split" note names this as the natural stopping point — task 02 is a separate,
comparably-sized frontend session that depends on this one's route existing. **Next session starts
at task 02**, `docs/constitution/specs/phase-d/04-workspace-shell-and-navigation/tasks/02-entity-
model-nav-and-shared-states.md`, starting with its own ⚠️ Before-you-start block and re-checking the
`uv run pytest` baseline (74) plus `npx tsc --noEmit`/`npm run build` in `frontend/`.

## 2026-08-23 — phase-d/04 task 02: entity model, four-location nav, org-scoped routes & shared states — Steps 1–6 done, verified; spec 04 complete

**Test baseline before this session's edits: `uv run pytest` → 74 passed** (matches task 01's
close-out count exactly).

- **Step 1 — entity model.** `Session` (id, run_id, created_at — placeholder per D3) added to
  `types.ts`; no other new types needed, per the task's own note that `Run`/`Approval`/`AgentCard`/
  `Org`/`OrgMember` already match the model closely enough.
- **Step 2 — org-scoped routes.** `App.tsx` restructured: `/` redirects to `/orgs/{me.org_id}/`; a
  new `/orgs/:orgId` layout route (`OrgShell`) wraps `index` (Dashboard/Activity), `runs`,
  `runs/:runId`, `approvals`, `agents`, `agents/:name`, `settings`, and `sessions/:sessionId`
  (placeholder, no backing route). `OrgShell` compares the URL's `:orgId` to `identity.org_id` on
  mount; on mismatch it calls the new `api.ts::switchOrg` (task 01's `POST /api/session/switch-org`)
  and, on success, does a **full reload** to `/app/orgs/{orgId}/` rather than an in-place refetch
  (Before-you-start #5's explicit guidance) — the same reload path the nav switcher (step 3) uses.
  A 403 from the switch renders `ErrorState`, not a blank page. Every internal link that named an
  entity (`RunList` → `RunDetail`, `Agents`/`AgentDetailPage` → runs/agents) now carries the current
  `:orgId`.
- **Step 3 — nav restructure + org switcher.** `Nav.tsx` rebuilt to exactly four `NavLink`s (Inbox →
  `/approvals`, Activity → index, Agents, Settings), replacing the old five flat links
  (Dashboard/Runs/Approvals/Agents/Settings — Dashboard and Runs both fold under Activity, matching
  Before-you-start #4; no component file was renamed). The org name display becomes a `<select>`
  when `identity.orgs.length > 1` (plain text for the single-org case, confirmed live in local
  mode), calling `switchOrg` on change and reloading to the new org's root on success.
- **Step 4 — shared states.** New `components/Loading.tsx` and `components/EmptyState.tsx`
  (message-prop `<p>`s reusing the existing `.empty-state`/new `.loading-state` CSS classes); wired
  into every inline `"Loading…"`/ad-hoc empty-list string across `Dashboard`, `RunList`,
  `RunDetail`, `Approvals`, `Agents` (both the list and detail views), and `Settings` (all three
  data-backed sections) — including table-embedded rows (`<td><Loading/></td>` etc.), which the
  Before-you-start block didn't name individually but the eval criterion's grep covers. Also fixed
  `Settings.tsx`'s `CreateOrgControl` copy, which still said "there's no way to switch into it
  yet — org switching isn't built"; it now points at the nav switcher this session added.
  `ErrorState.tsx` itself was not touched, per the task's explicit instruction.
- **Step 5 — pending-work badge.** `Nav.tsx` fetches `GET /api/stats` independently (re-fetched on
  `identity.org_id` change) and renders `stats.pending_approvals` as a `.nav-badge` count on the
  Inbox link; `0`/absent renders no badge (`!!pendingApprovals &&` guard), verified live with zero
  approvals. No new backend field — reuses the existing org-scoped `pending_approvals`.
- **Step 6 — extension rule pointer.** The rule text itself already lived in the spec plan's
  Contracts section (written when the decisions closed). Added a one-line "Where this screen goes"
  pointer, naming Inbox/Activity per each spec's own shape, to the three not-yet-scheduled Phase
  2–4 specs that explicitly raise a screen-placement question:
  [phase-2/04](../constitution/specs/phase-2/04-spec-approval-ui/spec-plan.md) (Inbox, a
  `feature_spec` approval type), [phase-3/04](../constitution/specs/phase-3/04-frontend-error-digest/spec-plan.md)
  and [phase-4/01](../constitution/specs/phase-4/01-architecture-compliance-audit/spec-plan.md)
  (Activity, since a digest/report isn't a decision — their own shared "inbox vs. own surface"
  open question is unaffected, just now scoped to stay inside the four locations).

**Evaluation criteria verified this session, with signal** (a temporary local-mode server —
`agent_monitoring/api.py::create_app`, not committed, scratch DB — plus headless
`google-chrome --dump-dom`, since no browser-automation tool was available in this environment):

- Every route rendered its existing page content at the new `/orgs/:orgId/...` shape: `/`,
  `/orgs/local/`, `/orgs/local/runs`, `/orgs/local/approvals`, `/orgs/local/agents`,
  `/orgs/local/agents/pr_review`, `/orgs/local/settings`, `/orgs/local/sessions/abc` (placeholder)
  all confirmed via rendered DOM.
- `/orgs/nope` (not a member) renders `ErrorState`'s 403 view (`<h2>You don't have access</h2>`),
  not a blank page — confirmed live, exercising `OrgShell`'s switch-then-403 path end to end.
- `grep -c "<NavLink" Nav.tsx` → 4.
- `grep -rn "Loading…\|empty-state\">"` over `pages/`/`components/` (excluding the two new shared
  components) → no matches.
- Zero-pending-approvals renders no Inbox badge, confirmed live.
- `npx tsc --noEmit` and `npm run build` (frontend/) both clean.
- `uv run pytest` → **74 passed**, unchanged (no backend code touched this session).

**Not verified this session, stated explicitly:**
- The org-switch **success** path (switching to a second org one *is* a member of) and the org
  switcher `<select>`'s live rendering with 2+ orgs — local mode has exactly one org by
  construction, and standing up hosted mode (OIDC) plus a multi-org membership fixture was out of
  reach with the tools available this session. Verified by code review and `tsc`/build only; the
  single-org branch (no `<select>`, plain org name) was confirmed live.
- The IDE status bar showing the same pending-work count — `vscode_extension/` has no HTTP client
  yet ([spec 07](../constitution/specs/phase-d/07-vscode-surface-parity/spec-plan.md)), matching
  what task 02's own Before-you-start block already named as out of reach this session.

**Docs reconciled** (`docs_sync` hook's flagged set plus the spec's own close-out requirements):
`docs/constitution/product/map/05-surface-map.md` § *Web UI* (new subsection on the SPA's
client-side routing shape) and `docs/constitution/product/map/04-data-contracts.md` (corrected a
now-false sentence claiming Settings still sat behind a flat nav). Task 02's own Evaluation
Criteria checkboxes and the spec plan's Status line (→ built) and Success Criteria were updated in
place. `docs/constitution/specs/README.md`'s phase-d/04 row flipped to built.

**Stray issue caught and reverted, not part of this task's diff:** an earlier attempt to stand up
the verification server with `db_path=None` wrote migration state into the repo's real
`data/agent_monitoring.db` before the script was corrected to use a scratch path; `git checkout --
data/agent_monitoring.db` reverted it before anything was staged.

**Next session:** phase-d/01, 02, 03, and 04 are now all built. 05–09 are still forward specs with
no decisions closed and no task files (Mode A). The next spec session should close decisions for
one of those (start with whichever the direction-wedge log names next) or pick up a Mode B task
elsewhere in the repo if one exists.

### Phase D spec 06 — task 01, Step 1 only (2026-08-23)

**Mode A (decisions) completed first, same session:** all six decisions closed (D1 already resolved;
D2–D6 closed this session), [ADR 0022](../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)
written (D5 narrows root decision R3 for the Feature Dossier ratification flow only), spec-plan.md
rewritten (Status → decisions closed), `decisions-required.md` and `direction-wedge.md` updated,
`tasks/01` and `tasks/02` written. See `direction-wedge.md`'s own 2026-08-23 entry for the full D2–D6
text and D5's scope (which sections/personas are in play).

**Mode B started on `tasks/01`, Step 1 only** — the ephemeral-clone-and-index mechanism, deliberately
stopped there rather than continuing into Steps 2–6 this session, because Step 1 surfaced two real
findings that changed the task file mid-implementation (Spec Lock: stop, ask, update spec — done both
times, both confirmed by the user before proceeding):

1. **`agent-cli deploy`/`bootstrap_repo.py` turned out to be Phase 0's guinea-pig test-fixture
   pipeline, not general onboarding** — it forks the target repo to the *operator's own* GitHub
   account, hardcodes a specific developer's git identity into commits, and deliberately injects a
   synthetic breaking change. None of that is reusable for onboarding a real connected org's repo.
   What *is* reusable, unchanged: `generate_codebase_map()` and `generate_product_constitution()`
   (`bootstrap_repo.py`), already generic over a plain `clone_dir`. Corrected spec-plan.md's
   Contracts section and task 01's Before-you-start #1 to say so before writing any code.
2. **`codebase-memory-mcp` has no per-invocation DB-path flag** — D2's "isolated per-run instance" is
   achieved by overriding `$HOME` for the subprocess (confirmed via `strings` on the installed
   binary, then live). A further live-only finding: a fresh override `$HOME` fails `list_projects`
   hard ("cannot read cache directory") because the binary doesn't create
   `$HOME/.cache/codebase-memory-mcp` itself — fixed by having `run_tool()` pre-create that directory
   whenever `home_override` is set.

**Built and verified this session, with real signal (not self-report):**
- `scripts/codebase_memory_to_codebase_map.py`: `--home-override` flag; `run_tool`/`find_project`/
  `rows`/`build_map`/`main()` all thread it through; the server-liveness guard is skipped when it's
  set (a fresh override `$HOME` provably has no live server holding its DB open).
- `scripts/bootstrap_repo.py::generate_codebase_map()` gained an optional `home_override` passthrough
  — its own Phase-0 caller (`main()`) never sets it, unchanged behavior confirmed by inspection (not
  re-run live this session — no code path changed for the no-override case beyond an added `if`).
- New `agent_core/agents/onboarding.py::RepoOnboarder` — plain `git clone --depth 1` (no fork), calls
  the map script with an isolated `$HOME`, returns map summary + full JSON, deletes both temp dirs in
  `finally` (win or fail).
- New `agent-cli onboard-repo --repo-url <url> [--scan-root]` (`cli.py::cmd_onboard_repo`).
- **Live end-to-end run against the real binary** (background job, ~1 min): a 1-file local repo
  cloned, indexed under an isolated temp `$HOME`, `codebase-map.json` produced correctly (1 file, 0
  edges/endpoints/entities — correct for the fixture); confirmed after the run that the temp `$HOME`'s
  `.cache/codebase-memory-mcp/*.db` held the project and the **real** `$HOME`'s `list_projects` never
  saw it — D2's isolation claim is not just plausible, it's demonstrated.
- `tests/agent_core/test_onboarding.py` (3 tests, user confirmed adding tests was OK per K7 before
  writing them): clone→map→cleanup happy path, cleanup-on-failure, clone-failure error path. All
  mocked at the `_generate_map` boundary (fast, no binary/network dependency) — the binary-level
  claim above was verified separately, live, not by these tests.
- `uv run pytest`: **74 → 77 passed** (74 inherited from spec 04's close-out, +3 new).

**Docs reconciled this checkpoint** (docs_sync hook's flagged set, the parts actually touched by this
step): `docs/constitution/product/map/04-data-contracts.md` §6 (`--home-override` mechanism, the
cache-dir caveat), `docs/constitution/product/map/01-feature-map.md` (new F7b row, marked 🟡
in-progress — only Step 1 exists). Not yet touched: `05-surface-map.md`, `02-module-graph.md`,
`knowledge-architecture.md`, `product-rules.md`, `skills-handbook.md` §S7, and the architecture docs
docs_sync also flagged for `cli.py` — deferred to this task's own close-out once Steps 2–6 land,
matching how spec 04's session reconciled once at the end rather than per-step; flagging here so it
isn't lost.

**Not done, stated plainly:** `tasks/01` Steps 2–6 (onboarding API route + job wiring, per-step
progress persistence + new Alembic revision, checklist endpoint, connect/checklist UI, product-rules
bootstrap UI) and all of `tasks/02` (the Feature Dossier/ratification flow, D5/D6, ADR 0022's actual
build-out). This was one checkpoint of a ten-step, two-task-file spec — stopped here deliberately
rather than pushing further steps through unverified in the same sitting (CLAUDE.md §2.3: "verify
each checkpoint... do not start the next step until the current one's criteria are met").

**Next session starts at:** `tasks/01` Step 2 (`POST /api/orgs/{id}/repos/{repo_id}/onboard` calling
`enqueue_job(action="onboard-repo", ...)`) — `JobWorkerPool._run_job` already runs arbitrary
`agent-cli` subcommands as jobs (`agent_core/orchestrator.py:203`), so this should be a small route,
not new orchestrator machinery. Re-check the Alembic chain (currently ends at
`0005_actor_attribution`) before adding the per-step-progress migration in Step 3.
