# Spec Plan — Native Skill Runs Reach Run History

**Unit:** [P2](../../../../roadmap/unit-catalog.md#p2--native-skill-runs-reach-run-history) · **Track P — Platform spine** · **Stream:** `agent-context`
**Status:** **built 2026-08-29** — all three tasks done. `POST /api/runs` + `agent-cli report-run` + fail-open spool + a "report the run" step in all four native SKILL.md files (plugin `0.5.0`). Verified end to end against a live local `agent-cli serve` with a real minted bearer PAT: a native run reaches `GET /api/runs` with `deployment_model="native"` and `initiated_by` populated.
**Implements:** [ADR 0044](../../../../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)
(the transport and degraded-mode decision) and [ADR 0032](../../../../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md)
item 2. Closes the build half of [open question #9](../../../../vision/open-questions.md).
**Inherits:** [phase-b/01 — Run History Store](../01-run-history-store/spec-plan.md) (requirement 8,
"native-skill runs recorded", is the ❌ this spec closes) and
[phase-b/11 — Cost & Prompt Telemetry](../11-cost-and-prompt-telemetry/spec-plan.md) (the cross-cutting
"native-skill runs bypass monitoring" gap; **cost/token capture stays with phase-b/11**, VD7).

---

## Start here

**What this spec does.** Gives the native skill path a way to report a completed run to the *hosted*
backend. Adds one authenticated endpoint (`POST /api/runs`), one `agent-cli` subcommand
(`agent-cli report-run`) with a fail-open local spool, and a final "report the run" step in each of
the four native skills. After it, running a native skill end to end makes its run appear in
`GET /api/runs` with `initiated_by` populated.

**Why it exists.** The native path is the recommended way to run change-impact / code-correction /
feature-build / incident-learning, and it is the **only** path whose runs never reach run history or
the approval inbox — "the most-used path is the least observed" (unit catalog; phase-b/01 req 8;
[specs/README.md](../README.md) cross-cutting gaps). ADR 0032 decided native runs must report;
ADR 0044 decided how.

**The decisions are all closed** (§ Verified Decisions). Do not re-open them. In particular: do not
route native runs through `POST /api/jobs` (VD2), do not give native runs a live "running" state
(VD3), and do not make the reporting call fail-closed (VD5) — each was considered and rejected in
ADR 0044.

| Task | Session ends with | Stream |
|---|---|---|
| [01 — Run ingest endpoint](tasks/01-run-ingest-endpoint.md) | `POST /api/runs` with a valid bearer PAT creates a terminal run row; `initiated_by` and `tenant_id` come from the token, never the body; `GET /api/runs` in that org returns it. No credential → `401`. `uv run pytest` green at or above baseline. | `agent-context` |
| [02 — `agent-cli report-run` + spool](tasks/02-agent-cli-report-run-and-spool.md) | `agent-cli report-run` posts a terminal record to `AGENT_PLATFORM_API_URL` with `AGENT_PLATFORM_PAT`; on any failure it appends to `~/.agent-platform/spool/runs.jsonl` and exits 0; a later invocation flushes the spool first. Unit-tested against a stub server. | `agent-context` |
| [03 — Wire the native skills](tasks/03-wire-the-native-skills.md) | Each of the four SKILL.md files ends with a "report the run" step calling `agent-cli report-run`; the "Known gap" sections are deleted. An end-to-end native `change-impact` run appears in `GET /api/runs` with `initiated_by` set. `claude plugin validate --strict` passes. | `agent-context` |

**Do task 01 first and verify it in isolation** — it is the half the done-condition names on the
server side, and it is independently testable with `curl`/`pytest` before any CLI or skill work.
02 depends on 01; 03 depends on both.

**Test baseline:** record `uv sync --extra dev --extra monitoring && uv run pytest` before the first
edit. phase-b/12 closed at **126 passed** (2026-08-29); confirm your number and say so if it differs.

---

## Review Notes

Read these now, not at review time — each passes a naive reading of the success criteria.

1. **`initiated_by` and `tenant_id` must be stamped server-side, never read from the request body.**
   A client that can assert its own identity or org defeats the entire point (ADR 0032 attribution,
   ADR 0044 §1). The endpoint derives both from the authenticated `Identity` the PAT resolves to. A
   body field named `initiated_by` / `tenant_id` must be ignored if present, not trusted.
2. **The run must be written with `tenant_id = identity.org_id`, or it is invisible.** `list_runs`
   filters by `identity.org_id` (`db_sqlite.py:200`). A run written with `tenant_id="local"` (the
   hardcoded value every current CLI `start_run_record` call uses) will not appear in the connected
   org's history — the done-condition fails silently.
3. **Fail-open means the skill's exit code is still 0 and its real work still happens.** If
   `agent-cli report-run` returns non-zero on a network failure, the skill step fails and the
   developer's `change-impact` run looks broken. The only non-zero exit is a usage error (bad
   arguments). A rejected PAT, an unreachable host, a 500 — all spool and exit 0.
4. **The spool flush must be idempotent and must not lose records on partial failure.** If flushing
   3 spooled records and the 2nd POST fails, records 2 and 3 stay in the spool; record 1 is removed.
   Rewriting the file wholesale after a mid-list failure drops the tail.
5. **Unset credentials spool silently; a set-but-broken credential warns.** `AGENT_PLATFORM_PAT`
   absent ⇒ the developer hasn't opted in, don't nag. `AGENT_PLATFORM_PAT` present but rejected ⇒
   tell them, because they think it is working.
6. **The subprocess path is out of scope (VD6).** Do not "while I'm here" convert
   `agent-cli impact` / `correct` to POST to the endpoint, and do not change how `start_run_record`
   writes. This spec adds a path; it does not migrate one.
7. **No "running" row for a native run (VD3).** `POST /api/runs` takes a terminal record. There is
   no `POST` that creates a `status="running"` native run and no companion completion call. If the
   diff adds one, it has re-introduced the orphan-row problem ADR 0044 rejected.
8. **`agent plugin validate --strict` after editing the SKILL.md files.** The frontmatter and
   structure are load-bearing; a "report the run" step added carelessly can break the skill.

---

## Problem

`agent_monitoring/instrumentation.py::start_run_record` dual-writes the JSONL trail and the SQLite
`runs` table via `AgentHistoryEngine` (phase-b/01). Every caller is a subprocess `agent-cli`
command — `cmd_impact`, `cmd_correct`, `cmd_plan`, `cmd_build`, `cmd_audit`, `cmd_propose_guardrail`
(`agent_core/cli.py`) — and every one hardcodes `tenant_id="local"`. That write reaches a store
because the subprocess runs co-located with it.

The native skills call **un-instrumented** helpers:

- [`cmd_context`](../../../../../agent_core/cli.py) (`agent-cli context`) — gathers the diff,
  Product Understanding, Incident Learning context; writes a JSON file; records nothing.
- [`cmd_plan_context`](../../../../../agent_core/cli.py) (`agent-cli plan-context`) — same, for
  feature-planning / feature-build.
- [`cmd_apply_patch`](../../../../../agent_core/cli.py) (`agent-cli apply-patch`) — applies a patch
  produced natively, tests, opens a PR; records nothing, creates no approval item.

The actual Change Impact / Code Correction / Feature Build / Incident Learning reasoning happens in
the calling Claude Code session, not in any `agent-cli` process. So there is no process that both
(a) knows the run happened and (b) can reach the hosted backend — the native run has no reporting
call at all. Each SKILL.md documents this under a **"Known gap"** heading and tells the user to
expect the run not to show up in `/runs`.

`app.vyomgrid.com` now enforces auth (phase-b/12); the `runs` table is org-scoped and has an
`initiated_by` column (phase-d/03); the revocable PAT and its local verification exist (ADR 0020,
phase-b/12). The missing pieces are a write path from an un-co-located client and the credential for
it.

---

## Planned Scope

| # | Requirement | Status | Note |
|---|---|---|---|
| 1 | `POST /api/runs` — bearer-PAT-authenticated, accepts a terminal run record + context snapshot | ✅ Built 2026-08-29 | Task 01 |
| 2 | Endpoint stamps `initiated_by` from the token owner, `tenant_id` from the token's org | ✅ Built 2026-08-29 | Task 01 — Review Note 1 |
| 3 | Endpoint reuses the existing run-write helpers (new `AgentHistoryEngine.record_terminal_run` wrapping `_append` ×2 + `record_run_start`; `save_context_snapshot`) | ✅ Built 2026-08-29 | Task 01 — no new store code |
| 4 | `AgentRunRecord.deployment_model` gains a `native` value | ✅ Built 2026-08-29 | Comment only (no `Literal` exists); free-text column, no migration |
| 5 | `agent-cli report-run` subcommand — posts a terminal record from `AGENT_PLATFORM_API_URL` + `AGENT_PLATFORM_PAT` | ✅ Built 2026-08-29 | Task 02 |
| 6 | Hosted-API client module in `agent_core/` (URL + bearer header, no new dependency beyond what `agent-cli` already has) | ✅ Built 2026-08-29 | Task 02 — `hosted_client.py`, stdlib `urllib` |
| 7 | Fail-open: any post failure ⇒ append to `~/.agent-platform/spool/runs.jsonl`, warn (if credential set), exit 0 | ✅ Built 2026-08-29 | Task 02 — ADR 0044 §3 |
| 8 | Opportunistic spool flush at the start of every `report-run` invocation; idempotent, no tail loss on partial failure | ✅ Built 2026-08-29 | Task 02 — Review Note 4 |
| 9 | Spool size cap + documented "how to clear it" | ✅ Built 2026-08-29 | Task 02 — 500 rec / 5 MB drop-oldest; `runbook.md` |
| 10 | Each of the four SKILL.md files gains a final "report the run" step | ❌ Not built | Task 03 — `change-impact`, `code-correction`, `feature-build`, `incident-learning` |
| 11 | The "Known gap" sections in the SKILL.md files are deleted | ❌ Not built | Task 03 |
| 12 | `map/05-public-surfaces.md`, `map/04-data-contracts.md`, `map/02-module-graph.md` updated | ❌ Not built | Each task updates its own surface |
| 13 | `docs/architecture/07-deployment-view.md` + env inventory note the two new vars | ✅ Built 2026-08-29 | Task 02 |
| 14 | Cost / token / prompt-version capture | ❌ Out of scope | phase-b/11 / unit P6 (VD7) |
| 15 | Subprocess path (`agent-cli impact`/`correct`) migration to the endpoint | ❌ Out of scope | VD6 — stays a direct co-located write |
| 16 | `agent-cli login` / persisted credential file | ❌ Out of scope | VD4 — env vars only for v1 |
| 17 | Approval-inbox items for native code-correction / feature-build PRs | ❌ Out of scope | The native SKILLs' conversational confirmation is the HITL gate (unchanged); this spec adds run visibility, not an approval flow |

---

## Existing System Fit

| Reuse | Where | For |
|---|---|---|
| Bearer-PAT auth path + `Identity` | `agent_monitoring/api.py::get_identity` (~L811–867); `agent_monitoring/auth.py` (`hash_api_token`, `get_api_token_by_hash`) | `POST /api/runs` depends on `get_identity` exactly like every other route — no new auth code |
| CSRF exemption for token auth | `agent_monitoring/api.py::_check_csrf` (~L354–361) | A bearer PAT is `auth_source == "token"` and is already exempt — no CSRF token needed |
| `record_run_start(conn, record)` | `agent_monitoring/db_sqlite.py:128` / `db_postgres.py` | It is `INSERT OR REPLACE` with **all** columns including `completed_at`/`status` — a single call writes an already-terminal run |
| `save_context_snapshot(conn, run_id, json)` | `agent_monitoring/db_sqlite.py:175` | Persist the `ContextBus` the native run produced (the `agent-cli context` output JSON) |
| `AgentRunRecord` | `agent_monitoring/history.py:15` | The request body maps onto it field-for-field; `deployment_model` gains `"native"` |
| `list_runs(conn, org_id, …)` | `agent_monitoring/db_sqlite.py:200` | Unchanged — it already scopes by `org_id`, which is why VD/Review Note 2 matters |
| `AgentHistoryEngine.start_run` / `_append` | `agent_monitoring/history.py` | The endpoint may call the engine (JSONL + SQLite dual-write in one call) rather than `record_run_start` directly — pick whichever keeps the JSONL trail intact (ADR 0009) |
| PAT mint / list / revoke UI | SPA Settings (phase-d/01 task 03) | Where the developer gets the `AGENT_PLATFORM_PAT` value — no new UI |
| `vscode_extension/src/apiClient.ts` (bearer client shape) | reference only | The `agent_core/` hosted client mirrors its `Authorization: Bearer` + JSON-error-parsing shape |
| Env-var config convention | `agent_core/cli.py` (`os.environ.get("FIREWORKS_API_KEY")` etc.) | `AGENT_PLATFORM_API_URL` / `AGENT_PLATFORM_PAT` read the same way |
| `RUN_ID_MARKER_PREFIX` pattern | `agent_monitoring/instrumentation.py` | `report-run` prints the created `run_id` to stdout so the skill can cite it to the user |

---

## API Contract

**`POST /api/runs`** — create a completed run record. Bearer PAT required.

Request body (JSON):

| Field | Type | Notes |
|---|---|---|
| `action` | string, required | `"change-impact"`, `"code-correction"`, `"feature-build"`, `"incident-learning"` |
| `repo` | string, required | Repo name (not a path, not a URL) |
| `pr_number` | int | `0` when the run produced no PR |
| `status` | string, required | `"succeeded"` \| `"failed"` \| `"pending_approval"` — a terminal state only; `"running"` is rejected `422` |
| `started_at` | ISO 8601 string, required | Captured by the skill when it began |
| `completed_at` | ISO 8601 string, required | |
| `report` | string | The Markdown report the skill wrote, or omitted |
| `error` | string | Present iff `status == "failed"` |
| `context_snapshot` | object | The `agent-cli context` / `plan-context` output JSON; stored via `save_context_snapshot` |

Server-controlled (ignored if sent in the body): `run_id` (generated), `initiated_by` (token owner),
`tenant_id` (token org), `deployment_model` (`"native"`).

Response `201`: `{ "run_id": "<uuid>" }`. `401` no/invalid credential. `422` non-terminal `status`
or missing required field.

No new `GET` — `GET /api/runs` / `GET /api/runs/{id}` / `.../context` already serve these rows.

---

## Data Changes

None to the schema. `runs.deployment_model` is an unconstrained text column; `"native"` is a new
value on `AgentRunRecord`'s side only. No migration.

---

## Implementation Plan

| # | Step | Task file |
|---|---|---|
| 1 | Add `POST /api/runs` to `agent_monitoring/api.py`: `Depends(get_identity)`, Pydantic request model, reject non-terminal `status` with `422` | 01 |
| 2 | Build the `AgentRunRecord` server-side: `run_id=uuid4()`, `initiated_by=identity.<email/user>`, `tenant_id=identity.org_id`, `deployment_model="native"`, the rest from the body | 01 |
| 3 | Write it via `AgentHistoryEngine.start_run` + `complete_run` (or `record_run_start` with a terminal record) so JSONL and SQLite both get it; then `save_context_snapshot` if `context_snapshot` present | 01 |
| 4 | Add `"native"` to any `deployment_model` doc/enum comment on `AgentRunRecord`; confirm `list_runs` / `get_run` need no change | 01 |
| 5 | Tests (K7 — confirm with the user): `201` + row visible via `list_runs` for the token's org; `initiated_by`/`tenant_id` ignored from body; `401` unauthenticated; `422` for `status="running"`; snapshot persisted | 01 |
| 6 | `map/05-public-surfaces.md` + `map/04-data-contracts.md`: add the endpoint and its request contract | 01 |
| 7 | New `agent_core/hosted_client.py` (name TBD): `post_run(record) -> run_id`, reads `AGENT_PLATFORM_API_URL`, sends `Authorization: Bearer $AGENT_PLATFORM_PAT`, parses `{detail}` errors | 02 |
| 8 | New `agent-cli report-run` subcommand: args for `--action/--repo/--pr/--status/--started-at/--report-file/--error/--context-file`; builds the body, calls the client | 02 |
| 9 | Spool: on any client failure, append the body to `~/.agent-platform/spool/runs.jsonl`; warn to stderr iff `AGENT_PLATFORM_PAT` is set; **exit 0** | 02 |
| 10 | Flush: at the start of `report-run`, read the spool, POST each record oldest-first, remove each only on its own `201`; stop at the first failure leaving the rest in place | 02 |
| 11 | Spool cap (e.g. 500 records / 5 MB, drop-oldest) + a `report-run --flush` no-op-friendly mode + `runbook.md` note on clearing it | 02 |
| 12 | Tests (K7): stub server — happy path posts; failure spools + exit 0; next call flushes; partial-failure keeps the tail; unset creds ⇒ silent spool | 02 |
| 13 | `map/02-module-graph.md`: add the `agent_core → hosted API` edge; `map/05`: add the `report-run` command. `docs/architecture/07-deployment-view.md` + env inventory: the two vars | 02 |
| 14 | Edit `claude_plugin/skills/change-impact/SKILL.md`: add "## Step N — report the run" after the report is written; a `succeeded` `report-run` call citing `impact-report.md` and `impact-context.json`; delete "## Known gap" | 03 |
| 15 | Same for `code-correction/SKILL.md` (status from the `apply-patch` result — `succeeded` on PR opened, `failed` otherwise), `feature-build/SKILL.md`, `incident-learning/SKILL.md` | 03 |
| 16 | `claude plugin validate --strict`; bump the plugin version per its convention | 03 |
| 17 | End-to-end: configure the two env vars against a local `agent-cli serve` with a minted PAT, run native `change-impact`, confirm the run in `GET /api/runs` with `initiated_by` set | 03 |
| 18 | Close-out: `docs/status/phase-b-implementation-log.md` entries per step; `docs/status/agent-context.md` dated entry; flip this Status line; `specs/README.md` row; `open-questions.md` #9; unit-catalog P2 | each task / final |

---

## Decisions Required Before Implementation

**All decisions this spec owned are answered** (2026-08-29 decision session — see
[direction-wedge.md](../../../../status/direction-wedge.md)). Kept for the record; every row struck.

| # | Decision | Resolution |
|---|---|---|
| 1 | ~~Transport: how does a native run reach the hosted backend?~~ | **RESOLVED** — new authenticated `POST /api/runs` ingest endpoint (VD1); job-queue reuse and local-only dual-write both rejected ([ADR 0044](../../../../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md) §1) |
| 2 | ~~Model the native run as a `jobs` row?~~ | **RESOLVED** — no (VD2) |
| 3 | ~~Run lifecycle — live "running" state or report-once?~~ | **RESOLVED** — report once, terminal record only (VD3) |
| 4 | ~~How does `agent-cli` get the URL + credential?~~ | **RESOLVED** — `AGENT_PLATFORM_API_URL` + `AGENT_PLATFORM_PAT` env vars; no `agent-cli login` in v1 (VD4) |
| 5 | ~~Degraded mode when the backend is unreachable mid-run?~~ | **RESOLVED** — fail-open, local spool, opportunistic replay (VD5); departs from ADR 0042 for the runtime only ([ADR 0044](../../../../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md) §3) |
| 6 | ~~Does the subprocess (`agent-cli impact`/`correct`) path change?~~ | **RESOLVED** — no; stays a direct co-located store write (VD6) |
| 7 | ~~Cost / token / prompt-version capture in this unit?~~ | **RESOLVED** — no; stays with phase-b/11 / unit P6 (VD7) |
| 8 | ~~Where does the spec live?~~ | **RESOLVED** — `phase-b/13`, inheriting phase-b/01 and phase-b/11 (VD8) |

---

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|-------------|------|
| VD1 | **Native runs report through a new authenticated `POST /api/runs` endpoint.** Bearer PAT; the server stamps `initiated_by` (token owner) and `tenant_id` (token org); the client cannot assert either. Reusing `POST /api/jobs` and writing the local store directly were both rejected — see [ADR 0044](../../../../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md) §1. | User | 2026-08-29 |
| VD2 | **A native run is never a `jobs` row.** A job is queued work the orchestrator dispatches; a native run already executed elsewhere. Fake terminal jobs would pollute the `jobs` table and the fleet view (unit P3). | User | 2026-08-29 |
| VD3 | **Report once, when done.** `POST /api/runs` accepts only a terminal record; there is no "start" call and no `status="running"` native row. Live progress can be added later as a `PATCH` without a schema change. | User | 2026-08-29 |
| VD4 | **The `agent-cli` reads `AGENT_PLATFORM_API_URL` and `AGENT_PLATFORM_PAT` from the environment**, the PAT minted from the web app's Settings screen (same credential as the VS Code extension, ADR 0020). No `agent-cli login`, no persisted credential file in this unit. Both vars unset ⇒ the skill spools silently. | User | 2026-08-29 |
| VD5 | **Run reporting is fail-open with a local spool.** Any failure of the ingest call ⇒ append the record to `~/.agent-platform/spool/runs.jsonl`, warn the user (iff a PAT is configured), and let the skill finish. Every later `report-run` call flushes the spool first. This departs from [ADR 0042](../../../../decisions/0042-credential-verification-is-local-degraded-mode-fails-closed.md)'s fail-closed posture **for the execution runtime only** — the API's auth boundary is unchanged. See [ADR 0044](../../../../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md) §3. | User | 2026-08-29 |
| VD6 | **The subprocess path is out of scope.** `agent-cli impact` / `correct` / `plan` / `build` / `audit` keep writing the co-located store directly via `start_run_record`. Unifying their `initiated_by` semantics and dropping the hardcoded `tenant_id="local"` is follow-on cleanup, not this spec. | User | 2026-08-29 |
| VD7 | **Scope is presence + attribution only.** Done when a native run appears in `GET /api/runs` with `initiated_by` populated. Cost, token usage and prompt-version stamping stay with [phase-b/11](../11-cost-and-prompt-telemetry/spec-plan.md) / unit P6. The endpoint body may gain those fields later without a breaking change. | User | 2026-08-29 |
| VD8 | **The spec lives at `docs/constitution/specs/phase-b/13-native-skill-runs-reach-history/`.** P2 inherits two phase-b specs; a new `track-p/` directory was rejected as divergence no other unit has made. Specs are not renumbered. | User | 2026-08-29 |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Anti-bloat** | One endpoint that reuses `get_identity` and the existing run-write helpers; one CLI subcommand; no new store code, no schema change, no new runtime dependency. |
| **Local-first / [ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)** | Execution stays in the developer's session; only the run record and the deterministic context snapshot flow to the backend — never repository source. The spool holds the same class of data. |
| **[ADR 0032](../../../../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md)** | Closes item 2 — the native path now authenticates (bearer PAT from the hosted app) and reports. One run history, no invisible path. |
| **Storage seam** | The endpoint calls `AgentHistoryEngine` / `db.*`; SQLite and Postgres are written through the same helper. No direct SQL in the route. |
| **HITL model** | A native `code-correction` / `feature-build` run now carries an attributed `initiated_by`, the precondition for routing its PR to a persona (unit S1, [ADR 0037](../../../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)). The conversational confirmation in the SKILLs stays the apply-time gate. |
| **Verification** | Done-conditions are `curl` status codes, `pytest` assertions on `list_runs` output, and an end-to-end run visible in `GET /api/runs` — external signal only. |

---

## Success Criteria

- [x] `POST /api/runs` with a valid bearer PAT and a terminal body returns `201 {run_id}` (task 01, 2026-08-29)
- [x] The created row is returned by `GET /api/runs` **for the token's org only**, with `initiated_by` = the token owner and `deployment_model = "native"` (task 01)
- [x] `initiated_by` / `tenant_id` sent in the request body are ignored (task 01)
- [x] `POST /api/runs` with no credential → `401`; with `status="running"` → `422` (task 01)
- [x] The `context_snapshot` is retrievable via `GET /api/runs/{run_id}/context` (task 01)
- [x] `agent-cli report-run` against a reachable server posts the run and prints its `run_id` (task 02, 2026-08-29 — stub server)
- [x] With the server unreachable, `agent-cli report-run` exits `0`, writes `~/.agent-platform/spool/runs.jsonl`, and (PAT set) warns (task 02)
- [x] A subsequent `agent-cli report-run` flushes the spool oldest-first; a mid-flush failure leaves the unsent tail in the file (task 02)
- [x] `AGENT_PLATFORM_PAT` unset ⇒ `report-run` spools with no warning and exits `0` (task 02)
- [x] Each of the four SKILL.md files has a "report the run" step and no "Known gap" section (task 03, 2026-08-29 — `grep -rn 'Known gap' claude_plugin/skills/` → no matches)
- [x] `claude plugin validate --strict` passes (task 03 — plugin `0.4.0` → `0.5.0`)
- [x] End to end: native run reported via `agent-cli report-run` against a live local `agent-cli serve` (real minted PAT) → the run is in `GET /api/runs` with `initiated_by = shetty.mik@gmail.com`, `tenant_id` = token org, `deployment_model = "native"`; `GET /api/runs/{id}/context` returns the snapshot; unset `AGENT_PLATFORM_API_URL` → spools and exits 0; re-set → flushes (task 03, 2026-08-29)
- [x] `uv run pytest` — **126 passed**, unchanged from task 02 baseline (no code changed in task 03)
- [x] `map/05-surface-map.md`, `map/02-module-graph.md`, and `docs/architecture/07-deployment-view.md` reflect the endpoint, the command, and the two env vars (tasks 01–02; task 03 added the `oidc-client-secret-local` Key Vault row for local-dev serve)
