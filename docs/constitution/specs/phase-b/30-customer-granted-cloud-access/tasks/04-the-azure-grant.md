# R12 · tasks/04 — The Azure grant (multi-tenant app + admin consent)

## ⚠️ Before you start

- `tasks/01` and `tasks/02` must be done. This task adds one `_ADAPTERS["azure"]` entry and one
  function to `agent_core/cloud_credentials.py`; it does not restructure the dispatch.
- Read [ADR 0078](../../../../../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
  §4 **and [ADR 0080](../../../../../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md)
  in full.** ADR 0080 **amends** 0078 §1 and §4 and is the governing text for this task: the Azure
  leg federates through a **user-assigned managed identity in our own tenant**, not through the
  OIDC issuer `tasks/01` stands up. 0078 §4's "one part of this ADR that is not proven" paragraph is
  retired by it — do not implement against it.
- Read the spec plan's **Verified Decisions** in full, **VD6a especially** (the Azure carve-out:
  there is no per-grant claim on Azure and none can be added), and the **Review Notes** in full.
  Notes **4** (`None` is supported), **6** (least privilege) and **9** (read-and-propose is
  untouched) all bind here.
- **A second Entra tenant is not a build dependency.** Every step below is buildable and
  unit-testable against our single tenant
  (`749804a2-0e3b-4948-9a96-f692566fc8cb`). Only the *cross-tenant* exchange needs a second tenant,
  and a real customer's tenant serves that purpose — the gate is **verify before X1**, not verify
  before building. Do not stop this task for want of a second tenant; record the cross-tenant leg as
  unverified and continue.
- **A managed-identity token cannot be obtained off Azure compute.** Live evidence for Step 1 must be
  gathered *on* the `vyomgrid-dashboard` App Service (ADR 0080 §4). An exchange "verified" from a
  developer machine has not tested what it appears to test.
- Read both Azure call sites: `agent_core/integrations/azure_resource_query.py` and
  `agent_core/integrations/observability/azure_monitor.py`. Both already build a
  `ClientSecretCredential` and pass it to a client, and `ClientAssertionCredential` is likewise an
  `azure.core.credentials.TokenCredential` — so both swap what they are handed rather than changing
  shape (unlike GCP in `tasks/03`).
- Note that `agent_core/secrets.py::_resolve_azure` uses `DefaultAzureCredential` for the **Key
  Vault** hop. That is a different concern — the customer's secret store — and this task does not
  touch it.
- Record the `uv run pytest` baseline before the first edit.
- K7: the tests named in Evaluation Criteria only.

## Steps

1. **Stand up the managed-identity trust and prove the same-tenant exchange live.** This is the
   first step because everything below consumes it, but it is **no longer a gate on the rest of the
   unit** — the mechanism is GA and documented (ADR 0080 §*Context*), so what is being established
   here is that *our* wiring is right, not whether the feature exists.
   - Create a **user-assigned managed identity** in `rg-vyomgrid-prod` (name it identifiably, e.g.
     `id-vyomgrid-cloudgrant`) and attach it to the `vyomgrid-dashboard` App Service.
   - Register the **multi-tenant** Entra application (`signInAudience = AzureADMultipleOrgs`).
   - Add **one** federated identity credential on that app registration, per ADR 0080 §2:
     `issuer = https://login.microsoftonline.com/749804a2-0e3b-4948-9a96-f692566fc8cb/v2.0`,
     `subject = <the UAMI's Object (Principal) ID GUID>`,
     `audiences = ["api://AzureADTokenExchange"]`. **Exactly these values** — a mismatched subject
     creates successfully and fails only at exchange time (VD6a).
   - **Prove it on the App Service**: acquire a managed-identity token for
     `api://AzureADTokenExchange/.default`, present it through `ClientAssertionCredential`, and
     obtain an app-only ARM token **in our own tenant**. Capture the evidence (token claims with the
     signature redacted, or the exact error).
   - Record the result in the implementation log with the evidence. **The cross-tenant leg is
     deferred** (ADR 0080 §*Deferred*) — record it as unverified, do not simulate it and call it
     proven.
2. **The Azure adapter** in `cloud_credentials.py`: read the org's `azure` grant; return `None` if
   absent or not `active` (Review Note 4 — the existing `ClientSecretCredential` path stays alive for
   every current user). Return `None` **also when no managed identity is available** — the
   off-Azure-compute case (ADR 0080 §4): log the reason and fall through, never raise. An org may
   hold an `active` azure grant on a `local` runtime and that combination must work. Otherwise build
   `ClientAssertionCredential(grant.azure_tenant_id, <our app client id>, <MI assertion callable>)`
   and wrap it in a `CloudCredential` exposing an `azure.core.credentials.TokenCredential` — which is
   what both call sites already accept.
3. **Consent artifact generation.** Add the Azure branch of `GET
   /api/orgs/{id}/cloud-grants/{cloud}/template`, returning: the **admin-consent URL** for our
   multi-tenant app parameterized for that customer's tenant; and the exact role assignments the
   admin must then make — `Reader` **scoped to the resource group** for `infra_read`, `Log Analytics
   Reader` **scoped to the workspace** for `observability_read`. Emit them as both portal
   instructions and an `az role assignment create` command line. **Never `Reader` at subscription
   scope** when only a resource group is in play (Review Note 6, VD5(d)). No `pipeline_read` — ADR
   0078 §5, Azure Pipelines is ADO + PAT and is not on this plane (Review Note 7). The grant's opaque
   audience appears nowhere in the Azure artifact — it is `NULL` for azure grants (VD6a).
