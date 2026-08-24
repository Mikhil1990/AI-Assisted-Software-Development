Paste everything below into the new session as the first message. It is a **docs-first** brief: Mode A (specs + ADR) → `tasks/` → Mode B (code). Do not implement in the first sitting.

---

# Session brief — hosted Web UI as HITL for the other persona

**Lane:** `/product-change` first (intent + specs). **No code** until every decision this wedge needs is closed and task files exist.

**Process (one shot, three sittings if needed):**
1. **Mode A** — interrogate the questions below, write **one new ADR** if a closed ADR is refined (append-only; do not edit old ADRs). Strike/add rows in the named specs’ *Decisions Required* / *Verified Decisions*. Flip Status only when that spec is decision-complete. **Stop. Do not implement.**
2. **Tasks** — only then write or amend `tasks/` for the spec you will actually build. One task file = one sitting. No forks of closed decisions.
3. **Mode B** — `/tech-change`: read §Start here, Review Notes, Before-you-start; baseline `uv sync --extra dev --extra monitoring && uv run pytest`; implement; append `docs/status/direction-wedge.md` + `docs/status/<phase>-implementation-log.md`.

**Do not** generate a new Phase D spec unless the stitch cannot live in the existing specs named below. Prefer scheduling work that is already specified.

---

## Intent (what we decided in conversation — not yet an ADR)

The developer stays in **Claude Code plugin and/or VS Code**. That person is often **blocked on another human** (PM, reviewer, SRE). Those people will not open `127.0.0.1`. So we need a **hosted Web UI** (same SPA, not a second product) where they approve.

We are **not**:
- Retiring local-first plugin/CLI
- Storing customer context or source on a long-lived **VM**
- Making the hosted app **execute** agents against a durable clone
- Rebuilding the dashboard from scratch

We **are**:
- Putting the **existing SPA** (`agent_monitoring/frontend/`, `/app`) on a URL with **login**
- Using **shared Postgres** so the other user’s browser sees the same `approvals` / runs as the developer’s run
- Keeping **cache-based** repo contact ([ADR 0015](docs/decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)): ephemeral read-only cache, evicted after the run
- Keeping **local `AUTH_MODE=local`** working with no login ([ADR 0016](docs/decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md))

**UI lift:** screens already exist. The work is **reachability + shared store + every gated run actually creating an inbox row**.

---

## ADRs — do not reopen (cite them; they already match)

| ADR | Why it stays |
|-----|----------------|
| [0001](docs/decisions/0001-dashboard-first-hitl-with-pr-sync.md) | Dashboard is the primary HITL surface; PR is secondary |
| [0008](docs/decisions/0008-local-first-distribution-via-claude-code-plugin.md) | Plugin is distribution; cloud is not a prerequisite **to use** the wedge |
| [0011](docs/decisions/0011-multi-tool-plugin-distribution-mcp-scoped-to-agents.md) | Multi-tool plugins; plugin is not the hosted product surface |
| [0012](docs/decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md) | Hosted webhook path must **pause on the same dashboard gate** (decided, **not built**) |
| [0014](docs/decisions/0014-product-surfaces-as-one-platform-three-surfaces.md) | Web + VS Code + notifications; plugin stays **separate** (2026-08-24 amendment) |
| [0015](docs/decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) | Hosted = UI + orchestration; cache not clone; Azure/AWS/GCP only for cache pods |
| [0016](docs/decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md) | CLI/plugin never depend on accounts |
| [0018](docs/decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md) | Nav model; do not revive `dashboard-spec.md` as build instructions |
| [0020](docs/decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md) | Cookie for web; PAT for IDE; SPA same-origin `/app` for v1 |
| [0021](docs/decisions/0021-retire-server-rendered-ui-spa-only.md) | One web surface: the SPA |

**Likely new ADR (only if Q1 or Q2 below closes a product-shape fork):** e.g. “Native plugin skills dual-write HITL to the monitoring API when a hosted URL is configured” — that would **amend** 0008’s consequence (“native skill runs are invisible to the dashboard”), not silently rewrite 0008.

---

## What to revisit in specs (by phase)

Phases **2–4** stay behind Phase D for new screens. This wedge does **not** unlock inventing Phase 2/3/4 UIs; it unblocks **other humans acting on the existing inbox**.

### Must revisit (this is the wedge)

