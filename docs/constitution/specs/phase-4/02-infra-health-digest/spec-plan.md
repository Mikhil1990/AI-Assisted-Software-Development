# Spec Plan: Infra & Messaging Digest

**Phase:** 4 — Operational & Compliance Audits
**Case:** 7 — Platform Health
**Depends on:** [03-scheduled-audit-runner](../03-scheduled-audit-runner/spec-plan.md)
**Status:** ❌ Not built — forward spec

---

## Problem

Case 7 watches the layer below the code: IaC templates and live cloud resources — queues,
event hubs, and the drift between what the templates declare and what the cloud actually
runs.

This is the least code-shaped capability in the platform, and the one furthest from the
current wedge. It is specified here so the boundary is explicit rather than assumed.

---

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | Inspect IaC templates in the repo | ❌ Not built | Static; the tractable half |
| 2 | Inspect live cloud resources | ❌ Not built | Requires read credentials per cloud — a materially larger trust ask than a GitHub App |
| 3 | Detect template ↔ reality drift | ❌ Not built | The actual value of the case |
| 4 | Cloud-agnostic agent prompts | ❌ Not built | Three clouds already have adapter precedent ([phase-1/07](../../phase-1/07-serverless-webhook-adapters/spec-plan.md)) |
| 5 | Daily digest report | ❌ Not built | |
| 6 | Cron/timer-triggered deployment | ❌ Not built | See [03-scheduled-audit-runner](../03-scheduled-audit-runner/spec-plan.md) |
| 7 | Credentials via `SecretResolver` | — | Already exists; per-tenant cloud bindings are already in `TenantEnvironment` |

---

## Existing System Fit

| Concern | Existing module | What you reuse |
|---|---|---|
| Per-tenant cloud bindings | `agent_core/models/tenant.py` | `TenantEnvironment` already carries `cloud_provider: Literal["azure","aws","gcp"]` plus `AzureEnvironment` (`subscription_id`, `resource_group`, `function_app_name`, `key_vault_uri`, `storage_account_uri`, `region`), `AwsEnvironment` (`region`, `lambda_arn`, `api_gateway_url`, `secrets_manager_arn`), `GcpEnvironment` (`region`, `function_url`, `secret_manager_project`) |
| Credentials | `agent_core/secrets.py` `SecretResolver` | `resolve(name, env_var=None, tenant_env=None)` — already backed by Key Vault / Secrets Manager / GCP Secret Manager / Vault. **Reuse; do not re-invent** |
| Agent base | `agent_core/agents/base.py` | `BaseAgent(llm_client)`, `execute(context) -> None` |
| Provider seam | `agent_core/models/client.py` | The `LLMClient` protocol — never a concrete client |
| Cloud-agnostic precedent | `cloud_deployment/agent_serverless/adapters/` | Three adapters over one handler: business logic shared, per-cloud code thin |
| Scheduling | [phase-4/03](../03-scheduled-audit-runner/spec-plan.md) | This is a job action, not its own runner |
| Report persistence | see [phase-4/01](../01-architecture-compliance-audit/spec-plan.md) | Reuse `audit_reports` with `kind='infra'` — do **not** add a second report table |

**The credential boundary is the design line.** The template-parsing half needs no cloud
credentials and is buildable today; the live-resource half needs read access per cloud. Keep
them separable in code so the first half ships and runs alone.

---

## Functional Behavior (proposed)

```
daily trigger
  → parse IaC templates            (repo-side, no cloud credentials)
  → [optional] query cloud APIs    (requires read credentials)
  → diff declared vs. actual
  → operational health digest
```

Splitting at the credential boundary is deliberate: the template-only half is buildable today
and useful alone; the live-resource half needs a customer willing to grant cloud read access.

---

## Contracts (proposed)

Read-only, always. Nothing in this capability should be able to modify infrastructure — the
platform's write path is deliberately limited to draft PRs against code.

---

## Risks & Open Questions