4. **The Azure branch of the validator** (`POST …/validate`), per VD5: the service principal exists
   in the customer tenant and a token can be obtained for it; one representative read per granted
   scope succeeds (`resources.list_by_resource_group` / `query_workspace`); the role assignment is
   scoped to the resource group or workspace the grant names; and the principal does not hold
   `Reader` at subscription scope or any `Contributor`/`Owner` role — over-privilege is a **warning
   that still activates** (VD5), except that any **write-capable** role (`Contributor`, `Owner`,
   `User Access Administrator`) is reported prominently, since read-and-propose depends on it not
   being there (Review Note 9). **No scheduled re-validation** (VD4).
5. **`PATCH …/cloud-grants/azure`** records `azure_tenant_id` and flips `azure_consent_status` when
   the admin confirms consent. Consent status is a **claim by the admin**; only Step 4's validator
   turns the grant `active`.
6. **Rewire both Azure call sites**: try `resolve_cloud_credential("azure", …)` first and pass the
   resulting `TokenCredential`; on `None`, take the existing
   `ClientSecretCredential(azure-tenant-id, azure-client-id, azure-client-secret)` path completely
   unchanged.
7. **Update both failure messages** (Review Note 5) to name the cloud-grant remediation alongside the
   existing `AGENT_AZURE_*` / Key Vault one.
8. **Record the new deployment dependency.** The UAMI attached to `vyomgrid-dashboard` is now
   required for the Azure leg to work at all (ADR 0080 §4). Add it, with the two new env bindings
   (UAMI client id, our multi-tenant app client id — both references, neither a secret), to
   [deployment.md](../../../../../status/deployment.md) and
   [07 — Deployment view](../../../../../architecture/07-deployment-view.md).

## Evaluation Criteria

- [ ] **Step 1's same-tenant exchange is settled with live evidence gathered on Azure compute**, not
      asserted: the captured token response (signature redacted) or the exact error. The FIC's three
      field values are recorded verbatim in the implementation log. **This criterion cannot be met by
      a stub, nor by a run from a developer machine** — a managed-identity token is unobtainable off
      Azure.
- [ ] **The cross-tenant exchange is recorded as explicitly unverified**, with the reason (no second
      tenant; Entra P1/P2 licence gate) and the trigger for verifying it (the first real customer
      tenant, or X1). Reporting it as met is a failure of this task, not a shortcut.
- [ ] `resolve_cloud_credential("azure", org_with_no_grant, …)` returns `None`, and both Azure call
      sites then build a `ClientSecretCredential` exactly as today.
- [ ] `resolve_cloud_credential("azure", org_with_active_grant, …)` returns `None` — **not** an
      exception — when no managed identity is available (the off-Azure-compute path), and the call
      sites fall back unchanged.
- [ ] With an `active` grant and a managed identity present, both call sites are handed the resolved
      `TokenCredential` and neither constructs a `ClientSecretCredential`.
- [ ] The generated consent artifact names **`Reader` scoped to the resource group** (not the
      subscription) and `Log Analytics Reader` scoped to the workspace — assert on the emitted
      `--scope` argument, which must contain `/resourceGroups/`.
- [ ] An artifact generated for `feature_scopes=["infra_read"]` contains no `Log Analytics Reader`
      assignment.
- [ ] `POST …/cloud-grants` with `cloud="azure"` and `pipeline_read` returns `400`.
- [ ] An azure grant row stores `NULL` for the opaque audience column (VD6a), and the Azure template
      output contains no minted audience value.
- [ ] `POST …/validate` for Azure: failing read → `invalid` naming the scope; passing → `active`;
      a principal holding `Contributor` → `active` with a **prominent** write-capable-role warning.
- [ ] Confirming consent via `PATCH` alone does **not** set `status == "active"` — only a passing
      validate does.
- [ ] No customer client secret is stored anywhere: `grep` the `org_cloud_grants` write path for any
      column holding a resolved credential, and confirm the migration docstring's no-credential rule
      still holds.
- [ ] `deployment.md` and `07-deployment-view.md` both record the UAMI as a hard dependency of the
      Azure leg.
- [ ] `uv run pytest` — report the count before and after. No pre-existing Azure test regresses.

## Out of scope for this task

Azure Lighthouse — **rejected** for v1 in ADR 0078 §4, not deferred within this spec; do not offer it
as a fallback. **Our own OIDC issuer as the Azure FIC** — rejected as unattested in ADR 0080 §5; the
issuer serves AWS and GCP only. The **certificate fallback** is not built in this task: ADR 0080 §5
narrows its trigger to "we stop running on Azure compute", which is not true today, so building it
now would be speculative. A **client secret** is ruled out. Azure Pipelines / ADO anything. The
Settings panel (`tasks/05`). Any change to `SecretResolver._resolve_azure`.
