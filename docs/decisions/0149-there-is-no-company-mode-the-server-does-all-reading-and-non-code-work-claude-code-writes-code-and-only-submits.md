# 0149. There is no company mode: the server does all reading and non-code work; Claude Code writes the code and only submits

**Status:** Accepted (decision recorded; nothing built)
**Date:** 2026-09-17
**Supersedes:**
- [ADR 0147](0147-deployment-model-is-derived-from-a-local-connect-flow-never-asked.md) §1–§2: the `deployment_model` field and its derivation go away. §3–§5 (labels at the surface, free text translates or stays open, validate before store), as amended by [ADR 0148](0148-every-asked-enum-field-offers-other-and-free-text-matching-is-whole-word.md), **stand**.
- [ADR 0065](0065-the-hosted-org-is-the-tenant-runtime-routing-config-is-served-from-the-hosted-db.md): only the `deployment_model` (`A｜B｜A-prime`) field of `org_runtime_config` / `TenantConfig`. "The hosted org is the tenant" and the served routing config otherwise **stand**.
- [ADR 0070](0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md) §4 (onboarding runs local-first; the hosted clone is opt-in). §1–§3 and §5 (one git path, per-provider credential adapters, sandboxed hosted clone, write-time URL validation) **stand**.
- [ADR 0133](0133-a-local-connections-onboard-command-runs-against-the-checkout-not-a-fresh-clone.md) in full: there is no local connection and no onboard command to hand out.

**Amends:** [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md)'s default posture. The per-run read-only cache on **our** infrastructure becomes the default, consented to when a repo is connected. "Never a durable, at-rest copy of customer source" **stands**.

