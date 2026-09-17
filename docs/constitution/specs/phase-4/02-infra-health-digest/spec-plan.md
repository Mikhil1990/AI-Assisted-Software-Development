# Spec Plan: Infra & Messaging Digest



**Status:** `built` · 2026-08-25 · Both tasks done 2026-08-25. Task 01 (template-only slice) and Task 02 (Azure live-query, presence/absence drift) built and verified same day. See [phase-4-implementation-log.md](../../../../status/phase-4-implementation-log.md)

---

## Start here

The Infra & Messaging Digest runs daily to parse IaC templates (Bicep) and, optionally, query Azure resources. It detects presence/absence drift between declared templates and live resources and produces a read‑only health digest displayed in Activity. The feature is split at the credential boundary so the template‑only slice can ship immediately without cloud credentials. It provides operational insight while guaranteeing no write capability to infrastructure.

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

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| 1 | **Does this belong in the product at all?** | **Build — template-only slice** | User's call. Unlike [phase-3/04](../../phase-3/04-frontend-error-digest/spec-plan.md) (held — blocked on an unbuilt scheduler dependency and no real production traffic), this spec's scheduler dependency ([phase-4/03](../03-scheduled-audit-runner/spec-plan.md)) is now done, and the template-parsing half needs zero cloud credentials — a genuinely buildable slice with no external blocker |
| 2 | **Which IaC format first?** | **Bicep** | The only IaC file anywhere in this repo is `website/infra/main.bicep` (weak evidence — it's the marketing site's own infra, not a customer-repo fixture — but the only precedent that exists), plus the Azure-first adapter precedent ([phase-1/07](../../phase-1/07-serverless-webhook-adapters/spec-plan.md)) |
| 3 | **Is the live-query half in scope?** | **No — template-only for this build; live-query half deferred** | Cloud read credentials are a materially bigger adoption ask than repo access, and there is no customer who has agreed to grant them yet. Matches [phase-4/01](../01-architecture-compliance-audit/spec-plan.md)'s own precedent (Verified Decision 5): ship one narrow, fully-supported slice end to end before widening scope |
| 4 | **Which cloud first for live queries?** | **Azure** | Task 01 already picked Bicep — Azure's own IaC language — as the declared-resource source. A live-query diff only makes sense against the cloud whose resources Bicep actually declares; AWS or GCP would either require a second IaC format (reopening Decision 2) or compare Bicep-declared Azure resources against the wrong cloud's live state. `AzureEnvironment` (`subscription_id`, `resource_group`, `key_vault_uri`) already exists on `TenantEnvironment`, and `cloud_deployment/agent_serverless/adapters/azure_functions.py` is the adapter precedent |
| 5 | **What is actionable drift?** | **Presence/absence only** — declared-in-Bicep-but-missing-in-Azure, and present-in-Azure-but-undeclared. No property-level diffing (SKU, tier, config values) in this slice | Property-level diffing needs a per-resource-type comparison schema — a materially larger lift, and matches this spec's own precedent (Decision 3, phase-4/01 Verified Decision 5) of shipping one narrow slice before widening. Success Criteria require "actionable items, not a resource inventory" — presence/absence clears that bar without needing per-type schemas |
| 6 | **Where does the digest land?** | **Its own surface within Activity** (a run type, not an approval) | Closed from existing evidence, not asked — [ADR 0018](../../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md), same precedent already applied to phase-4/01 and phase-3/04 |

## Success Criteria

- [x] Template parsing works for one IaC format end to end — Bicep, Task 01, verified against
  the repo's real `website/infra/main.bicep`
- [x] No code path can write to cloud infrastructure — `azure_resource_query.py` calls only
  `.resources.list_by_resource_group`; grepped clean of `create`/`update`/`delete`/`begin_*`
- [x] Drift detection produces actionable items, not a resource inventory — presence/absence
  only (declared-but-missing, present-but-undeclared), verified via a fixture with known drift

---

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
