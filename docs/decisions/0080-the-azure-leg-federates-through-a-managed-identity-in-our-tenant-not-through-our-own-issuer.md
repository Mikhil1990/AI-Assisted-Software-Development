# 0080. The Azure leg federates through a managed identity in our tenant, not through our own issuer

**Status:** Accepted (built and verified live 2026-09-03, `tasks/04` — including the cross-tenant exchange)
**Date:** 2026-09-03
**Unit:** R12 — customer-granted cloud access · spec
[phase-b/30](../constitution/specs/phase-b/30-customer-granted-cloud-access/spec-plan.md) ·
stream `deployment`
**Amends:** [ADR 0078](0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
§1 (*one* identity anchor becomes two) and §4 (the Azure mechanism, and the unverified-assumption
paragraph). **Does not change** ADR 0078 §2 (AWS), §3 (GCP), §5 (feature-scoped least privilege),
§6 (`SecretResolver` kept) or §7 (read-and-propose, ADR 0057/0015 boundaries).
**Companion:** [ADR 0079](0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md)
(the code seam — unchanged by this ADR).

## Context

[ADR 0078](0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
§4 decided that our multi-tenant Entra application would authenticate using an **Entra federated
identity credential trusting the OIDC issuer §1 stands up** — the same issuer AWS and GCP federate
against. It named this as *"the one part of this ADR that is not proven"*, and put a live
proof-of-concept in `tasks/04` as a hard Evaluation Criterion with a certificate as the fallback.

Research after that session found the assumption was not merely unproven — it was aimed at the wrong
mechanism.

**What Microsoft actually documents** ([Configure an application to trust a managed identity](https://learn.microsoft.com/en-us/entra/workload-id/workload-identity-federation-config-app-trust-managed-identity),
GA announced [2025-05-08](https://devblogs.microsoft.com/identity/access-cloud-resources-across-tenants-without-secrets-ga/),
after a Public Preview on 2024-12-18) is a federated identity credential whose federated workload is
a **user-assigned managed identity**, with Entra's own issuer:

- `issuer` = `https://login.microsoftonline.com/{tenantId}/v2.0` — *"Both the Microsoft Entra app and
  managed identity must belong to the same tenant."*
- `subject` = *"the case-sensitive GUID of the managed identity's **Object (Principal) ID**"*.
- `audiences` = exactly one of three fixed values; for the global cloud, `api://AzureADTokenExchange`.
- *"Accessing resources in another tenant is supported"*, provided *"your app registration must be a
  multitenant application and provisioned into the other tenant."*
- *"Wildcard characters aren't supported in any federated identity credential property value."*
- A maximum of 20 federated identity credentials per application.

Our own external issuer driving a cross-tenant Entra exchange is documented **neither as working nor
as failing**. Microsoft documents one shape here and says nothing about the other. Building the
Azure leg on an undocumented variant of a documented mechanism is a worse position than building on
a documented limitation: an unsupported thing fails predictably and early, an unattested thing fails
in an enterprise customer's tenant during onboarding, and we would have no standing to ask anyone to
fix it. **Unattested is worse than unsupported.**

## Decision

**The Azure leg federates through a user-assigned managed identity in our own Azure tenant, used as
the federated identity credential on our multi-tenant Entra app registration. AWS and GCP continue
to federate against our own OIDC issuer, unchanged.**

### 1. There are two identity anchors, not one

ADR 0078 §1's heading — *One identity anchor — our own OIDC issuer* — is corrected. The platform
operates **two**:

| Anchor | Serves | Trust the customer creates |
|---|---|---|
| Our OIDC issuer at `app.vyomgrid.com` (ADR 0078 §1, unchanged) | **AWS**, **GCP** | An IAM OIDC identity provider / a Workload Identity Pool provider, in their account |
| A **user-assigned managed identity** in `rg-vyomgrid-prod`, attached to the `vyomgrid-dashboard` App Service | **Azure** | Admin consent to our multi-tenant app + role assignments, in their tenant |

Everything else about the issuer stands: it is still public, unauthenticated, availability-critical
for AWS and GCP, and its signing keys still rotate with overlap. It simply has no part in the Azure
exchange.

### 2. The Azure mechanism, concretely

One federated identity credential, created once, on our multi-tenant app registration:

```json
{
  "name": "vyomgrid-cloudgrant-uami",
  "issuer": "https://login.microsoftonline.com/749804a2-0e3b-4948-9a96-f692566fc8cb/v2.0",
  "subject": "<Object (Principal) ID of the user-assigned managed identity>",
  "audiences": ["api://AzureADTokenExchange"]
}
```

At use time the hosted runtime acquires a managed-identity token for
`api://AzureADTokenExchange/.default`, presents it as a **client assertion**, and receives an
app-only token **in the customer's tenant**:

```python
mi = ManagedIdentityCredential(client_id=AGENT_AZURE_GRANT_UAMI_CLIENT_ID)
cred = ClientAssertionCredential(
    customer_tenant_id,                      # from the grant row
    AGENT_AZURE_GRANT_APP_CLIENT_ID,
    lambda: mi.get_token("api://AzureADTokenExchange/.default").token,
)
```

`ClientAssertionCredential` is an `azure.core.credentials.TokenCredential`, which is exactly what
both Azure call sites (`integrations/azure_resource_query.py`,
`integrations/observability/azure_monitor.py`) already accept — so neither changes shape.

**This trust is created once and never again.** It is org-independent, so it does not grow with the
customer count and the 20-FIC cap is never approached.

### 3. Per-org isolation on Azure is the tenant boundary, consent, and role assignments — not a claim

This is the substantive correction, and it must not be re-derived by an implementation session.
**A managed-identity FIC carries no per-org claim, and none can be added.** All three of its fields
are fixed and org-independent: the issuer is our tenant's authority, the subject *must* be the
managed identity's Principal ID GUID, and the audience *must* be `api://AzureADTokenExchange`.
Wildcards are rejected. There is nothing in a FIC to scope per customer.

Azure isolation therefore rests entirely on three controls, none of which is a value we mint:

1. **The tenant boundary.** `ClientAssertionCredential` is constructed with *that grant's*
   `azure_tenant_id`; the resulting token is valid only in that customer's tenant.
2. **Admin consent.** The token exists only because that customer's Global Admin consented,
   provisioning our service principal in their tenant. Deleting the enterprise application revokes
   it instantly, and only they can do it.
3. **Their role assignments,** at the scopes they chose (ADR 0078 §5's feature checkboxes).

An earlier draft of this amendment proposed carrying `org:<org_id>` in the FIC's `subject`, mirroring
the AWS and GCP legs. **That is rejected as unbuildable, not merely inadvisable:** per the Learn
page, a FIC with a mismatched subject is *"created successfully without error"* and fails only at
token exchange, so it would have shipped as a silent, late-surfacing break.

### 4. What this costs, named and accepted

- **The Azure leg now depends on us running on Azure compute.** A managed-identity token is
  obtainable only from an Azure resource with the identity attached. The UAMI attached to the
  `vyomgrid-dashboard` App Service becomes a **hard deployment dependency**, recorded in
  [deployment.md](../status/deployment.md) and
  [07 — Deployment view](../architecture/07-deployment-view.md). If we ever host elsewhere, the
  Azure leg breaks and §5's fallback applies. AWS and GCP carry no such dependency.
- **The Azure federated path is unavailable off Azure compute** — a laptop, CI, or a self-hosted
  runtime cannot mint the assertion. This is a *supported* state, not an error: the azure adapter
  returns **`None`** with a logged reason and falls through to the existing
  `ClientSecretCredential` / `SecretResolver` path, exactly as
  [phase-b/30](../constitution/specs/phase-b/30-customer-granted-cloud-access/spec-plan.md) Review
  Note 4 requires. An org may hold an `active` azure grant and still resolve `None` on a local
  runtime; that combination must work. The connect-time validator runs in the hosted API, on Azure,
  so it is unaffected.
- **Live verification must be performed on Azure compute**, not from a developer machine. Any
  session claiming the exchange works from a laptop has not tested what it thinks it tested.

### 5. Rejections and fallbacks

- **Rejected: our own OIDC issuer as the Azure FIC — because it is unattested.** Recorded as
  rejected on *evidence-availability* grounds, not because it was tried and failed. If Microsoft
  later documents external-issuer cross-tenant federation, this is the trigger to revisit; the
  credential object it would yield is identical, so no adapter changes if it returns.
- **The certificate remains the named fallback**, but its trigger narrows: it applies if we stop
  running on Azure compute, not if multi-tenant FIC turns out not to work. Resolved through
  `SecretResolver`, with its expiry tracked and a rotation note in `deployment.md`.
- **A client secret stays ruled out** (ADR 0078 §4, unchanged) — it expires and breaks every
  consenting customer at once.
- **Azure Lighthouse stays rejected** for v1 (ADR 0078 §4), with its trigger unchanged.
- **No customer-visible change.** The customer still performs admin consent plus scoped role
  assignments; the mechanism that changed is entirely on our side. X1's onboarding friction is
  unaffected.

## Consequences

- **The one unverified assumption ADR 0078 shipped is retired** and replaced by a GA, documented
  mechanism. `tasks/04` Step 1 stops being a build gate: every step can be built and unit-tested
  against a single tenant, and only the *cross-tenant* exchange needs a second tenant — for which a
  real customer's tenant serves. The gate becomes **verify before X1**, not verify before building.
  The Entra P1/P2 licence wall that blocks a second tenant in our subscription is therefore no
  longer on this unit's critical path.
- **VD6 gains an Azure carve-out.** The per-grant opaque audience cannot be used on Azure, and
  neither can a per-org subject. Azure grants store **`NULL`** for the audience rather than a minted
  value, so nothing downstream can mistake an inert value for an active control. AWS and GCP are
  unaffected and keep VD6 as written.
- **Two new environment bindings**, both references and neither a secret: the UAMI client id and our
  multi-tenant app's client id (`map/05`).
- **ADR 0078's title keeps the phrase "one issuer".** ADRs are append-only; this ADR is the record
  that it is now one issuer plus one managed-identity anchor.

## Explicitly deferred — not rejected

- **The cross-tenant exchange itself, as a verified fact.** Documented GA and relied upon, but not
  yet exercised here against a consenting second tenant. Deferred to the first real customer tenant
  or to X1, whichever comes first, and to be recorded as unverified until then.

**Update — 2026-09-03 (append only; the decision above is unchanged).** This deferral is
**retired**. A second Entra tenant (`2580a585-…`, a personal-email Default Directory on **Entra ID
Free**) became available during `tasks/04`, and the cross-tenant exchange was exercised live from the
`vyomgrid-dashboard` App Service: an app-only ARM token was issued in that tenant
(`tid`/`oid` matching its own service principal), a `Reader`-granted resource group read `200`, and
an ungranted resource group **that exists** read `403 AuthorizationFailed`. Evidence and the negative
control's design are in [the Azure field report](../help/azure-cloud-connector-field-report.md).

Two claims made above are corrected by that run, and should not be re-cited:

- **The "Entra P1/P2 licence wall" does not bind this flow.** Neither provisioning a multi-tenant
  application into a tenant nor assigning it an RBAC role needs a paid Entra tier. The claim was an
  untested assumption inherited from an earlier session.
- **§2's browser admin-consent step does not work for this application.** `/adminconsent` consents to
  *API permissions*, and this application deliberately requests none, so it returns
  `AADSTS1003031` and never renders. Provisioning is `az ad sp create` instead — the same enterprise
  application object, the same unilateral revocation, and **no Graph permission requested that we do
  not use**. §3's three isolation controls are unaffected.
