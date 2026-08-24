# Task 01: Guardrail Payload and Approval Creator

**Spec:** [RCA → Policy Guardrail Flow](../spec-plan.md) — Implementation Plan steps 1–3
**Status:** ✅ Done 2026-08-24

## ⚠️ Before you start

All decisions this task touches are closed (spec's **Verified Decisions**): the approver is the
same single operator as `code_correction_patch` (Decision 3, no new role); pruning is unbounded
in v1, tracked as a known gap, not built here (Decision 2). Nothing to settle before starting.

**Correction made during this session, recorded here since Step 3 as originally drafted was
wrong:** the spec's Implementation Plan named `agent_core/agents/incident_learning.py` ("after
the RCA concludes") as where the candidate guardrail is derived. That file is explicitly
deterministic — no LLM call — and phase-3/01's own spec states the RCA narrative is "the calling
session's job, not a separate report artifact," the same native-skill pattern as
change-impact/code-correction/feature-build. There is no point inside `incident_learning.py`
where an RCA "concludes." Corrected to: a new `agent-cli propose-guardrail` command
(`agent_core/cli.py::cmd_propose_guardrail`), mirroring `cmd_apply_patch`'s existing pattern of
persisting something "produced elsewhere (e.g. natively by a Claude Code skill session)" — the
calling session reasons about the RCA and authors the rule text, this command just persists it
as an approval. `claude_plugin/skills/incident-learning/SKILL.md` documents the new usage.

---

## Steps

1. ~~Add a `PolicyGuardrailCandidate` Pydantic model~~ ✅ Done — `agent_core/context/context_bus.py`,
   beside `IncidentRecord`/`CodeCorrectionResult`. `category: Literal["always_do", "ask_first",
   "never_do"]`.
2. ~~Add `create_guardrail_approval`~~ ✅ Done — `agent_monitoring/db_sqlite.py` and
   `db_postgres.py` (mirroring `create_patch_approval`'s shape, `type='policy_guardrail'`),
   registered in `agent_monitoring/db.py`'s backend router.
3. ~~Derive a candidate guardrail and create the approval~~ ✅ Done, corrected mechanism —
   `agent_core/cli.py::cmd_propose_guardrail` (new `agent-cli propose-guardrail` subcommand):
   takes the session-authored `--category`/`--rule-text`/`--source-incident`/
   `--implicated-files`/`--rationale` as CLI args, builds a `PolicyGuardrailCandidate`, starts a
   run record, and creates the approval. Carries `repo_root` and `rules_path` in the payload so
   the approve handler needs no live `ContextBus`.
4. ~~Call `notify_approval_created`~~ ✅ Done — inside `cmd_propose_guardrail`, with the `conn`/
   `org_id`/`approval_id` triple so email notification fires, not just Slack.

---

## Evaluation Criteria

- [x] An RCA run produces exactly one pending `policy_guardrail` approval — verified by running
      `agent-cli propose-guardrail` against a scratch DB and reading the `approvals` row back
- [x] The payload carries category, rule text, source incident, and implicated files — same
      verification
- [x] `category` outside the three-value vocabulary is rejected at model construction — verified:
      `PolicyGuardrailCandidate(category="bogus", ...)` raises `pydantic.ValidationError`
- [x] The approval survives a process restart with no in-memory state — SQLite row, same pattern
      as every other approval type; no in-process cache involved
- [x] An RCA that yields no clear rule produces **no** approval rather than an empty one — by
      construction: the calling session only invokes `propose-guardrail` when it has concluded a
      rule; there is no code path that creates an approval without one
