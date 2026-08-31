# Spec Plan: Multi-Tenant Registry & Scope

**Phase:** 1 — Change Impact Analysis (formerly "Spec 10 — Multi-Tenant Scope")
**Unit:** [P7](../../../../roadmap/unit-catalog.md#p7--reconcile-the-multi-tenant-registry--stream-deployment) · **Stream:** `deployment`
**Depends on:** [07-serverless-webhook-adapters](../07-serverless-webhook-adapters/spec-plan.md), [phase-d/01](../../phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md) (hosted `orgs` / `repo_connections`, Auth0), [phase-b/13](../../phase-b/13-native-skill-runs-reach-history/spec-plan.md) (the scoped-PAT runtime→hosted-API pattern)
**Status:** `built` · 2026-08-31 · unit P7 · tests 312 · Mode A done ([ADR 0065](../../../../decisions/0065-the-hosted-org-is-the-tenant-runtime-routing-config-is-served-from-the-hosted-db.md) + VD1–VD6); all four task files implemented 2026-08-31 — hosted-DB `org_runtime_config` store + migration `0026` (`01`); `GET /api/runtime/tenant-config` + `TenantRegistry` dual-source (`02`); fail-loud load + `tenant_id ≡ org_id` validation (`03`); credential-free `GET /api/tenants` + onboarding sequence in `docs/status/deployment.md` (`04`); pytest 280 → 312. The hosted `org` is the tenant (`org_id ≡ tenant_id`); per-org runtime routing config moved off `config/tenants.json` into a hosted-DB store served over the API and cached per run (ADR 0015); the JSON file stays the local-dev / self-hosted fallback. Decision 3 (`approvals.tenant_id`) was closed by migration `0003` (phase-d/01). **Task 04 deviation:** the SPA tenant switcher was already shipped as the org switcher (`org_id ≡ tenant_id`, ADR 0018 `components/Nav.tsx`); no `RunList.tsx` free-text filter exists to replace. The GitHub-App-installation auto-provisioning flow (Planned Scope item 7) is a distinct future unit (ADR 0065 §4 / VD5).

---

## Start here

**What this spec does (as re-scoped by [ADR 0065](../../../../decisions/0065-the-hosted-org-is-the-tenant-runtime-routing-config-is-served-from-the-hosted-db.md)).**
Makes the hosted `org` the one and only tenant (`org_id ≡ tenant_id`), moves per-org runtime
routing config off the hand-edited `config/tenants.json` and into the hosted database, and serves
it to the execution runtime through an authenticated hosted-API endpoint, cached per run
(ADR 0015). The JSON file stays as the local-dev / self-hosted fallback.

**Why it exists.** [ADR 0065](../../../../decisions/0065-the-hosted-org-is-the-tenant-runtime-routing-config-is-served-from-the-hosted-db.md).
Two stores answered the same question ("which customer, served how") with no guarantee they
agreed; and a hand-edited file cannot onboard the many orgs the product now expects. Unit P7 in
the [catalog](../../../../roadmap/unit-catalog.md#homeless-by-decision).

**The decisions are all closed** (§ Verified Decisions + ADR 0065). In particular:
- the hosted `org` is the tenant; `org_id` **is** `tenant_id`, one value, everywhere (VD1);
- runtime config lives in a hosted-DB store filled at onboarding, **not** a file (VD2);
- the runtime reads it over the hosted API (scoped PAT, ADR 0044 pattern), cached per run;
  `TenantRegistry` gains a hosted source behind its **unchanged** method signatures (VD3);
- secret-store bindings are stored as ADR 0015 **references**, never credentials (VD4);
- auto-provisioning from a GitHub App *installation* webhook is **out of scope** — a later unit;
  the admin-driven connect-a-repo flow is P7's path (VD5);
- `TenantRegistry` fails loudly at load / first-resolve; a `tenant_id` with no matching `orgs`
  row raises (VD6);
- Decision 3 (`approvals.tenant_id`) needs no work — migration `0003` closed it.

| Task | Session ends with | Stream |
|---|---|---|
| [01 — hosted-DB runtime-config store + onboarding fields](tasks/01-runtime-config-store.md) | a per-`org_id` runtime-config store in both DB backends + admin-only write path + onboarding UI fields; `uv run pytest` ≥ baseline | `deployment` |
| [02 — `GET /api/orgs/{id}/runtime-config` + `TenantRegistry` dual-source](tasks/02-hosted-config-endpoint-and-dual-source.md) | the scoped-PAT endpoint returning a `TenantConfig`-shaped body; `TenantRegistry` resolves via the API when configured, the file otherwise; every existing caller unchanged | `deployment` |
| [03 — fail-loud load + `tenant_id ≡ org_id` validation](tasks/03-fail-loud-and-identity-validation.md) | malformed / duplicate / unknown-org entries raise at load or first-resolve, naming the entry; nothing treats `tenant_id` as authorization | `deployment` |
| [04 — `GET /api/tenants` + SPA switcher, onboarding doc](tasks/04-tenants-endpoint-and-switcher.md) | the credential-free list endpoint + a dropdown replacing `RunList.tsx`'s free-text filter; the onboarding sequence written into `docs/status/` | `deployment` |

**Test baseline:** record `uv sync --extra dev --extra monitoring && uv run pytest` before the
first edit — expected **280 passed** (2026-08-31 HEAD, after unit R11 / phase-b/28). New store
and route tests are in scope (K7 — asked and granted at synthesis); the count rises, surface it.

**Migration note:** task 01 adds one Alembic revision (next free number at build time — the
D2/D3/R11 work left head at `0025`). If a task discovers a second column-add is needed elsewhere,
**stop** and raise it.

---

## Problem

Model B serves more than one customer from one deployment. Something has to answer, per
incoming webhook: which tenant is this, which artifacts describe their repo, whose LLM key
pays for it, and where do their secrets live.

Phase 0 shipped the smallest thing that answers that — a JSON file. [ADR 0065](../../../../decisions/0065-the-hosted-org-is-the-tenant-runtime-routing-config-is-served-from-the-hosted-db.md)
retires it from the hosted path: the file demonstrably reached its limit once the product
committed to onboarding many orgs through the website.

---

## Planned Scope

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | Tenant config schema (cloud environment, artifact URIs, credentials) | ✅ Built | `TenantEnvironment` / `TenantConfig` in `agent_core/models/tenant.py` — Azure/AWS/GCP fields |
| 2 | Lookup by repository or installation id | ✅ Built | `agent_core/tenant_registry.py`; example at `config/tenants.example.json` |
| 3 | Env-var override of the registry path | ✅ Built | `TENANT_REGISTRY_PATH`, default `config/tenants.json` |
| 4 | Per-tenant secret store binding | ✅ Built (2026-08-17) | `aws.secrets_manager_arn` / `gcp.secret_manager_project` / `azure.key_vault_uri` — schema fields that finally have a reader |
| 5 | `tenant_id` carried on every run and approval record | ✅ Built | `runs`, `jobs`, and `approvals` all carry it — `approvals.tenant_id` added by migration `0003_tenant_scoping_backfill` (phase-d/01) |
| 6 | Per-tenant concurrency capping | ✅ Built (2026-08-17) | `JobWorkerPool`'s `max_per_tenant` — see [phase-b/09](../../phase-b/09-orchestrator-job-queue/spec-plan.md) |
| 7 | Install-time onboarding flow (App installed → tenant provisioned) | ❌ Not built — **out of P7** | A separate later unit ([ADR 0065](../../../../decisions/0065-the-hosted-org-is-the-tenant-runtime-routing-config-is-served-from-the-hosted-db.md) VD5). P7 delivers the admin-driven connect-a-repo config path |
| 8 | Durable production registry (database-backed) | 🟢 Scheduled — **P7 / ADR 0065** | Now specified: a hosted-DB per-`org_id` runtime-config store served over the API; `tasks/01`–`02` |
| 9 | Tenant switcher in the UI | ✅ Built (2026-08-31) | `GET /api/tenants` (credential-free) ships — P7 task 04. The **switcher itself** is the org switcher in `components/Nav.tsx` (`org_id ≡ tenant_id`, VD1 / ADR 0018); the old `RunList.tsx` free-text filter was removed in the four-location-nav rebuild |
| 10 | RBAC / tenant isolation enforcement | ❌ Not built | See [phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md) — no auth anywhere yet |

---

## Existing System Fit

The stub being replaced, and the shapes that must survive the replacement:

| Concern | Existing module | Contract |
|---|---|---|
| Registry | `agent_core/tenant_registry.py:14` `TenantRegistry` | Lookup by repo full-name and by installation id; example at `config/tenants.example.json`; path from `TENANT_REGISTRY_PATH` (default `config/tenants.json`) |
| Tenant model | `agent_core/models/tenant.py:38` `TenantConfig` | `tenant_id`, `deployment_model: Literal["A","B","A-prime"]`, `github_installation_id: int`, `repos: List[str]`, `codebase_map_uri`, `constitution_uri`, `environment: TenantEnvironment` |
| Cloud bindings | same file, lines 6–35 | `TenantEnvironment.cloud_provider` + per-cloud sub-models carrying the secret-store binding |
| Secret resolution | `agent_core/secrets.py` `SecretResolver` | `resolve(name, env_var=None, tenant_env=None)` — reads `key_vault_uri` / `secrets_manager_arn` / `secret_manager_project` off `TenantEnvironment` |
| Webhook-side lookup | `adapters/azure_functions.py:188` `_lookup_tenant` | The one call site pattern any replacement must keep working |
| Concurrency capping | `agent_core/orchestrator.py` | `JobWorkerPool(max_per_tenant=1)`; `claim_next_job(conn, max_workers, max_per_tenant)` |
| Tenant-stamped rows | `agent_monitoring/db_sqlite.py` | `runs.tenant_id` (line 33), `jobs.tenant_id` (line 75) — **`approvals` has none** |

**A database-backed registry is a swap behind `TenantRegistry`, not a reshape.** Keep the
class's method signatures and every caller — the webhook handler, the pipeline, the CLI —
continues to work unchanged. That is the whole reason this deferral was safe.

---

## API Contract

The immediately useful piece, and the one Planned Scope item 9 is blocked on:

| Method | Path | Returns |
|---|---|---|
| `GET` | `/api/tenants` | `200 [{tenant_id, deployment_model, repos[], cloud_provider}]` |

**Shipped 2026-08-31 (task 04).** `agent_monitoring/api.py::api_list_tenants`, gated by
`get_identity` (the `/api/runs` shape). It resolves through `TenantRegistry.list_tenants()`, so
it reads the existing JSON registry on the local-dev / self-hosted path (`[]` on the hosted
path) and needs no schema work. The SPA's tenant switcher is the **org switcher** in
`components/Nav.tsx` (`org_id ≡ tenant_id`, VD1); this endpoint is retained for tooling / a
future admin view.

**Never return secret-store bindings or credentials in this payload** — `key_vault_uri`,
`secrets_manager_arn`, and `secret_manager_project` are configuration, not display data. The
route has no per-tenant isolation, `tenant_id` is not an authorization decision (ADR 0065 §6),
and the payload is exactly `{tenant_id, deployment_model, repos[], cloud_provider}` — verified
by `tests/agent_monitoring/test_tenants_endpoint.py`.

---

## Data Changes

Two independent changes; do not conflate them.

**1. `approvals.tenant_id` (small, and correcting a real gap):**

```sql
ALTER TABLE approvals ADD COLUMN tenant_id TEXT NOT NULL DEFAULT 'local';
CREATE INDEX IF NOT EXISTS idx_approvals_tenant ON approvals(tenant_id);
```

Add to both `db_sqlite.py` and `db_postgres.py`, and set it in `create_approval` /
`create_patch_approval`. Without it, no per-tenant approval filtering or isolation check is
expressible — an approval's tenant is currently only inferable by joining `run_id` → `runs`,
and is unknowable when `run_id` is NULL.

**2. A durable per-org runtime-config store** — now specified, by [ADR 0065](../../../../decisions/0065-the-hosted-org-is-the-tenant-runtime-routing-config-is-served-from-the-hosted-db.md).
Keyed `org_id`; holds `deployment_model`, `cloud_provider`, the per-cloud secret-store *binding*
(an ADR 0015 reference), the GitHub App installation id, ADO org/project. **Not** artifact URIs —
for a hosted org those come from the per-run cache (ADR 0015). **Settled in `tasks/01`
(2026-08-31):** a new table **`org_runtime_config`** (one row per `org_id`), not a column-add —
migration `0026_org_runtime_config`, `deployment_model` / `cloud_provider` carry DB `CHECK`
constraints, exactly one binding-reference column non-null (enforced in the `PUT` write path).

---

## Functional Behavior

```
webhook → repo full-name or installation_id
        → tenant_registry lookup
        → TenantConfig { artifact URIs, environment, secret store binding }
        → handler runs the pipeline in that tenant's context
        → run/approval/job records stamped with tenant_id
```

Data is already tenant-stamped end to end. What is missing is everything that would make the
stamp *enforceable* rather than descriptive.

---

## Contracts

`tenant_id` is present on `runs` and `jobs`, which is what makes a future migration to a real
registry a data-layer change rather than a schema reshape for those tables. **`approvals` is
the exception** and would need the column added before any per-tenant approval behaviour. Nothing today *checks* that a
caller is entitled to a tenant's rows — the single-operator trust model is doing that work.

---

## Risks & Open Questions

- The JSON registry is a single point of manual error; a typo in a repo name silently routes
  to no tenant (404) rather than failing loudly at config-load time.
- No isolation enforcement: the read API would happily serve any tenant's runs to any caller
  if it were ever exposed beyond localhost. This is the reason it binds `127.0.0.1`.
- Onboarding a real second tenant is a manual, undocumented sequence.

---

## Implementation Plan

Ordered by value per unit of risk. Steps 1–2 are worth doing independently of whether the
registry is ever replaced.

Restructured 2026-08-31 into the four task files above ([ADR 0065](../../../../decisions/0065-the-hosted-org-is-the-tenant-runtime-routing-config-is-served-from-the-hosted-db.md)):

| Task | Step | Files touched | Done when |
|---|---|---|---|
| 01 | Hosted-DB per-`org_id` runtime-config store + admin-only write + onboarding UI fields | `agent_monitoring/db_sqlite.py`, `db_postgres.py`, one Alembic revision, `agent_monitoring/api.py`, `agent_monitoring/frontend/src/` onboarding view | An org's runtime config (deployment model, cloud, secret-store binding ref, installation id) persists in the hosted DB, set through the UI by an admin |
| 02 | `GET /api/orgs/{id}/runtime-config` (scoped PAT) + `TenantRegistry` hosted source | `agent_monitoring/api.py`, `agent_core/tenant_registry.py`, `agent_core/hosted_client.py` | `TenantRegistry` resolves via the API when `AGENT_PLATFORM_API_URL` + PAT are set, the file otherwise; **every existing caller works unchanged**; endpoint returns no credential |
| 03 | Fail loudly + `tenant_id ≡ org_id` validation | `agent_core/tenant_registry.py` | Malformed / duplicate / unknown-org entries raise at load or first-resolve, naming the entry; nothing treats `tenant_id` as authorization (Review Notes) |
| 04 | `GET /api/tenants` + SPA switcher + onboarding doc | `agent_monitoring/api.py`, `agent_monitoring/frontend/src/RunList.tsx`, `docs/status/` | Credential-free list endpoint; dropdown replaces the free-text filter; degrades gracefully when empty; onboarding sequence written down |

**File-count check:** task 01 introduces one table + one migration — a datastore change, its own
approval under the anti-bloat limits. Tasks 02–04 edit existing files only.

### The invariant this spec exists to protect

**Nothing may treat `tenant_id` as an authorization decision.** It is descriptive today, not
enforceable: no caller is authenticated, and the read API binds `127.0.0.1` precisely because
of that. Code that trusts `tenant_id` to decide who may read what would be a real
vulnerability the moment the dashboard is exposed. Enforcement arrives with auth
([phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md)), not with this spec.

---

## Verified Decisions

Closed 2026-08-31 (Mode A, stream `deployment`), with the user. Product-shape answers are carried
by [ADR 0065](../../../../decisions/0065-the-hosted-org-is-the-tenant-runtime-routing-config-is-served-from-the-hosted-db.md);
this table is the implementation-shape restatement.

| VD | Decision | Answer |
|---|---|---|
| VD1 | *Is the JSON registry failing yet? How many tenants?* (was Decisions 1, 5) | It has reached its limit. A tenant is a hosted `org` — a team with an admin and its personas — and the platform onboards **as many as sign up**. `org_id ≡ tenant_id`: one value, everywhere. |
| VD2 | *Automate onboarding, or document it?* (was Decision 2) | Per-org runtime config is **captured in the hosted onboarding UI** (admin-only, ADR 0045) and stored in the hosted DB — no hand-edited JSON on the hosted path. Auto-provisioning from a GitHub App *installation* webhook is a **separate later unit**, not P7. |
| VD3 | *How does the runtime read config, given ADR 0015?* | Over the hosted API (`GET /api/orgs/{id}/runtime-config`, scoped PAT — ADR 0044 pattern), cached for the life of the run. `TenantRegistry` gains a hosted source **behind its unchanged method signatures**; no caller changes. The runtime never reads the hosted DB directly (ADR 0060). |
| VD4 | *Secret-store bindings — stored how?* | As an ADR 0015 **reference** (`key_vault_uri` / `secrets_manager_arn` / `secret_manager_project`), resolved by `agent_core/secrets.py::SecretResolver` at run time. Never a plaintext credential; never returned by `GET /api/tenants`. |
| VD5 | *Fallback / self-hosted path?* | `config/tenants.json` + `TenantConfig` are **unchanged on disk** and remain the local-dev, test, and self-hosted single-tenant path. `TenantConfig` is the wire shape the new endpoint returns — the model is reused, not forked. |
| VD6 | *Is tenant isolation in scope here?* (was Decision 4) | **No** — enforcement stays with [phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md). P7 only makes the scope value trustworthy: `TenantRegistry` fails loudly when a `tenant_id` does not resolve to an `orgs` row. Nothing may treat `tenant_id` as an authorization decision. |

**Decision 3** (`approvals.tenant_id`) — already closed. Migration `0003_tenant_scoping_backfill`
(phase-d/01) added the column and backfills it from each approval's parent run. No work here.

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Simplicity** | A file until a file demonstrably fails. It has now — the product commits to onboarding many orgs through the web app, which a hand-edited file cannot serve ([ADR 0065](../../../../decisions/0065-the-hosted-org-is-the-tenant-runtime-routing-config-is-served-from-the-hosted-db.md)). The file survives as the single-tenant / self-hosted fallback |
| **Execution Enforcement** | The gap was written down as a gap until 2026-08-31; it is now scheduled with measurable task criteria, not implied to be built |
| **ADR 0015** | The runtime never reads the hosted DB — it reads config over the API and caches it per run, the read-only-per-run-cache shape ADR 0015 already permits |

---

## Success Criteria

- [x] Lookup by repo and by installation id both resolve
- [x] Unknown tenant returns 404, not a crash
- [x] Every run/approval/job row carries `tenant_id` — `approvals` closed by migration `0003` (phase-d/01)
- [x] A tenant can be onboarded without hand-editing JSON — **P7 tasks 01–04 (2026-08-31): admin sets runtime config in the hosted UI (`PUT /api/orgs/{id}/runtime-config`); onboarding sequence written into `docs/status/deployment.md`**
- [x] An unknown-org `tenant_id` fails loudly at load/resolve, not as a webhook 404 — **P7 task 03 (2026-08-31): `TenantRegistryError`, file path raises at construction, hosted `lookup_by_tenant_id` raises on an unconfirmed asserted identity**
- [ ] A caller cannot read another tenant's runs — **out of scope: phase-b/10** (VD6)

---

## Review Notes

Check that nothing has started *assuming* tenant isolation is enforced — code that trusts
`tenant_id` for an authorization decision would be a real vulnerability today, since nothing
authenticates the caller.
