# Spec Plan: Cloud-grant artifact idempotency and Azure org-scoped revocation

**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** R17 — cloud-grant artifact idempotency —
[roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)
**Stream:** `deployment`
**Depends on:** [phase-b/30](../30-customer-granted-cloud-access/spec-plan.md) / unit R12 (the
grant record, the three per-cloud artifacts and validators this spec amends) ·
[phase-b/31](../31-connector-validation-evidence-and-failure-taxonomy/spec-plan.md) / unit R13
(`resource_conflict` failure classification, which task `01` makes structurally unreachable for new
AWS grants rather than merely classified)
**Governing ADR:** [ADR 0090](../../../../decisions/0090-cloud-grant-artifacts-are-idempotent-and-azure-revocation-is-org-scoped-by-default.md)
(read in full before this spec) · amends [ADR 0084](../../../../decisions/0084-customer-facing-cloud-artifacts-carry-per-grant-names.md)
§1 · bound by [ADR 0080](../../../../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md)
§3 (task `03` works within this constraint, not against it) ·
[ADR 0067](../../../../decisions/0067-each-team-is-its-own-org-there-are-no-sub-orgs.md) (why the
collisions this spec fixes are expected, not edge cases) ·
[ADR 0057](../../../../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md) /
[ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) (every
command this spec generates is one the customer runs themselves)
**Status:** `built` · 2026-09-05 · unit R17 · tests 548 · [ADR 0090](../../../../decisions/0090-cloud-grant-artifacts-are-idempotent-and-azure-revocation-is-org-scoped-by-default.md),
all three task files (`tasks/01` AWS, `tasks/02` GCP, `tasks/03` Azure) done

---

## Start here

- **What this delivers, in one sentence:** a customer can delete and recreate a cloud grant, and a
  second org can connect the same AWS account, GCP project, or Entra tenant as an existing grant,
  without the generated setup artifact failing on a naming collision it cannot explain — and an Azure
  admin disconnecting their own org no longer has the only documented path silently break a sibling
  org sharing their tenant.
- **Read before writing anything:** [ADR 0090](../../../../decisions/0090-cloud-grant-artifacts-are-idempotent-and-azure-revocation-is-org-scoped-by-default.md)
  **in full** — it has three sections, one per task below, each with its own rejected alternatives.
  [ADR 0084](../../../../decisions/0084-customer-facing-cloud-artifacts-carry-per-grant-names.md) §1
  (what it already suffixed, and why the OIDC provider could not be). [ADR 0080](../../../../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md)
  §3 (why Azure isolation is tenant boundary + consent + role assignments, never a per-org value —
  task `03` must not attempt to add one). `agent_core/cloud_credentials/{aws,gcp,azure}.py` in full.
  The two 2026-09-05 entries in [deployment.md](../../../../status/deployment.md) that found this gap.
- **Test baseline:** record `uv run pytest` before the first edit. Expected **524 passed**
  (2026-09-05). If yours differs, say so before starting.
- **Which step you are on:** [deployment.md](../../../../status/deployment.md) is this stream's
  ledger; `docs/status/phase-b-implementation-log.md` is the diary this spec appends to.

### Task split — independent, no ordering dependency between them

| Task | Delivers | Gated by |
|---|---|---|
| [`tasks/01`](tasks/01-the-aws-issuer-trust-split.md) | Splits the AWS artifact into a per-account issuer-trust stack and a per-grant role stack; the panel's branching question; the `add-client-id-to-open-id-connect-provider` path | — |
| [`tasks/02`](tasks/02-the-gcp-per-grant-names.md) | Per-grant suffixes on the GCP pool/provider/service-account IDs | — |
| [`tasks/03`](tasks/03-the-azure-org-scoped-revocation.md) | Azure revocation copy defaults to per-org role-assignment removal; a cross-org sibling-tenant warning before disconnect | — |

