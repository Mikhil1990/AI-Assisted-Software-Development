# Task 01: Guardrail Payload and Approval Creator

**Spec:** [RCA → Policy Guardrail Flow](../spec-plan.md) — Implementation Plan steps 1–3
**Depends on:** Decisions 1–3 answered

---

## Steps

1. Add a `PolicyGuardrailCandidate` Pydantic model to `agent_core/context/context_bus.py`,
   beside `IncidentRecord` and `CodeCorrectionResult`, with the fields listed in the spec's
   **Payload Shape** section. Constrain `category` to
   `Literal["always_do", "ask_first", "never_do"]`.
2. Add `create_guardrail_approval(conn, run_id, guardrail_json)` to both
   `agent_monitoring/db_sqlite.py` and `db_postgres.py`, copying `create_patch_approval`
   (sqlite line 210) verbatim in structure with `type='policy_guardrail'`.
3. In `agent_core/agents/incident_learning.py`, after the RCA concludes, derive a candidate
   guardrail and create the approval. Carry `repo_root` and `rules_path` into the payload so
   the approve handler needs no live `ContextBus`.
4. Call `notify_approval_created("policy_guardrail", run_id)`.

---

## Evaluation Criteria

- [ ] An RCA run produces exactly one pending `policy_guardrail` approval
- [ ] The payload carries category, rule text, source incident, and implicated files
- [ ] `category` outside the three-value vocabulary is rejected at model construction
- [ ] The approval survives a process restart with no in-memory state
- [ ] An RCA that yields no clear rule produces **no** approval rather than an empty one
