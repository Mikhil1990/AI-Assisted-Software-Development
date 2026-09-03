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

`Settings → Connect cloud` (`agent_monitoring/frontend/src/pages/Settings.tsx`:
`ConnectCloudSection` → one `CloudGrantCard` per cloud). Admin-only mutation; **members see state
and no controls**. All three clouds are live and were each verified against a real third-party
account with a negative control.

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
- No CloudFormation quick-create link (undecided, §7 Q1).
- No evidence panel showing what the grant *cannot* read (AWS F12 — the most persuasive thing we
  have, and still unbuilt).
- No detection of a partially-run GCP script, which leaves orphaned resources nothing cleans up
  (GCP §6.7).
- No `SERVICE_DISABLED` vs `PERMISSION_DENIED` classification — the API returns Google's prose
  (GCP §6.5).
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

**⚠️ The validate result is not persisted.** `set_org_cloud_grant_validation` writes exactly three
things: `status`, `last_error`, `last_validated_at`. **`checks`, `warnings` and
`write_capable_roles` exist only in that one HTTP response.**

The consequence is sharp, and it partially defeats the decision it was built to serve: an
over-privileged grant comes back `active` with a `WRITE ACCESS GRANTED` banner — and **after a page
refresh it is an ordinary green "connected" row with no warning anywhere**. The customer sees the
one message that matters most exactly once, and only if they were looking. Fixing this needs a
backend change (a column or a stored JSON blob); it is the highest-value item in §6 and it is not
UI work.

Other properties of the response:

| Property | What to do with it |
|---|---|
| **`checked: false` is a third state** | Neither a pass nor a failure: *"not verifiable from here, and no role was widened to make it verifiable."* On a **correctly least-privileged** grant this is the expected outcome, because the check needs an IAM read the closed role list deliberately does not request. Both live validate responses carried one. Render three states, never two — green overstates what was checked, red sends admins to fix a non-problem. The inversion is worth saying out loud: **`checked: true` on the pinning and least-privilege checks means the role is over-privileged.** |
| **`write_capable_roles` is Azure-only** | It appears exactly once in `cloud_credentials.py`, in `validate_azure_grant`. On AWS and GCP the over-privilege signal is **prose in `warnings`** and nothing else. A UI keyed only on the structured field will silently show no warning for an AWS role carrying `ReadOnlyAccess` or a GCP service account carrying `roles/viewer`. Handle both. |
| **Check *names* are not stable across clouds** | The reads are `read:<scope>` everywhere, and `exchange` and `least_privilege` are common — but the pinning check is `trust_policy_bound_to_this_grant` on AWS, `provider_bound_to_this_grant` on GCP, and `scoped_to_resource_group` on Azure. Do not key layout or copy on an assumed set of four names; iterate the array. |
| **A failing validate is often just too early** | IAM/ARM propagation runs ~45–90 seconds. Present a first failure as provisional with a *Try again*, and hold the remediation guidance until a second failure. A clean `least_privilege` seconds after assignment is likewise not yet evidence. |
| **The grant still activates when over-privileged** | VD5(d). The customer's own IAM is the authority on what they choose to grant. Never block on this. |

### `GET …/cloud-grants/{cloud}/template`

Three genuinely different shapes — `template` (AWS CloudFormation JSON), `gcloud` + `terraform`
(GCP), `commands` (Azure shell). **The Azure response also carries a `consent_url` key that must
never be surfaced on any screen** — see §4.

### A failure class the response does not name: the API isn't enabled

On GCP especially, a `403` is **not automatically a permission denial**. The live run hit
`SERVICE_DISABLED` — *"IAM Service Account Credentials API has not been used in project … or it is
disabled"* — which is a **one-command fix** (`gcloud services enable …`), not a scope problem, and
should never be rendered with the same words as `PERMISSION_DENIED` (which means the script did not
fully run, or the scope was not granted).

The root cause is worth knowing because it recurs: `iamcredentials.googleapis.com` belongs to the
**exchange**, not to any feature scope, so a scope-derived API list could never have implied it. It
is now always emitted regardless of scope. Any future API we depend on for the *mechanism* rather
than for a *feature* has the same shape.

### The audit trail is a feature — surface it

Underused today, and it is the strongest possible answer to "how do we know what you actually did?"

- **AWS** — the grant's `external_id` qualifies the STS session name, so the customer's **CloudTrail
  shows exactly which grant each call ran under**, as an assumed-role identity like
  `…/VyomGridFederatedReadRole/vyomgrid-<external-id-prefix>`. Every call we make is attributable to
  a specific grant in *their* logs, with no cooperation from us.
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
policy showing a single `principal://…/subject/org:<uuid>` member with no `principalSet`. Capturing
or echoing that back in the panel would prove least privilege at connect time, before any validate
runs.

The strongest artifact we have is the **negative control** — on an `infra_read` grant, a logs read
returns `AccessDenied`. Security posture a customer can verify beats posture they have to believe.
Showing it in-product is unbuilt (AWS F12) and is the most differentiating item in §6.

