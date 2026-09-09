# 0090. Cloud-grant artifacts are idempotent across grants, and Azure revocation defaults to an org-scoped action

**Status:** Accepted — **built** (unit R17, spec phase-b/35, 2026-09-05)
**Date:** 2026-09-05
**Unit:** R17 — cloud-grant artifact idempotency · spec
[phase-b/35](../constitution/specs/phase-b/35-cloud-grant-artifact-idempotency/spec-plan.md) ·
stream `deployment`
**Amends:** [ADR 0084](0084-customer-facing-cloud-artifacts-carry-per-grant-names.md) §1 — extends
per-grant naming to the one AWS resource that cannot be named per grant (the OIDC provider), and
**corrects** its *Consequences* claim that "GCP and Azure need no equivalent change." That claim is
wrong for GCP, as recorded below. **Does not change** ADR 0084 §2/§3 (the AWS `resource_conflict`
class, the signed-URL template delivery).
**Bound by:** [ADR 0067](0067-each-team-is-its-own-org-there-are-no-sub-orgs.md) — each team is its
own org, which is what makes two orgs sharing one AWS account, one GCP project, or one Entra tenant
an expected configuration rather than an edge case. [ADR 0078](0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
§7 / [ADR 0057](0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)
— nothing here has the platform apply a change in a customer's cloud; every command in this ADR is
one the customer runs themselves. [ADR 0080](0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md)
§3 — Azure isolation rests on the tenant boundary, consent, and role assignments, never a per-org
value; §3 below works within that constraint rather than against it.

## Context

Unit R12 (spec [phase-b/30](../constitution/specs/phase-b/30-customer-granted-cloud-access/spec-plan.md))
shipped three live, credential-free cloud grants. VD6 mints a fresh audience on every `POST`, and
the only path to a fresh audience is deleting the existing grant first (VD7 — only the customer can
revoke the underlying trust; our `DELETE` only forgets our row). A live GCP run on 2026-09-05 hit the
consequence of that combination: the setup artifact a customer re-runs after a delete→recreate is
**not idempotent**, on two of the three clouds, for two structurally different reasons. A third,
unrelated gap in the same investigation — Azure's shared-tenant revocation blast radius — is folded
into this same decision and this same unit's task files, on request, rather than being routed
elsewhere.

**Azure is exempt from the create-side half of this ADR**, verified in code, not assumed: VD6a /
[ADR 0080](0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md)
§1 stores `NULL` for both `audience` and `external_id`, so an Azure grant mints no per-grant value
that a re-run could collide on. Azure's gap, addressed in §3, is revocation, not creation.

## Decision

### 1. AWS: the issuer trust and the per-grant role become two artifacts

`render_aws_cloudformation_template` currently emits one stack per grant, containing both an
`AWS::IAM::OIDCProvider` for our issuer URL and an `AWS::IAM::Role` trusting it. IAM permits
**exactly one** OIDC provider per URL per account — it is a property of the *account*, not of the
grant — so it cannot be suffixed per grant the way [ADR 0084](0084-customer-facing-cloud-artifacts-carry-per-grant-names.md)
§1 suffixed the role and the stack. A second stack in the same account (a delete→recreate, or a
second org sharing the account — [ADR 0067](0067-each-team-is-its-own-org-there-are-no-sub-orgs.md)
makes the latter likely) fails `EntityAlreadyExists` on the provider resource, and CloudFormation
**rolls the entire stack back**: the customer is left with the old, stale-audience role (or nothing,
on a first attempt) and no signal from us that anything went wrong.

**The artifact is split into two stacks, matching what the two resources actually are:**

- An **issuer-trust stack**, deployed **once per AWS account**, owning only the
  `AWS::IAM::OIDCProvider`, seeded with this grant's audience as its `ClientIdList`'s first (and,
  at that point, only) entry.
- A **role stack**, deployed **every grant**, suffixed exactly as ADR 0084 §1 already suffixes it,
  owning only the `AWS::IAM::Role` and taking the OIDC provider's ARN as a template parameter rather
  than creating it.

The panel asks the admin one branching question before rendering an artifact: *"Has this AWS
account already been connected to VyomGrid before — by this org or another?"*

- **No** → the combined quick-create experience is unchanged: one stack, both resources, today's
  UX, for the common first-connection case.
- **Yes** → the panel hands out the role-only stack, plus the one-line command that does what
  CloudFormation structurally cannot — extend the existing provider's trust:
  ```
  aws iam add-client-id-to-open-id-connect-provider \
    --open-id-connect-provider-arn <the account's existing VyomGrid provider ARN> \
    --client-id <this grant's audience>
  ```
  The provider ARN is discoverable with `aws iam list-open-id-connect-providers`, documented in the
  artifact's own instructions.

**Detection stays as defense-in-depth, not as the fix.** AWS field record F4 asked at minimum for
the `EntityAlreadyExists` rollback to be caught and explained; that check remains for an admin who
answers the branching question wrong, but it is no longer the primary mechanism — a customer who
answers correctly never hits the rollback at all.

**Rejected: a custom-resource Lambda that auto-detects and creates-or-updates the provider in one
combined template.** It would remove the branching question, but it requires the Lambda's execution
role to hold `iam:*OpenIDConnectProvider*` write actions in the customer's account — a materially
larger IAM footprint than the read-only story this unit exists to sell, shipped inside a template a
security reviewer is explicitly invited to read line by line (ADR 0084 §1's `VyomGridReadOnlyAccessRole`
near-miss is exactly the kind of self-inflicted footprint this rejects). The packaging and
maintenance cost (bundling Lambda code in a template, cold starts, a second thing to version) is not
repaid by removing one yes/no question from an already-guided flow.

**Rejected: a documented manual two-step (delete the old stack first).** Works for the same-org
delete→recreate case. Does not work for two different orgs sharing one AWS account — neither org can
delete the other's stack, and neither should be able to.

### 2. GCP: resource IDs become per-grant, exactly as AWS's role name already is

Unlike AWS's OIDC provider, nothing about a GCP Workload Identity Pool, its OIDC provider, or a
service account is structurally singular per project — GCP imposes no "exactly one" ceiling here.
The only reason `render_gcp_grant_template`'s re-run collides is that `GCP_DEFAULT_POOL_ID`,
`GCP_DEFAULT_PROVIDER_ID` and `GCP_DEFAULT_SERVICE_ACCOUNT_ID` are fixed strings
(`"vyomgrid"` / `"vyomgrid-oidc"` / `"vyomgrid-federated-read"`), so a second `gcloud ... create`
against the same project — a delete→recreate, or a second org sharing the project — fails
`ALREADY_EXISTS` on a plain naming collision, not a resource-count limit.

**`render_gcp_grant_template`'s three IDs are suffixed with the grant's `external_id` prefix**, using
the same derivation AWS's role and stack names already use ([ADR 0084](0084-customer-facing-cloud-artifacts-carry-per-grant-names.md)
§1) — never customer-chosen, so it need not be captured, stored, or echoed back correctly in every
later instruction. GCP's tighter character budget on service-account IDs (30 characters) is a
sizing detail for the task file, not a reason to choose a different mechanism.

