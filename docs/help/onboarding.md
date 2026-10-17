# Security & cloud reference

> **Audience:** security reviewers, and whoever creates cloud access for your organization.
> **Platform:** VyomGrid (`https://app.vyomgrid.com`). **Classification:** public / customer-facing.
>
> **Setting up for the first time?** Follow [Getting started](connect-your-repo-and-cloud.md) —
> sign-in, connecting code, connecting a cloud and confirming your product are all there. This page
> is the detail behind it: what leaves your boundary, exactly what each connection may do, how to
> check our calls in your own logs, and how to revoke.
>
> Everything here describes what the product does today. **Supabase and other log sources are not
> yet connectable** from the app.

---

## 1. What leaves your boundary

VyomGrid's agents read your code and, if you connect one, your cloud configuration — and they
propose. **They never apply a change.** Every decision is signed by a named person in a signed-in
browser.

| Data | What happens to it | Stored by VyomGrid? |
|---|---|---|
| **Source code** | Each read works in a temporary sandbox that is wiped afterwards. To make reads faster we keep the repository's git objects (its files and history, with no working copy and no credentials) for up to 24 hours | ⚠️ **Kept up to 24 hours**, deleted when you disconnect the repository |
| **Code map** (the structure worked out from your code) | Built in the sandbox during the read, deleted with the clone | ❌ **Not stored** |
| **Documentation files** | Copied word for word: text files (`.md`, `.mdx`, `.txt`, `.rst`, up to 1 MiB each) under `docs/`, `constitution/` and `incidents/` (not `archive/`), plus top-level README, CONTRIBUTING, CHANGELOG, AGENTS and CLAUDE files | ✅ **Stored** until you disconnect the repository |
| **Repo docs** (our own documentation of your code) | Written from your code during a read: what each folder does, entry points, contracts, workflows — text we write, each line linked to the file it came from. Never a copy of your code | ✅ **Stored** until you remove the repository |
| **Your answers, sign-offs and our drafted description of your product** | Written in the app | ✅ **Stored** — it is your product's record |
| **Secrets and keys** | Cloud access uses short-lived tokens exchanged at read time | ❌ **No customer credential stored** — no cloud or database password |
| **Cloud configuration** | Read with a short-lived federated token during a run | ❌ Held in memory during the run only |
| **Your application's data** | Never read | ❌ No access to your application databases |

We keep a read-only mirror of your repository's docs and our own documentation of its code — text we write, with file paths and the names of routes, classes and settings. We never store config values, secrets or `.env` files. All of this is deleted when you remove the repository.

A developer writing code keeps their own checkout on their own machine, as always — that copy was
never ours.

## 2. AI and data handling

- **Where your code goes during a run.** Code and context are sent to the commercial AI model APIs
  VyomGrid is configured with, for the length of a run, to draft descriptions and proposals.
  VyomGrid does not train any model on your code. Ask us for the current provider list if your
  review needs it.
- **Your data stays about structure.** The agents reason about code and configuration, never about
  records in your application's databases, which they cannot reach.
- **Running an untrusted test command.** When an agent runs a test command against a proposed
  change, it runs with a hard time limit, capped CPU and memory, and with credentials stripped from
  its environment.

### Access control

- **Sign-in** is through our identity provider (Auth0, OpenID Connect). There is no anonymous access.
- **Two org roles**, admin and member. Admin rights gate configuration only.
- **API tokens** are per person and bound to one organization. **A token can never approve, sign or
  decide** — those need a signed-in browser.
- **Every sign-off names a person.** Nothing an agent produces counts until a person with the right
  role signs it, and nothing merges or deploys on its own.

---

## 3. Repository access

Every repository is read the same way: VyomGrid's servers clone it into an isolated, unprivileged
sandbox, index it, and wipe the clone. The code hosts differ only in how read access is granted.

