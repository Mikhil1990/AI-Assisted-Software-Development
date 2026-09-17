# Audit report — how the Claude plugin actually works with the app (trace, explained, proved)

**Date:** 2026-09-17 · **Mode:** review/explain only — no code changes, no commits, no branches (K7/K8/N18 respected)
**Brief:** `plugin-app-integration-audit-brief.md` · **Output:** this file
**Method:** every step in every sequence was traced in code this session and carries a `file:line`
anchor a reader can open. Where a step exists only in a doc, it is marked **`doc-only`** — that is a
finding, not a footnote. Real executed signals are pasted inline; anything not executed is in §4
Unverified with the reason. Cross-checked against `deployment-model-workflow-audit-report.md`
(prior audit, same day): its findings F1, F3, F4, F6, F7, F8, F10 were **independently re-verified
against code and all hold**; **F9 is now partially stale** (ADR 0147 has landed — see Seq 1, event 5
and Finding C2).

**Real signals run this session (nothing fabricated):**

```
$ uv run agent-cli --help          # exit 0 — 44 subcommands, incl. review, onboard-repo,
                                   # open-dossier, impact, correct, plan, build, level-2,
                                   # plan-context, context, apply-patch, admit-packet,
                                   # report-run, propose-guardrail, reindex-push, doctor
$ claude plugin validate claude_plugin --strict
Validating plugin manifest: …/claude_plugin/.claude-plugin/plugin.json
✔ Validation passed                 # exit 0 — plugin v0.6.11
$ ls claude_plugin/skills/*/SKILL.md | wc -l   → 10 skills
$ ls claude_plugin/commands        → does not exist (0 commands)
$ uv run agent-cli doctor --help   # exit 0 (Seq 1)
$ uv run agent-cli review --help   # exit 0 (Seq 2)
$ uv run agent-cli report-run --help  # exit 0 (Seq 2)
```

Plugin surface facts: **10 skills, 0 commands, 1 hook** (`hooks/hooks.json` → SessionStart
`session_start_repo_profile.py`), manifest `claude_plugin/.claude-plugin/plugin.json` v0.6.11.

**Mode legend used throughout:** **Mode A** = customer's infra, customer's tokens (personas work in
Claude Code; `org_runtime_config.deployment_model="A"`). **Mode B** = VyomGrid-hosted, VyomGrid's
tokens (personas press buttons, often on a phone; default `"B"`). **neutral** = shared hosted-app
surface on both sides of the line. The two switches are **not the same switch**:
`org_runtime_config.deployment_model` (org-level, default `"B"`) and
`repo_connections.execution_mode` (`local｜hosted`, per-repo, default `"local"` — ADR 0070 §4).

---

## 1. The five sequences

### 1.1 Sequence 1 — "A developer connects the first repo"

**1. Org created — founder link only** *(neutral — hosted app)*. In-app org creation is retired:
`POST /api/orgs` 403s unconditionally (`agent_monitoring/api/_app.py:371-382`). The product owner
mints a founder link; the developer lands on `/auth/founder/{token}` (`_app.py:198-210`), signs in
through Auth0, and a zero-org sign-in plus the consumed token creates the org and the admin member
(`_app.py:262-331` → `db.consume_founder_link` `db_sqlite.py:1490-1499`, `create_org` +
`add_org_member(role="admin")` `db_sqlite.py:1376-1404`). **`deployment_model` is not decided
here** — the default `"B"` lives at read/write sites (`_helpers.py:2549-2552`, `:2878`;
`agent_core/models/tenant.py:45`). Failure: an expired/consumed/mismatched founder token degrades
to a zero-org waiting screen, no error page (`_app.py:305-314`).

**2. Plugin installed on the customer machine** *(Mode A side)*.
`claude plugin marketplace add Mikhil1990/sdlc-agent-loop-marketplace` → `claude plugin install
sdlc-agent-loop@…` (`docs/status/plugin-packaging.md:42-46` — private org-scoped marketplace, a
separate repo; no `marketplace.json` exists in this monorepo). 10 skills ship; `local-onboard` is
the onboarding one and cannot install the plugin itself (`claude_plugin/skills/local-onboard/SKILL.md`
lines 5–7). Failure: no plugin → the Mode A side cannot run at all; the app keeps working app-only.

**3. `agent-cli` auth — the PAT binds the runtime to the org** *(neutral decision; PAT lives on the
Mode A side)*. Settings → API tokens (`TokensSection.tsx:67-81`) → `POST /api/tokens`
(`_app.py:2230-2248`): the token is stored hashed and **org-bound at mint time**
(`api_tokens.org_id = identity.org_id`) — this is the whole org-binding chain of ADR 0032 applied to
the runtime: Auth0 sign-in in the hosted app → mint PAT → `export AGENT_PLATFORM_PAT=…`; the CLI
sends `Authorization: Bearer` and the server stamps `tenant_id`/`initiated_by` from it
(`agent_core/hosted_client.py:37-79`; `_app.py:2318-2331`). Plaintext shown once via
`MintedTokenReveal` (`TokensSection.tsx:21-45`), reused inline by the onboarding checklist
(`OnboardingPanel.tsx:484-516`). Failure: PAT lost before copying → mint another; wrong PAT → 401 →
runs land in the local spool, never the dashboard.

**4. Preflight: `agent-cli doctor`** *(Mode A side)*. Checks `codebase-memory-mcp` on PATH,
`AGENT_PLATFORM_API_URL` (defaults to the hosted app, `hosted_client.py:22-28`), `AGENT_PLATFORM_PAT`
set, hosted reachable + PAT accepted (`probe_hosted`), and with `--repo-path` that
`codebase-map.json` exists. Real `--help` output in the header block. Failure: non-zero exit naming
each failed check; packet-gated agents fail closed until the hosted probe passes.

**5. Repo connected — where both switches are decided** *(neutral decision, split consequence)*.
`ConnectRepoForm.tsx` — provider radio, and **GitHub-only** "Where should onboarding run?" radio
defaulting to `"local"` (`:38`, `:97-115`); non-GitHub providers are local-only by construction
(`:146-156`). Submit → `POST /api/orgs/{org_id}/repos` (`_app.py:1750-1772`, admin-gated, URL and
mode validated `_helpers.py:2674-2678`, `:2775+`) → `repo_connections` row, default
`execution_mode="local"` (`_helpers.py:167`, `db_sqlite.py:1499-1522`), **no credential field**
(ADR 0070 §2). **`deployment_model` is decided here by derivation** — ADR 0147, built:
`_derive_deployment_model_from_connect` (`_helpers.py:2591-2605`, called at `_app.py:1770`) writes
`deployment_model="A"` when a **local** connection is made and the org is still at unset/`"B"` —
one-way, never overriding an explicit `A-prime` Settings override. A hosted connect leaves `"B"`.
Failure: bad URL → 422 surfaced in the form; non-admin → 403.

**6. GitHub App install — hosted branch only** *(Mode B side)*. Only for `execution_mode="hosted"`
GitHub repos: `POST …/repos/{repo_id}/github-install` (`_app.py:1789-1824`) issues a signed
15-minute state; the callback (`_app.py:1846-1907`) verifies admin role and **ownership** through a
one-time user token (ADR 0128) and writes `repo_connections.github_installation_id` — the only
thing persisted (ADR 0127). Failure: every refusal names its reason and writes nothing
(`_INSTALL_REFUSALS`, `_app.py:1826-1844`); a closed tab leaves "install not finished" with a resume
button (`ReposSection.tsx:31-36`).

**7. First read / map build — the run, two branches.** Entry: `POST …/repos/{repo_id}/onboard`
(`_app.py:1910-1940`) → `enqueue_reindex_job` (`_helpers.py:2701-2746`), which reads
`execution_mode` — **the only branch point in this sequence**:

