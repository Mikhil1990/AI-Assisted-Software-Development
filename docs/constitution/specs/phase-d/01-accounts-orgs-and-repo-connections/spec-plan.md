# Spec Plan: Accounts, Organizations & Repo Connections

**Phase:** D — Product Surfaces
**Sequence:** D1 — the prerequisite for every other spec in this phase
**Depends on:** [phase-b/02](../../phase-b/02-read-api/spec-plan.md) (the API this puts a boundary around), [phase-1/08](../../phase-1/08-multi-tenant-registry/spec-plan.md) (tenant registry)
**Unblocks:** [ADR 0012](../../../../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md), [phase-2/04](../../phase-2/04-spec-approval-ui/spec-plan.md) Decision 1, [phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md) trigger
**Status:** ❌ Not built — forward spec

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
| 1 | Sign in on the web with a real identity | ❌ Not built | The single item that unblocks the three blockers above |
| 2 | An organization as the ownership boundary | ❌ Not built | `tenant_id` exists on `runs`/`jobs` today and maps to this, but is enforced by nothing |
| 3 | Invite a teammate to the org | ❌ Not built | Fires [phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md)'s "second real approver" trigger |
| 4 | Connect a repository to an org | ❌ Not built | Today the repo is a `--repo-path` flag on a CLI invocation |
| 5 | Tenant isolation actually enforced on reads and writes | ❌ Not built | [phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md) item 7 |
| 6 | `tenant_id` on `approvals` | ❌ Not built | The column does not exist; noted in [phase-2/04](../../phase-2/04-spec-approval-ui/spec-plan.md) § Data Changes |
| 7 | A session the VS Code extension can share | ❌ Not built | Consumed by [07-vscode-surface-parity](../07-vscode-surface-parity/spec-plan.md) |
| 8 | Roles and permissions | — | **Deliberately not here.** Identity first; roles are [phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md), whose own sequencing note is "identity → roles → routing → SLA → escalation" |
| 9 | Billing, plans, seat limits | — | Out of scope for Phase D — [ADR 0014](../../../../decisions/0014-product-surfaces-as-one-platform-three-surfaces.md) |
| 10 | The **Platform Admin** boundary — internal auth, separate from any tenant org | ❌ Not built | Distinct from items 1–5, which are *tenant* identity. [vision/components/README.md](../../../../vision/components/README.md) § Platform 3 is explicit: *"Do not build one inbox or one approval flow for both — different auth, UI, and data boundaries."* [product/dashboard-spec.md](../../../../product/dashboard-spec.md) reserves `/platform/*` for it. Decision 7 below |

---

## Existing System Fit

Most of the tenancy *shape* is already in the schema; what is missing is a caller identity to
check it against.

| Concern | Existing module | What is already there |
|---|---|---|
| Tenant column on runs | `agent_monitoring/db_sqlite.py:26` (`init_db`) | `runs.tenant_id TEXT`, `jobs.tenant_id TEXT NOT NULL DEFAULT 'local'` |
| Tenant column on approvals | `agent_monitoring/db_sqlite.py:26` | **Absent** — `approvals` has `id, run_id, type, status, pr_url, reason, patch_data, created_at, resolved_at` |
| Tenant-scoped listing | `agent_monitoring/history.py:140` | `list_runs(tenant_id=..., limit=...)` already accepts a tenant filter — no caller supplies one from an authenticated identity |
| Tenant-scoped job claiming | `agent_monitoring/db_sqlite.py:358` | `claim_next_job(max_workers, max_per_tenant)` already enforces per-tenant concurrency |
| Backend router | `agent_monitoring/db.py` | Storage swaps SQLite↔Postgres behind one router ([ADR 0007](../../../../decisions/0007-storage-backend-router.md)) — any new table must land in **both** `db_sqlite.py` and `db_postgres.py` |
| API surface to protect | `agent_monitoring/api.py:213-457` | `/api/runs`, `/api/stats`, `/api/jobs*`, `/api/approvals*`, the server-rendered `/` `/runs` `/approvals` pages, and the SPA mount at `/app` |
| Tenant registry | [phase-1/08](../../phase-1/08-multi-tenant-registry/spec-plan.md) | The webhook-side notion of a tenant; this spec must not create a second, unrelated one |

**Schema note that governs this spec:** `init_db`'s docstring states *"No migration framework
for v1 — single SQLite file, single tenant; schema changes are additive columns."* Adding users,
orgs, memberships, and repo connections is the first change that is **not** additive-column
shaped. Whether a migration framework arrives here is Decision 4 below.

---

## Functional Behavior (proposed)

```
Sign in on the web
  → land in an organization (created on first sign-in, or joined via invite)
  → connect a repository to the org
  → every run, job, approval and session created from then on carries that org
  → every read is scoped to orgs the signed-in identity belongs to
  → an invited teammate signs in and sees the same org's inbox
```

