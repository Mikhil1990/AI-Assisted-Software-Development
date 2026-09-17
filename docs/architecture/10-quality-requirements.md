# 10. Quality Requirements

*arc42 section 10. Expands the quality goals in [01-introduction-and-goals.md](01-introduction-and-goals.md)
into (a) measurable scenarios and (b) the mechanisms that implement them.*

> **⚠️ Targets marked `TODO(target)` are not yet set.** They are written as scenarios with a named
> measure so the number has somewhere to go — an unset target is visible here rather than absent.
> Every one of them is a decision for the product owner, not something to infer from the code.

## Quality tree

```
Quality
├── Safety / human control        ← priority 1: nothing merges without a named human
├── Traceability                  ← priority 2: dashboard and PR never disagree
├── Correctness of judgement      ← priority 3: scores are reproducible and honest about blind spots
├── Extensibility                 ← priority 5: swap provider/storage/cloud without touching agents
└── Cost & performance            ← lowest priority today; unmeasured
```

---

## Quality scenarios

Each row is arc42-shaped: a **source** produces a **stimulus**, the system gives a **response**, and
the response is judged by a **measure**.

### Safety / human control

| ID | Scenario | Response measure | Target | Status |
|---|---|---|---|---|
| Q1 | An agent produces a patch for a repo with a configured pre-apply gate | The patch is persisted to an approval and **zero writes** occur to the working tree before a human resolves it | 0 unapproved writes, always | ✅ |
| Q2 | A generated patch fails the sandboxed test command | No PR is opened; status is `tests_failed` | 0 PRs opened on failing tests | ✅ |
| Q3 | A test command attempts to read `ANTHROPIC_API_KEY` / `GH_TOKEN` | Variable is absent from the child environment | 0 credentials reachable | ✅ |
| Q4 | A test command attempts an outbound network call | Blocked | Blocked in Docker mode; **not** blocked in the default subprocess fallback | ⚠️ |
| Q5 | A test command hangs | Killed at the timeout | `AGENT_SANDBOX_TIMEOUT_SECONDS`, default 1800s | ✅ |
| Q6 | A diff exceeds the blast-radius escalation threshold | The approval routes to Tech Lead **and is visibly labelled as such** | 100% of escalated items labelled | ⚠️ routes, not labelled |
| Q7 | A persona attempts to resolve an approval outside their role | Rejected | `TODO(target)` — **no RBAC exists**; today any caller can resolve any approval | ⬜ |

### Traceability

| ID | Scenario | Response measure | Target | Status |
|---|---|---|---|---|
| Q8 | Any run executes | An append-only JSONL record exists, and a DB row exists unless the DB write failed | 100% JSONL; DB best-effort | ✅ |
| Q9 | The DB is unreachable mid-run | The run completes; the failure is logged and swallowed | 0 runs lost to DB failure | ✅ |
| Q10 | A persona rejects an item | The reason is persisted and retrievable | 100% | ✅ |
| Q11 | A persona approves an item | The PR reflects the same state within N seconds | `TODO(target)` — suggest 30s | ⚠️ pushed, unmeasured |
| Q12 | A human acts on the PR directly instead of the dashboard | The dashboard reflects it | **Never** — reverse sync is not built | ⬜ |
| Q13 | An agent runs as a native Claude Code skill | The run appears in dashboard history | `TODO(target)` — today: it does, via `POST /api/runs` ([ADR 0044](../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)) | ✅ |

### Correctness of judgement

| ID | Scenario | Response measure | Target | Status |
|---|---|---|---|---|
| Q14 | The same diff is analysed twice | The deterministic score is byte-identical both times | 100% | ✅ by construction |
| Q15 | A prompt or model changes | Eval replay detects the narrative drift | `TODO(target)` — coverage is Change Impact only; Code Correction and Feature Build have none | ⚠️ |
| Q16 | A diff touches files absent from `codebase-map.json` | The gap is stated as a `confidence_notes` blind spot, not silently scored as low-risk | 100% of unmapped files noted | ✅ |
| Q17 | `codebase-map.json` is stale relative to `HEAD` | Detected and surfaced | `TODO(target)` — **nothing detects this today** | ⬜ |
| Q18 | A postmortem is added without frontmatter | The author learns it was skipped | `TODO(target)` — today only a log line | ⚠️ |

### Extensibility

| ID | Scenario | Response measure | Target | Status |
|---|---|---|---|---|
| Q19 | Switch LLM provider | Agent code changed | 0 lines | ✅ config-only |
| Q20 | Switch SQLite → Postgres | Call sites changed | 0 lines | ✅ config-only |
| Q21 | Add a cloud target | Agent logic forked | 0 lines; adapter only | ✅ Azure, GCP |
| Q22 | Add a new approval type / persona gate | New subsystem needed | 0 — a new `ApprovalItem.type` + one screen | ✅ mechanism; ⬜ 6 types unbuilt |
| Q23 | Add a seventh agent | Existing agents modified | 0 — one module + one `ContextBus` field | ✅ |

### Cost & performance

**Everything in this table is unmeasured.** The data mostly exists and is discarded; that is the
honest state, and it is why the wedge has no defined "proven itself" threshold.

| ID | Scenario | Response measure | Target | Status |
|---|---|---|---|---|
| Q24 | A run completes | Token count and USD cost are recorded | `TODO(target)` — `ResultMessage.total_cost_usd`/`.usage` are **received from the SDK and thrown away** | ⬜ |
| Q25 | A PR is opened | Analysis lands before a reviewer looks | `TODO(target)` — suggest p95 < 3 min | ⬜ unmeasured |
| Q26 | An approval is created | The deciding persona is notified | `TODO(target)` — Slack fires immediately; no SLA, no escalation on silence | ⚠️ |
| Q27 | A per-agent model is chosen for cost | Cheaper models on cheaper agents | `TODO(target)` — one process-wide `AGENT_LLM_PROVIDER` today | ⬜ |
| Q28 | The queue is saturated | Concurrency capped globally and per tenant | Enforced by `JobWorkerPool`; limits `TODO(target)` | ✅ mechanism |

**Two scores, never one** (unit D12, [ADR 0102](../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
§4/§5): Change Impact's `BlastRadiusScore` answers *how risky is this change* — deterministic,
graph-degree-based, computed per PR. `feature_scores`' advisory RICE answers a different question,
*is this worth building* — deterministic, versioned per dossier, shown only at the `feature_scope`
gate. Both are non-LLM ([ADR 0006](../decisions/0006-deterministic-scoring-split-from-llm-narrative.md))
and neither may fold into the other or gate anything (ADR 0039) — a high-value/high-risk feature must
never render as high-value/safe.

---

## Numbers still owed

These are the decisions that would turn the `TODO(target)` rows above into real requirements:

| # | Question | Blocks |
|---|---|---|
| 1 | What defines "the wedge has proven itself"? A tester count? Merged agent-authored PRs? Weeks of use? | Every long-term phase gate |
| 2 | Acceptable p95 wall-clock for a PR analysis? | Q25 |
| 3 | Acceptable USD cost per run, and per month? | Q24, Q27 |
| 4 | How long may an approval sit before it escalates? | Q26 |
| 5 | Dashboard↔PR sync freshness budget? | Q11 |
| 6 | Minimum eval coverage before a prompt change may ship? | Q15 |

See [11-risks-and-technical-debt.md](11-risks-and-technical-debt.md) for the full list of what's
explicitly not built, and why each is an accepted gap rather than an oversight.