- **7a. `hosted` (Mode B).** Job row `onboard-repo` enqueued (queued duplicate reused,
  `_helpers.py:2727-2737`); checklist pre-written `{status:"queued", job_id}`
  (`_helpers.py:2748-2757`). The hosted worker (`JobWorkerPool._run_job`,
  `agent_core/orchestrator.py:233-260`) spawns `agent-cli onboard-repo` with no `cwd` → the
  container's `/app`. No PAT env there → `report_over_http=False` (`agent_core/cli/onboard.py:276-278`)
  → **DB-direct**: every step persisted into `repo_connections.onboarding_state`
  (`onboard.py:291-320`); per-provider credential resolved and GIT_ASKPASS-injected
  (`onboard.py:350-364`; ADR 0070 §2), clone+index sandboxed (`onboard.py:369`, `:489-502`).
  Steps: `repo_reachable` (redacted stderr, `agent_core/agents/onboarding.py:386`), `map_built`,
  `docs_bridge`, then best-effort extras (docs mirror D7, repo interview, repo-profile draft D9,
  quality checks). Success stamps `last_reindexed_at` (`onboard.py:541`). **What the user sees:**
  "Waiting to start" while queued, then per-step detail; SPA polls every 2 s while
  `queued`/`running` (`OnboardingPanel.tsx:340`, `:243-253`). Failure: the blocking steps are
  `repo_reachable`/`map_built`/`derive_baseline` (`OnboardingPanel.tsx:118`); a job that dies
  before writing state is failed by `_fail_queued_onboarding_state` (`orchestrator.py:323-331`).
- **7b. `local` (Mode A).** Nothing is enqueued; `onboarding_state.awaiting_runtime=true`
  (`_helpers.py:2682-2692`) and `/onboard` returns the exact command to run
  (`_app.py:1934-1937`; `_helpers.py:2763-2784`):
  ```
  export AGENT_PLATFORM_PAT=<paste-your-api-token-here>
  agent-cli onboard --repo-path . --org-id <org> --connection-id <id> --scan-root <root>[ --reindex]
  ```
  The developer (or Claude Code via `local-onboard`, which demands the PAT first) runs it against
  their own checkout with ambient git credentials (ADR 0133). Steps report over HTTP:
  `POST …/onboarding-state` (`_app.py:2094-2124`) — the ingest **clears `awaiting_runtime`**
  (`:2115`), fills `default_branch`, stamps `last_reindexed_at` on success (`:2120-2121`). Offline
  → fail-open spool `~/.agent-platform/spool/onboarding-state.jsonl`, flushed next run
  (`onboard.py:280-285`). **What the checklist shows while waiting on the runtime:** status stays
  `not_started` with the command always rendered plus "Mint a token for this command" and the
  warning *"Without a token the run finishes but reports nothing, and this checklist stays empty."*
  (`OnboardingPanel.tsx:440-450`, `:504`). **No auto-refresh in this state** — the 2 s poll only
  runs for `queued`/`running` (`:243-253`), so the completed local run appears only after manual
  reload (Finding C6). Failure without a PAT: loud 5-line terminal banner
  (`onboard.py:338-346`), nothing on the dashboard.

**8. AI-led understanding — three moments, and whose tokens** *(Mode B side, even for Mode A
orgs — Finding C1)*. At the end of `cmd_onboard_repo`, **DB-direct only** (`… and not
report_over_http`, `onboard.py:534`), the trigger (`webhook`/`reread` stop; `first_read` continues
only when `repos_readiness(conn, org)["all_read"]` against the admin's declared
`expected_repo_count` (ADR 0139, `_helpers.py:2309-2334`); `new_repo` always runs — `onboard.py:398-422`,
`:549-556`) maps to a moment: per-repo pass, cross-repo pass, or fit pass (`onboard.py:815-912`;
ADR 0140 §2 / 0141 §3). LLM: `load_config(agent="onboarding_interview")` (`onboard.py:846-856`) →
Fireworks `glm-5p3-flash`, class D, max_tokens 12000 (`config/config.example.json`). On the hosted
worker the key is **VyomGrid's**; a customer runtime would use its own (`cli_config.py:101`) but
the code never reaches the interview there (C1) — so in practice the AI-led understanding always
runs on VyomGrid tokens. Stored: proposals → `product_profile_answers`, questions →
`product_questions` (`db_sqlite.py:3015-3040`), `product_profiles.last_understood_at` stamped.
Failure: no LLM credential → `RuntimeError` up front; `cross_repo`/`new_repo` exit 1 loudly
("product baseline sections… not derived", `onboard.py:576-581`); a `repo`-moment failure is
swallowed best-effort.

**9. Questions asked → answered** *(neutral — hosted UI)*. `GET/POST /api/products/{id}/questions…`
(`_app.py:2880-2931`) feed Product's "Questions for you" (`Product.tsx:1477+`); a `fact_key` answer
writes through to `org_runtime_config` (member + admin-only field → 403, question stays open,
`_helpers.py:2607+`). Until `all_read`, the card shows "N of M repositories read — questions start
once every repository is read" (`Product.tsx:1425-1438`). Failure: stale answer → 409
`ProductQuestionResolved`.

**10. Baseline sections drafted** *(Mode B side — hosted worker, VyomGrid's tokens)*.
`derive_product_sections_from_inputs` (`agent_core/agents/product_import.py:733-810`) drafts arc42
§01/§03/§12 (+ §11 from the mirrored `incidents/**` corpus, ADR 0136) from **product-scoped stored
inputs** (ADR 0135). Per section: input digest gate → skip if unchanged; else `BaselineDeriver`
(class D) drafts, upserts, D3 staleness recompute. Stored: `baseline_sections` rows,
`status='observed'` — agent-derived sections can never go stale; only a human signature ratifies
and can (ADR 0035/0047). Hand-overwrite of a derived section is refused (ADR 0144,
`_helpers.py:2568+`).

**Summary — who executes what, whose tokens:**
- **Mode A:** the customer's own runtime (Claude Code plugin / `agent-cli`, VyomGrid-minted PAT)
  builds the map on their checkout with ambient git credentials and reports per-step state over
  HTTP; **the AI-led understanding, questions and baseline drafting do not run for them at all
  today** (C1) — when forced via Re-run understanding, they run hosted on **VyomGrid's** Fireworks
  tokens.
- **Mode B:** the hosted worker executes everything — enqueued `onboard-repo`, sandboxed clone with
  a VyomGrid-resolved credential (GitHub App token / secret-store PAT), map, docs mirror,
  interview, questions, derivation — all LLM passes on **VyomGrid's** Fireworks key; the developer
  presses buttons.

### 1.2 Sequence 2 — "A developer pushes a PR" (Mode A org)

**1. GitHub delivers the PR webhook — to the Function App catcher, not the hosted app.** GitHub
POSTs to the `github-webhook` route (`cloud_deployment/agent_serverless/adapters/azure_functions.py:218`);
per ADR 0060 the catcher may stand alone in the *customer's* cloud. Signature validated
HMAC-SHA-256 (`:15-22`, `:48-50`); non-PR actions filtered (`:71-73`); tenant resolved by repo
full-name / installation id (`:87`, `:125-131`). Nothing stored. Failure: bad signature → 401
(`:207-209`); unregistered repo → 404 "Tenant not configured" (`:88-90`).

**2. The Mode A skip — the event dies here, silently.** `azure_functions.py:92-94` (verified):
```python
if tenant_config.deployment_model == "A":
    logger.info("Repo %s uses Model A — skipping vendor-hosted webhook", repo_full_name)
    return {"status": "ignored", "message": "Repository configured for Model A (customer-hosted)"}
```
`"ignored"` maps to HTTP 200 (`:203-206`), so GitHub stops retrying. **Nothing is stored** — no job,
no activity row, no PR comment, no check run; the only record is a server log line the org cannot
see. This is prior audit F1, re-verified, still true (**C3**). *(Mode A.)*

**3. What tells the developer's Claude Code to review locally: nothing.** There is no
hosted→runtime channel at all (`hosted_client.py` is one-way runtime→hosted); the plugin's only
hook is SessionStart and points at a local file; **zero mentions of `agent-cli review` across all
10 skills**. The only automated Mode A path is the composite GitHub Action
(`github_action/action.yml:77`: `agent-cli review --pr-url …`), which the customer wires into their
own workflow by hand (`github_action/README.md:21-31`) — nothing checks they did. Real `review
--help` output captured. Failure mode: silence. *(Mode A.)*

**4. The review runs — two ways, and the Action one never reports back.**
- *Manual:* `cmd_review` (`agent_core/cli/review.py:20-93`) fetches the diff via `gh pr diff`
  (`:33`), runs `PRReviewAgent` on **the developer's own Fireworks key** (`:57-78`, ADR 0121
  workload classes), prints/writes the report. Run record **locally only**:
  `start_run_record(tenant_id="local", …)` (`:62-68`), `deployment_model` defaulting `"A"`
  (`instrumentation.py:24`). It never POSTs, never opens a `pr_review` approval, never comments.
