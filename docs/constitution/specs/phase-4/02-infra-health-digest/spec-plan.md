# Spec Plan: Infra & Messaging Digest

**Phase:** 4 — Operational & Compliance Audits
**Case:** 7 — Platform Health
**Depends on:** [03-scheduled-audit-runner](../03-scheduled-audit-runner/spec-plan.md)
**Status:** `built` · 2026-08-25 · Both tasks done 2026-08-25. Task 01 (template-only slice) and Task 02 (Azure live-query, presence/absence drift) built and verified same day. See [phase-4-implementation-log.md](../../../../status/phase-4-implementation-log.md)

**Where this screen goes:** [phase-d/04](../../phase-d/04-workspace-shell-and-navigation/spec-plan.md)'s
extension rule — an infra digest is a run type in **Activity**, not a decision, so not Inbox, and
never a fifth top-level location. Same precedent as [phase-4/01](../01-architecture-compliance-audit/spec-plan.md)
and the held [phase-3/04](../../phase-3/04-frontend-error-digest/spec-plan.md). This forecloses
Decision 6 (below).

---

## ⚠️ Start here — how to run this spec

**Do not implement from this page.** It is the contract. The work is in [`tasks/`](tasks/); each
task file opens with its own "Before you start" block.

| Order | Task | Settle before starting |
|---|---|---|
| 1 | [01 — IaC Template Parsing (No Cloud Credentials)](tasks/01-iac-template-parsing.md) | ✅ **Done 2026-08-25.** `agent_core/infra_audit.py::run_template_parsing`, `agent-cli infra-audit`. See [phase-4-implementation-log.md](../../../../status/phase-4-implementation-log.md)'s dated entry |
| 2 | [02 — Live Cloud Queries and Drift Detection](tasks/02-live-query-and-drift.md) | ✅ **Done 2026-08-25.** `agent_core/integrations/azure_resource_query.py`, `agent_core/infra_audit.py::run_live_drift_check`, `agent-cli infra-audit --live`. See [phase-4-implementation-log.md](../../../../status/phase-4-implementation-log.md)'s dated entry |

Ships as a **manual `agent-cli` job action**, same shape as phase-4/01 — it does not need
[phase-4/03](../03-scheduled-audit-runner/spec-plan.md)'s scheduler loop to be useful or
testable (that spec is already done); wire it to the scheduler once Task 01 lands.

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
| 1 | Inspect IaC templates in the repo | ✅ Built (Task 01) | `agent_core/infra_audit.py::run_template_parsing`, Bicep only (Verified Decision 2) |
| 2 | Inspect live cloud resources | ✅ Built (Task 02) | `agent_core/integrations/azure_resource_query.py::query_live_resources` — Azure only (Verified Decision 4), not the other clouds |
| 3 | Detect template ↔ reality drift | ✅ Built (Task 02) | `agent_core/infra_audit.py::diff_declared_vs_actual` — presence/absence only (Verified Decision 5), not property-level |
| 4 | Cloud-agnostic agent prompts | ⚠️ Partially built (Task 02) | `agent_core/agents/infra_audit.py::InfraDigestAgent`'s prompt *vocabulary* is cloud-agnostic (no "Azure"/"ARM"), but its only live-query source is Azure — the adapter-per-cloud precedent this row cites isn't reproduced yet; would need Decision 4 reopened |
| 5 | Daily digest report | ✅ Built (Task 02) | Narration via `LLMClient`, persisted to `audit_reports` — no scheduler wiring yet, see row 6 |
| 6 | Cron/timer-triggered deployment | ❌ Not built | See [03-scheduled-audit-runner](../03-scheduled-audit-runner/spec-plan.md) — `agent-cli infra-audit`/`--live` exist as a manual job action but aren't registered with the scheduler |
| 7 | Credentials via `SecretResolver` | ✅ Built (Task 02) | `azure_resource_query.py` resolves Azure credentials only via `SecretResolver` + `TenantEnvironment.azure` |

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

