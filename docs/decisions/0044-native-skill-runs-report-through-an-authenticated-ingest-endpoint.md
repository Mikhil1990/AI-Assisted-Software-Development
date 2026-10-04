# 0044. Native skill runs report to the hosted backend through an authenticated ingest endpoint; reporting is fail-open with a local spool

**Status:** Accepted
**Date:** 2026-08-29
**Implements:** [ADR 0032](0032-all-surfaces-authenticate-through-the-hosted-app.md) item 2 (the native
skill path gets "a session and a run-reporting call") and closes the build half of
[open question #9](../vision/open-questions.md).
**Amends:** [ADR 0032](0032-all-surfaces-authenticate-through-the-hosted-app.md) item 3 (the
offline/degraded story) **for the execution runtime only** — the auth boundary's fail-closed posture
([ADR 0042](0042-credential-verification-is-local-degraded-mode-fails-closed.md)) is untouched.
**Relates to:** [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md) (execution stays
off our servers), [ADR 0020](0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md) (the revocable
PAT this reuses), [ADR 0009](0009-jsonl-as-source-of-truth-audit-log.md) (JSONL audit trail).

## Context

The four native skills (`change-impact`, `code-correction`, `feature-build`, `incident-learning`)
drive deterministic `agent-cli` helpers — `context`, `plan-context`, `apply-patch` — and the actual
reasoning happens in the calling Claude Code session. **None of that reaches the run history.** Only
the subprocess path (`agent-cli impact` / `correct` / `plan` / `build` / `audit`) records a run, and
it does so by writing the local JSONL trail and the local SQLite `runs` table directly
(`agent_monitoring/instrumentation.py::start_run_record` → `AgentHistoryEngine`). That direct write
works only because the subprocess runs **co-located with the database** — on our server or in the
customer's CI, next to the store it writes.

A native run has neither property. It runs in a developer's editor session, on their machine, with no
database in reach. ADR 0032 decided native runs must "report their runs to the hosted backend" so
"every run — native, subprocess, CI, or webhook — lands in the same run history"; it explicitly did
**not** build it, and named three sub-decisions (§ *Consequences* items 2 and 3). This ADR settles
the transport and the degraded-mode posture. ADR 0032 item 1 (retire the anonymous local path) shipped
as unit P1 / [phase-b/12](../constitution/specs/phase-b/12-retire-anonymous-local-path/spec-plan.md).

The pieces this can build on already exist: the revocable PAT (ADR 0020, minted at `POST /api/tokens`,
verified locally by `agent_monitoring/auth.py`), the org-scoped `runs` table with an `initiated_by`
column (phase-d/03), and the bearer-token auth path on every `/api/*` route (`get_identity`).

## Decision

### 1. Native runs report through a new authenticated ingest endpoint — not a direct DB write, not the job queue

A native skill, at the end of its work, makes **one** authenticated call to a new
`POST /api/runs` endpoint on the hosted backend, supplying a terminal run record (action, repo,
optional PR number, status, the report text or its absence, any error) and the deterministic
`ContextBus` snapshot the run already produced. The endpoint:

- authenticates the caller by **bearer PAT** (the same credential and code path the VS Code
  extension uses — ADR 0020); no cookie, no CSRF (a PAT is `auth_source == "token"`);
- **stamps `initiated_by` server-side** from the token owner's identity — the client cannot assert
  who it is;
- **stamps `tenant_id` server-side** from the token's org — the run is visible only in that org's
  history, which is how `list_runs` already scopes;
- creates the run row already in its terminal state (there is no separate "start" call and no
  "running" row for a native run).

**Rejected — reuse `POST /api/jobs`.** A job is queued work awaiting the orchestrator, with locking
and retry. A native run already executed, in a session we do not control and cannot reproduce (its
`argv` does not exist). Forcing it into `jobs` puts permanently-fake entries — born terminal, never
dispatched — into the one table the fleet view (unit P3) and every queue-health view are built on.
The saving was ~a day of endpoint code against indefinite conceptual debt in `jobs`.

**Rejected — instrument the `agent-cli` helpers to write JSONL + SQLite locally, like the subprocess
path.** On a developer's machine that writes to their local disk, which is not the hosted backend.
It satisfies ADR 0032 only for someone running their own co-located `agent-cli serve`, i.e. not the
hosted product.

**Rejected — a start-at-`context` / complete-at-`apply-patch` lifecycle** giving native runs a live
"running" state. It needs two endpoints, and it leaves orphan `running` rows whenever a session is
abandoned mid-skill (the common case — a developer reads the impact report and stops). A native run
is reported once, when it is already done. Live progress for native runs can be added later as a
`PATCH` without a schema change if it is ever wanted.

### 2. The `agent-cli` gets the backend URL and PAT from the environment

`AGENT_PLATFORM_API_URL` and `AGENT_PLATFORM_PAT` — the PAT minted from the web app's Settings
screen, exactly as the VS Code extension's is (ADR 0020). This matches how `agent-cli` already reads
`FIREWORKS_API_KEY` / `GITHUB_APP_ID` from the environment. No new persisted credential store, no
`agent-cli login` command in this unit (it can come later without breaking this).

### 3. Reporting is fail-open, with a local spool and opportunistic replay

If the ingest call fails — the backend is unreachable, the PAT is rejected, any error — the skill
**does not stop**. The run record is appended to a local spool file
(`~/.agent-platform/spool/runs.jsonl`), the user is told the run is unreported, and the skill
finishes its actual work. Every subsequent `agent-cli` run-reporting call first flushes any spooled
records to the backend before posting its own. If `AGENT_PLATFORM_API_URL` / `AGENT_PLATFORM_PAT`
are unset entirely, the skill spools silently and does not warn — an un-configured developer is not
nagged on every run.

**This is a deliberate departure from [ADR 0042](0042-credential-verification-is-local-degraded-mode-fails-closed.md)'s
fail-closed posture, and it is scoped to the execution runtime, not the auth boundary.** ADR 0042
governs what the *API* does when it cannot verify a credential: deny. This governs what a
*developer's editor* does when it cannot reach the API to file a report: keep working. Blocking local
analysis on a network blip is precisely the "a developer whose editor stops working because a network
call failed will not forgive it twice" failure ADR 0032 §*Consequences* item 3 warned about. The
run is not lost — it is spooled and replayed — so the audit trail is eventually complete, not
sacrificed.

### 4. The subprocess path is unchanged

`agent-cli impact` / `correct` / `plan` / `build` / `audit` keep writing the co-located store
directly. They run next to the database by construction; routing them through an HTTP endpoint on
the same box would add a failure mode for no gain. Unifying `initiated_by` semantics and removing the
hardcoded `tenant_id="local"` on those paths is follow-on cleanup, not part of this decision.

### 5. Scope: presence and attribution only

This unit delivers exactly its done-condition — a native run appears in `GET /api/runs` with
`initiated_by` populated. Cost, token usage and prompt-version stamping stay with
[phase-b/11](../constitution/specs/phase-b/11-cost-and-prompt-telemetry/spec-plan.md) / unit P6. The
ingest endpoint's request body may gain those fields later without a breaking change.

## Consequences

- **A new public API surface:** `POST /api/runs`. `docs/constitution/product/map/05-public-surfaces.md`
  and `map/04-data-contracts.md` gain the endpoint and its request contract.
- **A new `agent-cli` subcommand** (`agent-cli report-run`, name to be fixed in the spec) and a new
  hosted-API client module in `agent_core/`. `map/05` gains the command; `map/02-module-graph.md`
  gains the `agent_core → hosted API` edge.
- **Two new environment variables** (`AGENT_PLATFORM_API_URL`, `AGENT_PLATFORM_PAT`) — `map/`'s env
  inventory and `docs/architecture/07-deployment-view.md` note them; they are optional (unset ⇒
  spool-only).
- **The four SKILL.md files lose their "Known gap" sections** and gain a final "report the run" step.
- **`deployment_model` gains a `native` value** on `AgentRunRecord` — an additive contract change,
  no migration (`runs.deployment_model` is a free-text column).
- **The spool file is per-machine and unencrypted.** It holds run records (action, repo name, report
  text, `initiated_by`) — the same class of data ADR 0032 says flows to the backend anyway, never
  repository source (ADR 0015 holds). A developer who never configures the PAT accumulates a spool
  that is never flushed; the spec caps its size and documents clearing it.
- **Open question #9 closes** — decided by ADR 0032, built by unit P2.
- ADR 0032 §*Consequences* item 2 is fully addressed. Item 3 is addressed for the run-reporting call;
  the auth boundary's half was closed by ADR 0042.

## Amendment (2026-09-08) — the fail-open spool is narrowed by ADR 0101

[ADR 0101](0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md)
narrows this ADR's fail-open posture to **reporting**: run reporting still fails open into the local
spool with replay, but an agent **input** is admission-checked against an approved packet and fails
**closed**, with no override.

**2026-10-04 correction note:** the spool replayed a record the server refused with `422`
forever. `_flush_spool` stops at the first failure, so one rejected body (spec phase-b/93's
`build_record`, checked only on the server) blocked every later run report from that machine,
while `report-run` still exited 0. Fixed in two places, no change to the route or what it stores.
`report-run --build-record` now checks the file with the route's own model
(`agent_monitoring/build_record.py`, pydantic only) and exits 2 on a miss, before the flush. A
`422` — on the current post or on a flushed line — moves that one record to
`~/.agent-platform/spool/runs.rejected.jsonl` and is never retried; the flush continues. Every
other failure (network, timeout, 401, 5xx) still spools and retries as this ADR decided. Spec
phase-b/93 VD7 note 2026-10-04; review finding F1 in
`.audit-reports/phase-b-92-95-regression-review-2026-10-04.md`.
