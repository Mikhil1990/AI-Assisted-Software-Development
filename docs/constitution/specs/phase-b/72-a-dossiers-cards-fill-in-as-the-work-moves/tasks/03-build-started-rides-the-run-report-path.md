# Task 03 — Build started rides the run-report path, best-effort, from the build skill's Step 0

**Spec:** [phase-b/72](../spec-plan.md) · **ADR:** [0210](../../../../../decisions/0210-the-dossiers-text-moves-by-appending-work-event-lines-composed-under-each-card-at-read-time-build-start-rides-the-run-report-path.md)
§4 (build-started half) · **Session:** B (stream `agent-context`) · **Depends on:** `tasks/01`,
`tasks/02` (session A) · **Migration:** none · **Server + `map/05` + `feature-build/SKILL.md`** ·
**Public-surface change — `map/05-surface-map.md` must be updated in this task**

## ⚠️ Before you start

1. **Read ADR 0210 §4 in full.** Decided, not open for this session:
   - `"started"` is a new, non-terminal, accepted value of `RunIngestRequest.status` — it must
     **never** reach `AgentHistoryEngine.record_terminal_run`, which requires an already-terminal
     record;
   - a `"started"` report creates no run row, no history-engine record, no context-snapshot save —
     its only effect is the best-effort brief append;
   - it is best-effort end to end: a failure at any point (server rejects, network down, PAT
     missing) must never block the build in `feature-build/SKILL.md`;
   - no new CLI flag — `agent-cli report-run --status started` already works today because
     `cmd_report_run` passes `--status` through unvalidated (`agent_core/cli/reporting.py`).
2. Read `agent_monitoring/api/_helpers.py:617` (`_TERMINAL_RUN_STATES`) and the top of
   `api_ingest_run` in `agent_monitoring/api/_app.py` where it currently 422s on a non-terminal
   status — this is the exact branch point.
3. Read `claude_plugin/skills/feature-build/SKILL.md` Step 0 (admission) and Step 5 (the existing
   `report-run` call) as the two ends this task connects.
4. Read `docs/constitution/product/map/05-surface-map.md`'s current `POST /api/runs` and
   `report-run` rows (grepped in this spec's Existing System Fit) — this task edits both.
5. **Baseline:** record `uv run pytest`'s passing count before your first edit.

## Steps

1. **Server.** In `api_ingest_run`, before the existing terminal-status validation, branch on
   `body.status == "started"`: verify `dossier_id`/`packet_id` org ownership exactly as the
   terminal path already does; if a dossier resolves, best-effort append
   `{"gate": "build_started", "text": f"Build started for PR #{pr_number}." if pr_number else
   "Build started."}` (try/except, logged and swallowed, mirroring `tasks/02`'s shape); return
   `202 {"acknowledged": True}`. Do not call `record_terminal_run`, `save_context_snapshot`, or any
   of the existing terminal-only U18 side effects on this branch.
2. **`_TERMINAL_RUN_STATES` is unchanged** — `"started"` is handled by the new branch *before* that
   set is consulted, not added to it.
3. **`feature-build/SKILL.md` Step 0.** After admission succeeds and before Step 1 begins, add:
   `agent-cli report-run --action build --status started --started-at <current UTC ISO 8601> \
   --dossier-id <the id Step 0 admitted>` (or `--packet-id`, matching whichever Step 0 used). State
   plainly in the skill text that this call is fire-and-forget: its output and any failure are not
   surfaced in the build narrative and never gate progression to Step 1.
4. **`map/05-surface-map.md`.** Update the `POST /api/runs` row to document the new `"started"`
   status, its `202` response, and that it skips every terminal-only side effect. Update the
   `report-run` row to name `--status started` as a now-documented use from `feature-build`'s
   Step 0.

## Evaluation Criteria

1. **`"started"` never reaches the history engine.** `grep -n "record_terminal_run" agent_monitoring/api/_app.py`
   shows the call site is unreachable when `status == "started"` (i.e., it sits after the new
   branch's early return) — verified by a manual `POST /api/runs` with `status=started` returning
   `202` with no `run_id` in the body, and no new row appearing in the run history (`GET
   /api/runs`).
2. **The append fires.** The same `POST /api/runs` call with `status=started` and a valid
   `dossier_id` results in a `build_started` entry in that dossier's `feature_brief_log`.
3. **Existing terminal statuses are unaffected.** `succeeded`/`failed`/`pending_approval` reports
   still behave exactly as before this task (`_TERMINAL_RUN_STATES` membership and all downstream
   effects unchanged) — the existing pytest suite covering `api_ingest_run` passes unmodified.
4. **Best-effort at the skill level.** With `AGENT_PLATFORM_PAT` unset (or the hosted endpoint
   unreachable), a `feature-build` run still proceeds past Step 0 into Step 1 — the `report-run
   --status started` call's exit code and output are not inspected by the skill's own logic
   (verify by reading the diff to `SKILL.md`, not by a live network test).
5. **No LLM client is touched.** `git diff agent_monitoring/api/` for this task introduces no
   `LLMClient` import or call.
6. **`map/05-surface-map.md` is updated** — `git diff --stat docs/constitution/product/map/05-surface-map.md`
   shows a non-empty diff touching the `POST /api/runs` and `report-run` rows.
7. **`uv run pytest`** passes at the baseline count recorded above, or higher if a test was added
   (K7: none required by this task). `git status` shows no migration file.
