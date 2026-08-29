# Spec Plan: Incident Learning Agent

**Phase:** 3 — Production Diagnostics & Remediation (pulled forward into the wedge)
**Case:** 3 — Post-Incident RCA (SRE Root Cause Analysis)
**Depends on:** Phase 1 Spec 01 (Product Understanding), local git history
**Blocks:** [02-code-correction-agent](../02-code-correction-agent/spec-plan.md), [05-policy-guardrail-flow](../05-policy-guardrail-flow/spec-plan.md)
**Status:** `built` · `agent_core/agents/incident_learning.py`; local postmortems only

---

## Problem

The loop's memory problem: a codebase that broke in production last month looks identical to
one that never has. Change Impact reasoning about a payments file should know that a payments
incident happened, and which files it implicated.

Case 3 as written starts from a live alert. The wedge starts from a written postmortem —
the same reasoning against an input a team already produces, without a paging integration.

---

## Planned Scope

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | Ingest postmortems | ✅ Built | Reads `<repo>/incidents/*.md` — the MVP source, deliberately a folder |
| 2 | Match an incident to the code it implicated | ✅ Built | `files:` frontmatter, else resolve via `git show --name-only <commit>` |
| 3 | Match the incident timeline against git history | ✅ Built | `agent_core/git_context.py` |
| 4 | Feed the result into the shared context bus | ✅ Built | Consumed by Change Impact and Code Correction |
| 5 | Deterministic — no model call | ✅ Built | Native from the start; backs `agent-cli context` with no LLM |
| 6 | Native Claude Code skill | ✅ Built | `claude_plugin/skills/incident-learning/SKILL.md` |
| 7 | Record incidents it could **not** resolve rather than dropping them | ✅ Built (2026-08-16) | `context.metadata["incident_blind_spots"]` — postmortems with neither `files:` nor a resolvable `commit:` were silently dropped before |
| 8 | Produce a root-cause report | 🟡 Partial | Context and matching are built; RCA narrative is the calling session's / Change Impact's job, not a separate report artifact |
| 9 | Recommend a constitution policy guardrail | ❌ Not built | See [05-policy-guardrail-flow](../05-policy-guardrail-flow/spec-plan.md) |
| 10 | Live incident ingestion (PagerDuty / Opsgenie / Azure Monitor) | ❌ Not built | See [03-incident-alert-ingestion](../03-incident-alert-ingestion/spec-plan.md) |

---

## Functional Behavior

```
incidents/*.md
  → parse frontmatter (files:, commit:, date)
  → resolve implicated files:  files: wins; else git show --name-only <commit>
  → unresolvable → incident_blind_spots (surfaced, not dropped)
  → attach to the ContextBus alongside Product Understanding
  → Change Impact and Code Correction reason with incident history in scope
```

Blind-spot reporting is the design principle worth preserving: an incident the agent cannot
place is *information about the agent's coverage*, and silently discarding it made the loop
look better informed than it was.

---

## Contracts

**Postmortem format:** Markdown with optional `files:` / `commit:` frontmatter. Both optional
by design — a team's existing postmortems should be ingestible without reformatting, at the
cost of landing in blind spots.

---

## Risks & Open Questions

- A repo with no `incidents/` folder gets no incident context and no warning that this is why.
- Substring/frontmatter matching cannot connect an incident to code it describes only in
  prose.
- Postmortems are lagging and sparse; the signal is thin until a team has months of them.

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Simplicity** | A folder of Markdown — no incident database, no ingestion pipeline |
| **Execution Enforcement** | Unresolvable incidents are reported, never silently dropped |

---

## Success Criteria

- [x] A postmortem with `files:` frontmatter attaches to the right files
- [x] A postmortem with only a `commit:` resolves via git
- [x] An unresolvable postmortem appears in `incident_blind_spots`
- [x] Makes no model call

---

## Review Notes

The regression to watch for is the one already fixed once: any code path that drops an
unparseable postmortem without recording a blind spot. Also confirm this agent still makes
no LLM call — it is one of the two that never has.
