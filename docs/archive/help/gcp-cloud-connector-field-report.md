# GCP cloud connector — field report, 2026-09-03

> **Superseded as a to-do list, 2026-09-03.** `tasks/05` is built and unit R12 is closed, so the
> UI recommendations below are a *record of what was asked for*, not an outstanding worklist —
> some shipped, some were deliberately not built, and some turned out to be backend gaps. For
> what the panel does today, what the API actually returns, and what to improve next, read
> **[connector-experience-playbook.md](../../roadmap/connector-experience-playbook.md)** first. The evidence
> below is still the source of truth for *why* each recommendation exists.


**What this is.** A record of the *first end-to-end run* of the GCP customer-cloud-grant flow
(unit R12, spec [phase-b/30](../constitution/specs/phase-b/30-customer-granted-cloud-access/spec-plan.md)
`tasks/03`), against a real, newly created GCP project. It captures every step that was actually
taken — in the GCP Console and Cloud Shell, in a local terminal, and against the deployed app — the
two real defects the run exposed, and an assessment of where the flow is rough.

**Why it exists.** The whole flow ran *by hand* this session, through the API and a shell. The
self-serve **Settings → Connect cloud** panel is `tasks/05` and is not built. This document is the
primary evidence for designing it: every manual step below is a step a customer will otherwise have
to take themselves, and every failure below is one they will otherwise hit.

**What this is not.** It is **not** customer-facing and it is **not** the instructions to follow.
[`onboarding.md`](onboarding.md) is the customer document, and its GCP section is *generated* from
`agent_core/cloud_credentials.py::render_gcp_grant_template` so it cannot drift from what the
product emits. This file is an internal engineering field report, placed in `docs/help/` alongside
it by request. It is dated and is not maintained — read it as a snapshot, and trust the code and
`onboarding.md` over it wherever they disagree.

**Not a decision record.** The recommendations in §6–§7 are *recommendations*, deliberately.
`tasks/05` has its own Mode A; nothing here closes a decision, and §8 lists what is still open.

---

## 1. The system under test

| | |
|---|---|
| Hosted app | `https://app.vyomgrid.com` (Azure App Service `vyomgrid-dashboard`, `rg-vyomgrid-prod`) |
| Org | `21fb7204-78dc-4a5f-bee7-bcc75bfee683` |
| Issuer | `https://app.vyomgrid.com`, signing key id `k20260903` (private key in Key Vault `vyomgriddashboardkv`, reachable by the App Service managed identity **only**) |
| GCP project | `centered-song-507523-d3` (project **number** `542514671937`) — created fresh for this run |
| Scope granted | `infra_read` **only**, deliberately — see §5.1 |
| Code state | `tasks/03` complete, `464 passed`, **uncommitted and undeployed** at time of writing |

**Live resources that still exist** (nothing here was torn down):

- One `gcp` cloud grant on the org — audience `d1eaa214…9748`, external id `a2714f82…ee0b`,
  `status: pending`. Removable with `DELETE /api/orgs/{org_id}/cloud-grants/gcp`.
- In the GCP project: workload identity pool `vyomgrid`, OIDC provider `vyomgrid-oidc`, service
  account `vyomgrid-federated-read@centered-song-507523-d3.iam.gserviceaccount.com`, one project
  binding (`roles/cloudasset.viewer`), one service-account binding
  (`roles/iam.workloadIdentityUser`, single subject). APIs enabled: `cloudasset.googleapis.com`,
  `iamcredentials.googleapis.com`.

> The org-admin PAT used for the API calls was pasted into the session transcript and **should be
> rotated.** The same was true of the `tasks/02` AWS run. This recurs every time the flow is driven
> by hand and is itself an argument for the UI (§6).

---

## 2. Chronology — what actually happened, in order

### 2.1 Create the grant record (local terminal → deployed API)

The grant **must exist before the script can be generated**, because the script bakes in an opaque
audience that is minted server-side at creation. This ordering is not incidental; see §5.2.

```bash
curl -X POST -H "Authorization: Bearer $PAT" -H "Content-Type: application/json" \
  -d '{"cloud":"gcp","feature_scopes":["infra_read"]}' \
  https://app.vyomgrid.com/api/orgs/21fb7204-.../cloud-grants
```

→ `HTTP 201`, `status: "pending"`, `audience: "d1eaa21409a2aa08c18e880a9bbc1e8a58d1659e9a939748"`,
`external_id: "a2714f82b3c94fe573ce25047e83c5272cff7f0325e0ee0b"`, both per-cloud GCP fields `null`.

### 2.2 Render the script (local terminal)

