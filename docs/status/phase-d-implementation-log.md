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
