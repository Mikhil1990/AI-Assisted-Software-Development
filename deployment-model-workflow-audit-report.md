# Audit report — is the A/B deployment switch handled in every workflow?

**Date:** 2026-09-17 · **Mode:** review only (no code, no docs, no commits) · **Brief:** `deployment-model-workflow-audit-brief.md`
**Audited against:** the settled decisions D1–D5 in `deployment-model-fix-brief.md` §3, ADRs 0015, 0026, 0030, 0031, 0044, 0056, 0057, 0059, 0060, 0065, 0069/0116, 0070, 0133, 0135, 0140, 0141.

**Front-door fix status (read, not assumed):** not yet landed. `agent_core/prompts/onboarding_interview/skills/cloud.md:34` still says *"`deployment_model` — always ask"*. The findings below do not depend on it.


> **Resolved by [ADR 0149](docs/decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) (2026-09-17).** The company mode and the per-repo execution mode are both removed. What happens to each finding:
> - **Moot, since the switches are gone:** F1 (the skip is deleted; PR review always runs on our servers), F4 (onboarding always runs on our servers, so its understanding trigger applies), F9, F10 (no hosted code generation), F12.
> - **Still a bug, with its fix now defined:** F2 and F3 (hosted jobs must run against the per-run clone, not `/app`, and plan approval stops queueing `build`); F5 (runs on our servers with a clone); F6 (a Claude Code draft must be written to the app); F8; F11. The F2 schedule-route allowlist gap is a separate bug fix.
> - **Deferred to its own session:** F7 (context) and app↔plugin communication.
> - **Answered:** G1–G3 and G5–G7. G4 falls under "automatic triggers run on our servers".

---

## 0. The headline, before the tables

**The switch almost never gets read.** `grep -rn deployment_model` over `agent_core/ agent_monitoring/ cloud_deployment/ claude_plugin/ vscode_extension/` finds exactly **one** line that changes behavior because of it:

```
cloud_deployment/agent_serverless/adapters/azure_functions.py:92:        if tenant_config.deployment_model == "A":
```

Every other hit either stores it, validates it, shows it, or stamps it on a run record (§3.1). Execution routing is actually decided by a **second, separate switch**, `repo_connections.execution_mode` (`local｜hosted`, ADR 0070 §4). That one is asked **per repository** in the connect form (`ConnectRepoForm.tsx:38,56`), defaults to `local` (`db_sqlite.py:1514`, `db_postgres.py:1482`, `_helpers.py:167`), and **nothing ever checks it against `deployment_model`**, which defaults to `B` (`tenant.py:45`, `_helpers.py:2522,2833`, `db_sqlite.py:1962`). So by default a new org is "VyomGrid-hosted" at the org level and "runs on your machine" for each repo, and no code notices the conflict.

**Your two predictions are both confirmed, and both are `breaks-silently`** (F1, F2). Beyond them, the bigger problem is **approval gates** (F3): when a human approves a gate, the app queues the next agent step on the hosted worker for every org, whatever its mode. The hosted worker then runs it with `--repo-path .`, which inside the container is `/app`, VyomGrid's own image, not the customer's repo. That breaks Mode B too.

---

## 1. Verdict table

✅ correct · ⚠️ partly / by accident · ❌ wrong · — not applicable

