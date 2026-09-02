# Customer Onboarding & Security Guide

> **Audience:** Engineering Leads, System Architects, Security/DevOps Engineers, and Organization Admins.  
> **Platform:** VyomGrid SDLC Agent Platform (`https://app.vyomgrid.com`)  
> **Security Classification:** Public / Customer-Facing Documentation

---

## ⚡ Fast Track for Startups & Solo Teams (3-Minute Setup)

If you are a fast-moving team looking to get started immediately, follow these three steps:

1. **Sign In**: Go to `https://app.vyomgrid.com`, click **Sign In** (via GitHub or Google Workspace). Your organization is auto-created.
2. **Connect Repo (Local Mode — Zero Code Sent to Servers)**:
   In **Settings → Connected Repositories**, add your repo URL to get your `Connection ID`. Run inside your project directory:
   ```bash
   # Install CLI & verify local dependencies
   pip install "agent-platform @ git+https://github.com/Mikhil1990/AI-Assisted-Software-Development@v0.6.1"
   export AGENT_PLATFORM_API_URL="https://app.vyomgrid.com"
   export AGENT_PLATFORM_PAT="<MINT_PAT_IN_SETTINGS_AND_PASTE_HERE>"

   # Preflight check & local onboard
   agent-cli doctor --repo-path .
   agent-cli onboard-repo --repo-path . --org-id "<YOUR_ORG_ID>" --connection-id "<YOUR_CONNECTION_ID>"
   ```
3. **Ratify Profile**: Open the link displayed in your terminal, review the auto-detected stack, and click **Ratify Profile** in your **Approval Inbox**. You are live!

*(For enterprise infrastructure, federated cloud grants, Terraform modules, and compliance guarantees, see below).*

---

## 1. Security Architecture & Custody Boundary

VyomGrid provides an autonomous six-agent software development lifecycle loop (Product Understanding, Change Impact, Incident Learning, Code Correction, Feature Planning, Feature Build) protected by a dashboard-first human-in-the-loop (HITL) gate.

### 1.1 Data Custody Matrix (What Leaves Your Boundary)

| Data Category | Local Execution Mode | Hosted Execution Mode | Stored on VyomGrid Servers? |
|---|---|---|---|
| **Raw Source Code** | **Never leaves local machine/CI** | Cloned to ephemeral sandboxed memory (`/tmp`) during run | ❌ **Never stored**. Ephemeral sandbox wiped immediately upon completion. |
| **AST & Symbol Graph** (`codebase-map.json`) | Generated locally; metadata summary synced | Generated in sandbox; metadata summary synced | ✅ Stored (Structural symbols, file names, import edges, endpoint routes). |
| **Secrets & Keys** | Resolved via ambient environment on local runner | Ephemeral STS / WIF tokens exchanged in memory | ❌ **Zero customer credentials stored**. No AWS/GCP/Azure/DB passwords. |
| **Cloud Infrastructure** | Read via local `aws`/`gcloud`/`az` CLI | Read via federated short-lived STS tokens | ❌ Configuration metadata cached in-memory during run only. |
| **Production User/Database Data** | **Never accessed** | **Never accessed** | ❌ **Absolute zero access**. No SQL access to application tables (`public.*`). |
| **Error Traces & Incident Logs** | Push webhook payload or local log inspect | Push webhook payload or bounded error query | ✅ Retained in run history for root-cause analysis and postmortems. |

---

### 1.2 AI Model Privacy & Zero-Training Guarantee

Enterprise and healthcare customers (e.g. medical platforms, fintech) require binding guarantees regarding AI training and data leakage:

* **Zero-Training Policy:** VyomGrid connects exclusively to commercial enterprise LLM APIs (Anthropic Claude, OpenAI, Google Vertex AI) with **Zero-Day Data Retention** and contractual agreements that **customer code, prompts, and context are NEVER used for model training**.
* **IP & Content Boundary:** Proprietary business rules, clinical dictionaries, and database rows are isolated server-side. Agents analyze structural code patterns, not underlying proprietary dataset records.
* **Prompt Injection Sandboxing:** All hosted code execution runs inside an unprivileged Linux container sandbox (`agent_core/sandbox.py`) with rlimits, stripped environment variables, network isolation, and ephemeral workspaces.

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
│ 2. Connect Repository      (GitHub App install OR Local-First CLI command)  │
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
│ 5. Ratification & Active   (Admin signs off in Approval Inbox; ready)       │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Step 1: Organization Creation & Sign-in
1. Navigate to `https://app.vyomgrid.com`.
2. Click **Sign In** and authenticate using your corporate SSO, Google Workspace, or GitHub account.
3. Your organization (`org_id`) is provisioned automatically upon first login.
4. The first user to register automatically receives the **Organization Admin** role, granting permission to configure repositories, cloud grants, and runtime settings.