The deployed app still returned `501` for GCP at this point — `tasks/03` was written but not
deployed — so the script was rendered locally from the *same* function the route calls:

```python
render_gcp_grant_template(
    issuer_url="https://app.vyomgrid.com",
    audience="d1eaa214...9748",
    subject="org:21fb7204-78dc-4a5f-bee7-bcc75bfee683",
    feature_scopes=["infra_read"],
    project_id="centered-song-507523-d3",
)
```

### 2.3 Run it (GCP Cloud Shell, by the customer/user)

Pasted into Cloud Shell for the project. Real output:

```
Operation "operations/acat.p2-542514671937-..." finished successfully.
Created workload identity pool [vyomgrid].
Created workload identity pool provider [vyomgrid-oidc].
Created service account [vyomgrid-federated-read].
Updated IAM policy for project [centered-song-507523-d3].
bindings:
- members:
  - serviceAccount:vyomgrid-federated-read@centered-song-507523-d3.iam.gserviceaccount.com
  role: roles/cloudasset.viewer
- members:
  - user:<the admin>
  role: roles/owner
Updated IAM policy for serviceAccount [vyomgrid-federated-read@...].
bindings:
- members:
  - principal://iam.googleapis.com/projects/542514671937/locations/global/workloadIdentityPools/vyomgrid/subject/org:21fb7204-78dc-4a5f-bee7-bcc75bfee683
  role: roles/iam.workloadIdentityUser
Workload Identity provider: projects/542514671937/locations/global/workloadIdentityPools/vyomgrid/providers/vyomgrid-oidc
Service account:            vyomgrid-federated-read@centered-song-507523-d3.iam.gserviceaccount.com
```

**Two things this output independently corroborates**, without trusting our own validator:

- The service account holds `roles/cloudasset.viewer` **and nothing else**. (`roles/owner` in that
  listing belongs to the human admin, not to us.)
- The impersonation binding names **one** `principal://…/subject/org:<org id>` — not a
  `principalSet://…/*` over the whole pool.

### 2.4 Paste the two values back (local terminal → deployed API)

```bash
curl -X PATCH ... -d '{"gcp_workload_identity_provider":"projects/542514671937/.../providers/vyomgrid-oidc",
                       "gcp_service_account_email":"vyomgrid-federated-read@....iam.gserviceaccount.com"}' \
  https://app.vyomgrid.com/api/orgs/.../cloud-grants/gcp
```

→ `HTTP 200`. Status stayed `pending` — correct: **only a passing validate sets `active`** (VD4).

### 2.5 First live exchange attempt (App Service shell) — FAILED at impersonation

Minting a production assertion requires the issuer's private key, which lives only in Key Vault and
is readable only by the App Service's managed identity. So the exchange was driven from a shell on
the App Service itself, using **stdlib `urllib` only** — the deployed image has no GCP SDKs, and the
exchange is plain HTTP anyway.

```
KIDS: ['k20260903']  ISS: https://app.vyomgrid.com

[0] assertion claims: {"iss": "https://app.vyomgrid.com",
                       "sub": "org:21fb7204-78dc-4a5f-bee7-bcc75bfee683",
                       "aud": "d1eaa21409a2aa08c18e880a9bbc1e8a58d1659e9a939748", ...}

[1] STS token exchange -> sts.googleapis.com
    HTTP 200   { "access_token": "ya29.d.c0AZ4bNpY..." }

[2] impersonate the service account -> iamcredentials.googleapis.com
    HTTP 403   "IAM Service Account Credentials API has not been used in project 542514671937
                before or it is disabled."
```

**The hard half already worked.** GCP STS fetched our public JWKS anonymously from outside, verified
the signature, and matched the token against the provider's `--allowed-audiences` and attribute
condition. Failure was at the *next* hop. Root cause and fix: §4.1.

### 2.6 Second attempt, after enabling the API — ALL PASSED

```
[1] STS token exchange            HTTP 200
[2] impersonate the SA            HTTP 200   expireTime: 2026-09-03T01:22:03Z
[3] REAL READ — Cloud Asset       HTTP 200
    { "readTime": "2026-09-03T00:22:02Z",
      "assets": [ { "name": "//cloudbilling.googleapis.com/projects/centered-song-507523-d3/billingInfo",
                    "assetType": "cloudbilling.googleapis.com/ProjectBillingInfo", ... } ] }
[4] NEGATIVE CONTROL — Cloud Logging
    HTTP 403   { "message": "Permission denied for all log views", "status": "PERMISSION_DENIED" }
[5] second control — Error Reporting
    HTTP 403   { "message": "Error Reporting API has not been used in project ... or it is disabled." }
```