| # | Workflow | Mode A correct? | Mode B correct? | Context reaches Claude Code? | Evidence anchor |
|---|---|---|---|---|---|
| 1 | PR review on push / ADO webhook / push fan-out | ❌ PR: silent skip, no nudge (F1). ADO: ignores mode, queues hosted `plan` (F5). Push fan-out: ✅ via `execution_mode` | ⚠️ PR: ✅ queued. ADO `plan` runs against `/app` (F3). Co-located catcher's registry is empty (F11) | — | `azure_functions.py:92-94`; `ado_boards_webhook.py:80-94`; `jobs.py:51-93` |
| 2 | Model A on-demand review + composite GitHub Action | ⚠️ Works, but outside the switch. The Action never reports to the web app (F8) | — | ⚠️ only local map + local AGENTS.md | `github_action/action.yml:77`; `review.py:62-63` (`tenant_id="local"`) |
| 3 | Six-agent loop via native skills | ❌ Planning writes packets and approvals to a **local** DB, but build admission reads the **hosted** one (F6). No channel sends the product brain (F7) | ❌ Code-generation steps run hosted with no checkout and no decided Claude credential (F3, F10) | ❌ context gap (F7) | `plan_build.py:423-482`; `packet_admission.py:102-131`; `native.py:69-107` |
| 4 | Onboarding / first read / reindex | ❌ Map arrives, but the interview, repo profile draft and cross-repo understanding **never start** (F4). "Awaiting runtime" flag ✅ honest | ⚠️ Works only if each repo was set to `hosted`. The default is `local`, so a Mode B org ends up waiting for a runtime it doesn't have (F9) | ❌ `.sdlc-agent/AGENTS.md` is never drafted or fetched for a local run (F7) | `onboard.py:330,405-436,446,534-566`; `_app.py:2093-2123`; `_helpers.py:2671` |
| 5 | AI-led understanding passes (hosted) | ⚠️ Cost class is right (class D, light, non-code) but they never auto-run (F4). ADO→`plan` is class A on our tokens (F5) | ✅ light class D on Fireworks | — | `config/config.example.json` agents table; `onboard.py:855-861` |
| 6 | Job queue & scheduler | ❌ Schedules fire for every org. There is no mode filter and no way for a runtime to pull a job (F2) | ❌ Scheduled `audit`/`sre-digest` run against `/app` (F2, F3) | — | `scheduler.py:40-76`; `orchestrator.py:150-320`; `_app.py:3659-3678` |
| 7 | Approvals / gates / phone path | ❌ Approving a gate auto-queues `build`/`level-2`/`open-dossier`/replay/recycle jobs on the hosted worker (F3) | ❌ Same jobs run with no customer checkout (F3) | — | `_helpers.py:1070,3475-3484,3827,4140`; `_app.py:4096` |
| 8 | Cloud operations (Track C) | ✅ mode-neutral by design | ✅ | — | `cloud_credentials/__init__.py:25-27`; `hosted_client.post_cloud_proposal` |
| 9 | Incident ingestion & observability enrichment | ✅ neutral today. There is no inbound receiver in either mode (A2 / phase-3/03 not built) | ✅ same | ⚠️ enrichment uses local credentials | `incident_learning.py:141-147`; ADR gap G4 |
| 10 | Native run reporting & spool | ⚠️ Spool/flush is sound and binds to the PAT's org. `product-understanding`, `local-onboard` and the GitHub Action send no run report (F8) | — | — | `reporting.py:18-73`; `_app.py:2288-2330` |
| 11 | Context provisioning surface | ❌ No GET exists for the repo profile, blocks/seams/consumers, full baseline sections or dossier sections (F7) | — | ❌ | `agent_core/hosted_client.py` (full endpoint list, §3.3) |

---

## 2. Findings (most severe first)

### F1 — PR push in Mode A produces silence · workflow 1 · lens A · `breaks-silently`

**Evidence.**
```
azure_functions.py:92:  if tenant_config.deployment_model == "A":
azure_functions.py:93:      logger.info("Repo %s uses Model A — skipping vendor-hosted webhook", repo_full_name)
azure_functions.py:94:      return {"status": "ignored", "message": "Repository configured for Model A (customer-hosted)"}
```
Nothing else happens on that path. There is no PR comment, no check run, no approval and no dashboard row. `grep -rn "check.run\|check_run\|agent-cli review" cloud_deployment agent_core/pipeline.py` finds only the log line above. The composite Action (`github_action/action.yml:77`) is the only Mode A way to run a PR review, and nothing checks that a Mode A org has installed it. Only the log line records the skip, and log lines aren't visible to the org.

**Why it's wrong.** Under D1, a Mode A org that connected the plugin but never added the Action gets no PR review at all, and nothing tells it so.

**Smallest fix within existing ADRs.** Keep the skip, and add one thing on the Mode A branch: queue the existing payload-only job (ADR 0059) that posts a single sticky "run `agent-cli review --pr-url …` locally, or add the Action" comment, using the install token the `impact-pr-publish` path already uses (ADR 0064). No model call, so it costs us nothing. *Alternative that needs no GitHub write:* record the skipped PR as a visible, persona-less row in the org's activity feed.

