# Azure cloud connector — field report, 2026-09-03

> **Superseded as a to-do list, 2026-09-03.** `tasks/05` is built and unit R12 is closed, so the
> UI recommendations below are a *record of what was asked for*, not an outstanding worklist —
> some shipped, some were deliberately not built, and some turned out to be backend gaps. For
> what the panel does today, what the API actually returns, and what to improve next, read
> **[connector-experience-playbook.md](../../roadmap/connector-experience-playbook.md)** first. The evidence
> below is still the source of truth for *why* each recommendation exists.


Unit **R12**, spec [phase-b/30](../constitution/specs/phase-b/30-customer-granted-cloud-access/spec-plan.md)
`tasks/04`, stream `deployment`. Companion to the
[AWS field record](aws-cloud-connect-field-record.md) and the
[GCP field report](gcp-cloud-connector-field-report.md).

**This is a record of what happened, not a how-to.** The customer-facing instructions live in
[onboarding.md](onboarding.md); the decisions live in
[ADR 0078](../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
and [ADR 0080](../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md).

**Headline: the cross-tenant exchange is no longer deferred.** ADR 0080 recorded it as documented-GA
but unexercised, and `tasks/04` was written to record it as unverified. A second Entra tenant became
available on the day of the build, so it was exercised against a real third-party tenant instead —
with a negative control. The deferred item in ADR 0080 §*Explicitly deferred* is **retired**.

---

## 1. The system under test

Two genuinely separate Entra tenants, not two subscriptions in one directory:

| | Tenant | Subscription | Role |
|---|---|---|---|
| **A — us** | `749804a2-0e3b-4948-9a96-f692566fc8cb` | `bad15a45-…` | the platform. `vyomgrid-dashboard` App Service, the UAMI, the app registration |
| **B — the customer** | `2580a585-e22a-4953-b14c-e511355cf5b3` | `551034a0-8071-4990-9ef2-c0885bd558cb` | a personal-email Azure account's **Default Directory**, on **Entra ID Free** |

That B is on Entra ID Free matters: `tasks/04` and ADR 0080 both cited an "Entra P1/P2 licence wall"
as a reason the cross-tenant leg was deferred. **It does not bind.** Neither provisioning a
multi-tenant application into a tenant nor assigning it an RBAC role requires a paid Entra tier.
The citation was inherited from an earlier session's assumption and was never tested; it is wrong.

What was stood up in tenant A, once, and never per-customer:

| Object | Value |
|---|---|
| User-assigned managed identity `id-vyomgrid-cloudgrant` | clientId `52e3bb4c-0d6d-493f-ac26-56bae14c36b6`, **principalId `431c0f7b-f9ed-49ff-9000-4cfd306c3c9b`** |
| Multi-tenant app registration `vyomgrid-cloudgrant` | appId `fb568b68-7434-4f94-bf5a-dc85dd00b37b`, `signInAudience = AzureADMultipleOrgs` |
| Federated identity credential `vyomgrid-cloudgrant-uami` | issuer `https://login.microsoftonline.com/749804a2-…/v2.0` · subject `431c0f7b-…` · audiences `["api://AzureADTokenExchange"]` |

The `subject` is the **UAMI's** principal id. The App Service also has a *system-assigned* identity
(`a3d82643-…`) which is what holds the Key Vault grant; using that GUID here would have created the
FIC successfully and failed only at exchange time. Attaching the UAMI preserved the system-assigned
identity — `az webapp identity assign --identities` returned `"type": "SystemAssigned, UserAssigned"`,
so nothing about Key Vault access changed.

---

## 2. Chronology — what actually happened, in order

### 2.1 Same-tenant exchange (App Service SSH, tenant A) — PASSED first time

Run **on the App Service**, not a developer machine: a managed-identity token is unobtainable off
Azure compute, so a local run would have tested nothing (ADR 0080 §4). The container shell does not
inherit App Service application settings — only PID 1 has them — so `/proc/1/environ` was read first,
and `az` is not on the container's PATH, so `/app/.venv/bin/python` with **stdlib `urllib` only** was
used. Notably this needed **no deploy**: the identity endpoint is plain HTTP, so the check ran
against the image already in production, which had no Azure SDK in it.

```
STEP1 OK managed-identity assertion acquired, len=1984
STEP2 OK app-only ARM token in tenant 749804a2-0e3b-4948-9a96-f692566fc8cb
{ "aud": "https://management.azure.com",
  "iss": "https://sts.windows.net/749804a2-0e3b-4948-9a96-f692566fc8cb/",
  "oid": "56dbd91c-08d3-4468-921e-879d835a7470",
  "appid": "fb568b68-7434-4f94-bf5a-dc85dd00b37b",
  "exp": 1788402050 }
```

### 2.2 Browser admin consent (tenant B) — FAILED, and the failure is structural

`https://login.microsoftonline.com/2580a585-…/adminconsent?client_id=fb568b68-…` returned:

```
AADSTS1003031: Misconfigured required resource access in client application registration.
```

An earlier attempt against the `/organizations` authority failed at sign-in before this, which was
initially diagnosed as a personal-Microsoft-account restriction. That diagnosis was **wrong** — with
the tenant GUID in the path the sign-in proceeded and the *real* error surfaced. See §4.1.

### 2.3 Provisioning via the CLI (tenant B Cloud Shell) — PASSED

```
az ad sp create --id fb568b68-7434-4f94-bf5a-dc85dd00b37b
→ "id": "7ce37804-b2c3-43de-b7b6-998437ed8267"
  "appOwnerOrganizationId": "749804a2-0e3b-4948-9a96-f692566fc8cb"
  "signInAudience": "AzureADMultipleOrgs"
```

A service principal for tenant A's application, existing in tenant B. This is the same enterprise
application object browser consent would have produced.

### 2.4 Resource groups and the role assignment (tenant B Cloud Shell)

Two resource groups created seconds apart in the same subscription by the same account:
`rg-vyomgrid-probe` (granted) and `rg-vyomgrid-control` (**deliberately ungranted**).

```
az role assignment create --assignee-object-id 7ce37804-… \
  --assignee-principal-type ServicePrincipal --role "Reader" \
  --scope "/subscriptions/551034a0-…/resourceGroups/rg-vyomgrid-probe"
→ roleDefinitionId …/acdd72a7-3385-48ef-bd42-f606fba81ae7   (built-in Reader)
  scope …/resourceGroups/rg-vyomgrid-probe
```

That command is **byte-for-byte what `render_azure_grant_template` emits** — same flags, same
`--scope` shape. The artifact was not adapted to make the test pass.

### 2.5 Cross-tenant exchange and the two reads (App Service SSH, tenant A) — PASSED

```
CROSS-TENANT EXCHANGE OK
{ "iss": "https://sts.windows.net/2580a585-e22a-4953-b14c-e511355cf5b3/",
  "tid": "2580a585-e22a-4953-b14c-e511355cf5b3",
  "oid": "7ce37804-b2c3-43de-b7b6-998437ed8267",
  "appid": "fb568b68-7434-4f94-bf5a-dc85dd00b37b" }

GRANTED rg-vyomgrid-probe   -> HTTP 200 value=0
CONTROL rg-vyomgrid-control -> HTTP 403 AuthorizationFailed
   "The client 'fb568b68-…' with object id '7ce37804-…' does not have authorization
    to perform action 'Microsoft.Resources/subscriptions/resourcegroups/resources/read'"
```

`value=0` is correct and is **not** a weak result: the resource group is empty, so `200` — not the
count — is the authorization signal.

**On the negative control.** The GCP run learned that a `403` can mean "API disabled" rather than
"permission denied", which proves nothing. The Azure equivalent trap is a read failing because the
resource *does not exist*. `rg-vyomgrid-control` was created for exactly this reason: it exists, in
the same subscription, made by the same account, minutes apart from the granted one. The only
difference between the two is the role assignment, and the 403 names our client and object id
explicitly. **Authorization is the sole available explanation.**

### 2.6 First hosted `validate` (deployed API) — FAILED, then PASSED

Run after `95bc43f` deployed. The exchange worked; the read did not:

```
exchange        ok   federated into tenant 2580a585-…; token expires in 3597s
read:infra_read FAIL 'CloudCredential' object has no attribute 'get_token'
→ status: invalid
```

See §3.5. After the fix (`6e1869b`) the same call returned:

```
exchange                 ok  federated into tenant 2580a585-e22a-4953-b14c-e511355cf5b3
read:infra_read          ok  listed 0 resource(s) in …/resourceGroups/rg-vyomgrid-probe
scoped_to_resource_group ok  assignments: [('Reader', '…/resourceGroups/rg-vyomgrid-probe')]
least_privilege          ok  roles held: ['Reader']
→ status: active
```

Three things this settled that §2.5's by-hand run could not: **`Reader`'s `*/read` does cover
`Microsoft.Authorization/roleAssignments/read`**, so VD5(c)/(d) are checkable on a correctly-scoped
grant rather than permanently `checked: false`; the `PATCH` recording `azure_consent_status:
"granted"` left the grant `pending`, so **VD4 holds in production**; and the created grant stored
`audience: null` / `external_id: null`, so **VD6a holds in production**.

---

### 2.7 Write-capable-role detection, exercised for real — and an RBAC propagation lag

`Contributor` was assigned to the same principal at the same scope, temporarily, then removed.

```
attempt 1 (~45s after assignment):  roles held: ['Reader']               warnings: 0
attempt 2 (~90s after assignment):  roles held: ['Reader', 'Contributor'] warnings: 1
  write_capable_roles: ['Contributor']
  status: active
  warnings[0]: "WRITE ACCESS GRANTED — this platform's principal holds Contributor in your
                tenant. This platform only ever reads and proposes: it never applies a change
                to your cloud (ADR 0057). ... The grant is active because your own IAM is the
                authority on what you choose to grant, but please reduce this to Reader at ..."
```

Both halves of VD5(d) confirmed against a real tenant: the write-capable role is reported
**prominently** (first in `warnings`, plus a dedicated `write_capable_roles` field), and the grant
**still activates**, because the customer's own IAM is the authority on what they choose to grant.

**The incidental finding is the more useful one: Azure RBAC assignments take ~45–90 seconds to
become visible to a role-assignment query.** Attempt 1 was not a bug and not a stale cache — the
validator holds none — it is ARM propagation. This has direct consequences for `tasks/05`, in §6.1.

---

---

## 3. The defects this run exposed

### 3.1 The admin-consent URL cannot work for this application — **artifact changed**

`tasks/04` Step 3 specified "the admin-consent URL for our multi-tenant app". That endpoint exists to
consent to **API permissions**, and this application deliberately requests none: it needs no
Microsoft Graph access at all, only a service principal its customer's own Azure RBAC can name.
An application with no `requiredResourceAccess` gets `AADSTS1003031` and never renders a screen.

Making the URL work would mean declaring a Graph permission we never exercise — which the customer
would see in their own consent prompt as a claim on their directory that we do not need. That is the
over-privilege [ADR 0078](../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
§5 exists to prevent, accepted purely for a nicer browser flow.

**Resolved (user decision, 2026-09-03): the artifact provisions with `az ad sp create`.** Step 1 of
the generated script creates the enterprise application; step 2 assigns the roles. The artifact
already required `az` for the role assignments, so it is now self-contained rather than half browser
and half shell. The consent URL is still returned in the payload and is documented **as a dead end**,
with a test (`test_azure_template_provisions_the_service_principal_without_any_api_permission`)
guarding against a later session "fixing" the artifact back into it.

**The security property is unchanged.** Provisioning still requires a Global Admin of that tenant,
still produces an enterprise application, and deleting that application still revokes our access
instantly and unilaterally — ADR 0080 §3's three isolation controls all hold.

### 3.2 The Entra P1/P2 licence wall does not exist for this flow

Recorded in `tasks/04` and ADR 0080 as a reason to defer. Tenant B is Entra ID **Free** and every
step worked. **Do not re-cite it.**

### 3.3 The grant had nowhere to record a scope — **migration `0032`**

`0031` gave an azure grant `azure_tenant_id` and `azure_consent_status`, which is enough to mint a
token in the customer's tenant but not enough to read anything with it: an ARM read needs a
subscription and resource group, a Log Analytics read needs a workspace. The validator had no scope
to probe and the artifact had nothing to interpolate into `--scope`. Migration `0032` adds
`azure_subscription_id`, `azure_resource_group`, `azure_log_analytics_workspace_id` — references the
admin pastes back, the Azure analogue of `aws_role_arn`. A subscription GUID is not a secret and
authorizes nothing without the consent and role assignments that live in the customer's tenant, so
the no-credential rule is intact.

### 3.4 The image had no Azure SDKs — **fixed in the same change**

`Dockerfile`'s `uv sync` carried `aws-mgmt`, `gcp-mgmt` and `gcp-observability` but neither azure
extra, so the hosted validator could not have exercised an Azure grant. This is the third time this
line has been the failure: `boto3` was missing in `tasks/02` and cost a redeploy, `tasks/03`
pre-empted it for GCP. `--extra azure-mgmt --extra azure-observability` now ships in the same commit
as the adapter. `azure-identity` resolves to **1.25.3**, and `ClientAssertionCredential(tenant_id,
client_id, func)` was confirmed present at that version before the adapter was written — the
`google-auth`-floor trap `tasks/03` hit was checked for and is absent here.

**One nuance, so the next reader does not over-learn the lesson.** `azure-identity` is present in
the image *either way*, because the `monitoring` extra depends on `azure-monitor-opentelemetry`
which pulls it transitively — so the adapter's own import would have resolved without this change.
What is genuinely absent without the extras is `azure.mgmt.resource` (the `ResourceManagementClient`
in `azure_resource_query.py`) and `azure.monitor.query` (the validator's `observability_read`
probe). The `infra_read` probe needs neither — it is stdlib `urllib` against ARM. So this was a
narrower gap than the `boto3` one, not an absent one.

### 3.5 The infra probe passed the wrapper, not the credential — **found by the first hosted run**

`_azure_probe_infra_read` handed the `CloudCredential` **wrapper** to `_azure_arm_get`, which needs
the inner `TokenCredential`. `_azure_probe_observability_read` and every GCP probe already unwrap
with `.credential`; this one did not. One line, fixed in `6e1869b`.

**The interesting part is why 496 green tests missed it.** Every `validate_azure_grant` test injects
`probe=` — sensibly, to avoid network — so the entries in `_AZURE_PROBES` were never called by
anything in the suite. The validator's own logic was thoroughly tested while its probes were dead
code under test. The regression tests now call the **default** probes directly and assert each hands
its client the *inner* credential, plus that a half-configured grant raises a legible
`CloudCredentialError` naming what to paste back rather than an `AttributeError` inside an SDK.

**Carry this forward:** an injectable seam that *every* test injects is untested. The same shape
exists in the AWS and GCP validators (`_AWS_PROBES`, `_GCP_PROBES`) and in their client factories.

---

## 4. Design properties that held up

- **Least privilege is real, and provable.** §2.5's control is the proof: `Reader` at resource-group
  scope reads that resource group and is refused on the one next to it. On Azure the *scope* is the
  control — `Reader` is `*/read` wherever it lands — which is why the artifact never emits a
  subscription scope and the validator asserts on the scope string, not just the role name.
- **No per-org claim, and none pretended.** An azure grant stores `NULL` for `audience` and
  `external_id` (VD6a). `mint_grant_assertion` refuses an azure grant and is never reached — asserted
  by a test that fails the run if it is called.
- **Nothing we hold is a credential.** The exchange presents a managed-identity token minted seconds
  earlier and expiring within the hour. No client secret and no certificate exists for this app.
- **Revocation is unilateral.** Deleting the enterprise application in tenant B, or removing the role
  assignment, ends access without anything from us.
- **`None` is a supported outcome.** Off Azure compute the adapter returns `None` with a logged
  reason and both call sites fall back to `ClientSecretCredential` unchanged. The adapter acquires
  the managed-identity token **eagerly** so this is a clean `None` at resolve time rather than a late
  SDK error inside a client.

---

## 5. Operational notes, for whoever next drives this by hand

Carried forward from the GCP report §6.8 and confirmed again here:

- The **App Service SSH console** is a container shell — no `az`, no signed-in identity. It works
  only because the managed identity is attached to *that* resource. Cloud Shell cannot substitute.
- An SSH shell **does not inherit App Service application settings**; only PID 1 has them. Read
  `/proc/1/environ` first.
- Paste multi-line Python as a **single base64 one-liner**. ~2.1k and ~2.6k characters both pasted
  fine. A heredoc gets its indentation mangled by the browser terminal.
- Prefer stdlib `urllib` over an SDK for a by-hand check — it runs on whatever the image contains,
  and here it meant the whole same-tenant proof needed no deploy at all.
- **Azure RBAC propagation is ~45–90 seconds.** A validate run immediately after the customer
  assigns roles can legitimately under-report: it may miss a role that was just granted, or fail a
  read whose `Reader` has not landed yet. Neither is a defect. Retry before drawing a conclusion —
  and `tasks/05` must not present a first result as final (§6.1).
- **A bearer PAT is CSRF-exempt by construction** (`_check_csrf` returns early unless
  `auth_source == "cookie"`), so every grant route can be driven with `curl` and an
  `Authorization: Bearer` header — no `x-csrf-token` needed. Only cookie-authenticated browser
  requests are checked.
- **Finding the org id:** `GET /api/me` returns `org_id` plus every org the caller belongs to.
  `GET /api/orgs` lists them. Neither needs anything but the PAT.
- **Watch for hand-edited base64.** One control run failed with
  `InvalidURL: URL can't contain control characters` because a trailing space was introduced while
  copying the blob into a chat message. That was a transcription fault, not a finding — regenerate
  the encoding from a file rather than editing it by hand.

---

## 6. What `tasks/05` should do differently

### 6.1 The panel must not present the first validate as final

`tasks/05`'s Connect-cloud panel will naturally offer *Validate* right after the customer runs the
role assignments — which is exactly the ~45–90 second window in which ARM has not finished
propagating them (§2.7). A first result in that window can under-report roles or fail a read, and a
customer who is shown `invalid` there will go looking for a mistake that does not exist.

The panel should therefore treat a failing first validate as provisional: say plainly that role
assignments take up to a minute to take effect, offer *Try again* rather than a remediation
lecture, and only present the fuller "here is what to check" guidance after a retry also fails.
The same applies to `least_privilege` — a clean result seconds after assignment is not yet evidence
that no broad role exists.

### 6.2 Azure has no browser step at all — the panel cannot borrow the AWS/GCP shape

AWS hands the admin a file to upload into CloudFormation; GCP hands them a script. Azure was
*specified* to hand them a consent link, and that link does not work (§3.1). So the Azure panel's
step 1 is a **shell block the admin runs**, and there is no "click here to authorize" affordance to
offer. Do not reintroduce one: it would require declaring a Graph permission we never use, which the
customer sees in their own consent prompt.

The panel should say plainly what the CLI block does — *provisions the application in your tenant;
grants access to nothing on its own* — because "run this shell command to give a vendor access"
reads as more alarming than it is, and the reassurance is real rather than a placation: step 1
genuinely grants nothing.

### 6.3 Ask for tenant, subscription and resource group BEFORE rendering the artifact

`render_azure_grant_template` falls back to `YOUR_SUBSCRIPTION_ID` / `YOUR_RESOURCE_GROUP` /
`YOUR_LOG_ANALYTICS_WORKSPACE_NAME` placeholders when the grant does not carry them yet. A panel
that renders the block first and asks for the values afterwards hands the admin a script they must
hand-edit in three places — and the `--scope` string is exactly where a typo becomes a silent
over-grant or a confusing 403.

This is the Azure form of the paste-back handshake the GCP report calls the core UX problem, and
Azure has it **worse**: three values instead of GCP's two, and they are needed *before* the artifact
is useful rather than after. Collect them first; render a copy-paste-ready block second.

### 6.4 There is no minted value to paste back — say so

On AWS and GCP the panel shows a server-minted audience/external id and the customer's trust pins
it. On Azure there is none (VD6a): `audience` and `external_id` are `NULL`, and nothing in the
artifact carries one. A panel that shows an empty "audience" field, or reuses the AWS/GCP component
that expects one, will look broken. It should instead state what *does* isolate them — their tenant
boundary, their admin's authorization, and their own role assignments — because that is a real
answer to "what stops another customer reading my cloud?", and the honest one.

### 6.5 Render `checked: false` as its own state, never as a failure or a pass

Both live validate responses carried checks with `ok: null, checked: false` — the GCP one for a
provider read the grant deliberately cannot perform. That is neither a pass nor a failure; it is
"not verifiable from here, and no role was widened to make it verifiable" (ADR 0078 §5). Two amber
"unknown" rows in an otherwise green list is the correct rendering. Collapsing them into green
overstates what was checked; colouring them red sends admins to fix a non-problem.

### 6.6 The write-capable warning needs to survive its own good news

VD5(d) means a grant carrying `Contributor` comes back **`active`** — the happy path — with the
warning riding alongside it. A panel that shows a green "Connected ✓" and files warnings into a
collapsed section will bury the one message that matters most, on the one grant where the
read-and-propose guarantee (ADR 0057) is actually void. The validator already ranks it first in
`warnings` and repeats it in a dedicated `write_capable_roles` field precisely so the UI can find it
without parsing prose — use that field.

---

## 7. What is still not proven

**Two things, and only two.**

- **`observability_read` on Azure has never run live.** Tenant B has no Log Analytics workspace, so
  only `infra_read` was exercised end-to-end. The `Log Analytics Reader` assignment and the
  `query_workspace` probe are unit-tested against stubs only. Note the probe *is* now covered by a
  default-probe test (§3.5), so what is unproven is the live Azure Monitor call, not the wiring.
- **The Postgres backend is unexercised for migration `0032`.** Everything here ran against SQLite.
  `db_postgres.upsert_org_cloud_grant` was widened in the same shape as the SQLite one and is
  covered by the same route tests, but no Postgres deployment has applied `0032`.

Everything below was open earlier in the day and is now closed; kept struck through rather than
deleted, so a later reader can see what was proven and when.

- ~~The hosted `POST …/cloud-grants/azure/validate` route has not run in production.~~
  **Resolved the same day** — it ran against the real tenant-B grant and returned `active` with all
  four checks passing. It also found a genuine defect on its first run: the infra probe passed the
  `CloudCredential` wrapper into an ARM call needing the inner `TokenCredential`
  (`'CloudCredential' object has no attribute 'get_token'`). Fixed in `6e1869b`. **The gap that let
  it ship was the test shape** — every validator test injected `probe=`, so `_AZURE_PROBES` was
  never called by anything in the suite. An injectable seam that every test injects is untested.
- ~~The role-assignment reader is unverified against a real tenant.~~ **Resolved** — VD5(c)/(d) both
  returned `checked: true` against tenant B: `assignments: [('Reader', '…/resourceGroups/
  rg-vyomgrid-probe')]`, `roles held: ['Reader']`. So `Reader`'s `*/read` **does** cover
  `Microsoft.Authorization/roleAssignments/read`, which was the open question.
- ~~Write-capable-role detection has never seen a real `Contributor`.~~ **Resolved** — see §2.7:
  `write_capable_roles: ['Contributor']`, the `WRITE ACCESS GRANTED` warning first in the list, and
  the grant still `active`. Both halves of VD5(d) hold against a real tenant.