---

### Step 2: Connect Your Repository

In the dashboard, navigate to **Settings → Connected Repositories → Connect Repo**.

#### Option A: Hosted Mode (Cloud Cloned & Sandboxed)
* Choose **Hosted Mode** if you want VyomGrid workers to automatically run indexing, PR reviews, and background analysis.
* Click **Install GitHub App** (or select Azure DevOps / GitLab).
* Grant access to only the specific repositories you want analyzed.
* Access tokens are ephemeral, injected at clone time via `GIT_ASKPASS`, and executed in an isolated sandbox (`agent_core/sandbox.py`).

#### Option B: Local Mode (Zero Code Leaves Your Machine)
* Select **Local Mode** (`execution_mode = local`).
* Enter your repository URL (e.g., `https://github.com/my-org/core-service`).
* The dashboard generates a unique **Connection ID** and displays a single command to run in your local environment (see Section 3 below).

---

### Step 3: Cloud & Observability Connections (By Provider)

VyomGrid operates **two public token issuer anchors**:
* **AWS & GCP:** Federated against our public OIDC discovery endpoint (`https://app.vyomgrid.com/.well-known/openid-configuration` and `jwks.json`).
* **Azure:** Federated via Microsoft Entra Enterprise Multi-Tenant Consent.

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

# 1. Register VyomGrid OIDC Provider (if not already created)
resource "aws_iam_openid_connect_provider" "vyomgrid" {
  url             = "https://app.vyomgrid.com"
  client_id_list  = [var.vyomgrid_grant_audience]
  thumbprint_list = ["9e99a48a9960b14926cc7f3b02e22da2b0ab7280"] # Global DigiCert/Root CA
}

