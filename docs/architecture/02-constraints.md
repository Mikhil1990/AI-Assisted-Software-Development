# 2. Constraints

*arc42 section 2.*

## Technical constraints

| Constraint | Detail |
|---|---|
| **`ClaudeAgentSDKClient` is Anthropic-only** | It spawns the `claude` CLI subprocess (`agent_core/models/agent_sdk_client.py`), which authenticates against Anthropic (or Bedrock/Vertex if the CLI itself is configured for those). There is no supported way to point that subprocess at Fireworks or another provider. |
| **Model choice lives at the `LLMClient` protocol layer, not inside the SDK** | `agent_core/models/client.py`'s `LLMClient` protocol is what every `BaseAgent` subclass depends on. `ClaudeAgentSDKClient` and the legacy `UnifiedLLMClient` (Fireworks/OpenAI/Anthropic-direct) both implement it — swapping providers is a config change (`AGENT_LLM_PROVIDER`), never an agent code change. |
| **Multi-tenant with no roles yet** | Every `/api/*` route requires an OIDC session cookie or a bearer PAT (`agent_monitoring/auth.py`); `org_id` is resolved from the credential, never from a client-supplied parameter. The former no-login `local` mode was retired outright (phase-b/12 / [ADR 0032](../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md)) — there is no configuration that serves `/api/*` unauthenticated. No roles within an org yet (D6). |
| **The local runtime is required; the hosted app cannot execute** | [ADR 0015](../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) forbids the hosted app from executing agents on its own compute against a durable clone, so `agent-cli` / a client plugin is the execution runtime for every path. This is a *capability* constraint, not a claim about which surface is the product — the hosted web app is ([ADR 0030](../decisions/0030-hosted-web-app-is-the-product-plugin-is-a-support-surface.md)). |
| **Claude Code is the only supported coding tool; the server side never assumes it** | [ADR 0252](../decisions/0252-design-ends-with-an-evidence-page-claude-code-checks-it-against-the-code-in-a-local-mode-a-and-reports-back-one-way.md) (amends [ADR 0031](../decisions/0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)): the local side is one Claude Code skill set, no other coding tool is supported. Nothing in `agent_core` may assume a particular client is the caller (still binding via [ADR 0005](../decisions/0005-llmclient-protocol-as-model-agnostic-seam.md) and [ADR 0008](../decisions/0008-local-first-distribution-via-claude-code-plugin.md)). |
| **Authentication is hosted-only** | [ADR 0032](../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md): every surface, including native skill runs, signs in through the hosted web app and reports runs to the hosted backend. **The monitoring API matches this, in code and in production** — phase-b/12 task 01 deleted the `local` no-login mode; tasks 02–03 (2026-08-29) stood up the Auth0 tenant and cut `app.vyomgrid.com` over, so the live site now serves `/api/*` only to an authenticated caller. |
| **No sandbox network isolation without Docker** | `agent_core/sandbox.py::run_test_command()`'s default subprocess fallback has no real network isolation; Docker mode (opt-in) is the actual isolation boundary. |

## Organizational / process constraints

| Constraint | Detail |
|---|---|
| **Human always merges** | No agent has merge rights. Code Correction and Feature Build only ever open PRs (draft, for Feature Build); a human approval — via the dashboard — is required before any merge. |
| **Two human layers never share one inbox** | Tenant-facing decisions (patch/PR/spec approval) and platform-facing decisions (prompt/template/eval rollout) use different auth, UI, and data boundaries — the Platform Admin persona is deliberately separate from the other seven. See [vision/components/platform-operations.md](../vision/components/platform-operations.md) vs [vision/components/agent-human-platform.md](../vision/components/agent-human-platform.md). |
| **Agent logic never forks per cloud or git provider** | Cloud-specific code is a thin adapter (`cloud_deployment/agent_serverless/adapters/*.py`); git-provider-specific code is a swappable integration. Business logic lives once, in `agent_core`. |
| **No new deployment architecture per use case** | New agents/use cases add an agent module + (eventually) a declarative template — never a new deployment model. |

## Convention constraints

- Build status is tracked with a three-value legend used consistently across this repo's docs:
  ✅ implemented & runnable · ⚠️ code-complete, needs live env / partial · ⬜ not started.
  This architecture description uses the same legend.
- Frequently-changing build status lives in [status/current-implementation.md](../status/current-implementation.md)
  and [roadmap/implementation-plan.md](../archive/roadmap/implementation-plan.md), not duplicated into these arc42 pages —
  arc42 stays narrative-stable and links out for "what's actually built today."
