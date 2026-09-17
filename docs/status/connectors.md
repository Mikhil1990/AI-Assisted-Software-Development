> Part of [status/current-implementation.md](current-implementation.md) — split out 2026-08-22 so an agent can read one section instead of the whole ledger.

# Connectors required for the closed loop

| Connector | Used by | Status | Notes |
|-----------|---------|--------|-------|
| GitHub API — PR diff read, PR comments, status checks | Change Impact, Code Correction | ✅ have | `agent_core/integrations/github_api.py`, `github_pr.py` |
| GitHub App auth | All GitHub-facing agents | ✅ have | `agent_core/integrations/github_app.py` |
| Git log/blame/diff (local) | Product Understanding, Incident Learning | ✅ have | `agent_core/git_context.py` |
| Codebase knowledge graph | Product Understanding | ✅ have | `codebase-memory-mcp` (installed binary) → `scripts/codebase_memory_to_codebase_map.py` → `codebase-map.json`. Replaced the vendored graphify engine 2026-08-22, [ADR 0010](../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md) |
| Claude Agent SDK (agent runtime) | All four agents | ✅ have | `agent_core/models/agent_sdk_client.py` (`ClaudeAgentSDKClient`) implements the same `LLMClient` protocol (`agent_core/models/client.py`) as the legacy `UnifiedLLMClient`, backed by `claude_agent_sdk.query()` (spawns the `claude` CLI, single-shot/tool-free calls). `agent_core/cli_config.py::load_config` now defaults every `agent-cli` command to this engine; `AGENT_LLM_PROVIDER=fireworks/openai/anthropic` (or `llm.provider` in `config/local.json`) opts back into the legacy direct-HTTP `UnifiedLLMClient`. All four agents (`BaseAgent` subclasses) take the protocol type, so either engine is a drop-in swap via config alone — no agent code depends on a concrete client class. |
| Claude Code plugin (`.claude-plugin/plugin.json` + `skills/`) | All six agents | ⚠️ partial | `claude_plugin/` has all six skills (`product-understanding`, `change-impact`, `incident-learning`, `code-correction`, `feature-planning`, `feature-build`). **2026-08-16 — Feature Planning/Build built natively from the start:** `agent_core/agents/feature_planning.py`/`feature_build.py` plus `claude_plugin/skills/feature-planning|feature-build/SKILL.md`, following the same deterministic-context + native-reasoning split as the 2026-08-12 rewrite below. New deterministic CLI command `agent-cli plan-context` (Product Understanding scoped to any known-related files, plus the full `product-rules.md` as a fallback — no LLM call) backs `feature-planning`; `feature-build` reuses `agent-cli apply-patch`, now generalized with `--draft`/`--pr-title`/`--commit-message` flags (`apply_and_propose_patch()` in `agent_core/agents/code_correction.py` gained the same optional params, defaults preserve `code-correction`'s existing behavior) so it opens a **draft** PR instead of forking the apply/test/push/PR logic. `agent-cli plan`/`agent-cli build` (subprocess, LLM-calling) also exist for CI/headless use, mirroring `agent-cli impact`/`correct`. Plugin bumped to 0.4.0, `claude plugin validate --strict` passes. **2026-08-12 — native SDK rewrite done (change-impact/code-correction):** `change-impact`/`code-correction` no longer shell out to `agent-cli impact`/`agent-cli correct` as a subprocess (which spawned a *second* `claude` CLI process for the LLM call, with no access to the calling session's context). They now use two new deterministic (no-LLM) CLI commands — `agent-cli context` (diff + Product Understanding + Incident Learning as JSON) and `agent-cli apply-patch` (apply/test/push/PR, extracted as `apply_and_propose_patch()` in `agent_core/agents/code_correction.py`) — as thin git/filesystem helpers, while the calling Claude Code session itself writes the impact report / patch, following instructions embedded in each `SKILL.md`. `product-understanding`/`incident-learning` were already native (standalone scripts, no LLM call ever). Remaining gap: the plugin is not yet published/installed anywhere real, and native-path runs don't yet appear in the Agent Monitoring run history/approval inbox (`agent-cli impact`/`correct`, still used by CI/Model A/B, do). **Correction:** the vendored `tools/graphify/graphify/skill.md` is *not* a valid reference — it has no `plugin.json`/`.claude-plugin/`, so it isn't packaged as an installable plugin, only a loose skill file. Its `SKILL.md` frontmatter format is still a fine content reference; the packaging around it is not. |
| Postmortem ingestion (MVP: local markdown folder) | Incident Learning | ✅ have | `agent_core/agents/incident_learning.py` — reads `<repo>/incidents/*.md`, resolves files via frontmatter or `git show --name-only <commit>` |
| Observability connector family (App Insights, CloudWatch, GCP Error Reporting, Supabase, +Sentry/Datadog/PagerDuty/Opsgenie/New Relic on demand) | Incident Learning | ⬜ not started — **unit A6, authorized 2026-08-31** | The reactive arc's live input. See the family table below and [ADR 0068](../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md). Push-triggered, pull-enriched, **never polled**. No longer "deferred until a customer needs it" — A6 is a speculative build on the Track C precedent |
| Branch/PR creation + sandbox test runner | Code Correction | ✅ have | `agent_core/agents/code_correction.py` — generates a patch via LLM, applies it on a new branch, runs a caller-supplied `--test-command`, and only pushes + opens a PR (`gh pr create`) if it exits 0. Never merges. `--test-command` is required for anything past `--dry-run`. |
| Constitution store (lightweight) | Change Impact, Code Correction | ✅ have (minimal) | `constitution/` markdown files already exist; no full CMS needed for this wedge |
| OIDC identity provider (hosted-app auth boundary) | `agent_monitoring` API/SPA — every `/api/*` request ([ADR 0032](../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md)) | ✅ live 2026-08-29 — `app.vyomgrid.com` cut over to Auth0 (phase-b/12 task 03); anonymous `/api/*` → `401` | **Auth0** ([ADR 0043](../decisions/0043-auth0-is-the-identity-provider-for-the-hosted-deployment.md)) — tenant `vyomgrid`, EU region, issuer `https://vyomgrid.eu.auth0.com/`. Two Regular Web Applications: `vyomgrid-prod` (callback `https://app.vyomgrid.com/auth/callback`) and `vyomgrid-local` (callback `http://localhost:8000/auth/callback`). No code names Auth0 — `agent_monitoring/auth.py::load_auth_config` reads a generic OIDC issuer/client-id (`config` or `AGENT_MONITORING_OIDC_*`) + client secret & ≥32-byte session secret via `agent_core/secrets.py::SecretResolver`. Prod secrets: Azure Key Vault `vyomgriddashboardkv` secrets `oidc-client-secret` / `session-secret`. Local dev: [local-dev-auth.md](../constitution/specs/phase-b/12-retire-anonymous-local-path/local-dev-auth.md). A customer self-hosting brings their own issuer ([ADR 0020](../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md) D1). |