**Upholds:** [ADR 0107](0107-a-native-run-carries-the-admission-provenance-that-joins-it-to-its-work-request.md) §3 (the in-chat "apply this to my checkout?" prompt is a confirmation, not an approval), [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §7 (the human-stop cap), [ADR 0069](0069-agent-llm-routing-is-per-workload-class-fireworks-serves-everything-but-code-generation.md)→[0116](0116-the-workload-class-table-is-repinned-onto-live-fireworks-slugs-qwen3p7-plus-does-not-exist.md) class E (code generation stays on the coding tool).

**Raised by:** `deployment-model-workflow-audit-report.md` (2026-09-17) and a follow-up conversation with the product owner the same day.

## Context

The product carried a **company-wide execution switch**. `org_runtime_config.deployment_model` held `A` ("your infrastructure": agents run in Claude Code on the customer's machines), `B` ("VyomGrid-hosted": everything runs on our servers) or `A-prime` (hybrid). It started as the name of the two PR-review setups (a GitHub Action the customer runs, or our webhook). ADR 0065 made it an org field. ADR 0147 derived it from the first `local` repo connection.

Alongside it sat a **second, per-repository switch**, `repo_connections.execution_mode` (`local｜hosted`, ADR 0070 §4). It was asked in the connect form, defaulted to `local`, and was never compared with `deployment_model`, whose default is `B`.

The audit found that neither switch matches how people use the product:

- **Only one line reads `deployment_model`**: `azure_functions.py:92`, which silently skips the PR review for `A`. Schedules, the job queue, gate approvals, the ADO webhook and onboarding follow-up ignore it.
- **Gate approvals queue agent steps on the hosted worker for every org**, including `build`, which is code generation. The worker runs them with `--repo-path .`, i.e. `/app`, VyomGrid's own image, not the customer's repo.
- **A `local` repo's onboarding never triggers product understanding**, because the understanding passes run only on the hosted, DB-direct path.

The owner then stated the actual working model. **Tools are not fixed per company or per person.** Anyone (product, tech, any persona) may have Claude Code today and not tomorrow, and everyone must be able to work either way. The one firm assumption is that **the developer who writes the code for an approved task has Claude Code**.

## Decision

**There is no company mode and no per-repo execution mode. Where work runs depends on the kind of work.**

### 1. Our servers do all reading, understanding and non-code work

- **Reading repos** (onboarding, re-read, push re-index) always runs on our servers, against a per-run clone, using the read access granted when the repo is connected.
- **Everything built from those reads** also runs there: the product brain, derived sections, the generated repo docs and repo profile, the docs mirror.
- **Non-code agent work started from the app, or by an automatic trigger, runs on our servers**: PR review on push, planning from a ticket, scheduled audits and digests, level-2 planning, opening a dossier, plan replays and recycles.
- This work needs a real checkout (the per-run clone), never the worker's own working directory.

### 2. Code is written only by a developer's Claude Code, against their local checkout

- **The app never writes code.** When a plan is approved, the app marks it ready to build and waits for a developer. It never queues a `build` or `correct` job on our servers, and our servers have no code-generation runtime.
- **A local checkout is needed only for code writing.** Nothing else depends on one.

### 3. Anyone with Claude Code may also do non-code work there, and the result always lands in the app

- A person who has Claude Code may draft a plan, run change impact and so on in their own session, on their own model account.
- **The result must reach the app** in the same shape as when the app produced it, so the next person picks it up there. A result that stays on the laptop is a defect, not an allowed outcome.

### 4. Claude Code only submits; approving and sending back happen only in the app

- Claude Code never approves, signs, ratifies or sends back. A plan drafted in Claude Code is **submitted** to the app, and approved there.
- **Drafting is persona-gated, the same as the rest of a workflow (§6) — not open to anyone.** A person may raise a bug or feature idea informally (§6), but once it enters a workflow (planning, task-file drafting, build), only the persona whose slot owns that workflow, or the admin substituting for them, may draft its steps — in the app or in Claude Code. This corrects an earlier draft of this ADR, which said "anyone may draft"; that was wrong. **This is not yet enforced anywhere**: `agent-cli plan`/`level-2` today run for whoever invokes them, with no persona check — only *ratifying/approving* a gate is persona-gated today (`org_personas`, ADR 0053/0063/0100). Adding the check is code work this ADR requires, not a restatement of something already built.
- The prompt before applying changes to the developer's own checkout ("apply this?") **stays**. Per ADR 0107 §3 it is the developer's go-ahead on their own machine, not an approval. The real approvals (plan sign-off, code review gates) stay in the app, within ADR 0094 §7's cap.

### 5. One step, one persona; the first action wins

- Every step in a process belongs to **one** persona slot, so the same step is not worked by two people at once.
- The one overlap is the org admin acting as substitute (ADR 0045). If the admin and the assigned person both act on a step, **whoever acts first wins**, and the other sees it as already done by that person. No merge, no conflict UI.

### 6. A proposal is open to anyone; the workflow it enters is not

- Anyone may raise a bug report or a feature idea — this is not persona-gated, and it is not yet a workflow.
- The moment it is taken up as a workflow (planning, drafting, build, review), §4/§5 apply in full: that workflow's steps are drafted and executed only by the persona whose slot it is, or the admin substituting for them.

## Consequences

**Removed, as code work (not yet done):**
- `org_runtime_config.deployment_model` (column, CHECK constraint, `TenantConfig` field, `ALLOWED_DEPLOYMENT_MODELS`, the Settings row, the ontology `deployment_model` field, and ADR 0147 §2's write in `api_create_repo`).
- `repo_connections.execution_mode`, the connect form's "hosted or local" choice, `local_onboard_command`, the `awaiting_runtime` state, and the `report_over_http` branches of `agent-cli onboard-repo`.
- The `deployment_model == "A"` skip in `GitHubWebhookHandler`.
- Run records stop carrying a mode label.

**Changed, as code work:**
- Every hosted job that reads a repo (`plan`, `level-2`, `open-dossier`, scheduled `audit`/`sre-digest`/`infra-audit`/`pipeline-audit`, replay, recycle) runs against the per-run clone.
- Plan approval (`_approve_feature_spec_build_approval`) stops queueing `build` and instead marks the plan ready for a developer.
- The `feature-planning` skill stops treating an in-chat "looks good" as approval ([SKILL.md:188-192](../../claude_plugin/skills/feature-planning/SKILL.md)); it submits.
- A plan or packet drafted in Claude Code is written to the app, not to a local SQLite.

**Unaffected:**
- Cloud operations stay read-and-propose (ADR 0057).
- Code generation stays class E on the coding tool (ADR 0116).
- The schedule-route allowlist gap the audit found (any member can schedule any `agent-cli` action) is a separate bug fix. This ADR doesn't decide it.
- **Attribution already works.** `POST /api/tokens` already mints a token scoped to one person (`identity.user_id`) and one org, and every write already stamps `identity.email`/`user_id`. A submission from Claude Code using that token is already attributable to one person — §5/§6's persona check has an identity to check against with no new plumbing for *that* part.

**Easier:**
- There is one place each kind of work runs, so no setting can disagree with another.
- An app-only person on a phone gets every non-code capability without anyone installing anything.
- The "waiting for a runtime that doesn't exist" states go away.

**Harder:**
- Our servers now hold a per-run clone for every connected repo, and our model tokens pay for all app-started and automatic non-code work.
- A customer who refuses read access cannot use the app's reading and non-code buttons at all. Read access is a condition of connecting a repo.

**Explicitly deferred to a separate session, not decided here:**
1. **How Claude Code reads server-side context mid-task**: the product brain, generated repo docs, repo profile, docs mirror, dossier and plan (audit finding F7).
2. **The communication contract between the app and the plugin**: what Claude Code can fetch and submit; how a developer learns a task is ready to build (e.g. a "tasks ready for me" request); how a question Claude Code cannot answer reaches the right persona and comes back; the mechanics of §3/§4's "submitted to the app" (there is no `POST /api/packets` or approval-create call today — checked against `agent_core/hosted_client.py`).
3. **GitHub App permission scope.** Checked against `docs/architecture/07-deployment-view.md`: the installed app (`vyomgrid-sdlc`, ADR 0127) has **metadata: read + contents: read only** — it cannot post a PR comment or read an issue. PR comments today go through a *separate*, older app credential (`GITHUB_APP_ID`, the original Model B webhook path, `agent_core/pipeline.py::_model_b_installation_token`). Under §1 (the server always does this work, for every org), these need to become one app with the right scopes, or the split needs to be a decision rather than a leftover of the old two-mode design.

## Rejected

- **Anyone may draft any workflow's steps.** An earlier draft of this ADR said so. Rejected on the product owner's correction: it collapses the same persona ownership that already governs who *approves* a step (§5) onto who may *draft* it, leaving no reason a workflow has an owning persona at all. §4/§6 replace it.
- **Keep a company mode, derived from plugin presence (ADR 0147 §2).** Tool presence is per person and changes over time, so a company-wide value is wrong for some of the company at any moment. The audit showed nothing reliably consumes it.
- **Keep the per-repo "hosted or local" choice.** It asks the admin to answer the same question per repo, defaulted opposite to the company value. Once reading always runs on our servers there is nothing left for it to choose.
- **Let our servers write code for companies without Claude Code users.** That needs a hosted code-generation runtime, a model account for it and a cost model, and the one firm assumption (the developer writing code has Claude Code) makes it unnecessary.
- **Approve in Claude Code for speed.** Two places to approve means two sources of truth for a decision. The app is where decisions are recorded and where sending back happens.
- **Require an app approval for every applied code change.** It adds a third human stop per feature (ADR 0094 §7) and a leave-the-tool round trip for what is the developer's own go-ahead on their own checkout (ADR 0107 §3).