---

## 6. Ranked: what would most improve the experience next

Re-ranked at the close of R12, given what the panel now does. **The top three are not UI work** —
they are backend gaps a redesign cannot paper over, and pretending otherwise is how they stay open.

1. **Persist the validate result.** Today `checks`/`warnings`/`write_capable_roles` vanish on
   reload, so an over-privileged grant looks perfectly healthy one refresh later. This is the single
   change with the largest effect on whether VD5(d) means anything in practice.
2. **Stop writing `invalid` for *our* failures** (AWS F5). A missing SDK on our side, an unreachable
   STS, or an unhandled exception in our own process currently persists `status: invalid` onto the
   customer's grant — defaming a configuration that was correct and sending them to re-check work
   that was fine. This actually happened on the first live AWS validate. Open question: is a
   distinct `check_failed` state warranted, or does it stay `pending`?
3. **Decide the AWS name collision** (F4) **before an external customer connects.** The IAM role and
   stack names are fixed, so two orgs connecting the *same* AWS account collide with `AlreadyExists`
   and CloudFormation rolls the stack back with no signal the customer can act on.
   [ADR 0067](../decisions/0067-each-team-is-its-own-org-there-are-no-sub-orgs.md) — each team is
   its own org — makes this likely, not hypothetical. The names appear in every customer-facing
   artifact and in the CloudTrail identity shape, so this is cheap now and near-impossible later.
   **Wants an ADR.**
4. **Add the AWS region** (F7). It is read from an `org_runtime_config` key **that does not exist**,
   so it always falls through to `us-east-1`; a customer running entirely in `eu-west-1` gets a
   correct grant that validates against an empty region. Needs a migration, a form field, and
   "checked in `eu-west-1`" in the result. A silent continental default is not acceptable in a
   security-adjacent flow.
5. **The evidence panel, including the negative control** (F12). The differentiator — but build it
   carefully, because **not every denial is evidence**. On the live GCP run, Error Reporting also
   returned `403`, with `SERVICE_DISABLED`: that failure mode is *identical for an over-privileged
   account*, so it proves nothing about permissions and was deliberately reported as inconclusive.
   Only the Cloud Logging `PERMISSION_DENIED` was proof. An evidence panel that renders a
   `SERVICE_DISABLED` denial as "look, we can't read your logs" would be making a false security
   claim in the customer's own UI — the worst possible place for one. Classify before you display.
6. **Machine-readable failure classification** — at minimum `SERVICE_DISABLED` vs
   `PERMISSION_DENIED` on GCP, so the UI can offer the exact one-line `gcloud services enable …` fix
   instead of regex-matching Google's prose (GCP §6.5).
7. **Scope changes on an active grant** (F9). Today the panel does not offer them at all, which is
   honest but a dead end. Whatever the UI does, it must make clear the deployed role does not change
   until the artifact is re-run — and probably drop the grant back to `pending`.
8. **Partial-run detection or an idempotent GCP script** (GCP §6.7). The script is not idempotent
   and re-running it errors on already-exists.
9. **CloudFormation quick-create link** (F3) — by far the best AWS experience, blocked on Q1 below.
10. **Cross-check the GCP paste-back values against each other.** The provider carries the project
    *number* and the email carries the project *id*; `gcp_project_hint()` already does the
    derivation. Detectable instantly, with no API call.

---

## 7. Open decisions that block specific improvements

None of these are decided. Each is product-shaped; if one is answered it belongs in an ADR or the
spec's *Verified Decisions*, not in this file.

- **Q1 — can the AWS template be served at a URL the console can fetch?** Required for quick-create.
  The template embeds the grant's opaque audience, so a public permanent URL leaks the isolation
  control's value into a third party's fetch logs. Options: a short-lived signed URL, an
  unguessable one-time path, or drop quick-create and keep upload-from-file.
- **Q2 — do the AWS role and stack names get per-grant suffixes?** (§6 item 3.)
- **Q3 — is `pending` right after an *our-side* validate failure, or is `check_failed` warranted?**
- **Q4 — should widening scopes on an `active` grant auto-demote it to `pending`?**
- **Q5 — does GCP paste-back accept the raw `echo` block and parse both values out, rather than two
  fields?**
- **Q6 — is there a "test connection" affordance distinct from validate**, given validate is the
  only thing that may set `active`, or is one button correct?
- **Q7 — Cloud Shell / console deep links:** worth it, or do they undermine the customer's ability
  to read what they are about to run before running it?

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
    `VyomGridFederatedReadRole`. Names in artifacts the customer keeps are part of the security story.
15. **Implying a cloud grant requires hosted execution.** A grant and `execution_mode` are
    **independent axes**: an org may run its code locally and still hold a hosted cloud grant. Never
    gate one on the other in copy or in logic.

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
  presentation problems this file cannot predict; **add what it finds here.**
