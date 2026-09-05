# Mode B session prompts — unit R17, spec phase-b/35

Unit R17's three task files are **independent — no ordering dependency, no shared migration** (spec
[phase-b/35](../constitution/specs/phase-b/35-cloud-grant-artifact-idempotency/spec-plan.md), Status
`decisions-closed`, [ADR 0090](../decisions/0090-cloud-grant-artifacts-are-idempotent-and-azure-revocation-is-org-scoped-by-default.md)).
**Pick one task file per session** (CLAUDE.md §2 — the session unit is one task file, not a whole
spec) and paste the matching prompt below as the opening message of a fresh Mode B session. Any of
the three may go first.

---

## `tasks/01` — AWS issuer-trust / role stack split

```
Refer to CLAUDE.md and unit-catalog.md. Mode B implementation session, stream `deployment`, for unit R17 — spec phase-b/35, tasks/01 (the AWS issuer-trust / role stack split). Decisions are closed: ADR 0090 §1. No decision to make here — if anything in the task file reads like an open fork, stop and say so rather than picking a branch.

Read first: the spec's § Start here and § Review Notes (1 and 2 apply to this task); tasks/01's ⚠️ Before you start in full; ADR 0090 §1 (including its rejected alternatives — a custom-resource Lambda and a documented manual two-step, both rejected, do not re-propose either); ADR 0084 §1 (what it already suffixed, and why the OIDC provider is the one resource it could not); agent_core/cloud_credentials/aws.py in full.

Record `uv run pytest` before the first edit — expected 524 passed (2026-09-05); say so if yours differs. Implement Steps 1–5 in tasks/01: split `render_aws_cloudformation_template` into `render_aws_issuer_trust_template` (provider only), `render_aws_role_template` (role only, taking the provider ARN as a template parameter), and `render_aws_combined_template` (both, byte-identical in shape to today's single-stack output — Review Note 1); add `aws_add_client_id_command` and `aws_list_providers_command`; wire `GET .../cloud-grants/aws/template?account_state=new|existing` with no silent default when the parameter is omitted; add the panel's one branching question before fetching the AWS template, storing the answer only in the request. Do not touch `_aws_adapter` or `validate_aws_grant`'s pass/fail assertions (VD7) — the task's Evaluation Criteria include a regression check that a pre-task, unsuffixed grant still validates `active`.

Verify every Evaluation Criterion in tasks/01 with real output, including the structural-equality diff between the new combined-template output and the pre-task output. Close the loop: append a dated entry to docs/status/phase-b-implementation-log.md (which Steps done, which criteria verified and by what signal, test count before/after, files touched), update docs/constitution/product/map/ rows if the template route's shape changed, and leave the spec's Status line as `decisions-closed` unless all three tasks are done this session (they are independent — do not attempt tasks/02 or tasks/03 in the same sitting unless asked). Do not commit without being asked (K8).
```

## `tasks/02` — GCP per-grant resource names