| Spec | Why | Mode |
|------|-----|------|
| **[phase-d/01](docs/constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md)** | Already built: `AUTH_MODE` local/hosted, OIDC, cookie, PAT, org-scoped API. Revisit only to **state the hosted SPA deploy story** (same process as `agent-cli serve`, not a data VM) and that localhost bind is the local posture, not the product. Do not re-ask D5/D11. | Mostly **status/docs reconcile**; new tasks only if deploy/bind is missing from Implementation Plan |
| **[ADR 0012](docs/decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md) implementation** — likely **[phase-1/07](docs/constitution/specs/phase-1/07-serverless-webhook-adapters/spec-plan.md)** + webhook handler, **not** a new Phase D spec | Auth blocker is gone (d/01). Work is: webhook **creates `approvals` and pauses** (or **enqueues** — see Q3) instead of running to completion. Packaging gap for Functions still documented in `cloud_deployment/README.md`. | If 07 is a review baseline, **add Verified Decisions + tasks** or a thin follow-on spec rather than pretending 07 is still greenfield |
| **Plugin instrumentation** — [phase-b/01](docs/constitution/specs/phase-b/01-run-history-store/spec-plan.md) / skills under `claude_plugin/skills/` | Native skills often **do not** write run/approval history ([0008](docs/decisions/0008-local-first-distribution-via-claude-code-plugin.md)). The HITL story **fails** unless gated plugin steps land in the hosted store. | **New decisions + tasks** (this is the gap the conversation found) |
| **[phase-d/07](docs/constitution/specs/phase-d/07-vscode-surface-parity/spec-plan.md)** | VS Code already uses PAT against the API. Revisit only: **monitoring base URL** for hosted vs local; signed-in inbox vs local `agent-cli`. Do not reopen D5 (plugin is not a fourth surface). | Small Verified Decision + tasks if URL config is unspecified |
| **[phase-b/02](docs/constitution/specs/phase-b/02-read-api/spec-plan.md)** | Review baseline still says localhost / no auth. **Stale vs d/01.** Reconcile in Review Notes / status, do not re-implement the API. | Docs-only unless bind/`0.0.0.0` is still hardcoded |

### Revisit only if the first hosted deploy is multi-repo / multi-user filesystem

| Spec | Why |
|------|-----|
| **[phase-d/09](docs/constitution/specs/phase-d/09-session-and-org-context-memory/spec-plan.md)** | Digests need `AGENT_REPO_ROOT`; unset → 503. Fine for single-repo local. **Per-org path** is future. Out of scope unless you claim hosted session-digest write-back in v1 of this wedge. |

### Do not start in this wedge (already sequenced; would expand scope)

| Spec | Why skip now |
|------|----------------|
| **[phase-d/05](docs/constitution/specs/phase-d/05-command-center-fleet-view/spec-plan.md)** | Fleet view; **nothing auto-submits to the job queue** yet. Related to Q3 but not required for “one other human opens `/app` and approves.” |
| **[phase-d/08](docs/constitution/specs/phase-d/08-notification-and-async-approval/spec-plan.md)** `tasks/02` | Email/digest/PR write-back. Nice after inbox works in a browser; not the first HITL. |
| **[phase-d/06](docs/constitution/specs/phase-d/06-onboarding-and-first-run/spec-plan.md)** | Cache-pod onboarding already decided (0015). Don’t rebuild. |
| **[phase-2/04](docs/constitution/specs/phase-2/04-spec-approval-ui/spec-plan.md)** | Spec-approval **screen**; unblocked by hosted auth but **not** this wedge. Phase D first. |
| Phase 3/4 UI specs | Same: plug into the shell later. |
| **[phase-0/06](docs/constitution/specs/phase-0/06-ci-trigger/spec-plan.md)** | Model A/B topology already specified; don’t re-litigate customer-hosted vs vendor-hosted. |

### Architecture / status (reconcile after the ADR, not instead of it)

- [docs/architecture/07-deployment-view.md](docs/architecture/07-deployment-view.md) — today is local-first; hosted UI is “not what today runs.” After Mode A, add a **status** line (not a rewrite of history) that hosted SPA+API is the HITL reachability target.
- [docs/status/not-built.md](docs/status/not-built.md) — row **“Hosted webhook path dashboard HITL gate”** is the build target; Phase D “not built” blob is **stale** in places (01–04, 06–07, 09 have moved on — read the spec Status lines, not that paragraph).
- [docs/constitution/product/map/05-surface-map.md](docs/constitution/product/map/05-surface-map.md) — if public bind or `AGENT_MONITORING_URL` becomes a contract.

