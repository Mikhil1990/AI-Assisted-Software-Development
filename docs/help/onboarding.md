# Customer Onboarding & Security Guide

> **Audience:** anyone onboarding an organization. **Sections 0 and 2 need no technical
> background** — they are for the org admin. **Sections 1 and 3–5** are for the person doing the
> technical setup (cloud access, or local-mode install).  
> **Platform:** VyomGrid SDLC Agent Platform (`https://app.vyomgrid.com`)  
> **Security classification:** public / customer-facing.  
> **Want the short version?** [Getting started: connect your code and your cloud](connect-your-repo-and-cloud.md)
> is one page, plain language, and covers the whole setup. Come back here for security,
> compliance, exact permission lists, Terraform and audit-log detail.  
> **Staying here? Start with [Section 0 — What onboarding is, in plain terms](#0-what-onboarding-is--in-plain-terms-start-here).**  
> **Everything on this page describes what the product does today.**

---

## ⚡ Fast Track for Startups & Solo Teams (3-Minute Setup)

If you are a fast-moving team looking to get started immediately, follow these three steps:

1. **Sign in**: Go to `https://app.vyomgrid.com` and click **Sign In** (via GitHub or Google
   Workspace) using the founder-link invite the product owner sent you. That link is what creates
   your organization and makes you its admin. Signing in without one leaves your account in a
   waiting state until an existing admin adds you to a team.
2. **Connect Repo (Local Mode — Zero Code Sent to Servers)**:
   In **Settings → Connected repos → Connect a repo**, paste your repo URL and click **Connect**. The
   repository's onboarding checklist then shows the command to run, with your org and connection
   already filled in — copy it from there. Click **Mint a token for this command** beside it for the
   token. Run inside your project directory:
   ```bash
   # Install the command-line tool. Use the install command your dashboard shows when you
   # connect the repository — it names the version that matches your plugin. Don't pick one by hand.
   export AGENT_PLATFORM_PAT=<paste-your-api-token-here>
   # AGENT_PLATFORM_API_URL defaults to https://app.vyomgrid.com — only set it yourself
   # if you're pointing at a self-hosted deployment.

   # Preflight check & local onboard (the dashboard's command has your ids filled in)
   agent-cli doctor --repo-path .
   agent-cli onboard --repo-path . --org-id <filled-in> --connection-id <filled-in>
   ```
   Without the token the onboard still runs but reports nothing, and it prints a warning saying so.
3. **Confirm your profile**: Open the link displayed in your terminal, review the auto-detected
   stack, then open the item waiting in your **Inbox** and click **Approve**. You are live!

*(For enterprise infrastructure, federated cloud grants, Terraform modules, and compliance guarantees, see below).*

---

## 0. What onboarding is — in plain terms (start here)

**Onboarding is teaching the platform about your product so its agents can reason about it.**
Nothing in your product is changed or moved. Think of it like a new senior engineer's first
week: they get a copy of the code, read your architecture notes, are given **read-only** access
to your cloud console, and learn who on your team signs off on what. Onboarding is the
written-down version of exactly that.

### Who does what

| Person | Their part | Technical? |
|---|---|---|
| **The person who invited you** (VyomGrid product owner) | Emails you a one-time **founder link** that creates your organization | — |
| **Your org admin** (normally whoever clicks the link first) | Signs in, connects the repo, answers a plain-language profile, approves it | No |
| **Whoever can create cloud access** (the same person, or a separate infra/DevOps team) | Runs one script in your AWS / Azure / GCP console, pastes two values back | Yes — this one step |

If the admin can't do the cloud step, they generate a **hand-off link** from the Connect cloud
panel and send it to the right person. That person needs no account, and the link does exactly
one thing.

### Two ways to connect your repo — pick one

|  | **Hosted mode** | **Local mode** |
|---|---|---|
| Where your code is read | VyomGrid clones it into a temporary sandbox, then wipes it | Only on your own machine or CI — **it never leaves** |
| Who runs the analysis | VyomGrid's servers | You do, with a one-line command |
| What you install | Nothing — on GitHub, install the VyomGrid GitHub App from the connect form (other providers: see Step 2) | A small command-line tool (see Section 3) |
| Best for | Teams who want VyomGrid to run PR reviews and background analysis automatically | Teams with strict "code stays in-house" rules |
| Uploaded either way | The **first-draft architecture description**, the drafted **repository profile**, your **questionnaire answers**, a **verbatim copy of your existing documentation** (text files under `docs/`, `constitution/` and `incidents/`, plus top-level README, CONTRIBUTING, CHANGELOG, AGENTS and CLAUDE files — see the Data Custody Matrix in Section 1.1), and **progress status**. **Never your source code or secrets.** The structural map itself is not uploaded or stored. |

### What onboarding creates

By the time you've confirmed it, the platform holds:

- your **organization** — the private boundary everything else lives in;
- a **first-draft architecture description** of your **product** — one description, not one per
  repository. It is written by an agent after the scan finishes, from what VyomGrid already stores
  about your product: the blocks and interfaces found in each connected repository, the README-class
  files from your mirrored documentation, and your questionnaire answers. So connecting a second
  repository *adds* to that one description rather than replacing what the first one said — and
  re-scanning a repository that hasn't changed leaves it, and anyone's sign-off on it, alone. The
  structural map itself is built during the run and is **not kept** on VyomGrid's servers; in local
  mode it stays in your checkout;
- a draft **repository profile** — build and test commands and conventions for that repository;
- a **verbatim copy of your existing documentation** (the files listed in Section 1.1), for reference and
  for checking the profile against what your own docs say;
- one **read-only cloud connection** per cloud you connect;
- your **Product Profile** — the answers to the plain-language questionnaire;
- all of it in one place: **Product**, in the left sidebar;
- your **team roster** — who is admin, and later, who owns which review role.

Nothing here executes or writes anything in your systems. Every cloud connection is read-only,
and the architecture description is a draft until a human signs it — from the Product page itself,
which walks you through five steps (Connect your repositories, Read the code, Answer our questions,
Review what we drafted, Sign it off), each marked done, in progress, not started or blocked, so you
always know what's next. See Section 2, Steps 4 and 5.

---

## 1. Security Architecture & Custody Boundary

VyomGrid provides an autonomous six-agent software development lifecycle loop (Product Understanding, Change Impact, Incident Learning, Code Correction, Feature Planning, Feature Build) protected by a dashboard-first human-in-the-loop (HITL) gate.

### 1.1 Data Custody Matrix (What Leaves Your Boundary)

| Data Category | Local Execution Mode | Hosted Execution Mode | Stored on VyomGrid Servers? |
|---|---|---|---|
| **Raw Source Code** | **Never leaves local machine/CI** | Cloned to ephemeral sandboxed memory (`/tmp`) during run | ❌ **Never stored**. Ephemeral sandbox wiped immediately upon completion. |
| **AST & Symbol Graph** (`codebase-map.json`) | Generated locally and kept in your checkout (`--repo-path`) | Generated in the sandbox and deleted with the clone | ❌ **Not stored.** Temporary by design: for a cloned repository the graph index is dropped as soon as the map is written, and the clone is wiped. The map is read by the drafting step during the run; nothing on VyomGrid's servers keeps it. |
| **Documentation files** | Uploaded from your checkout's doc roots | Uploaded from the sandboxed clone's doc roots | ✅ **Stored verbatim** — text files (`.md`, `.mdx`, `.txt`, `.rst`, up to 1 MiB each) under `docs/`, `constitution/`, `incidents/` (not `archive/`), plus top-level README, CONTRIBUTING, CHANGELOG, AGENTS and CLAUDE files. Used for reference and for checking the repository profile against what your own docs say. Deleted when you disconnect the repository. |
| **Secrets & Keys** | Resolved via ambient environment on local runner | Ephemeral STS / WIF tokens exchanged in memory | ❌ **Zero customer credentials stored**. No AWS/GCP/Azure/DB passwords. |
| **Cloud Infrastructure** | Read via local `aws`/`gcloud`/`az` CLI | Read via federated short-lived STS tokens | ❌ Configuration metadata cached in-memory during run only. |
| **Production User/Database Data** | **Never accessed** | **Never accessed** | ❌ **Absolute zero access**. No SQL access to application tables (`public.*`). |
| **Error Traces & Incident Logs** | Push webhook payload or local log inspect | Push webhook payload or bounded error query | ✅ Retained in run history for root-cause analysis and postmortems. |

---

### 1.2 AI Model Privacy & Zero-Training Guarantee

Enterprise and healthcare customers (e.g. medical platforms, fintech) require binding guarantees regarding AI training and data leakage:

* **Zero-Training Policy:** VyomGrid connects exclusively to commercial enterprise LLM APIs (Anthropic Claude, OpenAI, Google Vertex AI) with **Zero-Day Data Retention** and contractual agreements that **customer code, prompts, and context are NEVER used for model training**.
* **IP & Content Boundary:** Proprietary business rules, clinical dictionaries, and database rows are isolated server-side. Agents analyze structural code patterns, not underlying proprietary dataset records.
* **Prompt-injection sandboxing:** All hosted code execution runs inside an isolated, unprivileged Linux container sandbox with capped resources, stripped environment variables, network isolation, and ephemeral workspaces.

---

### 1.3 Compliance & Regulatory Mapping

* **SOC 2 Type II Alignment:**
  * **CC6.1 (Logical Access):** SSO authentication via Auth0 (OIDC/SAML), role-based access control (`admin` vs `member`), and scoped PAT tokens.
  * **CC6.3 (Least Privilege):** Cloud access is read-only by construction; IAM roles are constrained by granular `Condition` clauses.
  * **CC6.8 (Unauthorized Changes):** Human-in-the-loop approval gates require authorized human signature before code patches or architecture changes are landed.
* **Healthcare & Sensitive Data (HIPAA / India DPDP Act 2023):**
  * Observability connectors are decoupled from application data stores. For database-backed stacks (e.g. Supabase, RDS, Cloud SQL), VyomGrid accesses strictly `logs.error_events` and is explicitly revoked access to `public.*` schema tables.

---

## 2. Onboarding via the Hosted Web App

The end-to-end web onboarding workflow:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│ 1. Org Signup & Setup      (Admin signs in via Auth0; org auto-provisioned) │
└──────────────────────┬──────────────────────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────────────────────────┐
│ 2. Connect Repository      (Local-First CLI command OR GitHub App install)  │
└──────────────────────┬──────────────────────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────────────────────────┐
│ 3. Connect Cloud & Logs    (AWS OIDC, GCP WIF, Azure Entra, Supabase)       │
└──────────────────────┬──────────────────────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────────────────────────┐
│ 4. Product Profile         (Codebase mapped; plain-language questionnaire)  │
└──────────────────────┬──────────────────────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────────────────────────┐
│ 5. Approve & Go Live       (Admin signs off in the Inbox; ready)            │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Step 1: Organization Creation & Sign-in

> **A new organization is created only by a founder link.** The product owner issues one and sends
> it to your email address. A sign-in with no founder link creates a user account that belongs to no
> organization, and it waits until an existing admin adds you to a team — signing in never creates
> an organization on its own.

1. The product owner emails you a founder-link invite (or you consume the link they hand you
   directly).
2. Follow the link, then click **Sign In** and authenticate using your corporate SSO, Google
   Workspace, or GitHub account.
3. Your organization is created at that point, from the founder link, not from sign-in alone.
4. Consuming the founder link makes you that org's **Admin**, granting permission to configure
   repositories, cloud grants, and runtime settings.

---

### Step 2: Connect Your Repository

In the dashboard, an org admin navigates to **Settings → Connected repos → Connect a repo**, picks
where the repository is hosted — **GitHub**, **GitLab**, **Azure DevOps** or **Bitbucket** — and
pastes its URL. **Local mode is the default for every provider.**

> **The providers differ in how hosted mode is set up — a difference in mechanism, not in support.**
> GitHub has an app you install, so the form offers GitHub repositories a one-click hosted option.
> GitLab, Azure DevOps and Bitbucket have no app to install: the form connects those repositories in
> local mode, and hosted onboarding for them needs a read-only access token stored in your org's own
> secret store under the name `gitlab-token`, `ado-pat` or `bitbucket-token`. We never hold that
> token.

#### Option A: Local Mode (Zero Code Leaves Your Machine) — the default
* Keep **On your own machine or CI** selected and click **Connect**.
* The repository's onboarding checklist shows the command to run, with your org and connection
  already filled in, and a **Mint a token for this command** button for the token it needs (see
  Section 3 below).

#### Option B: Hosted Mode (Cloud Cloned & Sandboxed) — GitHub
* Choose **Hosted, by installing the VyomGrid GitHub App** if you want a VyomGrid worker to clone and
  index the repository for you, then click **Connect and install GitHub App**.
* **The app is VyomGrid's, and it can read only what you pick.** Its permissions are repository
  contents (read) and metadata (read), on only the repositories you select — no write access, no
  issues, no pull requests, no webhooks. We store the installation's number and nothing else. It is a
  **GitHub-side integration**, not a program on your computer.
* **GitHub shows you two screens.** First **Install**, where you choose the repositories; then
  **Authorize**, which VyomGrid uses once to confirm the installation belongs to you and then throws
  away. GitHub then returns you to Settings, and the repository's **Access** column reads *GitHub App
  installed*.
* **If you close GitHub part-way**, the connection stays, marked *install not finished*. Click
  **Finish installing** on it to resume — nothing is lost.
* Each clone uses a token GitHub issues for about an hour, limited to that one repository, handed to
  git only at clone time and never written to disk; the clone runs in an isolated, unprivileged
  sandbox.
* **To revoke:** GitHub → **Settings → Applications → Installed GitHub Apps → VyomGrid →
  Uninstall**. The connection then stops cloning. You don't need to contact us.

#### If your product spans several repositories

Your organization has exactly one product profile, and one product may span several
repositories — so the onboarding interview asks about all of them up front, before you connect any
of them:

1. **List every repository first.** The interview asks, for each repository: its URL, its role
   (backend, frontend, database, or other), the command that builds it from a clean checkout,
   and the command that runs its tests. A single-repo product answers this as a one-item list.
2. **Run the import.** `agent-cli import-product --org-id <your org id>` (or `POST
   /api/products/{product_id}/import` from the hosted app) walks the repositories you just listed —
   backends first, then the database, then the frontend, then anything else — **shown as a suggested
   order, not a rule**. Pass `--order url1,url2,...` to process them in a different sequence instead;
   your order is always honored exactly as given, never second-guessed against the suggestion. For
   each repository, in that order, it runs the same onboarding clone-and-index step Section 2/3 above
   describes, then proposes what that one repository is: one **building block** of your
   architecture (a deployable service, a datastore, or an external system), plus one **shared
   interface** for each HTTP endpoint the repository exposes. Who calls each of those interfaces is
   recorded as *not yet known* at this stage — onboarding never reads a second repository's code to
   find callers, so it says plainly that it doesn't know rather than claiming "no one calls this".
3. **A conflicting proposal stops for you, never auto-matches.** If a later repository's proposal
   would rename or re-classify a building block an earlier repository already established (each
   block is identified from the repository's own URL, so this only fires when something genuinely
   changed), the import **halts before writing anything for that repository** and shows you the
   existing block beside the proposed one, with your options: keep the existing one, take the
   proposed one, attach this repository to a different existing block by name, or record it as a
   brand-new block. It never guesses a match on your behalf — pick one, then re-run the same command with
   `--resolutions '{"<block_key>": {"action": "...", "target_block_key": "..."}}'` (or the matching
   `resolutions` field on the API call) to continue from exactly where it stopped; every repository
   that already imported cleanly keeps what it wrote.
4. **Running it again is safe.** An unchanged repository re-proposes exactly what is already
   recorded, so a re-run writes nothing and reports no conflicts. Only a repository whose code
   actually changed produces a fresh proposal.

If you keep everything in one repository, you can answer the build and test commands once at the
product level instead of repeating them per repository. Where both are answered, the per-repository
answer is the one that's used.

---

### Step 3: Cloud & Observability Connections (By Provider)

VyomGrid operates **two identity anchors** — never a credential you mint for us:
* **AWS & GCP:** Federated against our public OIDC discovery endpoint (`https://app.vyomgrid.com/.well-known/openid-configuration` and `jwks.json`). Both endpoints are deliberately public and unauthenticated — your cloud's STS fetches them anonymously at each exchange.
* **Azure:** Federated via a managed identity in our own tenant plus Microsoft Entra multi-tenant consent. Azure does **not** use the OIDC issuer above.

> **All three clouds — AWS, GCP and Azure — are supported, and each has been connected and read
> end to end against a real customer account.** The per-cloud instructions below are generated from
> the same code that produces your artifact, so they cannot drift from what you are actually handed.
>
> **The self-serve panel is the recommended path.** It lives at **Settings → Connect cloud** — one
> card per cloud, which walks an org admin through picking scopes, hands over the artifact to run in
> *your* console, takes the values you paste back, and verifies the connection. The API flow shown
> below is fully supported too, and is the better choice for Terraform/OpenTofu, scripted
> onboarding, or connecting several organizations at once. Nothing on either path asks you to create
> a static credential on any cloud, now or later.
>
> **The guided experience.** Before anything is created the panel asks, in
> plain terms, whether you can create the identity that cloud needs (an IAM role on AWS, a service
> account and a Workload Identity pool on GCP, an enterprise application and role assignments on
> Azure) — *I don't know* is a first-class answer, and we say plainly that we cannot check it for
> you because we have no access to your cloud yet. Every step leads with what the grant will be able
> to read, in your terms, and keeps the exact CloudFormation / `gcloud` / `az` text behind an
> always-present **"show me exactly what this runs"** — collapsed by default, one click, never
> hidden. On GCP you paste the script's last two `echo` lines into **one** box and the panel pulls
> both values out and cross-checks them before it calls anything. On AWS the card carries a region
> multi-select — you choose which region(s) this platform reads, and the connection cannot be
> verified until at least one is chosen (see the AWS section below).
>
> **Handing the cloud step to someone else.** If the person setting up the
> organization is not the person who can create an IAM role / service account / enterprise
> application — a founder without cloud access, or an enterprise where cloud sits with a separate
> infrastructure team on a change-ticket schedule — the org admin can generate a **connection
> link** from the card (*"Hand this step to whoever holds … access"*). The link:
> * needs **no account** — the recipient opens it, sees the same plain-language flow and the same
>   artifact, runs it in *their* console, pastes back, and validates;
> * does **exactly one thing** — finish that one cloud connection for that one organization. It
>   cannot read your repos, runs, approvals, members, or any other cloud grant, and it cannot change
>   what the grant may read;
> * **expires after 14 days**, and the admin can **revoke it at any time** — revocation is immediate;
> * is **not emailed** — the admin copies it and sends it however they normally reach that person;
> * shows the admin a **wait state** on the card: who it went to, when it was issued, whether it has
>   been opened yet, and when it expires. Every action the recipient takes through it is recorded
>   against the link, not against the admin.
>
> Re-generating a link (or revoking and issuing a new one) never re-mints the grant's audience, so a
> stack the recipient already deployed keeps working.
>
> **What the panel shows once a connection is live.** Once a connection is active the card shows what
> the grant **cannot** do, from the stored validation evidence only — nothing is re-probed when you
> open the page. Scopes you did not grant are listed as *not requested; not readable* (the artifact
> you ran carries no permission for them). A read your cloud actually **evaluated and refused** is
> shown as a **verified boundary** — but only when the platform's deterministic classifier called it
> a permission denial; a denial that is really a disabled API (`SERVICE_DISABLED`) is shown as
> **inconclusive, in those words**, because it looks identical on an over-privileged account and
> proves nothing. An over-privileged grant carries a warning **beside the green badge**, on every
> load, until you narrow it — never tucked into a collapsed section. The panel also points you at
> **your own** audit trail for that cloud (CloudTrail / Cloud Audit Logs / Activity Log) — the full
> queries are in [section 5](#5-security--secops-verification-guide-audit-logs) below — because a
> customer who can see our calls in their own logs does not have to trust our copy.

---

#### Variation A: Amazon Web Services (AWS)

##### Option 1: Terraform / OpenTofu (Recommended for DevOps)
Add this to your infrastructure repository:

```hcl
variable "vyomgrid_org_id" {
  type        = string
  description = "Your VyomGrid Organization ID (from https://app.vyomgrid.com)"
}

variable "vyomgrid_grant_audience" {
  type        = string
  description = "Unique grant audience generated in VyomGrid dashboard"
}

variable "vyomgrid_grant_external_id" {
  type        = string
  description = "The grant's opaque external_id (from the create-grant response). Its first 8 characters suffix the role name so two orgs — or a reconnect — never collide on it in one account."
}

# 1. Register VyomGrid OIDC Provider (if not already created)
#    No thumbprint_list: AWS validates well-known CAs from its own trust store, and a
#    hard-coded thumbprint is a stale value waiting to break your exchange. Verified against
#    live STS without one.
resource "aws_iam_openid_connect_provider" "vyomgrid" {
  url            = "https://app.vyomgrid.com"
  client_id_list = [var.vyomgrid_grant_audience]
}

# 2. Read-Only Trust Role
#    The trust conditions pin BOTH aud and sub with StringEquals. Never use StringLike and
#    never wildcard either value: a wildcard on aud would let any other VyomGrid customer's
#    token assume this role.
resource "aws_iam_role" "vyomgrid_readonly" {
  # Per-grant name: the first 8 chars of the grant's external_id, the same value
  # VyomGrid's generated template uses and the qualifier on the STS session name your
  # CloudTrail records. Two orgs connecting one account no longer collide on `AlreadyExists`.
  name = "VyomGridFederatedReadRole-${substr(var.vyomgrid_grant_external_id, 0, 8)}"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Principal = {
          Federated = aws_iam_openid_connect_provider.vyomgrid.arn
        }
        Action = "sts:AssumeRoleWithWebIdentity"
        Condition = {
          StringEquals = {
            "app.vyomgrid.com:aud" = var.vyomgrid_grant_audience
            "app.vyomgrid.com:sub" = "org:${var.vyomgrid_org_id}"
          }
        }
      }
    ]
  })
}

# 3. Inline least-privilege policy — exactly the actions VyomGrid calls, and nothing else.
#    NO managed policy is attached. `ReadOnlyAccess`, `ViewOnlyAccess` and `SecurityAudit`
#    grant data-plane reads across every service in the account; VyomGrid does not ask for
#    them and its generated template refuses to emit them. Keep only the statements for the
#    feature scopes you actually ticked when you created the grant.
resource "aws_iam_role_policy" "vyomgrid_least_privilege" {
  name = "VyomGridLeastPrivilegeRead"
  role = aws_iam_role.vyomgrid_readonly.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      # Infrastructure read
      {
        Effect   = "Allow"
        Action   = ["tag:GetResources"]
        Resource = "*"
      },
      # Observability read — omit this block if you did not grant it
      {
        Effect   = "Allow"
        Action   = ["logs:FilterLogEvents", "logs:DescribeLogGroups"]
        Resource = "*"
      },
      # Pipeline read — omit this block if you did not grant it
      {
        Effect   = "Allow"
        Action   = ["codepipeline:ListPipelines", "codepipeline:ListPipelineExecutions"]
        Resource = "*"
      },
    ]
  })
}

output "vyomgrid_role_arn" {
  value       = aws_iam_role.vyomgrid_readonly.arn
  description = "Paste this ARN into VyomGrid Settings -> Cloud Grants"
}
```

##### Option 2: Generated CloudFormation Template (the verified path)

VyomGrid generates the template for you, pre-filled with your grant's own audience and subject. This
is the flow that has been run end to end against a real AWS account.

```bash
ORG=<your-org-id>            # from GET /api/me
PAT=<an org-admin API token> # Settings -> API tokens

# 1. Create the grant. Tick only the scopes you want; each one expands the policy.
curl -X POST -H "Authorization: Bearer $PAT" -H "Content-Type: application/json" \
  -d '{"cloud":"aws","feature_scopes":["infra_read"]}' \
  "https://app.vyomgrid.com/api/orgs/$ORG/cloud-grants"
# -> status "pending", plus a server-minted opaque `audience` and `external_id`.
#    These are CSPRNG values, never derived from your org id. They are minted once and
#    never rotated in place — rotating means creating a new grant.

# 2. Fetch the template rendered from THAT grant. Its IAM role and (if you use the
#    quick-create link) its CloudFormation stack are named
#    VyomGridFederatedReadRole-<first 8 chars of external_id> — a per-grant name,
#    so two orgs connecting one AWS account do not collide.
curl -H "Authorization: Bearer $PAT" \
  "https://app.vyomgrid.com/api/orgs/$ORG/cloud-grants/aws/template" \
  | python3 -c "import json,sys;json.dump(json.load(sys.stdin)['template'],open('vyomgrid-cloud-grant.json','w'),indent=2)"
#    The same response carries a `quick_create.console_url` — a short-lived signed link that
#    opens CloudFormation with this template pre-loaded. It expires; re-fetch for a new one.
```

3. Deploy it in **your own** account: open `quick_create.console_url`, **or** CloudFormation →
   Create stack → *With new resources* → upload `vyomgrid-cloud-grant.json` → tick **"I acknowledge
   that AWS CloudFormation might create IAM resources with custom names"** → Create. (CLI: `aws
   cloudformation deploy --capabilities CAPABILITY_NAMED_IAM`; the named capability is required
   because the template pins a per-grant role name.)

4. Take the stack's **`RoleArn`** output and hand it back, along with the AWS region(s) your
   resources are in (`aws_regions` — a list, no default; the grant cannot validate without it),
   then validate:

```bash
curl -X PATCH -H "Authorization: Bearer $PAT" -H "Content-Type: application/json" \
  -d '{"aws_role_arn":"<the RoleArn output from your stack>","aws_regions":["us-east-1","eu-west-1"]}' \
  "https://app.vyomgrid.com/api/orgs/$ORG/cloud-grants/aws"

curl -X POST -H "Authorization: Bearer $PAT" \
  "https://app.vyomgrid.com/api/orgs/$ORG/cloud-grants/aws/validate"
```

The grant stays **`pending`** until validate passes, and **only** validate can set `active` — pasting
a role ARN or a region list is a claim, not an activation. The Connect cloud panel does all of this
in one card; the API is the path for Terraform/scripted onboarding.

##### Reading the validate result (this surprises people)

A passing validate looks like this:

```
"status": "active"
exchange                          ok=true        credential expires in 3599s
read:infra_read (us-east-1)       ok=true        tag:GetResources returned N resource(s)
read:infra_read (eu-west-1)       ok=true        tag:GetResources returned N resource(s)
trust_policy_bound_to_this_grant  checked=false  AccessDenied on iam:GetRole
least_privilege                   checked=false  AccessDenied on iam:ListAttachedRolePolicies
```

The `read:` rows are **one per `(scope, region)` pair** — the panel groups them under each region.
`exchange`, `trust_policy_bound_to_this_grant` and `least_privilege` are properties of the IAM role,
not of a region, so they stay single rows however many regions you configure.

**Those two `checked=false` rows are the correct result, not a fault.** Verifying them needs
`iam:GetRole` and `iam:ListAttachedRolePolicies`, which the grant deliberately does not carry — so a
properly scoped role genuinely cannot inspect itself. VyomGrid reports that it could not check,
with the reason, rather than inventing a verdict or asking you for IAM read access to make its own
validator pass.

The inversion is worth remembering for a security review: **if those rows come back `checked=true`,
the role has more permission than VyomGrid asks for.**

If over-privilege *is* detectable, it is reported as a **warning and the grant still activates** —
your IAM is the authority on what you choose to grant, not ours.

##### Which regions VyomGrid reads

You choose the AWS region(s) this grant reads, on the grant itself — in the Connect cloud panel's
region multi-select, or with `aws_regions` on the PATCH body. **There is no default.** IAM trust is
global, so the grant validates in any region, but every read after that is regional: inventory,
pipeline history and incident enrichment all fan out across exactly the regions you configured, and
each result is tagged with the region it came from. A federated grant with no region set **cannot be
verified and cannot be read from** — `validate` refuses with a message naming the fix rather than
guessing a region for you.

Validation probes every `(scope, region)` pair independently: each pair is its own row in the
validate result, and the grant reaches `active` once every scope you granted has succeeded in at
least one region. One region failing (a half-finished multi-region rollout, a regional outage) is
recorded as a failed row on that pair — it does not hold your other, correctly-configured regions
back from activating.

`AGENT_AWS_REGION` still applies, but only to the **non-federated** path — a self-hosted deployment
or `execution_mode=local` that resolves static AWS keys from the operator's own environment. It is
never consulted for a federated grant.

---

#### Variation B: Google Cloud Platform (GCP)

> **Everything below is generated by the platform, not hand-written** — it is the same text the
> product emits, so it cannot drift from what you are actually handed. Fetch your own copy, with
> your grant's real audience filled in, from
> `GET /api/orgs/{org_id}/cloud-grants/gcp/template`.

**`roles/viewer` is rejected**, exactly as `ReadOnlyAccess` is on AWS: it grants data-plane reads
across every service in the project, which is far more than anything VyomGrid calls. The closed
role list is:

| Feature scope | Roles granted | APIs enabled | What actually reads |
|---|---|---|---|
| **Infrastructure read** | `roles/cloudasset.viewer` | `cloudasset.googleapis.com` | Cloud Asset `list_assets` |
| **Observability read** | `roles/errorreporting.viewer`, `roles/logging.viewer` | `clouderrorreporting.googleapis.com`, `logging.googleapis.com` | Error Reporting `list_events`, Cloud Logging reads |

There is deliberately **no GCP pipeline scope** — GitHub Actions and Azure Pipelines are not on a
cloud IAM plane at all, so neither can be part of a cloud grant. A customer who wants only
infrastructure drift never grants observability visibility, and vice versa: tick one scope and the
other's role and API enablement do not appear in your script at all.

Two properties the generated artifact holds, and which are worth checking before you run it:

- **The provider is pinned to your grant alone.** `--allowed-audiences` carries exactly one opaque,
  server-minted audience, and the attribute condition pins **both** `assertion.aud` **and**
  `assertion.sub` with equality — never a prefix match, never a wildcard. A wildcard on either
  would let another org federate into your project.
- **Impersonation admits one subject, not the pool.** The `roles/iam.workloadIdentityUser` binding
  names a single `principal://…/subject/org:<your org id>`. It is never
  `principalSet://…/*`, which would admit every identity in the workload identity pool.

##### Option 1: `gcloud` CLI script

Run in Cloud Shell, signed in to the project you want to connect. Billing must be linked —
`gcloud services enable` fails without it.

```bash
# VyomGrid federated read access — run in the GCP project you want to connect.
# Scopes granted: infra_read, observability_read. No key is minted and nothing leaves this project:
# VyomGrid presents a signed assertion from https://app.vyomgrid.com and receives a token valid
# for at most one hour. Revoke at any time by deleting the pool and the account.

PROJECT_ID="<your project id>"
POOL_ID="vyomgrid"
PROVIDER_ID="vyomgrid-oidc"
SA_ID="vyomgrid-federated-read"
SA_EMAIL="${SA_ID}@${PROJECT_ID}.iam.gserviceaccount.com"

# 1. Enable the APIs the granted scopes read from.
gcloud services enable cloudasset.googleapis.com --project="$PROJECT_ID"
gcloud services enable clouderrorreporting.googleapis.com --project="$PROJECT_ID"
gcloud services enable logging.googleapis.com --project="$PROJECT_ID"

# 2. A Workload Identity Pool and an OIDC provider trusting VyomGrid's issuer.
#    --allowed-audiences and --attribute-condition together pin this ONE grant.
gcloud iam workload-identity-pools create "$POOL_ID" \
  --project="$PROJECT_ID" --location="global" \
  --display-name="VyomGrid"

gcloud iam workload-identity-pools providers create-oidc "$PROVIDER_ID" \
  --project="$PROJECT_ID" --location="global" \
  --workload-identity-pool="$POOL_ID" \
  --display-name="VyomGrid" \
  --issuer-uri="https://app.vyomgrid.com" \
  --allowed-audiences="<your grant's audience>" \
  --attribute-mapping="google.subject=assertion.sub" \
  --attribute-condition="assertion.aud == '<your grant's audience>' && assertion.sub == 'org:<your org id>'"

# 3. A read-only service account carrying ONLY the roles for the granted scopes.
gcloud iam service-accounts create "$SA_ID" \
  --project="$PROJECT_ID" \
  --display-name="VyomGrid federated read"

gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member="serviceAccount:$SA_EMAIL" \
  --role="roles/cloudasset.viewer"
gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member="serviceAccount:$SA_EMAIL" \
  --role="roles/errorreporting.viewer"
gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member="serviceAccount:$SA_EMAIL" \
  --role="roles/logging.viewer"

# 4. Let ONLY this grant's principal impersonate that account. The member below
#    names one single subject — never a wildcard binding over the whole identity
#    pool, which would admit every identity in it.
PROJECT_NUMBER="$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')"
gcloud iam service-accounts add-iam-policy-binding "$SA_EMAIL" \
  --project="$PROJECT_ID" \
  --role="roles/iam.workloadIdentityUser" \
  --member="principal://iam.googleapis.com/projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/$POOL_ID/subject/org:<your org id>"

# 5. Paste these two values back into VyomGrid Settings to finish connecting.
echo "Workload Identity provider: projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/$POOL_ID/providers/$PROVIDER_ID"
echo "Service account:            $SA_EMAIL"
```

##### Option 2: Terraform / OpenTofu

Equivalent to the script above — run one or the other, not both.

```hcl
# VyomGrid federated read access — scopes granted: infra_read, observability_read.
# Equivalent to the gcloud sequence. Nothing here mints or stores a key.

variable "project_id" {
  type    = string
  default = "<your project id>"
}

resource "google_project_service" "vyomgrid_cloudasset" {
  project            = var.project_id
  service            = "cloudasset.googleapis.com"
  disable_on_destroy = false
}

resource "google_project_service" "vyomgrid_clouderrorreporting" {
  project            = var.project_id
  service            = "clouderrorreporting.googleapis.com"
  disable_on_destroy = false
}

resource "google_project_service" "vyomgrid_logging" {
  project            = var.project_id
  service            = "logging.googleapis.com"
  disable_on_destroy = false
}

resource "google_iam_workload_identity_pool" "vyomgrid" {
  project                   = var.project_id
  workload_identity_pool_id = "vyomgrid"
  display_name              = "VyomGrid"
}

resource "google_iam_workload_identity_pool_provider" "vyomgrid" {
  project                            = var.project_id
  workload_identity_pool_id          = google_iam_workload_identity_pool.vyomgrid.workload_identity_pool_id
  workload_identity_pool_provider_id = "vyomgrid-oidc"
  display_name                       = "VyomGrid"

  # Both claims, both equality — this ONE grant, never a wildcard.
  attribute_condition = "assertion.aud == '<your grant's audience>' && assertion.sub == 'org:<your org id>'"
  attribute_mapping = {
    "google.subject" = "assertion.sub"
  }

  oidc {
    issuer_uri        = "https://app.vyomgrid.com"
    allowed_audiences = ["<your grant's audience>"]
  }
}

resource "google_service_account" "vyomgrid" {
  project      = var.project_id
  account_id   = "vyomgrid-federated-read"
  display_name = "VyomGrid federated read"
}

resource "google_project_iam_member" "vyomgrid_cloudasset_viewer" {
  project = var.project_id
  role    = "roles/cloudasset.viewer"
  member  = "serviceAccount:${google_service_account.vyomgrid.email}"
}

resource "google_project_iam_member" "vyomgrid_errorreporting_viewer" {
  project = var.project_id
  role    = "roles/errorreporting.viewer"
  member  = "serviceAccount:${google_service_account.vyomgrid.email}"
}

resource "google_project_iam_member" "vyomgrid_logging_viewer" {
  project = var.project_id
  role    = "roles/logging.viewer"
  member  = "serviceAccount:${google_service_account.vyomgrid.email}"
}

# One single subject. A wildcard binding over the pool would admit every identity in it.
resource "google_service_account_iam_member" "vyomgrid_impersonation" {
  service_account_id = google_service_account.vyomgrid.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principal://iam.googleapis.com/${google_iam_workload_identity_pool.vyomgrid.name}/subject/org:<your org id>"
}

output "workload_identity_provider" {
  value = google_iam_workload_identity_pool_provider.vyomgrid.name
}

output "service_account_email" {
  value = google_service_account.vyomgrid.email
}
```

##### Finishing the connection

The script prints a **Workload Identity provider resource name** and a **service-account email**.
Both go back onto the grant. In the **Settings → Connect cloud** panel you paste the script's last
two `echo` lines into a single box and the panel pulls both values out and cross-checks them (the
provider carries the project number, the email the project id — a disagreement means two different
projects) before any call. Over the API it is two fields:

```bash
curl -X PATCH -H "Authorization: Bearer $VYOMGRID_PAT" -H "Content-Type: application/json" \
  -d '{"gcp_workload_identity_provider":"projects/.../providers/vyomgrid-oidc",
       "gcp_service_account_email":"vyomgrid-federated-read@<project>.iam.gserviceaccount.com"}' \
  https://app.vyomgrid.com/api/orgs/<org_id>/cloud-grants/gcp
```

Then validate. A grant reaches `active` **only** through a passing validate — never by being
created, and never on a schedule:

```bash
curl -X POST -H "Authorization: Bearer $VYOMGRID_PAT" \
  https://app.vyomgrid.com/api/orgs/<org_id>/cloud-grants/gcp/validate
```

##### Reading the validate result

The same rule as AWS applies, and it surprises people: **`checked: false` on the
`provider_bound_to_this_grant` and `least_privilege` rows is the correct, expected outcome.** Both
need permissions the closed role list deliberately does not grant, so on a genuine least-privilege
grant they report "not verifiable from here" with the reason. `checked: true` on `least_privilege`
means the service account holds *more* than it needs — and if it holds `roles/viewer`,
`roles/editor` or `roles/owner`, you get a warning and **the grant still activates**. Your IAM is
the authority on what you choose to grant, not ours.

##### Revoking

Delete the Workload Identity Pool provider and the service account in your own project. **Deleting
the grant in VyomGrid revokes nothing** — it only forgets our record of it. The trust lives in your
project and only you can remove it, which is the property this whole design exists to deliver.

---

#### Variation C: Microsoft Azure

> **Azure works differently from AWS and GCP, and the difference is visible to you.** VyomGrid
> authenticates with a **user-assigned managed identity in its own tenant** — not with the
> public OIDC issuer, and never with a client secret. An Entra federated identity credential carries
> **no per-customer claim**: its issuer, subject and audience are all fixed and org-independent. So
> Azure isolation is your tenant boundary, your Global Admin's authorization, and the role
> assignments you make — not a per-grant audience. Correspondingly, an Azure grant stores no minted
> audience at all, and you will not be asked to paste one.

* **Architecture:** a multi-tenant Microsoft Entra enterprise application (service principal) in
  *your* directory, holding only the Azure RBAC roles you assign it.

##### Option 1: Azure CLI (the verified path)

Run this as a **Global Administrator of the tenant you want to connect**. Azure Cloud Shell works and
needs nothing installed. Check you are in the right directory first — `az account show` must print
the tenant you intend to connect.

```bash
# VyomGrid federated read access — scopes granted: infra_read, observability_read.
# No secret and no certificate exists for this application. VyomGrid presents a token
# minted seconds earlier by a managed identity in its own tenant and receives an app-only
# token in YOURS, valid for at most one hour.

APP_ID="<VYOMGRID_APP_CLIENT_ID>"          # from GET .../cloud-grants/azure/template
SUBSCRIPTION_ID="<YOUR_SUBSCRIPTION_ID>"
RESOURCE_GROUP="<YOUR_RESOURCE_GROUP>"

# 1. Provision VyomGrid's application in YOUR tenant. This creates the enterprise
#    application and grants access to NOTHING — it only creates the identity that
#    step 2 can name. Deleting that enterprise application revokes VyomGrid's access
#    instantly, and only you can do it.
az ad sp create --id "$APP_ID" 2>/dev/null || echo "already provisioned — continuing"
SP_OBJECT_ID=$(az ad sp show --id "$APP_ID" --query id -o tsv)

# 2. Assign ONLY the roles for the scopes you ticked, at RESOURCE GROUP scope.
#    Never assign Reader at subscription scope: Azure's built-in Reader is */read at
#    whatever scope it lands on, so on Azure the SCOPE is the least-privilege control.
#    Never Contributor, Owner or User Access Administrator — VyomGrid only ever reads
#    and proposes, and never applies a change to your cloud.
az role assignment create --assignee-object-id "$SP_OBJECT_ID" \
  --assignee-principal-type ServicePrincipal --role "Reader" \
  --scope "/subscriptions/$SUBSCRIPTION_ID/resourceGroups/$RESOURCE_GROUP"

# 3. Only if you ticked observability_read — scoped to the WORKSPACE, not the group.
az role assignment create --assignee-object-id "$SP_OBJECT_ID" \
  --assignee-principal-type ServicePrincipal --role "Log Analytics Reader" \
  --scope "/subscriptions/$SUBSCRIPTION_ID/resourceGroups/$RESOURCE_GROUP/providers/Microsoft.OperationalInsights/workspaces/<YOUR_WORKSPACE_NAME>"
```

In the portal instead of the CLI: **Resource group → Access control (IAM) → Add role assignment**,
once per row. The enterprise application must exist first, which is what step 1 does.

> **Why a CLI step rather than a consent link.** Microsoft's admin-consent URL exists to consent to
> **API permissions**, and VyomGrid's application deliberately requests **none** — it needs no
> Microsoft Graph access at all. Sending you to that URL returns `AADSTS1003031` and shows nothing.
> Making it work would mean VyomGrid declaring a directory permission it never uses, which you would
> then see in your own consent prompt. `az ad sp create` produces exactly the same enterprise
> application, with the same instant revocation, and asks for nothing extra.

##### Creating the grant and validating it

```bash
# 1. Create the grant. pipeline_read is not available on Azure — Azure Pipelines
#    authenticates with an ADO PAT, which is not on a cloud IAM plane at all.
curl -sS -X POST -H "Authorization: Bearer $PAT" -H "Content-Type: application/json" \
  -d '{"cloud":"azure","feature_scopes":["infra_read","observability_read"]}' \
  "https://app.vyomgrid.com/api/orgs/$ORG/cloud-grants"

# 2. Fetch the artifact rendered for THAT grant (gives you APP_ID and the exact commands).
curl -sS -H "Authorization: Bearer $PAT" \
  "https://app.vyomgrid.com/api/orgs/$ORG/cloud-grants/azure/template"

# 3. Paste back what your own console produced. All references, never credentials.
curl -sS -X PATCH -H "Authorization: Bearer $PAT" -H "Content-Type: application/json" \
  -d '{"azure_tenant_id":"<TENANT_ID>","azure_subscription_id":"<SUBSCRIPTION_ID>",
       "azure_resource_group":"<RESOURCE_GROUP>",
       "azure_log_analytics_workspace_id":"<WORKSPACE_ID>",
       "azure_consent_status":"granted"}' \
  "https://app.vyomgrid.com/api/orgs/$ORG/cloud-grants/azure"

# 4. Validate. This is the ONLY thing that makes the grant usable.
curl -sS -X POST -H "Authorization: Bearer $PAT" \
  "https://app.vyomgrid.com/api/orgs/$ORG/cloud-grants/azure/validate"
```

Marking consent in step 3 is a **claim**, not an activation — the grant stays `pending` until step 4
passes.

##### Reading the validate result

* `read:<scope>` failing → `invalid`, naming which scope. Usually the role assignment has not
  propagated yet (give it a minute) or it landed on a different resource group than the one you
  pasted back.
* `scoped_to_resource_group` / `least_privilege` reported with `"checked": false` → **not a failure.**
  Reading your own role assignments needs a permission the grant may not carry, and VyomGrid does not
  ask for a wider role to make its own check pass. It says so rather than inventing a verdict.
* A **write-capable role** (`Contributor`, `Owner`, `User Access Administrator`) → the grant still
  activates, because your IAM is the authority on what you choose to grant, but it is reported
  prominently. VyomGrid never applies a change to your cloud, so such a role grants far more than it
  will ever use and removing it costs you nothing.

##### Revoking

Delete the enterprise application in **Microsoft Entra ID → Enterprise applications**, or remove the
role assignments. Either ends VyomGrid's access immediately and needs nothing from us. Deleting the
grant record in VyomGrid removes *our* record and revokes nothing in your tenant — only you can do
that.

---

#### Variation D: Supabase (Postgres & Observability)

* **Architecture:** Push-triggered webhook alerts with a bounded follow-up query for that one incident's detail. Nothing is polled.
* **Security Line:** **VyomGrid NEVER connects to or reads your application tables (`public.*`) or customer profiles.**

##### Recommended Option: Webhook Log Drain (Zero DB Credentials)
1. In your Supabase Dashboard, go to **Database → Webhooks** (or **Integrations → Log Drains**).
2. Set the destination URL to:
   ```text
   POST https://app.vyomgrid.com/api/webhooks/incident
   Headers:
     X-VyomGrid-Org-ID: <YOUR_ORG_ID>
     Authorization: Bearer <YOUR_WEBHOOK_SECRET>
   ```
3. Subscribe to error events and edge function crashes.

##### Hardened Read-Only DB View (For Deep Error Diagnosis)
If you require automated SQL log enrichment for errors:
1. In Supabase SQL Editor, run:
   ```sql
   -- Create dedicated non-superuser role
   CREATE ROLE vyomgrid_observer WITH LOGIN PASSWORD '<STRONG_SECRET>' NOSUPERUSER NOCREATEDB;
   GRANT CONNECT ON DATABASE postgres TO vyomgrid_observer;
   GRANT USAGE ON SCHEMA logs TO vyomgrid_observer;
   GRANT SELECT ON logs.error_events TO vyomgrid_observer;

   -- HARD WALL: Deny all access to public business data
   REVOKE ALL ON ALL TABLES IN SCHEMA public FROM vyomgrid_observer;
   REVOKE ALL ON SCHEMA public FROM vyomgrid_observer;
   ```
2. Store the connection string in **Settings → Runtime Configuration → Observability**. The adapter sets `session readonly = true` and queries strictly the parameterized `logs.error_events` table.

---

### Step 4: Product Profile & Onboarding Questionnaire
1. Once the repository is reached, our deterministic analyzer maps directory structures, package definitions, dependencies, and API boundaries into a codebase graph.
2. In the dashboard, open **Product** in the left sidebar. It shows five steps — Connect your
   repositories, Read the code, Answer our questions, Review what we drafted, Sign it off — the open
   step shows what to do next, and you can rename your product at the top of the page.
3. Review the plain-language questionnaire, grouped by topic (repositories & access, CI/CD, cloud
   accounts, observability, and so on):
   * **Stack & Architecture:** Confirms detected runtimes and main entry points.
   * **Data Sensitivity:** Specify whether the service processes sensitive data (e.g., PII, HIPAA/clinical records, payment card data).
   * **Environments:** Designate production vs. staging branches and domains.
4. Auto-detected values appear as a *suggestion* until a person confirms them. Answer each question
   yourself, confirm a suggestion, or say **I don't know** if it doesn't apply — right there on the
   Product page.

---

### Step 5: Sign off and go live
1. Once a group of questions (for example, repositories & access) is fully answered, it's sent for a
   signature. Open **Inbox** in the left sidebar to sign it — or **Send back** with a reason instead,
   which returns it for correction.
2. On Product, click **Ask for sign-off** under the architecture description to send each drafted
   part to the right person's inbox (an admin stands in if nobody's been assigned that role yet, and
   says so). Open **Inbox** to approve it there.
3. Once every question is answered and every part is signed, Product shows **Confirmed by your
   team** — the platform has switched from setting up to actively working.
4. If a signed part later changes enough to need another look, it's marked **needs re-signing** —
   never blocking, just a prompt to **Re-sign** it.

---

### Step 6: When you decline to produce a document yourself

Each piece of work expects a small set of documents — a statement of intent, a plan, a design
intent, a test plan, and so on. The work's **Required documents** panel shows, for each one,
exactly what shape we need and which role owes it.

You are never forced to produce all of them. If your team does a step outside the platform — or
simply doesn't do it — open that panel, pick the document, and click **Declare absent**. A short
**reason is required** (a blank one is rejected): "we don't do formal UX for internal tools", "the
product manager owns this in Jira", and so on.

**Declaring a document absent does not fail anything.** The run is not marked failed, and no merge,
build or deploy is blocked. The work simply carries a **yellow** label with your reason — a signal
for whoever reviews it later, never a gate. It clears on its own if you supply and sign the document
later; there is nothing to "un-flag".

If instead you want to produce the document yourself, use the shape shown on that panel and
**upload it** from the same place. An automated review checks it against the expected shape and
labels it **usable**, **thin**, or **missing fields** (naming which fields). That review is advice
only — **it never signs.** The document stays a draft until a person clicks **Sign** beside it; that
human signature is the only thing that makes it count, and it also clears the yellow label. If the
review can't run, your document is still stored — it just shows as unreviewed (still yellow, still
nothing blocked) until it is signed. Very large documents are rejected; keep an uploaded document
under about 256 KB.

