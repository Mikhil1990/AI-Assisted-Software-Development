# Connector experience playbook — the cloud grants

**Written 2026-09-03, at the close of unit R12** (spec
[phase-b/30](../constitution/specs/phase-b/30-customer-granted-cloud-access/spec-plan.md)), from
three live connections against real third-party accounts and from building the panel that drives
them.

**What this file is for.** The three field records in this directory are *dated records of what
happened* on the day each cloud was first connected. This file is the opposite: it is the
**forward-looking brief for anyone improving the connector experience in the web app**. It says what
the panel does today, what the API will actually hand you, which differences between the clouds are
permanent and must not be smoothed over, what would most improve the experience next, and — most
usefully — the things a redesign gets wrong *by default*, because we already got several of them
wrong once.

Read this first. Go to the field records for the raw evidence behind any claim here:
[AWS](aws-cloud-connect-field-record.md) · [GCP](gcp-cloud-connector-field-report.md) ·
[Azure](azure-cloud-connector-field-report.md).

**Know which of the four documents you are in**, because they have different audiences and only one
of them is safe to show a customer:

| Document | Audience | What it is |
|---|---|---|
| [onboarding.md](onboarding.md) | **customer-facing** | the instructions a customer follows. Its per-cloud sections are *generated from the renderers*, so they cannot drift from what we emit. **If you change the flow, change this too** — it is the only one a customer reads |
| the three `*field*.md` records | internal | dated evidence of what happened on the day each cloud was first connected |
| this playbook | internal | the design brief — what to build next and what not to get wrong |

That split has bitten twice already. `onboarding.md` was written speculatively *before* the build and
told customers to attach `SecurityAudit` + `CloudWatchReadOnlyAccess` on AWS and to grant
`roles/viewer` on GCP — the exact broad read-all pattern the generated templates refuse to emit.
Every test passed and the unit would still have failed its purpose, because customers follow the
help page, not the test suite. `cloud_deployment/README.md` carried the same over-permission
recommendation. Both are fixed; the lesson is that **a least-privilege product with an
over-privileged help page is not a least-privilege product.**

---

## 1. The one-paragraph version

A customer grants us **read-only access to their own cloud by creating a trust relationship in their
own console**, pinned to our identity. We store references — a role ARN, a provider resource name, a
tenant GUID — and **no credential exists anywhere in our system**. Every read mints a short-lived
token against that trust. The customer can revoke unilaterally, immediately, without telling us.
That property is the entire product claim of this feature, and the panel is where it is either made
legible or lost. Every UX decision below serves it.

---

## 2. What is built today

`Settings → Connect cloud` (`agent_monitoring/frontend/src/components/ConnectCloud.tsx`:
`ConnectCloudSection` → one `CloudGrantCard` per cloud — extracted from `Settings.tsx` in R14
`tasks/01`). Admin-only mutation, **plus a signed single-purpose delegation link** (R14 `tasks/02`);
**members see state and no controls**. All three clouds are live and were each verified against a
real third-party account with a negative control. A failed validate now also renders a **T1 Guide**
(`RemediationGuide`, R15 `tasks/01`) — the cause in plain words plus the exact fix.

### The state machine — read it from the grant row, never from local UI state

```
none ──create──▶ deploy ──paste back──▶ verify ──validate passes──▶ connected
                    ▲                                 │
                    └──────────── validate fails ─────┘   (stays `pending` or goes `invalid`)
```

`grantStep()` derives this from the row alone:

| Step | The row looks like | The customer is |
|---|---|---|
| `none` | no row | choosing scopes |
| `deploy` | `pending`, per-cloud references still `NULL` | in **their** console, running our artifact |
| `verify` | `pending`, references present | back here, ready to validate |
| `connected` | `status = active` | done |

**This is not a stylistic choice.** The flow leaves our app and must come back, and a customer
closing the tab between "deploy the stack" and "paste back the ARN" is the *normal* case — deploying
a CloudFormation stack takes minutes, in a different tab, often by a different person than the one
who runs our app. Any redesign that keeps wizard progress in component state or a URL step
parameter will strand people. **And re-entry must never re-create the grant**: a second minted
audience silently invalidates the stack they already deployed.

### What the panel deliberately does *not* do

Each of these is a known gap with a reason, not an oversight. Several are the best next work.

- No scope editing on an existing grant. Scopes are baked into the artifact at render time, so
  widening them in our UI would **not** change the deployed role — it would produce `AccessDenied`
  at agent runtime, far from the screen where the mistake was made (AWS F9).