### F2 — Scheduled jobs fire for every org, and for Mode A no runtime can pick them up · workflow 6 · lens A (and B) · `breaks-silently`

**Evidence.**
- `scheduler.py:40-76`: `run_scheduler_pass` queues every due schedule. It reads `tenant_id`, `overlap_policy` and `last_job_id`, and never `deployment_model`.
- `orchestrator.py:150-320`: `JobWorkerPool._run_job` claims any queued job and runs `agent-cli <action>` as a subprocess, with no org or mode filter.
- The hosted process starts all three threads (`_app.py:10-58`, `enable_worker_pool/digest_scheduler/scheduler_loop=True`), and the container entrypoint runs `create_app()` (`docker-entrypoint.sh`).
- **No way for a runtime to pull a job.** The job routes are `POST /api/jobs`, `GET /api/jobs`, `GET /api/jobs/{id}`, `…/pause|resume|cancel` (`_app.py:3477-3617`). None of them claims a job. `agent-cli worker` claims only from its **own local** DB (`orchestrator.py` `_dispatch_loop` → `monitoring_db.claim_next_job`). A Mode A org's scheduled job can therefore only ever run on VyomGrid's worker.
- The scheduled actions default to `--repo-path "."` (`_main.py:205` audit, `:217` infra-audit, `:322` pipeline-audit, `:391` sre-digest). `Popen` sets no `cwd`, so the child runs in the container's `WORKDIR /app` (`Dockerfile:12`). The "audit" reads VyomGrid's own image, in **both** modes.
- **Extra finding while here:** `POST /api/schedules` (`_app.py:3659-3678`) accepts any `action` and any `argv` from any org member (`require_org_csrf_header`, not admin). `POST /api/jobs` is limited to `ALLOWED_HTTP_JOB_ACTIONS = {"impact-pr","reindex-push","plan"}` (`_helpers.py:98`); `ScheduleCreateRequest` (`_helpers.py:101-113`) and `run-now` (`_app.py:3724-3740`) have no such limit. A member can schedule any `agent-cli` subcommand, with any arguments, to run on the hosted worker. This is outside the A/B scope, but it is the same missing gate and it is a security issue, so it is reported here.

**Smallest fix within existing ADRs.** Filter at the one shared point, `enqueue_job` / `run_scheduler_pass`. For a `deployment_model == "A"` org, don't create the job; record a "due on your runtime" state, the same pattern `_mark_reindex_awaited_from_runtime` already uses (`_helpers.py:2637-2645`). Separately, limit schedule creation to the same action allowlist as `POST /api/jobs`. **Whether a Mode A runtime should ever *pull* scheduled work needs a decision** (ADR gap G2), not a patch.

### F3 — Approving a gate queues the next agent step on the hosted worker, for every org and with no checkout · workflow 7 (also 3, 6) · lens A and B · `breaks-silently`

**Evidence (each is a call a human approval triggers):**

| Trigger | Job queued on the hosted worker | Evidence | What it runs against |
|---|---|---|---|
| `feature_spec_build` approved | `build --task-file <path>` | `_helpers.py:1070`; the task file is written to `Path(data.repo_root)/feature-plans/approved` on the **hosted** filesystem (`_helpers.py:1048-1050`) | `--repo-path` default `.` (`_main.py:553`) → `/app` |
| level-1 approved (per repo) | `level-2 --repo-path "."` | `_helpers.py:3475-3484` | `/app` |
| planning questions answered | the recorded replay (`plan`/`level-2`) | `_helpers.py:3818-3827`; the answers file is written under a hosted path | the replay's recorded `--repo-path`, which is a **customer-machine path** when the plan ran natively |
| packet recycled | the recorded `_recycle_action` | `_helpers.py:4140` | the same recorded path problem |
| dossier opened | `open-dossier --repo-url …` | `_app.py:4096`; ignores `execution_mode`; `dossier.py:27-80` is DB-direct plus `onboarder._clone`, so it **can only** run hosted | a hosted clone, even for a `local` connection with no GitHub App install |