Each task touches a different cloud's adapter module and a disjoint slice of the panel; none reads
or depends on another's output. They may be done in any order, or by different sessions, and the
platform is correct with any subset done — the spec's evaluation is per task, not on the whole.

### Out of scope — named so a task does not drift into them

- **Any write to a customer's cloud.** Every command this spec generates or documents is one the
  customer runs themselves, in their own console, under their own credentials — matching
  [ADR 0078](../../../../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
  §7's read-and-propose boundary. If a step seems to need the platform to call a mutating API in a
  customer's account, stop — that is a new ADR, not a judgement call.
- **Per-org Entra app registrations for Azure**, or any other change to the Azure identity model.
  Rejected in ADR 0090 §3; [ADR 0080](../../../../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md)
  is unchanged.
- **A custom-resource Lambda for the AWS artifact.** Rejected in ADR 0090 §1 on IAM-footprint
  grounds. Do not reach for it as a simplification.
- **Editing `docs/help/*field-record*.md` files.** They are dated evidence of what was deployed on
  the day; ADR 0090 and this spec are where the resolution is recorded instead.
- **Any migration.** None of the three tasks needs a new column or table — `azure_tenant_id` (task
  `03`) and `external_id` (tasks `01`/`02`) already exist on `org_cloud_grants`. If a task turns out
  to need one, stop; that was not the decision made here.
- **Retroactively renaming or migrating existing deployed grants' resources.** ADR 0084 §1's
  *Consequences* precedent holds for all three clouds in this spec too: a grant minted before this
  ADR keeps validating off whatever the customer pasted back, whatever it is named.

---

## Problem

Verified against the code and two live incidents on 2026-09-05: `POST /api/orgs/{org_id}/cloud-grants`
refuses to recreate a grant while one exists (409, VD6 — the audience is minted once and never
rotated in place), so the only path to a fresh audience is deleting the existing grant first. On AWS
and GCP, that means the *next* connect artifact a customer runs is not idempotent against their own
account/project state: AWS's `AWS::IAM::OIDCProvider` is a per-account singleton keyed by URL that a
per-grant stack cannot suffix, and GCP's `render_gcp_grant_template` uses fixed resource-name
defaults. Both fail with an unexplained collision on a delete→recreate, and both fail the same way
when a *second org* shares the same AWS account or GCP project
([ADR 0067](../../../../decisions/0067-each-team-is-its-own-org-there-are-no-sub-orgs.md) makes that
a likely configuration, not a hypothetical one). Separately, Azure's documented revocation command
(`az ad sp delete`) deletes the one enterprise-application object every org in a shared Entra tenant
depends on, so one org's disconnect can silently break another's active grant.

## Existing System Fit

| Concern | Existing module | What you reuse |
|---|---|---|
| Per-grant name derivation | `agent_core/cloud_credentials/aws.py::aws_grant_name_suffix` | The exact 8-char `external_id`-slicing logic — task `02` needs the identical derivation for GCP's IDs; consider lifting it to `types.py` as a shared helper rather than duplicating it |
| The connect panel's branching/guided flow | `agent_monitoring/frontend/src/components/ConnectCloud/CloudGrantCard.tsx` (R14's step-from-grant-row model) | Task `01`'s branching question and task `03`'s warning both render as another step-conditional render, not a new component family |
| Per-cloud customer-facing copy | `agent_monitoring/frontend/src/components/ConnectCloud/copy.ts` | `CLOUD_REVOCATION_STEP` / `CLOUD_REVOCATION_COMMAND` / `cloudRevocationCommand` already exist; task `03` edits these, following the precedent set when `cloudRevocationCommand` became a function of the grant (2026-09-05) |
| Generating exact `az` commands from a grant's stored scope | `agent_core/cloud_credentials/azure.py::render_azure_grant_template` (the `assignments` list → `az role assignment create` commands) | Task `03` mirrors this to generate the `az role assignment delete` commands |
| Cross-org read on the grants table | `agent_monitoring/db_sqlite.py` / `db_postgres.py::list_org_cloud_grants` (currently scoped to one org) | Task `03` adds a new, narrowly-scoped query (count only, not names) rather than widening this one's contract |

