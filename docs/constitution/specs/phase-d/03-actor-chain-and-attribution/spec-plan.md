# Spec Plan: Actor Chain & Attribution Trail



**Status:** `built` · 2026-08-23 · see [phase-d-implementation-log.md](../../../../status/phase-d-implementation-log.md)

---

## Start here

Adds full actor attribution to runs: records the human who started a run, stamps each step with the producing agent, and surfaces this chain in the UI and JSONL audit log. Outward PR comments remain unchanged (internal‑only attribution). Enables filtering runs by actor and ensures the audit trail is append‑only. Supports both hosted (FK to users) and local CLI runs (git `user.email` or `unknown`).

---

## Review Notes

When picked up: check that the actor is captured once at the boundary and passed down. An
agent that resolves the current user itself is the failure mode — it re-couples `agent_core/`
to the platform and gives the wrong answer on resume.

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| D2 | **Attribution stays internal-only.** The human → agent → tool chain is visible on the run detail UI and in the JSONL trail; outward PR comments do not name the originating human — they read exactly as they do today. Matches the "outward artifacts do not impersonate" contract; avoids disclosing tool usage/identity on repos with external readers. | User | 2026-08-23 |
| D3 | **Chain depth is run → agent only.** Matches the spec's "cheap version" framing — an actor stamp on each `ContextBus` result model, no instrumentation of individual tool/action calls inside `agent_core/`. Run → agent → tool call (Planned Scope item 3) is deferred to a later spec. | User | 2026-08-23 |
| D4 | **A resumed run keeps its original initiator; the resumer is not a second run‑level actor.** `runs.initiated_by` is set once at run creation and never rewritten, matching the "attribution is append‑only" contract. The resumer's identity is captured separately via `approvals.resolved_by`. | User | 2026-08-23 |
| D6 | **The approval‑actor column is named `approvals.resolved_by`, not `decided_by`.** The naming collision flagged in the spec is moot — other ADRs supersede that document’s build order, so `resolved_by` ships unchanged. | User | 2026-08-23 |

## Success Criteria

- [x] Every run answers "who caused this?" without reading logs
- [x] Every resolved approval answers "who decided?" and when
- [x] The run detail page shows which agent produced each artifact
- [x] Runs with no known human read `unknown` rather than a plausible-looking default

---

## Governing ADRs

- [0009-jsonl-as-source-of-truth-audit-log](../../../../decisions/0009-jsonl-as-source-of-truth-audit-log.md)
- [0016-local-first-path-stays-independent-of-hosted-accounts](../../../../decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md)
- [0018-phase-d-four-location-nav-supersedes-dashboard-spec](../../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