`build` is code generation (class E, `feature_build: claude-agent-sdk` in `config/config.example.json`). Running it hosted for a Mode A org is exactly what D5 says must not happen, and there is no customer checkout to build against in either mode.

**Smallest fix within existing ADRs.** One helper, called at each of these five points: for Mode A (or a `local` connection), don't queue the job; record the step as "awaiting your runtime" on the approval or dossier, with the exact command to run (the `local_onboard_command` pattern, `_helpers.py:2718-2740`). For Mode B, the job needs a real checkout, meaning the ephemeral clone `onboard-repo` already does (ADR 0015 our-hosted cache). **How Mode B runs code generation is not decided** (G1).

### F4 — Mode A onboarding never triggers product understanding · workflow 4 · lens A · `breaks-silently`

**Evidence.**
- The customer runtime reports over HTTP (`onboard.py:276-278`, `report_over_http = bool(api_url and pat)`).
- Every understanding step is gated off on that path: `repo_profile` fetch (`onboard.py:330`), interview `run_interview` (`onboard.py:405-436`, `not report_over_http`), repo-profile draft (`onboard.py:446`), profile quality check (`onboard.py:456`), and the `first_read`→`cross_repo` / `new_repo` trigger (`onboard.py:534-566`, `if org_id and connection_id and not report_over_http`).
- The hosted side of that report, `POST …/onboarding-state` (`_app.py:2093-2123`), stamps `last_reindexed_at` on success and **triggers nothing**. It never checks `repos_readiness(...)["all_read"]` and never queues `understand-product`.
- The only other trigger is the admin's manual "Re-run understanding" button (`_app.py:2992-3012`).

**Result.** A Mode A org's repos all show "read", but the Product tab never gets derived sections, proposals or questions unless an admin finds the button. The per-repo interview pass (`moment="repo"`) can't run for a local repo at all, because it needs `clone_dir` (`onboard.py:815-880`).

**Cost check (item 5).** Moving these passes to the hosted side is allowed. `onboarding_interview` and `baseline_deriver` are class D (`glm-5p3-flash`), light and non-code, which is D5's intended "hosted light pass".

**Smallest fix within existing ADRs.** In `api_ingest_onboarding_state`, on a `succeeded` report, apply the same `first_read`/`new_repo` → `all_read` rule `onboard.py:547-554` already applies, and queue `understand-product` (an existing action, `_app.py:3007`). The per-repo evidence pass has no clone to read, so it needs the runtime to upload evidence, or it gets folded into the cross-repo pass over the mirrored docs. That choice is a decision (G3).

### F5 — ADO Boards webhook ignores the mode and runs a heavy planning pass on our tokens · workflow 1, 5 · lens A · `wrong-cost-model` (+ `breaks-silently` in B)

**Evidence.** `ado_boards_webhook.py:80-94` resolves the tenant and calls `enqueue_webhook_job("plan", …)` with no `deployment_model` check (compare `azure_functions.py:92`). The argv has no `--repo-path` (`:85-93`), so the hosted `plan` runs Feature Planning (class A, `deepseek-v4p1-flash`, long-context repo reasoning) against `/app`. For a Mode A org that is our tokens spent on VyomGrid's own source. For a Mode B org it is still the wrong tree.

**Smallest fix.** Mirror the GitHub handler's check. For Mode A, return `ignored` and record the ticket as "plan on your runtime". For Mode B, the plan job needs the connection's clone (same fix as F3).

### F6 — Native planning writes packets to a local DB that build admission never reads · workflow 3 · lens A · `breaks-silently` (PLAUSIBLE: read-verified, not run)

**Evidence.** `_run_feature_planning` creates the `feature_spec` packet and the `feature_spec_build` approval through `monitoring_db` directly (`plan_build.py:423`, `:450-455` `supersede_packet/create_packet`, `:482` `create_feature_spec_build_approval`). On a customer machine `monitoring_db.get_connection()` opens the **local** SQLite. `require_admitted_packet` fetches the packet from the **hosted** app with no offline fallback (`packet_admission.py:102-131`). `hosted_client` has **no** `post_packet` and no approval-create call (§3.3). So a Mode A plan produces a packet and approval the web app never sees, and the next build fails admission. The feature-planning and feature-build skills both run `agent-cli plan`/`build`/`admit-packet` (§3.4).

