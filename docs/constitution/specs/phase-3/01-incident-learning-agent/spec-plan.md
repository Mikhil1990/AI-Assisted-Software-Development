# Spec Plan: Incident Learning Agent



**Status:** `built` · `agent_core/agents/incident_learning.py`; local postmortems only

---

## Start here

The Incident Learning Agent reads postmortem markdown files from `incidents/*.md`.
It extracts `files:` or `commit:` front‑matter to resolve which code was implicated.
When resolution fails it records the incident in `incident_blind_spots` instead of dropping it.
Matched incidents are attached to the shared ContextBus for Change Impact and Code Correction agents.
The agent is fully deterministic and makes no LLM/model calls.
This design preserves visibility into coverage gaps while keeping the implementation simple.

---

## Review Notes

The regression to watch for is the one already fixed once: any code path that drops an
unparseable postmortem without recording a blind spot. Also confirm this agent still makes
no LLM call — it is one of the two that never has.

## Success Criteria

- [x] A postmortem with `files:` frontmatter attaches to the right files
- [x] A postmortem with only a `commit:` resolves via git
- [x] An unresolvable postmortem appears in `incident_blind_spots`
- [x] Makes no model call

---

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