### Connectors not yet built (beyond the wedge's four-agent loop)

The table above covers what the current closed loop needs. These are gaps the loop
doesn't need to prove the concept, but that block it from running against a real team's
actual tools instead of a GitHub-only demo repo. Tracked here so they aren't lost, not
because they're scheduled next — see "How to apply" in the wedge memory / discuss with
the user before picking one up.

| Category | Examples | Used by (would be) | Status | Notes |
|----------|----------|---------------------|--------|-------|
| Alternate git providers | Azure DevOps, GitLab, Bitbucket | Change Impact, Code Correction | ⬜ not started | `docs/vision/objective.md` sketches the GitHub→ADO adapter mapping (trigger/diff-fetch/output/CI); no GitLab/Bitbucket mapping exists yet. Everything in `agent_core/integrations/` is GitHub-shaped (`gh` CLI, GitHub REST). |
| Documentation / knowledge sources | Confluence, Notion, Google Docs/Drive, SharePoint | Product Understanding, Constitution Management | ⚠️ partial — **✅ Confluence + Notion built 2026-08-12** | `agent_core/integrations/confluence.py` and `notion.py` (read-only, REST + API-token auth) plus `agent-cli sync-docs --source confluence\|notion` pull pages into local markdown under `constitution/docs/` — a one-time/on-demand sync, not a live per-run query, matching the wedge's local-first architecture. `ProductUnderstandingAgent` now lists any `constitution/docs/*.md` files (title/source/url, via a new `synced_docs` field on `ProductUnderstandingContext`) — unfiltered by relevance to the diff, since these are freeform pages, not graph-traceable code. Google Docs/Drive and SharePoint remain unbuilt; Drive has an MCP connector available but needs the user to authorize it via claude.ai connector settings first. HTML→Markdown conversion (`agent_core/integrations/html_markdown.py`) is a minimal hand-rolled converter (headings/bold/italic/code/links/flat lists) — tables and nested lists degrade to plain text, not a full-fidelity renderer. |
| Incident / observability sources | **See the family table below** | Incident Learning | ⬜ not started — **unit A6** | Promoted 2026-08-31 from one deferred row to a connector *family* with its own unit ([ADR 0068](../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)). Incident Learning still reads only local `incidents/*.md`. |
| Application database | Supabase / Postgres as a queryable app datastore | (undecided) | ⬜ not started | Explicitly **out of scope for A6**, which uses Supabase for logs and error queries only. A separate future unit. |
| Ticketing / project management | Jira, Azure DevOps Boards, Linear | Feature Planning (ticket intake + spec write-back), Feature Build (PR↔ticket linkage) | ⚠️ partial — **✅ ADO Boards built 2026-08-24** (phase-2/03) | `agent_core/integrations/ado_boards.py` (`get_ticket`, `post_spec`) + `cloud_deployment/agent_serverless/adapters/ado_boards_webhook.py::AdoBoardsWebhookHandler` (not wired to a deployed HTTP endpoint yet — local simulator only). `agent-cli plan --ticket-key/--ticket-url/--ticket-provider` writes the generated spec back as a work-item comment (non-fatal on failure) and threads the ticket key/url through `agent-cli build`'s task file into the resulting PR's branch name and title/body. Jira and Linear clients don't exist yet; Code Correction has no ticket-triggered input path, so its PRs still carry no ticket link even though `apply_and_propose_patch()` supports it. |
| Notification / approval routing | Slack, Teams, email | Agent Human Platform (approval inbox) | ⚠️ partial — **✅ Slack built 2026-08-12, ✅ email + digest + rejection write-back + preferences UI built 2026-08-24** | `agent_core/integrations/slack.py` (Incoming Webhook only, no OAuth app/bot) + `agent_core/integrations/email.py` (stdlib SMTP, no new dependency) + `agent_monitoring/notifications.py::notify_approval_created()`/`run_digest_pass()`, wired into all three places a new approval item is created: `cmd_correct`'s `code_correction_pr` approval, the `--require-patch-approval` pre-apply gate's `code_correction_patch` approval, and the chained `code_correction_pr` approval created after a patch approval succeeds (`agent_monitoring/api/`). Slack stays an unrouted single-webhook broadcast, no-op unless `SLACK_WEBHOOK_URL` is set ([phase-d/08](../constitution/specs/phase-d/08-notification-and-async-approval/spec-plan.md) D2). Email is routed per org member (D5), immediate by default for approvals / digest for everything else (D4), no-op unless `SMTP_HOST`/`SMTP_FROM` are set, and only attempted when the caller supplies `conn`/`org_id` — the local no-login CLI path never does, so it is unaffected. A digest-frequency send is recorded as `notification_deliveries.status="queued"` instead of sent immediately; `agent_core/orchestrator.py::DigestScheduler` — a daemon thread structurally identical to `JobWorkerPool`, started/stopped from the same `agent-cli serve` lifespan, per [ADR 0023](../decisions/0023-digest-scheduler-is-a-thread-in-the-existing-process.md) — wakes hourly and sends one bundled email per user for everything queued. Rejecting a PR-backed approval now posts a `gh pr comment` (not `gh pr close`) marking it a blocker with the reason, per [ADR 0013](../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md) — the codebase's prior behavior (`gh pr close --comment`) over-reached the ADR by closing the PR outright; the `code_correction_patch` pre-apply stage still has no PR to write back to (unchanged, correct — no branch exists yet at that point). `GET`/`PUT /api/me/notification-preferences` + a `Notifications` section on the Settings screen let a user set frequency (immediate/digest/off) per event type/channel. Approvals stay pull-based either way, this only adds a push nudge. **v1 is notify-and-link only (D1)** — no approve/reject action from any channel; that plus Teams and per-user Slack routing are deferred to a follow-on spec, per D1. |
| Secrets management | Vault, AWS Secrets Manager, Azure Key Vault, GCP Secret Manager | All GitHub-App/LLM-key-holding agents | **✅ Done (2026-08-17)** | `agent_core/secrets.py::SecretResolver` — additive, not a replacement: every existing `os.environ.get(...)` call site keeps working unchanged; a managed store is one more fallback tried only when the env var isn't set. Each backend's SDK is a lazy import behind its own extra (`aws-secrets`/`gcp-secrets`/`azure-secrets` in `pyproject.toml`, same pattern as `agent_monitoring/db_postgres.py`'s psycopg import) — resolving gracefully returns `None` and logs a warning if the SDK isn't installed, never crashes. AWS/Vault treat the configured secret as a JSON blob holding multiple named keys (the common "one secret, several values" pattern); GCP/Azure treat each `name` as its own secret (their more common one-value-per-secret convention). Wired into `cloud_deployment/agent_serverless/adapters/azure_functions.py::GitHubWebhookHandler` (also covers the GCP adapter, which reuses this same handler) — `GITHUB_APP_ID`/`GITHUB_APP_PRIVATE_KEY` now fall back to the tenant's `environment` (`agent_core/models/tenant.py::TenantEnvironment` — `aws.secrets_manager_arn`/`gcp.secret_manager_project`/`azure.key_vault_uri`, fields that existed in the tenant registry schema with no code ever reading them) instead of failing outright when the env vars aren't set. **Since unit X1 (2026-09-14, [ADR 0127](../decisions/0127-repo-access-runs-through-one-vyomgrid-owned-github-app-an-accepted-exception-to-the-credential-free-posture.md) §1) `GITHUB_APP_ID`/`GITHUB_APP_PRIVATE_KEY` are platform secrets first** — VyomGrid's own App (`vyomgrid-sdlc`), Key Vault references in the hosted App Service — and the tenant store is only the fallback, via the same env-var-then-store precedence (`git_credentials.py::_github_adapter`). The install flow adds `GITHUB_APP_CLIENT_SECRET` (platform secret `github-app-client-secret`, [ADR 0128](../decisions/0128-the-install-callback-proves-the-installation-belongs-to-the-caller-through-github-user-authorization.md)) plus the non-secret `GITHUB_APP_SLUG`/`GITHUB_APP_CLIENT_ID`. Vault is tried process-wide via `VAULT_ADDR`/`VAULT_TOKEN` regardless of tenant, since it's cloud-agnostic. LLM API keys (`cli_config.py::load_config`) and `config/local.json` are untouched — still env-var/config-file only, which is adequate for local single-tenant use; the real gap this closes is the multi-tenant cloud-adapter path. |
| Sandboxed test execution | Container/VM isolation for `--test-command` | Code Correction, Feature Build | **✅ Done (2026-08-16)** | `agent_core/sandbox.py::run_test_command()` — two backends: Docker (opt-in, `sandbox.docker_image` in `config/local.json` or `AGENT_SANDBOX_DOCKER_IMAGE`; network disabled by default, memory/CPU capped via `docker run --network/--memory/--cpus`) and a subprocess fallback used by default (no Docker dependency) with a hard timeout (`AGENT_SANDBOX_TIMEOUT_SECONDS`, default 1800s), best-effort CPU-time/address-space `rlimit`s, and a credential-stripped environment (`ANTHROPIC_*`/`FIREWORKS_*`/`GH_TOKEN`/`SUPABASE_*`/etc. removed so a test run can't casually exfiltrate them). `agent_core/cli_config.py::resolve_sandbox_config()` resolves settings config-file-then-env, same precedence as `load_config`'s LLM resolution. Wired into `apply_and_propose_patch()` (`agent_core/agents/code_correction.py`), the single apply/test/push/PR path shared by Code Correction, Feature Build, and the pre-apply-approval resume flow — no separate wiring needed per caller. Still not full VM-grade isolation (the subprocess fallback has no real network isolation without Docker); Docker mode is the real isolation boundary and remains opt-in since it assumes a suitable image for the target repo's stack. |


### The observability connector family (unit A6)

**All four adapters built 2026-09-01** (spec phase-3/06); the rows below were corrected from ⬜ on
2026-09-03 while reconciling R12 — three of the four filenames in them were wrong as well. A6 still
ships **no inbound receiver**; that is unit A2's job ([ADR 0072](../decisions/0072-a6-ships-no-inbound-receiver-the-first-alert-route-is-a2.md)).

Added 2026-08-31, [ADR 0068](../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md).
Incident Learning (F2) → Code Correction (F4) is code-complete but has **no live production input**
— it reads only `<repo>/incidents/*.md`. This family is that input, and it is the shared substrate
both [phase-3/03](../constitution/specs/phase-3/03-incident-alert-ingestion/spec-plan.md) (unit A2,
the inbound route) and [phase-3/04](../constitution/specs/phase-3/04-frontend-error-digest/spec-plan.md)
(unit A3, the digest) stall on.

**Structure — the Track C adapter pattern, unchanged** (`cloud_query.py` + the three
`*_resource_query.py` adapters): a frozen `query_observability(provider, …)` dispatch, thin
per-provider adapters returning one normalized shape, each SDK a lazy import behind its own
`pyproject` extra, read-only by construction with one consolidated no-mutating-call grep test,
credentials via `SecretResolver` + `TenantEnvironment`.

**Trigger — push-triggered, pull-enriched, never polled.** The monitoring tool notifies us; because
an alert payload carries a rule name and a severity but no stack trace, a **bounded** enrichment
query then fetches that incident's detail. Same topology as
[ADR 0059](../decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md)
— handler enqueues payload only, the worker enriches. **No poller, anywhere in this family.**

| Connector | Used by | Status | Adapter path & notes |
|---|---|---|---|
| Application Insights / Azure Monitor | Incident Learning | ✅ 2026-09-01 | `agent_core/integrations/observability/azure_monitor.py` — one `query_workspace` KQL call over Log Analytics. Alert rules are the push trigger |
| AWS CloudWatch | Incident Learning | ✅ 2026-09-01 | `…/observability/cloudwatch.py` — one `filter_log_events` call. CloudWatch alarms are the push trigger |
| GCP Error Reporting | Incident Learning | ✅ 2026-09-01 | `…/observability/gcp_errors.py` — one `ErrorStatsServiceClient.list_events` call + Cloud Logging. Alerting policies are the push trigger |
| Supabase | Incident Learning | ✅ 2026-09-01 | `…/observability/supabase_logs.py` — one read-only parameterized `SELECT` (`conn.read_only = True`). **Logs and errors only**; Supabase-as-app-database is a separate future unit |
| Sentry · Datadog · PagerDuty · Opsgenie · New Relic | Incident Learning | ⬜ | Same frozen interface, one file each — **first-class members added on demand, not a separate category** |

**Extensible on demand.** The interface is frozen and the shape is normalized to the existing
`incidents/*.md` parse result, so a new provider is one adapter file plus one extra — no change to
`base.py`, to the dispatch, or to any consumer. That is the whole point of making this a family
rather than a connector per consuming spec.


---

### The customer cloud grants (unit R12) — a connector family with no credentials

Added 2026-09-03, spec [phase-b/30](../constitution/specs/phase-b/30-customer-granted-cloud-access/spec-plan.md),
[ADR 0078](../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
+ [ADR 0079](../decisions/0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md)
+ [ADR 0080](../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md).

This is the family that gives Track C (F20) and the observability family (A6) the read access they
both assumed. **What makes it different from every other row on this page is that there is no
credential to hold.** The customer creates a trust relationship in their own console, pinned to this
platform's identity; each read mints a short-lived token against it. We store references —
a role ARN, a provider resource name, a tenant GUID — and nothing that authorizes anything on its own.

Two consequences worth stating outright, because both are easy to lose:

- **Disconnecting here revokes nothing** (VD7). Deleting our row removes our record; the customer's
  IAM role / WIF pool / enterprise application keeps existing and keeps trusting us until *they*
  delete it. That is the property the unit exists to deliver — the customer holds the real
  revocation and needs nothing from us to use it — but it only counts if they are told, which is why
  the Connect-cloud panel's confirm dialog names the action before it fires. Since 2026-09-05 that
  dialog also names, for an `active` grant, **what reconnecting costs**: a fresh audience is minted
  on the next `POST` (VD6), so AWS/GCP console work must be redone. **Azure is the exception and
  says so** — VD6a mints no per-grant value, so reconnecting there is re-pasting the same three
  GUIDs. The AWS revocation command interpolates the grant's own `aws_stack_name`
  ([ADR 0084](../decisions/0084-customer-facing-cloud-artifacts-carry-per-grant-names.md) §1); it
  was a fixed name until then, and named a stack that does not exist.
- **Validation is on demand only** (VD4). There is no scheduled re-validation anywhere, because a
  periodic sweep across every connected org is exactly the poller
  [ADR 0068](../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
  forbids.

| Cloud | Trust the customer creates | Exchange | Status |
|---|---|---|---|
| **AWS** | IAM OIDC provider for our issuer + a role whose trust policy pins **both** this grant's audience and subject with `StringEquals`, and an inline policy holding exactly the granted scopes' actions. Never `ReadOnlyAccess` | `sts:AssumeRoleWithWebIdentity` | ✅ **verified live** 2026-09-03 vs. real account `733267416156`, with a negative control (`logs:DescribeLogGroups` → `AccessDenied` on an `infra_read` grant) |
| **GCP** | Workload Identity Pool + OIDC provider pinning this grant's audience and subject, a service account carrying only the scoped roles, one `principal://` impersonation binding. Never `roles/viewer`, never a `principalSet://…/*` binding | STS token exchange → service-account impersonation | ✅ **verified live** 2026-09-03, with a negative control. Needs `iamcredentials.googleapis.com` enabled — a `403` there is `SERVICE_DISABLED`, not a permission denial |
| **Azure** | An enterprise application in the customer's tenant (`az ad sp create`) plus role assignments **scoped to one resource group** — on Azure the *scope* is the least-privilege control, since `Reader` is `*/read` wherever it lands | Managed identity in **our** tenant → client assertion → app-only token in the customer's tenant ([ADR 0080](../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md)) — **our OIDC issuer has no part in this leg** | ✅ **verified live** 2026-09-03 cross-tenant, with a negative control. **There is no browser consent step and there cannot be one:** `/adminconsent` consents to API permissions and our app deliberately requests none, so it returns `AADSTS1003031` (VD11) |

**Feature scopes:** `infra_read`, `observability_read` on all three; **`pipeline_read` on AWS only**
([ADR 0078](../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md) §5).
That asymmetry is deliberate and permanent — Azure Pipelines authenticates with an ADO PAT and
GitHub Actions with a GitHub App token, so neither is on a cloud IAM plane at all. Do not add an
Azure or GCP pipeline scope for symmetry.

**Not yet proven, as of 2026-09-03:**

- **`observability_read` has never run live on Azure** — the test tenant has no Log Analytics
  workspace, so only `infra_read` was exercised end to end there. The `Log Analytics Reader`
  assignment and the `query_workspace` probe are covered by tests against stubs.
- **The Postgres backend is unexercised for migration `0032`.** Everything ran against SQLite;
  `db_postgres.upsert_org_cloud_grant` was widened in the same shape and is covered by the same
  route tests, but no Postgres deployment has applied it.
- **Three known behaviour gaps carried forward from the AWS field record — all three since closed
**(corrected 2026-09-13, they had been left standing here after their units shipped): a validate
that fails for *our* reason no longer writes `status: invalid` — the fourth status `check_failed`
(F5, unit R13 `tasks/01`, [ADR 0081](../decisions/0081-connector-validation-evidence-is-durable-and-failures-are-classified.md) §2);
the IAM role and stack names now carry the per-grant `external_id` suffix, so two orgs connecting
the same AWS account no longer collide (F4, unit R13 `tasks/03`, [ADR 0084](../decisions/0084-customer-facing-cloud-artifacts-carry-per-grant-names.md) §1);
and the AWS read region comes from the grant's own `aws_regions` list — an empty list **blocks**
validate rather than falling through to `us-east-1` (F7, unit R16, [ADR 0087](../decisions/0087-aws-multi-region-reads-are-per-grant-and-never-silently-default.md)).

Full field records, written from the live runs: [aws-cloud-connect-field-record.md](../help/aws-cloud-connect-field-record.md),
[gcp-cloud-connector-field-report.md](../help/gcp-cloud-connector-field-report.md),
[azure-cloud-connector-field-report.md](../help/azure-cloud-connector-field-report.md).

### The connector remediation pass (unit R15) — the one outbound LLM call, and its redaction boundary

Added 2026-09-04, spec [phase-b/33](../constitution/specs/phase-b/33-connector-remediation-pass/spec-plan.md)
`tasks/01`–`03` (all three built 2026-09-04 — **unit R15 complete**, closing the R13→R14→R15
connector-experience chain),
[ADR 0083](../decisions/0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md).

When a grant above fails to validate, `agent_core/connector_remediation.py::guide(...)` — **the
first LLM call reachable from the hosted platform** — may explain the failure and propose a fix. This
is the egress behaviour a security reviewer will ask about first, so it is stated here rather than
only in the map:

- **What leaves this deployment.** Only a redacted document: the failure class (R13's, never
  re-derived), the cloud provider's error text, the grant's non-secret reference fields, the
  requested scopes and the artifact we generated — **every one of those, after
  `redact_text`/`_redact_document` has stripped and placeholdered every AWS account id and ARN, GCP
  project id and number, service-account email, Azure tenant/subscription GUID, resource-group name,
  and the grant's opaque `audience`/`external_id`** (VD7). The grant's `audience` and `external_id`
  themselves are never even read into the reference fields the pass sees
  (`agent_monitoring/api.py::_remediation_reference_fields`) — redaction is a second, independent
  layer over a value that was already excluded once.
- **Where it goes.** Whichever provider `agent_core/cli_config.py::load_config` resolves for the
  `connector_remediation` agent — Fireworks by default, the same config-only seam every agent uses.
  No new integration, no new vendor relationship: this is the existing `LLMClient` protocol, called
  with a redacted payload instead of a raw one.
- **The one call site.** `ConnectorRemediationPass._egress_call` is the only place
  `self.llm_client.call(...)` is invoked anywhere in the module (`grep -c "self.llm_client.call("
  agent_core/connector_remediation.py` → `1`), and its parameter type — `RedactedText` — is not a
  bare `str`; passing one raises `TypeError` rather than silently egressing.
- **The cache narrows egress over time, on purpose.** A knowledge-base miss is checked against an
  org-wide `connector_remediation_cache` (migration `0037`, keyed on failure class + a redacted
  signature — never `tenant_id`) before any model call; a second org hitting the same failure shape
  gets the cached answer with **no egress at all**. Cache rows hold only the pass's own output and
  the already-redacted query text, so a row is safe to serve to any org regardless of which org's
  failure populated it.
- **It is switchable off.** `CONNECTOR_REMEDIATION_EXTERNAL_LOOKUP=false` stops every call to
  `self.llm_client` — the knowledge base and the cache still answer, and a miss degrades to the
  provider's exact text marked "we don't recognise this," never to a blocked connect flow.
- **It fails open, not closed.** A timeout, an unreachable model, or an off-contract response falls
  back to R13's deterministic classification plus the knowledge base — never blocks the connect
  flow, and never blocks on the switch either.
- **What it never does** (ADR 0083 §1, restated here because it is the question this section exists
  to answer): no tier writes to the customer's cloud, the model never classifies a failure or asserts
  a security property, and a re-rendered artifact (T2, `tasks/03`, built 2026-09-04) always comes
  from the existing deterministic template renderers — never from model-emitted text, verified even
  when the model is stubbed to emit security-artifact-shaped text.
- **T2 and T3 (`tasks/03`, built 2026-09-04) add a second bounded call and a second egress
  boundary.** `agent_core/connector_escalation.py::judge_escalation` is redacted, gated by the same
  switch and timeout, and gated to the *same* three verdicts every time — it never sets a
  `FailureClass` and never authors a template. When it judges the platform's own renderer wrong
  (`verdict == "renderer_bug"`), the pass opens **a PR against this repository** (never the
  customer's) carrying one evidence-only commit — the redacted provider text plus the model's
  sanitised evidence, never a renderer code diff — and a `pr_review` approval routed to the org's
  sre_ops slot. **It never merges or deploys that PR**; a human does, entirely outside the platform
  (ADR 0064). Escalations are deduplicated by failure signature **across every org** (a provider
  change breaks everyone at once) and rate-limited as a backstop, so this can never become one PR per
  affected org.

---

## Connector review — read against the persona-documentation vision (2026-09-13)

A docs-lane review walked every connector family against [product-vision.md](../vision/product-vision.md)
§2/§3/§6 and [spec-ontology.md](../vision/spec-ontology.md)'s persona ↔ arc42 ownership table, under
the premise that connectors' next job is **context management for the documents each persona needs to
do their job**. Findings, in one place so they are not re-derived:

**Built and strong.** The execution-side families — repo access (X3, provider-agnostic clone auth),
code graph, cloud grants (R12, federated and credential-free, all three clouds verified live with
negative controls), pipeline reads, observability adapters (A6, four providers), notifications,
secrets, sandbox, and the connector-experience chain R13→R14→R15 (failure taxonomy, evidence panel,
bounded remediation pass with its redaction boundary). The adapter *patterns* this vision needs are
established and proven: frozen dispatch, thin per-provider adapters, read-only by construction,
push-not-poll.

**The gaps, through that lens — the context side of the house is the thin side:**

1. **Documentation-source connectors are the weakest family relative to their future role.** Only
   Confluence + Notion, read-only, a one-time/on-demand sync into local `constitution/docs/` markdown;
   no live query; Google Docs/Drive and SharePoint unbuilt; the hand-rolled HTML→Markdown converter
   degrades tables and nested lists — the exact shape architecture documents are made of.
2. **No freshness loop from connector content into staleness propagation.** The document layer's core
   capability (D3) fires on baseline-section version bumps; a Confluence page or ticket changing
   triggers no re-sync, no re-derivation, no version bump, no stale flag. The input-gate
   ([ADR 0048](../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md))
   can only compare digests of inputs that were re-fetched. A doc-source push (webhook) trigger would
   be consistent with the no-poller rule.
3. **Sections 02/04/08/09 have neither a drafting agent nor named context sources.** The ownership
   table names a drafting agent per section but never the *sources* that feed it; for 02 Constraints
   and 08 Cross-cutting the raw material lives in exactly the systems (policy registers, internal
   docs) that are not connected. Deciding the source set belongs in those sections' Mode A.
4. **Missing personas imply missing connector families.** No Security/Compliance or Customer
   Success/Marketing persona slots, and no connector path for the context their documents consume
   (policy/compliance registers; support/analytics/product data — the app-database connector is
   still an undecided future unit). SRE/Ops is the one persona whose connector story is fully built
   (Track C + A6).
5. **The reactive arc's context supply is dormant.** A6's adapters exist but nothing push-triggers
   them (A2 is customer-gated), `observability_read` has never run live on Azure, and Postgres
   migration `0032` is unexercised — both still open above.
6. **Git-provider asymmetry vs. the multi-repo brain.** Agent-facing integrations (diff fetch, PR
   comments, status checks) are GitHub-shaped; ADO is partial (webhook + boards); GitLab/Bitbucket
   have nothing. D8's product brain spans repos freely; the executor layer under it does not yet.
7. **Ticketing is single-provider** (ADO only; Jira/Linear gated on A1), and Code Correction's PRs
   still carry no ticket link. PM-side context reaches the platform through the work request (D15)
   or ADO — nothing else.
8. **Cross-tool connectors (objective.md §0) remain unbuilt** — one connector (this platform's own
   agents) feeds `AgentRunRecord`. Correctly long-term.
9. **The realization join has never been pointed at a customer's product** (unit X1) — the
   docs↔code bridge that §6.2 calls the most near-term-shaped idea in the vision is proven only on
   this repo.

Nothing here schedules work: A1/A2/A3/X1 stay gated on [ADR 0033](../decisions/0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md)
as amended, and items 1–4 would each need their own Mode A before any build. The same pass corrected
this file's stale R12 gap list (F4/F5/F7 closed by R13/R16 — see the corrected bullets above) and
struck the playbook's AWS-region row.

---

**2026-09-14 (answer lane) — Claude Code infra guidance on plugin↔app API exchange.** Asked what
official Claude Code infrastructure guidance covers our plugin↔hosted-app sync. Checked the current
docs (code.claude.com). Findings, recorded so the next session doesn't re-derive them:

- Claude Code ships **transport primitives, not a sync framework** — there is no built-in
  state-sync or session-persistence between a plugin and an external app. The sanctioned surfaces
  are: **MCP servers** (pull / request-response; plugin ships `.mcp.json`), **hooks** (lifecycle,
  deterministic, fail-closed), **channels** (push into a *running* session — research preview,
  opt-in `--channels`, org allowlist, events lost when the session closes), and the **Agent SDK /
  headless** mode (the app drives Claude Code, the inverse direction).
- Channels' own docs state events "only arrive while the session is open" — official guidance
  therefore points at exactly our settled posture: the hosted app is the source of truth
  ([ADR 0030](../decisions/0030-hosted-web-app-is-the-product-plugin-is-a-support-surface.md)), the
  plugin is a stateless runtime that pulls on demand and **fails closed when unreachable** (the
  `require_admitted_packet` + `agent-cli doctor` probe pattern). "Perfect sync" via session state is
  not an infra-supported concept; sync must live in idempotent API calls with the app owning state.
- **Channels are not a candidate connector**: they are Claude-Code-specific and preview-gated —
  building on them would break tool-agnosticism ([ADR 0031](../decisions/0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)).
  Our webhook-receiver + queue pattern (ADR 0059, ADR 0068's push-triggered-never-polled rule)
  already matches the channel use case without the tool lock-in.

**Same pass — vendor precedents for "tool integration + own web app" (answer lane, no build).** Four
precedents examined, all converging on the same shape our ADRs already picked:

- **Sentry** (`mcp.sentry.dev/mcp/{org}/{project}`) — one hosted remote MCP, HTTP transport, OAuth
  on every connection; authority is scoped **in the URL** (a project-scoped connection hides its
  discovery tools and defaults every call); one server serves Claude Code, Cursor and VS Code —
  no per-client fork.
- **Linear** (`mcp.linear.app/mcp`) — OAuth 2.1 + dynamic client registration per the remote-MCP
  spec; a separate `/mcp/readonly` endpoint **and** a scope-level read-only variant (requesting only
  `read` yields a token that cannot reach write APIs); PAT/API-key only as a legacy fallback.
- **Supabase** (`mcp.supabase.com/mcp`) — no PAT by default (dynamic client registration); PAT only
  for CI, passed as an `Authorization` header from an env var, never stored in config; feature
  groups and `read_only`/`project_ref` toggled by URL params; **skills (workflow knowledge) and MCP
  (data access) shipped as separate surfaces** — same split as our SKILL.md + API design.
- **Anthropic Remote Control** (claude.ai/code ↔ local session) — the closest topology to ours:
  the web app is a **window into** the local session, execution stays local (our ADR 0015), and
  sync is **reconnect-and-queue**: interruptions queue messages/permission prompts for delivery on
  recovery, take-over is explicit ("another connection took over this session"), one owning
  connection at a time. Not a real-time guarantee, and never a second state store.

**Extracted best practices for our plugin↔app exchange:** (1) the web app hosts the API/MCP server
and owns all state — the plugin is a stateless thin client, zero local database; (2) OAuth 2.1 +
dynamic client registration as default auth, PAT-from-env only for CI; (3) authority shaped into
URL/scopes (read-only endpoint, per-org/per-repo scoping) so an over-scoped token is structurally
impossible; (4) reconnect-and-queue with idempotent operations — our signed packets are already
idempotent artifacts, which matches; (5) sync surfaces are opt-in and admin-gated, never ambient.
Gaps we have not built (no unit, not scheduled): a hosted **remote MCP** surface over the existing
`/api/*` (today the plugin reaches it only through `agent-cli` + PAT), and OAuth-for-the-CLI vs
the current `AGENT_PLATFORM_API_URL`/`_PAT` pairing.

**Correction / clarification (same day, user question):** the "OAuth for the CLI" item above is
**not a missing auth layer** — [ADR 0020](../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md)
already decided it: one identity model (Auth0 via the hosted app, ADR 0032), two credential shapes
(browser ⇒ HttpOnly cookie; non-browser ⇒ revocable bearer PAT minted from web Settings, one
verification point with two extractors). The vendors' dynamic-client-registration OAuth is an
*ergonomic token-delivery* layer, not a different identity system, and ADR 0020 §Decision 5
explicitly anticipates it ("a device-code flow … remains a valid ergonomic upgrade layered on top
later, because it would produce the same bearer credential"). Keeping the REST API as the one
surface is also consistent with the precedents: their MCP servers are thin façades over the same
REST API and auth dependency — a future MCP surface here would be one adapter sharing the same
`require_admitted_packet` validation, never a parallel path (the one-function-two-doors pattern
already used for packet admission).
