# Spec Plan: Infra Live Query — All Clouds (unit R6)

**Status:** `built` · 2026-08-30 · unit R6 · tests 177 → 189 · Mode B complete (`tasks/01` + `tasks/02`), decisions [ADR 0061](../../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md) + VD1–VD5. `integrations/cloud_query.query_live_resources` dispatch (Azure/AWS/GCP adapters, each a lazy SDK import, read-only by construction — one `list`/`get`/`describe`); `infra_audit.run_live_inventory`; `agent-cli infra-audit --cloud {azure,gcp,aws} [--question <t>] [--region …]` → `agents/infrastructure.py::InfrastructureAgent` narration grounded only in the structured read → `create_audit_report(kind="infra")` in Activity (no gate). Composes `InfraDigestAgent` unchanged for the phase-4/02 scheduled-drift path. 7 Track C `ContextBus` fields; `cloud_deployment/README.md` § Track C read-only-role table; registry/skill/block for `infrastructure`; `map/0{1..5}` (F20a, §R12a). **Unverified:** no live query against a real Azure/AWS/GCP subscription — no customer read-only credential (phase-4/02 VD3); AWS/GCP adapters import cleanly + make one `list` call structurally but are not run against a real account.
**Phase:** B — platform hardening (unit R6, Track C, `deployment` stream)
**Inherits:** [phase-4/02](../../phase-4/02-infra-health-digest/spec-plan.md) — `agent_core/infra_audit.py`, `agent_core/integrations/azure_resource_query.py`, `agent_core/agents/infra_audit.py::InfraDigestAgent`, `agent-cli infra-audit` (a review baseline — the Azure-only slice this widens)
**Boundary:** [ADR 0057](../../../../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md) + [ADR 0061](../../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md) — **read-only, all three clouds; no proposal, no write.** R6 is the read foundation R7–R10 inherit.

---

## Problem

The platform can read a live cloud only for Azure, and only to diff Bicep-declared resources
presence/absence (`phase-4/02` Verified Decisions 4–5). An org that connects GCP or AWS gets
nothing, and even for Azure there is no way to *ask* "what is running in prod" — the only output is
a scheduled drift digest. ADR 0061 §1 makes this the **Infrastructure agent**'s read half:
live infra Q&A across Azure, GCP and AWS.

## Existing System Fit

**Reused, unchanged:**

- `agent_core/secrets.py::SecretResolver` — already backs Azure Key Vault, AWS Secrets Manager and
  GCP Secret Manager (`_resolve_azure` / `_resolve_aws` / `_resolve_gcp`); lazy SDK imports. **Do
  not add a second credential path.**
- `agent_core/models/tenant.py::TenantEnvironment` — already carries `cloud_provider:
  Literal["azure","aws","gcp"]`, `AzureEnvironment`, `AwsEnvironment` (`region`, `lambda_arn`,
  `secrets_manager_arn`), `GcpEnvironment` (`region`, `function_url`, `secret_manager_project`).
- `agent_core/integrations/azure_resource_query.py::LiveResource` / `query_live_resources` — the
  Azure adapter and the normalized `(resource_type, symbolic_name)` shape.
- `agent_core/infra_audit.py::run_live_drift_check` / `diff_declared_vs_actual` — the drift diff,
  cloud-agnostic already.
- `agent_core/agents/base.py::BaseAgent`, the `LLMClient` protocol, `agent_core/agents/registry.py`
  (auto-discovers a new `agent_core/agents/*.py` module).
- `monitoring_db.create_audit_report(kind=…)` — digest persistence (`kind="infra"` exists,
  `agent_core/cli.py` ~L891/958/1045).

**Added by this spec:**

- `agent_core/integrations/aws_resource_query.py`, `agent_core/integrations/gcp_resource_query.py` —
  read-only adapters, same `LiveResource` shape (`tasks/01`).
- `agent_core/integrations/cloud_query.py` — `query_live_resources(tenant_env)` dispatch on
  `tenant_env.cloud_provider`; promotes `LiveResource` to a shared home (`tasks/01`).
- `pyproject.toml` extras `aws-mgmt`, `gcp-mgmt` (lazy, like `azure-mgmt`) (`tasks/01`).
- `agent_core/agents/infrastructure.py::InfrastructureAgent` — grows out of `InfraDigestAgent`
  (which stays as the narrow §07-digest drafter it is, re-exported / subclassed as needed);
  inventory + drift narration + a `--question` answer grounded only in the structured read
  (`tasks/02`).
