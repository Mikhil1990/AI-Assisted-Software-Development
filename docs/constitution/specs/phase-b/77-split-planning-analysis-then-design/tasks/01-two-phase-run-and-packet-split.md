# Task 01 — `--phase` flag, the Analysis/Design prompt split, and `submit_plan`'s `analysis_only`

**Spec:** [../spec-plan.md](../spec-plan.md) — VD1–VD4.

## ⚠️ Before you start

- Read `agent_core/cli/plan_build.py:82-560` (`cmd_plan`, `_run_feature_planning`) and
  `agent_core/agents/feature_planning.py:1-140` (`DEFAULT_SYSTEM_PROMPT`, `_parse_plan_output`) in
  full before editing either — the parse regexes are format-sensitive; do not restructure headings
  without updating the matching regex in the same edit.
- Record the pytest baseline (`uv run pytest`) before the first edit.
- This task does **not** touch `cmd_level_2`, `section_artifact_ready`, or `api_ratify_dossier_section`
  — those are `tasks/02`.

## Steps

1. **`agent_core/cli/_main.py`**: add `plan_parser.add_argument("--phase", choices=["analysis",
   "design", "full"], default="full", help=...)` next to the existing `--packet-id`/`--dossier-id`
   arguments. Add `plan_parser.add_argument("--analysis-packet-id", help="Required with --phase
   design: the signed 'feature_spec' packet from the Analysis run this Design run supersedes")`.
2. **`agent_core/cli/plan_build.py`**:
   - `cmd_plan` / `_cmd_plan_against`: read `args.phase` (default `"full"`) and, when `"design"`,
     admit `--analysis-packet-id` via `require_admitted_packet(packet_id, expected_type="feature_spec",
     org_id=...)` **before** constructing the `ContextBus` or any LLM client — a missing/unsigned
     packet must exit non-zero before a model call is spent, matching `cmd_level_2`'s own ordering.
   - Thread a `planning_phase: str = "full"` parameter through `_run_feature_planning` (a new keyword,
     not a reuse of the existing `stage` parameter — see the ADR review for why the two names carry
     different meanings). Pass it down from both `cmd_plan` and `cmd_level_2` (the latter always
     passes `"full"`, unchanged).
   - Pass `planning_phase` into `FeaturePlanningAgent` (new constructor or `execute` argument
     `phase=`) and, for `"design"`, also pass the admitted Analysis packet's payload, rendered via a
     new small helper mirroring `_handoff_scope_text`'s shape (name it `_analysis_handover_text`) —
     not `_handoff_scope_text` itself, which is `repo_handoff`-shaped.
   - In the packet-assembly block (`plan_build.py:475-533`): when `planning_phase == "analysis"`,
     omit `spec_markdown` and the task file from `submission_body` (there is none yet), and populate
     `feature_spec_payload["acceptance_criteria"]` from the new parsed field instead of the current
     hard-coded `[]`. When `planning_phase == "design"`, populate `spec_markdown`/task file as today,
     carry forward `summary`/`acceptance_criteria`/`plain_summary`/`alternatives_considered`/`risks`/
     `terms`/`decisions_required`/`decisions_verified` from the admitted Analysis packet's own
     payload verbatim (do not let the Design LLM call re-emit or drift them), and set
     `submission_body["supersedes_packet_id"] = args.analysis_packet_id`.
   - Pass `analysis_only=(planning_phase == "analysis")` through to `_submit` → `submit_plan`.
3. **`agent_core/agents/feature_planning.py`**:
   - Add a `phase` parameter to `FeaturePlanningAgent.execute` (default `"full"`), and build the
     system prompt from `SHARED_RULES` plus one of three format blocks: today's Format B unchanged
     (`"full"`); Format B minus `## Spec Plan`/`## Task File`, plus a new required `## Acceptance
     Criteria` heading, one bullet per criterion (`"analysis"`); a minimal format asking only for
     `## Spec Plan` / `## Task File`, told to read the Analysis handover context it is given
     verbatim rather than re-deriving requirements (`"design"`).
   - Extend `_parse_plan_output` (or add a sibling parser for the analysis format) to extract
     `## Acceptance Criteria` into a list, matching the existing bullet-list parsing already used for
     `## Risks`/`## Terms`.
   - Wire the Analysis-phase context (Product Understanding + Incident Learning, same as today) into
     the `"design"` prompt alongside the rendered Analysis handover text.
4. **`agent_monitoring/plan_submissions.py`**: add `analysis_only: bool = False` to `submit_plan`.
   When true: write the `feature_spec` packet as today but skip the `create_feature_spec_build_approval`
   call and its surrounding block entirely; return `{"packet_id": ..., "questions": None}` (matching
   the existing return shape callers already check with `submit_result.get("packet_id") or
   submit_result.get("questions")`).

## Evaluation Criteria

- `agent-cli plan --request "..." --packet-id <id>` with no `--phase` produces byte-identical output
  to `main` before this task (spot-check the printed Spec Plan/Task File and the submitted payload
  shape) — verified by a local run, not a new pytest (K7).
- `agent-cli plan --phase analysis --request "..." --packet-id <id> --dossier-id <id>` submits a
  `feature_spec` packet with a non-empty `acceptance_criteria` list and no `spec_markdown` key; no
  `feature_spec_build` approval is created (`db.list_approvals` for that run shows none).
- `agent-cli plan --phase design --analysis-packet-id <unsigned-id> ...` exits non-zero, printing the
  `REFUSAL_UNSIGNED` diagnosis, before any LLM client is constructed (confirm via a client that
  raises if invoked, or a log line check).
- `uv run pytest` — record before/after counts; no new tests added (K7) unless an existing test
  asserts on `_run_feature_planning`'s old signature and needs updating for the new keyword-only
  `planning_phase` parameter (default preserves old call sites unchanged).