All six rows closed — see **Verified Decisions** below. Decisions 1–3 and 6 closed 2026-08-25 (the
Task 01 session); Decisions 4 and 5 closed in a later Mode A session, also 2026-08-25, once the
user chose to reopen the live-query half rather than leave it deferred. None rose to a new ADR:
Decisions 1 and 3 are scope/priority calls (same category as phase-3/04's held Decision 1); the
rest reuse existing seams (`TenantEnvironment.azure`, `SecretResolver`, the adapter precedent).

---

## Verified Decisions

| # | Decision | Answer | Why |
|---|---|---|---|
| 1 | **Does this belong in the product at all?** | **Build — template-only slice** | User's call. Unlike [phase-3/04](../../phase-3/04-frontend-error-digest/spec-plan.md) (held — blocked on an unbuilt scheduler dependency and no real production traffic), this spec's scheduler dependency ([phase-4/03](../03-scheduled-audit-runner/spec-plan.md)) is now done, and the template-parsing half needs zero cloud credentials — a genuinely buildable slice with no external blocker |
| 2 | **Which IaC format first?** | **Bicep** | The only IaC file anywhere in this repo is `website/infra/main.bicep` (weak evidence — it's the marketing site's own infra, not a customer-repo fixture — but the only precedent that exists), plus the Azure-first adapter precedent ([phase-1/07](../../phase-1/07-serverless-webhook-adapters/spec-plan.md)) |
| 3 | **Is the live-query half in scope?** | **No — template-only for this build; live-query half deferred** | Cloud read credentials are a materially bigger adoption ask than repo access, and there is no customer who has agreed to grant them yet. Matches [phase-4/01](../01-architecture-compliance-audit/spec-plan.md)'s own precedent (Verified Decision 5): ship one narrow, fully-supported slice end to end before widening scope |
| 4 | **Which cloud first for live queries?** | **Azure** | Task 01 already picked Bicep — Azure's own IaC language — as the declared-resource source. A live-query diff only makes sense against the cloud whose resources Bicep actually declares; AWS or GCP would either require a second IaC format (reopening Decision 2) or compare Bicep-declared Azure resources against the wrong cloud's live state. `AzureEnvironment` (`subscription_id`, `resource_group`, `key_vault_uri`) already exists on `TenantEnvironment`, and `cloud_deployment/agent_serverless/adapters/azure_functions.py` is the adapter precedent |
| 5 | **What is actionable drift?** | **Presence/absence only** — declared-in-Bicep-but-missing-in-Azure, and present-in-Azure-but-undeclared. No property-level diffing (SKU, tier, config values) in this slice | Property-level diffing needs a per-resource-type comparison schema — a materially larger lift, and matches this spec's own precedent (Decision 3, phase-4/01 Verified Decision 5) of shipping one narrow slice before widening. Success Criteria require "actionable items, not a resource inventory" — presence/absence clears that bar without needing per-type schemas |
| 6 | **Where does the digest land?** | **Its own surface within Activity** (a run type, not an approval) | Closed from existing evidence, not asked — [ADR 0018](../../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md), same precedent already applied to phase-4/01 and phase-3/04 |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Simplicity** | Build the template-only half first; live queries only on a real request |
| **Execution Enforcement** | Read-only by construction |

---

## Success Criteria

- [x] Template parsing works for one IaC format end to end — Bicep, Task 01, verified against
  the repo's real `website/infra/main.bicep`
- [x] No code path can write to cloud infrastructure — `azure_resource_query.py` calls only
  `.resources.list_by_resource_group`; grepped clean of `create`/`update`/`delete`/`begin_*`
- [x] Drift detection produces actionable items, not a resource inventory — presence/absence
  only (declared-but-missing, present-but-undeclared), verified via a fixture with known drift

---

## Review Notes

- **Task 01 must not import a cloud SDK anywhere** — that is the whole point of the credential
  boundary Decision 3 just drew. A stray import (even an unused one, even for a "future" live-query
  stub) breaks the "runs with zero cloud credentials" evaluation criterion by construction, not just
  in intent.
- **Task 02 crosses the credential boundary and needs read cloud credentials configured to run
  end to end** — unlike Task 01, "runs with zero cloud credentials" is not one of its evaluation
  criteria. It is a **separate approval** from Task 01 under `99-execution-enforcement.md`'s
  anti-bloat limits (Implementation Plan step 5–7 split), and per Verified Decision 3, no customer
  has yet agreed to grant Azure read access — confirm that before actually running it against a
  real subscription, even though the decisions that gate *writing* the task are now closed.
- **Azure only in this slice** (Decision 4) — do not add AWS/GCP branches "for completeness";
  that would be scope creep past what Decision 4 actually closed.
- **Presence/absence drift only** (Decision 5) — do not add property-level diffing (SKU, tier,
  config values); that is explicitly out of scope for this slice and would need its own Decision 5
  reopening if wanted later.
