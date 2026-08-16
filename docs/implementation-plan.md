# Implementation Plan (Use-Case Aligned)

This roadmap is structured entirely around the **Minimum Viable Cases** (defined in `docs/minimum-viable-cases.md`). Instead of building abstract platform modules, each phase delivers a concrete, production-ready developer or operator SKU.

> **Near-term priority override:** see [current-implementation.md § Direction: Claude Code ecosystem wedge](current-implementation.md#direction-claude-code-ecosystem-wedge-current-priority). Incident Learning and Code Correction (Phase 3 below) are pulled forward and built alongside Change Impact Analysis as a four-agent closed loop, distributed as a Claude Code skill/plugin rather than the GitHub Action/Azure webhook SaaS model this document otherwise assumes. **2026-08-16: Feature Planning/Build (Phase 2 below) is also pulled forward into the wedge**, scoped narrow (single-repo, draft PR only, no ticketing webhook) rather than the full Case 4/5 SaaS workflow described below — see [current-implementation.md § six-agent closed loop](current-implementation.md#direction-claude-code-ecosystem-wedge-current-priority). **Phase B (Agent Monitoring + Human Platform backend/UI, below) is now also pulled forward** — planned ahead of the wedge having real users, per an explicit 2026-08-10 decision to plan toward the full platform spec rather than wait; **2026-08-16: a Supabase/Postgres storage option and the GCP Cloud Functions adapter (Phase 1 below) are reprioritized near-term** alongside it, driven by the wedge's first external tester deploying on Google Cloud + Supabase — see [current-implementation.md § Deployment target: GCP + Supabase](current-implementation.md#deployment-target-gcp--supabase-2026-08-16). This document remains the reference for the longer-term SaaS phase sequence once the wedge has proven itself.

---

## Phase 0: Bootstrapping the Dev Sandbox & Product Understanding
**Goal:** Establish PR Review (offline from PR link) and Deployment (onboard from repo URL) entry points, plus Product Understanding as context supplier.
*(Refer to [`phase-0-bootstrapping.md`](phase-0-bootstrapping.md) for exact flows.)*

*   **Deploy Agent:** `agent-cli deploy --repo-url` — fork, graphify map, constitution, CI workflow, victim branch.
*   **PR Review Agent:** `agent-cli review --pr-url` — offline PR review with merge recommendation (PU + CIA pipeline).
*   **CI mode:** `agent-cli impact` or GitHub Action — runs on checked-out repo in customer CI.

---

## Phase B: Agent Monitoring + Human Platform (Backend/UI)
**Goal:** Give the four-agent wedge loop a real backend and UI — run history you can query and browse, and an approval inbox for Code Correction PRs — instead of raw JSONL files and `gh pr` commands. Plans toward the full [Agent Monitoring Platform](components/agent-monitoring-platform.md) / [Agent Human Platform](components/agent-human-platform.md) specs, sequenced so v1 fits the wedge's current single-tenant, synchronous-CLI reality and v2+ adds what only makes sense once agents run as background/scheduled jobs for multiple tenants.

**Why now, ahead of "real users":** decided 2026-08-10 — the operator (today, the solo user) is already the first user of this observability gap; reading `agent_history.jsonl` directly and approving PRs via bare `gh pr` commands is a real workflow cost worth fixing before onboarding anyone else, not just an enterprise concern to defer.

**2026-08-10 gap review against best-in-class agent studio/observability tooling** (LangSmith, Langfuse, Arize Phoenix, Braintrust, Helicone, LangGraph Studio, AutoGen Studio, OpenAI Agents SDK HITL pattern) surfaced six gaps vs. the v1 scope below; decisions per gap are folded into v1/v2 as marked:

1. **Cost/token capture** — `ClaudeAgentSDKClient` already receives `ResultMessage.total_cost_usd`/`.usage` and discards them; every gateway/observability tool treats this as table stakes. **Decided: defer** — tracked as a good-to-have for v2, not blocking v1.
2. **Prompt-version stamp per run** — nothing links a run to which `agent_core/prompts/*/system.md` revision produced it, which blocks any future eval work. **Decided: defer** — same as above, v2 good-to-have.
3. **Regression/eval harness** — Braintrust-style eval-gated CI (re-run a fixed case set before a prompt/agent change ships). **Decided: in scope for v1**, sized down (see below).
4. **Reject-reason capture** — approvals were binary; `docs/components/feedback-intelligence.md`'s whole input is "why was this overridden." **Decided: in scope for v1.**
5. **HITL gates only at PR-merge**, after the patch is already applied and tested — unlike the OpenAI Agents SDK pattern of pausing before the risky action. **Decided: design the earlier gate into the plan now; not built in v1** (see note below).
6. **No pipeline-stage visibility** in the UI (which of PU → Incident Learning → Change Impact → Code Correction a run reached/failed at) — cheap since the `ContextBus` snapshot v1 already persists has everything needed; folded into the run detail page bullet below.

**2026-08-10 gap review against open-source agent studios** (LangGraph, CrewAI, AutoGen/AG2, Dify, Flowise) — see [current-implementation.md § 2026-08-10 gap review](current-implementation.md#2026-08-10-gap-review-open-source-agent-studio-landscape) for the full discussion. One decision folds into v1 below:

7. **No visual builder/canvas.** Every open-source agent studio centers on a canvas for composing/inspecting a pipeline; the wedge's four-agent loop is fixed code + Markdown skills with no visual equivalent. **Decided: minimal read-only pipeline canvas pulled into v1** (see below) — not a drag-and-drop editor; the four-agent sequence (PU → Incident Learning/Change Impact → Code Correction) stays fixed by design, not user-composable, so there's nothing to "build" visually yet, only to *see*.

### v1 — single-tenant, local-first (builds on what exists) — ✅ built 2026-08-10

**2026-08-10 element breakdown** (backend/frontend discussion) — two stack decisions made, folded into the bullets below:
- **Storage: dual-write, not replace.** SQLite is additive; the existing, tested JSONL writer in `AgentHistoryEngine` stays untouched. Lowest risk — nothing that works today changes behavior.
- **Frontend: server-rendered (Jinja2), not a React/Vite SPA.** Same FastAPI app serves HTML; no build step, no node toolchain, no separate dev server — matches the wedge's local-first/no-dashboard-required philosophy. **Built as plain HTML forms, not htmx** (see UI v1 bullet below) — same goal, avoids an external CDN/JS-library dependency.

**Backend — built**

*   **Data layer (`agent_monitoring/db.py`, SQLite):**
    *   `runs` — mirrors `AgentRunRecord` (already has `tenant_id`, `status`, timestamps, `error`).
    *   `context_snapshots` — `run_id` FK, JSON blob of the `ContextBus` at run completion (today in-memory per CLI process, discarded on exit).
    *   `approvals` — `id`, `run_id` FK, `type` (`code_correction_pr` now; `code_correction_patch` column reserved so the later pre-apply gate below doesn't force a reshape), `status` (`pending`/`approved`/`rejected`), `reason`, `pr_url`, timestamps.
    *   No migration framework (Alembic etc.) for v1 — single SQLite file, single tenant, `CREATE TABLE IF NOT EXISTS` is enough.
    *   Write path: `AgentHistoryEngine.start_run`/`complete_run` (`agent_monitoring/history.py`) dual-write to SQLite via `agent_monitoring/db.py`, wrapped in the same try/except-and-log pattern as the JSONL write — a SQLite failure never breaks the JSONL path. `agent_monitoring/instrumentation.py` wraps this for `agent_core/cli.py`'s `cmd_review`/`cmd_impact`/`cmd_correct`, and also persists the `ContextBus` snapshot at run completion.
*   **Read API (`agent_monitoring/api.py`, FastAPI):** JSON endpoints under `/api/*` — `GET /api/runs` (filter by tenant/status, paginated), `GET /api/runs/{id}`, `GET /api/runs/{id}/context` (the persisted `ContextBus` snapshot + derived pipeline-stage status). `/api/*` instead of bare `/runs` because the bare paths serve the HTML UI (see below) — this is the one path-naming refinement vs. the original sketch. This is the read layer of the Agent Monitoring Platform spec; the orchestrator/job-queue/concurrency-limit parts of that spec are v2 (see below) — Phase 0 agents still run synchronously inside `agent-cli`, not as scheduled background jobs, so there is nothing to queue or rate-limit yet. Binds to `127.0.0.1` only, no auth, no CORS beyond localhost — must gain auth before it is ever exposed beyond localhost. Launch with `agent-cli serve` (needs `uv sync --extra monitoring`).
*   **Approval inbox v1:** an `ApprovalItem` model populated when `CodeCorrectionAgent` opens a PR (`cmd_correct` in `agent_core/cli.py` hooks on `CodeCorrectionResult.status == "proposed"` with a `pr_url`). Endpoints: `GET /api/approvals`, `POST /api/approvals/{id}/approve` (`gh pr merge`), `POST /api/approvals/{id}/reject` (`gh pr close`, **requires a `reason` form field** — persisted on the `ApprovalItem`, not discarded, so it's available to feed a future Feedback Intelligence agent).
    *   *User Focus:* no RBAC/multi-user, no notification routing in v1 — pull-based (operator opens the UI), matching the current single-operator trust model. This is the explicit, tracked gap vs. the full Agent Human Platform spec (governance engine, RBAC, escalation router), not an oversight.
*   **Minimal eval/regression harness (`agent_core/eval_harness.py`, `agent-cli eval`):** replays fixture diffs (`tests/fixtures/eval_cases/<case>/`) through Product Understanding → Incident Learning → Change Impact Analysis and diffs the new report against a saved-good `expected_change_impact_report.md`. Not part of the API — a standalone CLI command against fixtures. Not a full eval framework (no scoring rubric, no CI gate yet) — just enough to catch a prompt edit silently changing behavior. Code Correction replay was scoped out of v1 (Change Impact alone already exercises the LLM path the harness needs to catch drift in).

**Frontend — built**

*   **UI v1:** one local web UI (Jinja2 templates) served by the same FastAPI app — a run history table (`/`), a run detail page (`/runs/{id}`: context + report, **including which pipeline stage — PU / Incident Learning / Change Impact / Code Correction — the run reached or failed at**, from the persisted `ContextBus` snapshot), and the approval inbox (`/approvals`: diff view, approve/reject). No auth in v1. **Approve/reject use plain HTML forms** posting to `/ui/approvals/{id}/approve|reject` (full-page POST + 303 redirect back to `/approvals`) rather than htmx — same "no build step" goal without adding an external JS-library/CDN dependency; the `/api/*` JSON endpoints remain available separately for programmatic use.
*   **Minimal pipeline canvas:** a read-only row of styled stage labels (not literal `<svg>` — CSS flexbox spans, simpler to theme and equally sufficient for read-only status) on the run detail page showing the fixed PU → Incident Learning → Change Impact → Code Correction sequence with each stage's status (`reached`/`skipped`/`failed`) for that run, derived in `derive_pipeline_stages()` (`agent_monitoring/api.py`) from the persisted `ContextBus` snapshot — the "see the pipeline" half of what a studio canvas gives you, without the "compose the pipeline" drag-and-drop half (see gap 7 above).
*   **Earlier HITL gate — ✅ built 2026-08-11:** an optional pre-apply approval point in `CodeCorrectionAgent`, gated by `agent-cli correct --require-patch-approval`. `CodeCorrectionAgent.execute()` now pauses after `_generate_patch` (once a patch exists and a `--test-command` is available) and, instead of calling straight into apply/test/push/PR, hands the patch to an `approval_sink` callback (`agent_core/cli.py::_patch_approval_sink`) that persists a `code_correction_patch` `ApprovalItem` via `agent_monitoring/db.py::create_patch_approval` (new `patch_data` JSON column on `approvals`, additive — no schema reshape needed since `approvals.type` was already free-text). The run record is marked `pending_approval` and the CLI exits 0 without touching the repo. The apply/test/push/PR logic itself was extracted out of the agent into a standalone `apply_and_propose_patch()` function (`agent_core/agents/code_correction.py`) so it can run both from the synchronous CLI path and from the resume path below.
    Resuming happens through the existing approval API, not a separate CLI command: `POST /api/approvals/{id}/approve` on a `code_correction_patch` item now branches in `agent_monitoring/api.py` — for this type it calls `apply_and_propose_patch()` directly (no live `ContextBus`, just the persisted `patch_data`), then on success resolves the approval `approved` and chains a new `code_correction_pr` approval (so the existing merge-approval step still applies), or on failure resolves it `apply_failed` with the failure detail as `reason` and marks the original run `failed`. Rejecting a `code_correction_patch` item just marks it `rejected` — no `gh` call, since no branch/PR exists yet at that stage. The approvals UI (`/approvals`) renders the pending patch diff inline and labels the button "Approve & apply" instead of "Approve & merge" for this type. Tests: `tests/agent_core/test_cli_instrumentation.py::test_cmd_correct_require_patch_approval_pauses_before_apply`, `tests/agent_monitoring/test_api.py` (patch-approval success/failure/reject cases).

**Tests:** `tests/` (new top-level pytest suite, 46 tests) — `tests/agent_monitoring/` (SQLite layer, dual-write, FastAPI JSON+HTML routes) and `tests/agent_core/` (CLI instrumentation via a stub `LLMClient`, eval harness against `tests/fixtures/eval_cases/payment-retry/`). Run: `uv sync --extra dev --extra monitoring && uv run pytest`.

### v2+ — multi-tenant, scheduled/background agents (full spec)

*   **Orchestrator:** job queue, concurrency limits, retry/backoff, lifecycle manager (start/pause/terminate, timeouts, budgets) — only load-bearing once agents run as background or scheduled jobs (e.g. Phase 4's cron audits, or Model B webhook-triggered runs) rather than synchronous CLI invocations.
*   **Governance:** RBAC, team routing rules, SLA tracking on pending approvals, escalation router, notification channels (Slack/Teams/email) — the rest of the Agent Human Platform spec's build checklist.
*   **Cost/token capture:** add `cost_usd`/`usage` fields to `AgentRunRecord`, populated from `ResultMessage` in `ClaudeAgentSDKClient` (currently discarded). Good-to-have, not blocking v1.
*   **Prompt-version stamping:** hash/tag the system+user prompt used per run so runs can be correlated to prompt revisions. Good-to-have, not blocking v1; prerequisite for a real eval framework beyond the v1 minimal harness.
*   **Agent Evaluation Engine:** drift/regression/prompt-effectiveness tracking, fed by the same run history store — grows out of the v1 minimal eval harness once prompt-version stamping exists.
*   **Storage:** SQLite → a durable multi-tenant store once concurrent multi-tenant load requires it.

*Colleague Focus / User Focus split follows the same pattern as other phases once v1 is scoped into concrete tasks — not broken out further here since v1 is small enough to sequence as a single build.*

---

## Phase C: Docs↔Code Bridge Index (planned, not started)
**Goal:** Give the wedge a way to go from "this function/file" to "the docs that explain why it's shaped this way" and back — ADRs, product rules, postmortems, and the Confluence/Notion pages `agent-cli sync-docs` pulls into `constitution/docs/`.

**Correction (2026-08-12):** an earlier version of this section assumed `codebase-memory-mcp` was closed-source and proposed building a whole separate docs graph from scratch. Checked the actual repo — [github.com/DeusData/codebase-memory-mcp](https://github.com/DeusData/codebase-memory-mcp) is MIT-licensed, ~38k stars, full C source available. More importantly, **querying our own already-indexed project directly showed it already parses Markdown into the graph**: `get_graph_schema` on this repo returns a `Section` node label with 814 instances, one per Markdown heading across `docs/`, `constitution/`, `codeBaseKnowledgeGraph/`, etc. (e.g. `search_graph(label="Section")` returns entries like `docs/objective.md` → `"1. Software Development Platform"` with `file_path`/`start_line`/`end_line`), each linked to its parent `File` node the same way code symbols are (`(File)-[DEFINES]->(Section)`, confirmed via `query_graph`). So the plan below is much smaller than originally scoped — it's a bridge on top of an existing capability, not a second graph system:
- **What already exists (free, via the existing MCP tools):** Markdown files are already `File` nodes; headings are already `Section` nodes with `qualified_name`/`file_path`/`start_line`/`end_line`; full-text (BM25) and semantic search already cover Markdown content the same as code (`search_graph(query=...)`, `search_graph(semantic_query=[...])`).
- **What's actually missing:** `Section` nodes are graph *islands* today — `in_degree`/`out_degree` are 0 for every one sampled. There is no edge type for "this doc section mentions this file/function/class" — a postmortem's `files:` frontmatter, a product-rule bullet scoped to specific files, or a Confluence/Notion page discussing a module by name are all currently invisible to the graph, even though the file-path information already exists in our own frontmatter (`agent_core/agents/incident_learning.py::_parse_postmortem`, `agent_core/agents/product_understanding.py::_load_synced_docs`).
- **`manage_adr` is not a fit for this:** it's a single per-project ADR document with a `sections` query mode for that one document — not a multi-document store, so it can't hold many separate postmortems/product-rule files/synced pages as distinct entries.
- **Proposed bridge (design only — not built):** a small, separate mapping table (SQLite, sibling to `agent_monitoring/db.py`'s pattern) keyed on `(doc_section_qualified_name, code_file_path)`, populated by a new `agent-cli index-docs` command that: (1) calls `search_graph(label="Section")` (already-indexed, no re-parsing needed) to enumerate doc sections under `constitution/`, `incidents/`, `docs/`; (2) for each, resolves file mentions from explicit frontmatter where present (postmortems' `files:`) and from `codebase-map.json`'s known file list for the rest; (3) writes the resulting edges to the bridge table. No fork of `codebase-memory-mcp` needed — we only ever call its existing read tools (`search_graph`, `query_graph`, `get_code_snippet`) plus write our own small side table; contributing a native `MENTIONS_FILE` edge type upstream into their C codebase remains an option later if this proves valuable enough to be worth their maintainers' review process, but isn't the starting move.
- **Consumer:** `ProductUnderstandingAgent`'s `synced_docs` field (see connector work above) becomes relevance-filtered — instead of listing every doc in `constitution/docs/` unconditionally, it can join against the bridge table to return only docs actually linked to the current diff's files, closing the "unfiltered by relevance" gap called out when `synced_docs` was first built.

**Not decided yet, needs discussion before building:** whether this is worth building before the wedge has real users, and sequencing vs. the connector categories that are explicitly paused as of 2026-08-12 (see wedge memory). Building it is now cheap enough (a bridge table + one new CLI command, not a new graph engine) that the bar for "worth it" is lower than the original write-up implied — still the user's call, not assumed.

---

## Phase 1: "Change Impact Analysis" SKUs (Cases 1 & 2)
**Goal:** Deliver deep blast-radius prediction before merging. Focuses on read-only access to code diffs backed by Product Understanding context.

### Case 1: Skeptical Eng Lead (The Automated PR Report)
*   **Workflow:** Developer opens PR -> **offline** `agent-cli review --pr-url` locally OR CI runs composite action with `pr_url` -> **PR Review Agent** (PU + CIA) -> markdown report -> posted as sticky PR comment.
*   **Colleague Focus:** 
    - Build the **Product Understanding Agent** sub-module to index, query, and deliver scoped architectural metadata based on modified file paths.
    - Write prompt instructions for the **Change Impact Agent** to trace database/API dependencies using the PU context.
*   **User Focus:** Set up the custom GitHub Action workflow and format the final markdown report to look highly readable and actionable.

### Case 2: Bold Team / Anti-Bot (On-Demand IDE Check)
*   **Workflow:** Developer runs `uv run agent-cli review --pr-url ...` or `agent-cli impact --local` before pushing.
*   **Colleague Focus:** Ensure local credentials protection and fast context-retrieval performance.
*   **User Focus:** Package the VS Code plugin (thin client) to call the local script, render the markdown in a sidebar Webview, and add gutter decorations highlighting high-impact lines of code based on PU dependency results.

### Planned enhancements (informed by Spiderbrain/Macroscope review, 2026-08-12 — not built)

Competitive review of [Spiderbrain](https://spiderbrain.ai/) and [Macroscope](https://macroscope.com/) surfaced techniques worth folding into Change Impact Analysis. Excluded from this list on purpose: Macroscope's iterate-until-tests-pass fix loop and its auto-approve-without-human behavior — both considered and explicitly not adopted for now.

*   **Deterministic blast-radius/severity score alongside the LLM narrative.** Today's Change Impact severity (🔴/🟡/🟢) is pure LLM judgment — not reproducible, and two runs on the same diff could disagree. Spiderbrain scores blast radius (co-failure reach) and severity (impact-if-it-fails) as two separate, deterministic, graph-degree-based axes. We already have the raw data for a cheap version of this: `codebase-memory-mcp`'s `search_graph(min_degree=...)`/`query_graph` expose in-degree/out-degree per file/symbol, and `ProductUnderstandingAgent` already computes `related_files`/`edges` per diff. A numeric score computed from that (not an LLM call) could run alongside the narrative report, and — usefully — gate `--require-patch-approval` automatically once a diff's blast radius crosses a threshold, rather than that flag being all-or-nothing.
*   **Keystone/hub flagging in the report.** Spiderbrain surfaces "keystones" — structurally load-bearing files everything depends on — as natural review/protection points. Derivable today from the same degree data as the score above; no new graph infrastructure needed, just a query and a report section.
*   **Blind-spot / confidence self-reporting.** None of our reports currently say what they *don't* know. Worth adding a line to the Change Impact report template when PU context is thin (e.g. a modified file has zero entries in `codebase-map.json`, or an incident's `files:` frontmatter couldn't be resolved) — surfacing "the graph doesn't know about X" rather than silently producing a confident-sounding report anyway.
*   **Detection Mode toggle** (Macroscope: "Prefer Coverage" vs. "Prefer Precision"). A user-tunable flag on Change Impact / Code Correction trading off false positives vs. false negatives — cheap to add (a prompt variant + a CLI flag), no new infrastructure.

---

## Phase 2: "AI-Powered Specs & Code Generation" SKUs (Cases 4 & 5)
**Goal:** Transition from analysis to active creation, converting business requirements into specifications and then into pull requests.

**2026-08-16: pulled forward into the wedge, and now built** (`agent_core/agents/feature_planning.py`/`feature_build.py`, `claude_plugin/skills/feature-planning|feature-build/`) — ahead of the rest of this phase's SaaS-webhook framing — see [current-implementation.md § six-agent closed loop](current-implementation.md#direction-claude-code-ecosystem-wedge-current-priority). The wedge version of Feature Planning/Build below is deliberately smaller than Cases 4/5 as originally scoped: plain-language input instead of a ticketing webhook, one repo instead of multi-tenant, draft PR requiring human approval instead of an "Approve and Build" UI. The original solo-build reliability risk that kept this phase deferred is addressed by that narrower scope, not by assuming the risk away — Feature Build's own diff still goes through a Change Impact self-check and only ever opens a draft PR, never merged or marked ready for review by the agent itself.

### Case 4: Product Manager Spec Engine (PBI to Technical Spec)
*   **Workflow:** PM inputs a ticket description (Jira/ADO) -> Feature Planning Agent interrogates the Product Constitution -> Outputs a detailed Spec Plan and Task File.
*   **Colleague Focus:** Build the Feature Planning Agent. Standardize its questioning workflow (progressive clarification, no huge questionnaires).
*   **User Focus:** Set up the ticketing system webhooks and design the specification approval UI where the PM can click "Approve and Build."

### Case 5: Move-Fast Code Build (Plan to Draft PR)
*   **Workflow:** Approved Task File -> Feature Build Agent writes code + tests -> Submits a draft PR.
*   **Colleague Focus:** Build the Feature Build Agent to parse Task Files, modify files, write corresponding tests, and run local linter checks.
*   **User Focus:** Manage the workspace lifecycle and automatically trigger CI tests on the newly pushed draft branch.

---

## Phase 3: "Production Diagnostics & Remediation" SKUs (Cases 3, 8 & 9)
**Goal:** Connect live runtime and error observations directly to automated code fixes.

### Case 8: Prod UX Error Digest (Observability Watcher)
*   **Workflow:** Watch observability logs (Sentry/Datadog) -> Generate a weekly frontend error trend digest.
*   **Colleague Focus:** Build the Frontend Runtime Agent to parse API error trends and trace them back to specific routes.
*   **User Focus:** Schedule the ingestion script and format the error digest report for the operator inbox.

### Case 3: Post-Incident RCA (SRE Root Cause Analysis)
*   **Workflow:** Incident alert triggers -> Incident Learning Agent matches the incident timeline against recent deployments and git history -> Produces a root-cause report + recommended constitution policy guardrail.
*   **Colleague Focus:** Connect incident logs to code diffs. Produce the RCA reasoning prompt.
*   **User Focus:** Integration with incident alert systems (e.g., PagerDuty) and design the policy update approval flow.

### Case 9: "Fix It For Me" (Automatic Patch Proposals)
*   **Workflow:** An approved RCA or error finding is selected -> Code Correction Agent generates a patch branch -> Opens a fix PR.
*   **Colleague Focus:** Build the Code Correction Agent to execute narrow, targeted file edits that solve specific error outputs.
*   **User Focus:** Ensure these fixes follow the "Constitutional Implementation Mode" to prevent any code drift or architectural bloat.

---

## Phase 4: "Operational & Compliance Audits" SKUs (Cases 6 & 7)
**Goal:** Run scheduled, high-level checks against infrastructure and code quality guidelines to detect architectural drift.

### Case 6: Compliance & Architecture Audit (Weekly Health Check)
*   **Workflow:** Weekly cron job runs -> Backend Architecture Agent scans the entire codebase against the Product Constitution -> Generates a compliance report.
*   **Colleague Focus:** Build the Architecture Audit prompts. Ensure it detects violations of your repository's technology decision boundaries.
*   **User Focus:** Design the scheduler trigger and output the clean violation scorecard to the Human Platform Inbox.

### Case 7: Infra & Messaging Digest (Platform Health)
*   **Workflow:** Daily scan -> Infrastructure Agent inspects IaC templates and cloud resources (queues, event hubs, drift) -> Generates an operational health digest.
*   **Colleague Focus:** Build the cloud-agnostic Infrastructure Agent prompts.
*   **User Focus:** Wrap these scripts into lightweight Azure Functions triggered via cron/timer bindings, verifying multi-trigger support.

---

## Use-Case Ownership Matrix

| Phase | SKU (Use Cases) | Colleague Focus | User Focus |
|-------|-----------------|-----------------|------------|
| **Phase 0** | Bootstrap & Product Brain | Benchmark failure cases, write PU Agent scoped-context queries | Set up Forked Repo, run `graphify` map, script runner wrapper |
| **Phase B** | Monitoring + Human Platform (Backend/UI) | Agent History Engine → SQLite, ContextBus persistence, read API | Approval inbox UI, run history UI, `gh pr merge`/`close` wiring |
| **Phase 1** | Change Impact (Cases 1 & 2) | Blast-radius LLM logic, dependency parsing, PR Agent prompts | Git actions, VS Code extension Webviews & gutters |
| **Phase 2** | Spec & Build (Cases 4 & 5) | Feature Planning & Build agent logic | Ticket webhook glue, approval UX flow |
| **Phase 3** | Diagnostic & Fix (Cases 3, 8, 9) | Sentry trace links, incident RCA prompts, narrow patch gen | Alert triggers, SRE inbox, safety guardrail enforcement |
| **Phase 4** | scheduled Audits (Cases 6 & 7) | Compliance prompt rule checkers, IaC scanners | Cron scheduler triggers, Azure Function deployment wrappers |