```
Refer to CLAUDE.md and unit-catalog.md. Mode B implementation session, stream `deployment`, for unit R17 — spec phase-b/35, tasks/02 (GCP per-grant resource names). Decisions are closed: ADR 0090 §2. No decision to make here.

Read first: the spec's § Start here and § Review Notes (2 and 3 apply to this task — Review Note 3's 30-character service-account-ID limit is a hard constraint, not a suggestion); tasks/02's ⚠️ Before you start in full; ADR 0090 §2 (including why idempotent describe-or-create is rejected as unsafe, not merely more complex — do not re-propose it); agent_core/cloud_credentials/aws.py::aws_grant_name_suffix and agent_core/cloud_credentials/gcp.py::render_gcp_grant_template in full.

Record `uv run pytest` before the first edit — expected 524 passed (2026-09-05); say so if yours differs. Implement Steps 1–5 in tasks/02: lift the suffix derivation to `agent_core/cloud_credentials/types.py::grant_name_suffix` (keep `aws_grant_name_suffix` as a thin wrapper so AWS behavior and its tests are untouched); shorten `GCP_DEFAULT_SERVICE_ACCOUNT_ID` so the suffixed result stays within GCP's 30-character service-account-ID limit (compute the suffixed length before choosing where to shorten); make `render_gcp_grant_template`'s three defaults per-grant via a new `external_id` parameter, mirroring the AWS signature exactly; wire the grant's `external_id` into the `GET .../cloud-grants/gcp/template` call site. No panel change is required — GCP has no per-account singleton to route around, so there is no branching question to add (unlike AWS's tasks/01). Do not touch `_gcp_adapter` or `validate_gcp_grant`'s pass/fail assertions (VD7) — the task's Evaluation Criteria include a regression check that a pre-task, unsuffixed grant still validates `active`.

Verify every Evaluation Criterion in tasks/02 with real output, including the length/regex assertion on the generated service-account ID and the non-collision check between two different `external_id` values. Close the loop: append a dated entry to docs/status/phase-b-implementation-log.md, update docs/constitution/product/map/ rows if a contract shape changed, and leave the spec's Status line as `decisions-closed` unless all three tasks are done this session (they are independent — do not attempt tasks/01 or tasks/03 in the same sitting unless asked). Do not commit without being asked (K8).
```

## `tasks/03` — Azure org-scoped revocation

```
Refer to CLAUDE.md and unit-catalog.md. Mode B implementation session, stream `deployment`, for unit R17 — spec phase-b/35, tasks/03 (Azure org-scoped revocation). Decisions are closed: ADR 0090 §3. No decision to make here — in particular, do not add any per-org value to the Azure federated identity credential; that is explicitly rejected (ADR 0080 §3, re-affirmed in ADR 0090 §3), not merely undiscussed.

Read first: the spec's § Start here and § Review Notes (2, 4 and 5 apply to this task); tasks/03's ⚠️ Before you start in full; ADR 0090 §3 and ADR 0080 §3 (Azure isolation is the tenant boundary, consent, and role assignments — never a per-org value); agent_core/cloud_credentials/azure.py::render_azure_grant_template in full (the `assignments` list you mirror for removal); agent_monitoring/api/_helpers.py::CLOUD_GRANT_REVOCATION_STEP and agent_monitoring/frontend/src/components/ConnectCloud/copy.ts's CLOUD_REVOCATION_STEP / CLOUD_REVOCATION_COMMAND / cloudRevocationCommand — two places carrying the same fact, both need editing; agent_monitoring/api/_app.py::api_delete_cloud_grant (~line 1264).

Record `uv run pytest` before the first edit — expected 524 passed (2026-09-05); say so if yours differs. Implement Steps 1–6 in tasks/03: add `count_other_active_cloud_grants_by_tenant` on both db backends (a count only — VD5, never the sibling org's id or name); add `azure_role_removal_commands` mirroring `render_azure_grant_template`'s assignment derivation for removal instead of creation; wire the sibling check into `api_delete_cloud_grant` and into a pre-delete read the panel can call before the confirm dialog renders (mirroring how CLOUD_RECONNECT_COST is already shown pre-delete); restructure both the Python and TypeScript revocation copy so role-assignment removal is primary and enterprise-app deletion is a labeled last resort (VD6 — kept, never removed); render the sibling warning in CloudGrantCard's confirm dialog, Azure only, only when a sibling is reported. Do not touch `_azure_adapter`, `validate_azure_grant`, or the federation/identity model (VD7).

Verify every Evaluation Criterion in tasks/03 with real output, including both-backends coverage of the sibling count (excluding the requesting org's own row and any non-`active` sibling), and that the response body never leaks a sibling's identity (grep the JSON, don't just eyeball it). Close the loop: append a dated entry to docs/status/phase-b-implementation-log.md, update docs/constitution/product/map/ rows for the new route/field, and flip the spec's Status line to `built` only if this is the last of the three tasks done (check the implementation log for the other two before assuming so). Do not commit without being asked (K8).
```