**Smallest fix.** Add the missing HTTP writes: a `POST /api/packets` (draft) and a build-approval create, following the `post_baseline_section` / `post_profile_answer` pattern with spool fallback, used when `report_over_http`. Treat this like `/api/packets/upload`, which already exists and **never signs**.

### F7 — The product brain can't be fetched from the customer's machine · workflow 11, 3, 4 · lens A · `context-gap`

**Evidence: the complete plugin→hosted surface** (`agent_core/hosted_client.py`):

- **Reads:** `GET /api/runtime/tenant-config`, `/api/packets/{id}`, `/api/dossiers/{id}/required-packets`, `/api/baseline/sections/digest`, `/api/orgs/{org}/products/{id}/profile`, `/api/wiki/pages`, `/api/me`
- **Writes:** `POST /api/runs`, `/api/jobs`, `/api/orgs/{org}/repos/{repo}/onboarding-state`, `/api/cloud-proposals` (+ `/verification`), `/api/baseline/sections`, `/api/profile/answers`, `/api/orgs/{org}/product-profile`, `/api/docs-mirror/files`

**Missing for Mode A:**
1. **Repo profile** (`repo_connections.repo_profile`: build/test commands, the execution contract). No GET exists. `onboard.py:330` reads it only DB-direct, so `.sdlc-agent/AGENTS.md` never materializes on a Mode A machine. The prompts call that file "authoritative" (`feature_build.py:25`, `feature_planning.py:33`, `change_impact.py:64`), and `plan-context` returns `""` when it is absent (`native.py:87-90`).
2. **Blocks, seams and consumers** (`block_realizations`, ADR 0093): no GET.
3. **Full baseline section text**: only the digest.
4. **Dossier sections and level-1 hand-off scope**: only `required-packets` and single packets.

`agent-cli context` and `plan-context` are purely local (`native.py:19-107`: local diff, local map, local AGENTS.md, local `incidents/`).

**Smallest fix.** One read-only, PAT-authenticated `GET /api/runtime/context?repo_connection_id=` returning the repo profile, the product's section text, and the block/seam rows for that repo, in the same shape as `GET /api/runtime/tenant-config` (ADR 0065 §3). `onboard` and `plan-context` would call it when `report_over_http`. Everything it serves is already served to the SPA. Adding the endpoint changes a public surface, so it's an **Ask First** item and needs a map/05 row.

### F8 — Some Mode A work never reports back · workflow 2, 10 · lens A · `breaks-silently` (minor)

**Evidence.**
- `github_action/action.yml` has no `report-run` step and no `AGENT_PLATFORM_*` input (`grep -n "report-run\|AGENT_PLATFORM" github_action/action.yml github_action/docker/entrypoint.sh` finds nothing). `review.py:62-63` writes `tenant_id="local"` to the CI runner's throwaway DB.
- Skills that call `report-run`: devops, incident-learning, sre, code-correction, feature-build, feature-planning, infrastructure, change-impact. **Not** `product-understanding` (runs `onboard-repo`, `sync-docs`) or `local-onboard`. Onboarding reports through `onboarding-state`, so that part is covered. `sync-docs` reports nothing.
- The spool itself is sound: `reporting.py:18-73` flushes oldest-first, spools on a missing PAT, 5xx or timeout, and exits 0. The ingest stamps `tenant_id` and `initiated_by` from the PAT (`_app.py:2288-2330`, `require_org_identity`).

**Smallest fix.** Add `report-run` plus an optional `agent_platform_pat` input to the Action. Add a `report-run` step to the `product-understanding` skill after `sync-docs`.

### F9 — Two switches, opposite defaults, never reconciled · cross-cutting, workflow 4 · lens A and B · `breaks-silently`