- `agent-cli infra-audit` gains `--cloud azure|gcp|aws` and `--question "<text>"` (`tasks/02`).
- `claude_plugin/skills/infrastructure/SKILL.md` + `docs/architecture/blocks/infrastructure.md`
  stubs (the registry discovers an agent's skill + block by file existence) (`tasks/02`).

**Not touched:** any write path; the drift *diff* logic; `agent_monitoring` schema (no migration —
`audit_reports.kind` is a free string); the six existing agents.

## Decisions

Product-shape: **[ADR 0061](../../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md)**
(three agents; the Infrastructure agent owns R6/R7; read-only by construction; all three clouds
first-class).

### Verified Decisions (implementation-shape)

**VD1 — one dispatch, three adapters.** `cloud_query.query_live_resources(tenant_env)` switches on
`tenant_env.cloud_provider` to the Azure / AWS / GCP adapter. Each adapter returns
`list[LiveResource]` with the identical `(resource_type, symbolic_name)` normalization Azure already
uses, so `diff_declared_vs_actual` is unchanged. Adding a cloud is a new adapter file, not a rewrite
(the `cloud_deployment/agent_serverless/adapters/` precedent).

**VD2 — read-only by construction, per ADR 0061 §5.** Each adapter calls only a `list`/`get`/
`describe` SDK method. AWS: `resourcegroupstaggingapi.get_resources` (or per-service `describe_*`).
GCP: Cloud Asset Inventory `list_assets` (or Resource Manager `search_all_resources`). A test greps
`aws_resource_query.py` / `gcp_resource_query.py` / `azure_resource_query.py` for
`create|update|delete|put_|begin_|modify|start_|stop_|terminate` and expects **no match**.

**VD3 — the required read-only role is the customer's to grant and is documented, not enforced by
us.** `cloud_deployment/README.md` gains a table: Azure **Reader**, AWS **`ReadOnlyAccess`**, GCP
**`roles/viewer`**. The credential resolves via `SecretResolver` + `TenantEnvironment` exactly as
`azure_resource_query.py` does today (`AGENT_AZURE_*` / `AGENT_AWS_*` / `AGENT_GCP_*` env or the
tenant's secret store). If the credential is missing or lacks read, the adapter raises a named
`ValueError` — it never falls back to a broader credential.

**VD4 — R6 v1 is a parameterised query + narration, not a conversational endpoint.** `agent-cli
infra-audit --cloud <c> [--question "<text>"] [--live]` returns the structured inventory / drift
**and** an `InfrastructureAgent` narration (answering `--question` if given). A multi-turn
conversational API endpoint is deferred to its own unit (ADR 0061 Consequences). No new API route in
R6.

**VD5 — the digest lands in Activity, not Inbox.** Persisted via `create_audit_report(kind="infra")`
— a run type, not an approval ([ADR 0018](../../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md),
phase-4/02 VD6). No SPA change in R6.

---

## Functional Behavior

```
agent-cli infra-audit --cloud aws --question "what compute is running in prod" [--live]
  → resolve tenant_env (cloud_provider=aws)
  → cloud_query.query_live_resources(tenant_env)        [read-only: get_resources]
  → [--live] run_live_drift_check → diff_declared_vs_actual   (Bicep only; no-op if none)
  → InfrastructureAgent.execute(context)  → narration grounded ONLY in the structured read
  → create_audit_report(kind="infra")  → visible in Activity
```

The platform issues **only** the read call. Nothing here can mutate a cloud resource.

## Contracts

Read-only, always — the phase-4/02 line, now for all three clouds. Nothing in R6 writes to a cloud,
a repo, or the `agent_monitoring` schema.

## Risks & Open Questions

- **A live run needs a real customer credential** — no such customer yet (phase-4/02 VD3 still
  holds). `tasks/02`'s live-cloud evaluation criteria are exercised against a **stubbed SDK client
  fixture**; the real-subscription run is a separate creds session, flagged not blocking.
- **GCP Cloud Asset Inventory vs. Resource Manager** — `tasks/01` picks one; both are read-only
  `list`. If the chosen API needs a project-level enablement the customer must do, document it in
  the VD3 table rather than working around it.
- **`InfraDigestAgent` rename churn** — grow, don't break. The phase-4 digest agent keeps working;
  `InfrastructureAgent` is the superset. If a clean rename touches more than the agent module + its
  test + the registry's discovery, stop and raise it.

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Repo Fit / anti-fork** | One dispatch + adapter-per-cloud; reuses `SecretResolver`, `TenantEnvironment`, `LiveResource`, the drift diff |
| **Simplicity** | No conversational endpoint, no new API route, no migration in v1 |
| **Execution Enforcement** | Read-only by construction (VD2), grep-enforced |
| **ADR 0061 seam** | `InfrastructureAgent` is a new agent — registry row + capability card + arch block, no new ADR (0061 is the seam ADR) |

## Start here

| You are on | Read | It ends with |
|---|---|---|
| **`tasks/01`** | this plan's *Decisions*; `tasks/01` ⚠️ block; `azure_resource_query.py` in full; `SecretResolver._resolve_aws`/`_resolve_gcp` | `cloud_query.py` dispatch + AWS + GCP read-only adapters; `aws-mgmt`/`gcp-mgmt` extras; the read-only grep test green |
| `tasks/02` | `tasks/01` output; `InfraDigestAgent`; `agent-cli infra-audit` (`cli.py` ~L915–1050) | `InfrastructureAgent`; `--cloud`/`--question` flags; Activity digest; skill + block + registry entry |

## Review Notes

- **Read-only by construction is the whole point** (VD2). A stray `boto3` `create_*` / `put_*`
  reference — even in a comment or an unused branch — fails the grep criterion by construction, not
  just in intent. Same rule phase-4/02 Review Notes drew for the Azure module.
- **No proposal, no command emission in R6.** R6 answers questions. The moment the agent starts
  emitting "run `aws … create`" that is unit R7 and it needs R7's gate. If `tasks/02` adds a
  `--propose` flag, stop.
- **`--question` narration must be grounded** — the agent sees only the structured `LiveResource` /
  drift lists, never raw cloud API JSON, and must not invent a resource not in those lists (the
  `InfraDigestAgent` prompt rule, carried forward).
- **No migration.** `audit_reports.kind` is a free string; `"infra"` already exists. If `tasks/02`
  writes an Alembic revision, stop.
- **Do not add AWS/GCP branches to the Bicep parser** — `--live` drift stays Bicep-declared-Azure
  only (phase-4/02 Decision 4 unchanged); for GCP/AWS, `--cloud` returns inventory + narration with
  an empty drift section. Widening drift to Terraform/CloudFormation is a separate decision.
