# Block: Infrastructure Agent

*Level 3 of [../05-building-block-view.md](../05-building-block-view.md). Code:
`agent_core/agents/infrastructure.py`, `agent_core/infra_audit.py`,
`agent_core/integrations/cloud_query.py`, `agent_core/cloud_ops/` (`proposal.py`, `iac.py`,
`verify.py`).*

## Purpose

Answer "what is running in this org's cloud, and where has it drifted from what we declared"
— across Azure, AWS and GCP — in language an operator can act on. The read half of Track C's
cloud-operations role ([ADR 0061](../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md) §1,
spec phase-b/21 unit R6). It links §07 Deployment View.

## Trigger

`agent-cli infra-audit --cloud {azure,gcp,aws} [--question <t>] [--live]` (R6, read),
`agent-cli infra-propose` / `agent-cli infra-verify` (R7, propose + verify), and the
`infrastructure` Claude Code skill. No webhook path, no scheduler.
Unit R20 ([ADR 0173](../../decisions/0173-baseline-section-07-is-the-infra-audit-report-reused-and-extended-and-the-deployment-button-reads-the-stored-findings.md)): the Product tab's **Read the cloud** button (admin or the `sre_ops` holder) queues `infra-audit --org-id … --report-baseline`, which binds each cloud from the org's stored grant, also runs the DevOps pipeline read, and posts one product-scoped §07. Still pressed, never scheduled.

## Inputs

`ContextBus.infra_inventory` (a list of `{symbolic_name, resource_type}` from
`infra_audit.run_live_inventory` → `cloud_query.query_live_resources`), `ContextBus.infra_drift`
(presence/absence lists from `run_live_drift_check`, Azure + Bicep only), `ContextBus.infra_question`.
The agent never sees raw cloud API JSON — only these structured lists.

## Output — `ContextBus.audit_narrative`

A Markdown digest with fixed headings `## Summary`, `## Inventory`, `## Drift`, `## Answer`.
Persisted via `create_audit_report(kind="infra")` — an Activity run type, not an approval
([ADR 0018](../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md); phase-4/02 VD6).

## Algorithm

1. `_tenant_env_for_cloud` builds the binding; credentials resolve only through
   `SecretResolver` + `TenantEnvironment` inside the adapter (VD3 — read-only role is the
   customer's to grant).
2. `run_live_inventory(tenant_env)` — one `list` call via the per-cloud adapter
   (`azure`/`aws`/`gcp_resource_query.py`), normalized to `LiveResource`.
3. `--live` + Azure + Bicep present → `run_live_drift_check` adds presence/absence drift.
4. `InfrastructureAgent.execute` narrates the structured read and answers `--question`,
   grounded — it names no resource absent from the lists. For the pure scheduled-drift path
   (no inventory, no question) it delegates to `InfraDigestAgent` unchanged.

## Change proposals — unit R7 (`propose_change`, [phase-b/22](../../constitution/specs/phase-b/22-infra-change-proposals/spec-plan.md))

`InfrastructureAgent.propose_change(context)` turns a change intent + the read-only inventory
into a `ChangeProposal` (`agent_core/cloud_ops/proposal.py`): `summary` / `rationale` / `risk`
/ `risk_level`, `commands` (a list of `{cloud, argv, purpose}` — literal `az`/`gcloud`/`aws`
invocations **for a human to run**, never a shell string), `iac_patch` (a diff sketch, or
null), `rollback`, and `expected_check` (read-only `show`/`list`/`describe` calls). `validate()`
rejects a shell-string command, a first token that is not a cloud CLI, and any `commands`
without a matching `expected_check`.

`agent-cli infra-propose` runs the flow: read → `propose_change` → IaC-declaration check
(`cloud_ops/iac.py`, Bicep discovery + a shallow `*.tf` grep, VD3) → with `--open-pr` on a
declared resource, a **draft** PR via `github_pr.open_draft_pr` → `hosted_client.post_cloud_proposal`
→ the hosted app opens one `cloud_change` approval (`POST /api/cloud-proposals`). **STOP.** The
human runs the commands; `agent-cli infra-verify --proposal <id>` then runs
`cloud_ops/verify.run_expected_checks` (read-only) and posts `pass`/`fail`/`unverified` onto
the gate. `unverified` never becomes `pass` — absence of an error is not success (ADR 0061 §2).

The gate is assigned to the org's **SRE/Ops slot** — an org-scoped `org_personas` row
([ADR 0063](../../decisions/0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md);
`POST /api/orgs/{id}/personas`, admin-only), with the earliest org admin as substitute
([ADR 0045](../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)).
Approving the gate records that the plan is sanctioned to run — there is no on-approve hook
(ADR 0057).

## Read-only by construction

The only cloud call any code path makes is a `list`/`get`/`describe`
([ADR 0061](../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md) §5).
`tests/agent_core/test_cloud_query_readonly.py` greps the adapters, the agent, **and the
whole `agent_core/cloud_ops/` package** for a mutation verb / shell-out and expects none.
R7's `commands[]` are text for a human — the runtime runs only the read-only `expected_check`.

## HITL

R6 (read/narrate) creates no approval. R7 (`propose_change` / `infra-propose`) opens one
`cloud_change` approval per proposal — HITL row 11, assigned to the SRE/Ops slot (ADR 0063).
`registry._HITL_ROWS["infrastructure"] == [11]`.

## Known gaps

- Drift is Azure + Bicep only; AWS/GCP get inventory + narration with an empty drift section.
- No conversational endpoint — one parameterised query + narration per invocation (VD4).
- Not exercised against a real cloud subscription — no customer read-only credential yet
  (phase-4/02 VD3); adapters are structurally checked and stub-tested.
