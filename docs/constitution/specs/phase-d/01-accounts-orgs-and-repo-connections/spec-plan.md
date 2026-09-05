# Spec Plan: Accounts, Organizations & Repo Connections

**Phase:** D — Product Surfaces
**Sequence:** D1 — the prerequisite for every other spec in this phase
**Depends on:** [phase-b/02](../../phase-b/02-read-api/spec-plan.md) (the API this puts a boundary around), [phase-1/08](../../phase-1/08-multi-tenant-registry/spec-plan.md) (tenant registry)
**Unblocks:** [ADR 0012](../../../../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md), [phase-2/04](../../phase-2/04-spec-approval-ui/spec-plan.md) Decision 1, [phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md) trigger
**Status:** `built` · 2026-08-23 · all three tasks complete (see [docs/status/phase-d-implementation-log.md](../../../../status/phase-d-implementation-log.md) for the four dated session entries and what each verified). The Settings screens (task 03 step 3) sit under a flat nav link, not the four-location shell — [phase-d/04](../04-workspace-shell-and-navigation/spec-plan.md) is what builds that shell and has not been scheduled yet.

> **D3's "auto-create a personal org on first sign-in" is retired.** This page is left as a
> retrospective record of what shipped here (review baseline — CLAUDE.md §2.4), not current
> behavior. [phase-b/36](../../phase-b/36-founder-link-org-founding-and-waiting-members/spec-plan.md)
> / [ADR 0091](../../../../decisions/0091-org-founding-is-founder-link-only-new-signins-wait.md)
> replaced it: org founding is founder-link-only, and a sign-in with no link waits with
> `org_id=None` until an admin adds the user to a team.

---

## ⚠️ Start here — how to run this spec

**Do not implement from this page.** It is the contract. The work is in
[`tasks/`](tasks/), in order, and **each task file opens with its own
"Before you start" block naming what to settle before the first edit.** Read that block first.

| Order | Task | Settle before starting |
|---|---|---|
| 1 | [01 — Alembic, identity tables, backfill](tasks/01-identity-tables-and-tenant-backfill.md) | **Split it into two sessions**: Alembic adoption over the existing schema (steps 1–3, verify against the baseline, commit) *then* tables + scoping (steps 4–6) |
| 2 | [02 — Auth mode, OIDC, tokens, scoped routes](tasks/02-auth-boundary-and-default-deny-scoping.md) | **How you will verify OIDC** — a real/containerized IdP, or an explicitly recorded deferral. Also: delete the caller-supplied `tenant_id` query params *first* |
| 3 | [03 — Sign-in, org, repo & token screens](tasks/03-sign-in-and-org-screens.md) | That `dashboard-spec.md` is **superseded** and must not be followed, despite being the most detailed screen inventory in the repo |

**Baseline:** `uv run pytest` → **81 passed** (2026-08-23, pre-change). Record it before your first
edit so you can tell your breakage from pre-existing state.

**Every decision is closed (D1–D11).** If a step reads like a choice, it is not one — the rejected
alternative is named in the ADR that step links to. Re-opening a closed decision, or taking the
cheaper branch of one, is the failure mode this spec was rewritten to prevent.

**The four regressions this spec exists to avoid** are in § Review Notes at the bottom. Read them
before you start, not at review time — each one passes a naive reading of the success criteria.

---

## Problem

There is no way for a human who is not sitting at the machine to use this product. The
monitoring API binds to localhost and has no authentication at all
([phase-b/02](../../phase-b/02-read-api/spec-plan.md)). Every user-facing capability the roadmap
proposes downstream — a PM approving a generated spec, an SRE receiving an incident digest, a
reviewer reading an audit — is specified for a person who cannot reach the screen.

The consequence shows up as the same blocker recorded three times:
[phase-2/04](../../phase-2/04-spec-approval-ui/spec-plan.md) calls auth *"the real blocker"*;
[ADR 0012](../../../../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md) is
decided-but-unbuildable for the same reason; and
[phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md) defers RBAC pending "a second
real approver" who has no way to sign in and become one.

This spec makes the web app something you log into, owned by an organization, with repos
connected to it.

