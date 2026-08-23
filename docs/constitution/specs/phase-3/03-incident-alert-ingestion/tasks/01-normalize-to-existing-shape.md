# Task 01: Normalize Alerts to the Existing Incident Shape

**Spec:** [Live Incident Ingestion](../spec-plan.md) — Implementation Plan steps 1–3
**Depends on:** **Decision 1 (is the trigger condition met?) and Decisions 2–3**

---

## Steps

1. Read `agent_core/agents/incident_learning.py:63–110` first. The target shape is what
   `_parse_postmortem` returns — `title`, `date`, `files`, `commit`, body — which becomes an
   `IncidentRecord` (`agent_core/context/context_bus.py:28`).
2. **Do not invent a live-incident type.** Per Decision 3, either write a normalized
   postmortem markdown file into `<repo>/incidents/` (cheapest — the existing agent then works
   untouched), or construct an `IncidentRecord` directly.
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
