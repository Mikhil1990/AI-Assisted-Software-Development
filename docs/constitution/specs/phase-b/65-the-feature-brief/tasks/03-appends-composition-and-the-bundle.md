# Task 03: The planning/level-2 appends, the composed log, and the runtime bundle

**Spec:** [The Feature Brief](../spec-plan.md) — Implementation Plan step 3 · Session B, task 1 of 2
**Depends on:** `tasks/01` (storage + appends), `tasks/02` (session A — its criteria verified in
full before session B starts).

## ⚠️ Before you start — address these first

**1. No new model call exists anywhere in this task.** The planning append is written by the call
that *already* drafts the packet ([ADR 0114](../../../../../decisions/0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
§1); the log is composed from stored rows; the bundle is a read join. If a diff adds a
`build_llm_client` call, a second summarization pass has crept in — the exact thing ADR 0114
§1 forbids.

**2. One plan-landing write path.** Both submission shapes — the hosted worker's DB-direct call
and a developer machine's `POST /api/runtime/plan-submissions` — land through the **same**
`plan_submissions.submit_plan` ([ADR 0152](../../../../../decisions/0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md)
§3). The append lives inside that helper, once — never in its two callers.

**3. Idempotency Review Note 6:** a repeated `submission_key` returns the existing ids and must
not append a second entry. Key the append on the packet id the helper already created, inside
the branch that *created* something.

**4. One read shape for the log (Verified Decision 5): compose from the approvals rows directly.
** Do not add a second, resolve-site log write "for completeness" — that is the third ledger
ADR 0195 §2 exists to prevent. The deterministic resolve-time appends from `tasks/02`'s step 1
pattern are the only writes a resolve site makes.

**5. `pytest` before starting: the count session A's log entry recorded.** Inherit the real
number, not the spec's.

---

## Steps

1. **The planning append entry** — extend the payload `FeaturePlanningAgent`'s plan path composes
   (`agent_core/cli/plan_build.py`, the `submit_plan` composition — the local `cmd_plan` path and
   its level-2 reuse via `_run_feature_planning`): the same call that drafts the packet also
   writes the entry text — what this plan decides, what it asks (its open questions in one line
   each). Omitted, never empty, when the plan produced nothing to say (the A7 pattern). Level-2
   entries carry `repo_connection_id` and the `repo_handoff` packet id; question-round re-drafts
   carry the round number.
2. **The append lands in `submit_plan`** (`agent_monitoring/plan_submissions.py`): in the branch
   that creates a `feature_spec` packet, after the packet and approval writes, call
   `append_dossier_feature_brief` with the entry (best-effort, logged, swallowed — the packet is
   the artifact of record). Questions-only submissions append nothing here; their round appends
   when the re-draft lands (this same branch, next round).
3. **The composition helper** (`agent_monitoring/api/_helpers.py`, next to
   `_compose_dossier_learnings_file`): `_compose_feature_brief_log(conn, org_id, dossier) ->
   list` — in timestamp order, stable: the brief's `appends[]`, the `dossier_learnings` rows
   (their existing shape, ADR 0189), and the resolved dossier-gate approvals' own records
   (decision, resolver, conditions/reason) read from the approvals rows directly. Writes nothing;
   composes for every caller that asks. A failure composing one source degrades to the other two
   with a rendered notice — never an empty silent log.
4. **The runtime bundle** (`agent_monitoring/runtime_context.py`): the `dossier` half gains
   `feature_brief` (the verbatim stored brief, `None` when absent) and `feature_brief_log` (the
   composed list); `context_version` gains `["feature_brief", dossier_id, version]` only when a
   brief exists. A `dossier_id`-less call composes byte-identically to today's (spec Review
   Note 7).
5. **Verify (scratch script, deleted after):**
   - A seeded dossier + `submit_plan` (DB-direct shape) → packet created, brief `version`
     bumped once, entry present; a repeat with the same `submission_key` → `idempotent=True`,
     **no** second entry.
   - The composed log on a dossier with all three sources lists them in timestamp order with
     their origin labels; suppressing one source (e.g. no learnings rows) degrades with the
     notice, not an empty list.
   - `build_runtime_context` with and without `dossier_id`: the latter's keys and
     `context_version` are unchanged from the pre-task code; the former shows `feature_brief`,
     `feature_brief_log` and the new version item.

## Evaluation Criteria

- [ ] `grep -n "append_dossier_feature_brief" agent_monitoring/plan_submissions.py` → exactly
      one call site, inside the packet-creating branch; `grep -rn "submit_plan"
      agent_monitoring/api/_app.py` shows no second append at the route.
- [ ] `grep -rn "build_llm_client\|LLMClient" agent_monitoring/plan_submissions.py
      agent_monitoring/runtime_context.py` → no new matches (no model call in either).
- [ ] The scratch script's three checks (idempotent append, composed order + degradation,
      bundle with/without dossier) all print their expected values.
- [ ] `uv run pytest` → the inherited count, exit 0.

## Close the loop

Append one dated entry to `docs/status/phase-b-implementation-log.md`: task, Steps done,
criteria met/not-verified with why, pytest before/after, files touched, where `tasks/04` starts.
