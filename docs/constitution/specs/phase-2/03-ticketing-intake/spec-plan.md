# Spec Plan: Ticketing Intake (Jira / ADO Boards / Linear)

**Phase:** 2 — AI-Powered Specs & Code Generation
**Case:** 4 — the input half the wedge deliberately skipped
**Depends on:** [01-feature-planning-agent](../01-feature-planning-agent/spec-plan.md)
**Status:** ❌ Not built — forward spec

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

## Decisions Required Before Implementation

**STOP.** Per [`99-execution-enforcement.md`](../../../99-execution-enforcement.md) — *"For
ambiguous requests: respond with questions. Not code."* Ask the user; do not pick a default.

| # | Decision | Options | Why it can't be defaulted |
|---|---|---|---|
| 1 | **Which provider first?** | Jira (most market coverage); ADO Boards (most affinity with existing Azure work); Linear | The spec explicitly says *"nothing in the repo commits to one."* Every other step depends on this. **This is the blocking question** |
| 2 | **Which trigger state starts planning?** | A named status transition, a label, or an explicit command comment | A wrong guess means either planning never fires or it fires on every ticket edit |
| 3 | **Is write-back in v1?** | Read-only intake; or comment/attach the spec back | Write permissions turn a read-only integration into one that *"can spam a team's board"* — a trust decision, not a technical one |
| 4 | **Is this the queue's first automatic submitter?** | Yes, accept that commitment; or run synchronously for now | Nothing currently auto-submits to the queue. This would be first, and the same gap blocks [phase-4/03](../../phase-4/03-scheduled-audit-runner/spec-plan.md) and [phase-1/07](../../phase-1/07-serverless-webhook-adapters/spec-plan.md) |
| 5 | **Quality floor for thin tickets** | Reject below a threshold, plan anyway, or ask back on the ticket | The spec warns planning quality *"may be worse from a real ticket than from the curated request documents used so far"* — unresolved |
| 6 | **PR↔ticket linkage scope** | This spec, or a follow-up covering Code Correction and Feature Build too | Item 5 of Planned Scope spans PRs this spec does not otherwise touch |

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
