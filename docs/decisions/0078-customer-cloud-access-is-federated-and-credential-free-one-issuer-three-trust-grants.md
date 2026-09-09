# 0078. Customer cloud access is federated and credential-free: one issuer, three trust grants

**Status:** Accepted — **built** (unit R12, spec phase-b/30, 2026-09-03; the Azure leg verified live per [0080](0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md); amended by 0080/0084, §5 narrowed by [0087](0087-aws-multi-region-reads-are-per-grant-and-never-silently-default.md))
**Date:** 2026-09-02
**Unit:** R12 — customer-granted cloud access · spec
[phase-b/30](../constitution/specs/phase-b/30-customer-granted-cloud-access/spec-plan.md) ·
stream `deployment`
**Narrows:** [ADR 0057](0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)
§*Credentials* (see §7 below). **Does not change** its read-and-propose boundary.
**Companion:** [ADR 0079](0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md)
(the code seam).

## Context

Units **R6–R10** (Track C cloud operations, built 2026-08-30) and **A6** (the observability
connector family, built 2026-09-01) both read a customer's cloud. Verified against the code on
2026-09-02, every one of them reads it the same way: the customer must mint a **static credential**
in their own account, put it in their own secret store, and hand us the store's binding reference
on `org_runtime_config` (`key_vault_uri` / `secrets_manager_arn` / `secret_manager_project`).
`agent_core/secrets.py::SecretResolver` then resolves named secrets out of it —
`azure-client-secret`, `aws-access-key-id` / `aws-secret-access-key`, a GCP service-account key
behind Application Default Credentials — and the adapters consume them:

| Consumer | Credential it needs today |
|---|---|
| `integrations/azure_resource_query.py` | `ClientSecretCredential(azure-tenant-id, azure-client-id, azure-client-secret)` |
| `integrations/aws_resource_query.py`, `integrations/pipeline_query_aws.py` | `aws-access-key-id` + `aws-secret-access-key` (+ optional session token) |
| `integrations/gcp_resource_query.py` | Application Default Credentials — implicitly a service-account key file or an ambient identity |
| `integrations/observability/azure_monitor.py` | same Azure client secret |
| `integrations/observability/cloudwatch.py` | same AWS access key pair |
| `integrations/observability/gcp_errors.py` | same ADC |

This is **fine for `execution_mode=local`** — [ADR 0070](0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md)
§4's default, where the runtime is on the customer's own machine or CI and the ambient identity is
already theirs. It is **not acceptable for the hosted path**, and the hosted path is now real:

- [ADR 0068](0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)'s bounded
  enrichment query runs in the **hosted worker** ([ADR 0059](0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md)'s
  topology — the handler enqueues, the worker enriches), and A3's scheduled digest will read from
  the same side. Under the current mechanism that means the customer hands *us* a long-lived key.
- An enterprise in a secured Azure/AWS/GCP environment will not mint a static credential for a third
  party, will not accept "it's in a vault so it's fine" (the vault holds it; we still present it),
  and will ask for instant revocation and their own audit trail. A static key gives none of that:
  revocation means the customer remembering to delete a key we may have cached, and every call
  appears in their CloudTrail/Activity Log as *their* principal, not as us.

The market-standard answer is **federated, credential-free, customer-granted access**: the customer
creates a trust relationship in their own account pointing at an identity we prove cryptographically
per call. Every call is short-lived, every call is attributable to us in their own audit log, and
revocation is one delete in their console that takes effect immediately and needs nothing from us.

## Decision

**A customer grants us read access to their cloud by creating a trust relationship in their own
account against one identity anchor we operate. We hold no customer credential, of any kind, on any
cloud. Every cloud call runs on a short-lived token minted at use time and is revocable instantly
by the customer alone.**

### 1. One identity anchor — our own OIDC issuer

The hosted app is the token issuer. `app.vyomgrid.com` publishes a standard discovery document and
JWKS at unauthenticated, publicly reachable endpoints, and signs short-lived JWTs whose `sub`
identifies the org (`org:<org_id>`) and whose `aud` is a per-grant opaque audience (§5).

**Rejected: Auth0 as issuer.** We already run an Auth0 tenant ([ADR 0043](0043-auth0-is-the-identity-provider-for-the-hosted-deployment.md))
with a published JWKS, so this costs no crypto operations. Rejected because Auth0's machine-to-machine
`sub` is `<client_id>@clients` — per-org isolation would have to ride the audience alone or one Auth0
client per org, and **AWS role trust policies can condition only on `aud`, `sub` and `amr`**, not on
arbitrary claims. We need full control of `sub` and `aud` to make per-org isolation expressible on
every cloud. It would also put customer cloud reads and customer login on one vendor's availability.