- **GitHub** — the VyomGrid GitHub App, installed on only the repositories you pick.
  - **Permissions:** repository contents (read) and metadata (read). No write access, no issues, no
    pull requests, no webhooks. We store the installation's number and nothing else.
  - **Each clone** uses a token GitHub issues for about an hour, limited to that one repository,
    handed to git only at clone time and never written to disk.
  - **Authorize** — the second GitHub screen — is used once to confirm the installation belongs to
    you, then thrown away.
- **GitLab, Azure DevOps and Bitbucket** — a read-only access token you store in your org's own
  secret store, under the name `gitlab-token`, `ado-pat` or `bitbucket-token`. We never hold it; it
  is read from your store at clone time.

**Several repositories in one product?** In the app, declare how many and connect them one by one
(see Getting started). For scripted setups, an org admin can also run the import from the
command line (`agent-cli import-product --org-id <your org id>`) or the API (`POST
/api/products/<product id>/import`). It never guesses a match between repositories: a conflicting
proposal stops and asks you, and re-running it on unchanged repositories writes nothing.

---

## 4. Cloud access

### The identity model

VyomGrid never asks you for a key. It proves who it is with a short-lived signed token, and your
cloud trusts that token only for your grant:

- **AWS and GCP** federate against our public OpenID Connect endpoint
  (`https://app.vyomgrid.com/.well-known/openid-configuration` and its `jwks.json`). Both are
  deliberately public: your cloud fetches them at each exchange.
- **Azure** uses a managed identity in VyomGrid's own tenant plus our application registered in your
  directory. It does not use the endpoint above.

Every access token lasts at most one hour.

### Connecting: the panel, or the API

**Settings → Cloud** is the recommended path: one card per cloud that asks what to read, hands you
the exact text to run in your console (behind **"show me exactly what this runs"**), takes the values
you paste back, and verifies. The hand-off link, for when someone else holds cloud access, is
described in Getting started; it can finish that one cloud connection and nothing else.

For scripted onboarding or several organizations at once, the same flow is an API. It needs an
org-admin token from **Settings → Advanced → API tokens**:

| Step | Call |
|---|---|
| Create the grant, ticking scopes | `POST /api/orgs/<org id>/cloud-grants` with `cloud` and `feature_scopes` |
| Get the text to run, rendered for that grant | `GET /api/orgs/<org id>/cloud-grants/<cloud>/template` |
| Paste back what your console produced | `PATCH /api/orgs/<org id>/cloud-grants/<cloud>` |
| Verify — the only thing that makes a grant usable | `POST /api/orgs/<org id>/cloud-grants/<cloud>/validate` |

**Always run the text the panel or the template call gives you** — it carries your grant's own
names and audience. A grant stays *pending* until validate passes; pasting values back is a claim,
never an activation.

### What the panel shows once a connection is live

- What the grant **cannot** do, from the stored validation result — nothing is re-probed when you
  open the page. Scopes you didn't grant are listed as *not requested; not readable*.
- A read your cloud actually **evaluated and refused** is shown as a **verified boundary**. A refusal
  that is really a disabled API is shown as **inconclusive**, because it proves nothing.
- An over-privileged grant carries a warning **beside the green badge**, on every load, until you
  narrow it.
- A pointer to your own audit trail (section 5), so you can see our calls in your records.

### AWS

A read-only IAM role, created by a CloudFormation template rendered for your grant (the panel also
offers a quick-create link that opens CloudFormation with it pre-loaded).

- **Trust is pinned to your grant.** The role trusts our endpoint only when **both** the token's
  audience and subject match your grant exactly — never a wildcard, which would let another
  customer's token in.
- **Per-grant name:** `VyomGridFederatedReadRole-<first 8 characters of your grant's id>`, so two
  organizations connecting one account never collide. Deploying needs the *"might create IAM
  resources with custom names"* acknowledgement (`CAPABILITY_NAMED_IAM` on the command line).