---

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | Sign in on the web with a real identity | ❌ Not built | Generic OIDC, authorization code + PKCE (D1, [ADR 0020](../../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md)). The single item that unblocks the three blockers above |
| 2 | An organization as the ownership boundary | ❌ Not built | `tenant_id` exists on `runs`/`jobs` today and maps to this, but is enforced by nothing. `orgs.id` **is** the `tenant_id` (D8) |
| 3 | Invite a teammate to the org | ❌ Not built | Fires [phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md)'s "second real approver" trigger |
| 4 | Connect a repository to an org | ❌ Not built | Today the repo is a `--repo-path` flag on a CLI invocation. Stores cache-pod credentials, never a clone credential (D2, [ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)) |
| 5 | Tenant isolation actually enforced on reads and writes | ❌ Not built | [phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md) item 7. Mechanism fixed by D10 below — required positional `org_id` on every accessor |
| 6 | `tenant_id` on `approvals` | ❌ Not built | The column does not exist; noted in [phase-2/04](../../phase-2/04-spec-approval-ui/spec-plan.md) § Data Changes |
| 7 | A session the web holds, and a credential non-browser surfaces can hold | ❌ Not built | HttpOnly cookie for the browser; a revocable bearer PAT for the VS Code extension — D9, [ADR 0020](../../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md). Consumed by [07](../07-vscode-surface-parity/spec-plan.md) |
| 8 | Roles and permissions | — | **Deliberately not here** (D6 — no roles in v1). Identity first; roles are [phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md), whose own sequencing note is "identity → roles → routing → SLA → escalation" |
| 9 | Billing, plans, seat limits | — | Out of scope for Phase D — [ADR 0014](../../../../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md) |
| 10 | The **Platform Admin** boundary — internal auth, separate from any tenant org | ⬜ **Deferred, schema reserved** | Distinct from items 1–5, which are *tenant* identity. [vision/components/README.md](../../../../vision/components/README.md) § Platform 3 is explicit: *"Do not build one inbox or one approval flow for both — different auth, UI, and data boundaries."* D7 resolves this: **no `/platform/*` routes and no platform auth in v1, but the schema must carry a `platform_role` concept separate from `org_members`** — [ADR 0017](../../../../decisions/0017-platform-admin-boundary-reserved-not-built.md). This is a *required* deliverable of this spec, not an omission |
| 11 | A stated hosted-vs-local auth mode | ❌ Not built | The two postures in one codebase need an explicit switch, not an inference — D11 below |

---

## Existing System Fit

Most of the tenancy *shape* is already in the schema; what is missing is a caller identity to
check it against.