`expireTime` is one hour out, inside the bound the adapter asserts. The read returned real assets.

**How to read the two controls — they are not equivalent, and this matters (§4.2).** `[4]` is the
proof: Cloud Logging's API is enabled by default on every GCP project, so a `403 PERMISSION_DENIED`
there is a genuine *permission* refusal — the grant really does carry only Cloud Asset read, and a
`roles/viewer` service account would have returned `200`. `[5]` is **inconclusive**: it failed with
`SERVICE_DISABLED`, which an over-privileged account would hit identically. It evidences nothing.

---

## 3. Manual steps, counted

Every one of these is a step the UI must either perform, guide, or eliminate.

| # | Step | Where | Who | Eliminable by UI? |
|---|---|---|---|---|
| 1 | Create GCP project, link billing | GCP Console | customer | No — prerequisite, but **checkable** |
| 2 | `POST /cloud-grants` to mint the audience | API | us | **Yes** — the panel does it |
| 3 | Fetch/render the script | API | us | **Yes** — `GET …/template` |
| 4 | Fill in `PROJECT_ID` | text editor | customer | **Yes** — ask for it in the form first |
| 5 | Paste + run in Cloud Shell | Cloud Shell | customer | No — but can be one copy button |
| 6 | Copy 2 output values back | Cloud Shell → app | customer | Partly — see §6.3 |
| 7 | `PATCH` the grant | API | us | **Yes** — the panel does it |
| 8 | Validate | API | us | **Yes** — a button |
| 9 | Enable a missing API and retry | GCP Console | customer | **Mostly** — now fixed in the template (§4.1) |

Steps 2, 3, 7 and 8 were all raw `curl` this session. They are pure UI work with no open design
question. Steps 5 and 6 are the irreducible customer actions — the *entire* point of the design is
that the trust is created in the customer's own project by the customer, so a step there is a
feature, not friction to engineer away.

---

## 4. The two real defects this run exposed

### 4.1 `iamcredentials.googleapis.com` was never enabled — **fixed this session**

The generated script enabled only the APIs implied by the granted *feature scopes*
(`cloudasset.googleapis.com` for `infra_read`). But impersonation belongs to the **exchange**, not
to any feature — it is how the federated principal becomes the service account — so **no scope
implies it**, and a scope-derived list could never have produced it.

Result: the exchange succeeded and impersonation failed with a `403` that reads like a permission
problem but is not one.

Fixed with a separate constant folded into `gcp_required_apis`:

```python
GCP_ALWAYS_REQUIRED_APIS = ("iamcredentials.googleapis.com",)
```

and pinned by `test_every_gcp_template_enables_iam_credentials_whatever_the_scope`, parameterized
over every scope combination so a future scope refactor cannot silently drop it.

**This was only findable by running it.** Every unit test passed before and after; the template was
internally consistent and simply incomplete against reality. It is the strongest argument in this
document for keeping a live leg in the task definition rather than stopping at stub verification.

### 4.2 A `403` is not automatically a permission denial

Google returns `403` for **both** `PERMISSION_DENIED` and `SERVICE_DISABLED`. They mean opposite
things for our purposes:

| | Meaning | What the customer must do |
|---|---|---|
| `PERMISSION_DENIED` | the role genuinely does not grant this | grant the scope, or nothing — often correct |
| `SERVICE_DISABLED` | the API is switched off in the project | run one `gcloud services enable` |