- **Inline least-privilege policy, no managed policy.** `ReadOnlyAccess`, `ViewOnlyAccess` and
  `SecurityAudit` are never used: they read data across every service. The exact actions are in the
  permission table in section 6.
- **Regions:** you choose them on the grant, and **there is no default** — a grant with no region
  can't be verified or read from. Each region is checked separately, and the grant activates once
  every scope has worked in at least one region, so one failing region doesn't hold the others back.

### GCP

A Workload Identity pool and provider trusting our endpoint, plus a read-only service account, in the
project you connect. Run the script in Cloud Shell; the project must have billing linked.

| Scope | Roles granted | APIs enabled |
|---|---|---|
| **Infrastructure read** | `roles/cloudasset.viewer` | Cloud Asset |
| **Observability read** | `roles/errorreporting.viewer`, `roles/logging.viewer` | Error Reporting, Cloud Logging |

The IAM Credentials API is also enabled, whichever scopes you tick, because it is how the
impersonation happens. **`roles/viewer` is refused** — it reads data across every service. There is
no pipeline scope on GCP. Tick one scope and the other's roles and APIs don't appear at all.

- **Names are per grant:** pool `vyomgrid-<8>`, provider `vyomgrid-oidc-<8>`, service account
  `vyomgrid-fed-read-<8>@<project>.iam.gserviceaccount.com`, where `<8>` is the first 8 characters
  of your grant's id.
- **The provider is pinned to your grant alone:** one allowed audience, and a condition matching
  **both** the token's audience and subject with equality — never a prefix, never a wildcard.
- **Impersonation admits one subject, not the pool:** the binding names a single
  `principal://…/subject/org:<your org id>`, never `principalSet://…/*`.
- **Finishing:** the script prints two lines — the provider's resource name and the service
  account's email. Paste both into the card; it cross-checks that they belong to the same project.
- **Just ran it and Connect fails?** Google Cloud takes a minute or two to spread permission changes.
  Wait, then verify again.

### Azure

Our application, registered in your directory, holding only the Azure roles you assign it. **There
is no secret and no certificate for it.** A per-customer audience doesn't exist on Azure, so you
won't be asked to paste one: isolation is your tenant, your Global Administrator's action, and the
role assignments you make.

- **Run it as a Global Administrator** of the tenant you are connecting (Azure Cloud Shell works);
  `az account show` must print that tenant first.
- **Step one** is `az ad sp create`. It creates the enterprise application and grants access to
  nothing on its own.
- **Then assign only what you ticked:** `Reader` on the **resource group** — never at subscription
  scope, because on Azure the scope *is* the least-privilege control — and, for observability,
  `Log Analytics Reader` on the **workspace**. Never `Contributor`, `Owner` or `User Access
  Administrator`: VyomGrid never changes anything, so those grant far more than it will use.
- **Why a script and not a consent link:** Microsoft's admin-consent page exists to consent to API
  permissions, and our application deliberately requests **none**. Sending you there fails with
  `AADSTS1003031`. `az ad sp create` produces the same enterprise application, with the same
  instant revocation, and asks for nothing extra.
- There is no pipeline scope on Azure.

### Reading the verify result

This surprises people on every cloud:

- **Rows reported `checked=false` are the correct result, not a fault.** Checking them would need
  permission to inspect the grant's own role or policy, which a properly scoped grant doesn't carry.
  VyomGrid says it couldn't check, with the reason, rather than asking for more access to make its
  own check pass.
- **If those rows come back `checked=true`, the grant has more permission than VyomGrid asks for.**
- **Over-privilege is a warning, and the grant still activates** — your IAM decides what you grant,
  not us.
- **A `read:` row failing** usually means the role assignment hasn't spread yet (wait a minute) or it
  landed somewhere other than what you pasted back. On AWS there is one `read:` row per scope and
  region.

---

## 5. Checking our calls in your own audit logs

A customer who can see our calls in their own logs doesn't have to trust our copy.