**Rejected: Entra as issuer.** Nothing to operate, but it couples the credential-free path to
Microsoft for AWS-only and GCP-only customers, against
[ADR 0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md) and
[ADR 0036](0036-azure-gcp-and-aws-are-all-first-class-deployment-targets.md) — and since Auth0, not
Entra, is our IdP, it stands up a second identity plane anyway without the neutrality that would
justify it.

**The cost is named and accepted:** we operate signing-key generation, rotation and JWKS publishing,
and those two endpoints become availability-critical — AWS STS and GCP STS fetch the JWKS live at
each exchange, so an issuer outage means no cloud reads for any customer until it clears. They must
be public (no auth, no session) and cacheable, and key rotation must overlap (publish the new key
before signing with it, retire the old one after its tokens have expired).

### 2. AWS — `AssumeRoleWithWebIdentity`, and nothing else

The customer runs a CloudFormation template we generate, pre-filled with our issuer URL and their
grant's audience. It creates, **in their account**: an IAM OIDC identity provider trusting our
issuer, and an IAM role whose trust policy admits only that provider with `aud` and `sub` conditions
matching their grant, carrying an inline least-privilege read policy (§4). We call
`sts:AssumeRoleWithWebIdentity` and get credentials valid for at most one hour.

**Rejected: also shipping the classic cross-account role + external ID.** It would cover a customer
whose account policy forbids third-party IAM OIDC providers, and it is still credential-free from
their side. Rejected on `N11`: it requires us to own, fund and secure an AWS account purely as a
trust anchor — and we host on Azure — plus a second validator and a second template, before anyone
has asked. If a customer refuses OIDC, it is added then; the credential object it yields is
identical, so no adapter changes when it is.

### 3. GCP — Workload Identity Federation

The customer runs a `gcloud` (or Terraform) snippet creating a Workload Identity Pool and an OIDC
provider trusting our issuer with an attribute mapping from our `sub`, plus a read-only service
account our federated principal may impersonate, scoped to the roles in §4. Zero keys. Tokens are
short-lived by construction.

### 4. Azure — a multi-tenant Entra app the customer consents to

