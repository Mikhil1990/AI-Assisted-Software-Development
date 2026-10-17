> **STALE — 2026-09-07.** This file was drafted while spec decisions 2–6 were still open, and it
> silently answers two of them: step 2 below re-offers open **Decision 3** as an "either/or"
> fork, and step 3 presumes a provider (open **Decision 2**). That is exactly what
> [`99-execution-enforcement.md`](../../../99-execution-enforcement.md) forbids — a task file
> states what was decided; it never re-opens a decision. **Do not implement from this file.**
> When the spec reopens, re-run Mode A through decisions 2–6 and rewrite this file against the
> resolved text — building on the A6 observability substrate
> ([ADR 0068](../../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)),
> which did not exist when this file was drafted.

# Task 01: Normalize Alerts to the Existing Incident Shape

**Spec:** [Live Incident Ingestion](../spec-plan.md) — Implementation Plan steps 1–3
**Depends on:** **Decision 1 (is the trigger condition met?) and Decisions 2–3**

---

## Steps

1. Read `agent_core/agents/incident_learning.py:63–110` first. The target shape is what
   `_parse_postmortem` returns — `title`, `date`, `files`, `commit`, body — which becomes an
   `IncidentRecord` (`agent_core/context/context_bus.py:28`).
2. **Do not invent a live-incident type.** How a live alert becomes an incident record is
   **Decision 3 — open, never closed.** The two shapes once drafted here (a normalized
   postmortem markdown file in `<repo>/incidents/`, or a direct `IncidentRecord`) are
   *candidates for that decision*, not a choice this file is allowed to make.
3. Map the provider's alert payload onto those fields. Where the alert names a deploy or
   commit, populate `commit` so `_files_from_commit` can resolve implicated files.
4. Preserve blind-spot behaviour: an incident with neither `files` nor a resolvable `commit`
   must be recorded as a **blind spot with an explanatory message**, exactly as the existing
   loop does — never silently dropped.
5. Credentials via `SecretResolver` only.

---

## Evaluation Criteria

- [ ] A live-ingested alert and a written postmortem produce the **same** structure
- [ ] `incident_learning.py` requires no branching on incident origin
- [ ] An uncorrelatable alert appears as a blind spot, not a dropped event
- [ ] No new incident type was introduced
