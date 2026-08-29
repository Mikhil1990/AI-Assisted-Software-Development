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

### Phase D spec 06 — task 01 Steps 2–6, task complete (2026-08-24)

**Test baseline before this session's edits:** `uv run pytest` → **77 passed**, matching the prior
session's Step-1 close-out exactly (`uv sync --extra dev --extra monitoring` re-run first).

**Steps done and verified, with real signal:**

- **Step 2 — per-step onboarding state.** New Alembic revision `0006_onboarding_state.py`
  (`down_revision = 0005_actor_attribution`) adds two nullable text columns to
  `repo_connections`: `onboarding_state` (one JSON blob — `{"status", "steps": {name:
  {"status", "error"?, ...counts}}}` — matching `context_snapshots.context_json`'s existing
  structured-JSON-in-a-text-column convention rather than a column per checklist step, per
  Before-you-start #4's either/or) and `product_rules_override` (a user-accepted starter
  `product-rules.md` body — see Step 5). `update_repo_connection_onboarding_state` and
  `set_repo_connection_product_rules_override` added to `db_sqlite.py`, `db_postgres.py`
  (identical signatures, A7), and re-exported from `db.py`'s router. Verified: migrating a scratch
  DB from `0005` prints `... -> 0006_onboarding_state` and `PRAGMA table_info(repo_connections)`
  shows both new columns.
- **Step 1 extended — `RepoOnboarder`/`cmd_onboard_repo` now report progress and consume the
  override.** `RepoOnboarder.run()` gained an `on_progress(step, status, detail)` callback, called
  after each of `repo_reachable` / `map_built` (with file/edge/endpoint/entity counts) /
  `product_rules` (`found: bool` — no LLM call, just an existence check on
  `constitution/product/product-rules.md` in the ephemeral clone) / `docs_bridge` (now also runs
  `agent_core.context.docs_bridge.build_index()` against the clone — closing Planned Scope item 4,
  "docs bridge indexed" was previously a separate manual `agent-cli index-docs` step). A
  `product_rules_override` param, when set, is written into the clone at
  `constitution/product/product-rules.md` **before** map generation. `cmd_onboard_repo` gained
  `--org-id`/`--connection-id`/`--initiated-by` args (the last needed because `JobWorkerPool._run_job`
  always appends `--initiated-by` when a job has one, and the subparser would otherwise reject the
  unrecognized flag); when both org/connection are set it persists `on_progress` calls to
  `repo_connections.onboarding_state` via `monitoring_db` (already imported at module level in
  `cli.py`, same pattern `start_run_record`/`finish_run_record` use) and reads
  `product_rules_override` from the connection row before starting. The 3 existing
  `tests/agent_core/test_onboarding.py` tests (mocked at the `_generate_map` boundary) still pass
  unmodified — `docs_bridge.build_index()` against a doc-root-less fixture just returns zero counts.
- **Step 2 (API) — `POST /api/orgs/{id}/repos/{repo_id}/onboard`.** Membership-checked like every
  other `/api/orgs/{org_id}/...` route (`_require_org_membership`), 404s on an unknown repo,
  enqueues `action="onboard-repo"` with `argv=["--repo-url", ..., "--scan-root", "src", "--org-id",
  ..., "--connection-id", ...]`, `initiated_by=identity.email`. Reused for re-onboarding/reindexing
  (D6) — same endpoint, idempotent, no separate route.
- **Step 4 (in task numbering, done alongside Step 2) — `GET .../onboarding`.** Reads
  `repo_connections.onboarding_state`, returns `{repo_id, status, steps, error,
  has_product_rules_override}`; `{"status": "not_started", "steps": {}}` when the column is still
  null (never onboarded). 404 on an unknown repo, matching the create/delete routes' precedent.
- **Step 5 — Connect + checklist UI.** The "Connect a repo" form already existed
  (`Settings.tsx::ReposSection`, spec 01) — this step added an `OnboardingPanel` under each repo row:
  an "Onboard"/"Re-index" button (label switches once `checklist.status !== "not_started"`), a
  checklist (`☑`/`☐`/`⚠️` per step with counts/errors via `stepIcon`/`stepDetail`), and 2-second
  polling (`setInterval`, cleared on unmount and once `status` leaves `"running"`) against `GET
  .../onboarding`. New `types.ts::OnboardingStep`/`OnboardingChecklist`, new `api.ts::startOnboarding`/
  `fetchOnboarding`/`productRulesAction`.
- **Step 6 — Product-rules bootstrap UI.** When `product_rules.found === false` and no override is
  already queued, the panel offers "start from a template" (`POST .../product-rules {action:
  "template"}` — seeds `product_rules_override` with a static, non-LLM-generated 7-section starter
  Markdown constant, `STARTER_PRODUCT_RULES_TEMPLATE` in `api.py`; deliberately **not**
  `bootstrap_repo.py::generate_product_constitution`, which is LLM-backed, slower, and
  network-dependent — wrong shape for a synchronous UI action) or "skip" (`{action: "skip"}` — clears
  any pending override, recorded implicitly by its absence, never blocking either way).

**Evaluation criteria verified this session, with real signal (a standalone script, not committed —
K7 — plus a live `agent-cli serve` process against a scratch DB and a real tiny git fixture repo,
`google-chrome --headless --dump-dom` for the UI, same tooling approach prior Phase D sessions used):**

- Migrating a fresh scratch DB reaches `0006_onboarding_state` cleanly; `repo_connections` gains both
  new columns.
- End-to-end via the real FastAPI app + a real `agent-cli onboard-repo` subprocess (not mocked): `POST
  .../onboard` returns a job whose `argv` matches the route's construction; running that exact `argv`
  through the CLI leaves `GET .../onboarding` reporting `status: "succeeded"` with all four steps
  `"done"` and real counts (`files: 1`, `docs_indexed: 0` for a repo with no `constitution/`/`docs/`/
  `incidents/` root — correctly zero, not an error).
- A repo with no `product-rules.md` completes onboarding (`status: "succeeded"`, not blocked) with
  `product_rules: {found: false}` — the "degrade, don't block" contract holds all the way through the
  job, not just at the `ProductRules` read-path level.