`validate_gcp_grant` currently surfaces Google's raw message in `last_error`, which *is* actionable
(Google's `SERVICE_DISABLED` text names the API and links the console page). But it does not
**distinguish** the two, so the UI cannot render them differently, and a customer reading "403" on
a validate failure has to parse English to know whether they have a permissions problem or a
one-command fix. See §6.5.

### 4.3 (Related, found while reconciling docs) `onboarding.md` recommended `roles/viewer`

The customer-facing GCP section told customers to grant `roles/viewer` — the exact broad read-all
[ADR 0078](../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
§5 rejects — and also named `roles/clouderrorreporting.viewer`, which is not a real role. The same
defect had already been caught and fixed in the AWS section during `tasks/02`.

Fixed by **generating** that section from `render_gcp_grant_template` instead of writing it by hand,
so it now cannot drift from what the product emits. The same over-permission was present in
`cloud_deployment/README.md § Track C` and was corrected there too.

**The pattern is worth naming**: every hand-written copy of a permission list has drifted toward
over-permission, in both clouds, independently. Least privilege survives in generated artifacts and
decays in prose.

---

## 5. Design properties that held up, and must not be lost

These are the things the UI must preserve. They were verified live and are cheap to break.

### 5.1 Least privilege is real, and provable

The grant was deliberately created with `infra_read` **only** so that a negative control would mean
something. It did: Cloud Logging refused with `PERMISSION_DENIED`. A UI that defaults every checkbox
to ticked would make this property untestable and untrue in practice. **Default the scope
checkboxes to off, and make the customer choose.**

### 5.2 The audience is minted server-side, and the ordering follows from it

The opaque audience is generated at grant creation and is baked into *both* `--allowed-audiences`
and the provider's attribute condition. It is never derived from `org_id` or anything guessable — a
predictable audience reopens the confused-deputy problem (VD6). Consequence: **the grant record must
exist before the script can be shown.** A UI that displays a script before creating the grant is
either showing a placeholder or has broken the isolation control.

### 5.3 `pending` → `active` only through a passing validate

The grant sat at `pending` from creation until a live validate. It was **not** set to `active` by
hand this session even though the exchange had been proven manually — doing so would defeat the
invariant. The UI must never offer a "mark as connected" affordance.

### 5.4 Nothing we hold is a credential

At no point did a GCP key exist. The grant row holds a provider resource name and a service-account
email — both public identifiers. The only secret in the system is *our own* issuer signing key,
which stayed in Key Vault throughout.

### 5.5 Revocation is unilateral and needs nothing from us

Deleting the pool and the service account in the customer's project revokes access immediately.
`DELETE …/cloud-grants/gcp` only forgets our record — it revokes nothing. The UI must say this
plainly on the disconnect action, or customers will believe they have revoked when they have not.

---

## 6. Assessment — where the flow is rough, and what the UI should do

Ordered by how much pain each caused in this run.

### 6.1 The two-phase handshake is the core UX problem

The flow is inherently: *we mint → they run → they paste back → we verify*. Four hops with a context
switch to another vendor's console in the middle. The panel should be an explicit **stepper with
persistent state**, because the customer will leave and come back:

```
[1] Choose scopes  →  [2] Run the script  →  [3] Paste back  →  [4] Verify
      (creates the grant, pending)              (PATCH)          (validate → active)
```

The grant row already models this — `pending` with null per-cloud fields is step 2; `pending` with
fields populated is step 3; `active` is done; `invalid` is step 4 failed. **No new state is needed**,
and the panel should read its step from the grant rather than from local UI state.

### 6.2 Ask for the project ID *before* rendering the script

The script has a `PROJECT_ID="…"` line the customer must edit. This session that meant "open a text
editor, change one line, then paste". The panel should collect the project ID in step 1 and render
it into the script — the renderer already takes `project_id`. One less place to get it wrong, and it
lets the panel pre-check §6.4.

### 6.3 Paste-back is two long opaque strings — validate them client-side

The provider resource name is ~100 characters and the service-account email ~60. A typo produces a
failure at validate time, several minutes later, with a message from Google. Cheap mitigations:

- Format-validate both fields before enabling the button (the provider matches
  `projects/<digits>/locations/global/workloadIdentityPools/<id>/providers/<id>`; the email matches
  `<id>@<project>.iam.gserviceaccount.com`).
- **Cross-check them against each other and against the project ID already collected** — the email's
  domain carries the project id, and the provider carries the project number. A mismatch is
  detectable instantly, with no API call. `gcp_project_hint()` already does this derivation.
- Consider accepting the raw `echo` output and parsing both values out of it, rather than two fields.

### 6.4 Prerequisite checks the panel can do before anything else

Both would have saved a round trip this session:

- **Billing linked.** `gcloud services enable` fails outright without it. The customer discovers this
  only when the script errors.
- **The customer can manage IAM in the project.** Otherwise step 2 fails halfway, leaving a partial
  pool with no service account — a messy state nothing currently cleans up.

Neither is checkable by us before the trust exists (we have no access yet, by design), so these have
to be **stated as prerequisites in step 1**, not discovered in step 2.

### 6.5 Render `SERVICE_DISABLED` differently from `PERMISSION_DENIED`

Per §4.2. A validate failure caused by a disabled API is a one-command fix and should be rendered as
such — ideally with the exact `gcloud services enable …` line and a copy button. A genuine
`PERMISSION_DENIED` means the script did not fully run, or the scope was not granted, and needs
different words. This likely wants a small classification step in `validate_gcp_grant` so the API
returns a machine-readable reason rather than the UI regex-matching Google's prose.

### 6.6 Surface the validate result honestly, including `checked: false`

VD5(c) and (d) report `checked: false` on a correct least-privilege grant, because they need
permissions the closed role list deliberately does not grant. That is the **expected, good** outcome
and it will read like a failure in any naive UI. `onboarding.md` now explains this; the panel needs
to as well, and must not render an amber warning triangle next to the healthy case.

### 6.7 A partial run leaves orphans, and nothing detects them

If the script fails midway (as it effectively did this session), the customer's project holds a pool
and provider but perhaps no service account, and our grant row is still `pending` with null fields.
Nothing on either side notices. The script is *not* idempotent — re-running it errors on
already-exists. Worth deciding: make the script idempotent (`|| true`, or `describe`-then-create), or
have the panel detect and explain the partial state.

### 6.8 Operational notes, for whoever next drives this by hand

Not UI issues, but they cost real time this session and are not written down anywhere else:

- **An App Service SSH shell does not inherit the app settings** — only PID 1 has them. Load
  `/proc/1/environ` first. (Also true for the `tasks/02` AWS run.)
- **`az` is not on the container's `PATH`.**
- The Azure **Portal SSH** works where `az webapp ssh` may not be available to you.
- Paste multi-line Python into a browser terminal as **base64**, not as a heredoc — the browser
  terminal mangles indentation, and Python is indentation-sensitive.
- The subject contains a colon (`org:<uuid>`) inside a `principal://…/subject/` path. It works
  unencoded — confirmed live — but anything that URL-encodes it will break the binding.

---

## 7. What is still not proven

Stated plainly so nobody reads this document as "GCP is done":

- **The hosted `POST …/cloud-grants/gcp/validate` route has never run in production.** The image
  needs `--extra gcp-mgmt --extra gcp-observability`, added to the `Dockerfile` in this change but
  **not committed or deployed**. Every assertion that route makes was verified by hand (§2.6) and by
  route tests with the SDK boundary stubbed — but the deployed route itself is unexercised.
- **The production `gcp` grant is therefore still `pending`.** Correctly (§5.3).
- **`observability_read` has never been exercised live** — this run granted `infra_read` only. The
  Error Reporting and Cloud Logging probes in `validate_gcp_grant` are stub-verified only.
- **The `google.auth` `identity_pool` path itself was not exercised live.** The live run used raw
  HTTP; the adapter's actual SDK code path is covered by tests with a stubbed `google.auth`. The two
  agree on the wire format, but that is an inference, not an observation.
- **No Postgres.** No migration in `tasks/03`; production runs SQLite.

---

## 8. Open questions for `tasks/05` Mode A

None of these are decided here.

1. Does the panel show the `gcloud` script, the Terraform, or both — and if both, how does it stop a
   customer running both?
2. Idempotent script vs. partial-state detection (§6.7)?
3. Does `validate_gcp_grant` gain a machine-readable failure classification (§6.5), or does the UI
   interpret Google's prose?
4. Should paste-back accept the raw `echo` block and parse it, rather than two fields (§6.3)?
5. Is there a "test connection" affordance distinct from validate, given validate is the only thing
   that may set `active` (§5.3) — or is one button correct?
6. Cloud Shell deep-linking: GCP supports an "Open in Cloud Shell" URL. Worth it, or does it
   undermine the customer's ability to read what they are about to run?

---

## 9. Appendix — the exact artifacts

```
org             21fb7204-78dc-4a5f-bee7-bcc75bfee683
subject         org:21fb7204-78dc-4a5f-bee7-bcc75bfee683
audience        d1eaa21409a2aa08c18e880a9bbc1e8a58d1659e9a939748
external_id     a2714f82b3c94fe573ce25047e83c5272cff7f0325e0ee0b
issuer          https://app.vyomgrid.com     (kid k20260903)

project id      centered-song-507523-d3
project number  542514671937
pool            vyomgrid
provider        projects/542514671937/locations/global/workloadIdentityPools/vyomgrid/providers/vyomgrid-oidc
service account vyomgrid-federated-read@centered-song-507523-d3.iam.gserviceaccount.com
roles           roles/cloudasset.viewer  (project)
                roles/iam.workloadIdentityUser  (on the SA, single subject)
APIs enabled    cloudasset.googleapis.com, iamcredentials.googleapis.com

attribute condition
  assertion.aud == '<audience>' && assertion.sub == 'org:<org id>'
attribute mapping
  google.subject = assertion.sub
```

**Related:** [`onboarding.md`](onboarding.md) (customer-facing, generated) ·
[spec phase-b/30](../constitution/specs/phase-b/30-customer-granted-cloud-access/spec-plan.md) ·
[ADR 0078](../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
(federated, credential-free) ·
[ADR 0079](../decisions/0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md)
(the credential seam) · the `tasks/03` entry in
[`../status/phase-b-implementation-log.md`](../status/phase-b-implementation-log.md).