### AWS CloudTrail

```sql
SELECT eventTime, eventName, userIdentity.arn, responseElements
FROM cloudtrail_logs
WHERE userIdentity.sessionContext.sessionIssuer.userName LIKE 'VyomGridFederatedReadRole-%'
ORDER BY eventTime DESC;
```

An older grant may have a role named without the suffix; match it with `=` instead.

- **Expected:** `sts:AssumeRoleWithWebIdentity`, then only what your scopes allow —
  `tag:GetResources`, `logs:FilterLogEvents` / `logs:DescribeLogGroups`,
  `codepipeline:ListPipelines` / `codepipeline:ListPipelineExecutions`.
- **Alert on** any `Create*`, `Delete*`, `Put*` or `Update*` event: there should be none.
- **The caller** is `assumed-role/VyomGridFederatedReadRole-<8>/vyomgrid-<first 24 characters of your
  grant's id>` — both qualified by your grant, so you can tell which grant a call ran under.
- **Expected refusals:** `AccessDenied` on `iam:GetRole` and `iam:ListAttachedRolePolicies` each time
  a grant is verified. That is the verify step being correctly refused (see *Reading the verify
  result*).

### GCP Cloud Audit Logs

In Logs Explorer, filter on the service account:

```text
protoPayload.authenticationInfo.principalEmail="vyomgrid-fed-read-<8>@<your project>.iam.gserviceaccount.com"
```

Expect only reads: Cloud Asset listing, Error Reporting events and Cloud Logging entries, for the
scopes you granted. Anything that creates, changes or deletes is not ours to do.

### Azure Activity Log

Filter by our enterprise application, using the name it shows under **Microsoft Entra ID →
Enterprise applications** in your directory. Expect only read operations, at the resource group and
workspace you assigned.

---

## 6. Frequently asked questions

### Does VyomGrid store copies of our source code?

**Only for a short time.** Each read works in a temporary sandbox that is wiped straight after, and the code map built from it isn't kept. To make reads faster we keep the repository's git objects for up to 24 hours. We also keep a read-only mirror of your repository's docs and our own documentation of its code — text we write, with file paths and the names of routes, classes and settings. We never store config values, secrets or `.env` files. All of this is deleted when you remove the repository. What is stored is listed in section 1.

### What permissions does each cloud grant require?

Grants are read-only, and the list is **closed** — taken from the exact calls the product makes, not
from a convenient managed policy. Each scope you tick adds only its own row:

| Scope | AWS | GCP | Azure |
|---|---|---|---|
| Infrastructure read | `tag:GetResources` | `roles/cloudasset.viewer` | `Reader` on the resource group |
| Observability read | `logs:FilterLogEvents`, `logs:DescribeLogGroups` | `roles/errorreporting.viewer`, `roles/logging.viewer` | `Log Analytics Reader` on the workspace |
| Pipeline read | `codepipeline:ListPipelines`, `codepipeline:ListPipelineExecutions` | — | — |

### How do we revoke access?

All access is federated with no stored password, so revoking in your own console takes effect
immediately and needs nothing from us:

- **AWS:** delete the CloudFormation stack (or the IAM role and the identity provider directly).
- **GCP:** delete the Workload Identity pool or provider, or remove the impersonation binding from
  the service account.
- **Azure:** delete our enterprise application in **Microsoft Entra ID → Enterprise applications**,
  or remove its role assignments.
- **GitHub:** **Settings → Applications → Installed GitHub Apps → VyomGrid → Uninstall**. The
  connection then stops cloning.
- **GitLab, Azure DevOps, Bitbucket:** revoke the access token at that provider and remove it from
  your secret store.
- **API tokens:** revoke in **Settings → Advanced → API tokens**.

**Deleting a connection inside VyomGrid is not revocation.** It removes *our* record of the trust; it
cannot reach into your account, and the trust you created stays live until you delete it there.