---

## Questions to answer before any spec edit (Mode A)

Ask these **in order**. Do not dump a questionnaire. Closed ADRs are not on this list.

**Q1 — Native plugin path (product-shape → new ADR if you pick dual-write)**  
When the developer uses **Claude Code skills** (not `agent-cli` subprocess), must a pending approval appear in the **hosted** inbox for the other persona?  
- A) Yes, if `AGENT_MONITORING_*` / API URL is set (skills instrument like `agent-cli`)  
- B) No; gated work must go through `agent-cli` (hosted inbox only for CLI/CI/webhook)  
- C) Hybrid: skills do analysis locally; only apply/PR gates go through CLI that writes the store  

**If A:** that **amends ADR 0008’s consequence**; write ADR NNNN. **If B:** the Web UI wedge only helps CLI/CI/webhook runs — say that explicitly in the spec so we don’t pretend the plugin unblocks the PM.

**Q2 — Where the SPA+API runs (implementation-shape, not a VM for data)**  
Hosted HITL is `agent-cli serve` (FastAPI + SPA) + Postgres, **`AUTH_MODE=hosted`**. It is **not** the cache pod and **not** agent execution. Pick v1:  
- A) Same first-tester target as status: **GCP + Supabase** (Cloud Run / GCE / etc. — name one)  
- B) **Azure** App Service / Container Apps (user preference; conflicts with “GCP first” in status unless you **append** a new status date, don’t rewrite 2026-08-16)  
- C) Customer hosts the dashboard; we only ship the image  

Do **not** pick “a VM that holds context.” Cache stays 0015.

**Q3 — Webhook vs queue (implements 0012)**  
Today Model B webhooks still run **synchronously** in the request; the job queue exists but **nothing auto-enqueues**. For the first hosted gate:  
- A) Webhook writes `approvals` and **returns**; worker/`serve` resumes after dashboard approve (closest to local approve-then-resume)  
- B) Webhook **enqueues** a job (aligns with R9 / d/05, bigger)  
- C) v1 only covers **plugin/CLI-created** approvals on hosted UI; webhook gate is a later task  

**Q4 — Out of scope for v1 of this wedge (confirm)**  
Confirm **out**: fleet command center (d/05), notification digest (d/08 task 02), per-org digest filesystem (d/09 `AGENT_REPO_ROOT` successor), Phase 2 spec-approval UI, RBAC beyond “signed-in org member.”

**Q5 — First cloud for webhook adapters (only if Q3 is A or B)**  
Keep **thin adapters** (Azure/GCP/AWS). Which cloud is the **first real deploy** of the **paused** webhook? Default in docs is **GCP**; changing it is a status append, not a multi-cloud rewrite.

---

## Suggested Mode A output (when questions are answered)

1. ADR NNNN **only if Q1 = A** (plugin dual-write) or Q2 **explicitly supersedes** “GCP + Supabase is the first hosted target.”  
2. Spec updates (Verified Decisions + Implementation Plan + Status), not new phases:  
   - d/01 or a short **“hosted HITL reachability”** section pointing at 0012 + Q2  
   - phase-1/07 or webhook spec: pause/enqueue per Q3  
   - plugin/phase-b: instrumentation per Q1  
   - d/07: API base URL if missing  
3. `docs/status/direction-wedge.md` dated entry: what was decided, link ADR, **next spec/task**.  
4. Then **one** `tasks/` file for the first build sitting (recommend: **hosted `serve` + Postgres + second-user login can see a CLI-created approval** — proves the story without webhook or plugin dual-write). Second sitting: Q1. Third: Q3.

---

## Coding-tool rules for the next session

- Read `CLAUDE.md` §2: if any *Decisions Required* row is still open on the spec you touch, **Mode A only**.  
- Graph first for code (`user-codebase-memory-mcp`, `limit` ≤ 15).  
- K7: don’t add tests unless asked; still run existing pytest before/after Mode B.  
- K8: no commit unless asked.  
- N17: no implementation in the discovery/synthesis sitting.

---

That is the full starter. In the new chat, answer **Q1–Q4** first; then tell the tool to write the ADR/spec/status updates and stop.