**Rejected: idempotent `describe`-then-`create`, reusing the fixed names and updating in place if
found.** This is actively unsafe, not merely inelegant, for the two-orgs-one-project case: the
*second* org's script would `describe`, find the *first* org's pool already present, and either fail
confusingly or — worse, if written to "helpfully" update in place — silently rebind an existing
trust to a different org's audience. That is a security incident, not a UX papercut, and it is
rejected outright rather than scoped down.

**This corrects [ADR 0084](0084-customer-facing-cloud-artifacts-carry-per-grant-names.md)'s
*Consequences*** *("GCP and Azure need no equivalent change … neither creates a fixed-name resource
that can collide")*. That sentence is factually wrong for GCP — `GCP_DEFAULT_POOL_ID` /
`_PROVIDER_ID` / `_SERVICE_ACCOUNT_ID` are exactly fixed-name resources that collide — and is the
reason this gap went unscoped for a full day of sessions after ADR 0084 shipped. ADR 0084 itself is
not edited (ADRs are append-only); this paragraph is the correction of record.

### 3. Azure: revocation defaults to removing this org's own role assignments, not deleting the shared enterprise application

A separate gap, folded into this ADR and this unit's task files on request rather than routed to a
new unit: two orgs in one Entra tenant share **one** enterprise application — it is our multi-tenant
app's single service-principal object in that tenant, not a per-grant or per-org object
([ADR 0080](0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md)
§3 already establishes this: a managed-identity FIC carries no per-org claim, and none can be added).
Today's documented revocation path, `CLOUD_REVOCATION_COMMAND.azure` (`az ad sp delete --id <the
enterprise application's object id>`), deletes that shared object outright. Org A following it
silently breaks org B's active grant, with no warning to A and no signal to B beyond a subsequent
read failure.

**The fix works within [ADR 0080](0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md)
§3's constraint rather than against it: role assignments, unlike the service principal, are already
scoped per resource group (or workspace) — per org, by construction, since each org names its own
resource group when it connects.** Removing exactly the role assignments this org's admin created
(`az role assignment delete`, the mirror image of the `az role assignment create` commands
`render_azure_grant_template` already generates) revokes this org's access completely without
touching the shared enterprise application at all. This is available today; it was simply never the
documented or recommended path.

- **The primary, recommended revocation action becomes removing this org's own role assignments** at
  the resource group (and workspace) scope the grant recorded — generated as exact `az role
  assignment delete` commands, the same way the connect artifact generates `create` commands.
- **Deleting the enterprise application is demoted to a clearly-labeled last resort**, kept because
  it is the only complete-revocation path for an org that is confident it is the tenant's only
  VyomGrid connection, and copy changes to say so plainly rather than presenting both actions as
  equivalent.
- **The disconnect confirmation warns before it fires, not only in the response**, when this
  platform's own records show another org holds an active Azure grant against the same
  `azure_tenant_id`. This needs no new customer-cloud read: `org_cloud_grants` already stores
  `azure_tenant_id` per grant, so the check is a same-database query across orgs, keyed on tenant id,
  never a value about a specific other org disclosed to the one disconnecting (a count, not names).
- **No change to how a grant is created, validated, or to [ADR 0080](0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md)'s
  identity model.** This section is revocation copy and one cross-org read-only warning query —
  nothing about the federation mechanism changes.

**Rejected: per-org Entra app registrations**, which would give each org its own deletable object
and sidestep the shared-object problem entirely. Rejected on the same grounds
[ADR 0080](0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md)
already established: the FIC is on *our* app registration, org-independent by design, and provisioning
a distinct app per org would require a distinct FIC per org against the 20-per-application cap and a
materially larger consent and management burden for every customer — solving a revocation edge case
by giving up the property (one trust, created once, never grows with customer count) ADR 0080 §2
named as a deliberate benefit.

## Consequences

- **AWS gains a second customer-facing artifact and one branching question** in the connect panel.
  Existing deployed grants are unaffected — a grant minted before this ADR keeps validating off the
  role ARN the customer pasted back, exactly as ADR 0084 §1's *Consequences* already established;
  the provider split changes nothing about how validation reads a grant.
- **GCP's three default resource-name constants become per-grant, not fixed.** A pre-existing grant
  (using the unsuffixed names) is never re-rendered and keeps validating off the workload-identity
  provider resource name and service-account email the customer pasted back, mirroring the AWS
  precedent exactly.
- **Azure's revocation copy changes, and one new cross-org read-only query is added** (count of other
  active azure grants sharing a tenant id). No migration: `azure_tenant_id` is already a stored
  column on `org_cloud_grants`.
- **`docs/help/*field-record*.md` files are not edited.** They are dated evidence of what was
  actually deployed on the day (AWS field record F4, GCP field report) and stay as they are; this ADR
  and the unit-catalog entry for R17 are where the resolution is recorded.

## Alternatives considered

Per-decision alternatives and their rejections are recorded in place in §1–§3 above, following this
repository's convention for a multi-part ADR (mirrors [ADR 0078](0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)'s
structure).