We publish one multi-tenant Entra application. The customer's Global Admin follows our admin-consent
URL, which creates a service principal for it **in their tenant**; they then assign it `Reader`
and/or `Log Analytics Reader` on the target scope (§5's feature checkboxes decide which). Revocation
is deleting the enterprise application — immediate, and entirely theirs.

Azure has no OIDC federation *into* a customer tenant, so this is the native shape. It does mean our
app authenticates with a credential of **its own** (not the customer's). That credential is an
**Entra federated identity credential on our app registration, trusting the same issuer §1 stands
up** — so there is no long-lived secret on any of the three clouds, one issuer covers all of them,
and there is nothing to rotate.

**This is the one part of this ADR that is not proven.** Multi-tenant workload identity federation
(our home-tenant app registration authenticating into a *consenting customer's* tenant) is
documented as supported but has not been verified here against a live Entra tenant, and a Mode A
session cannot verify it. The spec's Azure task therefore carries a live proof-of-concept as a hard
Evaluation Criterion, and **the named fallback is a certificate on our app registration** — not a
client secret. A client secret is explicitly ruled out: it expires and breaks every consenting
customer at once, and it undercuts the posture this ADR exists to establish.

**Rejected: Azure Lighthouse.** Genuinely stronger at MSP scale — all delegations in one blade,
granular RBAC, nothing per-customer on our side. Rejected for v1 because onboarding requires a
subscription-scope ARM deployment by an Owner (not merely a Global Admin) of a concept most
mid-market customers have never deployed, which is a real drag on **X1**, the first external org.
It stays the named upgrade path if an enterprise asks for it.

### 5. Scope is a grant with feature checkboxes, never a broad managed read-all

One grant per `(org, cloud)`. Its feature checkboxes expand the least-privilege policy the generated
template carries. Derived from the actual call sites in the built code — nothing speculative:

| Feature scope | Azure | AWS | GCP |
|---|---|---|---|
| **Infrastructure read** (R6/R7) | `Reader` on the resource group — `resources.list_by_resource_group` | `tag:GetResources` | `roles/cloudasset.viewer` — `list_assets` |
| **Observability read** (A6) | `Log Analytics Reader` on the workspace — `query_workspace` | `logs:FilterLogEvents`, `logs:DescribeLogGroups` | `roles/errorreporting.viewer`, `roles/logging.viewer` |
| **Pipeline read** (R8/R9) — **AWS only** | — | `codepipeline:ListPipelines`, `codepipeline:ListPipelineExecutions` | — |

`ReadOnlyAccess`, `ViewOnlyAccess` and `roles/viewer` are **rejected**: they grant data-plane reads
across every service in the account, which is not what any adapter calls and is exactly what a
security review objects to. The AWS-only pipeline row is a deliberate asymmetry, surfaced rather
than hidden — **Azure Pipelines and GitHub Actions are not on a cloud IAM plane at all**
(`pipeline_query_azure.py` uses an ADO PAT, `pipeline_query_github.py` a GitHub App token), so they
are outside any cloud grant and stay on the §6 path. A customer who wants only infrastructure drift
never grants CI visibility.

Each grant carries an **opaque audience / external ID minted server-side** at creation and stored on
the grant. It is never derived from `org_id` or anything else guessable — a predictable audience
reopens the confused-deputy problem the value exists to close.

### 6. The `SecretResolver` paste-a-key path is kept, explicitly

`SecretResolver` is **not** deprecated. It remains the path for everything outside customer cloud
IAM, all of it already built: the Supabase DSN (`observability/supabase_logs.py`), ADO / GitLab /
Bitbucket PATs ([ADR 0070](0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md) §2),
GitHub App credentials, Auth0's client secret ([ADR 0043](0043-auth0-is-the-identity-provider-for-the-hosted-deployment.md)),
and third-party SaaS observability members (§8). It is also the correct path for
`execution_mode=local`, where the runtime holds ambient credentials of the customer's own.

### 7. Where a cloud read executes — and how this narrows ADR 0057

**The grant is a per-org axis, independent of `repo_connections.execution_mode`.** `execution_mode`
(migration `0027`, [ADR 0070](0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md) §4)
decides *where customer source is cloned and indexed*. A cloud grant decides *whose cloud control
plane we may read*. They are orthogonal: **an org may run its code locally and still grant hosted
cloud-read**, and that combination must work.

[ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md) is **unchanged**. Its boundary
is customer *source code* on our compute; reading an ARM / STS / Cloud Asset control plane is not
that, and no repository content is involved.

[ADR 0057](0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md) **is
narrowed**, and stating it is the point of this section. That ADR says Track C's read-only cloud
credentials live "in the execution runtime … never in the hosted app." The clause's protective
intent is *do not take custody of a customer's cloud credentials*. Federation satisfies that intent
more strongly than the clause did — under this ADR there is **no credential to custody**, on either
side of the line. So a federated, feature-scoped, read-only grant **may** be exercised from the
hosted worker. Everything else in ADR 0057 stands untouched: cloud operations remains
**read-and-propose**, agents emit a change plan and the literal commands and never apply a cloud
mutation, and the org's own IAM plus the SRE/Ops gate remain the write controls. **R12 grants read
only.** A write-capable grant would need its own ADR and would have to re-argue ADR 0057 §*Propose,
don't execute* on its merits.

## Consequences

- **The hosted path becomes sellable into a secured enterprise.** Nothing to mint, nothing to store,
  nothing to rotate on the customer's side; instant revocation; every call short-lived and logged in
  their own audit trail as our identity.
- **A6's and Track C's adapters change shape.** They stop resolving credential *strings* and start
  accepting a resolved credential object ([ADR 0079](0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md)).
  The two GCP adapters (`gcp_resource_query.py`, `observability/gcp_errors.py`) take no credentials
  argument at all today — they construct `AssetServiceClient()` / `ErrorStatsServiceClient()` on
  ambient ADC — so both call sites must widen. Azure and AWS already accept one.
- **We now operate an OIDC issuer.** New signing keys to generate, rotate and publish; two new
  unauthenticated public routes; a new availability dependency for every customer's cloud reads.
  This is the largest new operational burden in the unit and it is accepted deliberately.
- **One unverified assumption ships into the spec** (§4, multi-tenant Entra FIC), with a named
  fallback and a hard Evaluation Criterion rather than an assumption left implicit.
- **The connect flow gains a validator**, not just a form: a grant is not usable until one live
  assume-and-read has succeeded against it.
- **`org_runtime_config`'s three secret-store binding columns stay** — §6 keeps needing them. R12
  adds a grant record beside them, it does not replace them.
- **This does not unblock X1.** X1 needs repository access, which unit X3 closed; a cloud grant
  matters only once an org wants Track C or hosted A6. R12 and X1 are parallel.

## Explicitly deferred — not rejected

- **Third-party SaaS observability** (Sentry, Datadog, PagerDuty, Opsgenie, New Relic, Supabase).
  Outside customer cloud IAM entirely; there is no role to assume. They stay on §6's
  token-in-secret-store path. Each may later get its own per-vendor OAuth-app unit.
- **Cloud marketplace listings** (AWS / Azure / GCP Marketplace). A GTM and procurement decision,
  orthogonal to the access mechanism. A separate future unit.
- **Write access to a customer's cloud.** ADR 0057 §*Propose, don't execute* is unchanged, and §7
  above re-affirms it. R12 grants read only.
- **Classic AWS cross-account role + external ID** (§2) and **Azure Lighthouse** (§4) — both rejected
  for v1 with the trigger for revisiting named in place.