**Evidence.** Org default `deployment_model = "B"` (`tenant.py:45`, `_helpers.py:2522`, `_helpers.py:2833`, `db_sqlite.py:1962`, `db_postgres.py:3083`, migration `0026`). Repo default `execution_mode = "local"` (`db_sqlite.py:1514`, `db_postgres.py:1482`, `_helpers.py:167`, `_helpers.py:2671` `or "local"`, `_app.py:1804,2057,2075`, `product_import.py:249`). The connect form asks the A/B question again, per repo (`ConnectRepoForm.tsx:38` `useState<ExecutionMode>("local")`, `:56`).

**Consequences.**
- A Mode B, app-only org that keeps the default repo choice waits forever for a runtime it doesn't have. The checklist says `awaiting_runtime`, which is honest but wrong for this org.
- A Mode A org can pick `hosted` for a repo and get onboarding and code handling on our infra.
- D1 ("the mode is derived state, every workflow consumes it") is broken by the connect form itself: it is a second place that asks the question.

**Smallest fix.** Make `execution_mode` a derived default. When a repo is created, default it from the org's `deployment_model` (`A`→`local`, `B`→`hosted`). Keep the per-repo choice only as the override for `A-prime`, which is exactly what the fix brief's Settings override means. Whether the two fields should merge is G5.

### F10 — Mode B code generation has no hosted runtime decided · workflow 3, 7 · lens B · `adr-gap` (+ likely `breaks-silently`)

**Evidence.** `feature_build` and `code_correction` are `provider: claude-agent-sdk` (`config/config.example.json` agents table). ADR 0069 (superseded by 0116, same class E) justified this as *"the one place a subscription already covers the cost"*, which is a Mode A assumption. The hosted image installs `claude-agent-sdk` as a Python dependency (`pyproject.toml:16`), but `Dockerfile` installs no Claude Code runtime auth, and `docs/architecture/07-deployment-view.md` names no Anthropic credential (`grep -rn "ANTHROPIC_API_KEY\|CLAUDE_CODE_OAUTH" infra/ docs/architecture/07-deployment-view.md` finds nothing). A Mode B `build` job (F3) either fails to authenticate or runs on an undecided credential at undecided cost.

**Fix.** A decision, not code (G1).

### F11 — The co-located webhook catcher reads an empty tenant registry · workflow 1 · lens B · `breaks-silently` (low reach)