- No AWS region field — because the backend key it would write to **does not exist** (§6).
- ~~No CloudFormation quick-create link~~ — **built** (unit R13 `tasks/03`, ADR 0084 §3). The
  template is served at a short-lived signed URL (no audience in it); the panel shows the
  quick-create link **and** keeps download-and-upload, which is never removed.
- ~~No evidence panel showing what the grant *cannot* read~~ — **built** (unit R14 `tasks/03`,
  2026-09-04, ADR 0082 §5). Once a grant is `active` the card shows the not-requested scopes, any
  read the cloud evaluated and refused (rendered as a **verified boundary** only when R13's class is
  `permission_denied` — `service_disabled` shows as *inconclusive, in those words*), the
  over-privilege warning beside the badge, and a pointer to the customer's own audit trail. Renders
  from stored evidence only; no probe on view (ADR 0068). Still **never opened in a browser** — §9.
- No detection of a partially-run GCP script, which leaves orphaned resources nothing cleans up
  (GCP §6.7).
- ~~No `SERVICE_DISABLED` vs `PERMISSION_DENIED` classification~~ — **built** (unit R13 `tasks/02`,
  ADR 0081 §3); the panel keys on the stored class, never on Google's prose (GCP §6.5).
- No prerequisite checks before step 1; they are stated as text, because we have no access yet by
  design and genuinely cannot check them.

---

## 3. The contract you will actually code against

This section exists because several of these will surprise you, and two of them are traps.

### `GET|POST /api/orgs/{org_id}/cloud-grants` → `CloudGrant`

Every field is a reference, an identifier, or lifecycle state. Safe to render whole; there is
nothing to withhold.

| Trap | Detail |
|---|---|
| **`audience` and `external_id` are `NULL` on Azure — and only Azure** | Not a bug and not "not yet minted". The Azure leg federates through a managed identity in *our* tenant on Entra's fixed exchange audience, so no per-org value exists ([ADR 0080](../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md), VD6a). A shared component that expects an audience will render an empty field and look broken. Azure needs *different copy*, not a blank. |
| **`status: "revoked"` is declared and nothing ever sets it** | `CLOUD_GRANT_STATUSES` is not referenced by any code path. Do not build UI around it until something writes it. |
| **`last_error` is the only diagnostic that survives a page reload** | See the next heading. This is the big one. |

### `POST …/cloud-grants/{cloud}/validate` → `CloudGrantValidation`

**The validate result is now persisted** (unit R13 `tasks/01`, ADR 0081 §1, migration `0033`).
`set_org_cloud_grant_validation` writes the full outcome — `checks[]` (each with
`ok`/`checked`/`detail`, and on a *failing* check `failure_class` + `remediation`), `warnings[]`,
`write_capable_roles[]`, the top-level `failure_class`, `validation_raw_error`, `validated_by`,
and two timestamps — and both `GET …/cloud-grants` and the validate response carry it back. The
panel renders the **stored** grant (`ValidationReport({ grant })`), never a value in component
state, so an over-privileged grant's `WRITE ACCESS GRANTED` banner survives every page reload
until the customer narrows the grant. (The historical bug this fixed: the warning showed exactly
once.)

Other properties of the response:

