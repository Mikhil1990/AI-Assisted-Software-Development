# 0065. The hosted org is the tenant; runtime routing config is served from the hosted DB

**Status:** Accepted
**Superseded in part by:** [ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) (2026-09-17) — the `deployment_model` (`A｜B｜A-prime`) field only; there is no company execution mode.
**Date:** 2026-08-31
**Builds on:** [0015](0015-hosted-app-never-executes-read-only-per-run-cache.md)
(the hosted app never executes; a run works from an ephemeral read-only cache),
[0030](0030-hosted-web-app-is-the-product-plugin-is-a-support-surface.md) /
[0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md) /
[0032](0032-all-surfaces-authenticate-through-the-hosted-app.md)
(the hosted web app is the product, the org connection is the unit, all auth is hosted),
[0043](0043-auth0-is-the-identity-provider-for-the-hosted-deployment.md) (Auth0 is the IdP),
[0044](0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)
(the runtime reaches the hosted API with a scoped PAT over stdlib HTTP),
[0060](0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md)
(tenant resolution stays in the catcher; the worker runs hosted).
**Resolves:** unit **P7** — the "two stores for one question" split-brain
([unit-catalog.md](../roadmap/unit-catalog.md#homeless-by-decision)); Decisions 1, 2, 4, 5 of spec
[phase-1/08](../constitution/specs/phase-1/08-multi-tenant-registry/spec-plan.md). Decision 3
(`approvals.tenant_id`) was already closed by migration `0003` under phase-d/01.

## Context

Two stores answer overlapping questions about "which customer is this and how do we serve them":

- **`agent_core/tenant_registry.py`** — a hand-edited JSON file (`config/tenants.json`,
  `TENANT_REGISTRY_PATH`). It is the **execution runtime's** routing table: repo full-name /
  GitHub installation id / ADO project → `TenantConfig` (`deployment_model`, artifact URIs, a
  per-cloud secret-store *binding*). Read by `pipeline`, `scheduler`, `orchestrator`, `cli`, and
  the webhook catcher (ADR 0060). Per ADR 0015 the hosted app must never touch this path.
- **`repo_connections`** (hosted DB, migration `0002`, keyed by `org_id`) — the **product's**
  onboarding record: an org's connected repos, `cache_mode` / `cache_config` (an ADR 0015
  reference, never a credential), `onboarding_state`, push/reindex staleness.

`runs`, `jobs` and `approvals` already carry `tenant_id`, and every store function in
`agent_monitoring/db_*.py` already treats `tenant_id` as the hosted `org_id`. So the two stores
have *partially* converged — but nothing **guarantees** that a `tenant_registry` entry's
`tenant_id` equals a real hosted `org_id`, and nothing lets a runtime serve an org that onboarded
through the website without someone hand-editing JSON. spec phase-1/08 deferred the durable
registry as "a file until a file demonstrably fails."

The user's decision (2026-08-31): **a tenant is an org — a team with an admin and its personas —
and the platform must onboard as many as sign up, with no hand-edited file on the path.** The file
has now demonstrably reached its limit.

## Decision

**The hosted `org` (Auth0-authenticated, `orgs` table) is the one and only tenant. Its identifier
`org_id` is `tenant_id` everywhere — the two words name the same value. Per-org runtime routing
config is captured during hosted onboarding, stored in the hosted database, and served to the
execution runtime through the hosted API at job start, cached for the life of that run (ADR 0015).
The JSON `tenant_registry` becomes the local-dev and self-hosted fallback only.**

Concretely:

1. **Identity.** `tenant_id ≡ org_id`. There is no separate tenant namespace. Any code path that
   resolves a tenant resolves to an `org_id` that exists in `orgs`, or it fails loudly (see 5).

2. **A durable per-org runtime config, hosted-DB-backed.** A new store shape (table name settled in
   synthesis — `org_runtime_config` unless a column-add to `orgs`/`repo_connections` is cleaner)
   holds, per `org_id`: `deployment_model` (`A｜B｜A-prime`), `cloud_provider`, the per-cloud
   secret-store **binding** (`key_vault_uri` / `secrets_manager_arn` / `secret_manager_project` —
   an ADR 0015 reference, resolved by `agent_core/secrets.py::SecretResolver` at run time, never
   stored as a plaintext credential), the GitHub App installation id, and the ADO
   organization/project. Artifact URIs (`codebase_map_uri`, `constitution_uri`) are **not** stored
   here — for a hosted org those are produced by the per-run cache (ADR 0015) keyed off the
   `repo_connections` row, not fetched from a customer URL.

3. **The runtime reads config over the hosted API, not a file.** A new authenticated endpoint
   (shape: `GET /api/orgs/{org_id}/runtime-config`, scoped PAT, bearer — the ADR 0044 pattern)
   returns the config for one org. `TenantRegistry` gains a hosted source behind its **unchanged**
   method signatures (`lookup_by_repo`, `lookup_by_installation`, `lookup_by_tenant_id`,
   `lookup_by_ado_project`): when `AGENT_PLATFORM_API_URL` + PAT are set it resolves through the
   API (cached per process/run); otherwise it reads the JSON file exactly as today. No caller
   changes.

4. **Config is captured at onboarding.** The org admin (ADR 0045 — the binary `admin` role gates
   config mutation) enters the cloud target and secret-store binding once, in the hosted UI, as
   part of connecting a repo. No hand-edited JSON on the hosted path. **Auto-provisioning from a
   GitHub App *installation* webhook is out of scope for P7** — a separate unit; the
   admin-driven connect-a-repo flow (phase-d/06) is the path P7 delivers.

5. **Fail loudly.** `TenantRegistry` validates at load / first-resolve, not at first webhook:
   a malformed entry, a duplicate repo→tenant or duplicate installation-id mapping, or (hosted
   path) a `tenant_id` that does not resolve to a row in `orgs` raises immediately, naming the
   offending entry. Today a typo routes silently to no tenant and surfaces as a webhook 404 —
   a config error masquerading as a missing resource.

6. **`tenant_id` is never an authorization decision.** It scopes queries; it does not decide who
   may read what. Enforcement is auth's job ([phase-b/10](../constitution/specs/phase-b/10-governance-and-rbac/spec-plan.md)),
   and the read API still binds `127.0.0.1` until that lands. This ADR does not change that
   invariant — it only makes the scope value trustworthy.

## Consequences

- **spec phase-1/08 moves to `decisions closed; ready to schedule`.** Its Planned-Scope items 7
  (install-time onboarding) and 8 (durable production registry) are re-scoped: 8 is now **in**
  P7 (this ADR); 7 stays deferred as a distinct unit. Task files: (01) hosted-DB config store +
  onboarding fields; (02) `GET /api/orgs/{id}/runtime-config` + `TenantRegistry` dual-source;
  (03) fail-loud load/resolve + `tenant_id ≡ org_id` validation; (04) `GET /api/tenants` +
  the SPA switcher (unblocks Planned-Scope item 9).
- **ADR 0060 alignment.** The catcher still resolves the tenant in-memory and holds no DB
  credentials. For a catcher in the customer's cloud the in-memory `TenantRegistry` is seeded
  from a config snapshot delivered with the bundle (R1 `tasks/03`), still keyed `org_id`; the
  hosted worker resolves through the API. The single enqueue call is unchanged.
- **ADR 0064 / unit R11.** The `impact-pr` gate's "the tenant may have no hosted org" caveat is
  removed once (03) lands — an `impact-pr` job whose `org_id` is not a real org now fails at
  resolve rather than creating an invisible approval.
- **R1 `tasks/03`** gains one item: ship the per-customer config snapshot (or first-call
  bootstrap) the standalone catcher seeds its registry from.
- **`config/tenants.json` and `TenantConfig`** are unchanged on disk and keep working for
  local dev, tests, and any self-hosted single-tenant deployment. `TenantConfig` is the wire
  shape the new endpoint returns, so the model is reused, not forked.
- **Deliberately not chosen:** (a) a file generated from the DB by a sync job — two sources of
  truth with a lag window; (b) the runtime reading the hosted DB directly — violates ADR 0015
  and ADR 0060's "no DB credentials in the runtime"; (c) a fully separate tenant identifier with
  an `org_id ↔ tenant_id` mapping table — the split-brain P7 exists to remove. Revisiting any of
  these needs a new ADR.
- **Not yet verified at decision time:** a live two-org walkthrough (onboard org B through the
  UI, fire a webhook on its repo, confirm the runtime resolves org B's config and secret store
  with no file edit) — belongs to the Mode B close-out and R1 `tasks/03`.