---

## Verified Decisions

**VD1 — the AWS issuer-trust stack is deployed once per account, not once per grant.** Settled in
[ADR 0090](../../../../decisions/0090-cloud-grant-artifacts-are-idempotent-and-azure-revocation-is-org-scoped-by-default.md)
§1. The role stack stays per-grant, suffixed exactly as ADR 0084 §1 already does.

**VD2 — the panel asks one branching question for AWS**, never attempts to auto-detect the
account's existing state. We have no credential and no read access to a customer's account before a
grant is `active`, so there is nothing to probe; the admin is the only source of truth for "has this
account connected before."

**VD3 — GCP's `pool_id` / `provider_id` / `service_account_id` are always suffixed for a newly
rendered template**, with no idempotent/describe-or-create branch. Settled in ADR 0090 §2 —
describe-or-create was rejected as unsafe for the two-org case, not merely more complex.

**VD4 — a pre-ADR-0090 grant is never re-rendered and keeps validating on whatever the customer
pasted back**, for all three clouds, mirroring ADR 0084 §1's existing AWS precedent exactly. No task
in this spec reconstructs a resource name or ARN from a base string plus an ID; validation always
reads what is stored on the grant row.

**VD5 — the Azure sibling-tenant check is a count, never a list of the other org(s) or their
names.** One org must not learn which other org(s) share its Entra tenant through this platform's
own UI; it only needs to know that disconnecting the shared identity is not safe to do unilaterally.

**VD6 — removing this org's own role assignments is the primary recommended Azure revocation
action; deleting the enterprise application is kept, demoted to a labeled last resort, never
removed.** An org that is genuinely the tenant's only VyomGrid connection still needs a complete
revocation path, and role-assignment removal alone would leave the (harmless, unconsented-scope-free)
service principal object behind with no way to remove it from the UI's own instructions.

**VD7 — none of the three tasks touches `resolve_cloud_credential` dispatch, the validators' pass/fail
logic, or any migration.** This spec is entirely: two customer-facing artifact generators, one
routing question, one revocation-copy change, and one new narrowly-scoped read query. If an
implementation session finds itself editing `_aws_adapter` / `_gcp_adapter` / `_azure_adapter`
or `validate_*_grant`'s assertions, it has drifted out of this spec's scope.

## Review Notes

*What a reviewer checks a session did not accidentally undo, beyond re-reading the Evaluation
Criteria.*

1. **The combined (first-time) AWS artifact still renders as one stack, unchanged, when the admin
   answers "no."** Task `01` must not make the common case slower or add a step for an admin
   connecting their first grant in an account.
2. **A grant deployed before this spec still validates.** For all three clouds, run each validator
   against a fixture grant carrying the pre-suffix / unsuffixed values and confirm `active` is still
   reachable — this is VD4 as a test, not only as a sentence.
3. **The GCP service-account ID stays within GCP's 30-character limit** once suffixed. `"vyomgrid-
   federated-read"` (23 chars) plus an 9-character `"-" + 8-hex-suffix` is 32 — over the limit — so
   the base name itself must shorten, not just gain a shorter suffix.
4. **The Azure sibling-tenant warning fires only for *other* orgs' *active* grants**, never counting
   the requesting org's own row, and never counting a `pending` or `invalid` sibling grant that never
   actually consented in that tenant.
5. **`az role assignment delete` commands name the exact role and scope this grant actually holds**
   (from `feature_scopes` and the stored subscription/resource-group/workspace), not a guessed or
   hardcoded set — mirroring how `render_azure_grant_template`'s `create` commands are already
   derived, never templated as a fixed string.