- *Action:* `action.yml:5-40` has **no `AGENT_PLATFORM_*` input and no `report-run` step** (whole
  file read) — the run record goes to the runner's throwaway DB with `tenant_id="local"`
  (`review.py:62-63`); the PR comment is posted by a **third-party step in the customer's workflow**
  (`marocchino/sticky-pull-request-comment@v2` over `impact-report.md`, `github_action/README.md:26-31`).
  Prior audit F8 re-verified, still true (**C4**). *(Mode A — customer tokens.)*

**5. The result gets back into the app — only if a human runs `agent-cli report-run`.**
`cmd_report_run` (`agent_core/cli/reporting.py:15-95`): flushes the spool oldest-first first
(`:29-32` → `_flush_spool`, `agent_core/cli/_common.py:176-203`), POSTs `{api_url}/api/runs` with
the bearer PAT (`hosted_client.py:37-79`). Fail-open by design: rejected PAT, unreachable host, 5xx
or timeout → append to `~/.agent-platform/spool/runs.jsonl` and **exit 0** (`reporting.py:86-95`;
spool caps 500 lines / 5 MiB, `_common.py:142-173`). Failure: with no PAT the record still spools
but the "spooled" message only prints when a PAT is set (`:87-94`), and a spool with no PAT is
never flushed — silently lost. *(Mode A — the developer's PAT, ADR 0044.)*

**6. Ingest: the app stores a row, not the review.** `POST /api/runs` (`_app.py:2288-2349`):
terminal statuses only; `tenant_id`/`initiated_by` stamped from the PAT identity, never the body
(`:2318-2331`); `deployment_model` stamped `"native"` (`:2325`); supplied `dossier_id`/`packet_id`
verified to belong to the caller's org, else 404 (`:2307-2315`). **The report text is dropped** —
only `report_chars=len(body.report)` is kept (`:2330`). No approval, no notification. *(neutral
store, Mode A origin.)*

**7. Where it becomes visible: Activity and the run list — and that's all.** `GET /api/runs`
(`_app.py:3222-3234`), `GET /api/runs/{id}` (`:3236`), merged feed `GET /api/activity`
(`:3506-3525`, SSE `:3536+`) rendered by `Activity.tsx`. The developer sees "a `review` run
succeeded on repo X, PR #N, by ⟨email⟩" — **the review's content exists nowhere in the app** (**C5**).

**8. The PR-comment machinery exists but Mode A can never reach it.** The `pr_review` gate is
produced only by the Mode B `impact-pr` job (`cmd_impact_pr` → `create_pr_review_approval`,
`agent_core/cli/impact.py:130-156`); a human's approve enqueues `impact-pr-publish`
(`_helpers.py:1083-1108`) and the worker posts the one sticky comment with the GitHub App
installation token (`impact.py:162-211` → `pipeline.py:155-185`). Native Mode A ingest creates no
approval, so a Mode A review can never be commented through the app. *(Mode B only.)*

**Mode B contrast (one line):** when `deployment_model != "A"`, the same handler enqueues an
`impact-pr` job — payload-only identifiers per ADR 0059 (`azure_functions.py:106-112` →
`_webhook_queue.py:34-55`) — and the hosted worker runs PU→CIA on VyomGrid's Fireworks key with the
GitHub App installation token, parking the report in the `pr_review` gate of step 8.

**Summary — who executes what, whose tokens:**
- **Mode A:** the developer's Claude Code / `agent-cli` does everything on their machine with their
  Fireworks key and `gh` auth; the hosted app only records what a manual `report-run` tells it (a
  terminal run row stamped `"native"`, report text dropped) — and the webhook does nothing but log
  and return 200.
- **Mode B:** GitHub's webhook enqueues; VyomGrid's hosted worker runs the analysis on VyomGrid's
  Fireworks key with the VyomGrid GitHub App installation token, parks it in a `pr_review` gate,
  and a human's approval makes the worker post the sticky comment with the App token.

### 1.3 Sequence 3 — "A PM requests a feature from the app on their phone" (Mode B)

**Headline:** this chain as shipped breaks twice, silently, before any human besides the PM is
involved — **N4** (the `open-dossier` job's clone passes no git credential, so any private repo
fails at the first hosted step) and **N5** (hosted `level-2`/`build` hardcode `tenant_id="local"`,
so the `feature_spec` packet and the PM's approval land under tenant `'local'` in the hosted DB,
invisible to the org — the chain stalls after level-2 even when everything else works). All steps
below are on the **Mode B side**.

**1–2. PM raises and submits the request.** The sidebar "Raise a request" opens
`RaiseRequestModal` (`Nav.tsx:77-84` → `RaiseRequestModal.tsx:47-65`): textarea + work-kind
dropdown (nine D15 kinds, `:23-33`) + repo selector + optional PR URL. `openDossier(...)` →
`POST /api/orgs/{org}/repos/{repo}/dossiers` (`:74-78`). Failure: repo-list fetch fails silently to
an empty list (`:60`), submit stays disabled.

**3. The hosted app stores the work request and queues the first job.**
`api_open_dossier` (`_app.py:4040-4105`): validates `work_kind` and membership, resolves the org's
product, creates the dossier with `work_kind`/`request_text`/`requested_by` (`:4069-4074`) —
**there is no `work_requests` table**; the request is three nullable columns on `dossiers`
(migration `0047_dossier_work_request.py:33-35`); "the request IS the level-1 approval" is the
ADR 0104/phase-d/23 framing (`doc-only`), the code join being the dispatch at `:4304-4309`. A
session is opened 1:1 (`:4078-4087`), then the `open-dossier` job is enqueued with
`--repo-url --scan-root --org-id --dossier-id --connection-id [--pr-url]` (`:4088-4100`). **Neither
`deployment_model` nor `execution_mode` is read here** — the job queues hosted unconditionally
(prior F3/F9 confirmed for this step). Phone: navigates to the dossier page, which polls every 3 s
(`Dossier.tsx:1083-1092`).

**4. The hosted worker claims and runs the job.** `JobWorkerPool` claims via `db.claim_next_job`
(`orchestrator.py:215-231`) and spawns the CLI with **no `cwd`** (`:233-250`) → the container's
`WORKDIR /app`. The pool runs because the entrypoint boots the app with `enable_worker_pool=True`
(`docker-entrypoint.sh`).

**5. `cmd_open_dossier` gathers the dossier's evidence.** (`agent_core/cli/dossier.py:27`.) Reads
the work kind/write-up (`:63-69`), makes an ephemeral clone + map — **passing no credential**
(`onboarder._clone(args.repo_url, clone_dir)`, `dossier.py:74`; `credential=None` is a plain `git
clone` with `GIT_TERMINAL_PROMPT=0`, `agent_core/agents/onboarding.py:548-571`) — **finding N4**.
On clone/map failure every section is set `"error"` and the run fails (`:77-80`) — a dead dossier
with no retry surface. Then: Product Understanding (deterministic) flips §01/03/12 to
`pending_review` (`:100-106`); `compute_required_personas` — the one class-A LLM call — proposes
the over-inclusive persona set and stores it (`:108-123`, `:265-312`); the run record is created
**with the real org id** (`:125-131` — the one job that does this). With a PR: Incident Learning
(deterministic), Change Impact on GLM (`:168-171`), advisory RICE rescore (`:186-194`). Phone:
sections flip within the 3 s poll.

**6–7. 🟠 HUMAN TOUCHPOINT #1 (two taps, mandatory): the level-1 gate.** A signer (claim-holder of
architect/product_manager/tech_lead, or an admin substitute) presses "Run level-1 decision"
(`Dossier.tsx:609-626`) → `POST /api/dossiers/{id}/level-1` (`_app.py:4264-4321`): a
**deterministic, LLM-free dispatch join** over the product roster (`level_1.py:1-23`), carrying the
proposed personas and the requester's text/kind/identity (`:4297-4309`), creating a
`level_1_decision` approval, `persona="architect"`. **The requester may not resolve their own
request** (`_require_not_requester`, `_helpers.py:1553-1568`). On approve
(`_approve_level_1_decision`, `_helpers.py:3441`): `predicted` `dossier_touches` written
(`:3478-3485`); **one signed `repo_handoff` packet per repo** cut once against §05's version
(`:3487-3512`); **one `level-2` job per newly-cut hand-off** enqueued with `--repo-path "."`
(`:3518-3528` — prior F3 confirmed verbatim); the persona set ratified and **one gate per ratified
persona opened** (`:3536-3563`, `_open_ratified_persona_gates` `:3373-3411`:
business_stakeholder→`feature_scope`, product_manager→`feature_spec`, qa_test_owner→`test_coverage`,
ux_designer→`ux_intent`, security_compliance→`security_review`; tech_lead/domain_expert ratify
§11/§12 by plain section flip); un-ratified sections marked `not_required`. Reject records refusal,
cuts nothing. Phone: Approvals inbox + the dossier's hand-off panel; email notification immediate
by default.

