# 8. Crosscutting Concepts

*arc42 section 8. Concepts that cut across several building blocks — the seams, not the agents.*

## Model access — `LLMClient` protocol

Every `BaseAgent` subclass depends on the `LLMClient` protocol (`agent_core/models/client.py`), not a
concrete class. `ClaudeAgentSDKClient` (spawns the `claude` CLI subprocess) and `UnifiedLLMClient`
(Fireworks/OpenAI/Anthropic direct HTTP) both implement it. Provider choice is a config value
(`AGENT_LLM_PROVIDER` or `llm.provider` in `config/local.json`), never an agent code change. Fireworks
is a first-class supported alternate provider, not just a fallback. On Fireworks, `UnifiedLLMClient` streams the reply and fails a call
after an idle gap set by effort, under the unchanged total cap, writing one `llm_call` log line per
attempt ([ADR 0260](../decisions/0260-fireworks-calls-stream-wait-by-idle-time-with-a-total-cap-and-log-one-line-per-call.md)); the protocol is unchanged.

`call(system_prompt, user_content) -> str` is unchanged by phase-b/11 (unit P6, [ADR 0046](../decisions/0046-cost-and-prompt-version-telemetry-what-v1-captures-and-its-deliberate-gaps.md));
usage crosses the seam by a side-channel `last_usage: Optional[LLMUsage]` attribute the client sets
after each call (`{cost_usd, input_tokens, output_tokens}` — `cost_usd` is `None` on `UnifiedLLMClient`,
which has no rate table). Agents accumulate it onto the `ContextBus` (`accumulate_llm_usage`).
As of task 02 both clients populate `last_usage` after each successful `call()` — `ClaudeAgentSDKClient`
from the non-error `ResultMessage` (`total_cost_usd` + `usage`), `UnifiedLLMClient` from each provider's
`usage` block (tokens only). A response with no usage data leaves the fields `None`; a telemetry gap
never fails a run. The four LLM-calling primary agents (Change Impact, Code Correction, Feature Planning,
Feature Build) also stamp `context.prompt_hash = effective_prompt_hash(system_prompt, user_content)`
(`agent_core/agents/base.py`, `"sha256:" + 16 hex`) on the fully-composed effective prompt — after any
repo override and detection-mode block — immediately before the call. Product Understanding is
deterministic (no LLM call) and does not participate; a PR-review run inherits Change Impact's hash.

