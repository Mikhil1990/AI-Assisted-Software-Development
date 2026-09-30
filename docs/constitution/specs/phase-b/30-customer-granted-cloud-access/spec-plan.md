# Spec Plan: Customer-granted cloud access

**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** R12 — customer-granted cloud access —
[roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)
**Stream:** `deployment`
**Depends on:** [phase-b/21](../21-infra-live-query-all-clouds/spec-plan.md) / unit R6
(`cloud_query.py` + the three `*_resource_query.py` adapters — the call sites this rewires) ·
[phase-3/06](../../phase-3/06-observability-connector-family/spec-plan.md) / unit A6
(`observability/*` — the other three call sites) ·
[phase-1/08](../../phase-1/08-multi-tenant-registry/spec-plan.md) / unit P7
(`org_runtime_config`, the org-scoped config store the grant record sits beside) ·
[phase-b/12](../12-retire-anonymous-local-path/spec-plan.md) / unit P1 (hosted auth — the admin
gate on every route here)
**Enables:** hosted-side Track C (R6–R10) and hosted-side A6 enrichment against a customer's cloud
without a customer-minted static credential. **Does not gate X1** — X1 needs repository access
(closed by X3), not a cloud grant.
**Governing ADRs:** [ADR 0078](../../../../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
(the trust model — **read in full before this spec**) ·
[ADR 0080](../../../../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md)
(**amends 0078 §1/§4** — the Azure leg federates through a managed identity in our tenant, not
through our own issuer; read it with 0078, it is not optional for `tasks/04`) ·
[ADR 0079](../../../../decisions/0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md)
(the credential seam) · [ADR 0057](../../../../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)
(narrowed by 0078 §7 — read-and-propose is **unchanged**) ·
[ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) ·
[ADR 0070](../../../../decisions/0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md)
(`execution_mode`, the axis this one is independent of) ·
[ADR 0068](../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
(never poll — binds this spec's validator)
**Status:** `built` · 2026-09-03 · unit R12 · stream `deployment` · tests 512 · decisions closed
2026-09-02, **amended 2026-09-03** ·
[ADR 0078](../../../../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
+ [ADR 0079](../../../../decisions/0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md)
+ [ADR 0080](../../../../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md),
VD1–VD9 + VD6a. **`tasks/01` built and deployed** — `agent_core/cloud_issuer.py`, migration `0031`
`org_cloud_grants` + five store functions on both backends, the two public `/.well-known/` routes and
four admin-gated grant routes; the issuer answers live on `app.vyomgrid.com`. **`tasks/02` built** —
`agent_core/cloud_credentials.py` (the frozen `_ADAPTERS` dispatch, `aws` only so far), the
`AssumeRoleWithWebIdentity` adapter, `GET …/cloud-grants/{cloud}/template` (least-privilege
CloudFormation), `POST …/cloud-grants/{cloud}/validate` (VD5 a–d, on demand only), and all three AWS
call sites rewired federated-first with a both-remediation failure message; pytest 390 → 420.
**The live cross-account exchange is VERIFIED** against real AWS account `733267416156` — template
deployed in that account, assertion minted on the App Service, `sts:AssumeRoleWithWebIdentity`
exchanged with no AWS key, one real `tag:GetResources` at `200`, and a negative control proving
least privilege (`logs:DescribeLogGroups` → `AccessDeniedException`). **Deployed** (`96e35c8`,
`0229a93` — the latter adds `--extra aws-mgmt` to the image, without which the hosted side cannot
exercise any AWS grant); the production `aws` grant validated live and is **`active`**. **`tasks/03` built** — the `gcp` `_ADAPTERS` entry and its Workload Identity Federation adapter
(`google.auth` `identity_pool.Credentials` driven from an in-memory `subject_token_supplier`, then
service-account impersonation), `render_gcp_grant_template` (a `gcloud` sequence **and** equivalent
Terraform, closed role list, no `roles/viewer`, no `principalSet://…/*`), `validate_gcp_grant`
(VD5 a–d), the GCP branches of both routes, and **both GCP call sites widened** — they constructed
their clients with no `credentials` argument at all, so the kwarg is now present only when a grant
resolved and absent otherwise, which is what keeps every ambient-ADC deployment working; pytest
420 → 464. **The live GCP exchange is VERIFIED** against real project `centered-song-507523-d3`
(number `542514671937`): pool + provider + service account created from the generated script,
assertion minted on the App Service, GCP STS exchange `200`, impersonation `200` with a one-hour
expiry, one real Cloud Asset read `200` returning actual assets, and a negative control proving
least privilege — Cloud Logging `403 PERMISSION_DENIED "Permission denied for all log views"`
against an **enabled** API. The first live run also found a real template defect, now fixed and
regression-tested: `iamcredentials.googleapis.com` was never enabled, because it belongs to the
exchange rather than to any feature scope, so a scope-derived API list could not imply it.
The hosted image gains `--extra gcp-mgmt --extra gcp-observability`, and until that ships
`POST …/cloud-grants/gcp/validate` cannot run hosted, so the production `gcp` grant is correctly
still **`pending`**: only a passing validate sets `active` (VD4). **`tasks/04` built** — the `azure`
`_ADAPTERS` entry (`ManagedIdentityCredential` → `ClientAssertionCredential`, ADR 0080, our OIDC
issuer deliberately not involved), migration `0032` adding the three Azure scope-binding columns
`0031` lacked, `render_azure_grant_template`, `validate_azure_grant`, the Azure branches of both
routes (both `501`s now gone) and both Azure call sites rewired federated-first — neither changing
shape, since `ClientAssertionCredential` and `ClientSecretCredential` are both
`azure.core.credentials.TokenCredential`; pytest 464 → 496. **The live CROSS-TENANT exchange is
VERIFIED** — the item ADR 0080 explicitly deferred. From the `vyomgrid-dashboard` App Service into a
real second Entra tenant (`2580a585-…`, on **Entra ID Free**): an app-only ARM token issued in that
tenant as its own service principal, a `Reader`-granted resource group read `200`, and an
**ungranted resource group that exists** read `403 AuthorizationFailed` — a control where only
authorization can explain the failure. Two claims inherited from `tasks/04` are **corrected**: the
Entra P1/P2 licence wall does not bind this flow, and the admin-consent URL cannot work for an
application that requests no API permissions (`AADSTS1003031`), so the artifact provisions with
`az ad sp create` instead (VD10, VD11). Field report:
[azure-cloud-connector-field-report.md](../../../../archive/help/azure-cloud-connector-field-report.md).
**Both hosted validators have now run in production**: the `azure` grant validated `active` against the real second tenant with all four checks passing (VD5(c)/(d) included — `Reader`'s `*/read` does cover `roleAssignments/read`), and the `gcp` grant validated `active`, closing the item `tasks/03` left open. That first hosted run also found and fixed a real defect (`6e1869b`): the Azure infra probe passed the `CloudCredential` wrapper where the inner `TokenCredential` was needed — invisible to the suite because every validator test injected `probe=`. **`tasks/05` built — the unit is closed.** The Settings *Connect cloud* panel (`ConnectCloudSection` + `CloudGrantCard` per cloud) reads its step from the grant row rather than from local UI state, so a customer who leaves mid-handshake returns to where they were and re-entry never re-mints an audience; `pipeline_read` renders on AWS and is **absent** on the other two; Azure collects its three references before rendering its artifact and offers no consent link (VD11) and no audience (VD6a); the validate report renders **three** states, because `checked: false` is the expected answer on a least-privilege grant; `write_capable_roles` is hoisted into its own banner above the check list (VD5(d)); a first failing validate is presented as provisional (~45–90s propagation); and the disconnect dialog names the customer-side revocation per cloud before it fires (VD7). One backend amendment to `tasks/01`: `GET …/cloud-grants` now requires org **membership**, not admin — ADR 0045 gates configuration *mutation*, and the panel's read/write split is unbuildable otherwise; every mutation stays admin-only. `map/01` F21, `map/03` R13a/R13b and `connectors.md` added; `map/02`/`04`/`05` verified rather than rewritten, which surfaced two stale admin-consent-URL claims (`map/02`, `07-deployment-view.md`) now corrected. pytest 500 → 512; `npm run build` exit 0. **Carried forward, not fixed** (out of scope for a UI task, and recorded in `connectors.md`): `observability_read` has never run live on Azure; Postgres is unexercised for migration `0032`; and the AWS field record's F5 (our own failure writes `invalid` onto the customer's grant), F7 (`aws_region` is read from a column that does not exist, so it always defaults to `us-east-1`) and F4 (fixed role/stack names collide for two orgs in one AWS account — **wants an ADR before an external customer connects**).

---

## Start here

- **What this delivers, in one sentence:** a customer grants us **read-only** access to their Azure,
  AWS or GCP account by creating a trust relationship in their own console against an identity
  anchor we operate — our own OIDC issuer for AWS and GCP, a managed identity in our Azure tenant
  for Azure ([ADR 0080](../../../../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md))
  — so the platform holds no customer cloud credential, every call runs on a token minted at use
  time, and the customer can revoke instantly and alone.
- **Read before writing anything:** [ADR 0078](../../../../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
  **in full** (§7 in particular — it narrows ADR 0057 and says exactly how far),
  [ADR 0080](../../../../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md)
  **in full** (it amends 0078 §1/§4 — two identity anchors, not one),
  [ADR 0079](../../../../decisions/0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md),
  `agent_core/git_credentials.py` **in full** (the frozen-dispatch module this one is modelled on),
  `agent_core/secrets.py` (what is *not* changing), the two dispatches being rewired
  (`agent_core/integrations/cloud_query.py`,
  `agent_core/integrations/observability/base.py`), this spec's **Review Notes**, and the last two
  entries of [direction-wedge.md](../../../../status/direction-wedge.md).
- **Test baseline:** record `uv run pytest` before the first edit. Expected **377 passed**
  (2026-09-01, after unit A6 / D6). If yours differs, say so before starting.
- **Which step you are on:** [deployment.md](../../../../status/deployment.md) is this stream's
  ledger; `docs/status/phase-b-implementation-log.md` is the diary this spec appends to.

### Task split — dependency order

| Task | Delivers | Gated by |
|---|---|---|
| [`tasks/01`](tasks/01-the-oidc-issuer-and-the-grant-record.md) | The OIDC issuer (discovery + JWKS + minting), the `org_cloud_grants` table (migration `0031`), admin-gated grant CRUD, opaque audience minting. **No cloud SDK.** | — |
| [`tasks/02`](tasks/02-the-aws-grant.md) | `cloud_credentials.py` (the dispatch is born here) + the AWS adapter, CFN template generation, connect-time validator, three AWS call sites rewired | `01` |
| [`tasks/03`](tasks/03-the-gcp-grant.md) | The GCP WIF adapter, `gcloud`/Terraform snippet generation, validator, two GCP call sites **widened** to accept credentials | `01`, `02` (the dispatch) |
| [`tasks/04`](tasks/04-the-azure-grant.md) | The multi-tenant Entra app, the UAMI + its one federated identity credential, admin-consent URL, validator, two Azure call sites rewired. **Same-tenant exchange verified live; cross-tenant deferred to X1** ([ADR 0080](../../../../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md)) | `01`, `02` (the dispatch) |
| [`tasks/05`](tasks/05-the-connect-cloud-panel-and-reconciliation.md) | The Settings *Connect cloud* panel, the family-wide read-only test extension, and every `map/` + docs row | `01`–`04` |

Each task is independently mergeable and the platform works with fewer clouds granted if the chain
stops after any of `02`/`03`/`04`. `05` may only run once at least one cloud is done.

### Out of scope — named so a task does not drift into them

- **Any write to a customer's cloud.** [ADR 0057](../../../../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)
  §*Propose, don't execute* is unchanged and ADR 0078 §7 re-affirms it. If a step seems to need a
  mutation, stop — that is a new ADR, not a judgement call.
- **Third-party SaaS observability** (Sentry, Datadog, PagerDuty, Opsgenie, New Relic, Supabase).
  No cloud IAM plane exists to federate against; they stay on `SecretResolver` (ADR 0078 §6).
- **Azure Pipelines and GitHub Actions.** ADO PAT and GitHub App token respectively — not cloud IAM,
  not part of any grant (ADR 0078 §5).
- **Deprecating or modifying `SecretResolver`.** VD3. Its signature and all four backends are
  untouched by this spec.
- **The classic AWS cross-account role + external ID**, and **Azure Lighthouse.** Both rejected for
  v1 in ADR 0078 §2/§4 with the revisit trigger named. Do not offer either as a fallback.
- **Cloud marketplace listings.** A separate future unit (ADR 0078 §*Deferred*).
- **Any background/scheduled re-validation sweep.** VD4 and [ADR 0068](../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md).
- **Auto-provisioning a grant from a GitHub App installation** or any other connect flow. An admin
  creates a grant deliberately.

---

## Problem

Verified against the code on 2026-09-02: for the platform to read a customer's cloud, the customer
must place a static credential (an Azure client secret, an AWS access-key pair, a GCP
service-account key) into their own secret store and hand us the binding reference on
`org_runtime_config`. `SecretResolver` resolves it; `cloud_query.py`, the three `*_resource_query.py`
adapters, `pipeline_query_aws.py` and the four `observability/*` adapters consume it. Azure's path
additionally assumes ambient credentials via `DefaultAzureCredential` in the Key Vault hop.

That is correct for `execution_mode=local`. It is not acceptable for the hosted path — and the
hosted path is now real, because ADR 0068's bounded enrichment query and A3's scheduled digest run
in the hosted worker on ADR 0059's topology. Under the current mechanism, a hosted customer hands us
a long-lived key. An enterprise in a secured cloud environment will not do that, and should not be
asked to.

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | OIDC issuer — discovery document, JWKS, short-lived token minting, key rotation | ⬜ Not built | `tasks/01`. ADR 0078 §1. Public + unauthenticated |
| 2 | `org_cloud_grants` table + migration `0031`, both backends | ⬜ Not built | `tasks/01`. VD1 |
| 3 | Admin-gated grant CRUD routes + opaque audience/external-ID minting | ⬜ Not built | `tasks/01`. VD2, VD6 |
| 4 | `agent_core/cloud_credentials.py` — frozen `cloud → adapter` dispatch | ⬜ Not built | `tasks/02`. [ADR 0079](../../../../decisions/0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md) |
| 5 | AWS: `AssumeRoleWithWebIdentity` adapter + CFN template + validator | ⬜ Not built | `tasks/02`. ADR 0078 §2 |
| 6 | GCP: WIF adapter + `gcloud`/Terraform snippet + validator | ⬜ Not built | `tasks/03`. ADR 0078 §3 |
| 7 | Azure: multi-tenant Entra app + admin consent + UAMI-as-FIC + validator | ⬜ Not built | `tasks/04`. ADR 0078 §4 **as amended by [ADR 0080](../../../../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md)** — same-tenant exchange is a hard criterion; cross-tenant is deferred |
| 8 | Seven call sites take a resolved credential; two GCP ones widen to accept any | ⬜ Not built | `tasks/02`–`04`, per cloud. ADR 0079 §2 |
| 9 | Settings *Connect cloud* panel | ✅ Built 2026-09-03 | `tasks/05` |
| 10 | `cloud_credentials.py` in the read-only grep test; `map/` + docs reconciled | ✅ Built 2026-09-03 | `tasks/05`. VD8 — verified, no change needed: `cloud_credentials.py` is a named per-file entry in both module lists and **no exception was added at all**, since `AssumeRoleWithWebIdentity` is not a `verb_`-shaped name. The pattern was never loosened |
| 11 | Any cloud write | — | **Explicitly out of scope** — ADR 0057, ADR 0078 §7 |

## Existing System Fit

| Concern | Existing module | What you reuse |
|---|---|---|
| Frozen-dispatch credential module | `agent_core/git_credentials.py` | The exact shape: module-level `_ADAPTERS` dict, thin per-provider functions, `None` = "fall back to ambient", lazy `agent_monitoring.db` import inside the resolve function (sanctioned by ADR 0070 §2) |
| Named-secret resolution (unchanged) | `agent_core/secrets.py::SecretResolver` | Kept as-is and used *underneath* the new module wherever a named secret is genuinely wanted (ADR 0078 §6) |
| Cloud dispatch (unchanged signature) | `agent_core/integrations/cloud_query.py::query_live_resources` | Signature untouched; the credential swap happens inside each adapter |
| Observability dispatch (unchanged signature) | `agent_core/integrations/observability/base.py::query_observability` | Same |
| Per-org config store | `agent_monitoring/db*.get_org_runtime_config` / `upsert_org_runtime_config` | Read alongside; **not** extended — VD1 explains why the grant is its own table |
| Admin gating | `agent_monitoring/api.py` org-role checks ([ADR 0045](../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)) | Every grant route is admin-only; grant creation is a config mutation |
| Migrations | `agent_monitoring/migrations/versions/` (head `0030_audit_reports_repo_connection`) | `0031` follows it; both backends mirrored, per [ADR 0019](../../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md) |
| Read-only enforcement | `tests/agent_core/test_cloud_query_readonly.py` | Extend the **file list**, not the pattern — the same rule A6 followed |
| Lazy SDK behind an extra | `azure_resource_query.py` and every A6 adapter | Same convention; importing `cloud_credentials.py` must pull in no cloud SDK |

---

## Functional Behavior (proposed)

```
ADMIN, ONCE, PER CLOUD
  Settings → Connect cloud → pick azure|aws|gcp, tick feature scopes
    → POST /api/orgs/{id}/cloud-grants          (admin only)
        → mints an opaque audience/external ID, stores a `pending` grant row
    → GET  .../cloud-grants/{gid}/template      → CFN | gcloud/TF | consent URL + role list
    → admin deploys it in THEIR OWN console; pastes back the role ARN / WIF provider name
                                                 (or clicks "I've consented" for Azure)
    → POST .../cloud-grants/{gid}/validate
        → one live exchange + one live read → assert present, read-only, audience-bound,
          not over-privileged  → grant becomes `active`  (else `invalid` + the reason)

EVERY RUN THAT READS THAT CLOUD
  adapter → resolve_cloud_credential(cloud, org_id, feature, conn)
      → grant row → mint a signed JWT (aud = the grant's audience, sub = org:<org_id>)
      → AWS: sts:AssumeRoleWithWebIdentity | GCP: STS exchange + SA impersonation
        | Azure: UAMI token -> client assertion -> app-only token for the consented
          service principal in the customer tenant (ADR 0080; None when off Azure compute)
      → CloudCredential (object + expiry)   … or None → existing SecretResolver path
  → the adapter's ONE existing read call, unchanged
```

Nothing in this diagram is a periodic loop. There is no background sweep, no drift cron, and no
scheduled re-validation — re-validation happens on first use within a run (VD4).

---

## Verified Decisions

Closed in the Mode A session of 2026-09-02. **A closed decision is not a fork** — never offer the
rejected branch in a task file or take it during implementation.

**VD1 — the grant lives in a new `org_cloud_grants` table (migration `0031`), not on
`org_runtime_config`.** One row per `(org_id, cloud)`. Columns: the binding reference for that cloud
(role ARN / WIF provider resource name + service-account email / Entra consent status), the minted
opaque audience and external ID, the feature scopes granted, and validation state
(`status`, `last_validated_at`, `last_error`). **References only, never a secret** — ADR 0015,
ADR 0070 §2, and the same rule `org_runtime_config`'s own migration states.
*Rejected: columns on `org_runtime_config`* — `upsert_org_runtime_config` is a documented
**full-replace** upsert, so any partial write from the Settings panel would silently clobber grant
fields; a grant also has a lifecycle (`pending → active | invalid → revoked`) that a static routing
row has no concept of; and it would force one cloud per org against ADR 0036. This is the same
separation P7 used when it chose a new table over columns on `orgs`.

**VD2 — the hosted API generates the onboarding artifacts.** `GET
/api/orgs/{id}/cloud-grants/{gid}/template` returns the CloudFormation template / `gcloud` +
Terraform snippet / admin-consent URL and role list, rendered from the grant's own audience and
scopes. The UX is a Settings panel and [ADR 0030](../../../../decisions/0030-hosted-web-app-is-the-product-plugin-is-a-support-surface.md)
makes the hosted app the product; rendering text is not execution, so
[ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) is not
in tension. *Rejected: an `agent-cli` subcommand* — it would require a runtime installed before a
cloud can be connected, which is exactly the friction D6 exists to remove for a non-technical admin.

**VD3 — `SecretResolver` is kept, unchanged.** ADR 0078 §6. Not deprecated, not widened, not
wrapped. Four built things depend on it and none of them are cloud IAM.

**VD4 — validation is at connect and on first use per run; never a background sweep.** A grant is
not `active` until one live exchange **and** one live read have succeeded against it. Thereafter it
is re-validated lazily on its first use within a run, and the result cached on the row for that run.
*Rejected: a scheduled drift cron* — a periodic sweep across every connected org is precisely the
poller [ADR 0068](../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
forbids, and it burns STS/ARM quota to learn nothing on almost every pass.

**VD5 — what the validator asserts,** in this order, each failure reported with the remediation and
not merely "invalid": (a) the exchange succeeds and returns a credential with an expiry ≤ 1 hour;
(b) one representative read for each granted feature scope succeeds; (c) the trust relationship is
bound to **this grant's** audience/external ID, not a wildcard; (d) the attached policy is not one
of the broad managed read-all roles (`ReadOnlyAccess`, `ViewOnlyAccess`, `roles/viewer`, Azure
`Reader` at subscription scope when only a resource group was asked for) — over-privilege is
reported as a **warning that still activates the grant**, never a silent pass and never a hard
block, since the customer's own IAM is the authority on what they choose to grant.

**VD6 — the audience and external ID are opaque, minted server-side, stored on the grant.** Never
derived from `org_id`, an org slug, or anything else guessable — a predictable external ID reopens
the confused-deputy problem the value exists to close. Minted once at grant creation and never
rotated in place; rotating means creating a new grant.

**VD6a — Azure carve-out: no per-grant claim exists on Azure, and none can be added.**
Amended 2026-09-03 by [ADR 0080](../../../../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md)
§3. VD6 above governs **AWS and GCP only**. An Entra managed-identity federated identity credential
has three fields and all three are fixed and org-independent: `issuer` is our own tenant's authority
URL, `subject` **must** be the case-sensitive GUID of the managed identity's Object (Principal) ID,
and `audiences` **must** be `api://AzureADTokenExchange`. Wildcards are rejected in every field.
There is therefore nothing in the Azure trust to scope per customer, and the per-grant opaque
audience cannot be used there.

**Azure isolation is instead the tenant boundary, admin consent, and the customer's own role
assignments** — `ClientAssertionCredential` built with *that grant's* `azure_tenant_id`, a service
principal that exists in their tenant only because their Global Admin consented, and the roles they
assigned at the scopes they chose. The audience column is **nullable and `NULL` for azure grants**,
so no reader can mistake a minted-but-inert value for an active control; the migration docstring
says so.

*Rejected: carrying `org:<org_id>` in the FIC subject* for symmetry with AWS and GCP. Not merely
inadvisable — **unbuildable**: Microsoft's documentation states a FIC with a mismatched subject is
"created successfully without error" and fails only at token exchange, so it would ship as a silent,
late-surfacing break. *Rejected: minting the audience uniformly and documenting it as unused on
Azure* — it leaves a security-shaped value that does nothing, which is the kind of thing a later
session reads as a control.

**VD7 — the grant is deleted when the org's cloud connection is removed**, following D7's
cascade-delete-on-disconnect precedent. Deleting our row does **not** revoke access in the
customer's account — only they can do that — so the delete path must tell the admin, in plain
language, the one action still theirs to take (delete the IAM role / WIF provider / enterprise
application).

**VD9 — the grant's own `DELETE` route *is* the org's cloud disconnect; there is no
separate cascade.** Closed 2026-09-03 during `tasks/01`. VD7 said "the grant is deleted
when the org's cloud connection is removed, following D7's cascade-delete-on-disconnect
precedent", and `tasks/01` step 8 said to wire it "the same way D7's `doc_mirror_files`
cascade does". D7's cascade lives in `delete_repo_connection` because `doc_mirror_files`
is **repo-scoped** (`repo_connection_id`). `org_cloud_grants` is **org-scoped**
(`(org_id, cloud)`), and an org may have several repo connections — so cascading off a
repo delete would destroy a multi-repo org's cloud grant as a side effect of disconnecting
one repository. Verified 2026-09-03: no org-scoped store in this codebase is cascaded that
way — nothing deletes `org_runtime_config` or `org_personas` on repo disconnect either.
`DELETE /api/orgs/{org_id}/cloud-grants/{cloud}` is therefore the disconnect, and its
response carries VD7's plain-language statement of what the admin must still delete in
their own console. *Rejected: cascading on every repo disconnect* (destroys a grant the
admin did not ask to remove) and *on the last repo disconnect* (couples two axes the spec
elsewhere insists are independent — Review Note 10).

**VD8 — `cloud_credentials.py` joins the read-only grep test file list.** The only mutation-shaped
API it may reference is `AssumeRoleWithWebIdentity` and its GCP/Azure equivalents, which mint a
token and read nothing. Extend the file list in
`tests/agent_core/test_cloud_query_readonly.py`, never loosen the pattern (K10-adjacent — the same
rule A6 followed).

**VD10 — an Azure grant stores its own subscription, resource group and Log Analytics workspace
(migration `0032`).** Closed 2026-09-03 during `tasks/04`. `0031` gave an azure grant
`azure_tenant_id` and `azure_consent_status`, which is enough to **mint** a token in the customer's
tenant but not enough to **read** anything with it: an ARM read needs a subscription and a resource
group, and a Log Analytics read needs a workspace. Without them `tasks/04`'s validator had no scope
to probe and the consent artifact had nothing to interpolate into `--scope`, so it could only ever
emit placeholders. The three columns are the Azure analogue of `aws_role_arn` —
**references the admin pastes back**, all nullable until they do. A subscription GUID is not a
secret and authorizes nothing without the consent and role assignments that live in the customer's
own tenant, so `0031`'s no-credential rule is intact. They sit on `org_cloud_grants` rather than
`org_runtime_config` for VD1's reasons exactly, plus one more: `TenantEnvironment.azure` already
carries **our** deployment's subscription, which belongs to a different party and must not be
conflated with the customer's. *Rejected: discovering the scope live from ARM* — an RG-scoped
`Reader` is refused on a subscription-scope list, so discovery would usually fail and the artifact
could still only emit placeholders. *Rejected: placeholders plus a permanently `checked: false`
read probe* — that makes VD5(b), the one hard assertion the validator has on Azure, unenforceable.

**VD11 — the Azure consent artifact provisions the service principal with `az ad sp create`, not
the admin-consent URL.** Closed 2026-09-03 during `tasks/04`, **against `tasks/04` Step 3's literal
wording**, on live evidence. `https://login.microsoftonline.com/{tenant}/adminconsent` returns
**`AADSTS1003031: Misconfigured required resource access`** for this application and never renders a
consent screen. The cause is structural, not a value we can correct: `/adminconsent` exists to
consent to **API permissions**, and this application deliberately requests **none** — it needs no
Microsoft Graph access at all, only a service principal object that the customer's own Azure RBAC
assignments can name. `az ad sp create --id <app>` produces the identical enterprise application,
was proven working in a real second tenant, and asks for nothing extra; the artifact already
required `az` for the role assignments, so it is now one self-contained script. **ADR 0080 §3's
three isolation controls are unaffected** — provisioning still requires that tenant's Global Admin,
and deleting the enterprise application still revokes access instantly and unilaterally.
*Rejected: declaring a Microsoft Graph `User.Read` purely so the browser flow renders* — it requests
a directory permission we never exercise, which the customer would see in their own consent prompt,
and that is the over-privilege ADR 0078 §5 exists to prevent, accepted for cosmetics. The consent
URL is still returned in the template payload and is documented **as a dead end**, guarded by
`test_azure_template_provisions_the_service_principal_without_any_api_permission` so a later session
does not "fix" the artifact back into it.

**Two claims in `tasks/04` and ADR 0080 are corrected by the live run and must not be re-cited.**
(1) **The Entra P1/P2 licence wall does not bind this flow** — the second tenant was a personal-email
Default Directory on **Entra ID Free** and every step worked; the citation was an untested
assumption. (2) **The cross-tenant exchange is no longer deferred** — it was exercised live with a
negative control (ADR 0080's dated append; the
[field report](../../../../archive/help/azure-cloud-connector-field-report.md)).

---

## Review Notes

**Read these before implementing, not at review time.** Each is a regression that passes a naive
reading of the success criteria.

1. **"It works" is not "it is credential-free."** A task can make every test pass by resolving an
   Azure client secret from the store and calling it a grant. The property under test is that
   **no customer credential exists anywhere** — check what the adapter was handed, not that the read
   returned rows.
2. **The JWKS and discovery endpoints must be unauthenticated and public.** AWS STS and GCP STS
   fetch them anonymously from outside. A reviewer should confirm they are not behind the session
   cookie or the PAT check that guards every other route in `api.py` — if they are, the grant works
   in tests and fails in production with an opaque STS error.
3. **Key rotation must overlap.** Publish the new key in the JWKS *before* signing with it, and
   retire the old one only after every token signed with it has expired. Rotating in one step breaks
   every connected customer at once and the failure surfaces at their STS, not in our logs.
4. **`None` from `resolve_cloud_credential` is a supported outcome, not an error.** It is the
   `execution_mode=local` and self-hosted path. A task that raises instead of falling back to
   `SecretResolver` silently breaks every existing local user, and no current test covers it because
   no current test has a grant.
5. **The fallback error message must name both remediations.** "Credentials not resolved — connect a
   cloud grant, **or** configure the secret store." Reusing the existing single-remediation message
   sends an admin to the wrong screen.
6. **Least privilege is the deliverable, not a nicety.** If a template ends up carrying
   `ReadOnlyAccess` / `roles/viewer` "to get it working", the unit has failed its purpose even
   though every test passes. VD5(d) exists to catch this; do not weaken it to make a template pass.
7. **The AWS-only pipeline scope is deliberate** (ADR 0078 §5). Do not "fix" the asymmetry by
   inventing an Azure or GCP pipeline scope — Azure Pipelines is ADO + PAT and GitHub Actions is an
   App token; neither is on a cloud IAM plane.
8. **Do not let the validator become a poller.** VD4. A "re-check daily" convenience is the exact
   thing ADR 0068 rules out, and it will look reasonable in a diff.
9. **Read-and-propose is untouched.** ADR 0078 §7 narrows only ADR 0057's *credential location*
   clause. If a step reaches for a cloud mutation — even a harmless-looking one, even to "verify" —
   stop; that is a new ADR.
10. **The grant is not `execution_mode`.** An org may be `local` for code and still hold a hosted
    cloud grant. A task that keys grant resolution off `repo_connections.execution_mode` has
    conflated the two axes and will break that (supported, expected) combination.