**8. The hosted worker runs `level-2` — against `/app`, stamped `'local'`.**
`cmd_level_2` (`plan_build.py:611`): admits the `repo_handoff` keyed on the repo connection
(`:620-634`; admission requires `AGENT_PLATFORM_PAT` in the worker env and fails closed without it,
`packet_admission.py:113-129`); runs PU + Incident Learning + Feature Planning (class A) with
`repo_root = Path(".").resolve()` = **`/app`** — the hand-off says "do not exceed it", but the
planning context is VyomGrid's own image, not the customer's checkout (prior F3). **Every artifact
is stamped tenant `'local'`**: the run record (`plan_build.py:681-687` — verified), therefore the
`feature_spec` packet (`:455-466` keys off `run_record.tenant_id`), the `feature_spec_build`
approval (tenant derived from the run row via `_run_tenant_id`, `db_sqlite.py:325-327`), and
`planning_question` approvals (`:563-566`) — **finding N5**. On `needs_clarification`: 🟠 **HUMAN
TOUCHPOINT #2** — one `planning_question` gate per persona (ADR 0108) — also under `'local'`, so
also invisible. Phone: **nothing** — org-scoped views cannot see tenant `'local'` rows.

**9. 🟠 HUMAN TOUCHPOINT #3 — the PM approves the spec (stalled by N5).** By design the PM's
approval signs the `feature_spec` packet, writes the task file to the hosted FS
(`_helpers.py:1038-1080`, file at `:1049-1052`), and enqueues `build` (`:1070`). In reality the
approval row sits under tenant `'local'`, so the org's `approve` route 404s (`:3880-3882`) — **the
gate is unresolvable by anyone; the Mode B chain stalls here silently.**

**10. The hosted worker runs `build` (when reached).** `cmd_build` (`plan_build.py:696`):
fail-closed admission of the signed `feature_spec` by id plus the dossier's whole ratified set
(`:704-748`, ADR 0103); PU + IL + `FeatureBuildAgent` — **class E = `claude-agent-sdk`, model null**
(`config/config.example.json`); no Anthropic credential exists in the image or docs (prior F10).
The patch is applied via `apply_and_propose_patch`: `git checkout -b` against `/app` — **which has
no `.git`** (the Dockerfile only `COPY`s sources) → `apply_failed`; the draft PR is never reached
on this path. Had it run: `test_plan` packet drafted when `qa_test_owner` is ratified (`:872-912`),
admitted before the `feature_build_pr` merge gate opens (`:920-930`); a UI-touching diff with
`ux_designer` ratified opens `ui_review` instead (`:943-1020`).

**11. 🟠 HUMAN TOUCHPOINTS #4/#5/#6 (conditional).** QA signs the `test_plan` packet
(`POST /api/packets/{id}/sign`, `_app.py:4414` — the only path that moves a packet to `signed`);
approving `ui_review` creates the `feature_build_pr` merge gate (`_helpers.py:1141-1165`);
approving it **merges the PR** through the org's GitHub App installation token — executed inline in
the app process, not as a worker job (`_helpers.py:3926-3931` → `:766-796`); rejecting leaves the
draft PR with a blocking comment.