- `POST .../product-rules {action: "template"}` sets `has_product_rules_override: true`; the
  **next** `agent-cli onboard-repo` run (same repo) writes the starter file into the fresh ephemeral
  clone before map generation, and that run's checklist correctly flips `product_rules.found` to
  `true` — confirms the override survives across separate ephemeral-clone runs via the DB column, as
  designed (there's no durable clone to have written it into directly).
- `POST .../product-rules {action: "skip"}` clears the override (verified via a follow-up `GET
  .../onboarding` → `has_product_rules_override: false`).
- 404s confirmed on both `POST .../onboard` and `GET .../onboarding` for a nonexistent repo id.
- `agent-cli deploy` (Phase 0's command) — confirmed **untouched** via `git diff`: zero lines changed
  in `cmd_deploy`, `DeploymentAgent`, or `bootstrap_repo.py`'s fork/commit/breaking-change functions.
  A live fork run needs `gh`/GitHub write credentials not available in this environment (same
  constraint the Step 1 session noted for its own verification).
- Frontend: `npx tsc --noEmit` and `npm run build` (`agent_monitoring/frontend/`) both clean.
  `google-chrome --headless --dump-dom` against a live local-mode server rendered the checklist
  exactly as built — `☑ Repository reachable`, `☑ Codebase map built — 2 file(s), 0 edge(s), 0
  endpoint(s), 0 entities`, `☑ Product rules — found`, `☑ Docs bridge indexed — 1 doc(s), 7
  section(s), 0 link(s)` for an already-onboarded repo, and a bare "Onboard" button with no checklist
  for a freshly-connected, not-yet-onboarded one.
- `uv run pytest` → **77 passed**, unchanged (no new tests — not asked this session, K7; the 3
  existing `test_onboarding.py` tests still pass against the extended `RepoOnboarder`).

**Pre-existing, unrelated issue surfaced during frontend live verification, not fixed:**
`agent_monitoring/db_sqlite.py::init_db()` calls `alembic.command.upgrade(cfg, "head")` on **every**
`get_connection()`, not just the first — and this is not thread-safe: two concurrent requests in the
same `agent-cli serve` process can both enter alembic's `EnvironmentContext` at once, and one raises
`KeyError` in `alembic/util/langhelpers.py::_remove_proxy`, surfacing as an HTTP 500. First noticed
because the new checklist UI fires one `GET .../onboarding` per connected-repo row on page load
(genuinely concurrent); reproduced against an **existing, unrelated** route to confirm it predates
this task — `for i in 1..5; do curl .../api/orgs/local/members & done` reliably 500s some of the
five. Not fixed here: no seam this task owns, and the fix (e.g. a module-level lock around the
`init_db`/upgrade call, or upgrading once at process start instead of per-connection) is a
`db_sqlite.py`/`db_postgres.py`-wide change outside this task's diff. Worth a follow-up `/tech-change`
or its own small spec.

**Docs reconciled this session** (`docs_sync` hook's flagged set across all files touched, plus this
task's own close-out requirements): `docs/constitution/product/map/01-feature-map.md` (F7b flipped
🟡→✅, UI row added, re-indexing caveat named), `04-data-contracts.md` §3 (`onboarding_state`/
`product_rules_override` columns), `05-surface-map.md` (three new routes in the JSON API table, new
"Onboarding checklist" paragraph under the SPA section), `docs/status/backend-ui.md` (dated entry).
Task 01's own file: progress note flipped to "done", all 7 Evaluation Criteria checked with
verification notes, the pre-existing alembic issue flagged inline. Spec-plan.md: Start here now
points at task 02, Planned Scope items 1/2/3/4/6 flipped to ✅ (item 7 to 🟡 — reindex trigger exists,
staleness detection doesn't), Implementation Plan steps 1–5 struck through as done, and the Success
Criteria list's stale "web path calls the same onboarding code as `agent-cli deploy`" bullet corrected
to what Step 1's own Before-you-start findings already established (reuses the same *generic
functions* `deploy` also calls, not `deploy`'s pipeline itself) — the old wording was never updated
after that finding closed, `docs/constitution/specs/README.md`'s phase-d/06 row flipped to 🟡 Partial.

**Nothing new decided this session** — task 01 executed the six Verified Decisions (D1–D4, D6) closed
in the 2026-08-23 session; no new ADR or Verified Decision was needed.

**Next session starts at:** `tasks/02` — the Feature Dossier / ratification flow (D5, [ADR
0022](../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md)):
`approvals.persona`/`decided_by` schema extension + three new gate types (Implementation Plan step
6), dossier open + six-agent sequencing (`agent_core/orchestrator.py`, `agent_monitoring/api.py`,
step 7), and the dossier/ratification UI (step 8). Re-check the `uv run pytest` baseline (77) and
`npx tsc --noEmit`/`npm run build` before starting. Read `tasks/02-feature-dossier-and-ratification.md`'s
own ⚠️ Before-you-start block first — this is a materially different kind of work (persona gating,
agent sequencing) from task 01's job/checklist plumbing, and per this spec's own Review Notes, watch
that persona gating stays confined to the five new/extended gate types this spec names, never
spreading to any other Phase D route or screen (R3 holds everywhere else).

---

## 2026-08-24 — tasks/02 Steps 1–6 (Feature Dossier backend: schema, sequencing job, persona gates)

Per the user's requested split (this task's 10 steps clearly exceed one sitting, similar in size to
task 01), this session built the **backend half**: Steps 1–6. Steps 7–10 (dossier/ratification UI,
webhook-triggered re-index, staleness indicator, next-steps handoffs) are the next session.

**Steps completed, all verified live (not self-reported):**

- **Step 1 — migration `0007_dossier_persona_gates`** (chained after `0006_onboarding_state`):
  `approvals.persona` (nullable text) and a new `dossiers` table (`id`, `tenant_id`,
  `repo_connection_id`, `pr_url`, `status`, `primary_run_id` → `runs`, `sections_json`,
  `claims_json`, `opened_at`, `closed_at`). Verified: `uv run python -c "db.get_connection()"`
  applies cleanly from a fresh DB through `0007` (alembic log inspected), and downgrades cleanly.
- **Step 2 — DB CRUD**, mirrored in `db_sqlite.py`/`db_postgres.py`/`db.py`'s router:
  `create_dossier`, `get_dossier`, `get_dossier_by_run_id`, `set_dossier_primary_run_id`,
  `update_dossier_sections`, `update_dossier_claims`, `close_dossier`; `create_approval` gained an
  optional `persona` parameter (both backends, default `None` — no existing caller's behavior
  changed). Verified: a standalone smoke script exercised every function against a real SQLite file.
- **Step 3 — `POST /api/orgs/{id}/repos/{repo_id}/dossiers`**: creates the `dossiers` row and
  enqueues `agent-cli open-dossier` as an Orchestrator v1 job (mirrors task 01's `onboard-repo`
  pattern exactly). New CLI command `agent_core/cli.py::cmd_open_dossier` does the real work:
  ephemeral-clones the repo (reuses `RepoOnboarder`'s clone/map-generation methods — no second
  onboarding implementation), always runs `ProductUnderstandingAgent` (deterministic, no LLM call —
  safe even with zero modified files), and — only when `--pr-url` is given — runs
  `IncidentLearningAgent` + `ChangeImpactAnalysisAgent` against the PR's diff, the *exact* sequence
  `cmd_impact` already runs (traced `agent_core/cli.py:231-303` before writing this, per
  Before-you-start #6). Feature Build is **never re-invoked**: section 10's evidence is a best-effort
  lookup (`action='build'`, matching `pr_number`, `status='succeeded'`) against existing `runs` rows,
  since Feature Build's own entry point (`cmd_build`) requires an approved Task File and belongs to
  the normal six-agent loop, not dossier-open. Verified: `agent-cli open-dossier --repo-url
  file://<this repo> --scan-root agent_core --org-id org1 --dossier-id d1` (no `--pr-url`) run
  directly against a real local clone — produced sections `{"01": "pending_review", "03":
  "pending_review", "12": "pending_review", "11": "waiting_for_pr", "10": "waiting_for_pr"}` and
  created the `feature_scope`/`feature_spec` approvals with the right personas, confirmed by
  querying the resulting SQLite file directly. **Not verified against a real GitHub PR** — no
  `gh`/GitHub write credentials in this environment (same constraint task 01's session noted).
- **Step 4 — `GET /api/dossiers/{id}`**: returns the dossier row plus parsed `sections`/`claims` and
  the `approvals` rows matching its `primary_run_id`.
- **Step 5 — `POST /api/dossiers/{id}/claim`**: self-service (`{persona}` → `identity.user_id`);
  409 if claimed by someone else, no-op (200) if re-claimed by the same user.
- **Step 6 — gate wiring**: `approve_approval`/`reject_approval` branch on the three new types
  (`feature_scope`/`feature_spec`/`test_coverage`) via new helpers `_approve_dossier_gate`/
  `_reject_dossier_gate`, gated by `_require_persona_claim` (raises `DossierGateForbidden` → HTTP
  403, mapped in both `api_approve`/`api_reject`). `code_correction_pr`'s two `create_approval` call
  sites (`agent_core/cli.py`, `agent_monitoring/api.py`) now pass `persona="tech_lead"`.
  **One addition beyond the task's literal Steps list**, confirmed with the user before building
  (see *Decided this session* below): sections 11/12 have no `approvals`-row gate named anywhere in
  the task text, so they ratify via a new `POST /api/dossiers/{id}/sections/{11,12}/ratify` —
  persona-claim-gated, no blocking queue row, per D5's own distinction for Domain Expert.

**Verified live via the full FastAPI `TestClient` app** (`create_app`, `enable_worker_pool=False`,
manually seeding a real `runs` row via `start_run_record` to satisfy `approvals.tenant_id`'s
NOT NULL — a fake `run_id` fails that constraint, which is correct behavior, not a bug):
open → get → claim → approve-before-claim (403) → claim → approve-after-claim (200) → ratify 12
unclaimed (403) → claim → ratify (200) → ratify 11 → approve `test_coverage` → all five sections
`ratified` → closing `feature_scope` gate auto-created → approved → `dossier.status == "closed"`.
Also verified: two different personas claimed by the same (local-mode) user both succeed; 404s on a
nonexistent repo/dossier; `grep -rn '"persona"' agent_monitoring/api.py agent_core/cli.py` confirms
the check is confined to the dossier claim/ratify/gate-approval paths (R3 holds everywhere else).

**Bug found and fixed during verification:** the closing `feature_scope` approval could be resolved
*before* the opening one — `_maybe_open_closing_gate` created it correctly once 03/11/12/10 were all
ratified, but `_approve_dossier_gate`'s own logic ("is section 01 already ratified, or is this the
closing gate") didn't check whether the *opening* gate had actually been resolved, so approving the
newer (closing) gate first flipped section 01 to ratified via the wrong branch instead of closing the
dossier. Fixed: `_maybe_open_closing_gate` now also requires the existing `feature_scope` approval to
be non-`pending` before creating a second one.

**Pre-existing, unrelated issue re-encountered, still not fixed:** running the job through the real
HTTP job queue (`enable_worker_pool=True`) reproduces the exact `db_sqlite.py::init_db()` concurrency
bug task 01's session flagged — the dispatcher thread's `get_connection()` races another thread's
Alembic upgrade and crashes with `KeyError: 'script'`. Confirmed this is the same bug, not a new one,
by reproducing it against the pre-existing `open-dossier` job path the same way task 01 reproduced it
against `GET /api/orgs/{id}/members`. Still not this task's seam to fix.

**Decided this session (not previously specified):** section 11 (Tech Lead) and section 12 (Domain
Expert) ratify via a plain persona-claim-gated status flip, not a `code_correction_pr`-typed
approval — asked the user directly rather than guessing, since reusing `code_correction_pr` (which
approval-model.md documents as "`gh pr merge`") for an unrelated ratification action risked exactly
the R3-creep the spec's own Review Notes warn against. Recorded in `tasks/02`'s own text (not a new
ADR — this is an implementation-shape clarification of D5, not a new product decision).

**Test count:** 77 before, 77 after (unchanged — no new tests written, not asked this session, K7).

**Files touched:** `agent_monitoring/migrations/versions/0007_dossier_persona_gates.py` (new),
`agent_monitoring/db_sqlite.py`, `agent_monitoring/db_postgres.py`, `agent_monitoring/db.py`,
`agent_core/cli.py`, `agent_monitoring/api.py`. **Docs reconciled:**
`docs/constitution/product/map/01-feature-map.md` (new F7c row, shared-fate table entries for
`cli.py`/`db.py`/`api.py`), `04-data-contracts.md` (`dossiers` table, `approvals.persona`),
`05-surface-map.md` (five new/changed routes), `docs/product/approval-model.md` (schema table,
*What the schema does not have*, *Gate types*), `docs/product/personas.md` (summary table),
`docs/status/backend-ui.md` (dated entry), `docs/constitution/specs/README.md` (phase-d/06 row),
this spec's `spec-plan.md` (Start here, Planned Scope rows 6–8, Success Criteria), and `tasks/02`'s
own Steps/Evaluation Criteria checkboxes.

**Next session starts at:** `tasks/02` Steps 7–10 — the dossier/ratification UI
(`frontend/src/pages/`, watching sections fill in, claim/approve/reject/ratify actions, the closing
go/no-go), webhook-triggered re-index (extend `GitHubWebhookHandler`, per Before-you-start #8 —
don't touch the per-cloud adapters), a staleness indicator, and next-steps handoff links (invite /
VS Code / Slack). Re-check the `uv run pytest` baseline (77) and `npx tsc --noEmit`/`npm run build`
before starting. The real GitHub-PR path (`cmd_open_dossier` with `--pr-url`) and the real
job-queue path (`POST .../dossiers` actually executing via `JobWorkerPool`) are both unverified live
in this environment — the former needs `gh`/GitHub write credentials, the latter is blocked by the
pre-existing `init_db()` concurrency bug flagged above and in task 01's session; consider whether
fixing that bug (out of either task's stated scope) is worth a small standalone `/tech-change` before
it blocks verification again.

## 2026-08-24 — tasks/02 Steps 7–10 (Dossier UI, webhook re-index, staleness, handoffs) — spec complete

Continuation of the same day's earlier session (Steps 1–6). Baseline re-checked before the first
edit: `uv run pytest` → 77 passed (unchanged from the Steps 1–6 close-out).

**Step 8 — webhook-triggered re-index, built first (backend, no UI dependency):**

- **Migration `0008_reindex_staleness`** (chained after `0007_dossier_persona_gates`): two nullable
  text columns on `repo_connections` — `last_push_seen_at`, `last_reindexed_at`. Verified: fresh-DB
  upgrade through `0008` and downgrade both clean (`uv run python -c "db.get_connection(...)"`,
  Alembic log inspected).
- **DB functions**, mirrored in `db_sqlite.py`/`db_postgres.py`/`db.py`'s router:
  `find_repo_connections_by_remote_url` (cross-org — a webhook push carries no `org_id`, so matching
  goes by `remote_url` against a caller-supplied list of URL-form variants), `record_repo_connection_
  push_seen`, `record_repo_connection_reindexed`. Verified with a standalone script against a real
  SQLite file.
- **`agent_monitoring/api.py`**: factored the existing `/onboard` route's job-enqueue logic into
  `_enqueue_reindex_job`, reused by a new `POST /api/orgs/{id}/repos/{repo_id}/reindex` route (manual
  trigger, Step 8's own name for it — same job as `/onboard`, kept as a separate route so the UI's
  "reindex now" action doesn't read like re-running first-run onboarding).
- **`agent_core/cli.py::cmd_onboard_repo`**: calls `record_repo_connection_reindexed` on success
  (only when `org_id`/`connection_id` are set — the job-queue invocation, matching the existing
  `persist()` pattern's guard).
- **`GitHubWebhookHandler.handle_request`** (`cloud_deployment/agent_serverless/adapters/
  azure_functions.py` — canonical, reused by the GCP/AWS adapters per Before-you-start #8, neither
  adapter touched): a GitHub push payload has no `action` field, only `ref`/`commits` — detected as
  `action is None and "commits" in event_data and ref starts with "refs/heads/"`, dispatched to a new
  `_handle_push` method before the existing PR-action filter runs. `_handle_push` builds three
  URL-form candidates for the payload's `repository.full_name`, looks up matching `repo_connections`
  via the new cross-org DB function, and for each match stamps `last_push_seen_at` and enqueues the
  same `onboard-repo` job shape `_enqueue_reindex_job` creates (duplicated inline rather than
  importing `agent_monitoring.api`, to avoid pulling FastAPI's app-construction machinery into a
  webhook adapter module). Verified live: a real HMAC-signed synthetic push payload through
  `handle_request` against a seeded `repo_connections` row matched by `remote_url` and returned a
  real `job_id`; a push matching no connection returns `{"status": "ignored"}` rather than erroring.
- **`GET /api/orgs/{id}/repos/{repo_id}/onboarding`** now also returns `last_push_seen_at`,
  `last_reindexed_at`, and a computed `stale` boolean (Step 9): `last_push_seen_at` set and
  (`last_reindexed_at` null or older). No new scoring mechanism — a direct threshold comparison of
  two timestamps, per D6 and this task's own instruction. Verified live via `TestClient`: `stale`
  false at creation, `true` after simulating a push with no reindex yet, `false` again once a reindex
  was recorded.

**Step 7 — Dossier + ratification UI:**

- **`frontend/src/pages/Dossier.tsx`** (new): fetches `GET /api/dossiers/{id}` on mount and polls
  every 3s while `status: "open"`; renders the five fixed sections (01/03/12/11/10) with their
  status, persona-claim state, and the appropriate action — claim a persona slot (`POST .../claim`),
  approve/reject the three `approvals`-backed gates (reuses `approveApproval`/`rejectApproval`,
  `Approvals.tsx`'s existing pattern) for sections 01/03/10, or ratify directly (`POST
  .../sections/{s}/ratify`) for sections 11/12. Once `status: "closed"`, renders Step 10's
  next-steps handoffs (below).
- **`Settings.tsx`**: `ReposSection` gained an "Open Dossier" button per connected repo (`POST
  .../dossiers` with no `pr_url` — the repo-as-a-whole case, task's Before-you-start #7), navigating
  to the new dossier route on success. `OnboardingPanel`'s trigger button now calls `reindexRepo`
  (the new `/reindex` route) once already onboarded, instead of always calling `/onboard`; a "⚠
  stale" hint and last-reindexed timestamp render from the enriched `GET .../onboarding` response.
- **`App.tsx`**: new route `dossiers/:dossierId` under the org-scoped shell.
- **`types.ts`**: new `Dossier`/`DossierSectionStatus` types; `OnboardingChecklist` extended with
  `last_push_seen_at`/`last_reindexed_at`/`stale`.
- **`api.ts`**: `openDossier`, `fetchDossier`, `claimDossierPersona`, `ratifyDossierSection`,
  `reindexRepo`.
- Verified: `npx tsc --noEmit` clean, `npm run build` clean (201.93 kB bundle). A live `TestClient`
  sequence exercised the exact API shape the page consumes — open (seeded directly, since the real
  job-queue path hits the pre-existing `init_db()` concurrency bug noted below) → `GET` → claim
  `business_stakeholder` → approve `feature_scope` (section 01 → `ratified`) → claim `domain_expert`
  → ratify `12` — confirming the `Dossier`/`Approval` type shapes match what the backend actually
  returns. **Not click-tested in a real browser** — no way to drive a browser session in this
  environment, the same constraint task 01's and the Steps 1–6 session both noted for the equivalent
  gap.

**Step 10 — next-steps handoffs:** built into `Dossier.tsx`'s closed-state view — a working link to
Settings for inviting a teammate ([spec 01](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md),
already built), and plain text stating the VS Code extension ([spec 07](../constitution/specs/phase-d/07-vscode-surface-parity/spec-plan.md))
and Slack ([spec 08](../constitution/specs/phase-d/08-notification-and-async-approval/spec-plan.md))
aren't available yet, rather than linking to a route that doesn't exist — both specs are unbuilt.

**Test count:** 77 before, 77 after (unchanged — no new tests written, not asked this session, K7).

**Files touched:** `agent_monitoring/migrations/versions/0008_reindex_staleness.py` (new),
`agent_monitoring/db_sqlite.py`, `agent_monitoring/db_postgres.py`, `agent_monitoring/db.py`,
`agent_core/cli.py`, `agent_monitoring/api.py`,
`cloud_deployment/agent_serverless/adapters/azure_functions.py`,
`agent_monitoring/frontend/src/pages/Dossier.tsx` (new),
`agent_monitoring/frontend/src/pages/Settings.tsx`, `agent_monitoring/frontend/src/App.tsx`,
`agent_monitoring/frontend/src/types.ts`, `agent_monitoring/frontend/src/api.ts`. **Docs
reconciled:** `docs/constitution/product/map/01-feature-map.md` (F7c flipped to ✅, new "Re-index &
staleness" row, new reverse-index row for `azure_functions.py`), `04-data-contracts.md`
(`repo_connections`'s two new columns), `05-surface-map.md` (the `/reindex` route, the enriched
`/onboarding` response, the new dossier SPA route, the Dossier UI description), this spec's
`spec-plan.md` (Start here, Implementation Plan Steps 8–10, Success Criteria, Status line flipped to
complete), `tasks/02`'s own Steps/Evaluation Criteria checkboxes and progress line,
`docs/constitution/specs/README.md` (phase-d/06 row flipped to ✅ Complete), and
`docs/status/backend-ui.md` (this dated entry).

**Not fixed, not this task's seam (same as both prior sessions flagged):** the
`db_sqlite.py::init_db()` concurrency bug (two threads racing Alembic's `EnvironmentContext` via the
real job queue) still stands. `cmd_open_dossier`'s no-PR path and direct DB seeding are what verified
every criterion above; the real `POST .../dossiers` → `JobWorkerPool` path remains unverified live in
this environment for the same reason task 01 and the Steps 1–6 session both recorded.

**Next session starts:** phase-d/06 is complete — nothing left in this spec. The next Mode A/B
session picks a different spec from [decisions-required.md](../constitution/specs/phase-d/decisions-required.md)'s
"what remains per spec after the roots" list (phase-d/02–05, 07–09 are all still Mode A — no
`tasks/` written yet).

## 2026-08-24 — phase-d/07, Mode A (decisions closed) then task 01 (steps 1–3)

**Mode A:** [07 — VS Code Surface Parity](../constitution/specs/phase-d/07-vscode-surface-parity/spec-plan.md)'s
three remaining open decisions were closed with the user: D1's acquisition ergonomics resolved to
**paste-only for v1** (device-code flow and VS Code's built-in `AuthenticationProvider` API stay
later, non-blocking upgrades — D1's credential *type* was already settled by
[ADR 0020](../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md)); D4 resolved to
**webview**, reusing `vscode_extension/src/markdown.ts`; D5 resolved to **stays separate** — the
extension does not absorb the Claude Code plugin's six skills. D5's answer is recorded as an
amendment to [ADR 0014](../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md) (it
declines to open a new seam rather than creating one) and closes
[vision open-question #18](../vision/open-questions.md). `decisions-required.md` and
`direction-wedge.md` both updated with dated entries; `tasks/01` written covering Implementation
Plan steps 1–3.

**Mode B, same session:** `tasks/01` (HTTP client, session storage, entity model, status-bar count)
implemented and verified, stopping before the inbox panel per the task's own two-session split.

- **Test baseline:** `uv run pytest` → 77 passed before this session (unchanged from spec 06's
  close-out), confirmed, not assumed (§2.3 step 3).
- **Files touched (new):** `vscode_extension/src/types.ts` (`Me`/`Org`/`Approval`, mirroring
  `agent_monitoring/frontend/src/types.ts` field-for-field), `vscode_extension/src/apiClient.ts`
  (thin `fetch`-based client — no new npm dependency, matching `diffHunks.ts`/`markdown.ts`'s
  dependency-free posture), `vscode_extension/src/platformSession.ts` (`SecretStorage`-backed PAT,
  sign-in/out, a polling status-bar item off `GET /api/approvals?status=pending`).
  **Files touched (modified):** `vscode_extension/src/extension.ts` (two new command
  registrations, additive only — `runChangeImpact`/`clearDecorations` and their registrations
  untouched), `vscode_extension/package.json` (`agentPlatform.signIn`/`signOut` commands,
  `agentPlatform.apiBaseUrl` setting).
- **Evaluation criteria — what was verified and how:**
  - `npx tsc -p ./` compiles clean — verified directly.
  - `types.ts` fields match the frontend's field-for-field — verified by manual diff.
  - The `ApiClient`↔server contract (`getMe`, `listPendingApprovals`, error-detail extraction on a
    bad token) — verified against a **real running server**, not a mock: `AGENT_MONITORING_AUTH_MODE=
    hosted` with dummy OIDC config (never exercises `/auth/login`), Alembic migrated to head, a
    user/org/PAT/pending-approval seeded directly via `db.py`, then the **compiled**
    `out/apiClient.js` exercised from a standalone Node script — `getMe()` returned the exact `Me`
    shape, `listPendingApprovals()` matched a direct `curl` against the same endpoint, and a garbage
    bearer token threw `ApiError("Authentication required")`.
  - `uv run pytest` — 77 passed, unchanged (this task touches no Python).
  - **Not verified live, by code reading only:** everything that requires an actual VS Code
    Extension Development Host — the `showInputBox` → `SecretStorage` → status-bar text path, sign-
    out's cleanup, `restore()`'s behavior across a simulated restart, and re-running
    `runChangeImpact`/`clearDecorations` in a real editor. No way to drive a VS Code GUI session in
    this environment — the same constraint every prior Phase D frontend session in this log has
    recorded (spec 06, spec 04) for the equivalent gap. The task file's own Evaluation Criteria
    section marks exactly which checks got which treatment.
- **Docs reconciled:** this spec's `spec-plan.md` (Status line, Start here, Planned Scope rows 1/3,
  Implementation Plan steps 0–3, Verified Decisions D1/D4/D5), `tasks/01`'s own Evaluation Criteria
  checkboxes, `docs/constitution/specs/README.md` (phase-d/07 row), `docs/constitution/specs/phase-d/decisions-required.md`
  (spec 07 marked decision-complete, counts updated), `docs/status/direction-wedge.md` (dated entry),
  `docs/decisions/0014-...md` (amendment), `docs/vision/open-questions.md` (#18 fully closed),
  `docs/constitution/product/map/01-feature-map.md` (F14 VS Code row) and
  `docs/constitution/product/map/05-surface-map.md` (§6 Other surfaces VS Code row).
- **Not this task's scope, left for `tasks/02`:** the webview inbox, approve/reject wiring,
  in-flight runs, deep links, and entry points beyond the palette (Implementation Plan steps 4–9).
  Not written yet — this spec's own two-session split calls for writing it once task 01 is verified
  working, which this entry does.

**Next session starts:** write `tasks/02` for phase-d/07 (steps 4–9), or pick a different spec —
05, 08, 09 remain Mode A (open decisions, no `tasks/`).

## 2026-08-24 — phase-d/07, `tasks/02` written then implemented (steps 4, 5, 9)

**Task-writing (no code):** `tasks/02` written for [07 — VS Code Surface Parity](../constitution/specs/phase-d/07-vscode-surface-parity/spec-plan.md).
Steps 4–9's single "second task file" (per task 01's own note) turned out to be more than one
session once scoped concretely, so it split further: `tasks/02` covers steps 4, 5, 9 (Webview
inbox per D4, approve/reject through the existing routes, the local-only regression check);
`tasks/03` (not yet written) will cover steps 6–8 (in-flight runs, deep links, entry points) once
02 is verified. No open decisions remained to ask about — D1–D5 were already closed the prior
session — so this was task-file writing, not a fresh Mode A round.

**Mode B, same session:** `tasks/02` implemented and verified.

- **Test baseline:** `uv run pytest` → 77 passed before this session, confirmed via a fresh run
  (§2.3 step 3), unchanged from task 01's close-out.
- **Files touched (new):** `vscode_extension/src/inboxPanel.ts` (the Webview panel — HTML
  generation reusing `markdown.ts` for patch explanations, a `postMessage` protocol for
  approve/reject, `show()`/`refresh()` called from `extension.ts`), `vscode_extension/src/
  repoFilter.ts` (the client-side "approvals for this repo" join against `GET /api/runs`, kept out
  of `inboxPanel.ts` specifically so it has no `vscode` import and can be exercised in a plain Node
  process). **Files touched (modified):** `vscode_extension/src/apiClient.ts` (`listRuns()`,
  `approve()`, `reject()` — the latter two POST, `reject()` form-encoded per the server's `Form(...)`
  parameter; the shared `request()` helper now accepts a `RequestInit` for method/headers/body),
  `vscode_extension/src/types.ts` (`Run` interface, ported from `agent_monitoring/frontend/src/
  types.ts` lines 1–15), `vscode_extension/src/platformSession.ts` (`getClient()`/`refreshCount()`
  made public so `InboxPanel` can share the session and trigger a same-action count refresh; the
  status-bar item's `command` now points at `agentPlatform.openInbox`, replacing task 01's
  placeholder `undefined`), `vscode_extension/src/extension.ts` (constructs `InboxPanel`, registers
  `agentPlatform.openInbox`, additive only), `vscode_extension/package.json` (the new command).
- **Evaluation criteria — what was verified and how:**
  - `npx tsc -p ./` compiles clean — verified directly, twice (before and after the `repoFilter.ts`
    extraction).
  - `types.ts`'s `Run` matches the frontend's field-for-field — verified by manual diff.
  - **Against a real running `hosted`-mode server** (`AGENT_MONITORING_AUTH_MODE=hosted`, dummy OIDC
    config, Alembic migrated to head, seeded directly via `db.py`: one org/user/PAT, two runs in
    different repos, a `code_correction_patch` approval on the matching run and a `code_correction_pr`
    approval — real fake PR URL — on the other): the **compiled** `out/apiClient.js` and
    `out/repoFilter.js` were exercised from a Node script. `listRuns()` returned both seeded runs.
    `filterApprovalsForRepo()` (no `vscode` import, so it loads outside the extension host) isolated
    exactly the approval belonging to the workspace-matching repo. `reject(id, reason)` against the
    `code_correction_patch` approval — whose reject path is a pure DB resolve, no external call —
    returned `status: "rejected"` with the given reason, confirmed absent from a follow-up
    `listPendingApprovals()`. `approve(id)` against the `code_correction_pr` approval's real fake PR
    URL hit the server's actual `gh pr merge` call, which failed for real (`gh`'s GraphQL "could not
    resolve to a Repository" error) — `apiClient.approve()` correctly surfaced that as `ApiError` with
    the real detail string, the non-2xx propagation path exercised against a genuine failure rather
    than a mock. A garbage token still threw `ApiError("Authentication required")`, consistent with
    task 01.
  - `uv run pytest` — 77 passed, unchanged (this task touches no Python).
  - **Not verified live, by code reading only:** everything requiring an actual VS Code Extension
    Development Host — the Webview's rendered HTML/postMessage round-trip, the status-bar item's
    click actually opening the panel, `retainContextWhenHidden` behavior. Confirmed instead by
    reading: the panel's inline `<script>` only calls `acquireVsCodeApi().postMessage`, never `fetch`
    (`grep fetch vscode_extension/src/inboxPanel.ts` matches only the file's own explanatory
    comment); the pre-existing `showReportWebview` panel is untouched at `enableScripts: false`; only
    the new inbox panel sets `enableScripts: true`; `runChangeImpact`/`clearDecorations` and task 01's
    sign-in/out code are unchanged except for the one new command registration and the status-bar
    item's `command` field. The task file's own Evaluation Criteria section marks exactly which check
    got which treatment.
- **Docs reconciled:** this spec's `spec-plan.md` (Status line, Start here, Planned Scope row 2,
  Implementation Plan rows 4/5/9), `tasks/02`'s own Steps §3 wording (corrected to name
  `repoFilter.ts` once that extraction was made) and Evaluation Criteria checkboxes,
  `docs/constitution/product/map/01-feature-map.md` (F14 VS Code row) and
  `docs/constitution/product/map/05-surface-map.md` (§6 VS Code extension row).
- **Not this task's scope, left for `tasks/03`:** in-flight runs in the panel, deep links both
  directions, entry points beyond the palette (Implementation Plan steps 6–8). Not written yet —
  write it once this task's own two-session-plus split calls for it, i.e. now that 02 is verified.

**Next session starts:** write `tasks/03` for phase-d/07 (steps 6–8), or pick a different spec —
05, 08, 09 remain Mode A (open decisions, no `tasks/`).

## 2026-08-24 — phase-d/07, `tasks/03` written then implemented (steps 6, 7, 8) — spec closes

**Task-writing (no code):** `tasks/03` written for [07 — VS Code Surface Parity](../constitution/specs/phase-d/07-vscode-surface-parity/spec-plan.md),
covering the last three Implementation Plan steps: in-flight runs in the panel (6), deep links both
directions (7), entry points beyond the palette (8). No open decisions remained — D1–D5 were already
closed in the prior session — so this was a continuation task file, not a Mode A decision session, per
the Start-here table's own "next session" line.

Two scoping calls made while writing the task, both recorded in `tasks/03`'s own Before-you-start
block rather than treated as new spec decisions:
- **Spec 05** ("Command Center — Multi-Run Fleet View") is confirmed still a forward spec — no
  `/api/activity` route and no live transport exist (`grep -rn "api/activity" agent_monitoring/`
  returns nothing). Step 6 uses `GET /api/runs` filtered to `status === "running"` instead, polled on
  the existing 60s cycle — a straight swap for `/api/activity` once spec 05 ships, not a redesign,
  since both would read the same `Run.status` field.
- **"A finding" has no entity in the data model** — nothing named `Finding` exists anywhere in the
  codebase. What Planned Scope row 9 actually means is the run's `git_diff` (via
  `GET /api/runs/{run_id}/context`), the same field the local on-demand check's
  `applyDecorationsFromContext`/`parseDiffHunks` already parse — task 03 reuses those rather than
  inventing a second concept.
- **No new frontend route for approvals.** Spec 04's own Planned Scope row 3 already records
  per-id approval URLs as a partial gap (`App.tsx` routes `approvals` as a list only, no `:id`) — that
  gap belongs to spec 04, not 07. Task 03's IDE → web link for an approval reuses the
  `id={`run-${approval.run_id}`}` anchor `Approvals.tsx`'s `ApprovalCard` already renders (unused
  until now) instead of adding a route this spec doesn't own deciding.

**Mode B, same session:** `tasks/03` implemented and verified — this closes phase-d/07; all nine
Implementation Plan steps are now ✅ and every Success Criteria box is checked.

- **Test baseline:** `uv run pytest` → 77 passed before this session (unchanged from tasks/01/02's
  close-out), confirmed, not assumed (§2.3 step 3).
- **Files touched (new):** none.
  **Files touched (modified):** `vscode_extension/src/types.ts` (`RunContextResponse`, mirroring
  `agent_monitoring/frontend/src/types.ts:36-39`), `vscode_extension/src/apiClient.ts`
  (`getRunContext()`), `vscode_extension/src/repoFilter.ts` (`filterRunsForRepo`, and a shared
  `matchesRepo` helper both filter functions now call instead of duplicating the basename join),
  `vscode_extension/src/platformSession.ts` (`signIn()` now caches `Me.org_id`; new `getOrgId()` and
  public `getApiBaseUrl()`), `vscode_extension/src/inboxPanel.ts` (a "Runs in flight" section,
  "Open in web" links on both approval and run cards via a new `openExternal` `postMessage` command),
  `vscode_extension/src/extension.ts` (`openFirstChangedLocation()` reusing `parseDiffHunks`;
  `vscode.window.registerUriHandler` for `vscode://agent-platform.agent-platform-change-impact/
  openRun?runId=<id>`; `InboxPanel` construction passes the two new callbacks), `vscode_extension/
  package.json` (`contributes.menus["scm/title"]`), `agent_monitoring/frontend/src/pages/
  RunDetail.tsx` (the matching "Open in IDE" anchor).
- **Evaluation criteria — what was verified and how:**
  - `npx tsc -p ./` (vscode_extension) and `npx tsc --noEmit -p .` (frontend) both compile clean —
    verified directly.
  - `RunContextResponse` matches the frontend's field-for-field — verified by manual diff.
  - Against a **real running server**, not a mock: `AGENT_MONITORING_AUTH_MODE=hosted` with dummy
    OIDC config, Alembic migrated to head via `get_connection`, one org/user/PAT seeded directly via
    `db_sqlite.py`, a `status="running"` run in this checkout's own repo name with a context snapshot
    carrying a real unified `git_diff` touching `foo.py`, and a second `status="running"` run in a
    different repo — the **compiled** `out/apiClient.js`/`out/repoFilter.js` were exercised from a
    standalone Node script: `getMe()` matched the seeded identity; `listRuns()` returned both;
    `filterRunsForRepo()` returned exactly the matching-repo run; `getRunContext()` returned the
    seeded `git_diff`; a garbage bearer token threw `ApiError("Authentication required")`.
  - `matchesRepo` is shared between `filterRunsForRepo`/`filterApprovalsForRepo` — verified by
    reading `repoFilter.ts`.
  - `uv run pytest` — 77 passed, unchanged (this task touches no Python).
  - **Not verified live, by code reading only** (same no-GUI constraint tasks 01/02 recorded):
    `platformSession.ts`'s `getOrgId()` (imports `vscode`, can't run in the plain-Node harness the
    other checks used); the Webview's "Open in web" → `vscode.env.openExternal` round-trip through
    the extension host; the URI handler's file-open path; `RunDetail.tsx`'s anchor URI shape;
    `package.json`'s `scm/title` menu entry. `tasks/03`'s own Evaluation Criteria section marks
    exactly which check got which treatment.
- **Docs reconciled:** this spec's `spec-plan.md` (Status line, Start here, Planned Scope rows 4/8/9,
  Implementation Plan steps 6–8, Success Criteria), `tasks/03`'s own Evaluation Criteria checkboxes,
  `docs/constitution/specs/README.md` (phase-d/07 row), `docs/constitution/product/map/
  01-feature-map.md` (F14 VS Code row) and `docs/constitution/product/map/05-surface-map.md` (§6 VS
  Code extension row).
- **Nothing left unbuilt in this spec.** phase-d/07 is fully closed.

**Next session starts:** pick a different spec — 05, 08, 09 remain Mode A (open decisions, no
`tasks/`); phase-d/07 needs no further sessions.

---

## 2026-08-24 — phase-d/08 Mode A (decisions D1–D6 closed) then Mode B tasks/01 (schema, recipients, email)

**Mode A, same session:** all six open decisions on
[08 — Notification & Async Approval](../constitution/specs/phase-d/08-notification-and-async-approval/spec-plan.md)
closed (D5 was already resolved 2026-08-23; D1–D4, D6 closed here). D1 resolved to
**notify-and-link only for v1** — no Slack app, no signed callbacks, no action-from-notification —
matching the minimal-slice pattern the rest of Phase D already took. D2 resolved to **email ships
first**, with real per-user routing; Slack stays its existing unrouted single-webhook broadcast; PR
comment gains the ADR 0013 rejection write-back. D3 collapsed as a consequence of D1/D2: the
account's own OIDC-verified `users.email` *is* the authenticated link, no new linking flow. D4
resolved to immediate-for-approvals/digest-for-everything-else. D6 resolved to link-to-the-app-only
in the PR comment. No new ADR needed — all six recorded as Verified Decisions D1–D6 in the spec plan
directly. `tasks/01` (this session's Implementation Plan steps 1–4) and `tasks/02` (steps 7–9) were
both written; steps 5–6 (Slack app, signed callback) are in neither — D1 took them out of this
spec's v1 scope entirely.

**Mode B, same session:** `tasks/01` implemented and verified.

- **Test baseline:** `uv run pytest` → 77 passed before this session, confirmed via
  `uv sync --extra dev --extra monitoring && uv run pytest`, not assumed (§2.3 step 3). 77 passed
  after, unchanged — this task adds new functions and one new call-site argument, it does not
  change existing behavior for any caller that doesn't opt in.
- **Files touched (new):** `agent_monitoring/migrations/versions/0009_notification_preferences.py`,
  `agent_core/integrations/email.py`.
  **Files touched (modified):** `agent_monitoring/db_sqlite.py` and `db_postgres.py` (six new
  mirrored functions: `get_notification_preference`, `upsert_notification_preference`,
  `list_notification_preferences`, `find_recent_delivery`, `record_notification_delivery` — plus
  reuse of the existing `list_org_members` for D5's recipient resolution, no new function needed for
  that), `agent_monitoring/db.py` (the five new functions added to both backends' explicit
  re-export lists), `agent_monitoring/notifications.py` (rewritten: `notify_approval_created` gained
  optional `conn`/`org_id`/`approval_id` params; Slack path unchanged and unconditional; email path
  only runs when `conn`/`org_id` are supplied, preserving ADR 0016 for the local CLI path, which
  never passes them), `agent_monitoring/api.py` (`_approve_patch_approval` now passes
  `conn`/`org_id`/the newly-created approval id into `notify_approval_created` — the one call site
  wired in this task; other approval-creation call sites, e.g. the dossier `feature_scope` approval
  at api.py:267, were not touched — pre-existing gap, out of this task's scope).
- **Evaluation criteria — what was verified and how, against real infrastructure, not mocks:**
  - A fresh SQLite file migrated through `agent_monitoring.db_sqlite.get_connection` (which calls
    `init_db`) ran all nine Alembic revisions including the new `0009_notification_preferences` and
    produced both new tables with the documented columns — verified directly via
    `PRAGMA table_info`.
  - A real throwaway Postgres 16 container (`docker run postgres:16-alpine`) migrated to the same
    head via `db_postgres.get_connection` produced the same two tables from the same revision file
    — verified via `information_schema.columns`. Container removed after verification.
  - With `SMTP_HOST` unset, calling `notify_approval_created(..., conn=conn, org_id=org_id)` against
    a real SQLite DB with a seeded org/two users completed without raising and inserted zero
    `notification_deliveries` rows — verified directly.
  - With SMTP env vars pointed at a hand-rolled TCP socket server implementing the minimal SMTP
    command sequence (no `aiosmtpd`/`smtpd` dependency available in this environment — stdlib
    `smtpd` is removed in Python 3.12, and adding a dev-only SMTP-sink dependency wasn't
    justified for a spot check), triggering `notify_approval_created` for an org with two members
    produced exactly two received messages, each containing the run id and the
    `AGENT_MONITORING_APP_BASE_URL` deep link — verified by asserting on the fake server's received
    buffer.
  - A second call for the same `run_id` produced **zero** additional messages (2 total, not 4) —
    proving the `find_recent_delivery` dedupe check.
  - A user with an explicit `frequency="digest"` preference for `event_type="approval"` was excluded
    from the immediate send on a third run (3 total received messages, not 4 — only the other
    member, on the default "immediate," got one) — proving the preference read/honor path;
    digest delivery itself is `tasks/02`, not built or claimed here.
  - `git status --short` confined to the files listed above, matching (with two additions —
    `db.py`'s re-export list and one line in `api.py` — noted and folded into the task file's own
    Evaluation Criteria, which under-specified both) the "no new routes" constraint from D1.
- **Docs reconciled:** this spec's `spec-plan.md` (Status line, Start here, Planned Scope rows
  1–8, Implementation Plan steps 1–9, Success Criteria — two struck through as out-of-scope for v1
  per D1, two re-verified against the notify-and-link-only shape), `decisions-required.md` (spec 08
  row, root counts), `docs/architecture/08-crosscutting-concepts.md` (§Notifications rewritten),
  `docs/constitution/product/map/01-feature-map.md` (F9, F13), `.../map/02-module-graph.md` (new
  `notifications.py` edge-table row), `.../map/04-data-contracts.md` (§3, new tables),
  `.../map/05-surface-map.md` (§5 env vars, §6 other surfaces), `product-rules.md` (§2 repository
  layout), `docs/status/connectors.md` (notification-routing row).
- **Nothing unverified was left unstated.** Threading (spec's literal "one thread" language) was not
  built as a message-thread update — no v1 channel supports updating a sent message in place; the
  dedupe check is the practical equivalent for email, and is called out as such in Success Criteria
  rather than checked as if it were literally threading.

**Next session starts:** `tasks/02` (digest scheduler, PR rejection write-back per ADR 0013,
preferences UI) — depends on `tasks/01`, which is done. Otherwise pick a different spec: 05, 09
remain Mode A (open decisions, no `tasks/`).

---

## 2026-08-24 — phase-d/08 Mode B, `tasks/02` (digest scheduler, rejection write-back, preferences UI)

**Session scope:** `tasks/02` — Implementation Plan steps 7 (digest scheduler), 8 (rejection → PR
write-back per [ADR 0013](../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md)), 9
(preferences UI). `tasks/01` was already done and verified (previous session). This closes the
spec — steps 5–6 (Slack app, signed callback) stay permanently out of scope per D1, not a remaining
gap.

**Step 1 hit a real seam before any code was written.** The task file's own instruction: if
`agent_core/orchestrator.py` has no periodic-job mechanism, stop and raise it as a K1 seam rather
than invent one. Recon confirmed there is none — `JobWorkerPool` is a work-queue poller
(`claim_next_job`), not a wall-clock scheduler; `notifications.py`'s "digest delivery is handled by
the scheduler, not here" comment described not-yet-built functionality. Per CLAUDE.md §3.3
(escalation protocol), stopped and asked the user rather than deciding unilaterally; the user chose
to write the ADR in-session and proceed. [ADR 0023](../decisions/0023-digest-scheduler-is-a-thread-in-the-existing-process.md)
resolves it: `DigestScheduler`, a second daemon thread structurally identical to `JobWorkerPool`
(same `threading.Event`-gated sleep loop, started/stopped from the same `agent-cli serve` FastAPI
lifespan), no new process/service/dependency.

**Test baseline:** `uv run pytest` → 77 passed before this session (matches `tasks/01`'s closing
count, confirmed via `uv sync --extra dev --extra monitoring && uv run pytest`, not assumed). 77
passed after — this task adds new functions and a new thread class; it does not change existing
call paths for any caller that doesn't opt in.

- **Files touched:**
  `agent_monitoring/db_sqlite.py`/`db_postgres.py` (two new mirrored functions:
  `list_queued_notification_deliveries`, `mark_notification_delivery_status`), `agent_monitoring/db.py`
  (both added to both backends' explicit re-export lists), `agent_monitoring/notifications.py`
  (`_notify_email_recipients` now records a `status="queued"` delivery for non-immediate frequency
  instead of silently skipping, and skips entirely — no record — for a new `"off"` frequency value;
  new `run_digest_pass(conn)` function), `agent_core/orchestrator.py` (new `DigestScheduler` class),
  `agent_monitoring/api.py` (`create_app` gained `enable_digest_scheduler` param wired into the
  lifespan alongside `worker_pool`; `reject_approval`'s generic branch changed from `gh pr close
  --comment reason` to `gh pr comment ... --body <blocker text>` — see below; new
  `NotificationPreferenceUpdateRequest` model and `GET`/`PUT /api/me/notification-preferences`
  routes, thin wrappers over the task 01 db functions), `agent_monitoring/frontend/src/types.ts`
  (`NotificationPreference`), `agent_monitoring/frontend/src/api.ts`
  (`fetchNotificationPreferences`/`updateNotificationPreference`), `agent_monitoring/frontend/src/pages/Settings.tsx`
  (new `NotificationPreferencesSection`, a `Notifications` card added to the page).
- **A correctness finding, not just a gap:** step 2's task file said "extend the reject path... to
  post a PR comment" (implying nothing existed). Reading the actual code first (as the task file
  instructed) found `reject_approval`'s generic branch already called `gh pr close --comment reason`
  — since the very first commit of `api.py`, predating ADR 0013 (2026-08-22) by ten days. That
  **closes** the PR, which ADR 0013's Consequences section explicitly says rejection should not do
  ("does not by itself close a PR... those are larger decisions left open"). `docs/status/not-built.md`'s
  "Decided, not built" row for this was therefore wrong — the write-back existed, it just did more
  than decided. Fixed by changing `_run_gh(["pr", "close", ..., "--comment", reason])` to
  `_run_gh(["pr", "comment", pr_url, "--body", <blocker markdown>])` — the PR stays open, the comment
  reads as a blocker, includes the reason, and (D6) contains no approve/reject link, only a plain
  `AGENT_MONITORING_APP_BASE_URL` link when that env var is set.
- **Evaluation criteria — what was verified and how, against real infrastructure, not mocks:**
  - Digest: two `notify_approval_created(...)` calls for a user with an explicit
    `frequency="digest"` preference produced zero immediate sends and two `status="queued"` delivery
    rows (verified against a real SQLite DB migrated through `init_db`/Alembic). `run_digest_pass`
    sent exactly one email containing both `run-1` and `run-2`, returned `sent=1`, and flipped both
    rows off the queue; a second pass with nothing queued sent zero. Same `list_queued_notification_deliveries`/
    `mark_notification_delivery_status` pair re-verified against a real throwaway Postgres 16
    container migrated to the same Alembic head (container removed after).
  - Rejection: a real FastAPI `TestClient` request to `POST /api/approvals/{id}/reject` on a
    `code_correction_pr`-type approval, with `_run_gh` intercepted (not the DB or the route), called
    `gh pr comment <pr_url> --body <text>` — never `pr close` — with the rejection reason in the body
    and no markdown action link.
  - Preferences: `GET`/`PUT /api/me/notification-preferences` round-tripped through a real running
    `uvicorn` server (not `TestClient`) also serving the built SPA at `/app` — GET empty list → PUT
    `frequency="digest"` → GET reflects it on a fresh request. The built JS bundle was confirmed to
    contain the new `notification-preferences` fetch calls and the `Notifications` section text,
    ruling out a stale build. `npx tsc -b` and `npx vite build` both passed clean.
  - **Not verified in a real browser** — no display in this environment, and Playwright needs Node
    ≥20 while this environment has Node 18. The HTTP-level round-trip above and the bundle-content
    check are the closest available substitute; actual DOM rendering/interaction is unconfirmed.
  - `git status --short` confined to the files listed above plus the new ADR — no schema change
    beyond what `tasks/01` already added, matching the task's last Evaluation Criterion.
- **Docs reconciled:** this spec's `spec-plan.md` (Status line, Start here, Planned Scope rows 2/3/8,
  Implementation Plan steps 7–9, Success Criteria), `docs/architecture/08-crosscutting-concepts.md`
  (§Notifications), `docs/constitution/product/map/01-feature-map.md` (F9), `.../map/02-module-graph.md`
  (notifications.py edge row), `.../map/03-runtime-flows.md` (new R9), `.../map/04-data-contracts.md`
  (§3, `notification_preferences`/`notification_deliveries`), `.../map/05-surface-map.md` (§5 new env
  var, §6 email surface row), `product-rules.md` (§2, `DigestScheduler` added), `docs/status/connectors.md`
  (notification-routing row), `docs/status/not-built.md` (removed the now-stale "rejection write-back
  not built" row).
- **Decision made this session, recorded as an ADR (not just in this log):** whether the digest
  scheduler could be a new daemon thread in the existing process — [ADR 0023](../decisions/0023-digest-scheduler-is-a-thread-in-the-existing-process.md),
  user confirmed via AskUserQuestion before writing it.

**Spec 08 is now complete for its v1 scope.** No further sessions needed on this spec unless the
deferred Slack-app/interactivity work (D1) is picked up as a follow-on spec later.

## 2026-08-24 — phase-d/09, task 01 (session entity, digest writer, bridge indexing)

**Session scope:** a Mode A decision session (D1–D6 closed, recorded as Verified Decisions in
[spec-plan.md](../constitution/specs/phase-d/09-session-and-org-context-memory/spec-plan.md),
`tasks/01` and `tasks/02` written), immediately followed by Mode B implementation of `tasks/01`
([§ Before you start](../constitution/specs/phase-d/09-session-and-org-context-memory/tasks/01-session-entity-digest-writer-indexing.md)),
covering Implementation Plan Steps 1–4. Steps 5–7 (retrieval into Product Understanding,
session/file-context UI, review-digest API route) are `tasks/02`, not started.

**Test baseline:** `uv run pytest` → **77 passed** (recorded before the first edit). **After:**
`uv run pytest` → **98 passed** (21 new tests, 0 regressions).

**Evaluation criteria — met and verified:**
- `sessions`/`session_runs` created by a fresh `alembic upgrade head`, same revision
  (`0010_sessions`), in **both backends** — verified with a clean SQLite file
  (`PRAGMA table_info(sessions)` showed all 12 columns) and a throwaway Postgres 16 container
  (`information_schema.columns` matched; container removed after). `alembic downgrade -1` then
  `upgrade head` on the SQLite file round-tripped cleanly (tables dropped, then recreated).
- `render_digest` produces valid YAML frontmatter with a non-empty `files:` list and all four
  body headings present, with `_none recorded_` for a section with nothing to report —
  `tests/agent_core/test_session_digest.py`.
- `materialize_session_digests` writes one file per non-expired session under
  `session-digests/`, and the extended `build_index(doc_roots=DEFAULT_DOC_ROOTS +
  ("session-digests",))` call makes it retrievable via `docs_relevant_to_files` —
  `tests/agent_core/test_docs_bridge_sessions.py::test_materialized_digest_is_indexed_and_retrievable`.
  A session past `expires_at` is excluded from `session-digests/` after materialization —
  `test_materialize_skips_expired_sessions`. **`DEFAULT_DOC_ROOTS` itself is confirmed unchanged**
  — `test_default_build_index_call_unaffected_by_session_digests` shows a bare `build_index()` call
  does not walk `session-digests/`.
- `add_run_to_session` rejects linking a run already claimed by a different session (returns
  `False`, does not move the row) — `tests/agent_monitoring/test_sessions_db.py`.
- The CLI entry point (`agent-cli materialize-session-digests --repo-path <p> --org-id <id>`) was
  run end-to-end against a real SQLite DB and a scratch repo directory, confirming the digest file
  lands on disk and the command reports indexed counts.
- `git status --short` confined to: `agent_monitoring/migrations/versions/0010_sessions.py` (new),
  `db_sqlite.py`, `db_postgres.py`, `db.py` (re-export list), `agent_core/agents/session_digest.py`
  (new), `agent_core/context/docs_bridge.py` (`materialize_session_digests`), `agent_core/cli.py`
  (new subcommand) — plus this session's decision-session docs and three new test files. **No API
  routes, no frontend changes** — matches the task's last Evaluation Criterion.

**Bug found and fixed during verification (not in the task file, found by running the CLI
end-to-end):** `materialize_session_digests`'s expiry comparison raised `TypeError: can't compare
offset-naive and offset-aware datetimes` — SQLite round-trips whatever string it's given while
Postgres/`compute_expires_at` callers may pass either naive or UTC-aware ISO timestamps. Fixed by
normalizing both sides to naive UTC before comparing (`docs_bridge.py`'s `_naive_utc` helper).

**Deviation from the task file:** `SESSION_DIGEST_RETENTION_MONTHS` was read directly via
`os.environ.get` in `session_digest.py::compute_expires_at`, not added to
`cli_config.py::load_config` as the task file suggested — `load_config` only produces LLM/sandbox
config, and `agent_monitoring/notifications.py`'s `SMTP_HOST` etc. already established
direct-env-var reads as the convention for feature-local config outside that struct.

**Docs reconciled:** `docs/constitution/product/map/01-feature-map.md` (F12 row extended — session
digests ride the existing bridge, no new F-number, matching how spec 08 folded into F9's existing
row; `db.py`'s reverse-index row gained F12). `spec-plan.md`'s Status line, Start here, and
Decisions Required/Verified Decisions sections were written in the decision half of this session.
`docs/status/direction-wedge.md` and `docs/constitution/specs/phase-d/decisions-required.md` were
updated in the same decision session.

**Not yet done / next session starts here:** `tasks/02` — retrieval into
`ProductUnderstandingAgent` (D5: Product Understanding only), the `Sessions.tsx`/`SessionDetail.tsx`
UI and `/api/sessions*`/`/api/files/context` routes, and the `PATCH /api/sessions/{id}/digest`
review flow. Read `tasks/02`'s § Before you start in full — it depends on this session's
`materialize_session_digests`/`list_org_sessions_with_digests` functions existing, which they now
do.

## 2026-08-24 — phase-d/09, task 02 (digest retrieval, session UI, review flow)

**Session scope:** Mode B implementation of `tasks/02`
([spec-plan.md](../constitution/specs/phase-d/09-session-and-org-context-memory/spec-plan.md)),
covering Implementation Plan Steps 5–7 (retrieval into Product Understanding, session/file-context
UI, review/correct-digest flow). Spec 09 is now complete for its v1 scope.

**Test baseline:** `uv run pytest` → **98 passed** (recorded before the first edit, matching
`tasks/01`'s close-out count). **After:** `uv run pytest` → **98 passed**, no regressions — no new
automated tests were added this session (K7: ask-first on tests; not asked). All new behavior was
verified manually against the task file's Evaluation Criteria — see below.

**A real blocker surfaced before Steps 2–6 of `tasks/02`'s own Steps list (routes/UI), stopped and
raised to the user rather than guessed through:** `POST /api/sessions/{id}/close`, `PATCH
/api/sessions/{id}/digest`, and `GET /api/files/context` all need a filesystem `repo_root` to call
`docs_bridge.materialize_session_digests`/`build_index`/`docs_relevant_to_files`. Checked the
codebase for an existing per-org/per-repo path resolver — none exists (`repo_connections` stores
only a `remote_url` and a secrets-ref; `agent-cli serve`/`create_app()` take no repo-root argument;
the CLI's own `materialize-session-digests` command sidesteps this with an operator-supplied
`--repo-path`). Presented three options (env var / new `repo_connections` column / stop and defer);
**user chose the env var** — `AGENT_REPO_ROOT`, read once at `create_app()` into
`app.state.session_repo_root`, local/single-repo deployments only. The three routes 503 cleanly
when it's unset via a new `_require_session_repo_root` helper, rather than defaulting to `"."` or
raising an unhandled exception.

**Evaluation criteria — met and verified (manually, via a throwaway `TestClient` + a Python
harness exercising `ProductUnderstandingAgent` directly — no new pytest files):**
- `uv run pytest` passes at the same count (98) as the recorded baseline; no regression.
- With a bridge index built linking a digest to file `X`, `ProductUnderstandingAgent.execute()`
  with `X` among modified files produces `product_understanding.session_digests` containing that
  digest's title and `reviewed: False` (a real Python bool, not a string — confirmed by typing the
  new `ProductUnderstandingContext.session_digests` field `List[Dict[str, Any]]`, not the literal
  `Dict[str, str]` the task file's prose suggested, which would have coerced the bool to a string
  under Pydantic v2 field validation — noted as a deliberate deviation). A run touching only
  unrelated files produces `[]`.
- With no bridge index at all, the same agent run completes without raising and `session_digests`
  is `[]` — the degrade-cleanly contract (distinct from `_load_synced_docs`, which falls back to
  *unfiltered* when unindexed; digests fall back to *none*, since an unindexed digest has no
  evidence of relevance at all).
- `POST /api/sessions/{id}/close` on a session with a linked run returns a response with
  non-empty `digest_markdown`; a subsequent `GET /api/sessions/{id}` returns the same digest with
  `reviewed_by: null` and lists the run's `initiated_by` in `participants`.
  `PATCH /api/sessions/{id}/digest` with edited text updates `reviewed_by`/`reviewed_at` to the
  calling identity/current time, and a following `GET /api/files/context?path=X` (for a file the
  digest names) returns the **edited** text with `reviewed: true` — proving materialization
  re-runs on review, and that retrieval never reads the DB row directly.
- Every new session route rejects a caller from a different org with 404 (`GET`/`POST
  .../close`/`PATCH .../digest` all checked directly against a session seeded under a second org).
- `GET /api/sessions?file=X` filters to only sessions whose materialized digest is bridge-linked
  to `X`; `?file=` for an unrelated file returns `[]`.
- `git diff --stat` confined to: `product_understanding.py`, `context_bus.py`, `api.py` (per the
  task's named files), plus `agent_monitoring/frontend/src/{App.tsx, api.ts, types.ts,
  components/Nav.tsx, components/FileSessionHistory.tsx (new), pages/Sessions.tsx (new),
  pages/SessionDetail.tsx (new), pages/RunDetail.tsx}` — the frontend touches beyond bare
  `pages/` (routing, API client, types, nav reachability) are the unavoidable scaffolding any new
  SPA page needs, not scope creep. **No schema changes** — no migration file touched; every column
  `tasks/02` needed came from `tasks/01`'s migration `0010_sessions`, matching its own criterion.
  `npx tsc --noEmit` and `npm run build` (Vite) both pass clean.

**Deviations from the task file (beyond the `AGENT_REPO_ROOT` seam above):**
- `ProductUnderstandingContext.session_digests` is typed `List[Dict[str, Any]]`, not the task
  file's literal `List[Dict[str, str]]` — see the eval-criteria bullet above; the real bool matters
  for the eval criterion itself.
- No dedicated per-file view existed anywhere in this frontend to extend for scope item 6
  ("whatever view already shows a file"). Added a `FileSessionHistory` component to
  `RunDetail.tsx` (the closest existing view listing a run's touched files) rather than inventing
  a new page — matches the task's own fallback instruction ("reuse it if one exists").
- The digest body renders as preformatted text (`<pre>`), not parsed Markdown — no Markdown
  renderer dependency exists anywhere in this frontend yet, and adding one is a bigger call
  (new npm dependency) than this task's stated scope. Matches how `change_impact_report` is
  already rendered in `RunDetail.tsx`.
- `tasks/02`'s own Steps list never specifies a `POST /api/sessions` (open) route, and neither does
  the spec's API Contract table — none was added. Sessions are opened via `db.open_session`
  directly (as `tasks/01`'s own tests already do); no UI or API path opens one yet. Flagged here
  since it means `SessionDetail.tsx`'s "Close session" button is currently reachable only for a
  session opened out-of-band (CLI/tests) — a real gap if this UI is exercised standalone, worth a
  decision in whichever spec eventually drives session creation (this one didn't scope it).

**Docs reconciled:** `spec-plan.md` (Status line, Start here, Planned Scope rows 4/6/8,
Implementation Plan Steps 5–7, Success Criteria — all five now checked),
`docs/constitution/product/map/01-feature-map.md` (F1's Depends-on/Writes, F12 flipped to fully
built with a Note on the `AGENT_REPO_ROOT` seam, reverse-index row for `api.py`),
`.../map/04-data-contracts.md` (§1 `ProductUnderstandingContext.session_digests`, new §3
`sessions`/`session_runs` prose block — missing from `tasks/01`'s own reconciliation, backfilled
here), `.../map/05-surface-map.md` (§1 `materialize-session-digests` CLI row — also backfilled;
§2 five new JSON API rows; §2 Web UI section's session routes/UI; §5 `AGENT_REPO_ROOT` +
`SESSION_DIGEST_RETENTION_MONTHS` env var row), `docs/status/direction-wedge.md`.

**Not yet done / open for a future session:** a `POST /api/sessions` (open) route/UI action (see
deviation above — genuinely unscoped by this spec, not deferred by choice); a per-org/per-repo
`repo_root` resolver for multi-repo hosted deployments (currently `AGENT_REPO_ROOT`,
single-repo-only); a Markdown renderer for digest bodies (currently preformatted text).

### Phase D spec 05 decisions closed and task 01 implemented (2026-08-24)

**Mode A (decisions):** [05 — Command Center: Multi-Run Fleet
View](../constitution/specs/phase-d/05-command-center-fleet-view/spec-plan.md) is now
decision-complete. D2 resolved to **SSE** (no WebSocket infrastructure exists anywhere in this
codebase, and every write in this spec stays a POST); D3 resolved to **defer** mid-run feedback
entirely (no agent polls for input mid-execution — every agent is a batch process over
`ContextBus`). D1/D4/D5 were already closed 2026-08-23. Both recorded as Verified Decisions D2/D3
in the spec plan; no new ADR needed (spec-local, implementation-shape). Full rationale in
[direction-wedge.md](direction-wedge.md)'s dated entry. **All nine Phase D specs (01–09) are now
decision-complete** — see [decisions-required.md](../constitution/specs/phase-d/decisions-required.md).

**Mode B (implementation):** `tasks/01` — Implementation Plan Steps 1–3 (unified status vocabulary,
`GET /api/activity` merged feed, SQL-side filters on repo/agent/actor/status) — implemented and
verified in the same session.

**A real gap found mid-task, raised to the user, and fixed (not scoped by the task file as
written):** `jobs.run_id` was never populated anywhere in this codebase — traced
`agent_core/orchestrator.py::_run_job`'s two `complete_job(...)` call sites and confirmed neither
ever passes `run_id`; the queued job spawns `agent-cli <action>` as a subprocess, and that
subprocess creates its own independent `runs` row via `record_run_start`, with nothing writing the
resulting `run_id` back onto the job. Without a fix, `/api/activity`'s merge would show a completed
job and the run it produced as two permanently disconnected rows — the opposite of "one merged
view." Raised via AskUserQuestion; user chose **fix the orchestrator** over the two alternatives
(show them uncorrelated, or a fragile tenant+action+timestamp heuristic). Fix, in two parts so the
job-run link closes during the *running* window too, not only at completion (a job in flight and
its already-created run — `record_run_start` runs well before the subprocess finishes — would
otherwise duplicate for the entire time the job runs):
- `agent_monitoring/instrumentation.py::start_run_record` now prints `AGENT_PLATFORM_RUN_ID:<id>`
  to stderr as soon as the run record is created (`RUN_ID_MARKER_PREFIX`).
- `agent_core/orchestrator.py::_run_job` now reads the subprocess's merged stdout/stderr on a
  separate thread (instead of a single `proc.communicate()` at the end) and calls the new
  `db.set_job_run_id(job_id, run_id)` the instant it sees the marker — not deferred to
  `complete_job`. `_extract_run_id_marker` takes the *last* match in case a subprocess opens more
  than one run record (e.g. a dossier flow) — links to the run it actually finished against.
- New `db.set_job_run_id` in both `db_sqlite.py` and `db_postgres.py`, re-exported in `db.py`.

**Evaluation criteria — met and verified, by what signal:**
- Merged feed, org-scoped, no cross-org leakage: verified via a direct `db.list_activity` call
  against two orgs' fixtures — org B's job never appeared in org A's feed (script run, not a
  committed test — K7, not asked to add tests).
- `waiting_on_human` derivation: a `running` run with a `pending` approval returned
  `unified_status == "waiting_on_human"`; the same run with no pending approval returned
  `"running"` — verified directly.
- A queued job with no `run_id` yet: appeared exactly once, `"queued"`, no run fields populated —
  verified directly.
- Job-to-run linkage, no duplicate row: `db.set_job_run_id` called mid-flight (simulating the
  reader thread's live update) produced exactly one feed row for that unit of work, carrying both
  `run_id` and `job_id` — verified directly. End-to-end through the real orchestrator (a fake
  `agent-cli` subprocess printing the marker, run through `JobWorkerPool._run_job`) also verified:
  `jobs.run_id` ended up set to the printed id, job status `succeeded`.
- Filters (`repo`, `agent`, `actor`, `status`) each produce the exact expected row set against a
  4-row fixture — verified directly, all four.
- `GET /api/activity` — verified via `TestClient`: 200, correct shape, `unified_status` present.
- **A bug the first draft introduced, caught before commit, and fixed**: `jobs.status` can be
  `timed_out` (`orchestrator.py`'s deadline branch), which the initial `unified_status` `CASE` left
  unmapped — it would have leaked `"timed_out"` as a literal into a feed whose docstring promised
  an 8-value closed vocabulary. Fixed in both backends (`timed_out` → `failed`); the corrected
  mapping (`jobs.status` now documented as 8 real values, including `cancel_requested`/`timed_out`
  which the pre-existing `04-data-contracts.md` row omitted) verified directly and full suite
  re-run.
- `uv run pytest`: **98 passed** before this session's edits, **98 passed** after (no test added,
  per K7 — not asked).

**Not verified in this session:** SSE transport, the fleet view UI, row controls, persisted view
state, command palette (Implementation Plan Steps 4–8) — genuinely not built yet, not a gap in this
task's own verification.

**Files touched:** `agent_monitoring/db_sqlite.py` (`list_activity`, `set_job_run_id`),
`agent_monitoring/db_postgres.py` (mirrors), `agent_monitoring/db.py` (re-exports),
`agent_monitoring/api.py` (`GET /api/activity`), `agent_monitoring/instrumentation.py`
(`RUN_ID_MARKER_PREFIX`, `start_run_record` marker print), `agent_core/orchestrator.py`
(`_extract_run_id_marker`, threaded stdout reader in `_run_job`).

**Decided during the session:** the `jobs.run_id` fix approach (fix the orchestrator, not the two
alternatives) — user's choice via AskUserQuestion, recorded here since it's a mid-task
implementation call, not a spec decision (no spec-plan Verified Decisions row for it).

**Docs reconciled:** `spec-plan.md` (Status line, Start here, Implementation Plan Steps 0–3,
Decisions Required table, Verified Decisions D2/D3, Planned Scope row 8, API Contract, Data
Changes, Implementation Plan step list, Risks), `decisions-required.md` (spec 05's row and closing
note), `direction-wedge.md` (dated entry), `.../map/01-feature-map.md` (F10), `.../map/02-module-graph.md`
(new `instrumentation.py::RUN_ID_MARKER_PREFIX` fan-in row), `.../map/04-data-contracts.md`
(§Status vocabularies — `jobs.status` corrected, new `unified_status` row), `.../map/05-surface-map.md`
(§2 new `GET /api/activity` row; §6 VS Code note updated now that the backend exists).

**Exactly where the next session starts:** write `tasks/02` for phase-d/05 (Implementation Plan
Steps 4–8 — SSE transport, the fleet view UI replacing `Dashboard`+`RunList`, row controls,
persisted view state, command palette) and implement it. `/api/activity` is ready for it to consume.

### Phase D spec 05 — `tasks/02` written (2026-08-24)

**Task-file authoring, no code.** Decisions were already closed (see the entry above); this
session wrote [tasks/02-fleet-view-frontend.md](../constitution/specs/phase-d/05-command-center-fleet-view/tasks/02-fleet-view-frontend.md)
covering Implementation Plan Steps 4–8 (SSE transport, the fleet view page replacing
`Dashboard`+`RunList`, row controls, persisted view state, command palette).

Read `agent_monitoring/api.py`'s existing routes (`get_identity`, `require_csrf_header`,
`api_pause_job`/`api_resume_job`/`api_cancel_job` at `api.py:1344,1354,1364`) and the frontend
(`api.ts`, `App.tsx`, `Nav.tsx`, `Dashboard.tsx`, `RunList.tsx`, `PipelineStages.tsx`) to ground the
task file in what already exists — `Nav.tsx` already links the org root to an "Activity" label with
no page behind it yet; `PipelineStages.tsx` and `StatusBadge` are named for reuse rather than
reinvention.

**Split into two sessions within the task file itself** (mirroring `phase-d/01`'s task 01 pattern),
since five steps spanning a new backend streaming route, a full page rewrite replacing two existing
pages, and three more frontend features is not one sitting:
- **2a** — Step 4 (SSE via `GET /api/activity/stream`, `StreamingResponse`, poll-and-diff since
  this codebase has no pub/sub mechanism, with an explicit polling fallback on disconnect) + Step 5
  (new `Activity` page at the org index route, `Dashboard.tsx`/`RunList.tsx` removed).
- **2b** — Step 6 (row controls: pause/resume/cancel with a confirm on cancel) + Step 7 (persisted
  view state via `URLSearchParams` + `sessionStorage` for scroll) + Step 8 (⌘K command palette).

**Docs reconciled:** `spec-plan.md` (Status line, Start here section).

**Not yet done:** the implementation itself — Session 2a has not started.

**Exactly where the next session starts:** implement `tasks/02` Session 2a (SSE transport + the
`Activity` page) per its own Evaluation Criteria. Record the `uv run pytest` and frontend
`tsc`/`build` baseline before the first edit, per the task file's Before-you-start #2.

### Phase D spec 05 — `tasks/02` Session 2a implemented (2026-08-24)

**Same session as the task-file authoring above** (continued rather than stopped, since the
decisions were already closed and the task file was just written). Implemented Implementation
Plan Steps 4–5: SSE live transport, and the `Activity` page replacing `Dashboard` + `RunList`.

**Baseline recorded first, per Before-you-start #2:** `uv run pytest` → **98 passed**;
`npx tsc -b` and `npm run build` (in `agent_monitoring/frontend/`) both clean, 52 modules.

**Step 4 — `GET /api/activity/stream`** (`agent_monitoring/api.py`): a `StreamingResponse`
(`text/event-stream`), org-scoped via the same `Depends(get_identity)` every other route uses.
Poll-and-diff loop over `db.list_activity(conn, identity.org_id, limit=200)` every 2.5s
(`ACTIVITY_STREAM_POLL_SECONDS`) — no pub/sub mechanism exists anywhere in this codebase, matching
D2's "smallest real answer." Emits only rows whose `unified_status` changed since the last tick
(every row on the first tick), keyed by `(kind, id)`; a `: keep-alive` comment line is sent on
ticks with no change so the connection stays visibly alive. Checks
`await request.is_disconnected()` each loop and exits cleanly. `frontend/src/api.ts::subscribeToActivity`
wraps `EventSource` (cookie auth is automatic on same-origin requests — no header wiring needed)
and returns an unsubscribe function; `onerror` is wired by the caller to fall back to polling.

**Step 5 — `Activity.tsx`** (`agent_monitoring/frontend/src/pages/Activity.tsx`, new): mounted at
the org index route in `App.tsx`, replacing `Dashboard`/`RunList` (D4). In-flight section
(`queued`/`running`/`waiting_on_human`/`paused`) above a history section, both fed by
`fetchActivity()` on load and merged with live rows arriving via `subscribeToActivity` — a
`live-indicator` shows live vs. polling state. Filters (`repo`/`agent`/`actor`/`status`, all
SQL-side per `tasks/01`) and grouping (`repo`/`action`/`actor`, client-side over the already-scoped
result set) live in the URL query string via `useSearchParams`, the same pattern `RunList.tsx`
used for its old `?action=` deep link. `Dashboard.tsx` and `RunList.tsx` deleted outright (not left
dead); `Agents.tsx`'s "Recent runs →" link updated from `/orgs/:orgId/runs?action=X` (route no
longer exists) to `/orgs/:orgId/?agent=X`, matching `Activity.tsx`'s filter param name. Added
`ActivityItem`/`UnifiedStatus` to `types.ts` and badge CSS for the four unified statuses that had
no existing `.badge-*` rule (`queued`, `waiting_on_human`, `paused`, `cancelled`/`rejected`).

**A real gap found, not closed in this session (flagged for 2b or later):** the spec's Functional
Behavior section calls for reusing `PipelineStages.tsx` in compact form per row for stage
progress (Planned Scope item 3). `GET /api/activity`'s response (fixed by `tasks/01`, already
implemented and verified — not reopened here) carries no per-row stage data, only
`unified_status`; adding it would mean extending a closed, verified task's contract. `Activity.tsx`
instead shows `StatusBadge` per row only. Left as an open item rather than silently dropped or
worked around by reopening `tasks/01`.

**Evaluation criteria — met and verified, by what signal:**
- `GET /api/activity/stream` is a `StreamingResponse` (confirmed via direct route inspection:
  `[r.path for r in app.routes]` includes `/api/activity/stream`), org-scoped via
  `Depends(get_identity)` (same dependency as the plain `GET /api/activity` route, read directly).
- The diff/change-detection algorithm itself — the actual new logic, independent of the ASGI
  transport — verified directly against a real SQLite DB: seeded one run via
  `db.record_run_start`, ticked the extracted diff function four times: tick 1 emitted the row
  (`running`), tick 2 emitted nothing (no change), then `db.record_run_complete(..., "succeeded")`
  was called and tick 3 emitted the row again (`succeeded`), tick 4 emitted nothing. Confirms the
  emit-on-change / silent-on-no-change / re-emit-on-flip behavior the route's loop implements.
- `Dashboard.tsx`/`RunList.tsx` no longer exist (`ls agent_monitoring/frontend/src/pages/`); no
  remaining import/reference in `App.tsx` (grep confirmed clean); the one dangling link in
  `Agents.tsx` was found and fixed.
- Org index route renders `Activity` — confirmed by reading the updated `App.tsx` route table.
- `npx tsc -b` — clean, zero errors. `npm run build` — clean, 51 modules (one fewer than the
  52-module baseline, consistent with two pages collapsing into one).
- `uv run pytest` — **98 passed** after, same as the recorded baseline (no test added, per K7 —
  not asked).

**Not verified in this session, and why:** live SSE push observed end-to-end in a running browser,
and the polling-fallback-on-dropped-connection behavior, per the task's own Evaluation Criteria for
2a. This sandbox could not bind a listening TCP port — every attempt to run `uvicorn`/the app as a
real server (via `nohup`, `setsid`, and plain backgrounding) exited immediately (code 139 or 144)
before serving a single request, including a minimal reproduction with the worker pool and digest
scheduler disabled; a `TestClient`/`httpx.ASGITransport` stream against the async generator also
never yielded a first chunk within an 8s timeout, which looks like a test-harness streaming
limitation rather than a route defect (the extracted diff logic behaves correctly against the same
DB calls the route makes). This is a genuine verification gap, not a claimed pass — flagging per
CLAUDE.md §5's "say which criteria you could not verify and why" rather than letting it pass
silently. Recommend the next session (or a manual check) open the real dev server
(`agent-cli serve` / `npm run dev`) in a normal terminal and confirm live updates and the polling
fallback in an actual browser before this line item is called verified.

**Files touched:** `agent_monitoring/api.py` (`GET /api/activity/stream`, `StreamingResponse`
import, `asyncio` import), `agent_monitoring/frontend/src/types.ts` (`ActivityItem`,
`UnifiedStatus`), `agent_monitoring/frontend/src/api.ts` (`fetchActivity`, `subscribeToActivity`,
`pauseJob`/`resumeJob`/`cancelJob` — the latter three added now since `api.ts` already needed the
import touch-up, wired into the UI in session 2b), `agent_monitoring/frontend/src/pages/Activity.tsx`
(new), `agent_monitoring/frontend/src/pages/Dashboard.tsx` (deleted),
`agent_monitoring/frontend/src/pages/RunList.tsx` (deleted), `agent_monitoring/frontend/src/App.tsx`
(routing), `agent_monitoring/frontend/src/pages/Agents.tsx` (fixed dangling link),
`agent_monitoring/frontend/src/index.css` (badge colors, `.live-indicator`).

**Docs reconciled:** `spec-plan.md` (Status line, Start here section),
`.../map/01-feature-map.md` (F10 — Invoked-by, Mechanism note, New, Gap),
`.../map/05-surface-map.md` (§2 new `GET /api/activity/stream` row and `GET /api/activity`
consumer note; §2 Web UI SPA-routing paragraph — `/runs` route removal, index now `Activity.tsx`;
new Activity/fleet-view-UI paragraph; Sessions UI paragraph's stale `RunList.tsx` reference reworded
past tense; VS Code extension row's stale "not built yet" claim about the web fleet view corrected).

**Not yet done / open for a future session:** Session 2b (row controls wired to
`pauseJob`/`resumeJob`/`cancelJob` — already added to `api.ts` but not yet called from any
component —, persisted scroll position, command palette); per-row stage progress (needs either a
richer `/api/activity` response or a per-row fetch, neither built); a real browser/dev-server check
of the live SSE path, per the verification gap above; the VS Code extension's fleet-view stand-in
panel still points at polling `GET /api/runs`, not the new web `Activity.tsx`/`/api/activity/stream`.

**Exactly where the next session starts:** either (a) a manual/dev-server check of session 2a's
unverified SSE criteria (`npm run dev` + `agent-cli serve`, open two browser tabs, pause a job in
one, confirm the other updates live; then block the stream and confirm polling picks up), or
(b) go straight into `tasks/02` Session 2b (row controls, persisted view state, command palette)
per its own Evaluation Criteria — its Before-you-start block does not require 2a's live-browser
check to be done first, only that 2a's own criteria it *can* verify (page renders, builds clean)
are met, which they are.

---

## 2026-08-24 — phase-d/05, tasks/02 session 2b (row controls, persisted view state, command palette)

**Steps 6–8 done**, per `tasks/02-fleet-view-frontend.md`. Frontend-only, per Before-you-start #3 —
no backend route/table touched.

**Baseline recorded first:** `uv run pytest` → **98 passed**; `npx tsc --noEmit` and `npm run
build` (in `agent_monitoring/frontend/`) both clean, 51 modules (same as 2a's close-out).

**Step 6 — row controls** (`agent_monitoring/frontend/src/pages/Activity.tsx`, new
`RowControls`): Pause/Resume/Cancel buttons per in-flight row, calling the existing
`pauseJob`/`resumeJob`/`cancelJob` (`api.ts`, already added in 2a but unwired). Read
`db_sqlite.py::pause_job`/`resume_job`/`cancel_job` directly to gate which button renders by
`unified_status`, rather than always showing all three and relying on the backend's 409: pause
only from `queued`, resume only from `paused`, cancel from `queued`/`paused`/`running`/
`waiting_on_human` (cancel still applies to a running subprocess under an unresolved approval).
Cancel requires `window.confirm()` — checked `Approvals.tsx`'s reject flow first per the task's
instruction; it uses a required-reason text field, not a confirm dialog, so there was no existing
confirm pattern to reuse. On success, calls the page's existing `load()` to refetch immediately
rather than waiting on the next SSE/poll tick.

**Step 7 — persisted view state**: filters/grouping were already persisted via `useSearchParams`
in session 2a (session 2a's own work, not re-done here). Added scroll position via
`sessionStorage`, keyed per org (`activity-scroll:{orgId}`) — restored once on first render after
data loads (not while `loading`, so it doesn't scroll against an empty page), saved on every
`scroll` event.

**Step 8 — command palette** (`agent_monitoring/frontend/src/components/CommandPalette.tsx`,
new; mounted in `App.tsx` next to `Nav`): ⌘K/Ctrl+K toggles it open (global `keydown` listener),
Escape closes. Lazy-loads `fetchActivity({})`, `fetchAgents()`, `fetchRepoConnections(orgId)` on
first open (not on every keystroke). Entries: a run jumps to `/orgs/:orgId/runs/:runId`; a repo
sets the Activity page's `?repo=` filter param (reusing step 7's URL-state, not a second filter
mechanism); an agent jumps to `/orgs/:orgId/agents/:name`; an approval is derived from activity
rows with `unified_status === "waiting_on_human"`, deep-linking to
`/orgs/:orgId/approvals#run-{run_id}` the way `PipelineStages.tsx` already does — no separate
`fetchApprovals()` call needed. **"Start a run" decision, made in this session, not asked of the
user first (documented here since it's an implementation-shape call within the task's own stated
discretion, not a product decision):** the task allowed either reusing an existing entry point or
building a minimal repo+agent-picker form posting to `POST /api/jobs`. Read
`agent_core/orchestrator.py`'s `enqueue_job` docstring and `agent_monitoring/api.py`'s
`_enqueue_reindex_job` — `POST /api/jobs`'s `argv` is passed verbatim to `agent-cli <action>`, and
is agent-specific (some actions want `--repo-path` to a local checkout, `onboard-repo`/`deploy`
want `--repo-url`); there is no existing `repo_id → argv` mapping in this codebase outside
`onboard-repo`'s own server-side resolution (`_enqueue_reindex_job`), and the frontend has never
called raw `POST /api/jobs` anywhere (`grep` confirmed). Building a generic picker would mean
guessing an argv contract this task never defined. Used the existing `startOnboarding`/
`reindexRepo` entry points instead (one per connected repo) — the smallest existing entry point,
per the task's own wording, and the only one with a real backend contract already verified.

**Evaluation criteria — met and verified, by what signal:**
- Row control gating matches the backend's actual valid-transition rules — verified by reading
  `pause_job`/`resume_job`/`cancel_job` directly (`db_sqlite.py:504-541`) and confirming
  `RowControls`'s `unified_status` conditions line up (`grep -n "unified_status" Activity.tsx`).
- Cancel requires `window.confirm()` before `cancelJob` fires — read directly in
  `RowControls.handleCancel`.
- `npx tsc --noEmit` and `npm run build` — both clean, 52 modules (one more than 2a's 51, the new
  `CommandPalette.tsx`).
- `uv run pytest` — **98 passed** after, same as baseline (no backend change, no test added, K7).

**Not verified in this session, and why:** the four live-browser criteria (SSE-driven row update
after pause/resume/cancel, cancel's confirm step in an actual click, reload-restores-filters/
scroll, ⌘K opening and its jump targets navigating correctly). Same gap 2a flagged, but this
session narrowed the cause: `agent-cli serve` does start and bind its port here (unlike 2a's
report of an immediate crash) — three attempts to hit `GET /api/me` after startup all 500'd. The
server log shows `agent_core/orchestrator.py`'s dispatch-loop and digest-scheduler background
threads each independently call `db_sqlite.py::get_connection` → `init_db` on their own first use,
racing Alembic's `command.stamp`/`command.upgrade` against each other and the request thread with
no migration lock; one run left `duplicate column name: tenant_id` (a migration re-applied) and
`KeyError` inside Alembic's own `EnvironmentContext.__exit__` (`_remove_proxy` racing a concurrent
context). This is a pre-existing concurrency bug in `init_db`'s startup path, not something this
session's frontend-only edits touched or could fix within task 02's scope (fixing it means editing
`db_sqlite.py`, explicitly out of bounds per Before-you-start #3). Flagging per CLAUDE.md §5
rather than letting it pass silently — recommend a dedicated session add a migration lock (or run
migrations once at process start before the worker/scheduler threads start) before the next
attempt at this manual check.

**Files touched:** `agent_monitoring/frontend/src/pages/Activity.tsx` (`RowControls`, scroll
persistence), `agent_monitoring/frontend/src/components/CommandPalette.tsx` (new),
`agent_monitoring/frontend/src/App.tsx` (mounts `CommandPalette`), `agent_monitoring/frontend/src/index.css`
(`.row-controls`, `.command-palette*`).

**Docs reconciled:** `spec-plan.md` (Status line), `.../map/01-feature-map.md` (F10 — heading,
Invoked-by, New, Gap rows), `.../map/05-surface-map.md` (§2 Activity/fleet-view-UI paragraph),
`docs/status/direction-wedge.md` (dated entry).

**Not yet done / open for a future session:** the live-browser verification above (blocked on the
Alembic race, not on any session-2b-specific behavior); "Nothing auto-submits to this queue" (F10's
long-standing gap, out of this spec's scope); the VS Code extension's fleet-view stand-in panel
still not pointed at the web `Activity.tsx`/SSE stream (F10 gap, phase-d/07's scope, not 05's).

**Exactly where the next session starts:** phase-d/05's frontend task is code-complete. Either (a)
fix the `init_db` migration race (a dedicated session — touches `db_sqlite.py`, likely wants an ADR
per K1 since it's a startup-sequencing seam) and then run the manual browser check this and the
prior session both deferred, or (b) move to the next spec in the D2-onward sequence
([decisions-required.md](../constitution/specs/phase-d/decisions-required.md) for what's still
open per spec) — phase-d/05 itself has no further Mode B work queued.

### `agent-cli serve` init_db race fixed — code-lane session, not a spec task (2026-08-26)

Picked up option (a) from the prior entry's "next session starts" line: the `init_db` migration
race blocking phase-d/05's four deferred live-browser criteria. This was a `/tech-change` session
against a named seam (`agent_monitoring/db_sqlite.py`/`db_postgres.py`), not a spec task file, so
tracked here rather than against a task number.

**Root cause, confirmed by tracing the call graph:** `agent_monitoring/api.py::create_app`'s
`lifespan` starts three daemon threads before serving (`JobWorkerPool`, `DigestScheduler`,
`SchedulerLoop`) via plain `.start()` calls that return immediately without waiting for each
thread's own first DB connection. Every `get_connection()` call — 37 call sites across the
codebase — runs `init_db(conn)` unconditionally, which is Alembic's `command.stamp`/
`command.upgrade`. With no coordination, the three background threads and the first request
thread could all invoke Alembic concurrently against the same SQLite file, producing
`duplicate column name: tenant_id` (a migration re-applied mid-race) and a `KeyError` inside
Alembic's `EnvironmentContext.__exit__`.

**Fix — written up first as [ADR 0025](../decisions/0025-init-db-serializes-alembic-with-a-process-lock.md)
per K1 before editing the seam:** a module-level `threading.Lock` in each backend module
(`_INIT_DB_LOCK`), guarding only the body of `init_db()`. No signature change in either module —
ADR 0007's mirrored-signature contract is untouched. Scope is explicitly intra-process only
(matches the existing single-process assumption already in `JobWorkerPool`/`DigestScheduler`); a
future horizontal-scaling spec would need to address this and the other two threads' lack of
leader-election together, not as an implied consequence of this fix.

**Evaluation — met and verified, by what signal:**
- `uv run pytest` — **122 passed**, same as the phase-3/05 baseline this repo currently sits at
  (no test added, K7).
- Started `agent-cli serve` against **5 separate fresh SQLite databases** (`AGENT_MONITORING_DB_PATH`
  pointed at an empty file each time) — the scenario most likely to trigger the race, since all 13
  Alembic revisions run from `0001_baseline` to head on every boot. All 5 logged a clean linear
  migration run (`0001_baseline` → ... → `0013_audit_reports`) with no interleaved/duplicate log
  lines, and `GET /api/me` returned `200` on every boot. Zero tracebacks, zero `duplicate column`
  or `KeyError` occurrences across all 5 server logs (grepped directly).

**Not verified, and why:** this fix makes the server reliably reachable, but does **not** perform
phase-d/05's actual live-browser checks (SSE-driven row updates after pause/resume/cancel, the
`window.confirm()` step on cancel, reload-restores-filters/scroll, ⌘K jump targets). This
environment has no browser-automation tool available (checked; none configured) — a real browser
is still required for those four criteria, independent of the boot fix. phase-d/05's Status line
updated to say so precisely, rather than repeating 2b's "sandbox cannot hold a live server" framing,
which this session's recon showed was not the actual blocker.

**Files touched:** `agent_monitoring/db_sqlite.py`, `agent_monitoring/db_postgres.py` (each: one
lock declaration, one `with` block around `init_db`'s existing body — no other change).

**Docs reconciled:** `docs/decisions/0025-*.md` (new ADR), `docs/status/backend-ui.md` (dated
entry), `docs/constitution/specs/phase-d/05-command-center-fleet-view/spec-plan.md` (Status line
corrected). No `map/` row changed — no surface, contract, module edge, agent, skill, adapter, or
env var was added; the fix is entirely inside an existing seam's existing behavior.

**Exactly where the next session starts:** phase-d/05's four live-browser criteria, now blocked on
browser access rather than a broken boot — needs a session with an actual browser (or Playwright/
similar) available. Separately, Phase D (01–09) is fully built; the next tier of unstarted work is
Phases 2–4's forward specs, still Mode A (undecided) except where already closed.

### phase-d/05's four live-browser criteria — verified with bootstrapped Playwright (2026-08-26)

Picked up the prior entry's "next session starts" line: the four live-browser Evaluation Criteria
in `tasks/02-fleet-view-frontend.md` (SSE-driven row updates, pause/resume/cancel-with-confirm,
persisted filters/scroll across reload, ⌘K command palette) that two prior sessions deferred for
lack of a browser-automation tool in this environment.

**Environment check, repeated first:** confirmed again that `chromium-cli` is not installed, Node
is 18.19.1 (Playwright's JS driver requires 20+), and no Python `playwright` package is present —
matches the prior session's finding exactly. `google-chrome-stable` (151.0.7922.173) **is**
installed system-wide, and PyPI is reachable, so the fix was to bootstrap Playwright's Python
binding rather than its JS one: `python3 -m venv` + `pip install playwright` in an isolated scratch
venv (not added to `pyproject.toml`/project deps), then `chromium.launch(executable_path=
"/usr/bin/google-chrome-stable")` — skips Playwright's own browser download entirely, drives the
real installed Chrome. Confirmed with the user before installing anything, since it's a new tool
in the environment.

**Setup:** rebuilt the frontend (`npm run build` — 52 modules, clean, matching 2b's count) to make
sure `/app` serves current code, then `agent-cli serve --port 8123` against a fresh
`AGENT_MONITORING_DB_PATH` (default `local` auth mode — no sign-in screen needed, matches
phase-d/01's no-login local path). Seeded jobs directly via `agent_monitoring.db_sqlite`'s own
`create_job`/status-update functions rather than real subprocesses — the task's own Evaluation
Criteria explicitly names this as valid ("changing a job's status elsewhere, e.g. via a direct
`db.update_job_status` call"). One job seeded `running` (fake, no real PID) and one `paused` (not
`queued`, so `claim_next_job`'s real dispatch loop — still running live in the same `agent-cli
serve` process — never claims it and starts a real subprocess mid-test); 15 more seeded directly to
`succeeded` so History had enough rows to make the page scrollable.

**Per-criterion result, each with the real signal observed:**
- **SSE live update, no reload:** flipped the `running` job to `waiting_on_human` via a direct DB
  write from outside the browser session; the open page showed the new status within one ~2.5s
  poll tick (`ACTIVITY_STREAM_POLL_SECONDS` in `api.py`) with no reload — confirmed both directions
  (flip and revert back to `running`).
- **Polling fallback:** monkey-patched `window.EventSource` in the page to close every stream
  immediately on construction (simulating a dropped/blocked SSE connection), flipped the job's
  status again, and the row still updated within one polling interval — confirms the documented
  degrade-to-polling path, not just the SSE path.
- **Pause/resume:** clicked Resume on the paused job (→ `queued`), then Pause on it again
  (→ `paused`) — both row-control clicks called the right endpoint and the displayed status
  updated to match.
- **Cancel confirm gate:** clicked Cancel, dismissed the native `confirm()` dialog — job stayed
  un-cancelled (verified via table text) — then clicked Cancel again and accepted — job disappeared
  from "In flight" and appeared in "History" as `cancelled`. Confirms the POST only fires after
  explicit confirmation, not before.
- **Persisted filters + scroll:** set an agent filter (row reflected in the URL as `?agent=...`),
  reloaded the page for real (`page.reload()`, not a SPA-internal navigation) — filter survived.
  Separately (an agent-filtered view had too few rows to actually scroll, so isolated this one):
  filtered to `status=succeeded` (16 matching rows, enough to scroll), scrolled to `y=500`,
  reloaded — `window.scrollY` was `500` again after reload, confirming the `sessionStorage`-backed
  restore in `Activity.tsx` actually re-applies on load rather than only saving.
- **Command palette:** ⌘K opened `.command-palette` from the Activity page; typing "review"
  surfaced both a matching run and a matching agent, grouped correctly (`RUNS` / `AGENTS`).

**Console/network check:** the only console error across the whole session was a `404` for
`/favicon.ico` (confirmed via direct `curl` — unrelated to any of this, browsers request it
automatically); zero application-level console or network errors.

**Files touched:** none in the repo — `agent_monitoring/frontend/dist/` was rebuilt locally
(gitignored, already untracked) and the test DB/scripts lived entirely in the scratch directory
outside the repo. `docs/constitution/specs/phase-d/05-command-center-fleet-view/spec-plan.md`'s
Status line updated to reflect full verification.

**Not verified / known limitation of this method:** the seeded "running"/"paused" jobs were direct
DB rows, not real dispatched subprocesses, so this did not re-verify the underlying job-execution
path itself (`JobWorkerPool`, already covered by orchestrator tests) — only the frontend's reaction
to status changes, which is what these four criteria are actually about. The Playwright venv and
downloaded nothing beyond the `playwright` pip package itself (no bundled Chromium download — it
drove the pre-existing system Chrome), and was left in the scratch directory, not installed
anywhere persistent.

**Exactly where the next session starts:** phase-d/05 is now fully verified — no open work remains
on it. Phase D (01–09) is fully built and verified end to end. The next tier of unstarted work is
Phases 2–4's forward specs, still Mode A (undecided) except where already closed by root ADRs — see
[decisions-required.md](../constitution/specs/phase-d/decisions-required.md) and the phase-2/3/4
spec directories for what each still needs a decision session on before it has `tasks/`.

---

## 2026-08-29 — phase-d/10 (unit D1), tasks/01 steps 1–5 (schema, hash helper, store, ingest, CLI)

**Session scope:** Mode B against [phase-d/10](../constitution/specs/phase-d/10-baseline-object-and-section-entity/spec-plan.md)
— the Baseline Object as versioned `Section` rows ([ADR 0047](../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)).
`tasks/01` is steps 1–5 of the Implementation Plan; **step 6 (the onboarding derive step) was NOT
done** — see the blocker below. `tasks/02` untouched.

**Test baseline:** `uv run pytest` → **140 passed** (recorded before the first edit; matches
runbook.md). **After:** **142 passed** — the two tests the spec's Success Criteria name
(`tests/agent_monitoring/test_baseline_sections.py`: normalization stability, real-change
detection). No regressions.

**Concurrency note — a second session landed migration `0016` mid-session.** `uv run alembic heads`
at session start reported `0015_approvals_assigned_to`. Partway through, `0016_run_cost_and_prompt_telemetry.py`
(phase-b/11 / unit P6, task 01) appeared on disk (untracked, no commit) and this session's `0017`
was rebased onto it (`down_revision = "0016_run_cost_and_prompt_telemetry"`). `alembic heads` is
linear and clean at `0017_baseline_sections`. P6's columns are additive-nullable on `runs` and do
not interact with D1. Flagged for the user — CLAUDE.md §10 says sessions run one at a time.

**Steps completed (1–5):**

- **Step 1 — migration `0017_baseline_sections`** (`agent_monitoring/migrations/versions/0017_baseline_sections.py`).
  Table columns exactly per spec § Data Changes; `UNIQUE(repo_connection_id, arc42_section)`;
  indexes `idx_baseline_sections_tenant`, `idx_baseline_sections_repo_connection`; `status` default
  `'observed'`. `downgrade()` drops both indexes then the table. Backend-neutral `op.*` (template:
  `0007`). **Verified (SQLite):** `alembic upgrade head` applies it; `downgrade -1` leaves no
  `baseline%` object; re-`upgrade head` clean. **Postgres NOT verified** — no local PG; ops are
  dialect-neutral, no branch on `dialect.name`.
- **Step 2 — `agent_monitoring/baseline_sections.py`** — `normalize_section_text()` (CRLF→LF, strip
  a leading agent banner, rstrip each line, collapse 3+ blank lines, single trailing newline) and
  `section_content_hash()` = `"sha256:" + sha256(normalize(...)).hexdigest()`. Importable by both
  backends and the API. **Verified:** `section_content_hash(t) == …(t+"\n\n") == …("  "+t) ==
  …(CRLF variant)`; `!= …(t + " …extra")`.
- **Step 3 — store fns, both backends, both `db.py` import lists:** `upsert_baseline_section(conn,
  org_id, *, id, repo_connection_id, arc42_section, text, produced_by=None)` — INSERT `version=1
  status='observed'` when absent; `version+1` + text/hash/produced_by/updated_at when the hash
  differs (`status` untouched); no-op return when the hash matches. `get_baseline_sections(conn,
  org_id, repo_connection_id)`, `get_baseline_section(conn, org_id, repo_connection_id,
  arc42_section)`. `org_id` a required positional (D10). **Verified:** router resolves
  `db.upsert_baseline_section` / `get_baseline_sections` / `get_baseline_section` under the sqlite
  backend; `db_postgres` defines all three; both parse. `upsert` twice identical → 1 row `version==1`;
  changed → `version==2 status='observed'`. `get_baseline_section` with the `org_id` arg dropped →
  `TypeError`.
- **Step 4 — `POST /api/baseline/sections`** (`agent_monitoring/api.py`, `BaselineSectionIngestRequest`
  + `api_ingest_baseline_section`). Same `get_identity` bearer-PAT dependency as `POST /api/runs`;
  `tenant_id` from the Identity; `404` when `repo_connection_id` is not the caller's. **Verified via
  a `TestClient` run:** no PAT → `401`; with PAT → `201 {arc42_section, version:1, status:"observed"}`;
  same body again → `version` still `1`; changed text → `version:2`; unknown connection → `404`.
- **Step 5 — `agent-cli report-baseline`** (`cmd_report_baseline` + `post_baseline_section` in
  `agent_core/hosted_client.py`). Sibling of `report-run`: reads `AGENT_PLATFORM_API_URL` +
  `AGENT_PLATFORM_PAT`; both unset ⇒ spool silently; fail-open to `~/.agent-platform/spool/baseline.jsonl`
  (separate file + `_flush_baseline_spool`, the smaller change vs. retrofitting the runs flusher);
  `--flush-only`. The shared spool helpers now take an optional `path` (default `SPOOL_PATH`).
  **Verified:** unset URL → writes `baseline.jsonl`, exit 0; bad URL → same (fail-open), exit 0.

**Files touched:** `agent_monitoring/migrations/versions/0017_baseline_sections.py` (new),
`agent_monitoring/baseline_sections.py` (new), `agent_monitoring/db_sqlite.py`,
`agent_monitoring/db_postgres.py`, `agent_monitoring/db.py`, `agent_monitoring/api.py`,
`agent_core/hosted_client.py`, `agent_core/cli.py`, `tests/agent_monitoring/test_baseline_sections.py`
(new). Docs: `docs/constitution/product/map/04-data-contracts.md` (the `baseline_sections`
contract), `map/05-surface-map.md` (the route + the `report-baseline` subcommand).

**Criteria NOT met / not verified, individually:**
- Postgres migration (no local PG) — code is dialect-neutral.
- Every criterion that depends on **step 6** (onboarding writes 3 rows `01/03/12`; re-onboard
  no-op; edit section 03 → `version 2`; standalone onboard writes no rows) — step 6 is deferred
  (blocker below).

**Blocker sending step 6 back to Mode A (user decision this session):** `tasks/01` step 6 and the
spec's *Existing System Fit* both assume "Product Understanding drafts sections 01/03/12" as arc42
prose. No built agent produces per-section arc42 prose — `ProductUnderstandingAgent.execute` builds a
structured `ProductUnderstandingContext`, and the dossier flow only flips `sections_json` status
strings, never content. There is no defined source text for `report-baseline` to ship. The user's
call: **stop and treat this as a Mode A question** (what is a baseline section's text / how does an
agent derive arc42 prose per section) — an ADR 0047 amendment or a new decisions-required row —
before wiring step 6 or any of `tasks/02`. Recorded in `direction-wedge.md` and the spec's Status
line.

**Exactly where the next session starts:** a **Mode A decision session on phase-d/10** to answer
"how is a `baseline_sections.text` produced" — the deterministic-derivation contract for arc42
sections 01/03/12 (and 11/10). Once that closes, `tasks/01` step 6 + `tasks/02` (dossier derivation
of 11/10, the `section_ratification` gate + guard, read API, SPA) become buildable. The table, the
hash rule, the store fns, `POST /api/baseline/sections` and `agent-cli report-baseline` are all in
place and verified; they have no caller yet.

---

## 2026-08-29 — phase-d/10 (unit D1), tasks/03 (the BaselineDeriver + the input-gate)

**Session scope:** Mode B against [phase-d/10](../constitution/specs/phase-d/10-baseline-object-and-section-entity/spec-plan.md)
`tasks/03` — Implementation Plan steps D1–D3, per [ADR 0048](../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md).
The onboarding / dossier callers (step 6a / 6b) are **not** in this task — they are `tasks/01`
and `tasks/02`. `tasks/01` steps 1–5 and `tasks/02` untouched.

**Test baseline:** `uv run pytest` → **142 passed** (recorded before the first edit; matches
runbook.md). **After:** **144 passed** — the two tests `tasks/03`'s Evaluation Criteria name
(`tests/agent_core/test_baseline_deriver.py`: input-document determinism; the input-gate skips the
LLM on an unchanged re-derivation). No regressions.

**Concurrency note:** the working tree still carries another session's uncommitted phase-b/11 (P6)
`tasks/02` work (`agent_core/agents/*`, `agent_monitoring/api.py`, frontend). Nothing in this task
touches P6's columns or code paths. Migration head at session start was `0017_baseline_sections`;
this task adds `0018`.

**Steps completed (D1–D3):**

- **D1 — the deriver + prompts.** `agent_core/baseline_deriver.py`: `assemble_input_document(section,
  …)` (deterministic dict from the loop agents' outputs — product-rules/README/codebase-map summary
  for 01/03/12, Change Impact + incidents for 11, Feature Build evidence for 10);
  `canonical_json` (sorted keys, volatile fields like `generated_at`/`mtime` stripped);
  `compute_input_digest(section, doc, prompt_version)` = `"sha256:" + sha256(canonical_json + "\n" +
  prompt_version)`; `load_section_prompt` (reads a `<!-- prompt_version: N -->` marker from
  `system.md`); `BaselineDeriver(llm_client).derive(section, doc)` — one `LLMClient.call` per section.
  `PRODUCED_BY` map. Prompt templates `agent_core/prompts/baseline/{01,03,12,11,10}/{system,user}.md`,
  all `prompt_version: 1`. **Not** a registered agent — not in `agent_core/agents/registry.py`, no
  capability card (grep-verified). **Verified:** `assemble_input_document` with keys supplied in two
  different orders → identical `canonical_json` → identical digest; a changed field → different
  digest; a changed `prompt_version` → different digest.
- **D2 — `input_digest` column + backend no-op.** Migration `0018_baseline_section_input_digest`
  (nullable text, additive, `drop_column` on downgrade). `upsert_baseline_section` (both backends,
  both `db.py` import lists — signature-compatible kwarg add) gains `input_digest`: a stored-digest
  match short-circuits to a no-op (no version bump, any text) **before** the content-hash rule; on a
  content-hash bump the new digest is stored; on identical content with a new digest the digest is
  refreshed without a bump; a null digest falls through to the old behaviour. `BaselineSectionIngestRequest`
  + `api_ingest_baseline_section` pass it through. **Verified (SQLite):** `alembic upgrade head`
  applies `0018`; `downgrade -1` drops the column with no residue; re-`upgrade` clean. Store-level:
  insert v1 → same digest + different text → still v1, text unchanged → new digest + new text → v2 →
  new digest + identical text → v2, digest refreshed → legacy call (no digest) → content-hash rule
  only. **Postgres NOT verified** — no local PG; SQL is parameterised and dialect-neutral, mirrors
  the sqlite branch exactly.
- **D3 — digest GET + runtime pre-check.** `GET /api/baseline/sections/digest` (`agent_monitoring/api.py`,
  cookie or bearer PAT, `?repo_connection_id&arc42_section` → `{input_digest, version}` / `404`).
  `agent_core/hosted_client.py::get_baseline_section_digest` (stdlib `urllib`, `404` → `None`, any
  other failure → `HostedClientError` = "proceed to draft"). `agent_core/cli.py`:
  `_post_or_spool_baseline` extracted from `cmd_report_baseline` (shared fail-open POST+spool);
  `derive_and_report_baseline_section(section, input_doc, *, llm_client, repo_connection_id,
  produced_by=None)` — computes the digest, GETs the stored one, **skips the LLM call + POST** on a
  match, else drafts and reports through the spool path. New `--input-digest` flag on `report-baseline`
  (flows into the body and the spool record). **Verified via `TestClient`:** digest before any row →
  `401` (no auth) / `404` (no row) / `404` (unknown connection); after ingest → `200
  {input_digest, version}`; ingest with a matching `input_digest` and different text → `version`
  stays `1`; changed digest+text → `version` `2`. **Verified via the CLI:** `report-baseline` with
  `AGENT_PLATFORM_API_URL` unset → spools `baseline.jsonl` (incl. `input_digest`), exit `0`; bad URL
  → fail-open spool, exit `0`. The counting-stub test drives `derive_and_report_baseline_section`
  three times: 1 LLM call, then 0 (digest match), then 1 (changed input) — total 2.

**Files touched:** `agent_core/baseline_deriver.py` (new), `agent_core/prompts/baseline/**` (new, 10
files), `agent_monitoring/migrations/versions/0018_baseline_section_input_digest.py` (new),
`agent_monitoring/db_sqlite.py`, `agent_monitoring/db_postgres.py`, `agent_monitoring/api.py`,
`agent_core/hosted_client.py`, `agent_core/cli.py`, `tests/agent_core/test_baseline_deriver.py`
(new). Docs: `map/02-module-graph.md`, `map/04-data-contracts.md`, `map/05-surface-map.md`, the
spec-plan Planned-Scope rows, `runbook.md`, `docs/status/agent-context.md`.

**Criteria NOT met / not verified, individually:**
- Postgres migration + Postgres `upsert_baseline_section` no-op branch — no local Postgres. Code is
  dialect-neutral and mirrors the verified SQLite path.
- Every criterion that depends on **step 6a / 6b** (onboarding writes 3 rows; a re-onboard makes no
  LLM call end-to-end; a dossier run writes 11/10) — those are `tasks/01` / `tasks/02`, not this
  task. The gate mechanism they rely on is verified here at the unit and API level.

**Exactly where the next session starts:** `tasks/01` step 6a — wire `derive_and_report_baseline_section`
into `cmd_onboard_repo` / `RepoOnboarder` for sections 01/03/12, with the LLM-config hard-fail
(Verified Decision D11). Then `tasks/02` (step 6b + the `section_ratification` gate/guard + read API
+ SPA). `BaselineDeriver`, the prompts, `input_digest` (migration `0018`), `GET
/api/baseline/sections/digest` and `derive_and_report_baseline_section` are all in place and verified.

---

## 2026-08-29 — phase-d/10 (unit D1), tasks/01 step 6a (onboarding derives 01/03/12)

**Session scope:** Mode B against [phase-d/10](../constitution/specs/phase-d/10-baseline-object-and-section-entity/spec-plan.md)
`tasks/01` step 6a only — wire the input-gated `BaselineDeriver` (`tasks/03`) into the org-scoped
onboarding path, with the LLM-config hard-fail (Verified Decision D11 / [ADR 0048](../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md) §4).
`tasks/02` (step 6b, the `section_ratification` gate + guard, the read API, the SPA) is **not** in
this session — proposed as the next one.

**Test baseline:** `uv sync --extra dev --extra monitoring && uv run pytest` → **144 passed**
(recorded before the first edit; matches runbook.md / the tasks/03 close-out). **After: 144 passed** —
no new committed tests (the spec names none for 6a; K7). No regressions.

**Concurrency note:** the working tree still carries another session's uncommitted phase-b/11 (P6)
`tasks/02` work. Nothing in step 6a touches P6's code paths. Alembic head unchanged
(`0018_baseline_section_input_digest`); this step adds no migration.

**Steps completed (6a):**

- **`RepoOnboarder.run` gains a `derive_baseline` callback** (`agent_core/agents/onboarding.py`):
  optional `Callable[[clone_dir, codebase_map], dict]`, invoked after the `product_rules` step and
  before the clone is deleted. A raise from it → `notify("derive_baseline", "error", …)` then
  re-raise → onboarding fails. Standalone `run()` with no callback is unchanged.
- **`cmd_onboard_repo` builds that callback only when `--org-id` *and* `--connection-id` are set**
  (`agent_core/cli.py`) — same gate as the existing `onboarding_state` persistence. Standalone CLI
  use passes `derive_baseline=None` and skips the step entirely.
- **`cli._derive_onboarding_baseline_sections(clone_dir, codebase_map, repo_connection_id)`** (new):
  `load_config(clone_dir, agent="baseline_deriver")` → **`config_has_credentials` false ⇒ raises
  `RuntimeError`** (mirrors `cmd_open_dossier`'s section-11 hard-fail, D11). Else builds the client,
  reads `constitution/product/product-rules.md` + `README*`, runs `ProductUnderstandingAgent`
  (deterministic, best-effort — a failure is logged, not fatal), and for each of `01`/`03`/`12`:
  `baseline_deriver.assemble_input_document(...)` → `cli.derive_and_report_baseline_section(...)`
  (the `tasks/03` input-gate: digest GET → skip LLM on match, else draft + fail-open spool).

**Evaluation criteria — met and verified** (scratch e2e
`scratchpad/verify_6a.py`: real temp DB + `TestClient` backend with `hosted_client.post_baseline_section`
/ `get_baseline_section_digest` monkeypatched to route to it, a counting stub `LLMClient`, a real
local git repo cloned, `RepoOnboarder._generate_map` faked):

- **PASS 1** — first org-scoped onboard → exactly 3 `baseline_sections` rows (`01`,`03`,`12`), all
  `status='observed'`, `version=1`, `ratified_against_version` NULL, `input_digest` non-null; stub
  `LLMClient` recorded 3 calls.
- **PASS 2** — unchanged re-onboard → **0** new LLM calls (digest GET matched), still 3 rows at
  `version=1`.
- **PASS 3** — README changed + committed → re-onboard re-drafts and section `01` → `version=2`
  (README feeds 01/03/12, so all three re-drafted — the per-section digest gate is what PASS 2
  proves; a change scoped to only §03's `dependencies` was not separately exercised, noted in
  `tasks/01`).
- **PASS 4** — `config_has_credentials` false, fresh connection → `cmd_onboard_repo` returns **1**,
  `repo_connections.onboarding_state.steps.derive_baseline.status == "error"`, **no** baseline rows.
- **PASS 5** — standalone `cmd_onboard_repo` (no `--org-id`) → returns 0, derive step skipped.
- **PASS 6** — `db.get_baseline_section` / `get_baseline_sections` raise `TypeError` without the
  `org_id` positional.
- `uv run pytest` → **144 passed**, no regressions.

**Criteria NOT verified, individually:**
- The Postgres `upsert_baseline_section` no-op branch and the `0018` migration on Postgres — no local
  PG (unchanged from `tasks/03`; dialect-neutral).
- A source change scoped to *only* section 03's input document bumping *only* 03 (PASS 3 changed the
  README, common to 01/03/12) — mechanism verified, exact scoping not.
- Live-model derivation — no SDK/provider credentials in the build env; the stub `LLMClient` exercises
  the full wiring.

**Files touched:** `agent_core/agents/onboarding.py` (the `derive_baseline` param + step),
`agent_core/cli.py` (`cmd_onboard_repo` wiring + `_read_first_file` + `_derive_onboarding_baseline_sections`).
Docs: `docs/constitution/product/map/01-feature-map.md` (F7b — "Derives baseline" row),
`map/02-module-graph.md` (the `derive_baseline` callback edge), `map/05-surface-map.md` (the
`report-baseline` caller note), the spec-plan (Planned Scope row 2, Implementation Plan step 6a,
Build progress), `tasks/01` (Status + criteria boxes), `runbook.md`, `docs/status/agent-context.md`.

**Exactly where the next session starts:** `tasks/02` — Implementation Plan steps 6b–12. In
`cmd_open_dossier`, capture Change Impact + Incident Learning outputs → `assemble_input_document("11", …)`
and Feature Build evidence → `assemble_input_document("10", …)` → `derive_and_report_baseline_section`
(both `observed`). Then the `section_ratification` `approvals` gate type + opener endpoint, the
resolve-path denormalization **and the invariant guard** (`status='ratified'` only via the resolve
path, with a matching `ratified_against_version`; every other write refuses — the guard's test ships),
the two `GET …/baseline[/{section}]` read routes, and the minimal SPA "Baseline" panel. Re-record the
pytest baseline (144) first. No staleness behaviour, no `persona` checks on other gate types.

---

## 2026-08-29 — phase-d/10 (unit D1), tasks/02 (11/10 derivation, section_ratification gate + guard, read API, SPA) — **D1 COMPLETE**

**Session scope:** Mode B against [phase-d/10](../constitution/specs/phase-d/10-baseline-object-and-section-entity/spec-plan.md)
`tasks/02` — Implementation Plan steps 6b–12. This is the last unbuilt task of unit D1.

**Test baseline:** `uv sync --extra dev --extra monitoring && uv run pytest` → **144 passed**
(recorded before the first edit; matches the `tasks/01` step 6a close-out). **After: 145 passed** —
+1 is the named invariant-guard test (K7: the guard's own test ships with the guard, nothing else).
No regressions.

**Concurrency note:** the working tree still carries other sessions' uncommitted `tasks/01` step 6a
(onboarding.py / cli.py) and phase-b/11 (P6) work. Nothing here conflicts; Alembic head unchanged at
`0018_baseline_section_input_digest` — **this task adds no migration** (the `approvals.type` set is an
app-level constant, not schema-enforced — `0017`'s own docstring says so, so `section_ratification`
is added as `api.SECTION_RATIFICATION_GATE`, no DDL).

**Steps completed:**

- **6b — dossier/PR run derives sections 11 and 10** (`agent_core/cli.py::cmd_open_dossier`). After
  Change Impact + Incident Learning run, `assemble_input_document("11", change_impact={report,
  blast_radius_score}, incident_records=[…])` from `context.change_impact_report` /
  `context.product_understanding.blast_radius_score` / `context.past_incidents` (their **existing**
  outputs — no agent re-invoked), then `derive_and_report_baseline_section` (the `tasks/03`
  input-gate). On a matched Feature Build run, `assemble_input_document("10",
  feature_build_evidence={run_id,status,report,pr_number})` → same path. `produced_by` =
  `baseline-deriver:change-impact+incident-learning` / `baseline-deriver:feature-build`. Wrapped in
  `cli._derive_dossier_baseline_section` — **best-effort**: a drafting/transport failure is logged,
  the dossier still opens (`cmd_open_dossier` has already hard-failed without a model upstream, so
  this is only about a live LLM/transport error mid-run; the fail-open spool is the real retry).
- **7 — `section_ratification` gate type + opener.** `db.create_section_ratification_approval` (both
  backends): `run_id=NULL`, `tenant_id`=org directly, `patch_data`={baseline_section_id,
  arc42_section, target_version}, `persona` recorded. `POST /api/baseline/sections/{id}/ratification`
  (`SectionRatificationOpenRequest{persona?}`) records the section's **current** `version` as target.
- **8 — resolve path denormalizes + enforces.** `api._approve_section_ratification` (wired into
  `approve_approval` before the gh-merge fallthrough): parse `patch_data` → if
  `section.version != target_version` raise `ValueError` (→ `409`, stale-on-arrival, never ratifies
  against the old version); else `db.ratify_baseline_section(status='ratified',
  ratified_against_version=version, ratified_by=resolver, ratified_at=now)` then
  `resolve_approval(approved)`. `reject_approval` gains `section_ratification` in its no-PR branch —
  closes the approval, section untouched (`observed`).
- **9 — the guard.** `upsert_baseline_section` (both backends) gains a `status` kwarg that **raises
  `ValueError`** for anything but `observed`. `db.ratify_baseline_section` is the sole writer of
  `'ratified'`. Test `test_upsert_baseline_section_refuses_to_write_ratified_status` ships in
  `tests/agent_monitoring/test_baseline_sections.py`.
- **10 — read API.** `GET /api/orgs/{id}/repos/{repo_id}/baseline` (list of `{arc42_section, version,
  status, ratified_against_version, updated_at}`) and `.../baseline/{arc42_section}` (+ `text`).
  Cookie/PAT, org-scoped via `_require_org_membership`.
- **11 — SPA.** `Settings.tsx::BaselinePanel` (rendered under `OnboardingPanel` in each connected-repo
  row): section rows with `arc42 §NN`, `v{version}`, and a visually distinct `observed`
  (`badge-queued`) / `ratified` (`badge-succeeded`) badge; `against v{n}` when ratified.
  **Display-only** — no ratify button (the gate is opened/resolved through the existing approval
  inbox; a ratify affordance is more than a small addition — spec step 11 explicitly permits
  display-only). `api.ts::fetchBaseline` + `BaselineSectionRow`.
- **12 — docs loop** (this entry; map rows; spec Status).

**Evaluation Criteria — met and verified** (scratch e2e `scratchpad/verify_02.py`: real migrated
temp DB + `TestClient`, two orgs, an overridden `Identity` per org):

- `GET …/baseline` → `200` list with `version`+`status`; `GET …/baseline/{section}` includes `text`. **PASS.**
- Cross-org token on another org's repo → `403`. **PASS.**
- `POST …/{id}/ratification` → `201`, `type='section_ratification'`, `persona` recorded, target = current `version`. **PASS.**
- `POST /api/approvals/{id}/approve` on that gate → section `status='ratified'`, `ratified_against_version == 1`, `ratified_by` = resolver. **PASS.**
- Reject instead → section stays `observed`, no version change. **PASS** (form must carry `csrf_token` — harness detail, not a code issue).
- Version bumps between gate-open and approve → approve **refused `409`** ("section 03 is now v2, but this gate was opened against v1"), section stays `observed`. **PASS.**
- Direct `upsert_baseline_section(status='ratified')` **raises `ValueError`**. **PASS** (in-suite test, `145 passed`).
- `grep` of the diff for notification/re-queue/stale-flag calls in the new code paths → none (only doc prose and the explicit "nothing is re-queued, flagged, or annotated" comment). **PASS.**
- `persona` checks on other gate types → none added (grep). **PASS.**
- SPA: `BaselinePanel` renders version + `observed`/`ratified` badge. `npm run build` (tsc + vite) clean. **PASS.**
- `uv run pytest` → **145 passed**, 1 warning, no regressions.

**Criteria NOT verified, individually:**
- **Opening a dossier against a PR adds rows 11 and 10** end-to-end — needs a full ephemeral clone +
  live Change Impact / Incident Learning / a matched Feature Build run + LLM credentials, none
  available in this env. The wiring is in `cmd_open_dossier` and mirrors the **verified** `tasks/01`
  step 6a onboarding path exactly (same `assemble_input_document` → `derive_and_report_baseline_section`
  helper); `assemble_input_document("11"/"10", …)` is unit-covered in `tests/agent_core/test_baseline_deriver.py`.
- **Postgres** — no local PG. `create_section_ratification_approval` / `ratify_baseline_section` /
  `get_baseline_section_by_id` / the `upsert` `status` guard are dialect-neutral and mirror the
  verified SQLite branch line-for-line (ADR 0007 seam).
- **Live-model derivation** — no SDK/provider credentials; the input-gate + spool wiring is exercised
  with stubs in `tasks/03` / `tasks/01` step 6a.

**Files touched:** `agent_monitoring/db_sqlite.py`, `agent_monitoring/db_postgres.py`,
`agent_monitoring/db.py` (both import lists), `agent_monitoring/api.py`, `agent_core/cli.py`,
`agent_monitoring/frontend/src/api.ts`, `agent_monitoring/frontend/src/pages/Settings.tsx`,
`tests/agent_monitoring/test_baseline_sections.py`. Docs: `map/01-feature-map.md` (F7c),
`map/04-data-contracts.md` (`baseline_sections` + new `section_ratification` gate type),
`map/05-surface-map.md` (3 new routes + `report-baseline` 11/10 caller note), the spec-plan
(Planned Scope rows 3/6/7/8/9, Implementation Plan, Success Criteria, Status line), `tasks/02`
(criteria boxes), `docs/status/agent-context.md`.

**Exactly where the next session starts:** unit **D1 is complete** — every task of `phase-d/10` is
built and verified (bar the Postgres + live-model gaps above, consistent across all D1 tasks). D1
unblocks **D3** (staleness propagation — now has a concrete trigger: a `baseline_sections.version`
past a `ratified_against_version`), **D4** (release sign-off — has the ratification mechanism), and
**D5**. See [unit-catalog.md](../roadmap/unit-catalog.md). Recorded gap unchanged: hosted onboarding
still makes no LLM call beyond the baseline derivation ([ADR 0048](../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
§Consequences / [not-built.md](not-built.md)).