**Evidence.** `TenantRegistry` uses the hosted source only when `AGENT_PLATFORM_API_URL` and `AGENT_PLATFORM_PAT` are both set (`tenant_registry.py` `_hosted_enabled`). Otherwise it reads `config/tenants.json`. The hosted image copies only `config/config.example.json` (`Dockerfile`, the `COPY config/…` line), so a catcher co-located on our infra (ADR 0060's second shape, `_webhook_queue.py` docstring) finds no tenants and answers `Tenant not configured` for every org. ADR 0060's default shape is a catcher in the customer's cloud with a PAT, which *does* read `deployment_model` from the hosted DB, so few deployments are affected. But the two sources are not "read consistently" (brief §3, fourth bullet).

**Smallest fix.** When the DB is present and no PAT is set, resolve through `_build_tenant_config_dict` (`_helpers.py:2809-2840`) instead of the file.

### F12 — Run records carry the wrong mode label · cross-cutting · `cosmetic`

**Evidence.** `instrumentation.py:24` defaults `deployment_model="A"`. `history.py:22,65` defaults `"B"`. Every CLI `start_run_record` call leaves it at the default and passes `tenant_id="local"` (`review.py:63`, `plan_build.py` level-2 and build). The **hosted** worker's `build`/`level-2`/`audit` jobs are therefore recorded as `A` / `local`. Native ingest stamps `"native"` (`_app.py:2324,2368`, `_helpers.py:2136`). Only the Model B PR pipeline stamps the real value (`pipeline.py:215`). Run history can't be used to tell what actually ran where.

**Smallest fix.** Hosted workers stamp the job's org and that org's `deployment_model`. The native path keeps `"native"`.

### F13 — Test coverage · cross-cutting · reported only (K7)

There are no tests for the Mode A branch of `GitHubWebhookHandler` producing a visible outcome, for `run_scheduler_pass` by mode, for any gate-approval enqueue by mode, or for the `onboarding-state` ingest triggering understanding. No tests are proposed; that is a separate decision.

---

## 3. Cross-cutting checks (brief §3)

### 3.1 Every `deployment_model` hit, classified

| Class | Hits |
|---|---|
| **Reads the switch** | `cloud_deployment/agent_serverless/adapters/azure_functions.py:92` — the only one |
| **Stamps / sets** | `pipeline.py:215` (run record); `_app.py:712` (Settings PUT); `_helpers.py:2532-2538` (interview write-through, removed by D1); `db_sqlite.py:1979-1997`, `db_postgres.py:3101-3119` (upsert); `db_sqlite.py:132-144`, `db_postgres.py:145-176` (run insert); `_app.py:2324,2368`, `_helpers.py:2136` (`"native"`) |
| **Validates / displays** | `_app.py:673-682`; `_helpers.py:2536`; migration `0026:63-64` CHECK; `tenant.py:45` Literal; `RuntimeConfigSection.tsx:51,74,110,131`; `copy.ts:388`; `types.ts:7,236`; `vscode_extension/src/types.ts:43`; ontology v1/v2/v3 rows |
| **Serves** | `_app.py:614` (GET runtime-config); `_app.py:1734` (GET `/api/runtime/tenant-config`); `_helpers.py:2833` |
| **Asks (D1 removes)** | `onboarding_interview.py:152`; `prompts/onboarding_interview/skills/cloud.md:7,11,22,34,41` |
| **Hardcodes a mode assumption** | `instrumentation.py:24` (`"A"`), `history.py:22,65` (`"B"`) (F12) |
| **Ignores it where it shouldn't** | `ado_boards_webhook.py:80-94` (F5); `scheduler.py:40-76` (F2); `orchestrator.py:_run_job` (F2); `_helpers.py:1070,3475,3827,4140`, `_app.py:4096` (F3); `_app.py:2093-2123` (F4); `ConnectRepoForm.tsx:38` (F9) |

### 3.2 Silent defaults

- `deployment_model` → `"B"` at 6 sites (F9). This is honest only for an org with no plugin. Under D1 it becomes honest once the connect flow writes `"A"`, **but no "plugin connected" record exists to write it from.** `grep -rni "plugin_connect\|plugin_installed\|runtime_seen"` over `agent_core agent_monitoring` finds nothing. The fix brief's step 3 depends on a signal the system doesn't record. Candidate signals that already exist: the first PAT-authenticated `POST /api/runs` or `POST …/onboarding-state`, or a PAT being minted. Picking one is G6.
- `execution_mode` → `"local"` at 9 sites (F9). Wrong for any Mode B org.
- `instrumentation.py:24` → `"A"` (F12).

### 3.3 Plugin↔hosted contract

- **Runtime → hosted:** the full list is in F7.
- **Hosted → runtime:** **none.** There is no push, no job-claim route, and no webhook to a runtime. All hosted→customer effects go through GitHub (sticky comment, `impact-pr-publish`) or email digests.

So Mode A must be fully servable by the runtime→hosted list alone. It isn't: F6 (no packet/approval write), F7 (no brain read), and F2/F3 (queued work needs a hosted→runtime path that doesn't exist).

### 3.4 Commands each skill uses (sync channel per agent)

| Skill | `agent-cli` calls | Result back to the web app via |
|---|---|---|
| change-impact | context, doctor, impact, onboard-repo, report-run | `POST /api/runs` ✅ |
| code-correction | apply-patch, context, correct, doctor, report-run | `POST /api/runs` ✅ |
| feature-planning | admit-packet, build, doctor, level-2, onboard-repo, plan, plan-context, report-run | runs ✅ · **packets/approvals ❌ (F6)** |
| feature-build | admit-packet, apply-patch, build, doctor, impact, plan-context, report-run | runs ✅ · admission reads hosted, and the packet was never written there (F6) |
| incident-learning | context, impact, report-run | runs ✅ |
| devops / infrastructure / sre | admit-packet, infra-audit, pipeline-*, audit, sre-digest, report-run | runs ✅ · `POST /api/cloud-proposals` ✅ |
| product-understanding | onboard-repo, sync-docs | onboarding-state ✅ · **sync-docs ❌ (F8)** |
| local-onboard | doctor, onboard-repo | onboarding-state ✅ · understanding **never triggered (F4)** |

