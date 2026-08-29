# Spec Plan: Ticketing Intake (Jira / ADO Boards / Linear)

**Phase:** 2 — AI-Powered Specs & Code Generation
**Case:** 4 — the input half the wedge deliberately skipped
**Depends on:** [01-feature-planning-agent](../01-feature-planning-agent/spec-plan.md)
**Status:** `built` · 2026-08-24 · tasks 01–03 all done and verified; ADO Boards only, not wired to a deployed HTTP endpoint

---

## Problem

Feature Planning takes plain language or a request document. Case 4's actual workflow starts
earlier: a PM writes a ticket in the tool they already live in, and the spec appears without
anyone copying text between windows.

Two separate gaps are bundled here because they share a connector: **intake** (ticket →
planning input) and **linkage** (PR → ticket, which Code Correction's PRs also lack today).

---

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | Read a ticket by id/URL from Jira, ADO Boards, or Linear | ❌ Not built | Nothing in `agent_core/integrations/` is ticket-shaped |
| 2 | Webhook intake — ticket transitions to a trigger state, planning runs | ❌ Not built | Would be the first automatic submitter to the job queue |
| 3 | Map ticket fields (description, acceptance criteria, labels) to planning input | ❌ Not built | |
| 4 | Write the resulting spec back as a ticket comment or attachment | ❌ Not built | |
| 5 | Link the eventual PR back to the ticket | ❌ Not built | Code Correction's and Feature Build's PRs have no ticket linkage at all today |
| 6 | Credentials via the existing secret resolver | — | `agent_core/secrets.py` already exists and should be reused, not re-invented |

---

## Existing System Fit

The adapter pattern to copy is the cloud webhook trio — one handler, thin per-provider shims.
Read `GitHubWebhookHandler` before designing anything here.

| Concern | Existing module | What you reuse |
|---|---|---|
| Webhook handler precedent | `cloud_deployment/agent_serverless/adapters/azure_functions.py:30` `GitHubWebhookHandler` | `handle_request(body_bytes: bytes, signature: str) -> Dict[str, Any]` — signature validation → parse → filter → tenant lookup → pipeline |
| Per-cloud shims | `adapters/aws_lambda.py`, `gcp_functions.py` | Thin: normalize the cloud event, call the one handler. ~30 lines each. Match this thickness |
| Tenant resolution | `agent_core/tenant_registry.py` `TenantRegistry` | `_lookup_tenant` (azure_functions.py:188) is the precedent |
| Credentials | `agent_core/secrets.py` `SecretResolver` | `resolve(name, env_var=None, tenant_env=None)` — env var, then tenant-scoped store. **Reuse; do not re-invent** |
| Job submission | `agent_core/orchestrator.py:255` | `enqueue_job(action, argv, tenant_id=..., timeout_seconds=...) -> str`; `argv` is verbatim CLI args |
| Local testing without a cloud | `cloud_deployment/agent_serverless/local_runner.py` | `simulate_webhook(...)` — build the equivalent for this provider so it is testable offline |
| Run telemetry | `AgentHistoryEngine` | Every path must emit the same `AgentRunRecord` shape |

**Signature validation is not optional.** `handle_request` validates before parsing, and
returns an error without touching the body on failure. Any new receiver does the same, using
that provider's scheme (Jira/Linear/PagerDuty each differ). A webhook endpoint that parses
before verifying is the security bug this section exists to prevent.

---

## Functional Behavior (proposed)

```
ticket transitions to "Ready for Spec"
  → provider webhook → adapter → normalized Ticket
  → enqueue_job("plan", ...)          ← the queue's first real automatic submitter
  → Feature Planning produces spec + task file
  → written back as a ticket comment; PR (when built) carries the ticket key
```

---

## Contracts (proposed)

A normalized `Ticket` shape (`id`, `key`, `title`, `body`, `acceptance_criteria`, `labels`,
`url`) so planning never sees a provider-specific payload — the same shape discipline that
kept the three cloud webhook adapters from forking agent logic.

**Precedent to follow:** [Phase 1 Spec 07](../../phase-1/07-serverless-webhook-adapters/spec-plan.md)
— one handler, thin per-provider shims. **Precedent to avoid:** building all three providers
at once before one is proven against a real board.

---

## Risks & Open Questions

- Which provider first? Nothing in the repo commits to one; ADO has the most affinity with
  the existing Azure work, Jira the most market coverage.
- Ticket bodies are freeform and often thin — planning quality may be worse from a real
  ticket than from the curated request documents used so far.
- Write-back permissions turn a read-only integration into one that can spam a team's board.

---

## Implementation Plan

**One provider only.** The spec's success criteria require exactly one provider working end to
end before a second adapter exists — build the second and you have violated the spec, not
exceeded it.

| # | Step | Files touched | Done when |
|---|---|---|---|
| 0 | Resolve the open decisions with the user (**which provider** is decision #1) | — | Answers recorded in this spec |
| 1 | Define the normalized model | `agent_core/models/` (new module) | Pydantic model; no provider field leaks into it |
| 2 | Provider client — read one record by id | `agent_core/integrations/<provider>.py` (new) | Fetches and maps to the normalized model |
| 3 | Credentials via `SecretResolver` | reuse `agent_core/secrets.py` | No new credential-handling code exists |
| 4 | Receiver with signature validation | `cloud_deployment/agent_serverless/` | Invalid signature rejected before the body is parsed |
| 5 | Filter — which events are worth acting on | receiver module | Ignored events return 200 and do nothing |
| 6 | Submit via `enqueue_job()` | receiver module | Produces a `jobs` row; nothing runs synchronously |
| 7 | Local simulator | `cloud_deployment/agent_serverless/` | Testable with no cloud account and no live provider |
| 8 | Write-back (if in scope) | `agent_core/integrations/<provider>.py` | Result posted back to the source system |

**File-count check:** roughly 3 new files (model, integration, receiver) plus edits. Inside
`99-execution-enforcement.md`'s 5-file limit — but note step 6 makes this the queue's **first
automatic submitter**, which the anti-bloat rules treat as a significant commitment. Confirm it.

### The failure this plan exists to prevent

A provider-specific field reaching agent code. The normalized model is the boundary: if
`feature_planning.py` or `incident_learning.py` ever reads a raw provider payload, the
adapter pattern has failed and every future provider forks the agent logic — exactly what the
three cloud adapters avoided by sharing one handler.

---

## Data Contract — normalized `Ticket`

New Pydantic model in `agent_core/models/ticket.py`. This is the boundary that keeps provider
payloads out of `feature_planning.py`.

```python
class Ticket(BaseModel):
    id: str                          # provider-internal id
    key: str                         # human key, e.g. "PROJ-412"
    title: str
    body: str = ""
    acceptance_criteria: List[str] = Field(default_factory=list)
    labels: List[str] = Field(default_factory=list)
    url: str
    provider: Literal["jira", "ado", "linear"]   # for write-back routing only
    raw: Dict[str, Any] = Field(default_factory=dict, repr=False)
```

`provider` and `raw` exist **solely** for write-back routing and debugging. Agent code reads
neither. `acceptance_criteria` is a list because every provider models it differently
(a checklist, a custom field, a markdown section) — normalizing to a list is the adapter's job,
not the planner's.

**No database change.** Tickets are not persisted; a ticket becomes an `enqueue_job("plan",
argv)` call and the resulting spec is the artifact. If ticket↔run linkage is later needed, add
`external_ref TEXT` to `runs` rather than a `tickets` table.

---

## Verified Decisions

Closed 2026-08-24, with the user, grounded in the repo evidence cited below. None of these reopen:
a task file states what was decided, it does not re-offer the rejected branch.

| # | Decision | Answer | Evidence / rationale |
|---|---|---|---|
| D1 | Which provider first? | **ADO Boards** | Best repo-fit — this repo already has Azure integration (Azure MCP server, and the Azure Functions adapter built in [phase-1/07](../../phase-1/07-serverless-webhook-adapters/spec-plan.md)). Jira and Linear are deferred until ADO is proven end to end (Success Criteria item 4) |
| D2 | Which trigger state starts planning? | **A named status transition** (e.g. ticket moves to "Ready for Spec") | Matches this spec's own Functional Behavior example; a workflow-state signal, not an ad-hoc label or comment-parsing path |
| D3 | Is write-back in v1? | **Yes** — comment/attach the spec back to the ticket | Required to meet this spec's own Success Criteria item 2 ("the spec is visible to the PM in their own tool"); Implementation Plan step 8 and `tasks/03` already scope it |
| D4 | Is this the queue's first automatic submitter? | **Yes** | Recorded as [ADR 0024](../../../../decisions/0024-ticketing-webhook-is-first-auto-submitter-to-job-queue.md) — the answer sets a pattern [phase-4/03](../../phase-4/03-scheduled-audit-runner/spec-plan.md) and [phase-1/07](../../phase-1/07-serverless-webhook-adapters/spec-plan.md)'s own item 12 gap can cite, so it lives as an ADR rather than only in this spec |
| D5 | Quality floor for thin tickets | **Plan anyway, flag thinness** | Feature Planning already runs on plain language; no calibration data exists in this repo yet to set a numeric reject threshold, and an ask-back loop would double this spec's v1 surface (a second write-back path plus an answer-detection mechanism) |
| D6 | PR↔ticket linkage scope | **In this spec** | The normalized `Ticket.key` is available at intake time; without threading it through, this spec would ship without meeting its own Success Criteria item 3 ("the resulting PR references the ticket") |

---

## Start here

Decisions D1–D6 closed 2026-08-24 — see Verified Decisions above; D4 additionally recorded as
[ADR 0024](../../../../decisions/0024-ticketing-webhook-is-first-auto-submitter-to-job-queue.md).
`tasks/01-normalized-ticket-and-client.md`, `tasks/02-webhook-receiver-and-submit.md`, and
`tasks/03-writeback-and-linkage.md` existed from an earlier draft but were written *before* these
decisions closed and still branched on them ("Decision 1 must be answered first", "*(Only if
Decision 3...)*") — exactly the anti-pattern `99-execution-enforcement.md` and this repo's
`CLAUDE.md` warn against (a task file states what was decided, it never re-opens it as a fork).
All three were rewritten in place against the resolved text above.

**`tasks/01` (Implementation Plan steps 1–3) is done and verified** — `agent_core/models/ticket.py`
(the `Ticket` model) and `agent_core/integrations/ado_boards.py` (`get_ticket`, credentials via
`SecretResolver` only) exist, with `tests/agent_core/test_ado_boards.py` covering the round-trip
and acceptance-criteria-mapping criteria against an anonymized fixture. `uv run pytest`: 98 → 105
passed. Full evidence in
[phase-2-implementation-log.md](../../../../status/phase-2-implementation-log.md)'s dated entry,
which also explains why the `map/` files were **not** touched this session (no runtime path calls
`get_ticket` yet — nothing to record until task 02 wires it in).

**`tasks/02` (Implementation Plan steps 4–6, plus 7) is done and verified** —
`cloud_deployment/agent_serverless/adapters/ado_boards_webhook.py::AdoBoardsWebhookHandler`
(signature-first validation, D2 trigger-state filter, tenant resolution via the new
`TenantRegistry.lookup_by_ado_project`/`TenantConfig.ado_organization`/`ado_project`, D5 thinness
signal folded into the `--request` text, `enqueue_job("plan", ...)` submission) and
`local_runner.py::simulate_ado_webhook`, with `tests/cloud_deployment/test_ado_boards_webhook.py`
covering all seven Evaluation Criteria. `uv run pytest`: 105 → 111 passed. Not yet wired to a
deployed HTTP endpoint (no Azure Functions route) — task 02's own Steps stop at the local
simulator. Full evidence in
[phase-2-implementation-log.md](../../../../status/phase-2-implementation-log.md)'s dated entry.

**`tasks/03` (Implementation Plan step 8, D3 + D6) is done and verified** —
`agent_core/integrations/ado_boards.py::post_spec` (D3: writes the spec back as a work-item
comment, `AGENT_COMMENT_MARKER` prefix so agent-authored comments are greppable, thin-ticket note
prepended per D5, non-fatal by design — raises, and every caller catches); `agent-cli plan
--ticket-key/--ticket-url/--ticket-provider/--ticket-thin` calls it after writing `spec.md`/
`task.md`, and embeds a `<!-- agent-platform:ticket key=... url=... -->` marker in `task.md` so a
later `agent-cli build --task-file ...` carries the ticket through without a second manual flag;
`cmd_build` extracts that marker and passes `ticket_key`/`ticket_url` into `FeatureBuildAgent`,
which threads them into `apply_and_propose_patch()`'s branch name (sanitized, e.g.
`feature-build/ADO-412-<ts>`) and PR title/body (D6) — the same shared function
`CodeCorrectionAgent` calls, so Code Correction gets the same linkage for free once a
ticket-triggered path into it exists (none does today; not wired to a CLI flag there, per
CLAUDE.md's guidance against building for a path that doesn't exist yet).
`AdoBoardsWebhookHandler` (task 02) now also passes `--ticket-key`/`--ticket-url`/
`--ticket-provider ado`/`--ticket-thin` when it enqueues the `plan` job. Tests: 11 new across
`tests/agent_core/test_ado_boards.py` (post_spec), `tests/agent_core/test_cli_ticket_writeback.py`
(cmd_plan write-back + marker, cmd_build extraction), and
`tests/agent_core/test_code_correction_ticket_linkage.py` (branch/PR threading) — added after
asking the user per K7. `uv run pytest`: 111 → 122 passed. Full evidence in
[phase-2-implementation-log.md](../../../../status/phase-2-implementation-log.md)'s dated entry.

This spec is now fully built (tasks 01–03). Remaining gaps, both pre-existing and out of this
spec's scope: no Azure Functions HTTP entrypoint for `AdoBoardsWebhookHandler` (task 02's own
Steps stop at the local simulator — nothing to smoke-test against a real ADO board in this
environment), and only ADO Boards is implemented (Jira/Linear clients don't exist).

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Simplicity** | One provider first, proven end to end, before a second adapter exists |
| **Repo Fit** | Reuse `SecretResolver` and the webhook-adapter pattern already in the repo |

---

## Success Criteria

- [ ] A real ticket produces a spec plan without manual copy-paste
- [ ] The spec is visible to the PM in their own tool
- [ ] The resulting PR references the ticket
- [ ] Exactly one provider is implemented before a second is started

---

## Review Notes

Nothing to review yet. When this is picked up, the first review question is whether the
`Ticket` normalization actually holds — a provider-specific field leaking into
`feature_planning.py` is the failure mode this spec exists to prevent.