| Concern | Existing module | What is already there |
|---|---|---|
| Tenant column on runs | `agent_monitoring/db_sqlite.py:26` (`init_db`) | `runs.tenant_id TEXT`, `jobs.tenant_id TEXT NOT NULL DEFAULT 'local'` |
| Tenant column on approvals | `agent_monitoring/db_sqlite.py:26` | **Absent** — `approvals` has `id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at` |
| Tenant-scoped listing (SQL) | `agent_monitoring/db_sqlite.py:176`, `db_postgres.py:218` | `list_runs(conn, tenant_id=None, status=None, limit, offset)` — the path the API actually uses. The filter is **optional**, which D10 changes |
| Tenant-scoped listing (JSONL) | `agent_monitoring/history.py:140` | `AgentHistoryEngine.list_runs(self, tenant_id=None, limit=50)` — a **second, separate** read path over the JSONL trail ([ADR 0009](../../../../decisions/0009-jsonl-as-source-of-truth-audit-log.md)). No API route calls it today, but it is a method on the engine, not a module function taking `conn`. D10 applies to it too — do not conflate the two |
| **Unscoped accessors** | `db_sqlite.py` / `db_postgres.py` | `get_run(conn, run_id)`, `get_approval(conn, approval_id)`, `list_approvals(conn, status)`, `get_stats(conn)` take **no tenant argument at all**. These are the concrete places org A reads org B today |
| Accessor router | `agent_monitoring/db.py:30-61` | Re-exports each accessor **by name** from whichever backend is active. A signature change has to land in both backend modules *and* both import lists here |
| Tenant-scoped job claiming | `agent_monitoring/db_sqlite.py:358` | `claim_next_job(max_workers, max_per_tenant)` already enforces per-tenant concurrency |
| Job enqueue path | `agent_monitoring/db_sqlite.py` (`jobs`) | `jobs.tenant_id TEXT NOT NULL DEFAULT 'local'`. Root **R9** ([05](../05-command-center-fleet-view/spec-plan.md) D1) decided hosted/UI-initiated runs **enqueue** rather than run synchronously — which makes that `DEFAULT 'local'` a silent cross-tenant leak the moment 05 lands. This spec closes it; see § Data Changes |
| Backend router | `agent_monitoring/db.py` | Storage swaps SQLite↔Postgres behind one router ([ADR 0007](../../../../decisions/0007-storage-backend-router.md)) — any new table must land in **both** backends |
| API surface to protect | `agent_monitoring/api.py:213-458` | **20 routes**: `/api/runs*`, `/api/stats`, `/api/jobs*`, `/api/approvals*`, the server-rendered `/` `/runs/{id}` `/approvals` pages, the `/ui/approvals/*` form posts, and the SPA mount at `/app` |
| Session signing | `pyproject.toml:15` | `PyJWT[crypto]>=2.8.0` is already a **base** dependency — no new signing library needed |
| Client-chosen tenant (today's real hole) | `agent_monitoring/api.py:214`, `api.py:275` | `api_list_runs(tenant_id: Optional[str] = None, ...)` and `api_list_jobs(tenant_id=...)` accept `tenant_id` as a **caller-supplied query parameter**. The client picks its own tenant. See § Review Notes — removing these is part of the work, not a side effect of it |
| Secret resolution | `agent_core/secrets.py::SecretResolver` / `default_resolver()`, `agent_core/cli_config.py::load_config` | The OIDC client secret and every `repo_connections` credential reference resolve through these, not a new mechanism |
| Tenant registry | [phase-1/08](../../phase-1/08-multi-tenant-registry/spec-plan.md) | The webhook-side notion of a tenant. D8: `orgs.id` **is** that tenant id — one identifier, no second registry and no mapping table |

**Schema note that governs this spec:** `init_db`'s docstring states *"No migration framework
for v1 — single SQLite file, single tenant; schema changes are additive columns."* Adding users,
orgs, memberships, and repo connections is the first change that is **not** additive-column shaped.
D4 resolves it: **Alembic arrives here, `init_db` stops authoring DDL, and that docstring claim is
deleted rather than qualified** — [ADR 0019](../../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md).

---

## Functional Behavior

```
Sign in on the web (OIDC, auth code + PKCE)
  → a personal org is created automatically on first sign-in (D3)
  → connect a repository to the org
  → every run, job, approval and session created from then on carries that org
  → every read is scoped to orgs the signed-in identity belongs to
  → an invited teammate signs in and sees the same org's inbox
```

The local single-operator path must keep working unchanged: an unauthenticated local run resolves
to a default org (today's `'local'` tenant), so `agent-cli` on a developer machine does not require
a login. That is a hard constraint, not a convenience —
[ADR 0016](../../../../decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md).

### The two auth modes, made explicit (D11)

The seam between hosted and local is where isolation bugs will live, so it is a **configured
value, never an inference**:

- `AGENT_MONITORING_AUTH_MODE` = `local` (default) | `hosted`, resolvable from the same layered
  config as everything else (`config/local.json` → env var), read **once** at app startup into a
  single module-level setting that the auth dependency consults.
- **`local`**: no OIDC configuration is required, `/api/*` never returns 401, and the auth
  dependency resolves the default org for every request. This is today's behaviour, preserved.
- **`hosted`**: OIDC issuer/client id/client secret are **required at startup** — the app refuses
  to boot without them rather than falling back to `local`. Every `/api/*` route requires a cookie
  or bearer credential.
- Presence-of-config must **not** be the switch. "OIDC is configured, therefore we're hosted" fails
  open the moment a config load silently returns nothing.

---

## API Contract

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/me` | The signed-in identity and its org memberships — the call every surface makes first |
| `GET` | `/auth/login` | Start the OIDC authorization-code + PKCE flow |
| `GET` | `/auth/callback` | OIDC redirect target; sets the HttpOnly session cookie |
| `POST` | `/auth/logout` | Clear the session |
| `GET` | `/api/orgs` | Orgs the identity belongs to |
| `POST` | `/api/orgs` | Create an org |
| `POST` | `/api/orgs/{id}/invites` | Invite a teammate by email |
| `GET` | `/api/orgs/{id}/repos` | Repos connected to the org |
| `POST` | `/api/orgs/{id}/repos` | Connect a repo |
| `DELETE` | `/api/orgs/{id}/repos/{repo_id}` | Disconnect |
| `GET` | `/api/tokens` | List the caller's API tokens (never the secret — prefix + created/last-used only) |
| `POST` | `/api/tokens` | Mint a bearer PAT; the plaintext is returned **once** |
| `DELETE` | `/api/tokens/{id}` | Revoke a token |

**Existing routes change behaviour, not shape:** every `/api/*` route in `agent_monitoring/api.py`
gains an authenticated-identity dependency and filters by the caller's org. No existing path or
response shape is renamed — the SPA and the extension keep their contracts.

---

## Data Changes

All schema changes are **Alembic revisions**, not edits to `init_db`
([ADR 0019](../../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md)).
Every revision must apply to **both** backends ([ADR 0007](../../../../decisions/0007-storage-backend-router.md)).

**New tables:**

- **`users`** — `id`, `email` (unique), `display_name`, `oidc_subject` (unique; the IdP `sub` claim),
  `created_at`. `oidc_subject` is what a returning sign-in matches on; email may change.
- **`orgs`** — `id`, `name`, `created_at`. **`orgs.id` is the value written to `runs.tenant_id`,
  `jobs.tenant_id` and `approvals.tenant_id`** (D8). No separate tenant table.
- **`org_members`** — `(org_id, user_id, created_at)`, unique on the pair. **No role column** (D6).
- **`platform_roles`** — `(user_id, role, created_at)`. **Required by
  [ADR 0017](../../../../decisions/0017-platform-admin-boundary-reserved-not-built.md), written in
  v1, read by nothing in v1.** It exists so a future Platform Admin boundary is an additive change.
  It must be a *separate table from `org_members`* — platform access is never inferable from
  membership or from being the sole member of an org. A v1 code comment saying "reserved; see
  ADR 0017" is part of the deliverable, so the next session does not delete it as dead schema.
- **`api_tokens`** — `id`, `user_id`, `org_id`, `name`, `token_hash`, `prefix`, `created_at`,
  `last_used_at`, `expires_at`, `revoked_at`. Backs the bearer PAT in
  [ADR 0020](../../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md). The
  plaintext is never stored.
- **`repo_connections`** — see below.

**`repo_connections` columns** (this replaces the earlier hand-wave of "connection metadata"):

`id`, `org_id`, `provider` (`github` | `gitlab` | `bitbucket`), `remote_url`, `default_branch`,
`cache_mode`, `cache_config`, `created_at`, `last_verified_at`.

`cache_mode` is the [ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)
shape, and it is the column that keeps the security posture honest:

| `cache_mode` | What `cache_config` holds | v1? |
|---|---|---|
| `customer_vpc` | A reference (via the existing secret resolver) to credentials that let the control plane **stand up and tear down a cache pod in the customer's cloud account** — cloud, region, target account/project/subscription. Never a repo clone credential; the pod pulls the code inside the customer's own boundary | ✅ **Default posture.** Whether v1 *implements* pod orchestration is [06](../06-onboarding-and-first-run/spec-plan.md)'s concern — this spec only stores the connection |
| `our_pods` | A reference to a **repo-read credential** scoped to our cache pods, opt-in per connection | ✅ Column supported in v1; the opt-in path |
| — | A durable clone credential | ❌ **Explicitly rejected** by ADR 0015 |

**There is no `access_token` column on `repo_connections`.** Credentials are references resolved
through `agent_core/secrets.py::SecretResolver`, never plaintext in the row. A reviewer seeing a token column in this
table should reject the change: it is the exact shape ADR 0015 ruled out.

**Additive columns on existing tables:**

- `approvals.tenant_id` — closing the gap [phase-2/04](../../phase-2/04-spec-approval-ui/spec-plan.md) flagged.
- `jobs.tenant_id` — the column exists but carries `NOT NULL DEFAULT 'local'`. **The default is
  dropped in *both* places**: the SQL `DEFAULT 'local'` (`db_sqlite.py:75`) and the Python-level
  default on `create_job(conn, action, args_json, tenant_id: str = "local", ...)`
  (`db_sqlite.py:314`, mirrored in `db_postgres.py`). Dropping only the SQL default leaves the leak
  intact, because the Python default still supplies `'local'` on every insert. This is the R9 consequence: once
  [05](../05-command-center-fleet-view/spec-plan.md) routes hosted runs through the queue, a
  defaulted `'local'` puts a hosted tenant's job in the local org's queue. Local-mode enqueues
  supply the default org id explicitly, exactly like every other caller.

**Backfill (a data migration, not a script):** create the default org, map every existing
`tenant_id` value (today `'local'`) to it, and populate `approvals.tenant_id` from each approval's
parent run. Existing rows must not be dropped — the run history the dashboard already renders has
to survive.

---

## Contracts

- **The JSONL trail stays the source of truth** ([ADR 0009](../../../../decisions/0009-jsonl-as-source-of-truth-audit-log.md)).
  Identity is written *into* the trail alongside the run, never into a separate store the trail
  can drift from.
- **No agent logic learns about auth.** Authentication is an API-boundary concern; nothing in
  `agent_core/agents/` may require a signed-in user, or the CLI and plugin paths break.
- **Both storage backends or neither** ([ADR 0007](../../../../decisions/0007-storage-backend-router.md)),
  and one Alembic revision history serving both ([ADR 0019](../../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md)).
- **Every identity field tolerates an anonymous/local actor**
  ([ADR 0016](../../../../decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md)) —
  `users` rows are a hosted concept; a local run resolves to the default org with no user row.
- **No new dependency reaches the local path.** `authlib` and `alembic` go in the `monitoring`
  extra, not the base install.

---

## Risks & Open Questions

- **This is the largest single change in Phase D**, and everything else in the phase is blocked
  behind it. Under-scoping it (auth without tenant enforcement) produces a login screen over a
  shared database — worse than no auth, because it looks safe.
- Enforcement has to be *default-deny at the query layer*, not a check sprinkled per route.
  Every one of `api.py`'s 20 routes is a place to forget it. D10 makes forgetting a `TypeError`;
  the risk that remains is a reviewer accepting a re-added default value.
- The local no-login path and the hosted path are two auth postures in one codebase. D11 makes the
  seam an explicit configured mode; the residual risk is a code path that consults something other
  than that mode.
- **Credential custody, restated after [ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md):**
  a repo connection stores *cache-pod* credentials (customer-VPC default) or an opt-in repo-read
  credential for our pods — never a durable clone credential, and never plaintext in the row. The
  earlier framing of this risk ("storing a repo connection implies storing a credential to reach
  that repo") predated ADR 0015 and overstated what is stored.
- `platform_roles` ships unread. The risk is a later session deleting it as dead schema; the code
  comment pointing at ADR 0017 is the mitigation.

---

## Implementation Plan

| # | Step | Files touched | Done when |
|---|---|---|---|
| 1 | **Adopt Alembic before any schema change.** Add `alembic` to the `monitoring` extra; `alembic.ini` at repo root, revisions in `agent_monitoring/migrations/`. Revision `0001_baseline` reflects today's shipped schema exactly. Existing databases are **stamped**, not upgraded from empty. `init_db` keeps its name and call sites but its body becomes "upgrade to head"; every `CREATE TABLE IF NOT EXISTS` leaves `db_sqlite.py`/`db_postgres.py`, and the "no migration framework" docstring is deleted | `pyproject.toml`, `alembic.ini`, `agent_monitoring/migrations/`, `db_sqlite.py`, `db_postgres.py` | A fresh SQLite install and a fresh Postgres install both reach the same head revision through the same revisions; an existing SQLite file is stamped and untouched |
| 2 | Identity tables as revisions: `users`, `orgs`, `org_members`, `repo_connections`, `api_tokens`, and **`platform_roles`** (reserved, unread — [ADR 0017](../../../../decisions/0017-platform-admin-boundary-reserved-not-built.md)) | `agent_monitoring/migrations/` | Both backends at head have identical tables; `platform_roles` exists and carries its ADR 0017 comment |
| 3 | `approvals.tenant_id` added; `jobs.tenant_id`'s `DEFAULT 'local'` dropped; data migration backfilling existing rows to the default org | `agent_monitoring/migrations/` | No existing row loses its history; every `approvals` row has a `tenant_id`; no enqueue path relies on a defaulted tenant |
| 4 | **Make scope structural (D10).** Every accessor in `db_sqlite.py`/`db_postgres.py`/`history.py` takes `org_id` as a **required positional parameter** — no default, no `Optional`. `list_runs(tenant_id=None, ...)` becomes `list_runs(conn, org_id, ...)` | `db_sqlite.py`, `db_postgres.py`, `history.py`, all callers | Deleting a call site's `org_id` argument is a `TypeError`, not a full-table read |
| 5 | **The auth mode switch (D11).** `AGENT_MONITORING_AUTH_MODE` resolved once at startup; `hosted` refuses to boot without OIDC config; `local` resolves the default org and never 401s | `agent_monitoring/api.py`, `agent_core/cli_config.py` | Starting in `hosted` with no issuer configured fails loudly at boot |
| 6 | **OIDC login + session cookie.** `authlib`'s Starlette integration for authorization code + PKCE; issuer/client id from layered config, client secret through the existing secret resolver; `/auth/login`, `/auth/callback`, `/auth/logout`; an `HttpOnly; Secure; SameSite=Lax` cookie carrying a PyJWT-signed session reference with a short, activity-refreshed lifetime | `agent_monitoring/api.py`, `pyproject.toml` | A real OIDC round trip lands a cookie and `GET /api/me` answers |
| 7 | **Bearer PAT.** Mint/list/revoke routes over `api_tokens`; plaintext shown once, stored hashed. One auth dependency reads cookie **or** `Authorization: Bearer` and resolves both to the same `(user, org)` — [ADR 0020](../../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md) | `agent_monitoring/api.py` | A minted token authenticates a `curl`; revoking it stops working immediately |
| 8 | Thread the resolved org through all 20 routes, and **delete the caller-supplied `tenant_id` query parameters** on `api_list_runs`/`api_list_jobs`. Add the org/invite/repo routes | `agent_monitoring/api.py` | A caller in org A cannot read org B's run **by id**, and cannot reach org B by naming it in a query string; permission-denied is distinguishable from not-found |
| 9 | Auto-create a personal org on first sign-in (D3) | `agent_monitoring/api.py` | A first-time user reaches a working org with no org-creation screen |
| 10 | Sign-in, Settings (members, invites, connected repos, API tokens) in the SPA | `agent_monitoring/frontend/src/`, `components/Nav.tsx` | A new user reaches an empty org and connects a repo without a terminal |

### The invariant to encode in code, not prompt

Scope is applied **where the query is built**, not at each route handler, and the mechanism is
D10's required positional `org_id`. A route that forgets the filter must fail to *call*, not fail
to *filter*. **An `org_id: Optional[str] = None` keyword parameter is the specific regression to
reject at review** — it fails open, which is worse than no scoping because it looks scoped.

---

## Decisions Required Before Implementation

**All decisions this spec owned are answered.** The table is kept for the record; every row is
struck. See § Verified Decisions for what was decided.

| # | Decision | Options | Why it can't be defaulted |
|---|---|---|---|
| 1 | ~~**Identity provider**~~ **RESOLVED 2026-08-23** | GitHub OAuth; a generic OIDC provider; email magic link | GitHub OAuth makes repo connection nearly free and ties the product to one git host |
| 2 | ~~**Does the hosted app run agents, or only observe them?**~~ **RESOLVED 2026-08-23** | Hosted execution; or hosted UI over runs executed on the user's own machine/CI | Changes whether `repo_connections` stores a credential at all |
| 3 | ~~**Org creation model**~~ **RESOLVED 2026-08-23** | Auto-create a personal org on first sign-in; or explicit create-then-invite | Affects onboarding ([06](../06-onboarding-and-first-run/spec-plan.md)) and whether a solo user ever sees an org concept |
| 4 | ~~**Migration story**~~ **RESOLVED 2026-08-23** | Introduce a migration tool now; or keep `CREATE TABLE IF NOT EXISTS` plus a one-off backfill script | `init_db` explicitly says "no migration framework"; this is the first non-additive change |
| 5 | ~~**Does local mode keep working with no login?**~~ **RESOLVED 2026-08-23** | Yes, default org; or require sign-in everywhere | Requiring login everywhere breaks the plugin/CLI wedge ([ADR 0008](../../../../decisions/0008-local-first-distribution-via-claude-code-plugin.md)) |
| 6 | ~~**Roles in v1?**~~ **RESOLVED 2026-08-23** | No — identity only; or a minimal owner/member split now | "Who can invite" and "who can disconnect a repo" are role questions that surface immediately |
| 7 | ~~**Does the Platform Admin boundary get built here, or deferred?**~~ **RESOLVED 2026-08-23** | Build the second auth boundary now; or defer `/platform/*` | [vision/components/README.md](../../../../vision/components/README.md) forbids one auth/inbox serving both tenant and platform operations |
| 8 | ~~**Is an org the same thing as a `tenant_id`?**~~ **RESOLVED 2026-08-23** | Yes — `orgs.id` *is* the `tenant_id`; or orgs are a new layer above tenants | Every row written before this spec ships carries the old identifier |
| 9 | ~~**What form does the session/extension credential take?**~~ **RESOLVED 2026-08-23** | Cookie + PAT; bearer JWT everywhere; cookie everywhere | This spec and [07](../07-vscode-surface-parity/spec-plan.md) D1 were each deferring to the other |
| 10 | ~~**What makes default-deny structural?**~~ **RESOLVED 2026-08-23** | Required positional `org_id`; a scoped-connection wrapper; both | "Apply scope where the query is built" is an instruction, not a mechanism |
| 11 | ~~**How does the process know it is hosted or local?**~~ **RESOLVED 2026-08-23** | Explicit config/env mode; or infer from OIDC config presence | Inference fails open; `api.py` has no such concept today |

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|---------------|------|
| D1 | Identity provider: **generic OIDC** from day one, not GitHub OAuth or magic link. Repo connection (GitHub/GitLab/Bitbucket OAuth) is a separate flow layered on top of OIDC login | User | 2026-08-23 |
| D2 | Hosted app **never runs agents on its own compute against a durable clone**; it orchestrates a read-only, per-run/evicted cache (customer-VPC by default, our pods opt-in; Azure/AWS/GCP only). `repo_connections` stores cache-pod credentials, not a clone credential. See [ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) | User | 2026-08-23 |
| D3 | **Auto-create a personal org on first sign-in.** The user becomes its only member; a solo user never encounters an org-creation step. Naming, inviting and additional orgs live in Settings. Chosen over explicit create-then-invite because it keeps [06 Onboarding](../06-onboarding-and-first-run/spec-plan.md) to a single step and mirrors the local default-org behaviour D5 preserves | User | 2026-08-23 |
| D4 | **Introduce a real migration framework now** — Alembic, one revision history for both backends, `init_db` retired as a DDL author, existing databases stamped at a baseline revision. See [ADR 0019](../../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md) | User | 2026-08-23 |
| D5 | **Yes — local mode keeps working with no login**, default org as § Functional Behavior describes. The CLI/plugin stays fully independent of accounts/orgs. See [ADR 0016](../../../../decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md) | User | 2026-08-23 |
| D6 | **No roles in v1** — anyone in the org has full access, matching [phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md)'s existing deferral. `org_members` has no role column | User | 2026-08-23 |
| D7 | **Deferred, but reserved** — no `/platform/*` or platform-admin auth built now; a `platform_roles` table separate from `org_members` ships in v1, written and read by nothing, so the boundary is additive later. See [ADR 0017](../../../../decisions/0017-platform-admin-boundary-reserved-not-built.md) | User | 2026-08-23 |
| D8 | **Yes — `orgs.id` is the `tenant_id`**, one identifier used everywhere. Existing [phase-1/08](../../phase-1/08-multi-tenant-registry/spec-plan.md) registry rows get an org record; no dual-identity mapping table | User | 2026-08-23 |
| D9 | **HttpOnly session cookie for the browser; a revocable bearer PAT for the VS Code extension and any other non-browser client.** OIDC flow is authorization code + PKCE via `authlib`; the session reference is signed with the already-present `PyJWT[crypto]`. This closes the circular deferral with [07](../07-vscode-surface-parity/spec-plan.md) D1. See [ADR 0020](../../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md) | User | 2026-08-23 |
| D10 | **Default-deny is enforced by a required positional `org_id` on every data accessor** — no default value, no `Optional`. Omitting it raises `TypeError` rather than returning an unscoped result. A scoped-connection wrapper was considered and rejected for v1: it rewrites how the CLI, worker and tests obtain a connection, in the phase's already-largest spec | User | 2026-08-23 |
| D11 | **An explicit `AGENT_MONITORING_AUTH_MODE` (`local` default / `hosted`)**, resolved once at startup through the existing layered config. `hosted` refuses to boot without OIDC config. Inferring the mode from the presence of OIDC settings is rejected — it fails open | User | 2026-08-23 |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Anti-bloat** | Reuses the existing `tenant_id` shape, the existing API routes, the existing secret resolver and the already-present `PyJWT`; adds an identity boundary, not a second platform |
| **HITL model** | [product/hitl-decision-model.md](../../../../product/hitl-decision-model.md) already names *who* approves what; this makes those people addressable |
| **Storage seam** | [ADR 0007](../../../../decisions/0007-storage-backend-router.md) — both backends or neither; [ADR 0019](../../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md) — one revision history serving both |
| **Local-first** | [ADR 0016](../../../../decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md) — no new dependency and no new requirement reaches the CLI/plugin path |

---

## Success Criteria

- [ ] A person who has never touched the machine can sign in on the web and see their org
- [ ] First sign-in lands in a personal org with no org-creation step (D3)
- [ ] An invited teammate signs in and sees the same pending approvals
- [ ] A caller in org A gets nothing when requesting org B's run by id
- [ ] No `/api/*` route accepts a `tenant_id` (or `org_id`) query parameter from the client
- [ ] Removing the `org_id` argument from any accessor is a `TypeError`, not a full-table read
- [ ] `agent-cli` on a developer machine still runs with no login and no OIDC configuration
- [ ] Starting in `hosted` mode with no OIDC config fails at boot rather than serving unauthenticated
- [ ] A minted PAT authenticates the extension; revoking it takes effect immediately
- [ ] Existing run history is still visible after the backfill
- [ ] A fresh SQLite install and a fresh Postgres install reach the same Alembic head
- [ ] `platform_roles` exists at head, is written and read by nothing, and carries its ADR 0017 comment
- [ ] No `access_token`-shaped plaintext credential column exists on `repo_connections`

---

## Review Notes

When picked up, the four regressions to reject:

1. **A caller-supplied `tenant_id` surviving anywhere in `api.py`.** `api_list_runs` and
   `api_list_jobs` currently take `tenant_id` as a **query parameter**, so a client names its own
   tenant. Threading the authenticated org through while leaving that parameter in place produces
   an auth boundary a caller overrides with `?tenant_id=<other-org>` — a login screen over a shared
   database, which is exactly the failure § Risks names. The parameter must be **deleted**, not
   defaulted, not validated: the org comes from the credential and from nowhere else.
2. **`org_id: Optional[str] = None`** on any accessor — fails open, defeats D10.
3. **`CREATE TABLE IF NOT EXISTS` surviving alongside Alembic** — two sources of schema truth, and
   the SQLite/Postgres drift is silent ([ADR 0019](../../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md)).
4. **A plaintext credential column on `repo_connections`** — the exact shape
   [ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) rejected.
5. **`platform_roles` omitted as "unused"** — its being unused in v1 is the point
   ([ADR 0017](../../../../decisions/0017-platform-admin-boundary-reserved-not-built.md)).
