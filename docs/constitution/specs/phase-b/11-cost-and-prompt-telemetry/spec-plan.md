# Spec Plan: Cost, Token & Prompt-Version Telemetry

**Phase:** B — Agent Monitoring + Human Platform
**Version:** v2+ — ❌ deferred (gaps 1 and 2 of the 2026-08-10 review)
**Depends on:** [01-run-history-store](../01-run-history-store/spec-plan.md)
**Blocks:** a real evaluation engine beyond [05-eval-harness](../05-eval-harness/spec-plan.md)

---

## Problem

Two small gaps that every comparable observability tool treats as table stakes, both deferred
from v1 as good-to-haves:

1. **Cost/token capture.** `ClaudeAgentSDKClient` already *receives*
   `ResultMessage.total_cost_usd` and `.usage` — and discards them. The data is in hand and
   thrown away, which is the cheapest possible gap to close.
2. **Prompt-version stamping.** Nothing links a run to which `agent_core/prompts/*/system.md`
   revision produced it. Without that, no eval work beyond fixture-replay is possible: you
   cannot correlate a quality change to a prompt change you cannot identify.

---

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | `cost_usd` / `usage` on `AgentRunRecord` | ❌ Not built | Populate from `ResultMessage` — currently discarded at the point of receipt |
| 2 | Cost visible per run in the UI | ❌ Not built | Dashboard already aggregates other run stats |
| 3 | Aggregate cost on the dashboard | ❌ Not built | `GET /api/stats` is the natural home |
| 4 | Hash/tag of the system + user prompt per run | ❌ Not built | |
| 5 | Correlate runs to prompt revisions | ❌ Not built | The actual prerequisite for scoring |
| 6 | Agent Evaluation Engine — drift, regression, prompt effectiveness | ❌ Not built | Grows out of [05](../05-eval-harness/spec-plan.md) once stamping exists |
| 7 | Fireworks-vs-Claude side-by-side comparison | ❌ Not built | Would need cost data to be meaningful at all |
| 8 | Per-agent provider config (the thing that makes cost comparison actionable) | ✅ Built (2026-08-16) | `load_config(repo_root, agent=...)` — per-agent overrides via `llm.agents.<agent>` or env; wired into every multi-agent command |

---

## Functional Behavior (proposed)

```
LLM call completes
  → ResultMessage { total_cost_usd, usage }
  → recorded on the run record  (currently: discarded)
run starts
  → hash(system prompt + user template) → stamped on the run
  → later: "did quality change when prompt X changed?" becomes answerable
```

Item 8 is why this matters more than it did in August: per-agent provider config already lets
Feature Build run on a cheap model while Change Impact runs on Claude — but with no cost data,
nobody can tell whether that trade was worth making.

---

## Contracts (proposed)

Both fields are additive to `AgentRunRecord` and must follow the dual-write path's
never-break-a-run rule. Prompt hashing must cover the *effective* prompt — including
repo-specific overrides and the detection-mode block — or the stamp identifies the wrong thing.

---

## Risks & Open Questions

- Cost from the SDK covers SDK-engine runs only; legacy-engine runs need their own accounting.
- The native-skill path has no run record at all, so its cost is invisible by construction.
- A prompt hash over the packaged prompt alone would silently mislabel every run that used an
  override.

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Simplicity** | Two fields and a hash — no telemetry pipeline |
| **Execution Enforcement** | Deferred explicitly, with the dependency (stamping → evals) recorded |

---

## Success Criteria

- [ ] Every SDK-engine run records cost and token usage
- [ ] Aggregate cost is visible on the dashboard
- [ ] A run identifies the exact effective prompt that produced it
- [ ] Two provider configurations can be compared on cost and quality together

---

## Review Notes

Nothing to review yet. When picked up, verify the hash covers the effective prompt — override
plus detection-mode block — not the packaged default.