- Cloud read credentials are a much bigger ask than repo access; likely the real adoption
  blocker, not the engineering.
- IaC formats (Bicep, Terraform, CloudFormation, Pulumi) fragment the parsing effort
  immediately.
- Furthest capability from the wedge's proven value — the honest question is whether it
  should exist in this product at all.

---

## Implementation Plan

Split at the credential boundary — steps 1–4 need no cloud access and deliver value alone.

| # | Step | Files touched | Done when |
|---|---|---|---|
| 0 | Resolve the open decisions — **decision #1 is whether to build this at all** | — | Answers recorded in this spec |
| 1 | Discover IaC files in the repo | `agent_core/` (new module) | Locates templates for the one chosen format |
| 2 | Parse to a normalized `DeclaredResource` set | same module | Format-specific parsing confined to one adapter function |
| 3 | Report declared resources | reuse `audit_reports` (`kind='infra'`) | Runs with zero cloud credentials |
| 4 | Register as a job action | `agent_core/cli.py` | Runnable via `agent-cli`; enqueueable |
| — | *— credential boundary —* | | *Everything below needs cloud read access* |
| 5 | Read-only cloud queries per provider | `agent_core/integrations/` | Credentials only via `SecretResolver` + `TenantEnvironment` |
| 6 | Diff declared vs. actual | same module | Drift items, not a resource inventory |
| 7 | Narrate drift via `LLMClient` | `agent_core/agents/` | Cloud-agnostic prompts |

**File-count check:** steps 1–4 are ~2 new files. Steps 5–7 should be a **separate approval**
under `99-execution-enforcement.md`'s anti-bloat limits, not bundled into one change.

### Read-only by construction

Nothing in this capability may modify infrastructure. Enforce it structurally — use read-only
SDK clients and credentials scoped to read-only roles, so that a write is impossible rather
than merely absent. The platform's write path is deliberately limited to draft PRs against
code, and this capability must not become the exception.

---

## Decisions Required Before Implementation

**STOP.** Per [`99-execution-enforcement.md`](../../../99-execution-enforcement.md) — *"For
ambiguous requests: respond with questions. Not code."* Ask the user; do not pick a default.

| # | Decision | Options | Why it can't be defaulted |
|---|---|---|---|
| 1 | **Does this belong in the product at all?** | Build; defer; or drop | The spec says outright: *"the honest question is whether it should exist in this product at all"* and calls it the *"least connected item on the roadmap."* Its Review Notes make resolving this the precondition for building. **Do not skip this question** |
| 2 | **Which IaC format first?** | Bicep (matches existing Azure work), Terraform (broadest), CloudFormation, or Pulumi | *"IaC formats fragment the parsing effort immediately."* One format, proven, before a second |
| 3 | **Is the live-query half in scope?** | Template-only; or both | Cloud read credentials are *"a much bigger ask than repo access; likely the real adoption blocker."* Template-only is buildable today |
| 4 | **Which cloud first for live queries?** | Azure, AWS, or GCP | Only relevant if 3 includes live queries; `TenantEnvironment` already supports all three |
| 5 | **What is actionable drift?** | Any difference; or a curated severity set | *"Drift detection produces actionable items, not a resource inventory"* — the filter is undefined |
| 6 | **Where does the digest land?** | Same surface decision as [phase-4/01](../01-architecture-compliance-audit/spec-plan.md) and [phase-3/04](../../phase-3/04-frontend-error-digest/spec-plan.md) | Decide once across all three; three digest surfaces would be the bloat this constitution forbids |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Simplicity** | Build the template-only half first; live queries only on a real request |
| **Execution Enforcement** | Read-only by construction |

---

## Success Criteria

- [ ] Template parsing works for one IaC format end to end
- [ ] No code path can write to cloud infrastructure
- [ ] Drift detection produces actionable items, not a resource inventory

---

## Review Notes

Nothing to review yet. Before building, resolve whether this belongs in the product's scope —
it is the least connected item on the roadmap.