---

## 3. Local-First Onboarding (Using Your Local Coding Tool)

If your team uses local AI coding assistants (such as **Claude Code**, **Cursor**, **Windsurf**, or a CLI agent), you can run the entire repository onboarding locally.

> **In plain terms:** in local mode the platform never touches your repository. You install a
> small command-line tool and *you* run one command, inside a checkout you already have on your
> machine or CI. It reads the files locally, builds the structural map (which stays in your
> checkout), and sends back to your dashboard over HTTPS what the "Uploaded either way" row in Section 0 lists —
> the drafted description, your answers, a verbatim copy of your documentation files, and a progress
> report. Your source code and secrets are never uploaded and never stored. If the platform can't be reached, the report
> waits in a local file and is delivered on the next run. **Without a token, nothing is sent at
> all** — the command still runs, and prints a warning that your dashboard will show nothing.
>
> **You install two things** — the `agent-platform` CLI and the `codebase-memory-mcp` graph
> engine (Section 3.1) — plus an API token from the web app that tells the platform which
> org the run belongs to. Run `agent-cli doctor` first: it lists exactly what is missing before
> you go any further.

### 3.1 Local Environment Prerequisites
Ensure you have the following installed on your workstation:
1. **Python ≥ 3.10** and [`uv`](https://docs.astral.sh/uv/) (or standard `pip`).
2. **`codebase-memory-mcp`** (codebase graph engine).
3. **`agent-platform`** command-line tool. Install it with the command your dashboard shows when
   you connect a repository — it names the version matching your plugin. Don't pick a version by
   hand; the plugin and the tool are released as a matched pair.
4. **Platform Authentication:**
   * In `https://app.vyomgrid.com`, click **Mint a token for this command** under the repository's
     onboarding command, or go to **Settings → API tokens** and click **Mint token**. The token is
     scoped to your organization and shown once — copy it straight away.
   * Set the token in your terminal (this is the one step that must be done by hand — it's
     per-user, so nothing can do it for you):
     ```bash
     export AGENT_PLATFORM_PAT=<paste-your-api-token-here>
     ```
   * `AGENT_PLATFORM_API_URL` defaults to `https://app.vyomgrid.com` — only set it if you're
     pointing at a self-hosted deployment.

### 3.2 Cloud Configuration Variations in Local Mode

When running onboarding and agents in Local Mode, the runtime uses your ambient developer
credentials or your own secret store. These are the variable names the runtime actually reads — note
the `AGENT_` prefix, which keeps them from colliding with the cloud CLIs' own variables:

| Cloud / Backend | Ambient Credential Used | Variables the runtime reads |
|---|---|---|
| **AWS** | your own keys or a secret store | `AGENT_AWS_REGION`, `AGENT_AWS_ACCESS_KEY_ID`, `AGENT_AWS_SECRET_ACCESS_KEY`, `AGENT_AWS_SESSION_TOKEN` (optional) |
| **GCP** | `gcloud auth application-default login` (ambient ADC) | `AGENT_GCP_PROJECT_ID` |
| **Azure** | `az login`, or a client secret in your store | `AGENT_AZURE_TENANT_ID`, `AGENT_AZURE_CLIENT_ID`, `AGENT_AZURE_CLIENT_SECRET` |
| **Supabase** | Scoped read-only log credentials | `SUPABASE_DB_URL`, `SUPABASE_ERROR_TABLE` |

Each value may equally live in the secret store bound to your org (`secrets_manager_arn` /
`secret_manager_project` / `key_vault_uri`) under the matching name — `aws-region`,
`aws-access-key-id`, and so on. The environment variable is checked first.

> **A cloud grant and Local Mode are independent choices.** Connecting a repository in Local Mode
> decides where *your source code* is cloned and indexed. A cloud grant decides *whose cloud control
> plane* we may read. You can run entirely in Local Mode and still hold a federated cloud grant, and
> that combination is supported — they are not the same switch.
>
> If a cloud read fails with *"No AWS read credentials could be resolved"*, the message names **both**
> ways to fix it: connect a cloud grant, **or** set the variables above. Which one you want depends
> on which of the two axes above you meant to configure.

### 3.3 Preflight Health Check
Run the diagnostic command inside your repository root:
```bash
agent-cli doctor --repo-path .
```
Expected output:
```text
[OK  ] codebase-memory-mcp on PATH  /usr/local/bin/codebase-memory-mcp
[OK  ] AGENT_PLATFORM_API_URL       https://app.vyomgrid.com (default)
[OK  ] AGENT_PLATFORM_PAT set       set (40 chars)
[OK  ] target repo onboarded (.)    codebase-map.json present

All checked prerequisites are satisfied.
```

### 3.4 Execute Local Onboard Command
Copy the command from the repository's onboarding checklist in **Settings → Connected repos** — your
org and connection are already filled in there — and run it from the root of your project:
```bash
export AGENT_PLATFORM_PAT=<paste-your-api-token-here>
agent-cli onboard \
  --repo-path . \
  --org-id <filled-in> \
  --connection-id <filled-in>
```
No copy of the repository on that machine (say, a CI job that hasn't checked it out)? Use
`--repo-url <your repository's address>` in place of `--repo-path .`. That clones it first, using
whatever git sign-in that machine already has, so a private repository fails unless that machine can
already clone it.

If `AGENT_PLATFORM_PAT` is not set, the command prints a `WARNING: AGENT_PLATFORM_PAT is not set`
block and nothing reaches your dashboard — set the token and run it again.

This command:
* Reads your local codebase without pushing code anywhere.
* Builds the dependency and symbol graph (`codebase-map.json`).
* Posts the progress and completion status to your hosted dashboard over secure HTTPS.
* Then, once the scan itself has finished, refreshes your **product's** architecture description —
  drafted from every connected repository at once, not from this one. If nothing your product is
  described from has changed, this step does nothing at all: no rewrite, and no new version for
  anyone to re-sign.

---

## 4. Doing the work in Claude Code (the real plugin, not a hand-rolled prompt)

> **If you use Claude Code, install the plugin rather than prompting it by hand.** The plugin
> ships the skills already wired to the right commands, so there is nothing to improvise. Note that
> `codebase-memory-mcp` is a Python tool installed with `pip`/`uv` — it is **not** an npm package,
> and `npm install -g codebase-memory-mcp` will not work.

### 4.1 Install the plugin

```bash
claude plugin marketplace add Mikhil1990/sdlc-agent-loop-marketplace
claude plugin install sdlc-agent-loop@sdlc-agent-loop-marketplace
```

This gives you seven skills — the same six-agent loop described in Section 1
(`/sdlc-agent-loop:product-understanding`, `incident-learning`, `change-impact`,
`code-correction`, `feature-planning`, `feature-build`), plus a `local-onboard` setup skill. The
plugin's own README, shown when you install it, carries the full prerequisites and the
version-pinning rules.

### 4.2 Finishing setup: `/sdlc-agent-loop:local-onboard`

Once the plugin is installed, ask Claude Code to run the `local-onboard` skill and it chains
the rest for you: it installs the `agent-platform` package at the matching version (Section 3.1),
runs `agent-cli doctor`, and runs `agent-cli onboard-repo` — asking you for your token, organization
id and connection id along the way rather than guessing them.

### 4.3 What's still genuinely manual

- **`AGENT_PLATFORM_PAT`** — you have to mint this yourself, signed in, from
  **Settings → API tokens** (or **Mint a token for this command** in the repository's onboarding
  checklist). It's per-user, so nothing can do this step on your behalf.
- **`claude plugin marketplace add` / `claude plugin install`** (Section 4.1) — the one-time step
  that gets you the plugin (and `local-onboard`) in the first place, so it can't chain itself.
- **`AGENT_PLATFORM_API_URL`** is no longer a manual step — it defaults to
  `https://app.vyomgrid.com`; only set it yourself if you're pointing at a self-hosted
  deployment.

`agent-cli doctor --repo-path .` always tells you exactly what, if anything, is still missing
before you run a skill.

### 4.4 During a live test: one log digest for the agent

When you are testing your app live and want the coding agent to look at what just happened, run
this once (it reads, writes one file, and exits — it never keeps watching):

```bash
az login   # once; the digest reads with your own Azure account
uv run --with azure-monitor-query agent-cli logdigest --file ./logs/app.log \
  --provider azure --workspace-id <log-analytics-workspace-id> --window 30m
```

It merges your log file(s) and the last 30 minutes of Application Insights problems (exceptions,
failed requests, warning-or-worse traces) into one time-ordered `logdigest-<timestamp>.jsonl`,
merges repeated messages into one line with a count, and always writes a short `.md` summary
beside it — the agent reads the summary first. By default only warnings and errors are kept; add
`--all` for everything. Leave out `--provider` for a file-only digest. If the App Insights half
could not be read (Azure SDK missing, `az` not installed, not signed in), you still get the file
half, and the summary opens with **App Insights was NOT read** and the fix. Narrow the cloud half
with `--correlation-id <request id>`.

---

## 5. Security & SecOps Verification Guide (Audit Logs)

How your SecOps or Internal Audit team can verify that VyomGrid operates strictly within read-only boundaries:

### AWS CloudTrail Audit Trail
Query CloudTrail for all calls assumed by the role:
```sql
SELECT eventTime, eventName, userIdentity.arn, responseElements
FROM cloudtrail_logs
WHERE userIdentity.sessionContext.sessionIssuer.userName LIKE 'VyomGridFederatedReadRole-%'
ORDER BY eventTime DESC;
-- The role carries a per-grant suffix (the first 8 chars of your grant's external_id),
-- so match the prefix. A grant connected before 2026-09-04 has the bare name; use `=`.
```
*Expected events:* `sts:AssumeRoleWithWebIdentity`, then only the calls the scopes you granted allow
— `tag:GetResources`, `logs:FilterLogEvents` / `logs:DescribeLogGroups`,
`codepipeline:ListPipelines` / `codepipeline:ListPipelineExecutions`.
*Alert condition:* Any `Create*`, `Delete*`, `Put*`, or `Update*` event (strictly 0 occurrences).

Every call is attributable to us, not to one of your principals. The caller identity is
`arn:aws:sts::<account>:assumed-role/VyomGridFederatedReadRole-<first 8 chars of external_id>/vyomgrid-<first 24 chars of your
grant's external_id>` — **both** the role name and the session name are qualified by your grant's own
opaque external id, so the IAM console and CloudTrail tell the same story and you can tell
which grant a call ran under.

You will also see `AccessDenied` entries for `iam:GetRole` and `iam:ListAttachedRolePolicies`
whenever a grant is validated. Those are **expected**: the validator tries to confirm its own
least-privilege claim and is correctly refused. See *Reading the validate result* above.

### GCP Cloud Audit Logs
In GCP Logs Explorer:
```text
protoPayload.authenticationInfo.principalEmail="vyomgrid-readonly@<GCP_PROJECT_ID>.iam.gserviceaccount.com"
```
*Expected methods:* `google.cloud.resourcemanager.v3.Projects.GetProject`, `google.devtools.clouderrorreporting.v1beta1.ErrorStatsService.ListEvents`.

### Azure Activity Log
Filter by Caller:
```text
Caller == "VyomGrid SDLC Multi-Tenant Application"
```
All logged operations match authorization action `Microsoft.Resources/subscriptions/resourceGroups/read` or `Microsoft.OperationalInsights/workspaces/read`.

---

## 6. Frequently Asked Questions (FAQ)

### Does VyomGrid store copies of our private source code?
* **In Local Mode:** **Never.** Source code never leaves your computer or CI runner. Only AST structural graphs and documentation metadata are shared.
* **In Hosted Mode:** Code is cloned into an ephemeral, memory-limited sandbox solely during an active run and is discarded immediately after analysis.

### What permissions does each Cloud Grant require?
Cloud Grants are strictly **read-only**, and the action list is **closed** — it is derived from the
exact API calls in the shipped code, not from a convenient managed policy. Each feature scope you
tick adds only its own row:

| Feature scope | AWS (built) | GCP (built) | Azure (built) |
|---|---|---|---|
| Infrastructure read | `tag:GetResources` | `roles/cloudasset.viewer` | `Reader` on the resource group |
| Observability read | `logs:FilterLogEvents`, `logs:DescribeLogGroups` | `roles/errorreporting.viewer`, `roles/logging.viewer` | `Log Analytics Reader` on the workspace |
| Pipeline read | `codepipeline:ListPipelines`, `codepipeline:ListPipelineExecutions` | — | — |

**Broad managed read-all policies are rejected, not merely discouraged** — `ReadOnlyAccess`,
`ViewOnlyAccess`, `SecurityAudit` and `roles/viewer` all grant data-plane reads across every service
in the account, which is far more than anything VyomGrid calls. The generated AWS template attaches
no managed policy at all and uses an inline statement instead, so one cannot arrive by accident; the
generated GCP script binds only the roles in this table's GCP column, and never `roles/viewer`.

The pipeline row being AWS-only is deliberate, not an omission: Azure Pipelines authenticates with an
ADO personal access token and GitHub Actions with a GitHub App token, so neither sits on a cloud IAM
plane and neither can be part of a cloud grant. Granting infrastructure visibility never grants CI
visibility.

No policy grants permissions to create, update, or delete cloud infrastructure, or to access storage bucket contents.

### How does VyomGrid handle Supabase when we store sensitive user/clinical data?
VyomGrid enforces a strict separation between application data and observability:
1. We **never** access your application tables (`public.*`), customer profiles, or password hashes.
2. We recommend using **Push Webhooks / Log Drains** to send only incident stack traces to our receiver.
3. If using database-level error enrichment, credentials must be locked down to a read-only role with access exclusively to `logs.error_events`.

### How do we revoke access? (Emergency Offboarding)
Because all access is federated without stored passwords, revocation takes effect immediately upon action in your own console:
* **AWS:** Delete the CloudFormation stack (or the IAM Role and OIDC Identity Provider directly).
* **GCP:** Delete the Workload Identity Pool or remove the impersonation binding from the Service Account.
* **Azure:** Delete the VyomGrid Enterprise Application in your Microsoft Entra ID directory.
* **Supabase:** Delete the webhook endpoint or revoke the `vyomgrid_observer` database role.
* **Git:** Uninstall the app in GitHub (**Settings → Applications → Installed GitHub Apps → VyomGrid → Uninstall**), or revoke the API token in **Settings → API tokens**. For GitLab, Azure DevOps or Bitbucket, revoke the access token in that provider and remove it from your secret store.

**Deleting the grant inside VyomGrid is not revocation.** `DELETE /api/orgs/{org_id}/cloud-grants/{cloud}`
removes *our* record of the trust — it cannot reach into your account, and the trust relationship you
created stays live until you delete it there. The API response says as much, and names the one action
still yours. Revoke on your side first if that is what you mean to do; it takes effect immediately
and needs nothing from us.