**12–13. 🟠 HUMAN TOUCHPOINTS #7/#8 — close, then the drift question.** When every required
section is `ratified`/`not_required` and no gate is pending, `_maybe_open_closing_gate` opens the
second `feature_scope` approval for the Business Stakeholder (or the level-1 architect as fallback,
`_helpers.py:2928-2970`). Approving it (`_approve_dossier_gate` `:3111-3154`): `close_dossier`, then
`write_actual_touches` (`benchmark.py:45-78` — `actual` derived from the dossier's `seam_change`
approvals + ratified sections, never copied from `predicted`), then `open_drift_checks`
(`benchmark.py:104-140` — one `drift_check` approval per affected section where `predicted ⊕
actual` is non-empty, assigned to the section's signer). Approve = "fine", reject =
"something_wrong" (`:3743-3766`); only `something_wrong` scores into `GET /api/products/{id}/benchmark`
(`_app.py:2836-2846`). A close-time `experience_entries` row and a `compile-skills` job are also
written — best-effort bookkeeping (`:3100-3106`, `:3148-3151`).

**Mode A difference (one line):** the phone intake and every gate are identical — but in Mode A the
queued `open-dossier`/`level-2`/`build` jobs still run on the hosted worker anyway (no step reads
either switch), and the native plugin path has no channel to write the packets/approvals this flow
consumes (§1.4).

**Summary — who executes what, whose tokens:** the PM's phone only ever POSTs to the hosted app;
the hosted worker (VyomGrid's container) executes every job — `open-dossier` clones with **no
credential**, `level-2`/`build` run against `/app` with artifacts stamped tenant `'local'`;
VyomGrid's Fireworks tokens pay for class-A/D reasoning and class E expects a Claude credential
that is nowhere decided; the only customer-side credentials are the GitHub App installation token
(PR cut/merge) and the org PAT whose absence makes packet admission fail closed inside the worker
itself.

### 1.4 Sequence 4 — the same feature, but the org is Mode A (the plugin path)

**The five differences Mode A makes (each verified):**
1. **The LLM reasoning moves into the developer's Claude Code session.** The native path
   (`admit-packet`, `plan-context`, `apply-patch`, `report-run`) never builds an LLM client —
   `agent_core/cli/native.py` imports only deterministic agents (`:8-16`), constructs them
   clientless (`:79`), and `IncidentLearningAgent` is always `llm_client=None`. The spec, the
   clarifying questions and the patch are written by the Claude Code conversation itself.
2. **Admission reads the HOSTED DB, always, fail-closed** — `require_admitted_packet` fetches
   exclusively via `hosted_client.get_packet` (`packet_admission.py:131-152`), refuses with no PAT
   (`:116-129`), no offline override (`:10-16`). But packet/approval *writes* on the headless path
   go to the **local** SQLite (`plan_build.py:423-491` via `monitoring_db.get_connection()`).
3. **The hand-off to the developer is manual and lossy.** No hosted→runtime push of any kind; the
   developer must open the app and copy ids by hand — and the app won't show them one (N8).
4. **The native path never creates a packet row anywhere** — not local, not hosted. The skills only
   *admit* and *report*.
5. **Runs return fail-open through one channel** (`POST /api/runs` + spool) — and the dossier page
   never shows them (N10).

**Numbered events:**

**E1.** The PM still raises the request in the hosted app; `open-dossier` still runs on the hosted
worker with VyomGrid's keys (`_app.py:4040-4105`; no mode check). *(hosted, both modes.)*

**E2.** Level-1 approval still auto-enqueues the hosted `level-2 --repo-path "."` job even for a
Mode A org (`_helpers.py:3518-3528`): no runtime can claim it (no claim route exists), and if the
hosted worker picks it up it runs against `/app` on VyomGrid's tokens. The plugin-side equivalent
is strictly manual — `agent-cli level-2` (`feature-planning/SKILL.md:194-215`) is a **headless LLM
subprocess** requiring config-file API keys on the developer's machine (`plan_build.py:656-659`),
not the Claude subscription. `repo_handoff` *consumption* itself works natively (hosted read +
`wrong_addressee` keyed on `--repo-connection-id`, `plan_build.py:626-638`). **(hosted-only
auto-execution — a step with no plugin-side equivalent: finding N7.)**

**E3.** The work reaches the developer's machine only if they go look — and they cannot get a
packet id from the product. The Dossier page's `PacketInspector` (`Dossier.tsx:847-1039`) renders
type/version/producer/signer/status/contents with Sign (`:983-987`), Declare-absent (`:992-1011`)
and Upload (`:1013-1036`) — but **no download, no copy, and the packet id is never rendered**
(`p.id` is only a React key, `:956`). The skills say "Ask the user for its id"
(`feature-planning/SKILL.md:36`) and no `agent-cli` command fetches or lists packets. **(N8.)**

**E4. feature-planning Step 0 — admit the input packet.** `agent-cli admit-packet --packet-id <id>
--expected-type feature_intent` (or `--dossier-id` to admit the whole ratified set —
`feature-planning/SKILL.md:38-54`): `native.py:143-209` → `_admit_ratified_set:258-365` reads
`GET /api/dossiers/{id}/required-packets` (`hosted_client.py:613-659`), refuses `no_ratified_set`,
admits an empty set, loops the one `require_admitted_packet`. Stores nothing; fails closed with the
four-part diagnosis (type · owing persona · assignment state · sign｜upload｜declare-absent,
`packet_admission.py:268-298`). *(customer machine, hosted read.)*

**E5. feature-planning Step 1 — plan-context (deterministic, no LLM, local only).**
`native.py:69-107`: local codebase map + local `incidents/` + local `.sdlc-agent*/AGENTS.md`
(`:87-90`) — `product_rules_full` is **""** when that file is absent. **Verified context gap:**
nothing on this path fetches the hosted repo profile, blocks/seams/consumers, or full baseline
section text — `hosted_client.py` (read in full) serves tenant-config, packets, required-packets,
digest, product profile and wiki skills, and **none of those serve the repo profile or block/seam
rows**. The SessionStart hook only points at a file a previous *local* onboard materialized
(`session_start_repo_profile.py:34-52`); it never fetches. The "authoritative execution contract"
(`change-impact/SKILL.md:16`) is silently an empty string on any machine without a local onboard.
**(N9; prior F7 re-verified.)**

**E6. Steps 2–3 — the Claude Code session asks ≤2–3 clarifying questions and writes `spec.md` +
`task.md` locally.** The rules block is the rendered `SHARED_RULES` of the same agent the
subprocess path uses (ADR 0106's one-authored-source rendering, `feature-planning/SKILL.md:96-122`).
**No packet is created, locally or hosted.** ADR 0108's `planning_question` approval machinery has
**no native equivalent** — questions are conversational and unrecorded; the dossier never sees a
Q&A round. *(customer machine; customer tokens.)*

**E7. Step 4 — report-run: the only return channel that works end-to-end.** `POST /api/runs` with
the bearer PAT; `--dossier-id`/`--packet-id` join the run to its work request because E4 guaranteed
they exist hosted; ingest 404s a wrong-org id; offline behavior is the spool (flush oldest-first
before posting, spool on any failure, always exit 0 — `reporting.py:15-95`); with no PAT it spools
**silently** (`:79,87`) and the skill tells the session to notice (`SKILL.md:179-184`).

**E8. feature-build Step 0 — admit the `feature_spec` packet: the documented chain dead-ends
here.** Nothing in the native chain ever created that packet: `feature_spec` + the
`feature_spec_build` approval are minted only by headless `agent-cli plan` (`_run_feature_planning`,
`plan_build.py:450-491`), which on a customer machine writes them to the **local** DB — invisible
to hosted admission. The native planning skill writes files only. So a Mode A org using the plugin
as documented passes Step 0 only by a human manually creating the packet in the app
(`POST /api/packets`, `_app.py:4359-4386`, or the PacketInspector upload form) and Signing it — a
detour neither SKILL.md mentions. Related: the build implements the **local `task.md`**, and
nothing compares it to the signed packet's `spec_markdown`. **(N6 — the sharpest finding of this
audit.)**

**E9–E10. feature-build Steps 1–4 — plan-context again; the session writes the patch and
self-checks (Claude tokens); `apply-patch` runs the deterministic transport.**
`native.py:110-140` → `apply_and_propose_patch`: branch, `git apply --check`, run the developer's
test command, push, **draft PR only on green** — using the developer's `gh` credentials. Failure:
no PR, JSON detail, exit 1. *(customer machine.)*

**E11. Step 5 — report-run, and what the app shows afterwards: nothing on the dossier.** The
Dossier page has no runs section and no SPA view renders the `dossier_id`/`packet_id` join; native
runs surface only in the generic Activity/per-agent/approval lists (`Dossier.tsx:1106-1167`;
`Activity.tsx:109`; `Agents.tsx:188`). The predicted-vs-actual close-out never learns a native
build happened. **(N10.)**

**E12. What the native path simply does not have (hosted-only steps, each verified):**
open-dossier intake (clones — cannot be native); auto-executed level-2 (hosted queue only);
`test_plan` admission + the QA merge gate `feature_build_pr` + the `ui_review` gate (headless
`cmd_build` only — a Mode A native feature never produces a `test_plan` or a QA merge gate at all;
the Step-0 whole-set loop correctly excludes `test_plan`, `native.py:217`, `:268-271`);
clarifying-question approvals (ADR 0108); product-brain reads (repo profile, blocks/seams, full
baseline text — no GET exists). **(N7.)**

**Summary — who executes what, whose tokens:**
- **Mode A (plugin):** the developer's Claude Code does all LLM reasoning (questions, spec, patch,
  self-check) on the **developer's Claude subscription**; `agent-cli` contributes four deterministic
  no-LLM helpers, reading packets from the **hosted** DB and writing back only fail-open run
  reports; any headless `plan`/`build`/`level-2` fallback runs on **config-file API keys** against
  the **local** SQLite.
- **Mode B (hosted):** the hosted worker executes everything against ephemeral clones on
  **VyomGrid's configured LLM keys**, writing packets/approvals/gates to the **hosted** DB; the
  developer's machine does nothing — and code generation's credential is still undecided.

### 1.5 Sequence 5 — "An incident arrives"

**Headline:** the "incident arrives" push does not exist — a human-authored markdown file is the
push. No inbound incident receiver exists anywhere in the repo (only `github-webhook` and
`ado-webhook` routes, `azure_functions.py:218,248`; nothing in `agent_monitoring/api/`), per the
deliberate ADR 0072 deferral; phase-3/03 is `not-built` (`spec-plan.md:5`). The de-facto trigger is
ADR 0124's: *a postmortem file existing on disk*.

**1. An incident is noticed by a human, who writes a postmortem.** (`doc-only` as a
"notification".) `<repo>/incidents/*.md` with YAML frontmatter — `title` required
(`incident_learning.py:39-41`), optional `date`/`severity`/`files`/`commit` (`:113-116`), and
optional `observability_provider`/`observability_ref`/`observability_binding` (ADR 0124, `:139-140`).
Nothing touches the hosted app yet. **Drift:** ADR 0124's own example writes
`observability_provider: azure_monitor`, but the dispatch accepts `azure|aws|gcp|supabase`
(`base.py:63,98-99`) — a postmortem copied from the ADR fails enrichment into a blind spot every
run (**C15, cosmetic**); the SKILL.md's format block never documents the three observability fields.

**2. The postmortem is read, once, by the deterministic agent.** `IncidentLearningAgent` (no LLM,
`incident_learning.py:83`) is invoked by `agent-cli context`/`plan-context` (`native.py:47,85`),
`impact`, `correct`, `plan`/`build` (`plan_build.py:257,676,795`), `open-dossier` (`dossier.py:158`)
and the offline review path — there is no scheduler and no poller; ADR 0068's "never polled" holds.
Missing `incidents/` → empty list, never an error (`:90-92`). *(runtime side, both modes.)*

**3. Correlation against the current diff.** Candidate files = `modified_files` ∪ PU
`related_files`; match per postmortem file by `exact_path` / `basename` / `graph_neighbor` — one
`CodebaseMap.trace_dependencies(max_depth=1)` hop, degraded to nothing when the map is missing
(`incident_learning.py:94-133`). Unresolvable postmortems become blind-spot strings, never
exceptions (`:118-123`). *(runtime side, both modes.)*

**4. Bounded enrichment — one pull query per postmortem that names a live signal.** Only when both
`observability_provider` and `observability_ref` are present (`:141`): a `TenantEnvironment` is
built **in-process** with `tenant_id="local"` (`:47-60`) and the frozen dispatch
`query_observability` runs one parameterized query (Azure KQL / CloudWatch `filter_log_events`
limit 100 / GCP Error Reporting / Supabase logs; `base.py:66-100`). Result →
`ObservabilitySignal.to_postmortem_dict()` → `IncidentRecord.enrichment`. **Credentials:** the
synthetic `tenant_id="local"` can never match an org grant, so the ADR 0079 federated tier is
structurally unreachable here and every adapter falls through to `SecretResolver` env vars —
**whichever machine runs the agent pays the credentials**. Failure: **failed enrichment is
recorded, never raised** — the `except` at `:148-152` appends a blind-spot line and the record
proceeds (test-proven, `tests/agent_core/test_incident_learning.py:145-148`). *(runtime side;
customer's cloud credentials in Mode A.)*

**5. What lands in the app.** *Mode A:* the skill's runner prints correlated incidents as JSON
(`run_incident_learning.py:30-37`); the richer `agent-cli context`/`plan-context` JSON carries
`past_incidents` (with `enrichment`) and `incident_blind_spots` (`native.py:49-56,92-97`); the
change-impact skill renders citations and blind spots into the report it writes
(`change-impact/SKILL.md:67,101,111`). The only channel to the hosted app is `report-run` →
`POST /api/runs` — the context snapshot (`--context-file`) is where incidents become visible in the
app's run detail (`_app.py:2342-2347`). Runs via `agent-cli impact`/`correct`/`review` on a dev
machine write `tenant_id="local"` records to the local DB and never reach the app. *Mode B:* the
only hosted pipeline that reviews PRs — the Model B `impact-pr` job — runs PU → CIA **without**
`IncidentLearningAgent` (`pipeline.py:62-81`, verified) and its ephemeral clone has no `incidents/`
directory, so **no hosted path ever correlates an incident or issues an enrichment query**; the
hosted "Incident Learning: reached" stage label is hardcoded whenever an `impact`/`correct` run row
exists (`_helpers.py:809-824`) — a label, not evidence. The incidents corpus reaches the product
brain only as mirrored docs feeding §11's product-scoped derivation (ADR 0136). **(C13.)**

**6. What a Mode A developer is asked to do locally.** The `incident-learning` skill wraps the
deterministic agent ("no LLM call, no API key required") — the *reasoning* about the incidents is
the calling session's own (the developer's Claude subscription): run the runner, print/summarize
the JSON, `report-run` the result, optionally `propose-guardrail` (flow F2b). **F2b defect:** the
SKILL.md's `propose-guardrail` example (`:124-132`) omits `--org-id`/`--connection-id`; run as
shown, the approval is created in the **local** SQLite with `tenant_id="local"` and, on approval,
resolves `write_failed` ("this policy_guardrail candidate has no repo_connection_id",
`_helpers.py:1003-1010`; `docs_ops.py:34-48`) — it never reaches the hosted inbox the skill's text
promises. The feature map states the requirement (`map/01-feature-map.md:41`); the skill doc
contradicts it. **(C12 — breaks-silently.)** Also: the standalone runner prints only
`past_incidents` and **drops `incident_blind_spots`** (`run_incident_learning.py:37` — a failed
enrichment, exactly what the user most needs to see, is invisible in standalone output). **(C14.)**

**Summary — who executes what, whose tokens:**
- **Mode A:** monitoring tool → *nothing (no receiver)*; a human writes `incidents/*.md`; Claude
  Code (developer's subscription tokens) runs the plugin skill → deterministic
  `IncidentLearningAgent` on the developer's machine (enrichment uses the developer's own cloud
  credentials from env/secret store) → the report reaches the app only via a PAT-bearing
  `report-run` (spool if offline).
- **Mode B:** monitoring tool → *nothing (no receiver)*; incidents enter only as mirrored markdown
  for §11 derivation (hosted worker, VyomGrid's LLM budget); the hosted PR pipeline never
  correlates incidents at all — the ADR 0079 federated-credential tier is dead code on this
  sequence in both modes.

### 1.6 Cross-cutting answers (brief §3)

**Install → auth → org binding — the exact chain.** (1) Auth0 sign-in happens in the hosted app
only — the API refuses to boot without OIDC config and the old `AUTH_MODE=local` no-login path was
retired outright; there is no configuration value that serves `/api/*` without a credential
(`agent_monitoring/auth.py:1-23`). (2) The developer mints a PAT in Settings; the token is stored
hashed and **org-bound at mint time** (`api_tokens.org_id`, `_app.py:2230-2248`). (3) The runtime
authenticates every call with `Authorization: Bearer <agtp_…>` (`hosted_client.py:43`), and the
server stamps `tenant_id`/`initiated_by`/`deployment_model` from the identity, silently ignoring
caller-supplied values (`_app.py:2318-2331`; `_helpers.py:568`). A Claude Code session is therefore
org-bound by the PAT in its environment — there is no separate plugin login. Deployment reality:
the plugin is distributed through a **private** org-scoped marketplace (`Mikhil1990/sdlc-agent-loop-marketplace`,
ADR 0052/0054) — `direction-wedge.md` line ~979's "only the Claude Code plugin exists and it is
unpublished" is the pre-R2 state; `plugin-packaging.md` records the v0.6.1 locked-pair release to
that marketplace. Publication state is **`doc-only`** — the marketplace repo and its access grants
are outside this monorepo and unverifiable from code (**C16**).

**Context provisioning — where a running skill's context comes from.** Three local sources, zero
hosted fetches on the native path: the repo's `codebase-map.json` (built by a local `onboard-repo`),
`<repo>/incidents/*.md`, and the repo profile materialized at `.sdlc-agent*/AGENTS.md` — which the
SessionStart hook points the session at but never fetches (`session_start_repo_profile.py`;
ADR 0096 §7). Compiled skills are fetched — one hosted read per onboarding/reindex run
(`GET /api/wiki/pages?scope=agent:*&origin=compiled`, `hosted_client.py:448-459`; ADR 0112) — and
materialized into `.sdlc-agent*/skills/<agent>/SKILL.md` next to the profile, with the nine shipped
SKILL.md files as the offline/first-run fallback. Packets are read hosted at Step 0 only
(`admit-packet`); `GET /api/runtime/tenant-config` serves routing config over the PAT (ADR 0065).
**What a plugin-side skill needs but cannot fetch from the customer's machine (all verified
absent from `hosted_client.py`):** the hosted repo profile (`repo_connections.repo_profile` —
fetched only on the DB-direct hosted-worker branch, `onboard.py:330-352`; no HTTP GET exists, so
the ADR 0096 "hosted document" never reaches the machine that runs the skill), blocks/seams/
consumers rows, full baseline-section text, and dossier section bodies. `plan-context` silently
returns `product_rules_full=""` without the local file (**N9**).

**Return path — every channel results flow back through, and each one's offline behavior.**
Five spool-backed fail-open writers, one pattern (append on any failure, flush oldest-first on the
next invocation, always exit 0; caps 500 lines / 5 MiB, drop-oldest — `_common.py:131-203`):
`report-run` → `POST /api/runs` (`runs.jsonl`), `report-baseline` → `POST /api/baseline/sections`
(`baseline.jsonl`), profile answers (`profile-answers.jsonl`), docs-mirror (`docs-mirror.jsonl`),
onboarding-state (`onboarding-state.jsonl` → `POST …/onboarding-state`, which also stamps
`last_reindexed_at` — `onboard.py:291-306`). Cloud proposals spool separately
(`infra.py:257,383-391`). Packet **writes** have no HTTP channel at all (`hosted_client.py` has no
packet/approval write — N6's substrate), and PR comments are Mode-B-worker-only (Seq 2, event 8).

**The mode switch — where code reads it, and where a sequence silently assumes Mode B.** A fresh
grep this session: `deployment_model` changes behavior at **exactly one line** —
`azure_functions.py:92` (the Mode A webhook skip). Everything else stores, validates, displays or
stamps it (migrations, run records, `_build_tenant_config_dict`, Settings' RuntimeConfigSection).
Since the prior audit, **ADR 0147 landed**: `POST /api/orgs/{org_id}/repos` now *derives*
`deployment_model="A"` from a `local` connect, one-way and non-destructive
(`_helpers.py:2591-2605` at `_app.py:1770`) — prior audit F9's "nothing ever checks
`execution_mode` against `deployment_model`" is stale in the local direction; the residual gap is
that the connect form still asks the mode question a second time per repo and a Mode A admin may
still pick `hosted` with nothing reconciling it (**C2**). The second switch, `execution_mode`, is
read at: the onboarding enqueue branch (`_helpers.py:2710`), hosted-only GitHub-install
(`_app.py:1805`), hosted-only credential resolution and sandbox use (`onboard.py:350,369`), and the
reindex fan-out gate (`jobs.py:78`). **Where sequences silently assume Mode B:** the entire Seq 3
chain (`api_open_dossier` queues hosted unconditionally; level-1 approval auto-enqueues hosted
`level-2`; spec/build approvals resolve into hosted jobs) — no step in it reads either switch; and
Seq 1's AI-led understanding runs hosted unconditionally even for Mode A orgs. Cross-check verdict:
prior findings F1/F3/F4/F6/F7/F8/F10 all re-verified and hold; F9 partially superseded by ADR 0147.

---

## 2. The whole loop, one diagram

```
     CUSTOMER MACHINE (Mode A)                              VYOMGRID HOSTED (Mode B)
 ┌──────────────────────────────────────┐        ┌─────────────────────────────────────────────┐
 │ Claude Code + sdlc-agent-loop plugin │        │   HOSTED WEB APP  ← the product (ADR 0030)  │
 │  10 skills · 1 SessionStart hook     │        │   React SPA · FastAPI /api/* · Postgres/    │
 │  deterministic helpers (no LLM):     │        │   SQLite: orgs·repo_connections·dossiers·   │
 │   admit-packet / plan-context /      │        │   packets·approvals·runs·baseline_sections  │
 │   apply-patch / report-run           │        │   + JobWorkerPool  ◄── Mode B runs HERE     │
 │  reasoning: developer's Claude sub   │        │   (open-dossier · level-2 · build · jobs)   │
 │  tokens: their Fireworks key         │        └──┬───────────────┬──────────────┬───────────┘
 └───┬──────────────────────────────────┘           │               │              │
     │ (A→H) POST /api/runs · /onboarding-state     │ (B) enqueue   │ (B) clone    │ (B→LLM)
     │        /profile/answers /docs-mirror         │  jobs (queue) │  ephemeral   │ run records,
     │        /baseline /cloud-proposals   ─────────┼──►────────┐   │  + creds     │ LLM calls
     │        Bearer agtp_… PAT  ·  offline ⇒ spool │           │   ▼              ▼
     │ (H→A) GET /packets/{id} · /dossiers/{id}/    │   ┌──────────────────┐  ┌────────────────┐
     │        required-packets · /runtime/          │   │ WEBHOOK CATCHER  │  │ LLM PROVIDERS  │
     │        tenant-config · /wiki/pages (skills)  │   │ Azure Function   │  │ Fireworks:     │
     │        NO push channel exists H→A            │   │ (ADR 0060; may   │  │  glm-5p3-flash │
     ▼                                              │   │ run in customer  │  │  deepseek-v4p1 │
 ┌──────────────────────────────────────┐           │   │ cloud, ADR 0060) │  │ class E (build │
 │  CUSTOMER REPO / CLOUD               │◄──────────┼──►│ github-webhook · │  │ code) = claude │
 │  git clone ← GIT_ASKPASS creds       │  (B) PR   │   │ ado-webhook      │  │ -agent-sdk —   │
 │  GitHub App installation token:      │  comment, │   │ Mode A: skip 200 │  │ credential     │
 │  sticky PR comment + merge (B only); │  merge    │   │ Mode B: enqueue  │  │ UNDECIDED (F10)│
 │  customer cloud creds: federated     │           │   └──────────────────┘  └────────────────┘
 │  read-and-propose only (ADR 0078/79) │           │
 └──────────────────────────────────────┘           ▼
        A = customer infra, customer tokens        Incident "push": DOES NOT EXIST
        B = VyomGrid infra, VyomGrid tokens        (no receiver; a human-written
        neutral = hosted app, both modes            incidents/*.md is the trigger)
```

Arrow legend: **(A→H)** customer-runtime → hosted app, PAT-authenticated, fail-open spool offline ·
**(H→A)** hosted → customer-runtime reads only, initiated by the developer's own `agent-cli` call —
**no hosted→runtime push exists** · **(B)** hosted-internal: queue → worker → ephemeral clone →
PR/merge via the GitHub App installation token · LLM calls ride the caller's side of the line.

---

## 3. Findings

Most severe first. Severity: `breaks-silently` · `context-gap` · `doc-only` · `cosmetic`.
"Prior F#" = finding number in `deployment-model-workflow-audit-report.md`.

| # | Sev | Finding | Evidence |
|---|---|---|---|
| N6 | **breaks-silently** | The Mode A native skill chain cannot chain: native feature-planning creates no `feature_spec` packet (files only), so native feature-build's Step-0 admission always refuses `missing` unless a human manually creates + signs the packet in the app — a detour neither SKILL.md mentions. Nothing compares the local `task.md` the build implements to the packet the admission certified. | `plan_build.py:450-491`; `feature-planning/SKILL.md:126-153`; `feature-build/SKILL.md:36-72`; `_app.py:4359-4432` |
| N5 | **breaks-silently** | Hosted `plan`/`level-2`/`build` hardcode `tenant_id="local"` on their run records; the `feature_spec` packet, `feature_spec_build` approval and `planning_question` approvals derive their tenant from the run row — so they are written under tenant `'local'` in the hosted DB, invisible to the org. The Mode B chain stalls after level-2 with no visible pending row and no error. (`open-dossier` is the one job stamping the real org.) | `plan_build.py:262,681-687,799-802` (verified); `:455-466`; `db_sqlite.py:325-327`; `dossier.py:126` |
| N4 | **breaks-silently** | `open-dossier`'s ephemeral clone passes no credential (`_clone(repo_url, dir)` plain `git clone`) — the ADR 0070 injection used by onboarding is never resolved here. Any private repo fails the first hosted step of Seq 3; all sections flip `"error"`; the dossier is dead with no retry surface. | `dossier.py:74,77-80`; `onboarding.py:548-571` |
| C3 | **breaks-silently** (prior F1 re-verified) | Mode A PR push produces HTTP 200 and nothing else: skip → `{"status":"ignored"}`; no store, no job, no comment, no nudge; no hosted→runtime channel; no skill or hook mentions `agent-cli review`; nothing checks the Action is installed. | `azure_functions.py:92-94,203-206` |
| C4 | **breaks-silently** (prior F8 re-verified) | The composite GitHub Action never reports back: no `AGENT_PLATFORM_*` input, no `report-run` step; the run record goes to the runner's throwaway DB as `tenant_id="local"`. | `github_action/action.yml:5-40,67-84`; `review.py:62-63` |
| C1 | **breaks-silently** (prior F4 re-verified) | A Mode A (`local`) onboarding never triggers the interview, questions or baseline derivation: every understanding step is gated on `not report_over_http`, and the hosted receiver of its report triggers nothing. Mode A repos read "succeeded" while Product stays empty unless an admin finds Re-run understanding — which bills VyomGrid's Fireworks key for a Mode A org. | `onboard.py:411,423,437,534`; `_app.py:2094-2124,2993-3015` |
| C7 | **breaks-silently** (prior F3 re-verified) | Approving any gate queues the next agent step on the hosted worker for every org, whatever its mode: `level-2 --repo-path "."` enqueued with no mode check; the worker runs it against `/app` (no `cwd` in Popen); `build` then `git checkout -b` against `/app`, which has no `.git` → `apply_failed`. Mode B's own flow never touches the customer's code. | `_helpers.py:3518-3528,1049-1052`; `orchestrator.py:233-250`; `code_correction.py:316`; root `Dockerfile` |
| C12 | **breaks-silently** | The `incident-learning` SKILL.md's `propose-guardrail` example omits `--connection-id`/`--org-id`: run as shown it creates the approval in the **local** SQLite (never the hosted inbox it promises) and, on approval, resolves `write_failed`. The feature map states the requirement; the skill contradicts it. | `incident-learning/SKILL.md:124-138`; `docs_ops.py:34-48`; `_helpers.py:1003-1010`; `map/01-feature-map.md:41` |
| C2 | **breaks-silently** (residual; prior F9 updated) | ADR 0147 is built (a local connect now derives `deployment_model="A"`), but the connect form still asks the mode question a second time per repo, and a Mode A admin can pick `hosted` per repo with nothing reconciling the two switches. | `_helpers.py:2591-2605`; `_app.py:1770`; `ConnectRepoForm.tsx:38` |
| N7 | **context-gap** | Hosted-only steps with no plugin-side equivalent (each verified): auto-executed level-2, `test_plan` admission + QA merge gate + `ui_review`, ADR 0108 clarifying-question approvals, product-brain reads (repo profile / blocks / seams / full baseline text). A Mode A native feature never produces a QA merge gate at all. | `plan_build.py:611-693,872-1020,501-572`; `native.py:69-107`; `hosted_client.py` (full read) |
| N9 | **context-gap** | `plan-context` returns `product_rules_full=""` without a local `.sdlc-agent*/AGENTS.md`, and no hosted GET serves the repo profile to the runtime (fetched only on the DB-direct worker branch). The "authoritative execution contract" is silently empty on any machine without a local onboard. (Prior F7 re-verified.) | `native.py:87-90`; `onboard.py:330-352,437`; `session_start_repo_profile.py:34-52` |
| N8 | **context-gap** | The developer cannot obtain a packet id from the product: PacketInspector renders no ids (React key only), no download/copy, no `agent-cli` fetch/list command. "Ask the user for its id" is unsatisfiable from the UI. | `Dossier.tsx:956,847-1039`; `_main.py` subcommand list |
| N10 | **context-gap** | Native runs never update the dossier: no runs section on the Dossier page, no SPA view of the `dossier_id`/`packet_id` join; predicted-vs-actual close-out never sees native work. | `Dossier.tsx:1106-1167`; `RunDetail.tsx` |
| C5 | **context-gap** | Even a dutiful `report-run` drops the substance: `POST /api/runs` keeps only `report_chars` — the review's text exists nowhere in the app. | `_app.py:2330` |
| C13 | **context-gap** | Mode B hosted PR reviews never cite past incidents: `run_change_impact_pipeline` is PU→CIA only and the ephemeral clone has no `incidents/`; the hosted "Incident Learning: reached" stage is a hardcoded label, not evidence. The ADR 0079 federated-credential tier is unreachable on this sequence in both modes (`tenant_id="local"` never matches an org grant). | `pipeline.py:62-81`; `_helpers.py:809-824`; `incident_learning.py:47-60,141-152`; `resolve.py:49-70` |
| C14 | **context-gap** | The standalone incident-learning runner prints only `past_incidents` and drops `incident_blind_spots` — a failed enrichment is invisible exactly where the user most needs to see it. | `run_incident_learning.py:37`; `native.py:54,96` |
| C6 | **context-gap** | `awaiting_runtime` is stored, served and typed but rendered nowhere; while waiting on a local runtime the checklist has no auto-poll (polls only `queued`/`running`), so a completed local run appears only after manual reload. | `_helpers.py:2682-2692`; `OnboardingPanel.tsx:243-253,440` |
| D-cred | **context-gap** | Worker-side packet admission needs `AGENT_PLATFORM_PAT`/`_API_URL` in the App Service env; absent ⇒ every `level-2` job dies at step 0 (`unreachable`). Not verifiable from the repo. | `packet_admission.py:113-129`; `hosted_client.py:22-28` |
| C11 | **doc-only** (deliberate) | The incident push trigger does not exist: no inbound receiver in either mode (ADR 0072's explicit deferral; phase-3/03 `not-built`). The de-facto trigger is a human-written postmortem file. | `azure_functions.py:218,248`; phase-3/03 `spec-plan.md:5` |
| C16 | **doc-only** | Plugin publication/distribution (private marketplace repo, access grants) is outside this monorepo — "unpublished" vs "private-marketplace-released v0.6.11" is unverifiable from code. | `plugin-packaging.md:42-59`; `direction-wedge.md` |
| C17 | **doc-only** | "The request IS the level-1 approval" (ADR 0104) and "the hosted app is the product in both modes" (ADR 0030) are doc framings; the verified code joins are the dispatch and the unconditional hosted enqueue. | `_app.py:4264-4321`; ADR 0104/0030 |
| C18 | **doc-only** | `docs/help/onboarding.md` step 5 "Approve & Go Live (Admin signs off in the Inbox)" and the "typed repository list" paragraph are stale against ADR 0140/0145 (answering is the decision; AI-proposed parts in a tree, not a typed list). Doc drift, not code drift. | `docs/help/onboarding.md` §2 |
| C19 | **cosmetic** | One flow, three run-record tenants: `open-dossier` stamps the real org, `level-2`/`build` stamp `'local'` — run history cannot reconstruct the sequence. | `dossier.py:126`; `plan_build.py:682,800` |
| C15 | **cosmetic** | ADR 0124's frontmatter example uses `observability_provider: azure_monitor`, which the dispatch rejects (`azure\|aws\|gcp\|supabase`) — a copied example fails enrichment every run; the SKILL.md never documents the three observability fields. ADR 0125 names `get_relevant_edges` where the code uses `trace_dependencies(max_depth=1)`. | `base.py:63,98-99`; `incident_learning.py:131` |
| C20 | **cosmetic** | The packet-refusal diagnostic references "the dossier's Required Inputs panel in the hosted app" — the actual panel is the PacketInspector card, differently named and showing no ids (ties to N8). `agent-cli review` reviews the wrong tree rather than failing when no local clone is found. | `packet_admission.py:236-237,263-264`; `review.py:25-31` |
| C21 | **cosmetic** | Prior audit's §3.4 skill-command table is stale: current native skills run `admit-packet → plan-context → (report-run)` (+ `apply-patch` for build), not the older command sets. | `feature-planning/SKILL.md`; `feature-build/SKILL.md` |

---

## 4. Unverified

Nothing in §1–§3 was fabricated; the following could not be executed or confirmed, and why:

- **No live hosted-backend interaction.** No PAT, no signed packet, no live org: `admit-packet`
  against the real app, packet sign/upload through the real SPA, and the worker's production env
  (`FIREWORKS_API_KEY`, `AGENT_PLATFORM_PAT`, `AGENT_PLATFORM_API_URL` on App Service) are read
  from code, not executed. The "VyomGrid tokens" claim rests on `config/config.example.json` +
  `cli_config.py` resolution order and the absence of any PAT env in the worker image.
- **No live webhook delivery** (unit R1 `tasks/03` — the live signed-webhook deploy — is not
  built per CLAUDE.md §8); no end-to-end `agent-cli review` run (needs a Fireworks key + `gh` auth
  on a real PR); no onboarding/interview/job executed anywhere (read-only audit; the CLIs were run
  with `--help` only).
- **Which `TenantRegistry` source production uses** (hosted DB via `GET /api/runtime/tenant-config`
  vs a static file) is env-dependent — both paths exist and are ADR 0065-governed.
- **Plugin publication state** (marketplace repo, grants, install base) — outside this monorepo.
- **A live private-repo clone** remains the one unverified step of unit X3 per ADR 0070's own
  status line; N4's no-credential clone is read from code and consistent with that record.
- The prior audit's front-door note said its own fix had "not yet landed"; this audit finds ADR
  0147 **landed in code** (`_helpers.py:2591-2605`) — that sequencing, not any behavior, is
  inferred from file state vs the prior report's date.

---

## 5. Plain-language answer (for the owner to quote)

The product is the hosted web app; the Claude plugin and `agent-cli` are its execution runtime, and
they connect through exactly one idea: you sign in to the web app, mint a personal API token, and
everything your local Claude Code does — via ten skills that run small deterministic helper
commands — reports back to the app over one authenticated channel, with an offline spool when the
network isn't there. The apps meet in two places: your machine pulls context and signed
work-packages *from* the app (packets, tenant config, compiled skills), and pushes run records
*back*; the app never pushes to your machine, and your source code never leaves it. The two
operating modes are where it strains: Mode B (hosted) genuinely works end-to-end for public repos —
a phone request becomes a dossier, human gates, and a hosted worker running the six agents on our
LLM budget — but it currently stalls silently because its own planning steps stamp their outputs
under a placeholder tenant the org can't see, and it clones private repos without credentials; Mode
A (your machine, your tokens) is real but half-wired — a PR push is answered with a silent "ignored",
the local review's text never reaches the app, and the AI-led understanding that fills the Product
page simply never runs for you. The pattern across all five workflows is the same: every individual
piece is built and tested, the joins between them — token in the worker's env, packet created before
it's admitted, mode checked before work is queued — are where the system currently loses the plot,
and every one of those joins is named with file-and-line evidence above.