**The hosted platform makes exactly one model call** (unit R15, [ADR 0083](../decisions/0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md)):
the connector remediation pass, on a failed cloud-connector validate. Its implementation lives in
`agent_core/connector_remediation.py` behind this same `LLMClient` protocol — `agent_monitoring/api/`
calls `guide(...)` the way it calls `cloud_credentials.validate_*` and holds no prompt text, provider
knowledge or model import. The pass is input-gated to a closed six-field set (ADR 0083 §2), holds no
database handle or cloud credential, and **fails open**: an unreachable/timed-out/off-contract model
degrades to the deterministic failure classification (unit R13) plus a curated knowledge base, never
a blocked connect. It is the first model call outside a `runs` record, so its prompt-version and cost
telemetry land in a standalone `model_pass_telemetry` table (migration `0036`), written by
`agent_monitoring/` from the `PassTelemetry` the pass returns — [ADR 0015](../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)
is not relaxed (a model call with a redacted error string is not executing the customer's code).

## Constitution store

`constitution/` — lightweight markdown files (`product/product-rules.md`, synced docs under
`constitution/docs/*.md` from Confluence/Notion) that Change Impact Analysis and Code Correction read
as ground truth for business rules. No full CMS; a human edits these files by hand today. Two
constitution *layers* exist conceptually (tenant content vs. platform-owned structure/rules
schema) — see [vision/components/constitution-management.md](../vision/components/constitution-management.md) for
the long-term design; only the tenant layer is built.

## Secrets management

`agent_core/secrets.py::SecretResolver` — every existing `os.environ.get(...)` call site keeps
working; a managed secret store (AWS/GCP/Azure/Vault) is one more fallback tried only when the env var
is absent. Lazy-imported per backend so missing an SDK never crashes, only logs a warning.

## Sandboxed execution

`agent_core/sandbox.py::run_test_command()` — every test command Code Correction or Feature Build runs
before opening a PR goes through this, not a raw subprocess call. Docker mode is opt-in and is the real
isolation boundary; the default subprocess fallback strips credentials from the environment and applies
a timeout/rlimits, but has no real network isolation.

## Approval / HITL model

Every consequential agent action (apply a patch, open a PR for merge, — and, once built, approve a
spec or scope) creates an `ApprovalItem` row (`agent_monitoring/db.py`) rather than acting
unconditionally. This is the single mechanism behind every persona's decision point in
[../product/hitl-decision-model.md](../product/hitl-decision-model.md) — new decision types (e.g. a
future spec-approval gate) are new `ApprovalItem.type` values against the same table and dashboard
screen, not a new subsystem. The `section_ratification` gate (unit D1, [ADR 0047](../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md))
is the current example — it ratifies one `baseline_sections` row, so its subject is a `Section` rather
than a run (`run_id` NULL, subject in `patch_data`), but the open/approve/reject flow is the same
`approvals` machinery. The Track C `cloud_change` gate (unit R7, [ADR 0061](../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md)
/ [ADR 0063](../decisions/0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md))
is another: it carries an Infrastructure/DevOps `ChangeProposal` in `patch_data`, is assigned to an
**org-scoped** SRE/Ops persona slot (`org_personas`, not a per-dossier claim), and — unlike every
other gate — approving it **executes nothing**: it records that a human-run plan is sanctioned
([ADR 0057](../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)).
The `level_1_decision` gate (unit D8, [ADR 0094](../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §2)
is the same shape again — subject a dossier (`run_id` NULL), a roster-join dispatch in `patch_data`,
assigned to the per-dossier `architect` slot — and it sits on the **front** of the feature-dossier
flow as the first of that design's two mandatory human touchpoints. Approving it writes the
`predicted` `dossier_touches` and cuts the per-repo hand-off documents; it is never auto-approved.
Two more D8 gates close the loop the level-1 gate opens (unit D8, ADR 0094 §4/§6): `seam_change`
(assigned to the seam's `owner_persona`) carries a human-ticked "does this break existing callers?"
— never computed, since the platform holds no seam schema — and, ticked, notifies every consuming
connection before it resolves. `drift_check` is **no longer opened**
([ADR 0250](../decisions/0250-the-close-asks-no-drift-question-what-the-work-did-not-meet-goes-into-the-digest-and-the-two-human-stops-are-level-1-and-go-no-go.md)
supersedes ADR 0094 §6/§7): a closed dossier's `actual ≠ predicted` difference is written into the
session digest's *Not met at close* part and reads "not classified" on the benchmark. Old rows stay
readable, and their approve/reject still records `fine`/`something wrong`. The two mandatory
touchpoints are the level-1 decision and the closing go/no-go.

**Recommendations are the deliberate exception** (unit S4, [ADR 0062](../decisions/0062-recommendations-are-their-own-record-type-never-an-approval-row.md)):
advice any org member attaches to a *pending* decision. It is *not* an `approvals.type` — it lives in
its own `recommendations` table precisely so that no gate-resolution path can see it, and attaching one
can never move a decision off `pending`. This is [ADR 0037](../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)'s
"anyone may recommend; one person decides" made structural.

## Notifications

`agent_core/integrations/slack.py` + `agent_core/integrations/email.py` +
`agent_monitoring/notifications.py::notify_approval_created()` — best-effort push nudge alongside the
pull-based dashboard, never blocking a run. Slack stays an unrouted single-webhook broadcast
([phase-d/08](../constitution/specs/phase-d/08-notification-and-async-approval/spec-plan.md) D2);
email is routed per recipient — every org member (D5), immediate by default for approvals, digest for
everything else (D4, a per-event-type/channel preference that can also be set to `"off"`) — via the
`notification_preferences`/`notification_deliveries` tables (migration `0009_notification_preferences`)
and stdlib SMTP (`SMTP_HOST`/`SMTP_PORT`/`SMTP_FROM`, no new dependency). Recipient resolution and email
delivery only run when a caller supplies `conn`/`org_id` — the local no-login CLI path never does
(ADR 0016), so it still only gets the Slack broadcast, exactly as before. A digest-frequency recipient's
send is recorded as `notification_deliveries.status="queued"` rather than sent immediately;
`agent_core/orchestrator.py::DigestScheduler` — a second daemon thread in `agent-cli serve`'s process,
structurally identical to `JobWorkerPool` below, wired into the same FastAPI lifespan
(`AGENT_DIGEST_INTERVAL_SECONDS`, default 3600) — wakes on that interval and sends one bundled email per
user for everything queued via `notifications.py::run_digest_pass()`, per
[ADR 0023](../decisions/0023-digest-scheduler-is-a-thread-in-the-existing-process.md). Rejecting a
PR-backed approval posts a PR comment (not a close) marking it a blocker with the rejection
reason, through the same `_github_pr_write` helper (GitHub App API) the approval's merge uses, per
[ADR 0013](../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md) — no PR is closed, and no
approve/reject action link appears in the comment (D6). A user sets per-event-type/channel frequency via
`GET`/`PUT /api/me/notification-preferences`, surfaced as a `Notifications` section on the Settings
screen. Notification-driven approve/reject actions, Slack interactivity, Teams, and SLA tracking are not
built — phase-d/08 v1 is notify-and-link only (D1).

## Run history and audit trail

Every run dual-writes to an append-only JSONL log (`agent_monitoring/history.py`) and SQLite/Postgres
(`agent_monitoring/db.py`). A SQLite/Postgres write failure is logged and swallowed — it never breaks
the JSONL write, which remains the source-of-truth fallback.

Subprocess `agent-cli` runs write this store directly because they run co-located with it. A
**native-skill** run executes in the developer's Claude Code session with no co-located process, so
it reports its completed record over `POST /api/runs` (bearer PAT; `AgentHistoryEngine.record_terminal_run`
writes both events) — phase-b/13, [ADR 0044](../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md).

## Deterministic vs. LLM-generated content

Blast-radius/severity scores are computed deterministically from the codebase graph
(`agent_core/context/codebase_map.py`), attached as a fixed Markdown section *after* the LLM
narrative, and split back off before eval-harness comparison — so eval drift detection only catches
LLM/prompt drift, never this reproducible-by-construction data. Any future "score" a persona sees on
the dashboard should follow this same split rather than being folded into free-form LLM prose.

## Job orchestration and repo locking

`agent_core/orchestrator.py` — added because two concrete problems appeared, not as speculative
infrastructure:

- **`RepoLock`** — `agent_monitoring/api/`'s approval-resume path runs `apply_and_propose_patch()`
  inside an HTTP request handler, and a concurrent `agent-cli build`/`apply-patch` can run the same
  function against the same checkout. Both do `git checkout -b` on one shared working tree. The lock
  is on the shared function, so every caller inherits it. `_write_guardrail_rule` (phase-3/05 task
  02) is a second `RepoLock` caller for the same reason — its branch/append/commit/push/PR sequence
  against `product-rules.md` can race the same CLI-vs-approval-resume interleaving.
- **`JobWorkerPool`** — a background dispatcher inside `agent-cli serve` (the only long-running
  process this system has) that runs queued `agent-cli` invocations as subprocesses under a global
  concurrency limit, a per-tenant cap (so one noisy tenant can't starve others), and a hard
  wall-clock timeout that kills the subprocess on expiry. It keeps a job's output in memory, but
  re-logs each `llm_call` line through its own logger ([ADR 0260](../decisions/0260-fireworks-calls-stream-wait-by-idle-time-with-a-total-cap-and-log-one-line-per-call.md) §7). Start/pause/resume/cancel are exposed as
  `/api/jobs/*` endpoints. On start it marks jobs a previous process left running as `failed`
  (never requeued — a half-run job may already have pushed a branch), and in the same pass fails any
  repo connection's onboarding checklist still at `running` — or still at `queued` for a job that
  has left the queue (unit U2, 2026-09-15); this assumes one pool per DB. A job that fails before its
  subprocess writes any checklist state also rewrites that connection's still-`queued` checklist to
  `failed` with the job's redacted error, so a job that exists is never shown as "not started".
- **`retry_with_backoff()`** — the default LLM engine had no retry at all; one transient subprocess
  or network hiccup failed a whole run.

Jobs live in a `jobs` table in the **existing** store, behind the same backend router as
`runs`/`approvals` — no Redis, Celery, or cron dependency was added.

`agent_core/scheduler.py::SchedulerLoop` (Phase 4 spec 03, task 02) is a third daemon thread in the
same `agent-cli serve` process, structurally identical to `JobWorkerPool` and `DigestScheduler`, wired
into the same FastAPI lifespan (`AGENT_SCHEDULER_POLL_INTERVAL_SECONDS`, default 60) and started
alongside `JobWorkerPool` from `agent-cli worker` (unless `--no-scheduler`). It is the shared
cron/timer trigger Case 6 (Compliance & Architecture Audit) and Case 7 (Infra & Messaging Digest) both
depend on: a `schedules` table row is a `(cron, action, argv, overlap_policy)` tuple, and each tick's
`run_scheduler_pass(conn, now)` computes the next cron slot via `croniter` from `last_fired_at` (or
`created_at`) and, if due, submits through `orchestrator.enqueue_job()` — never executing a scheduled
action directly, so the queue's existing concurrency/per-tenant caps apply to scheduled work exactly
as they do to manually-submitted jobs. A schedule missed while the process was down resumes at its
next future slot rather than being backfilled.

## Docs↔Code Bridge index

`agent_core/context/docs_bridge.py` — parses `constitution/docs/*.md` into sections, resolves the
file paths each section mentions (frontmatter or inline references, validated against
`codebase-map.json`), and indexes them so `docs_relevant_to_files()` can return the specific
paragraphs describing the files in a diff. Built via `agent-cli index-docs`. Without the index,
Product Understanding lists synced docs unfiltered — correct but noisy.
