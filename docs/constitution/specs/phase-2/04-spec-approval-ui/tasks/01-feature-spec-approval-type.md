# Task 01: `feature_spec` Approval Type

**Spec:** [Spec Approval UI](../spec-plan.md) — Implementation Plan steps 1–3
**Depends on:** Decisions 1–2 answered

---

## Steps

1. Add a `FeatureSpecApproval` model to `agent_core/context/context_bus.py` with the fields in
   the spec's **Payload Shape** section, beside the existing `FeaturePlanResult`.
2. Add `create_feature_spec_approval(conn, run_id, spec_json)` to both
   `agent_monitoring/db_sqlite.py` and `db_postgres.py`, copying `create_patch_approval`.
3. In `agent_core/agents/feature_planning.py`, create the approval when planning completes,
   carrying the spec markdown, task files, and the `build_argv` needed to resume.
4. Populate `build_argv` from the same flags `agent-cli build` accepts — verbatim CLI args,
   matching the `enqueue_job` contract. Do not invent a second flag-mapping layer.
5. Call `notify_approval_created("feature_spec", run_id)`.

---

## Evaluation Criteria

- [ ] A planning run leaves exactly one pending `feature_spec` approval
- [ ] `build_argv` runs successfully when passed to `agent-cli build` by hand
- [ ] No schema migration was required
- [ ] The payload is self-contained — no live `ContextBus` needed to resume