### 3.5 Dual source (ADR 0065 P7)

Runtime with a PAT: hosted DB via `/api/runtime/tenant-config` ✅. Hosted worker `impact-pr` job: same registry, which depends on the worker's env (not verified, U3). Co-located catcher with no PAT: file source, empty in the image ❌ (F11).

---

## 4. ADR gaps — these need decisions (Mode A synthesis), not patches

| # | Flow | What no ADR decides |
|---|---|---|
| **G1** | Code generation in Mode B (`build`, `correct`) | ADR 0069/0116 class E assumes the customer's Claude subscription. Nothing decides what runs code generation for an app-only org, whose credential it uses, what it costs, or whether Mode B offers code generation at all. |
| **G2** | Scheduled and queued work for Mode A | ADR 0023 / phase-4/03 built a hosted scheduler and ADR 0060 keeps the queue hosted. Nothing decides whether a Mode A runtime pulls work (a claim endpoint), is notified, or scheduling is simply unavailable in Mode A. |
| **G3** | Per-repo understanding evidence in Mode A | ADR 0140 §2's `moment="repo"` pass needs a clone. ADR 0070 §4 / 0133 put the clone on the customer's machine. Nothing decides whether the runtime uploads evidence, runs the pass on its own model, or the pass is skipped for local repos. |
| **G4** | Inbound incident receiver (A2) | ADR 0068/0072 say push-triggered with the receiver in A2. ADR 0060 puts catchers in the customer's cloud with a hosted queue. Nothing decides where a Mode A incident is processed once received: hosted worker (our tokens) or runtime. |
| **G5** | `deployment_model` vs `execution_mode` | ADR 0065 (org, A/B/A-prime) and ADR 0070 §4 (repo, local/hosted) each define an execution switch without referring to the other. |
| **G6** | What "plugin connected" means | Fix brief D1 keys the derivation on plugin presence, and no ADR or table defines that record. |
| **G7** | Gate approval → next step (ADR 0024 / 0101 / 0103 §5) | Every approve-then-queue decision was made before A/B was a derived product fact. None says where the queued step executes. |

---

## 5. Unverified

| # | Claim | Why it wasn't verified |
|---|---|---|
| U1 | F2/F3: hosted `audit`/`build`/`level-2` really run against `/app` in production | Read from `Dockerfile:12`, `docker-entrypoint.sh` (no `cd`), and `Popen` with no `cwd`. No job was run on the hosted app, and App Insights wasn't queried. |
| U2 | F6: a native `agent-cli plan` writes the packet to a local SQLite rather than failing | Read from `plan_build.py:423-482`. Not run on a machine with a PAT. The feature-planning SKILL.md may route around it; its full text was not traced step by step. |
| U3 | The hosted worker's `impact-pr` job resolves Mode B tenants correctly | Depends on whether the App Service env sets `AGENT_PLATFORM_PAT`; the env wasn't read. |
| U4 | F10: hosted `build` fails to authenticate | No Anthropic credential found in the image or the deployment docs. The live App Service settings weren't read. |
| U5 | F1: no GitHub-side nudge exists anywhere | Searched `cloud_deployment`, `agent_core/pipeline.py` and `github_action/`. The GitHub App's own configuration (e.g. required checks) is outside the repo. |
| U6 | Real webhook delivery for any mode | R1 `tasks/03` (live deploy) is not built (CLAUDE.md §8). |
| U7 | Graph coverage | Discovery used grep plus direct reads of every cited range. `check_index_coverage` wasn't run, so the "only one reader" claim rests on grep, which is exhaustive for a literal field name. |

---

## 6. One-sentence verdict

The switch carries weight on exactly one line (the GitHub PR webhook). Everywhere else — schedules, the job queue, gate approvals, the ADO webhook, onboarding follow-up — the system quietly assumes Mode B, and then does Mode B badly too, running with no customer checkout; a second per-repo switch that defaults the other way hides the problem.