The local single-operator path must keep working unchanged: an unauthenticated local run
resolves to a default org (today's `'local'` tenant), so `agent-cli` on a developer machine
does not require a login. That is a stated compatibility requirement, not an accident.

---

## API Contract (proposed)

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/me` | The signed-in identity and its org memberships — the call every surface makes first |
| `GET` | `/api/orgs` | Orgs the identity belongs to |
| `POST` | `/api/orgs` | Create an org |
| `POST` | `/api/orgs/{id}/invites` | Invite a teammate by email |
| `GET` | `/api/orgs/{id}/repos` | Repos connected to the org |
| `POST` | `/api/orgs/{id}/repos` | Connect a repo |
| `DELETE` | `/api/orgs/{id}/repos/{repo_id}` | Disconnect |

**Existing routes change behaviour, not shape:** every `/api/*` route in `agent_monitoring/api.py`
gains an authenticated-identity dependency and filters by the caller's org. No existing path or
response shape is renamed — the SPA and the extension keep their contracts.

---

## Data Changes

New tables, in **both** `db_sqlite.py` and `db_postgres.py`:

- `users` — identity, display name, email
- `orgs` — the tenant; its id is what today's `tenant_id` strings become
- `org_members` — `(org_id, user_id)`
- `repo_connections` — `(org_id, repo, connection metadata)`

One additive column: `approvals.tenant_id`, closing the gap
[phase-2/04](../../phase-2/04-spec-approval-ui/spec-plan.md) flagged.

**Existing `tenant_id` values must map to an org, not be dropped.** Today's rows carry `'local'`;
a backfill to a default org preserves the run history the dashboard already renders.

---

## Contracts (proposed)

- **The JSONL trail stays the source of truth** ([ADR 0009](../../../../decisions/0009-jsonl-as-source-of-truth-audit-log.md)).
  Identity is written *into* the trail alongside the run, never into a separate store the trail
  can drift from.
- **No agent logic learns about auth.** Authentication is an API-boundary concern; nothing in
  `agent_core/agents/` may require a signed-in user, or the CLI and plugin paths break.
- **Both storage backends or neither** ([ADR 0007](../../../../decisions/0007-storage-backend-router.md)).

---

## Risks & Open Questions

- **This is the largest single change in Phase D**, and everything else in the phase is blocked
  behind it. Under-scoping it (auth without tenant enforcement) produces a login screen over a
  shared database — worse than no auth, because it looks safe.
- Enforcement has to be *default-deny at the query layer*, not a check sprinkled per route.
  Every one of `api.py`'s ~15 routes is a place to forget it.
- The local no-login path and the hosted path are two auth postures in one codebase; the
  seam between them is where isolation bugs will live.
- Storing a repo connection implies storing a credential to reach that repo. Today credentials
  resolve from the environment for `agent-cli`; a hosted connection cannot.

---

## Implementation Plan

| # | Step | Files touched | Done when |
|---|---|---|---|
| 0 | Resolve the decisions below with the user | — | Answers recorded in this spec |
| 1 | Identity tables in both backends | `agent_monitoring/db_sqlite.py`, `db_postgres.py` | `init_db` creates them; router-agnostic |
| 2 | `approvals.tenant_id` + backfill of existing rows to a default org | same | No existing row loses its history |
| 3 | An auth dependency at the API boundary | `agent_monitoring/api.py` | Unauthenticated `/api/*` returns 401 in hosted mode; local mode resolves the default org |
| 4 | Org-scope every read and write, default-deny | `agent_monitoring/api.py`, `db_*.py` | A caller in org A cannot read org B's run by id |
| 5 | Org/repo/invite routes | `agent_monitoring/api.py` | The table above responds |
| 6 | Sign-in and org/repo screens in the SPA | `agent_monitoring/frontend/src/pages/`, `components/Nav.tsx` | A new user reaches an empty org without a terminal |
| 7 | Session token the extension can reuse | `agent_monitoring/api.py` | Consumed by [07](../07-vscode-surface-parity/spec-plan.md) |

### The invariant to encode in code, not prompt

Scope must be applied **where the query is built**, not at each route handler. A route that
forgets the filter should fail closed — return nothing — rather than return another org's rows.

---

## Decisions Required Before Implementation

**STOP.** Per [`99-execution-enforcement.md`](../../../99-execution-enforcement.md) — *"For
ambiguous requests: respond with questions. Not code."*

| # | Decision | Options | Why it can't be defaulted |
|---|---|---|---|
| 1 | ~~**Identity provider**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | GitHub OAuth (the repos are already there); a generic OIDC provider; email magic link | GitHub OAuth makes repo connection nearly free and ties the product to one git host — [phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md) and `not-built.md` both list "alternate git providers" as an open direction |
| 2 | ~~**Does the hosted app run agents, or only observe them?**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | Hosted execution (needs repo credentials server-side); or hosted UI over runs executed on the user's own machine/CI | Changes whether `repo_connections` stores a credential at all, and changes the whole security surface |
| 3 | **Org creation model** | Auto-create a personal org on first sign-in; or explicit create-then-invite | Affects onboarding ([06](../06-onboarding-and-first-run/spec-plan.md)) and whether a solo user ever sees an org concept |
| 4 | ~~**Migration story**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | Introduce a migration tool now; or keep `CREATE TABLE IF NOT EXISTS` plus a one-off backfill script | `init_db` explicitly says "no migration framework"; this is the first non-additive change, and pretending otherwise pushes the cost onto every later spec |
| 5 | ~~**Does local mode keep working with no login?**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | Yes, default org (recommended in Functional Behavior); or require sign-in everywhere | Requiring login everywhere breaks the plugin/CLI wedge, which is the currently-shipping product ([ADR 0008](../../../../decisions/0008-local-first-distribution-via-claude-code-plugin.md)) |
| 6 | ~~**Roles in v1?**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | No — identity only, per scope item 8; or a minimal owner/member split now | phase-b/10 sequences identity before roles, but "who can invite" and "who can disconnect a repo" are role questions that surface immediately |
| 7 | ~~**Does the Platform Admin boundary get built here, or deferred?**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | Build the second auth boundary now, alongside tenant identity; or ship tenant identity only and defer `/platform/*` | [vision/components/README.md](../../../../vision/components/README.md) forbids one auth/inbox serving both tenant operations and platform operations. Deferring is fine — retrofitting a second boundary onto a `users`/`orgs` model that assumed one is not. This has to be a stated choice, not an omission |
| 8 | ~~**Is an org the same thing as a `tenant_id`?**~~ **RESOLVED 2026-08-23 — see Verified Decisions** | Yes — `orgs.id` *is* the `tenant_id` written to `runs`/`jobs`; or orgs are a new layer above tenants | [phase-1/08](../../phase-1/08-multi-tenant-registry/spec-plan.md) already defines a webhook-side tenant. Existing System Fit says this spec "must not create a second, unrelated one" — but never says which of the two identities wins, and every row written before this spec ships carries the old one |

Only Decision 3 (org creation model) is still open. The other seven were the phase's nine root
decisions (minus R3/R9, asked elsewhere) — see below.

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|---------------|------|
| D1 | Identity provider: **generic OIDC** from day one, not GitHub OAuth or magic link. Repo connection (GitHub/GitLab/Bitbucket OAuth) is a separate flow layered on top of OIDC login | User | 2026-08-23 |
| D2 | Hosted app **never runs agents on its own compute against a durable clone**; it orchestrates a read-only, per-run/evicted cache (customer-VPC by default, our pods opt-in; Azure/AWS/GCP only). `repo_connections` stores cache-pod credentials, not a clone credential. See [ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) | User | 2026-08-23 |
| D4 | **Introduce a real migration framework (e.g. Alembic) now** — this is the first non-additive change and two more Phase D specs need real migrations too | User | 2026-08-23 |
| D5 | **Yes — local mode keeps working with no login**, default org as this spec's Functional Behavior already recommends. The CLI/plugin stays fully independent of accounts/orgs. See [ADR 0016](../../../../decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md) | User | 2026-08-23 |
| D6 | **No roles in v1** — anyone in the org has full access, matching [phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md)'s existing deferral | User | 2026-08-23 |
| D7 | **Deferred, but reserved** — no `/platform/*` or platform-admin auth built now; the schema must model platform-level access as a flag/table separate from org membership so it's additive later. See [ADR 0017](../../../../decisions/0017-platform-admin-boundary-reserved-not-built.md) | User | 2026-08-23 |
| D8 | **Yes — `orgs.id` is the `tenant_id`**, one identifier used everywhere. Existing [phase-1/08](../../phase-1/08-multi-tenant-registry/spec-plan.md) registry rows get an org record; no dual-identity mapping table | User | 2026-08-23 |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Anti-bloat** | Reuses the existing `tenant_id` shape and the existing API routes; adds an identity boundary, not a second platform |
| **HITL model** | [product/hitl-decision-model.md](../../../../product/hitl-decision-model.md) already names *who* approves what; this makes those people addressable |
| **Storage seam** | [ADR 0007](../../../../decisions/0007-storage-backend-router.md) — both backends or neither |

---

## Success Criteria

- [ ] A person who has never touched the machine can sign in on the web and see their org
- [ ] An invited teammate signs in and sees the same pending approvals
- [ ] A caller in org A gets nothing when requesting org B's run by id
- [ ] `agent-cli` on a developer machine still runs with no login
- [ ] Existing run history is still visible after the backfill

---

## Review Notes

Nothing to review yet. When picked up, the review question is whether isolation is enforced at
the query layer or per route — per-route enforcement is the regression, because the next spec
that adds a route will forget it.
