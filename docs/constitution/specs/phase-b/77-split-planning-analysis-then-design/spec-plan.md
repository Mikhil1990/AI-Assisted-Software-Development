# Spec Plan: Feature Planning runs as two dispatches — Analysis, then Design once the Analysis gate passes

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **U34** — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Request:** [04-dossier-states-and-question-order](../../../requests/04-dossier-states-and-question-order/request.md), step **S4** — [contract.md](../../../requests/04-dossier-states-and-question-order/contract.md#steps--each-its-own-review-mode-a-and-its-own-build).
**Governing ADR:** [0217](../../../../decisions/0217-the-stage-path-is-suggested-at-intake-and-confirmed-at-triage-analysis-and-design-are-separate-planning-runs.md)
§3 (reviewed and closed for this spec 2026-09-27 — see the ADR's second Review section).
**Builds on:** [phase-b/75](../75-stage-handover-and-section-signatures/spec-plan.md) (`section_artifact_ready`,
`SECTION_ARTIFACT_MISSING_REASON`, the §11/§12 direct-flip ratify route this spec extends) and the
existing `supersedes_packet_id` / recycle plumbing in `_run_feature_planning` and `submit_plan`
(unit D12, R19 tasks/07).
**Status:** `partial` · 2026-10-01 · unit U34 · code landed in `d57ca0a`; close-out verified 2026-10-01 against the code as it is now — all criteria met except `tasks/01` criterion 2's literal "no `spec_markdown` key" (the Analysis packet carries `spec_markdown: ""`, `plan_submissions.py:356`); the full `uv run pytest` and a CLI-level stub-LLM run of the `full`/`analysis` paths are not recorded. No migration.

---

## Start here

- **What this delivers, in one sentence:** `agent-cli plan` gains a `--phase {analysis,design}`
  flag (default: today's unchanged single-run behaviour); an Analysis-phase run emits everything
  Format B already produces except the Spec Plan and Task File, submits it as a `feature_spec`
  packet with **no** `feature_spec_build` gate opened; ratifying Domain Expert's §12 signs that
  packet and enqueues a Design-phase job; a Design-phase run admits the signed Analysis packet
  (`require_admitted_packet`, exactly like `cmd_level_2` admits a `repo_handoff`), reads it as input,
  and submits a packet that **supersedes** it with the Spec Plan and Task File added, opening
  `feature_spec_build` exactly as today. No new packet type, no migration.
- **The session unit is the whole spec — two task files, one session** (no migration, so the
  two-condition grouping rule in CLAUDE.md §2 does not bind a split).
- **Test baseline:** record `uv sync --extra dev --extra monitoring && uv run pytest` before the
  first edit and report the real count; do not trust a number in this file.
- **What is genuinely true today, verified 2026-09-27 against source (see the ADR review for line
  numbers):**
  - `_run_feature_planning` makes exactly one `FeaturePlanningAgent` call and writes exactly one
    `feature_spec` packet carrying plain-summary/alternatives/risks/terms/decisions **and**
    `spec_markdown`/the task file together; `submit_plan` unconditionally opens
    `feature_spec_build` on that packet.
  - `section_artifact_ready`'s `"analysis"` branch (`_helpers.py:1595-1597`) only checks that *a*
    `feature_spec` packet exists — `_run_feature_planning` hard-codes `"acceptance_criteria": []`
    today (`plan_build.py:476`), so the field `PACKET_TYPES["feature_spec"]` calls required has
    never actually gated anything.
  - `api_ratify_dossier_section` (`_app.py:5459`) already calls `section_artifact_ready` before
    flipping §12, and already writes `sections_json` + `section_signatures` in one call (unit U24)
    — this spec adds to that same call, it does not add a second route.
  - `db.sign_packet` is called today from exactly two places: the generic human
    `POST /api/packets/{id}/sign` route, and `_approve_level_1_decision`'s direct
    `create_packet(status="signed", ...)` for `repo_handoff` — a server action signing what it just
    approved is an established shape, not a new one.
  - `db.create_job` is already called in-process for auto-persona decisions
    (`_enqueue_auto_persona_decision`); `"plan"` is already in `ALLOWED_HTTP_JOB_ACTIONS`.

## Verified Decisions

Implementation-shape only — ADR 0217 §3 already closed the product-shape question (two runs,
Design reads the signed Analysis handover). These are this spec's own calls, editable in place with
a dated note if a later step needs to revise one.

- **VD1 — `--phase` defaults to today's single-run behaviour; only a request-scoped dossier plan
  passes it.** `_run_feature_planning` gains a `planning_phase: str = "full"` parameter (`"full"` =
  byte-identical to today: one call, one packet, `feature_spec_build` opened immediately).
  `cmd_plan` adds `--phase {analysis,design,full}` (default `full`, so `--from-ticket`,
  `cmd_level_2`, and any bare local/CI invocation are unaffected); the app's own dossier plan
  dispatch (wherever a developer's Claude Code is told to run `agent-cli plan` for a Triage-confirmed
  request — the `feature-planning` skill's own instructions, not a server dispatch, per ADR 0149)
  passes `--phase analysis` for the first run.
- **VD2 — one new prompt format, not a second agent class.** `FeaturePlanningAgent` gains a `phase`
  argument threaded into its system prompt: `phase="analysis"` asks for Format B minus the
  `## Spec Plan` / `## Task File` headings, plus a new required `## Acceptance Criteria` heading
  (one bullet per criterion — this is the content `PACKET_TYPES["feature_spec"].required_fields`
  already names and today's hard-coded `[]` never populated); `phase="design"` is given the
  Analysis packet's payload as additional context (rendered the same way `_handoff_scope_text`
  renders a `repo_handoff`) and asks for **only** `## Spec Plan` / `## Task File` — it does not
  re-emit summary/risks/terms/decisions, which stay the signed Analysis content, carried forward
  unchanged by code, not re-authored by the model. `phase="full"` (default) is today's prompt,
  untouched.
- **VD3 — `submit_plan` gets one new keyword, `analysis_only: bool = False`.** When true: writes the
  `feature_spec` packet with `spec_markdown`/task file omitted, requires no task file argument, and
  returns without creating a `feature_spec_build` approval. `_run_feature_planning`'s
  `planning_phase="analysis"` branch calls `_submit` with this set; `"design"` and `"full"` do not.
- **VD4 — Design-phase submission supersedes the Analysis packet via the existing mechanic.**
  `planning_phase="design"` requires `--analysis-packet-id`, admits it with
  `require_admitted_packet(expected_type="feature_spec")` before any LLM call (fails closed, same
  posture as `cmd_level_2`'s `repo_handoff` admission), and passes its id as `supersedes_packet_id`
  on the submission body — the exact field `submit_plan` already reads for a Tech-Lead-resubmission
  supersede. No new supersede code path.
- **VD5 — §12's ratify signs the packet and enqueues Design, in the same call, only once.**
  Immediately after `sections[section] = "ratified"` is written for `"12"`,
  `api_ratify_dossier_section` resolves the dossier's current `feature_spec` packet
  (`_dossier_feature_spec_packet`, already in `_helpers.py`), calls `db.sign_packet(conn,
  identity.org_id, packet_id, signed_by=identity.email or identity.user_id, signed_against=None)`,
  then `db.create_job(conn, identity.org_id, action="plan", argv=["--phase", "design",
  "--analysis-packet-id", packet_id, "--dossier-id", dossier_id], ...)`. Both calls are best-effort
  guarded the way `qa_check` enqueue is (`api_sign_packet`'s own precedent) — a failure here must
  never fail the ratify itself, only be logged; the route's 200 response already tells the signer
  their sign-off landed.
- **VD6 — `section_artifact_ready("analysis", …)` checks the real field, not mere existence.**
  Becomes `bool((_dossier_feature_spec_packet(conn, org_id, dossier) or {}).get("payload_json",
  {}).get("acceptance_criteria"))`. This is a correction inherited from phase-b/75's own recorded
  placeholder (VD1 there), not a reopening of that spec.
- **VD7 (2026-10-01, owner, request 04 statement #100 — [ADR 0242](../../../../decisions/0242-analysis-waits-for-the-intake-answers-a-pending-intake-question-holds-the-level-2-jobs.md), amends ADR 0103 §5).**
  Analysis waits for the intake answers: while an intake question is pending, level-1 approval cuts the
  hand-offs but holds their `level-2` jobs on the dossier meta (`held_level_2`); the last answer (or reject /
  kill) enqueues one per hand-off. The request page offers an earlier-stage question (intake included) before
  the live stage's signer. Review #8.

## Steps

1. **`tasks/01` — the two-phase run and packet split**: `--phase` flag, `planning_phase` threaded
   through `_run_feature_planning`, the Analysis/Design prompt split (VD2), `submit_plan`'s
   `analysis_only` (VD3), the Design-phase admission + supersede (VD4).
2. **`tasks/02` — the gate wiring**: §12 ratify signs-and-enqueues (VD5), the `section_artifact_ready`
   correction (VD6), docs/map reconciliation.

## Evaluation Criteria

- A bare `agent-cli plan --request "..." --packet-id <feature_intent>` (no `--phase`) produces the
  exact same `feature_spec` payload shape and opens `feature_spec_build` immediately, as it does on
  `main` today — a byte-for-byte regression check, not a new test (K7: verify with a local run, no
  new pytest).
- `agent-cli plan --phase analysis ...` submits a `feature_spec` packet with a non-empty
  `acceptance_criteria` and **no** `spec_markdown`/task file, and opens **no** `feature_spec_build`
  approval.
- Ratifying §12 on that dossier signs the Analysis packet (`status` flips to `signed`) and a new
  `plan --phase design --analysis-packet-id <id>` job appears in the job log, timestamped after the
  ratify — the contract's own proof ("Job log order on a new request").
- Running `agent-cli plan --phase design --analysis-packet-id <id>` **before** §12 ratifies fails
  closed with `REFUSAL_UNSIGNED`; running it after produces a `feature_spec` packet that supersedes
  the Analysis one, carries its acceptance criteria/risks/terms/decisions forward unchanged, adds
  `spec_markdown` + task file, and opens `feature_spec_build`.
- `grep -n "acceptance_criteria" agent_monitoring/api/_helpers.py` shows the `"analysis"` branch of
  `section_artifact_ready` reading the field, not merely `is not None` on the packet.

## Review Notes

- This spec does not touch `cmd_level_2` — its `--phase` is left at the default `"full"`; splitting
  a per-repo level-2 plan into Analysis/Design is out of this request's scope (the request's stages
  are dossier-level, level-2 plans one repo's slice of an already-Design-gated feature).
- The Analysis-phase prompt's `## Acceptance Criteria` heading is new model-facing surface —
  `claude_plugin/skills/feature-planning/SKILL.md`'s generated rules block picks it up automatically
  through `scripts/render_agent_rules.py` (unit D6); no hand-edit needed there, but confirm the
  render ran before closing this spec.
- **2026-09-28 — VD5's argv only works because the CLI guard now exempts the design phase; this
  spec's own close-out criteria didn't catch that it didn't.** In production (2026-09-27,
  dossier `96b54f38-8752-430e-acf2-014541b5fc55`, job submitted 22:31:40Z), the §12-ratify
  Design-phase job VD5 enqueues (`plan --phase design --analysis-packet-id ... --dossier-id ...
  --org-id ... --repo-connection-id ...`, no `--request`) failed every time in ~8s with
  `Error: one of --request, --request-file, --from-ticket is required`. Root cause: `_cmd_plan_against`
  (`agent_core/cli/plan_build.py`) had an unconditional request-source guard that ran before
  `planning_phase` was even read, long before the design-phase packet-admission branch that loads
  the signed Analysis packet — so a `--phase design` call with only `--analysis-packet-id` (the
  only way VD5 ever invokes it) died at that guard every time. Fixed (Option A): moved the
  `planning_phase` read earlier and added `elif planning_phase == "design": feature_request = ""`
  ahead of the `else` guard — the design-phase run's content comes from the admitted Analysis
  packet (`_analysis_handover_text` / `payload_json.summary`), not from `feature_request`, so this
  is safe; `full`/`analysis` phases are unaffected (verified byte-for-byte unchanged). VD5's argv
  itself was not changed. **This spec's own Evaluation Criteria only checked that "a new
  `plan --phase design ...` job appears in the job log" — not that it succeeds** — which is why
  this shipped; read that criterion as requiring `status="succeeded"` with an empty error column,
  not merely an enqueued row.
- **2026-09-28 — VD2's / the Evaluation Criteria's "decisions forward unchanged" framing held only
  for a Design run with no intervening `planning_question` round.** In production (dossier
  `e9d3ed35-1d3a-4173-9e47-ab74ae48542e`), a Design-phase clarifying round was answered and
  replayed; the answers reached `spec_markdown` (the model's prose, via `{{CLARIFYING_ANSWERS}}`)
  but the packet's `decisions_required`/`decisions_verified` never moved — the design branch in
  `_run_feature_planning` (`plan_build.py`) copied both keys **verbatim** from the admitted
  Analysis packet on every replay, so an answered row stayed open forever and
  `decisions_verified` stayed empty. This could not be fixed by reusing `resolve_decision_claims`
  (the non-design branch's citation match) because `DESIGN_SYSTEM_PROMPT` has no `## Decisions
  verified` heading by design — VD2's own "not re-authored by the model" clause. Fixed by
  `resolve_carried_decisions` (`agent_core/agents/feature_planning.py`): a carried-forward
  `decisions_required` row is matched to a recorded `--clarifying-answers` entry by normalized
  question text (code only, never the model) and moved to `decisions_verified` on a match; an
  unmatched row stays open. This upholds VD2's "not re-authored by the model" clause rather than
  reopening it — only the *mechanism* for closing a row changed (text match instead of citation),
  not who is allowed to author an answer. Read VD2 / the Evaluation Criteria's "decisions ...
  forward unchanged" as "decisions not yet answered forward unchanged" — summary/acceptance
  criteria/risks/terms are still copied byte-for-byte verbatim, unaffected by this fix.