# 2. Read-Only Trust Role
resource "aws_iam_role" "vyomgrid_readonly" {
  name = "vyomgrid-agent-readonly"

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

# 3. Attach Read-Only AWS Managed Policies
resource "aws_iam_role_policy_attachment" "security_audit" {
  role       = aws_iam_role.vyomgrid_readonly.name
  policy_arn = "arn:aws:iam::aws:policy/SecurityAudit"
}

resource "aws_iam_role_policy_attachment" "cloudwatch_read" {
  role       = aws_iam_role.vyomgrid_readonly.name
  policy_arn = "arn:aws:iam::aws:policy/CloudWatchReadOnlyAccess"
}

output "vyomgrid_role_arn" {
  value       = aws_iam_role.vyomgrid_readonly.arn
  description = "Paste this ARN into VyomGrid Settings -> Cloud Grants"
}
```

##### Option 2: 1-Click CloudFormation Template
In **Settings → Cloud Grants → Connect AWS**, click **Deploy CloudFormation**. This deploys the identical IAM Role and OIDC provider automatically into your selected AWS account and region.

---

#### Variation B: Google Cloud Platform (GCP)

##### Option 1: Terraform / OpenTofu (Recommended)
```hcl
variable "gcp_project_id" {
  type = string
}

variable "vyomgrid_org_id" {
  type = string
}

variable "vyomgrid_grant_audience" {
  type = string
}

# 1. Workload Identity Pool & Provider
resource "google_iam_workload_identity_pool" "vyomgrid_pool" {
  workload_identity_pool_id = "vyomgrid-pool"
  display_name              = "VyomGrid SDLC Federation Pool"
}

resource "google_iam_workload_identity_pool_provider" "vyomgrid_provider" {
  workload_identity_pool_id          = google_iam_workload_identity_pool.vyomgrid_pool.workload_identity_pool_id
  workload_identity_pool_provider_id = "vyomgrid-oidc-provider"
  issuer_uri                         = "https://app.vyomgrid.com"
  allowed_audiences                  = [var.vyomgrid_grant_audience]
  attribute_mapping = {
    "google.subject" = "assertion.sub"
  }
}

# 2. Dedicated Read-Only Service Account
resource "google_service_account" "vyomgrid_sa" {
  account_id   = "vyomgrid-readonly"
  display_name = "VyomGrid Read-Only Observer"
}

resource "google_project_iam_member" "sa_viewer" {
  project = var.gcp_project_id
  role    = "roles/viewer"
  member  = "serviceAccount:${google_service_account.vyomgrid_sa.email}"
}

resource "google_project_iam_member" "sa_error_viewer" {
  project = var.gcp_project_id
  role    = "roles/clouderrorreporting.viewer"
  member  = "serviceAccount:${google_service_account.vyomgrid_sa.email}"
}

# 3. Allow Federated Token to Impersonate the Service Account
resource "google_service_account_iam_member" "workload_identity_user" {
  service_account_id = google_service_account.vyomgrid_sa.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principal://iam.googleapis.com/${google_iam_workload_identity_pool.vyomgrid_pool.name}/subject/org:${var.vyomgrid_org_id}"
}

output "workload_identity_provider" {
  value = google_iam_workload_identity_pool_provider.vyomgrid_provider.name
}

output "service_account_email" {
  value = google_service_account.vyomgrid_sa.email
}
```

##### Option 2: `gcloud` CLI Script
Copy and run the 5-line script provided directly in the **Connect GCP** modal inside the web dashboard.

---

#### Variation C: Microsoft Azure

* **Architecture:** Multi-Tenant Microsoft Entra Enterprise Application (Service Principal).
* **Setup:**
  1. In **Settings → Cloud Grants**, select **Azure** and click **Authorize Multi-Tenant App**.
  2. Your Azure Global Administrator accepts the Entra ID consent prompt. This creates the VyomGrid Service Principal inside your directory.
  3. In the Azure Portal or via Azure CLI, assign the enterprise application read-only access to your subscription or resource group:
     ```bash
     az role assignment create \
       --assignee "<VYOMGRID_APP_CLIENT_ID>" \
       --role "Reader" \
       --scope "/subscriptions/<YOUR_SUBSCRIPTION_ID>/resourceGroups/<YOUR_RG>"

     az role assignment create \
       --assignee "<VYOMGRID_APP_CLIENT_ID>" \
       --role "Log Analytics Reader" \
       --scope "/subscriptions/<YOUR_SUBSCRIPTION_ID>/resourceGroups/<YOUR_RG>"
     ```
  4. Paste your **Azure Tenant ID** and **Subscription ID** in the dashboard and click **Validate Grant**.

---

#### Variation D: Supabase (Postgres & Observability)

* **Architecture:** Push-triggered webhook alerts with bounded error enrichment (ADR 0068).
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
2. In the dashboard, open **Settings → Connected Repositories → Product Profile**.
3. Review the plain-language checklist:
   * **Stack & Architecture:** Confirms detected runtimes and main entry points.
   * **Data Sensitivity:** Specify whether the service processes sensitive data (e.g., PII, HIPAA/clinical records, payment card data).
   * **Environments:** Designate production vs. staging branches and domains.
4. Auto-detected values appear with a *"Suggested from repository"* badge. You can confirm them or adjust details with one click.

---

### Step 5: Ratify & Activate
1. Navigate to the **Approval Inbox** (top navigation bar).
2. Review the compiled **Product Profile Dossier**.
3. Click **Ratify Profile**.
4. The system switches from onboarding status to active monitoring.

---

## 3. Local-First Onboarding (Using Your Local Coding Tool)

If your team uses local AI coding assistants (such as **Claude Code**, **Cursor**, **Windsurf**, or a CLI agent), you can run the entire repository onboarding locally.

### 3.1 Local Environment Prerequisites
Ensure you have the following installed on your workstation:
1. **Python ≥ 3.10** and [`uv`](https://docs.astral.sh/uv/) (or standard `pip`).
2. **`codebase-memory-mcp`** (codebase graph engine).
3. **`agent-platform`** CLI tool:
   ```bash
   pip install "agent-platform @ git+https://github.com/Mikhil1990/AI-Assisted-Software-Development@v0.6.1"
   ```
4. **Platform Authentication:**
   * In `https://app.vyomgrid.com`, navigate to **Settings → Personal Access Tokens**.
   * Click **Create Token** (scoped to your organization).
   * Set the environment variables in your terminal:
     ```bash
     export AGENT_PLATFORM_API_URL="https://app.vyomgrid.com"
     export AGENT_PLATFORM_PAT="pat_live_xxxxxxxxxxxxxxxxxxxx"
     ```

### 3.2 Cloud Configuration Variations in Local Mode

When running onboarding and agents in Local Mode, the runtime automatically leverages your ambient developer credentials:

| Cloud / Backend | Ambient Credential Used | Optional Config Parameter |
|---|---|---|
| **AWS** | `AWS_PROFILE` or `~/.aws/credentials` | `export AWS_REGION="us-east-1"`<br>`export AWS_SECRETS_MANAGER_ARN="..."` |
| **GCP** | `gcloud auth application-default login` | `export GCP_PROJECT_ID="my-gcp-project"`<br>`export GCP_SECRET_MANAGER_PROJECT="..."` |
| **Azure** | `az login` (Azure CLI token) | `export AZURE_TENANT_ID="..."`<br>`export AZURE_KEY_VAULT_URI="..."` |
| **Supabase** | Scoped read-only log credentials | `export SUPABASE_DB_URL="postgres://..."`<br>`export SUPABASE_ERROR_TABLE="logs.error_events"` |

### 3.3 Preflight Health Check
Run the diagnostic command inside your repository root:
```bash
agent-cli doctor --repo-path .
```
Expected output:
```text
[OK  ] codebase-memory-mcp on PATH  /usr/local/bin/codebase-memory-mcp
[OK  ] AGENT_PLATFORM_API_URL set   https://app.vyomgrid.com
[OK  ] AGENT_PLATFORM_PAT set       set (40 chars)
[OK  ] target repo onboarded (.)    codebase-map.json present

All checked prerequisites are satisfied.
```

### 3.4 Execute Local Onboard Command
From the root of your project:
```bash
agent-cli onboard-repo \
  --repo-path . \
  --org-id "<YOUR_ORG_ID>" \
  --connection-id "<YOUR_REPO_CONNECTION_ID>"
```
This command:
* Reads your local codebase without pushing code anywhere.
* Builds the dependency and symbol graph (`codebase-map.json`).
* Derives the initial architecture documentation baseline.
* Posts the progress and completion status to your hosted dashboard over secure HTTPS.

---

## 4. Coding Assistant Prompt & Automation Skill

To let your AI coding agent (Claude Code, Cursor, Codex, Windsurf, etc.) handle this process automatically, use the prompt or skill definition below.

### 4.1 Copy-Paste Coding Tool Prompt
Paste this prompt into your AI coding tool when working inside your repository:

```markdown
You are helping me onboard this repository to the VyomGrid SDLC Agent Platform.

Follow these steps precisely:
1. Environment & Stack Detection:
   - Check if `AGENT_PLATFORM_API_URL` and `AGENT_PLATFORM_PAT` are set in the environment.
   - Run `agent-cli doctor --repo-path .` to verify that `codebase-memory-mcp` and CLI dependencies are satisfied.
   - Detect our cloud provider (AWS, GCP, or Azure) from local configs (e.g. `~/.aws`, `gcloud`, `az`, or project files like `main.tf`, `serverless.yml`, `bicep`).
   - Detect if Supabase is used in the project (look for `@supabase/supabase-js`, `supabase/config.toml`, or `SUPABASE_URL` in `.env.example`).
   - If Supabase is present, remind me that VyomGrid requires zero database table access and uses webhooks or scoped error log views only.

2. Onboard this repository:
   - Run `agent-cli onboard-repo --repo-path . --org-id "$ORG_ID" --connection-id "$CONNECTION_ID"`
   - Monitor the output to verify:
     - `repo_reachable`: OK
     - `map_built`: OK (inspect file count and edge count)
     - `docs_bridge`: OK
     - `derive_baseline`: OK

3. Verify completion:
   - Confirm that `codebase-map.json` is generated in the repository root.
   - Report the completion status back to me with the direct URL to inspect and ratify the Product Profile on https://app.vyomgrid.com.
```

---

### 4.2 Automation Skill (`SKILL.md`)
Save the following as `.claude/skills/vyomgrid-onboard/SKILL.md` or `.cursor/skills/vyomgrid-onboard/SKILL.md` in your project to enable a `/vyomgrid-onboard` command:

```markdown
---
name: vyomgrid-onboard
description: Onboard the current repository to the VyomGrid SDLC platform in local mode with cloud stack verification.
---

# VyomGrid Local Onboard Skill

Execute this workflow to connect the current working directory to VyomGrid:

## Step 1: Check Environment
Ensure the required environment variables are present:
- `AGENT_PLATFORM_API_URL` (default: `https://app.vyomgrid.com`)
- `AGENT_PLATFORM_PAT` (Personal Access Token from Settings)

If absent, prompt the user:
> "Please set your `AGENT_PLATFORM_PAT` obtained from https://app.vyomgrid.com/app/settings"

## Step 2: Diagnostic Check
Run:
```bash
agent-cli doctor --repo-path .
```
If `codebase-memory-mcp` is missing:
```bash
npm install -g codebase-memory-mcp
```

## Step 3: Cloud & Supabase Verification
- Detect repository deployment artifacts:
  - AWS: `cdk.json`, `template.yaml`, `serverless.yml`
  - GCP: `app.yaml`, `cloudbuild.yaml`, Cloud Run Dockerfiles
  - Azure: `*.bicep`, `azure.yaml`
  - Supabase: `supabase/` directory or Supabase client libraries
- Confirm that no production database write credentials or clinical/user data tables are exposed.

## Step 4: Run Local Onboard
Retrieve the active `org_id` and `connection_id` from the user or configuration, then execute:
```bash
agent-cli onboard-repo --repo-path . --org-id "$ORG_ID" --connection-id "$CONNECTION_ID"
```

## Step 5: Validate Artifacts
Verify that:
1. `codebase-map.json` exists and contains valid JSON with non-empty `files` and `edges`.
2. The CLI reported `[status=done]` for all pipeline steps.
3. Provide the user with the direct link to ratify their Product Profile:
   `https://app.vyomgrid.com/app/settings/connected-repos`
```

---

## 5. Security & SecOps Verification Guide (Audit Logs)

How your SecOps or Internal Audit team can verify that VyomGrid operates strictly within read-only boundaries:

### AWS CloudTrail Audit Trail
Query CloudTrail for all calls assumed by the role:
```sql
SELECT eventTime, eventName, userIdentity.arn, responseElements
FROM cloudtrail_logs
WHERE userIdentity.sessionContext.sessionIssuer.userName = 'vyomgrid-agent-readonly'
ORDER BY eventTime DESC;
```
*Expected events:* `Describe*`, `Get*`, `List*`, `sts:AssumeRoleWithWebIdentity`.  
*Alert condition:* Any `Create*`, `Delete*`, `Put*`, or `Update*` event (strictly 0 occurrences).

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
Cloud Grants are strictly **read-only**:
* **AWS:** `SecurityAudit`, `CloudWatchReadOnlyAccess`, and read-only pipeline inspection.
* **GCP:** `roles/viewer` (or scoped `roles/run.viewer`), `roles/clouderrorreporting.viewer`.
* **Azure:** `Reader` or `Log Analytics Reader`.

No policy grants permissions to create, update, or delete cloud infrastructure, or to access storage bucket contents.

### How does VyomGrid handle Supabase when we store sensitive user/clinical data?
VyomGrid enforces a strict separation between application data and observability:
1. We **never** access your application tables (`public.*`), customer profiles, or password hashes.
2. We recommend using **Push Webhooks / Log Drains** to send only incident stack traces to our receiver.
3. If using database-level error enrichment, credentials must be locked down to a read-only role with access exclusively to `logs.error_events`.

### How do we revoke access? (Emergency Offboarding)
Because all access is federated without stored passwords, revocation takes effect immediately upon action in your own console:
* **AWS:** Delete the IAM Role or OIDC Identity Provider in your AWS IAM console.
* **GCP:** Delete the Workload Identity Pool or remove the impersonation binding from the Service Account.
* **Azure:** Delete the VyomGrid Enterprise Application in your Microsoft Entra ID directory.
* **Supabase:** Delete the webhook endpoint or revoke the `vyomgrid_observer` database role.
* **Git:** Revoke the GitHub App installation or delete the Personal Access Token.
