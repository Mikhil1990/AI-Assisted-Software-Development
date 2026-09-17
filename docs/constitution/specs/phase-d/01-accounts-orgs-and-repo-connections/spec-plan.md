# Spec Plan: Accounts, Organizations & Repo Connections



**Status:** `built` · 2026-08-23 · all three tasks complete (see [docs/status/phase-d-implementation-log.md](../../../../status/phase-d-implementation-log.md) for the four dated session entries and what each verified). The Settings screens (task 03 step 3) sit under a flat nav link, not the four-location shell — [phase-d/04](../04-workspace-shell-and-navigation/spec-plan.md) is what builds that shell and has not been scheduled yet.

---

## Start here

- Implements web sign‑in via generic OIDC and creates a personal org on first login.
- Introduces orgs as the tenancy boundary and lets users invite teammates and connect repositories.
- Enforces tenant isolation on all reads/writes via required `org_id` and adds `tenant_id` to approvals.
- Provides two auth modes (`local` for unauthenticated CLI use, `hosted` for authenticated web/IDE access) with HttpOnly cookies and revocable PATs.
- Adds schema migrations via Alembic and reserves a `platform_roles` table for a future platform‑admin boundary.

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

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| D6 | **No roles in v1** — anyone in the org has full access, matching [phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md)'s existing deferral. `org_members` has no role column | User | 2026-08-23 |
| D8 | **Yes — `orgs.id` is the `tenant_id`**, one identifier used everywhere. Existing [phase-1/08](../../phase-1/08-multi-tenant-registry/spec-plan.md) registry rows get an org record; no dual-identity mapping table | User | 2026-08-23 |
| D10 | **Default-deny is enforced by a required positional `org_id` on every data accessor** — no default value, no `Optional`. Omitting it raises `TypeError` rather than returning an unscoped result. A scoped-connection wrapper was considered and rejected for v1: it rewrites how the CLI, worker and tests obtain a connection, in the phase's already-largest spec | User | 2026-08-23 |
| D11 | **An explicit `AGENT_MONITORING_AUTH_MODE` (`local` default / `hosted`)**, resolved once at startup through the existing layered config. `hosted` refuses to boot without OIDC config. Inferring the mode from the presence of OIDC settings is rejected — it fails open | User | 2026-08-23 |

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

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