| Property | What to do with it |
|---|---|
| **`failure_class` is the message key** (unit R13 `tasks/02`, ADR 0081 §3) | Every failure resolves to one of ten connector-generic classes *before* it reaches the panel. Key the message on `grant.validation_failure_class` (top-level) and per-check `failure_class`, **never** on `last_error` prose. `null` = a clean `active` grant; `over_privileged` = activated-but-over-granted (handled by the write-capable / warnings banners); `service_disabled` carries a `remediation` string with the exact `gcloud services enable …` line; `unclassified` = show the provider's raw text and say we do not recognise it. `is_evidence_of_least_privilege` (in `connector_failures.py`) is `True` only for `permission_denied` — a surface must consult it before rendering a denial as "we cannot read this". |
| **`checked: false` is a third state** | Neither a pass nor a failure: *"not verifiable from here, and no role was widened to make it verifiable."* On a **correctly least-privileged** grant this is the expected outcome, because the check needs an IAM read the closed role list deliberately does not request. Both live validate responses carried one. Render three states, never two — green overstates what was checked, red sends admins to fix a non-problem. The inversion is worth saying out loud: **`checked: true` on the pinning and least-privilege checks means the role is over-privileged.** |
| **`write_capable_roles` is Azure-only** | It appears exactly once in `cloud_credentials.py`, in `validate_azure_grant`. On AWS and GCP the over-privilege signal is **prose in `warnings`** and nothing else — but both paths now drive the same stored `over_privileged` `failure_class`, so one code path renders both. A UI keyed only on the structured field will silently show no warning for an AWS role carrying `ReadOnlyAccess` or a GCP service account carrying `roles/viewer`. Handle both. |
| **Check *names* are not stable across clouds** | The reads are `read:<scope>` everywhere, and `exchange` and `least_privilege` are common — but the pinning check is `trust_policy_bound_to_this_grant` on AWS, `provider_bound_to_this_grant` on GCP, and `scoped_to_resource_group` on Azure. Do not key layout or copy on an assumed set of four names; iterate the array. |
| **A failing validate is often just too early** | IAM/ARM propagation runs ~45–90 seconds — that is what `failure_class: not_propagated` is for. Present a first failure as provisional with a *Try again* **when the class is `not_propagated` or absent**, and hold the remediation guidance until a second failure. A `permission_denied` or `service_disabled` will not fix itself by waiting. A clean `least_privilege` seconds after assignment is likewise not yet evidence. |
| **The grant still activates when over-privileged** | VD5(d). The customer's own IAM is the authority on what they choose to grant. Never block on this. |
| **`remediation` — the T1 Guide** (unit R15 `tasks/01`, ADR 0083) | Present on a **non-`active`, non-`check_failed`** validate response, else `null`. **Not stored** — a per-attempt aid (`RemediationGuide` in `ConnectCloud.tsx` renders it from the response, not the grant). Shape (`CloudRemediationGuide`, every field server-set): `failure_class` (echoed from R13 — the model **cannot** change it), `explanation` (plain text; for `unclassified` it is the provider's raw text **byte-equal**), `command` (`string｜null` — from the knowledge base, or a guarded one-line model proposal; a template/policy-shaped string is dropped to `null`), `retry_offered`, `provenance` (`knowledge_base｜model_proposal｜unavailable` — label a `model_proposal` as a suggestion), `unrecognised` (`true` only for `unclassified`), `steps` (`string[]` — a deterministic per-class list, **never model-authored**). Fail-open: model unreachable ⇒ R13's class + the KB answer. Produced by `agent_core.connector_remediation.guide(...)` (the first LLM call reachable from the hosted platform; `agent_monitoring/api.py` holds no prompt/provider/model code); telemetry → `model_pass_telemetry` (migration `0036`). **Silent while a first `not_propagated` failure is still provisional** — same rule as the row above. |

### `GET …/cloud-grants/{cloud}/template`

Three genuinely different shapes — `template` (AWS CloudFormation JSON), `gcloud` + `terraform`
(GCP), `commands` (Azure shell). **The Azure response also carries a `consent_url` key that must
never be surfaced on any screen** — see §4.

### The failure class the response now names (unit R13 `tasks/02`)

On GCP especially, a `403` is **not automatically a permission denial**. The live run hit
`SERVICE_DISABLED` — *"IAM Service Account Credentials API has not been used in project … or it is
disabled"* — which is a **one-command fix** (`gcloud services enable …`), not a scope problem, and
must never be rendered with the same words as `PERMISSION_DENIED` (which means the script did not
fully run, or the scope was not granted).

**This is now decided deterministically in the backend**, not by the UI regex-matching Google's
prose. `agent_core/connector_failures.py::classify` maps the provider's structured `reason`
(`SERVICE_DISABLED` vs `IAM_PERMISSION_DENIED`, same HTTP 403) to a `FailureClass` before it
reaches any surface, with a documented message-text fallback for the `google.auth` `RefreshError`
path that carries no structured reason. The `service_disabled` outcome ships the exact enable
command on the failing check's `remediation` field. `is_evidence_of_least_privilege` returns
`False` for `service_disabled` and `True` only for `permission_denied` (ADR 0081 §5) — the
mechanical guard against rendering an inconclusive denial as a security claim.

The root cause is worth knowing because it recurs: `iamcredentials.googleapis.com` belongs to the
**exchange**, not to any feature scope, so a scope-derived API list could never have implied it. It
is now always emitted regardless of scope — and `gcp_service_disabled_remediation("exchange", …)`
hard-codes it for the exchange case for the same reason. Any future API we depend on for the
*mechanism* rather than for a *feature* has the same shape.

### The audit trail is a feature — surface it

Underused today, and it is the strongest possible answer to "how do we know what you actually did?"

- **AWS** — the grant's `external_id` qualifies **both** the role name and the STS session name
  (ADR 0084 §1), so the customer's **CloudTrail shows exactly which grant each call ran under**, as
  an assumed-role identity like
  `…/VyomGridFederatedReadRole-<external-id-prefix>/vyomgrid-<external-id-prefix>`. Every call we make
  is attributable to a specific grant in *their* logs, with no cooperation from us.
- **GCP** — Cloud Audit Logs, against the impersonated service account.
- **Azure** — the Activity Log, against the consented enterprise application.

`onboarding.md` §5 already documents all three for a security reviewer. Nothing in the panel points
at them, and it should: a customer who can audit us independently does not have to trust our copy.

### `DELETE …/cloud-grants/{cloud}`

Removes our record and **revokes nothing**. The response says so; the *confirm dialog* must say so
too, before it fires, naming the action still theirs. "Disconnected" without that leaves a live
trust relationship the admin believes they removed.

### Auth, in one line

Cookie-authenticated requests need `x-csrf-token` (the SPA's `request()` attaches it); a bearer PAT
is CSRF-exempt by construction. The grant **list** needs org membership; every mutation needs admin.

---

## 4. Differences between the clouds that are permanent

Smoothing any of these into a uniform flow makes the product worse or wrong.

| | AWS | GCP | Azure |
|---|---|---|---|
| **Artifact** | a CloudFormation template to upload | a `gcloud` script (plus equivalent Terraform — run one, not both) | a **shell block**; `az ad sp create` then role assignments |
| **Browser step** | yes, the CloudFormation console | no | **none, and none is possible** |
| **Values collected *before* the artifact** | none | project id (from runtime config today) | **three** — tenant, subscription, resource group |
| **Values pasted back after** | role ARN | provider resource name + service-account email | none |
| **Minted audience to pin** | yes | yes | **none** |
| **Least-privilege control** | the inline policy's action list | the closed role list | **the scope** — `Reader` is `*/read` wherever it lands, so the resource group *is* the control |
| **`pipeline_read` scope** | **yes** | never | never |

Three of these deserve their own note:

**`pipeline_read` is AWS-only, permanently.** Azure Pipelines authenticates with an ADO PAT and
GitHub Actions with a GitHub App token; neither is on a cloud IAM plane, so neither can ever be part
of a cloud grant. Render it on AWS and render **nothing** on the other two — *not a disabled
checkbox*, which promises a capability that will never exist.

**Azure has no consent link and must never be offered one.** `/adminconsent` consents to *API
permissions*, and our application deliberately requests none — so Entra returns `AADSTS1003031` and
the page never renders. Declaring a Graph permission to make the link work would put a permission we
never use into the customer's own consent prompt. This was specified, built, and found to be
impossible in production; do not re-derive it.

**Azure collects before it renders; AWS and GCP render before they collect.** The Azure artifact
falls back to `YOUR_SUBSCRIPTION_ID` / `YOUR_RESOURCE_GROUP` placeholders, and `--scope` is exactly
where a hand-edit becomes a silent over-grant or a confusing 403. Collect first.

---

## 5. What to say when the customer asks "what stops you reading everything?"

The honest answers differ by cloud, and the honest answer is strong — use it rather than reassurance.

- **AWS / GCP:** their trust pins **this grant's** audience and subject with an exact match. A token
  minted for any other customer is rejected by their own trust policy before it reaches anything of
  theirs.
- **Azure:** there is nothing to pin, and saying so is better than showing a blank field. What
  isolates them is their tenant boundary, their admin's authorization of our application, and the
  role assignments they made — all of which they control and can revoke without us.
- **All three:** we hold no credential; the artifact runs in *their* console; revocation is theirs
  alone and takes effect immediately.

**If a reviewer asks why GCP requests the `cloud-platform` OAuth scope:** it is not a privilege
boundary, and it is not negotiable. Cloud Asset and Error Reporting accept no narrower scope
(`cloud-platform.read-only` was tried and breaks the live read). **An OAuth scope can only narrow
what an identity already holds** — the actual boundary is the service account's IAM roles, which are
exactly the closed per-scope list and nothing else. The customer can verify that themselves from the
IAM policy the connect script prints.

That last point generalizes and is underused: **the GCP script's own output is evidence.** It prints
the project IAM policy showing the service account holds exactly one role, and the service-account
policy showing a single `principal://…/subject/org:<uuid>` member with no `principalSet`. **The panel
now says so** (unit R14 `tasks/03`): once a GCP grant is `active` the evidence panel has a *"the
connect script already printed your proof"* note telling the customer what to look for in the
terminal output they already have. We do not store that output — telling them what they have beats
capturing it.

The strongest artifact we have is the **negative control** — on an `infra_read` grant, a logs read
returns `AccessDenied`. Security posture a customer can verify beats posture they have to believe.
**The evidence panel is built** (unit R14 `tasks/03`, 2026-09-04): it renders the not-requested
scopes and any refused read from stored classified evidence, showing a denial as a *verified
boundary* only when R13's class is `permission_denied`. **A real limit stands:** the connect-time
validator only probes the scopes the grant *did* request, so today the "refused read" evidence comes
from failing `read:<granted-scope>` checks and per-check classes — not from a deliberate probe of an
*un-granted* scope the way the AWS field record ran one by hand. A proper stored negative-control
probe (validate attempts one read outside the granted set and records the denial) is a small R13
follow-up and is noted in §6 item 5.

---

## 6. Ranked: what would most improve the experience next

Re-ranked at the close of R12, given what the panel now does. **The top three are not UI work** —
they are backend gaps a redesign cannot paper over, and pretending otherwise is how they stay open.

**2026-09-03 — this list is now scheduled work.** A Mode A session turned it into three units, and
the ordering below is why they are a chain rather than a menu: items 1, 2, 3, 4 and 6 are **R13**
([phase-b/31](../constitution/specs/phase-b/31-connector-validation-evidence-and-failure-taxonomy/spec-plan.md));
items 5, 7 and 10 plus the pre-flight and delegation gaps in §2 are **R14**
([phase-b/32](../constitution/specs/phase-b/32-guided-connect-experience/spec-plan.md)); item 8 and
the general case of "a provider changed something" are **R15**
([phase-b/33](../constitution/specs/phase-b/33-connector-remediation-pass/spec-plan.md)). Item 9 is
closed by [ADR 0084](../decisions/0084-customer-facing-cloud-artifacts-carry-per-grant-names.md).
**Keep editing this section** — it is still the ranked brief, and a unit shipping does not make its
row untrue until the row is struck.

1. ~~**Persist the validate result.**~~ **Done — unit R13 `tasks/01`** (ADR 0081 §1, migration
   `0033`). The full outcome is stored on the grant row and the panel renders it from storage; an
   over-privileged grant's warning survives every reload. Original reasoning: `checks`/`warnings`/
   `write_capable_roles` vanished on reload, so an over-privileged grant looked healthy one refresh
   later — the single change with the largest effect on whether VD5(d) means anything in practice.
2. ~~**Stop writing `invalid` for *our* failures**~~ (AWS F5). **Done — unit R13 `tasks/01`**
   (ADR 0081 §2): a fourth status `check_failed`, reachable **only** from an exception raised inside
   our own process (the discriminator is structural — the validators re-raise `ImportError`; the
   route's outer `try/except` is the boundary). It never clears prior evidence and never sends the
   customer back to their console. Original: a missing SDK / unreachable STS / unhandled exception
   persisted `status: invalid` onto a correct configuration. The open question (`check_failed` vs
   `pending`) was answered `check_failed`.
3. ~~**Decide the AWS name collision**~~ (F4) — **Done — unit R13 `tasks/03`** (ADR 0084 §1). The
   rendered IAM role and the quick-create stack name are suffixed with the first 8 characters of the
   grant's `external_id` — derived, never customer-chosen, and **never a lookup key** (validation
   reads whatever ARN the customer pastes back, so grants deployed under the old bare name keep
   working). `resource_conflict` stays classified anyway, presented as ours to resolve. Original: the
   fixed names collided with `AlreadyExists` when two orgs connected one AWS account, and
   [ADR 0067](../decisions/0067-each-team-is-its-own-org-there-are-no-sub-orgs.md) — each team is its
   own org — made that likely, not hypothetical.
4. ~~**Add the AWS region** (F7)~~ — **Done — unit R16, spec
   [phase-b/34](../constitution/specs/phase-b/34-aws-multi-region-reads/spec-plan.md),
   [ADR 0087](../decisions/0087-aws-multi-region-reads-are-per-grant-and-never-silently-default.md),
   2026-09-04.** The grant carries an `aws_regions` list (migration `0038`); validate probes every
   `(scope, region)` pair and an empty list **blocks** rather than defaulting to `us-east-1`; the
   connect panel's AWS card has a region multi-select that blocks Verify until ≥1 region is chosen.
   Original reasoning kept: a silent continental default is not acceptable in a security-adjacent flow.
5. ~~**The evidence panel, including the negative control**~~ (F12) — **built, unit R14 `tasks/03`,
   2026-09-04** (ADR 0082 §5). Renders from stored classified evidence only, no probe on view
   (ADR 0068). A refused read is a *verified boundary* **only** when
   `connector_failures.is_evidence_of_least_privilege(class)` — exposed server-side as
   `grant.validation_denial_is_evidence` / `check.denial_is_evidence`, `True` for `permission_denied`
   and nothing else. A `SERVICE_DISABLED` denial renders as *inconclusive, in those words*. The
   over-privilege warning sits beside the badge, not collapsible; each cloud links its own audit
   trail. Original reasoning kept: on the live GCP run Error Reporting returned `403 SERVICE_DISABLED`,
   *identical for an over-privileged account*, so it proves nothing — only the Cloud Logging
   `PERMISSION_DENIED` was proof, and rendering the former as "we can't read your logs" would be a
   false security claim in the customer's own UI. **Follow-up left open:** the validator still probes
   only *granted* scopes, so a deliberate stored negative-control probe (attempt one read outside the
   granted set, record the denial) is a small R13-shaped task — until then the "refused read" evidence
   is whatever failing checks the normal validate produced. **Also still owed:** a first real browser
   walkthrough (§9).
6. ~~**Machine-readable failure classification**~~ — **Done — unit R13 `tasks/02`** (ADR 0081 §3).
   `agent_core/connector_failures.py` — a frozen ten-member `FailureClass` enum, connector-generic,
   with one deterministic `classify` fed by per-cloud code tables. `SERVICE_DISABLED` and
   `PERMISSION_DENIED` (same HTTP 403) classify differently; `service_disabled` carries the exact
   `gcloud services enable …` line on the failing check's `remediation` field. No model, no
   regexing Google's prose at the surface (GCP §6.5).
7. **Scope changes on an active grant** (F9). Today the panel does not offer them at all, which is
   honest but a dead end. Whatever the UI does, it must make clear the deployed role does not change
   until the artifact is re-run — and probably drop the grant back to `pending`.
8. ~~**A guided assistant for "a provider changed something"**~~ — **T1 built, unit R15 `tasks/01`,
   2026-09-04** (ADR 0083). A non-`active` validate response now carries `remediation` — the cause in
   the customer's words plus the exact command, from a curated knowledge base (7 seed signatures) or,
   when nothing matches, a marked model proposal. The bounded pass lives in
   `agent_core/connector_remediation.py` behind `LLMClient` (the first LLM call reachable from the
   hosted platform); the class is always R13's, the model authors no security artifact, `steps` are
   deterministic, and it fails open to the KB. **T2 re-render and T3 escalation are `tasks/02`–`03`.**
   The GCP partial-run case below is now *classified* (`principal_not_found`) with a KB explanation;
   an idempotent script (GCP §6.7) is still worth building — the script is not idempotent and
   re-running it errors on already-exists.
9. ~~**CloudFormation quick-create link**~~ (F3) — **Done — unit R13 `tasks/03`** (ADR 0084 §3). The
   `…/template` response carries `quick_create.console_url`; the template is served at a short-lived,
   signed, single-purpose public URL that carries no audience. Download-and-upload is retained and
   never demoted.
10. **Cross-check the GCP paste-back values against each other.** The provider carries the project
    *number* and the email carries the project *id*; `gcp_project_hint()` already does the
    derivation. Detectable instantly, with no API call.

---

## 7. Open decisions that block specific improvements

**Updated 2026-09-03.** Most of these were closed in the Mode A session that opened units
**R13 / R14 / R15** (specs [phase-b/31](../constitution/specs/phase-b/31-connector-validation-evidence-and-failure-taxonomy/spec-plan.md),
[32](../constitution/specs/phase-b/32-guided-connect-experience/spec-plan.md),
[33](../constitution/specs/phase-b/33-connector-remediation-pass/spec-plan.md)). Each answer lives in
an ADR or a spec's *Verified Decisions*, not here — the rows below point at them and are not the
decision itself. All eight are now closed; none remain open as of 2026-09-03. **Q1 and Q2 are also
implemented — unit R13 `tasks/03`, 2026-09-04.**

- ~~**Q1 — can the AWS template be served at a URL the console can fetch?**~~ **Closed & built
  (`tasks/03`)** —
  [ADR 0084](../decisions/0084-customer-facing-cloud-artifacts-carry-per-grant-names.md) §3: a
  short-lived, unguessable, single-purpose signed URL, re-issuable without re-minting the grant.
  Route `GET /api/cloud-grant-templates/aws?token=<JWT>` — public, purpose-scoped, ~30 min, no
  audience in the token.
  Download-and-upload is retained permanently — it is how a security reviewer reads the template
  before running it. Original reasoning: Required for quick-create.
  The template embeds the grant's opaque audience, so a public permanent URL leaks the isolation
  control's value into a third party's fetch logs. Options: a short-lived signed URL, an
  unguessable one-time path, or drop quick-create and keep upload-from-file.
- ~~**Q2 — do the AWS role and stack names get per-grant suffixes?**~~ **Closed & built
  (`tasks/03`)** —
  [ADR 0084](../decisions/0084-customer-facing-cloud-artifacts-carry-per-grant-names.md) §1: yes,
  suffixed with the first 8 characters of `external_id`, so the role name and the CloudTrail identity
  carry the same identifier. Derived, never customer-chosen; **the role name is never a lookup key**,
  so existing deployed grants keep working.
- ~~**Q3 — is `pending` right after an *our-side* validate failure, or is `check_failed` warranted?**~~
  **Closed** — [ADR 0081](../decisions/0081-connector-validation-evidence-is-durable-and-failures-are-classified.md)
  §2: `check_failed`, reachable **only** from an exception raised inside our own process. Anything the
  customer's cloud actually answered stays `invalid` or `pending`.
- ~~**Q4 — should widening scopes on an `active` grant auto-demote it to `pending`?**~~ **Closed** —
  [ADR 0085](../decisions/0085-widening-scopes-on-an-active-grant-demotes-it-to-pending.md): yes,
  demote to `pending` on the next validate that observes a wider scope than last recorded. The
  ceiling stays read-only; a wider scope is never adopted as a new baseline just because it still
  passes. Unbuilt — lands as a task in whichever future work picks up R13's deferred scope work.
- ~~**Q5 — does GCP paste-back accept the raw `echo` block and parse both values out, rather than two
  fields?**~~ **Closed** —
  [phase-b/32](../constitution/specs/phase-b/32-guided-connect-experience/spec-plan.md) VD10: yes, one
  paste box, client-parsed. Matches how peer tools handle GCP Workload Identity Federation setup
  (Datadog, Vanta, Snowflake all have the customer run a script in their own cloud and paste identifiers
  back rather than an OAuth deep-link) — the extra step here is parsing, not adding a field. The
  cross-check between the two parsed values still runs either way (§6 item 10).
- ~~**Q6 — is there a "test connection" affordance distinct from validate?**~~ **Closed** — one
  button. [phase-b/32](../constitution/specs/phase-b/32-guided-connect-experience/spec-plan.md) VD9:
  validate is the only path to `active`, so a second affordance would either duplicate it or imply a
  check that does not change state.
- ~~**Q7 — Cloud Shell / console deep links?**~~ **Closed, rejected for now** —
  [ADR 0082](../decisions/0082-the-connect-flow-is-a-durable-delegable-server-side-record.md) §4: the
  customer must always be able to read what they are about to run, before running it, without asking
  us. A link that displays before executing could revisit this; one that executes cannot.
- ~~**Q8 — can the customer paste local CLI output back for diagnosis?**~~ **Closed** —
  [ADR 0086](../decisions/0086-customer-pasted-cli-output-is-a-session-only-diagnostic-input.md):
  yes, an optional field on T1, held in memory for that remediation session and never persisted
  (no row, no log, no evidence entry). Scrubbed of obvious secret-shaped strings before it reaches
  the model; still text-in/explanation-out — grants the pass no new capability beyond ADR 0083's
  three tiers. **Not built in R15 `tasks/01`** — the field needs the paste-back UI plus a scrubbing
  boundary (a security surface, like `tasks/02`'s redaction), and `RemediationInput` stays exactly
  ADR 0083 §2's six fields until then. Lands in `tasks/02` or a follow-up.

---

## 8. Traps — what a redesign gets wrong by default

Collected because we, or the specification, got each of these wrong once.

1. **Making the three clouds symmetric.** Every asymmetry in §4 is load-bearing.
2. **Rendering `checked: false` as a pass or a failure.** It is the good outcome.
3. **Filing the write-capable warning into a collapsed "warnings" section.** It rides on a green
   `active` badge, on the one grant where the read-and-propose guarantee
   ([ADR 0057](../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md))
   is actually void.
4. **Presenting a first failing validate as final.** ~45–90 seconds of propagation.
5. **Re-minting an audience on re-entry.** It invalidates the stack the customer already deployed.
6. **Adding a scheduled re-validation.** A "re-check daily" convenience looks entirely reasonable in
   a diff and is exactly the poller
   [ADR 0068](../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
   forbids. Validation is on connect and on first use within a run — never a sweep.
7. **Blocking an over-privileged grant.** It activates, with a warning. Their IAM, their call.
8. **Offering an Azure consent link,** or declaring a Graph permission to make one render.
9. **Implying we run the artifact.** The copy must be explicit that the admin runs it in their own
   console and that we hold no credential.
10. **Saying "disconnected" without naming the customer-side revocation.**
11. **Offering a field the backend silently discards** — the AWS region is the live example. Better
    to state the limitation than to collect a value that goes nowhere.
12. **Assuming a stable set of check names.** Iterate the array (§3).
13. **Treating any `403` as a permission denial.** `SERVICE_DISABLED` is a one-command fix, and it is
    not evidence of least privilege (§6 item 5).
14. **Letting a customer-facing string drift into a security-relevant claim.** The AWS role name was
    very nearly shipped as `VyomGridReadOnlyAccessRole` — cosmetic, and it would have put the exact
    string a security reviewer greps for into every customer's account. It is now
    `VyomGridFederatedReadRole-<first 8 chars of external_id>` (per-grant, ADR 0084 §1). Names in
    artifacts the customer keeps are part of the security story, and any change to this base string is
    an ADR.
15. **Implying a cloud grant requires hosted execution.** A grant and `execution_mode` are
    **independent axes**: an org may run its code locally and still hold a hosted cloud grant. Never
    gate one on the other in copy or in logic. *(2026-09-17: `execution_mode` itself is removed by
    [ADR 0149](../decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) — unit R19; until then this rule stands.)*

---

## 9. What is still not proven

- **`observability_read` has never run live on Azure** — the test tenant has no Log Analytics
  workspace, so only `infra_read` was exercised end to end there.
- **The Postgres backend is unexercised for migration `0032`**, and it is worse than "untested":
  a **fresh Postgres `alembic upgrade head` is known to fail** at `0016_run_cost_and_prompt_telemetry`,
  because `alembic_version.version_num` is `VARCHAR(32)` and four revision ids are 33–34 characters.
  That defect predates this unit and is unrelated to it, but it means no Postgres deployment can
  currently reach `0032` from scratch at all. Production runs SQLite and is unaffected. Anyone
  planning a Postgres deployment needs to fix that first; it needs its own decision.
- **The panel has never been opened in a browser against a live org.** It is verified by route tests
  and source-level assertions, and `npm run build` exits 0 — there is no frontend test runner in
  this repo, so nothing proves the rendered tree. A first real walkthrough is likely to find
  presentation problems this file cannot predict; **add what it finds here.** As of unit R14
  `tasks/03` (2026-09-04) this now covers three unwalked surfaces: the guided connect flow + the
  pre-flight question (`tasks/01`), the delegated-link flow end to end — admin issues, a second
  person with no account opens it, runs the artifact, pastes back, validates, admin sees "opened"
  then "connected" (`tasks/02`), and the evidence panel's three renders — a `permission_denied`
  verified boundary, a `service_disabled` inconclusive note, and the over-privilege banner beside
  the badge (`tasks/03`).
- **The evidence panel's "refused read" path has thin real inputs today.** The connect-time
  validator probes only the scopes a grant *did* request, so on a healthy least-privilege grant
  there is no stored denial to render as a verified boundary — the negative control rests on the
  not-requested-scope list (derived from the grant's own closed scope set) and on the `checked:false`
  least-privilege checks. A deliberate stored negative-control probe is the R13-shaped follow-up in
  §6 item 5.
