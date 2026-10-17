# Runtime Flows — numbered call chains

What actually executes, step by step, with the real symbol at each step. Use these when
debugging: find the step whose output is wrong, and you have the file.

**`R1`–`R8b` here are *runtime-flow* labels, unrelated to the unit-catalog's `R1`–`R9` *units*.**
Same letter, different namespace.

Pictures of the same flows: [docs/diagrams/](../../../diagrams/README.md). Narrative:
[architecture/06-runtime-view.md](../../../architecture/06-runtime-view.md).

---

## R1 — `agent-cli impact` (pre-merge report) ✅

The canonical read-only flow. Nothing is written to the target repo.

1. `agent_core/cli/_main.py::main` → argparse → `cmd_impact(args)`
2. `git_context.resolve_impact_diff(repo_root, base, local, head, pr)` → `(diff, modified_files, diff_meta)`
   — `diff_meta` carries `diff_source`, `repo`, `number`, `fork_parent`, `auto_selected_head`
3. No files changed → `git_context.format_no_diff_help(diff_meta)`, exit 0
4. `cli_config.truncate_diff(diff)` (50k default) → construct `ContextBus(git_diff, modified_files, metadata={repo_root, diff})`
5. `cli_config.load_config(repo_root)` — root config, for the credential check
6. **F1** `ProductUnderstandingAgent(build_llm_client(load_config(repo_root, agent="product_understanding"))).execute(context)`
   → loads `codebase-map.json` → `CodebaseMap.trace_dependencies` (**depth 2 for the score, depth 1 for the prompt payload** — [ADR 0121](../../../decisions/0121-the-prompt-payload-is-the-one-hop-neighbourhood-the-blast-radius-score-stays-two-hop.md)), `get_relevant_{endpoints,entities,edges}` (edges nearest-first, capped at 400), `compute_degrees`, `get_keystones` → `ProductRules.extract_rules_for_files` → writes `context.product_understanding` **incl. the deterministic `BlastRadiusScore`**
7. **F2** `IncidentLearningAgent().execute(context)` — no LLM: globs `<repo>/incidents/*.md`, parses frontmatter, matches by exact path, basename, and one graph hop (`graph_neighbor`, ADR 0125 — degrade: missing/edge-less map contributes nothing) → for matched postmortems naming a provider, one bounded `query_observability` enrichment (ADR 0124; failure → blind spot) → `context.past_incidents`
8. `--dry-run` → print files + incident titles, exit 0 (**still no LLM call**)
9. `cli_config.config_has_credentials(config)` false → error, exit 1
10. `instrumentation.start_run_record(tenant_id="local", repo, pr_number, action="impact")` → `runs` row + JSONL start
11. **F3** `ChangeImpactAnalysisAgent(client, detection_mode).execute(context)` → prompt files if present → `LLMClient.call(system, user)` → narrative → `format_deterministic_section(score, blind_spots)` appended → `context.change_impact_report`
12. `_write_report(report, args.output, repo_root)`
13. `instrumentation.finish_run_record(run_id, status, context, report)` → JSONL complete + `runs` update + `context_snapshots` row

**Failure edge:** any exception between 10 and 12 → `finish_run_record(status="failed", error=...)`, then re-raise.

---

## R2 — `agent-cli correct` (safeguard patch, no gate) — retired

**Retired by [ADR 0180](../../../decisions/0180-agent-cli-correct-is-retired-the-code-correction-skill-plus-the-code-correction-patch-flow-is-the-only-safeguard-patch-path.md)
(spec phase-b/52, 2026-09-20).** The command, `CodeCorrectionAgent`, `_patch_approval_sink` and the
`code_correction_pr` merge gate are deleted; the safeguard patch is written by the `code-correction`
skill's own session and applied by `agent-cli apply-patch` (R3 below is the approval side).
`derive_pipeline_stages` keeps its `correct` branch so historical runs still render.

---

## R3 — Pre-apply HITL gate (`code_correction_patch`) ✅

The flow deliberately **stops mid-feature** and resumes inside the web app.

1–4. *Retired producer.* The opt-in `--require-patch-approval` sink (`_patch_approval_sink` →
   `db.create_patch_approval`) went with `cmd_correct` (ADR 0180). `create_patch_approval` currently
   has **no production caller** — the skill's own submit step that ADR 0180 §Decision 4 names is not
   yet wired (see the phase-b/52 implementation log). The consumer side below is unchanged.
5. Human opens `/approvals` (or `GET /api/approvals?status=pending`)
6. **Approve** → `api.py::approve_approval` → type is `code_correction_patch` → `_approve_patch_approval`:
   - **No server-side apply** (unit R19, ADR 0153 §4) — `update_approval_patch_data` sets
     `patch_data.ready_for_developer = true` → `db.resolve_approval(status="approved")`. No
     subprocess, no chained PR-merge approval; the Tech Lead's own Claude Code applies
     the patch, runs the test command, and opens the PR (ADR 0152 §5)
7. **Reject** → reason required → no branch/PR exists yet, so nothing to close on GitHub → `resolve_approval(status="rejected", reason)` → `record_run_complete(status="rejected")`
8. Second gate (`feature_build_pr` — **historical rows only; no path creates one since [ADR 0230](../../../decisions/0230-the-app-holds-no-merge-decision-release-readiness-reviews-every-pr-against-the-request-and-a-person-closes.md)** — and any other bare-`pr_url` gate; `code_correction_pr` was retired by ADR 0180): approving
   resolves the approval `approved` and makes **no GitHub call** — our servers never merge (ADR 0153
   §4); the merge happens in GitHub under the customer's own branch rules. Rejecting posts a blocking
   comment through `_helpers._github_pr_write` (GitHub REST, comment-only — the `merge` branch is gone
   — the org's App installation token via `git_credentials.resolve_git_credential`;
   [ADR 0013](../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md))

**Invariant:** an approval must be `pending` — otherwise `ValueError` → HTTP 409 (approve) / 400 (reject); missing → `LookupError` → 404; GitHub write failure → `RuntimeError` → 502.

---

## R4 — Feature request → draft PR (`plan` then `build`) ✅

0. **Unit D13 (ADR 0103 §2/§3, spec phase-d/22 `tasks/02`):** on the **human-invoked** path (`--request` / `--request-file`) `cmd_plan` **requires `--packet-id`** and runs `require_admitted_packet(packet_id, expected_type="feature_intent")` before any LLM client or run record — fail-closed exactly as `cmd_build` (exit 1, four-part diagnostic, no `runs` row). Optional `--dossier-id` ⇒ also admits the dossier's whole ratified set and the packets below are `subject_type='dossier'`. There is no un-admitted path: the `--from-ticket` ingress exemption (ADR 0103 §3) was retired with the ticket chain ([ADR 0226](../../../decisions/0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md)); the only other request source is `--phase design`, admitted on its signed Analysis `feature_spec`.
1. `cmd_plan` → `ContextBus(feature_request=...)` → **F1** Product Understanding → **F2** `IncidentLearningAgent` → **F5** `FeaturePlanningAgent`. **F2 on this path is new ([ADR 0122](../../../decisions/0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md) §5)**. No LLM and no client: the agent is deterministic, and an absent `<repo>/incidents/` yields an empty list. F5's prompt gains a `{{PAST_INCIDENTS}}` section in its **stable half**, between the PU context and the feature request, so the clarifying-round prefix cache ([ADR 0117](../../../decisions/0117-prompt-prefixes-are-ordered-static-first-and-fireworks-requests-carry-a-session-affinity-key.md) §3) survives
2. `status == "needs_clarification"` → questions printed, **loop stops**; answers come back via `metadata["clarifying_answers"]`. **Headless / no `--dossier-id`: unchanged** — questions to stdout, run ends `pending_clarification`, exit 0. **Under `--dossier-id` (unit D16, [ADR 0108](../../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md)):** see R4c
2c. **R4c — the clarifying question is a routed gate (unit D16, [ADR 0108](../../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md), spec phase-d/25):** `FeaturePlanningAgent` tags each question `[persona|kind]` (unit U16, [ADR 0197](../../../decisions/0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md) — persona is one of `agent_monitoring.personas.GATE_QUESTION_PERSONAS`, kind one of `QUESTION_KIND_OWNERS`, either degrading to unset on a model slip, never dropping the question); `cmd_plan`/`cmd_level_2` (`stage="plan"`/`"level-2"`) opens **one `planning_question` approval per distinct persona present**, each carrying only that persona's questions, the round number, and the stashed replay argv on `patch_data`. Assignee = the ratified persona's `dossiers.claims_json` claim → else a `level_1_decision`-eligible signer → else unassigned (org-admin substitute) — the same fallback `_maybe_open_closing_gate` runs. A human resolves it in the Inbox: `approve` with an `answers` payload (**422 without one**), or `approve_with_conditions`, or `reject` (the reason becomes the answer of record), or `hold`, or `kill` (abandons the run); **`recycle` is refused (422)**. When the **last** pending `planning_question` on the run resolves, `_maybe_resume_planning` checks the stashed argv for `--repo-connection-id` (unit R19 tasks/05, VD11) — **absent** (a pre-R19 stash naming only a local `--repo-path`) sets the triggering approval's `reason` and enqueues nothing, never replaying against `/app`; **present** writes the merged Q&A to a fresh scratch dir (`tempfile.mkdtemp(prefix="clarifying-answers-")`, not the ephemeral repo clone `cmd_plan`'s own `per_run_checkout` will delete on exit) and **re-enqueues `agent-cli plan … --clarifying-answers <file>` as a new job** — the orchestrator never suspends a live process. Rounds are surfaced, never capped (VD8). **Unit U16 widening:** before any gate opens, a question whose persona AND kind are both present is validated as `(stage, persona, kind)` against `agent_monitoring.personas.GATE_QUESTION_ROUTING[stage]` — a triple the row does not admit raises `422` before any approval row is created. A resolved row with **no** stashed replay action/argv is a legitimate shape (a producer with no re-run path) — it contributes answers to the drain but `_maybe_resume_planning` enqueues nothing unless at least one resolved row on the run *did* stash a replay; the local-`--repo-path` refusal is unchanged. Every `approve`/`reject` also appends one deterministic entry to the dossier's Feature Brief (`_append_gate_question_brief`, joining the U15 append mechanism, never a parallel ledger). **Dossier-scoped coordination ([ADR 0177](../../../decisions/0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md) §3):** an opened question whose normalized text matches an open `planning_question` of the same dossier is linked (`patch_data.duplicates_approval_id`), answering one auto-resolves its duplicates (`resolved_via`), and every replay's `--clarifying-answers` file is pre-seeded from all the dossier's resolved questions. No migration — rides `approvals.patch_data`.

2d. **R4d — the Feature Brief's own decisions open at intake too (unit U19, [ADR 0206](../../../decisions/0206-the-briefs-decisions-this-feature-needs-become-routed-questions-there-is-one-question-channel.md), spec phase-b/69 `tasks/02`):** `agent_core/cli/dossier.py::_compute_and_store_required_personas`, right after it stores the drafted Feature Brief (`db.set_dossier_feature_brief`, unit U15 above), converts every `decisions_needed` item that carries both `persona` and `kind` into the question shape and calls the same one `_open_planning_question_gates(stage="intake")` every other stage uses — a lazy import inside the function body (the ADR 0131 edge), never a second opening path. `asked_by` is the run's `initiated_by` (VD9), written into `patch_data` beside `dossier_id`. Wrapped in its own `try/except Exception`: a routing mismatch or any other failure costs only that call — recorded as `intake_question_error` on the dossier's meta (`merge_dossier_meta`) — and never touches the brief already stored or the persona-set half of the same function. An item with no `persona`/`kind` tag (including every pre-U19 `for:`-shaped item) stays in the brief and opens nothing.
3. `status == "planned"` → spec plan + task file written, then **submitted through the one shared `agent_monitoring.plan_submissions.submit_plan` helper** (unit R19, [ADR 0152](../../../decisions/0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md) §3, spec phase-d/30 `tasks/07`, VD13) — **a draft `feature_spec` packet** is created (`subject_type='run'`, or `'dossier'` under `--dossier-id`) and its id is carried on the `feature_spec_build` approval (`FeatureSpecBuildApproval.feature_spec_packet_id`) — unit D11, [ADR 0101](../../../decisions/0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md). **Two shapes call the same function, never two copies:** on a hosted worker or a bare local/CI invocation (no `AGENT_PLATFORM_PAT`), `_run_feature_planning` calls `submit_plan` DB-direct with `identity=None` (an automatic trigger, ADR 0151 §3 — no persona check); on a developer's machine (`AGENT_PLATFORM_PAT` set, not itself the hosted worker) it instead (a) pre-flights the drafting-persona check via `POST /api/runtime/plan-submissions?check_only=true` **before the LLM client is constructed** — a non-owner exits 1 having spent no model call — then (b) posts the drafted plan to `POST /api/runtime/plan-submissions` via `hosted_client.post_plan_submission`; **no `monitoring_db` write happens on that path.** A failed submit on a developer's machine exits 1 and keeps the drafted `task.md` on disk — it is never spooled (Review Note 8; ADR 0044's spool is for run *reporting*, not a plan the next person depends on). Unit A7 ([ADR 0114](../../../decisions/0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)): the packet's payload additionally carries `plain_summary`/`alternatives_considered` when Feature Planning produced them (omitted otherwise); step 2's `planning_question` `patch_data.questions[]` entries may carry an optional `options` list — shape owned by [map/04](04-data-contracts.md), not restated here. Step 2's `planning_question` gate-opening (`_open_planning_question_gates`) lives in `plan_submissions.py` too — moved from `plan_build.py`, not copied — reached the same way, through `submit_plan`'s `questions` branch.
4. The **Tech Lead marks the plan ready** — the `feature_spec_build` gate is opened `persona="tech_lead"`, `assigned_to` = the dossier's Tech Lead claim → the org `tech_lead` slot → the earliest admin (`patch_data.assignee_is_substitute`) — and approving it (owner or admin, browser session only, [ADR 0151](../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) §1/§4) → `_approve_feature_spec_build_approval` **signs the packet** (the approval *is* the human signing act, mirroring `_approve_level_1_decision`) and resolves `approved`. **It queues nothing and writes no task file** ([ADR 0152](../../../decisions/0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md) §4, spec phase-d/30 `tasks/02`, 2026-09-17; it used to enqueue a hosted `agent-cli build`) — step 5 runs in the developer's own Claude Code, admitting the signed packet by id Since ADR 0245, signing §11 does this in the same act (`sign_build_gate_with_design`), and a still-pending gate is the request's `next_action` (`kind: "build"`) once the request reaches implementation.
5. `cmd_build` — **admission check first, before anything is read or any run recorded** (unit D11): `agent_core.packet_admission.require_admitted_packet(args.packet_id, expected_type="feature_spec")` fetches the packet from the hosted app (`hosted_client.get_packet`) and validates *exists · signed · right type · right org · right addressee*. **Fails closed** — missing / unsigned / wrong / **hosted app unreachable** ⇒ exit 1, a four-part diagnostic on stderr, no `runs` row. A `producer='absent'` signed packet **passes** through a separate branch (`AdmittedPacket.declared_absent`) — the human declared the step, the build proceeds, the feature reads yellow. Nothing here calls `compute_yellow`. **No override flag** (VD3). **Unit D13 (ADR 0103 §4, spec phase-d/22 `tasks/03`):** `--dossier-id` given ⇒ **in addition** `native._admit_ratified_set(dossier_id)` admits the whole ratified set **except `test_plan`** — `ux_intent` is demanded exactly when `ux_designer` is ratified, never otherwise; `test_plan` is deferred to step 7b below (its consumer is the merge gate, not this Step-0 check — circular otherwise, Review Note 4). `feature_spec` stays unconditional either way (Review Note 5)
6. `task_file_content` loaded → **F1**, **F2**, optionally **F3** for context → **F6** `FeatureBuildAgent`
7. Build produces patch + `self_check_report` → same `apply_and_propose_patch` apply/test/PR path (the step formerly numbered R2 step 11). A self-check that **raises** is non-fatal but no longer silent: `FeatureBuildResult.self_check_error` carries the exception text, the PR body reads `(self-check FAILED: …)` rather than `(self-check not run)`, and `agent-cli build` prints `Self-check DID NOT RUN: …` ([ADR 0122](../../../decisions/0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md) §4)
7a-bis. **PR link from a native build report ([ADR 0216](../../../decisions/0216-a-request-moves-through-stages-one-gate-per-stage-and-a-gate-opens-only-on-its-complete-handover.md) correction 2026-09-30):** `POST /api/runs` with a **succeeded** `build`/`feature-build` report naming a PR and a dossier (direct, or a dossier-subject packet) also sets `dossiers.pr_url` via `_helpers.derive_pr_url` (packet repo connection, else the report's `repo` matching one org connection; GitHub only) → `db.update_dossier_pr_url`, best-effort; response key `pr_link` = `"set"` or a plain reason. A person can set it with `PUT /api/dossiers/{id}/pr-url`. **Correction 2026-09-30 (b):** after either link write succeeds, `_helpers._open_next_sequence_step` runs (same idempotent call the hosted `cmd_build` makes once its PR exists), so Implementation passing opens Verification's `test_coverage` gate — carrying the native build's `build_evidence` (the lookup now matches `FEATURE_BUILD_ACTIONS`). A failure there is logged; the link stays set. **Correction 2026-09-30 (c) / [ADR 0229](../../../decisions/0229-a-request-carries-any-number-of-pr-links-and-qa-is-always-a-person.md):** a request carries **0..n PR links** (`claims_json` meta `pr_links`; `_helpers.request_pr_links` is the only reader, `_helpers.set_request_pr_links` the only writer — the ingest, `PUT …/pr-url` and the hosted `cmd_build` all **append**, an identical link is never added twice, and `dossiers.pr_url` is kept = the newest link for single-link surfaces). The ingest also keeps the report's **full text** in the run's `context_snapshots` row as `feature_build.self_check_report` (merged into any snapshot sent). Build evidence is `_helpers.request_build_evidence(conn, org_id, dossier)` — succeeded build runs of **this request** (`dossier_id`, or `packet_id` among its packets) whose repo + PR number match one of its links; a hosted `build` run naming neither keeps the org + PR-number match. The `qe-draft` job hands the QE agent the PR's own test files — `qa_engineering.changed_test_files` over the whole diff, path regex on folder or file name — as a separate prompt section.
7a. **Unit D13 (VD9), superseded by unit U17 ([ADR 0200](../../../decisions/0200-the-test-plan-is-drafted-by-a-seventh-agent-the-qe-agent-never-by-a-regex.md)/[0201](../../../decisions/0201-a-failed-qe-derivation-fails-open-with-a-visible-marker-and-auto-coverage-never-approves-a-model-drafted-test-plan.md)), moved out of `cmd_build` by unit U18 ([ADR 0202](../../../decisions/0202-the-test-plan-is-drafted-by-a-hosted-job-when-a-builds-pr-is-reported-never-inside-the-developers-build-command.md), 2026-09-24):** `cmd_build` itself no longer drafts. When `POST /api/runs` ingests a **succeeded** `build`/`feature-build` report naming a PR, and the reporting dossier ratifies `qa_test_owner`, `agent_monitoring.api._helpers.enqueue_qe_draft_job` queues one hosted `qe-draft` job (`_app.py::api_ingest_run`). `agent_core.cli.qe_draft.cmd_qe_draft` resolves the dossier's ratified `repo_handoff` connection, fetches the PR diff via the GitHub API (its own per-run clone + credential, not the developer's), and calls `agents/qa_engineering.py::QeAgent.draft` — one class-D LLM call over the admitted feature-spec payload, the PR diff, the dossier's Feature Brief, and a deterministic `git ls-files`-derived test-layout listing. On success it writes/supersedes one `test_plan` packet (`producer='agent'`, `produced_by='qe'`, `status='draft'`, every case naming the spec section or acceptance criterion it tests, stashing `_recycle_action='qe-draft'`/`_recycle_argv` for R19) and appends one entry to the dossier's Feature Brief — skipped if a `draft`/`signed` `test_plan` for the dossier already exists, so a sign-then-re-run never stacks drafts. On any refusal before the draft call (no matching repo connection, no signed `feature_spec`, no GitHub credential) or a raised `QeDraftError` from the call itself, it writes **no** packet and finishes the job's own run `failed` with an `error` string — never blocks the report, never a silent regex fallback; step 7b's admission check is the unconditional backstop
7a2. **Unit U20 (ADR 0207 §1/§3/§4, spec phase-b/70 `tasks/01`, 2026-09-24) — the "VyomGrid ·
QA sign-off" GitHub check, opened by the same `qe-draft` job right after 7a, on success or
failure alike:** `agent_core.cli.qe_draft._open_qa_check` runs only when the dossier ratifies
`qa_test_owner` (the same read 7a uses). It resolves the ratified `repo_handoff` connection
again, mints a token, reads the PR's **current** head sha (`github_api.get_pull_request`), and
opens the check `in_progress` (`github_api.create_check_run`, name `github_api.QA_CHECK_NAME`
== `"VyomGrid · QA sign-off"`, summary = the draft's `plain_summary` on success or the caught
exception text on failure), storing the run id in the dossier's meta
(`merge_dossier_meta(..., {"qa_check_runs": {"<owner>/<repo>#<pr>": id}})`). **A required check
that is never posted blocks the PR forever, so this never depends on the draft's own
outcome** — every failure here, including `github_api.GitHubPermissionMissing` on a `403`
(the installation has not accepted `Checks: write`), is caught and written to
`{"qa_check_error": "<text>"}` on the dossier's meta instead of raised; `cmd_qe_draft`'s own
exit code is never affected. **Closed** by a small hosted `qa-check` job, never inline (ADR
0059): `agent_monitoring.api._app.py::api_sign_packet` enqueues `outcome="success"` right after
signing a dossier's `test_plan` packet — and so does `_helpers._approve_dossier_gate` when a
`test_coverage` gate is approved and it signs the dossier's current, still-unsigned `test_plan` as
the approver (ADR 0207 2026-10-03 note) — and
`agent_monitoring.api._helpers.resolve_approval_decision` enqueues `outcome="action_required"`
(carrying the reason) when a dossier's `test_coverage` gate is rejected, killed or recycled —
both via `_helpers.enqueue_qa_check_job` (dedupes on `--dossier-id`+`--outcome` among queued
jobs, shaped like `enqueue_qe_draft_job`), both wrapped in `try/except` so a failure here never
fails the sign or the decision. `agent_core.cli.qa_check.cmd_qa_check` reads `qa_check_runs`
from the dossier's meta and, for each PR, fetches the **current** head sha and completes the
check via `github_api.update_check_run` — which re-creates the run on a new head by itself
(a check run is pinned to one commit; a push after signing leaves the new head unchecked by
design, ADR 0207 §1). A `403` while closing marks the `qa-check` job's own run `failed` with
the permission text. §10 of the dossier read (`_helpers.dossier_section_artifacts`) surfaces
`qa_check_error` next to the test plan when present. No migration; no new route.

7b. **Removed 2026-09-30 ([ADR 0230](../../../decisions/0230-the-app-holds-no-merge-decision-release-readiness-reviews-every-pr-against-the-request-and-a-person-closes.md) §7):** the QA merge-gate admission (`_admit_ratified_set(..., only_types=("test_plan",))` before `feature_build_pr`, ADR 0103 §4) is gone with the merge gate (the `only_types` parameter is deleted). QA's guarantee is Verification: its must-exist is the test plan and its gate is QA's `test_coverage` sign-off. After the link write, `cmd_build` records the PR number on its run (`db.set_run_pr_number`) and stamps the run with `--dossier-id`, so the deploy-check and `request_build_evidence` read a hosted build the native way.
7c. **The UI review gate — unit D17 ([ADR 0109](../../../decisions/0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md) §3/§4, spec phase-d/26 `tasks/02`):** the **second** conditional pre-merge step, composed right after 7b. When `ux_designer` is ratified **and** any changed path in `result.patch` matches the frozen `agent_core.ui_touching` rule (UI suffixes + conventional UI directory segments — deterministic, no LLM, over-inclusive by design), `cmd_build` opens a **`ui_review`** approval (`db.create_ui_review_approval`; persona `ux_designer`, assigned from `claims_json`, `patch_data = {dossier_id, pr_url, matched_paths}`), notifies, and returns exit 1 **without** creating `feature_build_pr` — the refusal names the draft PR, the owed persona and its assignment. **Neither 7b nor 7c lets `feature_build_pr` be created while the other is unmet.** Then: approving `ui_review` (`_approve_ui_review` on `POST /api/approvals/{id}/approve`, gated by `_require_ui_review_approver` — the dossier's `ux_designer` slot or an org-admin substitute) passes Implementation and calls `_open_next_sequence_step` — **no merge gate since [ADR 0230](../../../decisions/0230-the-app-holds-no-merge-decision-release-readiness-reviews-every-pr-against-the-request-and-a-person-closes.md)**; rejecting/killing (`_reject_ui_review`) creates none, leaves the PR draft, and posts the reason as an ADR 0013 blocker via `_post_pr_rejection_blocker` (the one poster, shared with `reject_approval`'s generic path). No `--dossier-id` ⇒ 7a/7c skipped, no approval created, exit 0 ([ADR 0230](../../../decisions/0230-the-app-holds-no-merge-decision-release-readiness-reviews-every-pr-against-the-request-and-a-person-closes.md): the headless path no longer creates `feature_build_pr`)
8. `context.feature_build: FeatureBuildResult` → `finish_run_record`

**R4b — Level-2, the per-repo planning session (unit D13, ADR 0103 §5, spec phase-d/22 `tasks/04`):**
`_approve_level_1_decision` (R15 below), after cutting each newly-signed `repo_handoff` packet, enqueues one `agent-cli level-2 --handoff-packet-id <id> --repo-connection-id <repo>` job per repo — no `--repo-path` (unit R19 tasks/05, VD11) — a repo skipped because its hand-off already existed enqueues nothing (a re-approve creates zero additional packets and zero additional jobs). `cmd_level_2`: `require_admitted_packet(handoff_id, expected_type="repo_handoff", repo_connection_id=<this repo>)` — keyed on the connection, so repo A refuses repo B's packet (`wrong_addressee`) — then, with no `--repo-path` given, clones the connection's repo through `agent_core/cli/_clone.py::per_run_checkout(admitted.packet["tenant_id"], repo_connection_id)` (never `/app`, deleted on exit — **unit R22, [ADR 0193](../../../decisions/0193-the-per-connection-clone-cache-git-objects-may-rest-for-24-hours-an-adr-0015-amendment.md):** the checkout is cloned from the connection's cache mirror, hit/miss/refresh/fallback, objects at rest ≤24 h, never a credential, any failure falls back to the fresh clone) — then runs **F2** Incident Learning and plans (via the shared `_run_feature_planning` helper R4 step 3–4 also calls) against the hand-off's `slice`/`seam_contracts`, not the whole feature description, and writes **that repo's own** `draft` `feature_spec` (`repo_connection_ids=[<repo>]`). **Unit U40 ([ADR 0221](../../../decisions/0221-the-corner-pop-up-is-a-requests-only-action-surface-hosted-planning-runs-analysis-first-and-every-request-refusal-is-worded-in-the-readers-register.md) §2, 2026-09-28):** this is now the **Analysis** run (`planning_phase="analysis"`) — the packet carries real `acceptance_criteria` and opens **no** gate; ratifying §12 enqueues the Design run on the same repo, whose submission opens the `feature_spec_build` gate a human signs — the per-repo build then admits it through R4 step 5 unchanged, no new branch. Also runnable directly with an explicit `--repo-path` (ADR 0031 — a command, not a skill-only path, VD10). **Unit U44 (spec phase-b/87 `tasks/02`, [ADR 0238](../../../decisions/0238-every-planning-run-reads-the-runtime-context-bundle-which-gains-repo-docs-session-digests-answers-and-learnings.md)):** before Product Understanding, the Analysis (`level-2`) and Design (`plan --phase design`) runs both do **load run inputs** — `agent_core/cli/run_inputs.load_run_inputs` reads the bundle once (a hosted worker in-process, a developer over HTTP), writes the capped profile and the dossier's digests into the clone, and the run's `context_manifest` rides the `feature_spec` packet; a failed load fails the run (`dossier meta run_inputs_error`) before any model call. **Spec phase-b/96 session B ([ADR 0261](../../../decisions/0261-a-planning-run-reads-the-repo-docs-pages-that-fit-the-request-whole-chosen-from-a-table-of-contents.md)):** both runs (and a local `plan`) then **choose repo-docs pages** — `plan_build._prepare_repo_docs_choice` starts from the request's saved `repo_docs_choices` row (DB-direct path with a request; a gone key is dropped) or else from `run_inputs.rule_choice` (fixed pages, block folder pages, one link step) and fills the 100,000-character slot with whole pages; with no saved row, `FeaturePlanningAgent` makes **one pick call** (low effort, 8000 tokens) over the table of contents of every repo of the product, and any fault in it fails the run like a failed load (`Choosing repo-docs pages failed: …`, `run_inputs_error`); chosen pages that do not fit go whole to the reading pass (notes ≤ 3,000 characters per part); the plan is called; a `## Pages still needed` list fetches those pages and calls the plan **once more at most**; then `_save_repo_docs_choice` upserts the final choice (after a questions reply too). With no repo-docs pages there is no pick and no row. **Spec phase-b/92 `tasks/01` ([ADR 0252](../../../decisions/0252-design-ends-with-an-evidence-page-claude-code-checks-it-against-the-code-in-a-local-mode-a-and-reports-back-one-way.md) §1):** the Design run ends with a separate **evidence step** — after a Format B reply parses, `plan_build._run_feature_planning` calls `agent_core/evidence_page.draft_evidence_page` (same `feature_planning` client; the Design prompt and `_parse_plan_output` are unchanged), which reads every brain section 01–12 and every repo-docs page from the bundle in calls of at most `READING_PASS_CHUNK_CHARS` (an item is split at line boundaries only when it alone exceeds that, never cut) and keeps only verbatim quotes; the result rides the `feature_spec` payload as `evidence`. Since [ADR 0259](../../../decisions/0259-the-evidence-page-keeps-every-good-batch-retries-a-failed-one-and-spends-the-design-runs-remaining-time.md) a failed batch is retried once (≥ 300 s left) and never discards the others (`partial`); only a page with no batch read is `failed`; the plan is still submitted. Every evidence HTTP attempt waits `min(1200 s, time left before run start + 3,300 s)` through `models/client.read_timeout` (run start = `args.run_started`, set at the top of `cmd_plan`), and a batch is not started with < 120 s left. The job prints `design: <s> s` and `evidence: <status>, <n> items, <calls> calls, <s> s` (plus `— <error>` on `partial`/`failed`); the Design job's limit is `DESIGN_TIMEOUT_SECONDS` (3600, defined in `agent_core/evidence_page.py`, imported by `_helpers.py`)

**Native (plugin) variant:** `agent-cli plan-context` emits the same context as JSON with **no LLM
call**; the calling Claude Code session does the reasoning and calls `agent-cli apply-patch`. This
is the whole point of [ADR 0008](../../../decisions/0008-local-first-distribution-via-claude-code-plugin.md) — no nested `claude` subprocess.

---

## R5 — Native skill invocation (plugin path) ✅

1. User asks something matching a `SKILL.md` `description` → Claude Code loads that skill
2. Skill runs a **deterministic** helper: `agent-cli context --local|--base|--pr … --output x.json`
   (git + `codebase-map.json` + `product-rules.md` only — no LLM, no network)
2a. **R5a — the mid-task runtime-context read (unit R19, [ADR 0152](../../../decisions/0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md) §1, spec phase-d/30 `tasks/06`):** given `--repo-connection-id` (and optionally `--dossier-id`) **and** `AGENT_PLATFORM_PAT` set, `context`/`plan-context` call `agent_core.hosted_client.get_runtime_context` → `GET /api/runtime/context` → `agent_monitoring.runtime_context.build_runtime_context`, composed entirely from the reads the SPA's product/dossier screens already use (`db.get_repo_connection`, `db.get_or_create_org_product_profile`, `db.get_baseline_sections`, `db.list_product_blocks`, `db.list_seams_with_consumers`, `db.list_block_realizations`, and for a dossier `db.get_dossier` + `_helpers.dossier_required_personas` + `db.list_packets`). The returned `repo.repo_profile` materializes to `.sdlc-agent/AGENTS.md` in `--repo-path` — the ADR 0096 folder, appended once to `.git/info/exclude` so it never shows in `git status` — and `product`/`blocks` fold into `context`'s `product_sections`/`blocks` keys (same names on `plan-context`, alongside its existing `product_rules_full`). Either flag absent, or the PAT unset, and both commands behave exactly as before (no HTTP call at all). **Unit U15 (2026-09-23, spec phase-b/65 `tasks/03`, [ADR 0196](../../../decisions/0196-the-feature-brief-is-rendered-versioned-and-pinned-never-signed-never-blocking.md) §3):** with `--dossier-id`, the bundle's `dossier` half additionally carries `feature_brief` (verbatim `db.get_dossier_feature_brief`) and `feature_brief_log` (`_helpers._compose_feature_brief_log`, a read-time join of the brief's `appends[]`, `db.list_dossier_learnings` and resolved gate approvals), and `context_version` gains a `["feature_brief", dossier_id, version]` item only when a brief exists; the no-`dossier_id` bundle is unchanged **Unit U44 (spec phase-b/87 `tasks/04`):** when the bundle is returned, both commands also call `run_inputs.render_run_inputs(bundle, phase="plan-context", source="api")` and add `repo_docs`, `repo_docs_pages`, `feature_brief`, `intake_answers`, `dossier_learnings`, `session_digests`, `context_version`, `context_manifest` — the same slice and caps as a hosted run; no bundle, no new keys **ADR 0247 (2026-10-02):** the bundle also returns `build_commands` (the mirrored `CLAUDE.md`/`AGENTS.md` + the command pages they name) and `dossier.gate_conditions`; `render_run_inputs` puts both in prompt slots and sends any text past a cap to `slots["OVERFLOW"]`, which `FeaturePlanningAgent._read_overflow` reads in 20,000-character parts (one call each) before the main call. `plan-context`/`context` output is unchanged.
3. The **calling session** reads the JSON and does the reasoning itself, with the whole conversation in context
4. Code-changing skills end at `agent-cli apply-patch`, which applies on a branch and runs tests

**R5b — the natively-drafted plan submits, and `feature-build` pulls ready work (unit R19,
[ADR 0152](../../../decisions/0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md) §3/§5, spec phase-d/30 `tasks/07`):**
(**Retired in plugin 0.7.0, spec phase-b/93 — Design is hosted only; this path remains for older plugins.**) the `feature-planning` skill wrote its Spec Plan/Task File itself (native reasoning, no
`agent-cli plan` subprocess) — the in-chat confirmation of that draft **stops being the
approval** (ADR 0107 §3). Once the user confirms, the skill calls `agent-cli submit-plan
--spec-file … --task-file … --summary … --submission-key … --dossier-id …`, which requires
`AGENT_PLATFORM_PAT` (no local-database fallback — a plan drafted in chat has nowhere else
to land) and **`--dossier-id`** (2026-09-18: a natively drafted plan has no run record of
its own, so the dossier is the only subject this path can name; it used to be optional and
a submission without it reached `packets.subject_id`, NOT NULL, as an opaque server error)
and posts straight to `POST /api/runtime/plan-submissions` via
`hosted_client.post_plan_submission` (spec phase-b/89 VD11, 2026-10-01: the spec file's
`## Acceptance Criteria` and `## Risks` are read by `feature_planning.parse_criteria_and_risks`,
the hosted reply's own parser, and sent as `feature_spec.acceptance_criteria` / `.risks`),
the same route and the same `submit_plan` helper R4
step 3 uses. The `feature-build` skill starts its Step 0 with `agent-cli ready-work` →
`GET /api/runtime/ready-work` → `plan_submissions.ready_work` instead of asking the user
for a packet id: `ready` items are picked up and admitted as usual (R4 step 5); `sent_back`
items are relayed with their reason and revised in the web app (plugin 0.7.0; older plugins offered `feature-planning`'s
`--supersedes-packet-id` (posted as `supersedes_packet_id` on the next submission, which
supersedes the old packet and withdraws its approval — `pending` or `rejected`, never an
already-`approved` one). Neither skill reads or branches on the dossier's work kind
(ADR 0107 §4). **Unit U15 (2026-09-23, spec phase-b/65 `tasks/03`, [ADR 0195](../../../decisions/0195-the-feature-brief-accumulates-by-same-call-appends-and-read-time-composition-it-joins-the-u12-and-u13-ledgers-never-duplicates-them.md) §1):** `plan_submissions.submit_plan`, inside the branch that creates the `feature_spec` packet, appends one best-effort, same-call entry to the dossier's feature brief (`db.append_dossier_feature_brief` — prose from the packet's own `summary`/open `decisions_required` rows, plus `repo_connection_id` for a level-2 submission); a repeat with the same `submission_key` returns via `_existing_submission` before this branch runs, so it never appends twice. No new model call.

**Asking mid-build (unit U19, [ADR 0204](../../../decisions/0204-questions-are-asked-when-the-work-needs-them-from-any-stage-to-any-stakeholder-and-only-a-blocking-question-pauses-its-work.md) §3).** When a product or business answer changes what `feature-build` writes next, it writes a questions file (options, one recommended, and per option `flow`/`users`/`trade_off` when it changes a 3+ step flow — spec phase-b/98) and runs `agent-cli ask --questions-file` → `POST /api/runtime/questions` → `_open_planning_question_gates` (stage `build`; routing check, dedup, assignment chain, `asked_by` on `patch_data`). Every question blocks (ADR 0218 §6). The answer returns through `ready-work`'s `answered_questions` at the next session — nothing polls.

**Local Mode A, server half (spec phase-b/93 session A, [ADR 0252](../../../decisions/0252-design-ends-with-an-evidence-page-claude-code-checks-it-against-the-code-in-a-local-mode-a-and-reports-back-one-way.md) §5/§7).** Built 2026-10-04; the skill that calls it is session B (`tasks/03`, not built).
```
ready-work → asked_pending (caller's open questions, who holds each) — one read, no poll
admit-packet --packet-id P --expected-type feature_spec --approval-id A
   → admission (unchanged, fails closed) → .sdlc-agent/work/P.md (kept if it exists)
report-run --action feature-build --dossier-id D --build-record rec.json
   → POST /api/runs → context_snapshots.feature_build.build_record
   → close: _assemble_decision_record.build_records → digest "### Build record — <repo>"
```
Nothing goes back to Claude Code after the report; no gate reads the record (ADR 0227).

**Contract:** the JSON shape of `context` / `plan-context` / `apply-patch` is public API for every
installed plugin copy. Change it and old installs break silently.

---

## R6 — Hosted webhook path ⚠️

**Two handler classes, three trigger roles — this is the "receiver" half only (unit R1). The
"reach the org's cloud" half is Track C / [ADR 0057](../../../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)
+ [ADR 0061](../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md)
(units R6–R10, specs `phase-b/21`–`25`). The read/propose flows are **§R12** below — R12a
(Infrastructure read) is built.**

The three cloud entry points (`adapters/{azure_functions,gcp_functions,aws_lambda}.py`) are thin
request/response shims. Each unwraps the provider request and calls one shared handler. **Deploy
shape (unit R1 / [ADR 0058](../../../decisions/0058-the-webhook-receiver-packages-as-one-function-per-cloud-with-multiple-routes.md)):**
one function per cloud, `POST /github-webhook` as its route on all three entry points — see F11,
map/01 (the ADO `/ado-webhook` route and its `plan --from-ticket` worker path were retired, [ADR 0226](../../../decisions/0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md)). **Full per-trigger contract
(auth, filter predicate, resolution key, job
argv): [`map/05` §6.1 Adapter / trigger contract](05-surface-map.md#61-adapter--trigger-contract).**
The summary:

| Trigger | Handler | Auth | Resolved by | Enqueues | Runtime flow |
|---|---|---|---|---|---|
| GitHub PR `opened`/`synchronize`/`reopened` | `GitHubWebhookHandler` | GitHub HMAC `X-Hub-Signature-256` | repo full-name / installation id (`TenantRegistry`, in-memory) | `impact-pr` job | ↓ (below) |
| GitHub `push` to a branch | `GitHubWebhookHandler._handle_push` | same | *(deferred to worker)* — enqueues under `_webhook` sentinel | one `reindex-push` fan-out job → per-connection `onboard-repo` reindex **for a `hosted` connection**; for a `local` connection (default, unit X3 / ADR 0070 §4) no job — `onboarding_state.awaiting_runtime=true` instead, surfaced by `GET .../onboarding` | R8 reindex |

Both call `adapters/_webhook_queue.py::enqueue_webhook_job` (unit R3 / [ADR 0059](../../../decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md)).
When `AGENT_PLATFORM_API_URL` / `AGENT_PLATFORM_PAT` are set (catcher standalone in a customer's
cloud) that is **one `POST /api/jobs` to the hosted API**, bearer PAT, no DB
([ADR 0060](../../../decisions/0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md),
phase-b/19 `tasks/02`); unset ⇒ a local `orchestrator.enqueue_job` write.

**PR path, after the enqueue** (runs out-of-request in the job worker, [ADR 0026](../../../decisions/0026-github-pr-webhook-enqueues-instead-of-running-inline.md)):

1. Worker dispatches `agent-cli impact-pr --tenant-id … --repo-full-name … --pr …`
2. `pipeline.run_model_b_pr_pipeline(...)` → `prepare_tenant_artifacts` (tenant via `TenantRegistry`, `fetch_artifact` pulls that tenant's `codebase-map.json` / rules)
3. `build_context_from_pr(...)` → `ContextBus` → `run_change_impact_pipeline(...)` → F1 → F2 → F3
4. **Unit R11 / [ADR 0064](../../../decisions/0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md):** the pipeline returns the assessment; `cli.cmd_impact_pr` opens a pending **`pr_review`** `approvals` row (unassigned) and completes the run `success` — **no PR comment yet**
5. A member approves/rejects it in the dashboard inbox → `_approve_pr_review` / the reject handler enqueue `agent-cli impact-pr-publish --decision {approve,reject}` → `pipeline.run_model_b_pr_publish` posts **one** sticky comment via `integrations/github_api.py` / `github_app.py` (App JWT → installation token): approve = the assessment; reject = the [ADR 0013](../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md) blocking comment + reason. Advisory — no Check Run, no merge block ([ADR 0012](../../../decisions/0012-hosted-webhook-path-gets-a-dashboard-hitl-gate.md) is satisfied by ADR 0064)

**Request path is bounded (unit R3 / ADR 0059, 2026-08-30):** every handler does
authenticate → filter → resolve tenant in-memory → one `enqueue_webhook_job` call. All
enrichment I/O runs in the worker — the push→`repo_connections` lookup + fan-out in `agent-cli reindex-push`. An enrichment failure
fails that job with captured stderr; no new `jobs` status.

---

## R7 — Job queue ⚠️

1. `agent-cli enqueue <action> -- <argv…>` → `orchestrator.enqueue_job` → `db.create_job(action, args_json={"argv": [...]}, priority, timeout_seconds)` → status `queued`
2. `agent-cli worker` → `JobWorkerPool.run_forever` (or `start()` in `agent-cli serve`) → **`db.fail_orphaned_jobs` once** (rows left `running`/`cancel_requested` by a previous process → `failed`, never requeued; any `repo_connections.onboarding_state` still `running` → `failed` with a Re-scan hint, 2026-09-15; any run still `running` whose job has ended (`failed`/`cancelled`/`timed_out`, joined `jobs.run_id = runs.run_id`) and that has no live job and no pending approval → `failed` with the job's error, 2026-10-03 — a run with no job (native, `POST /api/runs`) is never touched; assumes one pool per DB — 2026-09-13) → `_dispatch_loop` → `db.claim_next_job` (respects `AGENT_ORCHESTRATOR_MAX_WORKERS`, `MAX_PER_TENANT`)
3. `_run_job` → `shlex.split(AGENT_ORCHESTRATOR_CLI_COMMAND) + [action] + argv` → `subprocess.Popen` → `db.set_job_pid`
4. Exit 0 → `db.complete_job(status="succeeded")`; non-zero → `failed` + stderr captured; timeout → `_terminate_process`
5. `pause`/`resume` act on **queued** jobs; `cancel` also terminates a **running** one by pid
6. `retry_with_backoff` wraps transient external calls

**Note:** R6's three handlers now all call `enqueue_job` (ADRs 0024/0026); `SchedulerLoop` and
`agent-cli enqueue` also submit. What is *not* auto-submitted: Model A CI results and the
customer-driven triggers (A1/A2).

---

## R8 — Docs↔code bridge ✅

1. **Stop hook** `scripts/hooks/docs_bridge_refresh.py` → `docs_bridge.build_index(repo_root, DEFAULT_DOC_ROOTS)`
   → `parse_sections` (heading + line span) → `resolve_file_mentions` (frontmatter `files:` + literal paths validated against `codebase-map.json`) → `.agent-docs-bridge.db`
   - **`EXCLUDED_DOC_DIRS = ("archive",)`** — nothing under `docs/archive/` is indexed, so the hook
     can never name superseded material as a reconcile target
     ([ADR 0066](../../../decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md))
   - **Prunes** rows whose `doc_path` no longer exists (rows are otherwise only replaced per-doc, so
     a moved or deleted doc lingered forever); `build_index` returns `docs_pruned` alongside
     `docs_indexed` / `sections_indexed` / `mentions_indexed`
2. **PostToolUse hook** `scripts/hooks/docs_sync_nudge.py` → `docs_relevant_to_files({edited files})` → prints the governing doc sections
3. That printed list **is the reconcile set** for the `/tech-change` loop ([../guardrails.md](../guardrails.md) A4)

## R8b — Spec-status rollup ✅

1. **Stop hook** `scripts/spec_status_rollup.py --write` (stdlib only, no repo imports) parses the
   `**Status:**` line of every `docs/constitution/specs/*/*/spec-plan.md`
2. Regenerates, between `<!-- BEGIN/END GENERATED: spec-status -->` markers: `specs/README.md`'s
   status columns, `status/not-built.md`, `roadmap/unit-catalog.md`'s unit table, `CLAUDE.md` §8.
   The per-spec `tests N` field accepts the before/after form `tests 189 → 212` (last number
   wins); the single **test baseline** figure in §8 is the highest verified `N passed` found in
   any `docs/status/*-implementation-log.md` (the Status-line `tests` field is too sparse to rely
   on — most specs never carried one)
2b. Regenerates `architecture/09-architecture-decisions.md`'s ADR table between
   `<!-- BEGIN/END GENERATED: adr-index -->` markers — **a second authored source**: each ADR's own
   `# NNNN. Title` heading and `**Status:**` line (`render_adrs`, `DECISIONS`).
   Sibling links inside an ADR Status line (a bare `0030-slug.md` target) are rewritten to point at
   `../decisions/` because the table renders one directory across from where they were authored
3. Regenerates the newest-first **entry index** (`<!-- BEGIN/END GENERATED: log-index -->`, with
   per-entry line ranges) at the top of every `docs/status/*-implementation-log.md` and
   `direction-wedge.md` — additive only, no entry is moved or deleted (guardrail N12)
4. `--check` exits non-zero on drift; `--migrate` was the one-off seeding pass.
   **The spec-plan Status line is the only authored source of build status**
   ([ADR 0051](../../../decisions/0051-derived-doc-views-are-generated-from-one-source-and-ledgers-are-indexed-not-trimmed.md));
   **each ADR's own Status line is the only authored source of the ADR index** (ADR 0066)

---

## R9 — Digest scheduler + rejection write-back ✅

1. `notify_approval_created(..., conn, org_id, approval_id)` resolves each org member's `frequency`
   for `event_type="approval"`/`channel="email"`: `"off"` → nothing recorded; `"immediate"` → sent now;
   otherwise → `db.record_notification_delivery(status="queued")` and no send yet (D4 default: digest
   for anything but approvals)
2. `agent_core/orchestrator.py::DigestScheduler` — a daemon thread started/stopped from
   `agent_monitoring/api/_app.py::create_app`'s lifespan alongside `JobWorkerPool`
   (`AGENT_DIGEST_INTERVAL_SECONDS`, default 3600) — wakes on interval → `notifications.run_digest_pass(conn)`
3. `run_digest_pass` → `db.list_queued_notification_deliveries` (join to `users`/`approvals` for email +
   label/link) → groups by `user_id` → one email per user via `email_client_from_env().send(...)` →
   `db.mark_notification_delivery_status(id, "sent"|"failed")` per bundled row — a "queued" row *is* the
   digest cursor, so no separate last-sent timestamp is needed
4. `reject_approval`'s generic (non-patch, non-dossier-gate) branch: `_github_pr_write(conn, org_id, pr_url,
   comment=<blocker text + reason + app link only>)` (GitHub REST, org App installation token) — [ADR 0013](../../../decisions/0013-rejection-pushes-back-to-the-pr-as-a-blocker.md);
   does not close the PR (a prior over-reach fixed 2026-08-24), no approve/reject link (D6)
5. `GET`/`PUT /api/me/notification-preferences` → `db.list_notification_preferences` /
   `db.upsert_notification_preference` — thin wrappers, no approval logic; surfaced as the
   `Notifications` section on the Settings screen

---

## R10 — Scheduled audit runner ⚠️

1. `db.create_schedule(name, cron, action, args_json, tenant_id, overlap_policy, timeout_seconds)` writes
   a `schedules` row (Phase 4 spec 03, task 01) — the shared trigger Case 6 (Compliance & Architecture
   Audit) and Case 7 (Infra & Messaging Digest) both depend on; neither consumer is built yet (both
   `❌ Not built`, own Mode A pending), so today only a trivial/no-op action can be scheduled end-to-end.
2. `agent_core/scheduler.py::SchedulerLoop` — a third daemon thread started/stopped from
   `agent_monitoring/api/_app.py::create_app`'s lifespan alongside `JobWorkerPool`/`DigestScheduler`
   (`AGENT_SCHEDULER_POLL_INTERVAL_SECONDS`, default 60) and from `agent-cli worker` (unless
   `--no-scheduler`) — wakes on `poll_interval` → `scheduler.run_scheduler_pass(conn, now)`
3. `run_scheduler_pass` → `db.due_schedules(conn, now)` (all `enabled=1` rows) → for each, computes the
   next cron slot via `croniter(cron, last_fired_at or created_at).get_next()`; due only if that slot is
   `<= now` — a schedule missed while the process was down resumes at its next future slot, never
   backfilled (Verified Decision 2, [spec-plan.md](../../specs/phase-4/03-scheduled-audit-runner/spec-plan.md))
4. Overlap policy (against `last_job_id`'s current status): `skip` (default) — don't enqueue if still
   `queued`/`running`; `queue` — enqueue anyway, `claim_next_job`'s per-tenant caps still throttle
   execution; `cancel_previous` — `db.cancel_job(last_job_id)` then enqueue
5. `orchestrator.enqueue_job(action, argv, tenant_id, timeout_seconds)` → `db.create_job(...)` — the same
   queue every other job source uses; a tick never executes a job directly
6. `db.mark_schedule_fired(schedule_id, job_id, fired_at)` on successful enqueue

---

## R11 — Admin-enabled auto persona coverage ✅

phase-b/17 unit S6 / [ADR 0053](../../../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md).
Tier 3 of ADR 0038's coverage fallback: an admin turns a covered persona to *auto* for one Feature
Dossier and a model recommendation resolves its gates under the standing delegation the admin signed.

1. Admin `POST /api/dossiers/{id}/auto-delegations {persona, model_ref?}` (`_require_org_admin`) →
   `db.set_persona_delegation` writes one `dossier_persona_delegations` row. `422` for any persona
   outside `COVERED_AUTO_PERSONAS` (`business_stakeholder` only since 2026-09-30 — [ADR 0229](../../../decisions/0229-a-request-carries-any-number-of-pr-links-and-qa-is-always-a-person.md) §4: QA is always a
   person; `qa_test_owner` gets `422` with `AUTO_QA_REFUSED`, a leftover QA delegation row is ignored by
   `_enqueue_auto_persona_decision`, and the job skips any `test_coverage` gate): that
   is `product_manager` (its `feature_spec` gate no longer opens — ADR 0151 §1, spec phase-d/30 VD5),
   `tech_lead`/`domain_expert` (no `approvals` row to carry the payload) **and** `ux_designer` /
   `security_compliance` — the last is a **named deferral** (unit D17, VD10, [ADR 0109](../../../decisions/0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md); it
   has a `security_review` row but extending ADR 0053 §3 needs its own ADR). No precondition (ADR 0053 §6).
2. **Trigger 1 (on enable):** for each already-`pending` covered gate of that persona on the dossier's
   `primary_run_id`, `db.create_job(action="auto-persona-decision", …)`.
3. **Trigger 2 (on gate creation):** `_enqueue_auto_persona_decision` (`_helpers.py`) fires after
   every dossier persona-gate `create_approval` — **since unit D10** that is
   `_open_ratified_persona_gates` (called from `_approve_level_1_decision`, per the ratified set)
   (**spec phase-b/57, ADR 0185: a request with a stored `sequence` opens only its first live step here, and `_open_next_sequence_step` opens each next one on resolve / send-back — `request_sequence` is the one owner of "which step is live"; §11/§12 flips are refused 409 out of turn; no stored order = legacy, all gates at once**) and `_maybe_open_closing_gate` (the closing go/no-go, Review Note 12; on a sequenced request it waits for the sequence to be exhausted; it also returns early while any live hand-off's merge gate has no recorded decision — `dossier_merge_gate_ledger`, spec phase-b/51 / ADR 0179, no waiver) — enqueuing the job iff a
   delegation exists for that persona. Auto coverage is **unchanged in mechanism and narrowed in
   reach**: a gate opens (and so the job enqueues) only for a persona the ratified set required
   ([ADR 0100](../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)).
   The runtime `_enqueue_auto_decision_if_delegated` (`cli/dossier.py`) was removed with the
   dossier-creation gate opening.
4. **Spec phase-b/63 (unit U14, ADR 0192 §2):** `_maybe_open_closing_gate` also calls
   `feature_score.rescore(conn, org_id, dossier_id, created_by="system:closing_gate")` right after
   the closing `feature_scope` approval is created — one `feature_scores` INSERT, exception-guarded
   (`logger.exception`, surfaced-not-blocking, never fails the gate-open). This is the version the
   go/no-go card reads; it also guarantees a no-PR request has a score row by go/no-go time.
4. `JobWorkerPool` runs `agent-cli auto-persona-decision --dossier-id --persona --org-id --approval-id`
   (`cmd_auto_persona_decision`). It loads the gate's context — the product baseline §01 for
   `feature_scope`, §01+§03 for `feature_spec` (a `test_coverage` gate is never auto-decided since
   2026-09-30, [ADR 0229](../../../decisions/0229-a-request-carries-any-number-of-pr-links-and-qa-is-always-a-person.md) §4 — the build-evidence context branch was removed) — asks the configured
   `LLMClient` (`load_config(agent="auto_persona_decision")` → `build_llm_client` — provider is config,
   ADR 0005) for a `VERDICT: APPROVE|REJECT` + rationale. An unparseable/hedged reply **raises**.
5. It **merges** the `{auto, enabled_by, model, verdict, rationale, recommended_at}` payload into
   `approvals.patch_data` (`db.update_approval_patch_data`; merged since gap G4b so `build_evidence`
   survives) **then** resolves through
   `approve_approval` / `reject_approval` with a synthetic `Identity(user_id=enabled_by, org_id=…)` —
   so `_approve_dossier_gate`'s section-flip and `_maybe_open_closing_gate` behave exactly as for a
   human. `resolved_by = enabled_by`.
6. **Fail-closed:** any exception in step 4 → the job logs, prints `{"failed": …}`, exits `1`; the
   approval stays `pending`. Never approve/reject on error (contrast R9's fail-open telemetry spool).
7. `Dossier.tsx` renders a gate with `patch_data.auto === true` as "Decided by an agent — turned on
   by ‹admin› · ‹model›" (with an agent icon) + the rationale behind a *Why the agent decided this*
   reveal — distinct from "— standing in for the assignee" and a plain "Resolved by" (wording
   changed 2026-09-18, UI redesign session 2). `DELETE …/auto-delegations/{persona}` removes the standing delegation only; past
   auto decisions stand.

---

## R12 — Track C: cloud operations (read + propose) — [ADR 0057](../../../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md) + [ADR 0061](../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md)

Read-only cloud/CI access in the execution runtime; the runtime never issues a mutating cloud,
pipeline, or deploy call. Grep-enforced by `tests/agent_core/test_cloud_query_readonly.py`.

### R12a — Infrastructure live inventory + drift Q&A ✅ (spec phase-b/21 unit R6, 2026-08-30, stub-verified; extended by unit D13 — see R18)

1. `agent-cli infra-audit --cloud {azure,gcp,aws} [--question <t>] [--live]` →
   `agent_core/cli/infra.py::_cmd_infra_audit_inventory` builds a `TenantEnvironment` (binding only — credentials
   resolve inside the adapter via `SecretResolver`, VD3).
2. `infra_audit.run_live_inventory(tenant_env)` → `integrations/cloud_query.query_live_resources`
   dispatches on `cloud_provider` to the Azure / AWS / GCP adapter — **one** `list`/`get`/`describe`
   call, normalized to `LiveResource(symbolic_name, resource_type)`. Read-only by construction.
3. `--live` + Azure + a Bicep template present → `run_live_drift_check` adds presence/absence drift.
4. `agents/infrastructure.py::InfrastructureAgent.execute` narrates the structured lists and answers
   `--question`, grounded — it names no resource absent from the lists. Pure scheduled-drift path
   (no inventory, no question) delegates to `InfraDigestAgent` unchanged.
5. `create_audit_report(kind="infra")` → visible in **Activity**. No gate, no proposal, no command.
6. **Unit D13 (ADR 0103 §6, spec phase-d/22 `tasks/05`, 2026-09-06):** step 3's non-dry-run success
   also writes one `deployment_view` packet — see R18 for the full produce → sign → admit → propose
   chain across all three Track C agents.

### R12b — Infrastructure change proposal + SRE/Ops gate ✅ (spec phase-b/22 unit R7, 2026-08-30, stub-verified; extended by unit D13 — see R18)

0. **Unit D13 (ADR 0103 §6, VD11, spec phase-d/22 `tasks/05`, 2026-09-06):** `require_admitted_packet(packet_id, expected_type="deployment_view")` runs **before step 1** — a required `--packet-id` naming a signed `deployment_view` (R12a step 6). Missing/unsigned/wrong/unreachable ⇒ exit 1, no read, no post, no approval. See R18.
1. `agent-cli infra-propose --cloud {azure,gcp,aws} --change "<intent>" --packet-id <id> [--repo-path .] [--open-pr]
   [--dry-run]` → `agent_core/cli/infra.py::cmd_infra_propose`. Read-only pre-read (`run_live_inventory`, best-effort).
2. `agents/infrastructure.py::InfrastructureAgent.propose_change` → one LLM call → a `ChangeProposal`
   (`cloud_ops/proposal.py`, VD1): `summary` / `rationale` / `risk` / `risk_level`, `commands`
   (literal `az`/`gcloud`/`aws` argv lists **for a human**), `iac_patch`|null, `rollback`,
   `expected_check` (read-only). `validate()` rejects a shell-string command, a non-CLI first token,
   and commands with no `expected_check`.
3. `cloud_ops/iac.find_declaring_template` (Bicep discovery + shallow `*.tf` grep) → declared ⇒
   `iac_patch` populated; `--open-pr` ⇒ `github_pr.open_draft_pr` opens a **draft** PR on a fresh
   branch (`--draft`, never a push to `main`/an existing branch). Not declared ⇒ commands only.
4. `--dry-run` prints `ChangeProposal.to_markdown()` and stops. Otherwise
   `hosted_client.post_cloud_proposal` → `POST /api/cloud-proposals` (bearer PAT) → the hosted app
   records a `pending_approval` run + one `approvals` row `type="cloud_change"`,
   `assigned_to` = the org's `org_personas['sre_ops']` user (earliest org admin as substitute,
   [ADR 0063](../../../decisions/0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md)),
   proposal JSON in `patch_data`. Fail-open spool (`~/.agent-platform/spool/cloud-proposals.jsonl`)
   if the hosted API is unreachable.
5. **STOP.** The human runs the `commands[]` in the coding tool's terminal.
6. `agent-cli infra-verify --proposal <id>` → `hosted_client.get_cloud_proposal` →
   `cloud_ops/verify.run_expected_checks` (read-only, via an injected reader — no shell-out;
   `unverified` unless a comparable observation exists, never a silent `pass`) →
   `POST /api/cloud-proposals/{id}/verification` records the `CheckResult` under
   `patch_data.verification`. Recording never resolves the gate.
7. Approve/reject: `_require_cloud_change_approver` (the assigned SRE/Ops user or any org admin).
   Approving records the plan is **sanctioned to run** — no on-approve hook, nothing executes
   ([ADR 0057](../../../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)).

### R12c — DevOps pipeline read + re-run proposal ✅ (spec phase-b/23 unit R8, 2026-08-30, stub-verified)

```
agent-cli pipeline-audit --system {github,azure,aws} [--question <t>] [--dry-run]
1. cli.cmd_pipeline_audit → _pipeline_ctx (repo slug from git remote; ADO org/project or AWS
   tenant_env per system) → pipeline_query.list_pipelines(system, ctx)  [GET workflows / build
   definitions / codepipeline list_pipelines — read-only, per-system adapter]
2. pipeline_query.recent_runs(system, pipeline.id, ctx) per pipeline  [GET runs — read-only]
3. ContextBus(pipelines=[…], pipeline_runs=[…], pipeline_question=--question) →
   agents/devops.py::DevOpsAgent.execute → narration (## Summary / ## Pipelines / ## Recent runs
   / ## Answer), grounded only in the two lists
4. --dry-run: print, stop.  else: create_audit_report(kind="pipeline") + a run record → Activity.
   No gate.

agent-cli pipeline-rerun-proposal --system <s> --run <id> --packet-id <id> [--pipeline <id>] [--dry-run]
0. Unit D13 (ADR 0103 §6, VD11, spec phase-d/22 tasks/05, 2026-09-06): `_require_deployment_view`
   admits the signed `deployment_view` packet BEFORE step 1 — shared with `infra-propose` (R12b)
   and `pipeline-author` below, since DevOps is one agent regardless of which read proposed. See R18.
1. cli.cmd_pipeline_rerun_proposal → _locate_run (frozen interface only: list_pipelines +
   recent_runs; a minimal PipelineRun stand-in if the read can't find it)
2. DevOpsAgent.propose_rerun(run, system) → ChangeProposal (deterministic, no LLM): commands =
   [["gh","run","rerun","<id>"]] / [["az","pipelines","run","--id","<id>"]] /
   [["aws","codepipeline","start-pipeline-execution","--name","<p>"]] — literal text FOR A HUMAN;
   expected_check = a read-only `gh run view` / `az pipelines runs show` / `get-pipeline-state`
3. proposal.validate() (`gh` is now an allowed first token, cloud_ops/proposal.py::_CLOUD_CLIS)
4. --dry-run: print, stop.  else: hosted_client.post_cloud_proposal → POST /api/cloud-proposals →
   one `cloud_change` approval assigned to the org's SRE/Ops slot (R12b's mechanism, ADR 0063).
   Spool on failure. The runtime NEVER calls a CI trigger API; there is no --trigger/--now flag.
```

### R12d — DevOps new-pipeline authoring ✅ (spec phase-b/24 unit R9, 2026-08-30, stub-verified)

```
agent-cli pipeline-author --system {github,azure,aws} --packet-id <id> [--section-07 <path>] [--open-pr] [--dry-run]
0. Unit D13 (ADR 0103 §6, VD11, spec phase-d/22 tasks/05, 2026-09-06): same `_require_deployment_view`
   admission as pipeline-rerun-proposal above, before step 1.
1. pipeline_query.list_pipelines(system, ctx) — warn if a pipeline already exists (read-only)
2. DevOpsAgent.author_pipeline(repo_root, system, section_07): inspect the repo's REAL build
   (pyproject/pytest, package.json scripts.test, Dockerfile, lint) + §07 text if given → LLM →
   a pipeline definition that runs the repo's actual test command (VD2 — never a template)
3. yaml.safe_load validity check; re-prompt once, else emit with an "INVALID — needs hand-fixing"
   banner
4. ChangeProposal: iac_patch = the new file (`.github/workflows/*.yml` / `azure-pipelines.yml` /
   `buildspec.yml` + CodePipeline note), commands = the human enable step. No expected_check that
   runs the pipeline.
5. --open-pr → github_pr.open_draft_pr (draft, fresh branch, never a merge).  Non-dry-run →
   post_cloud_proposal → SRE/Ops gate.  No --deploy/--apply flag — authoring only.
```

### R12e — SRE reliability-posture digest ✅ (spec phase-b/25 unit R10, 2026-08-30, stub-verified)

```
agent-cli sre-digest [--cloud {azure,gcp,aws}] [--system {github,azure,aws}] [--repo-path .] [--dry-run]
1. cli.cmd_sre_digest → agent_core/sre_digest.py::collect_signals(repo_root, tenant_env, ci_system,
   pipeline_ctx) — DETERMINISTIC, no LLM. Five SubSignals, each present|absent (VD3, never fatal):
     - cloud inventory + drift : R6 run_live_inventory / run_live_drift_check   (skip if no --cloud)
     - pipeline runs           : R8 pipeline_query.list_pipelines + recent_runs (skip if no --system)
     - architecture audit      : monitoring_db.get_latest_audit_report(kind="compliance") — the
                                 phase-4/01 row, CONSUMED not re-run
     - incidents               : <repo>/incidents/*.md via incident_learning._parse_postmortem
2. ContextBus(sre_signal_bundle=bundle.to_dict()) → agents/sre.py::SREAgent.execute →
   ## Reliability Posture / ## Risks (source + low|medium|high severity) / ## Check Before Release,
   grounded only in the bundle. Proposes NOTHING — no commands, no ChangeProposal, no gate.
3. --dry-run: print, stop.  else: create_audit_report(kind="reliability") + a run record → Activity.
   The approvals table is never touched (asserted).
── the §11 Deployment-View sign-off that ratifies this digest is unit D4's, not built (VD4) ──
```

All five Track C runtime flows now built: **R12a** infra Q&A, **R12b** infra propose + gate,
**R12c** pipeline read + re-run proposal, **R12d** pipeline authoring, **R12e** SRE digest — all
read-and-propose (the grep enforcement is R12's intro above).

---

## R13 — Customer-granted cloud access: connect, then resolve per run ✅ — [ADR 0078](../../../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md) + [ADR 0079](../../../decisions/0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md) + [ADR 0080](../../../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md)

Unit R12 · spec [phase-b/30](../../specs/phase-b/30-customer-granted-cloud-access/spec-plan.md).
**Two flows, and the split is the point.** The connect flow runs once, in the browser, driven by a
human; the resolve flow runs on every read, in the execution runtime, with no human and no stored
credential. Nothing here is a loop — there is no background sweep, no drift cron, and no scheduled
re-validation (VD4, [ADR 0068](../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)).

### R13a — Connect (once, per cloud, by an org admin)

```
Settings → Connect cloud   (components/ConnectCloud/index.tsx::ConnectCloudSection → CloudGrantCard, one
                            per cloud; extracted from Settings/ in unit R14 tasks/01)
1. step "none"    — OUTCOME-FIRST copy leads ("...read the names and configuration of your
                    resources, and nothing else"); the playbook §5 "what stops you reading
                    everything?" answer is one <details> click away, not buried (ADR 0082 §4).
                    tick feature scopes. pipeline_read renders on AWS ONLY (ADR 0078 §5) — on the
                    other two it is ABSENT, not disabled: neither Azure Pipelines (ADO PAT) nor
                    GitHub Actions (App token) is on a cloud IAM plane, so a greyed box would
                    promise a capability that cannot exist.
                    AZURE ALSO COLLECTS tenant + subscription + resource group HERE, before the
                    artifact renders — the role assignment is scoped to that resource group, and a
                    hand-edited --scope is exactly where an over-grant sneaks in (Azure §6.3).
                    AWS: a forward note that region selection comes on the next step (the grant
                    must exist before aws_regions can be PATCHed).
                    PRE-FLIGHT (unit R14, ADR 0082 §2): before the grant is minted the admin is
                    asked, in plain terms, whether they can create the identity this cloud needs —
                    "I don't know" is a first-class answer. We CANNOT verify it (no cloud access
                    yet, by design) and the copy says so; it routes self-serve vs delegated
                    (tasks/02), it does not gate. Stored on the grant as
                    preflight_can_create_identity (yes|no|unknown), mutable by a later PATCH.
     → POST /api/orgs/{id}/cloud-grants   (admin only; body carries preflight_can_create_identity)
         → mints an opaque audience + external id … EXCEPT on azure, where both are NULL (VD6a):
           that leg rides Entra's fixed api://AzureADTokenExchange audience and carries no per-org
           claim at all, so there is no minted value to show and none to paste back.
         → row stored `pending`. Only a passing validate ever sets `active`.
     → (azure) PATCH .../cloud-grants/azure with the three references
2. step "deploy"  — GET .../cloud-grants/{cloud}/template
                    aws   : FIRST the panel asks one branching question (unit R17, ADR 0090 §1):
                            "has this AWS account already been connected to VyomGrid before — by
                            this org or another?" — answered by the admin, never inferred (no
                            credential, no read access before `active`). The answer is sent as
                            ?account_state=new|existing, with NO silent default (a 400 if omitted).
                            account_state=new → render_aws_combined_template: today's single-stack
                            CloudFormation template — IAM OIDC provider + a role whose trust policy
                            pins BOTH audience and subject with StringEquals, plus an inline policy
                            holding exactly the granted scopes' actions. Never ReadOnlyAccess.
                            Role + stack are named VyomGridFederatedReadRole-<first 8 of external_id>
                            (per grant, ADR 0084 — never a lookup key). The response also carries a
                            quick_create.console_url backed by a short-lived signed public URL
                            (GET /api/cloud-grant-templates/aws?token=…, no audience in it, and only
                            ever the combined template); download-and-upload stays the primary path.
                            account_state=existing → render_aws_role_template: the role alone,
                            taking the account's existing OIDC provider ARN as a template Parameter
                            (never a same-stack {Ref}) — IAM permits exactly one provider per URL
                            per account, so a second combined stack would fail EntityAlreadyExists
                            and roll back. The response carries add_client_id_command /
                            list_providers_command instead of quick_create — the admin runs
                            `aws iam list-open-id-connect-providers` to find the ARN, extends its
                            trust with `aws iam add-client-id-to-open-id-connect-provider`, then
                            uploads the role-only template passing that ARN as the parameter.
                    gcp   : a gcloud sequence AND equivalent Terraform — WIF pool + provider pinning
                            audience and subject, a service account with only the scoped roles, one
                            principal:// impersonation binding. Never roles/viewer, never a
                            principalSet://…/* binding.
                    azure : a shell block (az ad sp create, then role assignments). NO browser step,
                            and none is possible — /adminconsent consents to API permissions and
                            this app requests none, so it returns AADSTS1003031 (VD11). The
                            admin-consent URL key is removed from the client type entirely and
                            never renders (unit R14, Review Note 2).
                    → THE ARTIFACT ITSELF is behind an always-present "show me exactly what this
                      runs" <details>, closed by default so plain language leads, one click for the
                      security reviewer — never hidden, never flagged (unit R14, ADR 0082 §4). GCP
                      also exposes the Terraform equivalent there ("run one, not both").
                    → THE ADMIN RUNS IT IN THEIR OWN CONSOLE. This platform never executes it, never
                      asks for a credential, and never holds one. Rendering text is not execution,
                      so ADR 0015 is not in tension.
3. step "verify"  — the admin pastes back what THEIR console produced, format-checked client-side
                    before the button enables (a typo otherwise fails minutes later with a message
                    from the cloud vendor, not from us):
                    aws   : PATCH aws_role_arn                    ^arn:aws:iam::\d{12}:role/.+$
                            AND a region multi-select (unit R16, ADR 0087 §2) — a short closed
                            list, starts empty, PATCH aws_regions. grantStep holds at "deploy"
                            until BOTH the ARN and ≥1 region are saved, so the Verify button
                            cannot appear on a region-less grant (VD2 — no default, ever).
                    gcp   : ONE paste box (unit R14, VD10) — the admin pastes the script's last two
                            echo lines; the client parses the provider resource name AND the
                            service-account email out of it and cross-checks project number vs id
                            BEFORE any call, then PATCHes both.
                    azure : already carried from step 1
     → POST .../cloud-grants/{cloud}/validate    — ON DEMAND ONLY, the only path to `active`
         → VD5's four checks: (a) a live exchange, (b) a live read per granted scope,
           (c) trust pinned to THIS grant, (d) not over-privileged.
         → (aws, unit R16 / ADR 0087 §3) check (b) runs once per (scope, region) — one
           `validation_checks` entry per pair, each carrying a `region` key; the grant reaches
           `active` once every scope has passed in ≥1 region, a failing region is a non-blocking
           `ok:false` row. (a)/(c)/(d) are role properties, NOT regional — single rows always.
           The panel (`ValidationReport`) groups the AWS check list by region; GCP/Azure and a
           pre-R16 grant carry no region and render the flat list unchanged.
         → (c)/(d) commonly report `checked: false` — they need an IAM read the closed role list
           deliberately does not grant, so on a CORRECT least-privilege grant they cannot run. That
           is the expected, good outcome; the panel renders THREE states, never two.
         → over-privileged ⇒ still `active`, with the warning ranked first and the roles repeated
           in `write_capable_roles` so the UI finds them without parsing prose (VD5(d)). The
           customer's own IAM is the authority on what they choose to grant.
         → every FAILING check resolves to one of ten connector-generic classes (unit R13
           tasks/02, agent_core/connector_failures.py) BEFORE it reaches the panel; the outcome
           carries a top-level `failure_class`, stored in `validation_failure_class`. The panel
           keys its message on the class, not on vendor prose. `service_disabled` ≠
           `permission_denied` even though both are HTTP 403 — only `permission_denied` is
           evidence of least privilege (`is_evidence_of_least_privilege`, ADR 0081 §5), and
           `service_disabled` ships the exact `gcloud services enable …` fix.
         → a first FAILING validate with class `not_propagated` (or unclassified) is presented as
           provisional: ARM/IAM propagation takes ~45–90s, and an admin shown `invalid` inside
           that window hunts a mistake that does not exist. A `permission_denied` is shown as-is.
         → the whole outcome is DURABLE (unit R13 tasks/01): the panel renders the stored grant,
           so the warning above survives a page reload. A platform-side failure is `check_failed`
           (not in the taxonomy) and never clears prior evidence.
3b. T1 Guide — the connector remediation pass (unit R15 tasks/01, ADR 0083). For a NON-`active`,
                    non-`check_failed` validate outcome ONLY (an `active`/over-privileged grant has
                    nothing to guide):
                    api.py::_attach_connector_remediation → agent_core.connector_remediation.guide(
                      failure_class = outcome's stored class (R13 — NEVER re-derived),
                      provider_raw_text = last_error, grant's NON-SECRET reference fields (no
                      audience/external_id), requested scopes, the rendered artifact (best-effort),
                      the pre-flight declaration, the curated KB)
                    → THE FIRST LLM CALL REACHABLE FROM THE HOSTED PLATFORM. Runs in agent_core
                      behind the LLMClient protocol; api.py holds no prompt text / provider name /
                      model import. Input-gated to ADR 0083 §2's six fields (a module guard fails
                      import on drift); no DB handle, no cloud credential, no tool loop, no egress
                      (tasks/02), nothing scheduled (ADR 0068).
                    → KB signature match → explanation + the exact command from the KB (GCP
                      `service_disabled` reuses R13's `gcp_service_disabled_remediation` so the
                      command is byte-identical to the failing check's stored `remediation`); model
                      narrows to phrasing. No match → the model reads the error and PROPOSES a
                      one-line step, marked as a proposal. `unclassified` → the provider's exact
                      text, byte-equal, + "we do not recognise it" (no model call).
                    → the model fills ONLY `explanation` and (no-KB) `command`; it CANNOT set the
                      class, emit a template/policy (dropped by `_sanitise_command`), or stream —
                      `steps` are a deterministic per-class list. The typed `RemediationResult` is
                      returned in the validate response under `remediation` (NOT persisted — a
                      per-attempt aid; R13's evidence is what persists). `ConnectCloud/Remediation.tsx::
                      RemediationGuide` renders it beneath `ValidationReport`, silent while a first
                      `not_propagated` failure is still provisional.
                    → FAIL OPEN: model unreachable / timed out (20s) / off-contract ⇒ R13's class +
                      the KB answer, never a blocked connect.
                    → telemetry: one `model_pass_telemetry` row (migration 0036) per pass —
                      `pass_version` + `disposition` (kb_hit|model_proposal|failed_open|unclassified)
                      + `cost_usd`/tokens (NULL on a KB hit, never 0). Written by api.py via
                      `db.record_model_pass_telemetry` — the pass has no DB handle (P6 keys on
                      `runs`; this is the first LLM call outside one — Review Note 10).
3c. T2 re-render + T3 escalation (unit R15 tasks/03, ADR 0083 §1/§3/§5). Same gate as 3b — only a
                    NON-`active`, non-`check_failed` outcome.
                    → T2 (`api.py::_t2_render_correction` →
                      `agent_core.connector_escalation.render_correction`) fires DETERMINISTICALLY
                      for `scope_mismatch` / `resource_conflict` / `input_invalid` — no model call —
                      by re-invoking THE SAME renderer (`render_aws_combined_template` /
                      `render_gcp_grant_template` / `render_azure_grant_template`) the artifact
                      already used, from the grant's CURRENT structured values. The corrected
                      artifact + a diff + a fixed "nothing changes until you re-run it" statement
                      ride in the validate response's `t2`; the grant drops to `pending`
                      (`db.set_org_cloud_grant_status`) — `audience`/`external_id` NEVER re-minted.
                    → for every OTHER class, one bounded judgment call
                      (`agent_core.connector_escalation.judge_escalation`, its own prompt pair)
                      decides `verdict`: `"rerender"` re-runs the same T2 path (`force=True`);
                      `"renderer_bug"` triggers T3; `"none"` (incl. any model failure/timeout — fail
                      open) does neither. The model never sets a `FailureClass` and never authors a
                      template — `evidence` is sanitised prose only.
                    → T3 (`api.py::_maybe_escalate_connector_failure`): dedups by a signature —
                      `connector_remediation.cache_signature_and_redacted_text` (the SAME function
                      T1's cache lookup uses) — across EVERY org via a cross-org `patch_data` scan
                      (`db.find_open_connector_escalation`); rate-limits via
                      `db.count_recent_connector_escalations`; then — ONLY if
                      `AGENT_PLATFORM_ESCALATION_PUBLISH` is set (ADR 0089; else `t3.status ==
                      "disabled"`, no push, no approval row) — opens a branch + ONE evidence-only
                      commit (never a renderer code diff) + `gh pr create` against THIS repository
                      via `api.py::ConnectorEscalationPublisher` (enabled form works in a throwaway
                      `git worktree`, never this checkout's own HEAD/index), and reuses R11's
                      `pr_review` type —
                      `db.create_pr_review_approval(..., persona="sre_ops", assigned_to=<resolved>)`
                      — a SECOND producer of the same gate, never a new one. No migration.
                    → resolution: `approve_approval`/`reject_approval` branch on
                      `approval["persona"] == "sre_ops"` BEFORE reaching R11's own (unassigned)
                      `_approve_pr_review` path — gated by `_require_pr_review_escalation_approver`
                      (assignee-or-admin, mirrors `_require_section_ratification_approver`'s
                      `sre_ops` branch, ADR 0074's pattern). Approve grows the shared
                      `connector_remediation_cache` (tasks/02) so the next org with the same
                      signature is answered with NO lookup — never merges or deploys the PR (ADR
                      0064); reject just records the decision. `agent_core/connector_escalation.py`
                      makes no git/`gh`/cloud-SDK call at all — every write lives in `api.py`.
3a. step "connected" — the EVIDENCE PANEL (unit R14 tasks/03, ADR 0082 §5). Renders from the stored
                    grant only — NO probe runs on view (ADR 0068), evidence is shown with its
                    gathered-at date.
                    → OverPrivilegeBanner sits beside the badge, a plain <div> (never collapsible),
                      on every load until the grant is narrowed — keyed on the STORED
                      `over_privileged` class so an AWS ReadOnlyAccess / GCP roles/viewer signal
                      (prose in `warnings`, no `write_capable_roles`) is not missed (Criterion 6).
                    → "what this connection cannot do": scopes NOT granted → not readable (derived
                      from the grant's closed scope set); a read the cloud EVALUATED AND REFUSED →
                      "verified boundary" ONLY when `denial_is_evidence` (api.py derives it +
                      per-check `denial_is_evidence` from `connector_failures.is_evidence_of_least_privilege`,
                      permission_denied only). A `service_disabled` denial → "inconclusive", in
                      those words — identical on an over-privileged account, proves nothing.
                    → the pinning/least-privilege checks state the inversion inline: `checked: true`
                      there means the role is over-privileged.
                    → each cloud links its OWN audit trail (CloudTrail / Cloud Audit Logs / Activity
                      Log); the AWS text names the assumed-role identity shape carrying the
                      external_id prefix. GCP: a note that the connect script already printed the
                      least-privilege proof.
4. disconnect     — DELETE .../cloud-grants/{cloud} removes OUR RECORD AND REVOKES NOTHING (VD7).
                    The confirm dialog names the customer-side action per cloud BEFORE it fires —
                    delete the IAM role + OIDC provider / the WIF pool + service account / the
                    enterprise application. Saying "disconnected" without that leaves a live trust
                    relationship the admin believes they removed.
                    → AWS's command is `cloudRevocationCommand(cloud, grant)`, interpolating the
                      grant's own `aws_stack_name` (ADR 0084 §1).
                    → on an `active` grant the dialog ALSO states what reconnecting costs
                      (`CLOUD_RECONNECT_COST`): a new audience is minted on the next POST (VD6, the
                      409), so AWS/GCP console work must be redone. Azure says the opposite, and
                      structurally — VD6a mints NO per-grant value, so reconnecting is re-pasting
                      three GUIDs. The DELETE response carries the same warning, but `run()`
                      discards the body: after the irreversible click it is a receipt, not a warning.
── the panel reads its step from the GRANT ROW, never from local UI state, so a customer who closes
   the tab mid-handshake (the normal case: deploying a stack takes minutes and often a different
   person) returns to where they were — and re-entry NEVER re-mints an audience, which would
   invalidate the stack they already deployed ──
```

### R13a′ — Delegate the cloud step (unit R14 `tasks/02`, ADR 0082 §3)

```
When the org admin cannot create the identity themselves (pre-flight "no"/"I don't know"), or
cloud access sits with a separate team on a change-ticket schedule:

1. Admin, on the CloudGrantCard → DelegationPanel: types who will finish it (name/email, shown
   back as the wait state — NOT mailed) →
     POST /api/orgs/{id}/cloud-grants/{cloud}/delegation   (admin only + CSRF; 409 if already active)
   → mints a signed single-purpose JWT (auth.create_cloud_delegation_token: HS256/session_secret,
     purpose "cloud-grant-delegation", {org_id, cloud, jti}, 14-day exp) + writes migration-0035
     columns via db.set_org_cloud_grant_delegation (fresh jti; audience/external_id UNTOUCHED, VD2)
   → returns a copy-me link  {base}/app/?delegation_token=…&org=…&cloud=…   shown ONCE.
2. The admin copies it and sends it however they already talk to that person.
3. Recipient opens the link (NO account). App.tsx sees delegation_token in the URL and renders
   ConnectCloud/index.tsx::DelegatedConnect INSTEAD of the authed shell, BEFORE fetchMe — so no sign-in
   screen (Step 5: no login funnel). First GET .../cloud-grants/{cloud} under the capability stamps
   delegation_opened_at → the admin's wait state flips "sent" → "opened".
4. The recipient sees the SAME CloudGrantCard flow (minus scope choice / pre-flight / disconnect /
   the delegation panel itself), runs the artifact in THEIR console, PATCHes the paste-back, and
   POSTs validate — every call carrying the capability as a bearer token.
   → api.py::_authorize_cloud_grant_action enforces server-side: the token reaches EXACTLY the
     single-grant read, …/template, paste-back PATCH (a body with feature_scopes or
     preflight_can_create_identity → 403), and …/validate, for its own (org, cloud) only. The jti is
     re-checked against the row every request, so a revoke or re-issue lands in the same cycle — no
     cached allow. Any other route → 401 (the JWT is not a PAT hash). Paste-back / validate done
     this way store updated_by / validated_by = "delegation:<jti>" — attributed to the link.
5. Admin can DELETE .../cloud-grants/{cloud}/delegation any time → immediate; clears the jti.
   An expired / revoked / tampered link shows DelegatedConnect's self-explaining dead end — no org
   data, no member data, no login prompt.
── re-issuing a link mints a new jti (killing the previous link) and NEVER re-mints the grant's
   audience, so a stack the recipient already deployed keeps working ──
```

### R13b — Resolve (every run that reads a customer's cloud)

```
any Track C read (F20a/F20c) or A6 observability read
1. adapter → cloud_credentials.resolve_cloud_credential(cloud, org_id, feature, conn)
2.   → org_cloud_grants row for (org_id, cloud); not `active` ⇒ None
3.   → aws : mint a signed JWT (aud = the grant's audience, sub = org:<org_id>) via cloud_issuer
             → sts:AssumeRoleWithWebIdentity
       gcp : the same assertion → STS token exchange → service-account impersonation
       azure: NO assertion from our issuer at all (ADR 0080) — ManagedIdentityCredential in OUR
             tenant → ClientAssertionCredential(customer_tenant, app_client_id) → an app-only token
             for the consented service principal in the customer's tenant
4.   → CloudCredential(credential object, expiry)   … or None
5. None IS A SUPPORTED OUTCOME, NOT AN ERROR — it is the execution_mode=local / self-hosted path,
   and on Azure also the off-Azure-compute case (a managed-identity token is unobtainable there).
   The adapter falls back to its pre-existing SecretResolver path unchanged, and the failure
   message names BOTH remediations — connect a cloud grant, OR configure the secret store.
6. the adapter's ONE existing read call, unchanged. Read-only by construction, grep-enforced.
```

**The customer's own cloud is the enforcement point, not our code.** The whole unit exists so that
what we hold is a reference, revocable unilaterally by the customer, with nothing to leak: no
credential of theirs exists anywhere in this system.

## R14 — The ordered first import that populates the product roster ✅ — [ADR 0093](../../../decisions/0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md) + [ADR 0095](../../../decisions/0095-the-onboarding-interview-learns-repository-roles-and-per-repo-build-and-test.md)

Unit D8 · spec [phase-d/17](../../specs/phase-d/17-product-brain-and-block-roster/tasks/04-first-import.md) `tasks/04`. Sequences the existing, **unmodified** `RepoOnboarder.run` once per
repository named in the org's `repositories` ontology answer — it does not replace that path, only
orders calls to it. Entirely stateless across HTTP/CLI calls: the suggested order, the order used,
and any conflict are computed fresh every time and returned in the response — no new table holds
"the import" between calls.

```
agent-cli import-product --org-id <id> [--order u1,u2,...] [--resolutions '{...}']
  POST /api/products/{product_id}/import   {order?, resolutions?}
    → agent_core.agents.product_import.run_product_import
1. read the `repositories` answer (agent_core.ontology.loader — skips a `produced_by="auto"`
   unconfirmed row, same rule compute_completeness uses)
2. derive_repo_import_order(repositories)  →  suggested_order   (agent_core/ontology/import_order.py,
   tasks/02 — backends, then database, then frontend, then other)
3. used_order = caller's `order` verbatim, else suggested_order   (never validated against the
   suggestion — ADR 0095 §2, a human may always reorder)
4. for each url in used_order, IN ORDER:
   a. find-or-create its repo_connections row (matched by remote_url within the org)
   b. RepoOnboarder().run(repo_url=url)   — UNCHANGED, the same call single-repo onboarding uses;
      its return already carries the freshly materialized codebase_map, so there is no second read
      and no read of any OTHER repo's map (Review Note 9)
   c. import_repo_proposal(...) derives from THIS repo's map only:
        propose_block(url, role)          → one product_blocks row, "one deployable thing" grain
                                             (ADR 0093 §2), block_key = a deterministic slug of the
                                             URL (same URL ⇒ same key, every run)
        propose_seams(block_key, map)     → one product_seams row per HTTP endpoint the map
                                             reports, contract_kind="http"
      – identical to what's already stored ⇒ writes nothing (idempotence)
      – new block_key ⇒ insert
      – existing block_key, kind/name/owner_persona differ ⇒ CONFLICT (no auto-match, ever —
        Review Note 4): halt before writing anything for this repository, return the existing block
        list beside the proposal and named options (keep_existing / take_proposed / merge /
        new_block)
      – every proposed seam's consumer is recorded `unknown` (never zero rows — ADR 0093 §5); level
        1 cannot see who calls it without reading a second repo, so it says so
   d. on conflict: STOP the whole import here — repositories already imported earlier in this call
      keep their writes; repositories after the stopped one are not attempted
5. no conflict ⇒ §05 is derived ONCE, after the loop (tasks/05's deriver; tolerated absent until
   then — Step 6, never per repository), and then — gap G4 `tasks/02`, 2026-09-15, ADR 0135 §2 —
   product_import.derive_product_sections_from_inputs derives arc42 §01/§03/§12 ONCE too, from the
   product's stored inputs (roster + every connection's mirrored README + profile answers), through
   the SAME unmodified ADR 0048 digest gate. Unlike §05's call this one is NOT swallowed: a missing
   LLM credential raises (the D11 hard-fail that moved off the clone with the derivation)
6. resume: call again with `resolutions = {block_key: {"action", "target_block_key"?}}` — the
   already-imported repositories re-propose identically and write nothing; the previously
   conflicting one applies the resolution and the loop continues past it
```

**Why no import-state table.** This task's one-migration budget was spent on `tasks/03`'s roster
tables. Persisting "the import" would need a fifth table this unit did not spend on — instead the
whole operation recomputes from the ground truth (the `repositories` answer + the roster's current
rows) on every call, which is also what makes idempotence free: an unchanged repository always
re-proposes byte-identical rows.

**Not verified:** a live multi-repo import over real network clones within one HTTP request — the
same "exceeds any sane HTTP timeout" caveat `POST .../onboard` job-queues around applies here too,
and this route does not yet queue it (a production hardening pass should, exactly the way `POST
.../onboard` does for a single repo). Tests substitute `onboard_repo` with a fake that skips the
network entirely.

## R15 — The level-1 decision gate and the version-stamped per-repo hand-off ✅ — [ADR 0094](../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)

Unit D8 · spec [phase-d/17](../../specs/phase-d/17-product-brain-and-block-roster/tasks/07-level-1-gate-and-handoff.md)
`tasks/07`. The **first of the two mandatory human touchpoints** per feature (ADR 0094 §7; the
second is `tasks/09`'s close-time drift check). A gate on the **front** of the existing dossier
flow — not a new session kind, not one of `DOSSIER_GATE_TYPES`. **Since unit D10
([ADR 0100](../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md),
spec [phase-d/19](../../specs/phase-d/19-typed-handoff-packets/spec-plan.md) `tasks/06`)** its
approve path also *ratifies the computed required-persona set and opens the conditional persona
gates* — `_open_dossier_scope_and_spec_gates` (which opened `feature_scope`/`feature_spec` at
dossier creation) is **removed**; those gates now open here, per the ratified set. See step 4/5
below. **Since spec phase-b/54 ([ADR 0182](../../../decisions/0182-submitting-a-work-request-opens-the-level-1-gate-at-the-intake-route-not-the-job.md))** the gate is opened by the intake
submission itself (`POST /api/orgs/{org_id}/dossiers`), in the same request and never at the end of
the `open-dossier` job; `POST /api/dossiers/{id}/level-1` is its re-open. **Spec phase-b/55 ([ADR 0183](../../../decisions/0183-every-request-carries-a-short-system-written-heading-with-a-kind-prefix.md)):** the same request also stores the fallback heading (`dossiers.title`, `<Kind>: <first ~8 words>`); the `open-dossier` job later replaces it with a model-written few words (fail-open, `heading_error`), and a level-1 kind correction re-derives the prefix (`_record_work_kind_correction`).

```
POST /api/dossiers/{id}/level-1   (empty body; 409 while a level_1_decision is pending; the
    intake route calls the same helper at submission)
  → _helpers.open_level_1_for_dossier → agent_monitoring.level_1.compute_level_1_dispatch(
      conn, org_id, product_id, dossier.request_text)   [server-derived, never a caller field]
      a PURE JOIN over product_blocks / product_seams / seam_consumers / block_realizations —
      no LLMClient, no scoring, NO codebase map, NO repo file path (Review Notes 8/9); bounded
      by block count
    1. tokens = words (len ≥ 3) of the description
    2. matched = blocks whose block_key/name/purpose/kind contains any token
    3. matched empty        ⇒ touched = ALL blocks  ("matched nothing — full roster, level 2 filters")
       matched non-empty    ⇒ touched = matched ∪ every block on the other end of a seam a
                              matched block touches   (seam closure — over-inclusive by design)
    4. touched seams   = seams whose provider or any consumer is in the touched set
       a seam with an evidence='unknown' consumer carries `unknown consumers — human check`
       (db.list_seams_with_consumers — the single implementation of ADR 0093 §5) and is NEVER
       rendered as "no consumers"
    5. touched sections = distinct describing_section of touched blocks + seams, each with its
       SECTION_ACCOUNTABLE_PERSONA
    6. repos = distinct repo_connection_id of block_realizations for the touched blocks
  → db.create_level_1_decision_approval(...)  — a `level_1_decision` approval, run_id NULL,
    tenant_id = org, patch_data.dispatch = the computed dispatch PLUS (unit D15, ADR 0104 §3,
    spec phase-d/23 `tasks/03`) request_text/work_kind/requested_by copied verbatim from the
    dossier row, persona `architect` (display/assignment slot only — see resolve gate below),
    assigned_to = dossiers.claims_json["architect"].  ALWAYS opened — no confidence branch,
    no auto-approve, no "simple feature" shortcut (ADR 0094 §2).  Re-openable once the gate
    is resolved (a superseding gate); refused with 409 while one is pending.  At submission
    required_personas.proposed is empty; the open-dossier job refreshes it on the still-pending
    gate (db.refresh_level_1_dispatch_personas) and records suggestion_error on failure.
    ADR 0249: compute_required_personas is two parallel model calls — A (personas, constraints,
    ux_intent, stage_path, kind) and B (brief, terms) — each failing alone; a model call waits
    at most max(90, max_tokens/50) s in all and retries a read timeout once. ADR 0260: a Fireworks
    call streams and also fails after an idle gap set by effort (high 300 s, medium 180, low 90).
    Spec phase-b/90 (ADR 0241): the same job, right after it stores the brief, writes the brief's
    repos onto that pending gate at the TOP level of patch_data — `brief_repos` (connection ids,
    matched by `_helpers.match_brief_repos` on `owner/name`) and `brief_repos_unmatched` (names that
    matched none) — via db.refresh_level_1_brief_repos (newest gate, `status = 'pending'` in the SQL;
    a failed brief writes nothing). A re-opened gate gets the same two keys from the dossier's stored
    brief inside open_level_1_for_dossier. The join above is unchanged and never reads either key.

POST /api/approvals/{id}/approve   (approval.type == level_1_decision)   [optional body
    {ratified_personas: [...]} — unit D10, ADR 0100 §3; optional {ratified_repos: [...]} — ADR 0177 §1,
    filtered through dispatch.repos, absent ⇒ the computed set; optional {work_kind: "..."} — unit D15,
    ADR 0104 §5, a kind correction, never re-running compute_required_personas, ADR 0015;
    optional {ratified_stages: [...]} — ADR 0217 §2 as amended by ADR 0269 (2026-10-15): any
    REQUEST_STAGES key kept, others ignored, intake/triage/release_readiness always added,
    re-sorted to REQUEST_STAGES order, stored as stage_path.ratified; absent ⇒ .proposed stands]
  → _helpers._approve_level_1_decision
    0. RESOLVE GATE (unit D15, ADR 0104 §5): _require_level_1_eligible_or_substitute — any ONE
       of architect|product_manager|tech_lead (claims_json slot) OR org-admin substitute,
       never all three (not multi-signature) — THEN _require_not_requester: refuses
       dossiers.requested_by even when that identity is an org admin.  Every OTHER dossier gate
       (feature_scope/feature_spec/test_coverage/ux_intent/security_review) keeps the single-slot
       _require_assigned_or_substitute unchanged (Review Note 3)
    1. db.add_dossier_touches(kind="predicted", source="level_1_decision") — one row per touched
       block, seam and section; idempotent on UNIQUE(dossier_id, target_type, target_key, kind),
       so a second resolve inserts nothing.  `predicted` is NEVER overwritten by `tasks/09`'s
       `actual` rows — separate rows, and the gap between them is the benchmark (ADR 0094 §5)
    2. read baseline_sections version of "05" (0 if no §05 row yet)
    3. for each repo in the RATIFIED set (body.ratified_repos ∩ dispatch.repos, else dispatch.repos — ADR 0177 §1;
       `predicted` touches in step 1 are restricted to it too; an empty set cuts nothing and enqueues nothing);
       a repo that DROPPED out of it has its live hand-off `withdraw_packet`-ed (reason names this approval,
       ADR 0178) and its queued `level-2` job `cancel_job`-ed — an in-flight job fails admission fail-closed,
       resolved history is never reached (ADR 0177 §4). For each kept repo: if it has no LIVE hand-off yet
       (a withdrawn one does not count), cut one via
       db.create_packet(type='repo_handoff', ...) — level_1.build_repo_handoff(dispatch, repo) =
       this repo's slice (its blocks + their realization paths), the seam contracts it must
       honour with owners and consumer states (a seam with unknown consumers is in EVERY
       affected repo's hand-off), and section_05_version.  Written ONCE — create_packet refuses
       to overwrite a repo_handoff for the same (dossier, connection) (ADR 0094 §3), so a
       re-opened gate skips a repo that already has one, AND — unit D13 (ADR 0103 §5, spec
       phase-d/22 `tasks/04`, VD10) — enqueues NO `level-2` job for a skipped repo. For each
       NEWLY cut hand-off, `enqueue_job("level-2", ["--handoff-packet-id", <id>,
       "--repo-connection-id", repo], org_id)` — no `--repo-path` (unit R19 tasks/05, VD11 —
       `cmd_level_2` clones the connection itself) — one job per repo, the id
       never travelling by convention. See R4b above for what that job does.
       ADR 0242 (2026-10-01): while an `intake`-target `planning_question` is pending on the
       dossier, the job is NOT enqueued — `{packet_id, repo_connection_id}` is appended to
       `__dossier_meta__.held_level_2` instead; `_approve_planning_question` /
       `_reject_planning_question` (reject and kill) call `_release_held_level_2`, which on the
       last intake answer clears the list and enqueues one `level-2` per held packet (skipping a
       withdrawn packet or one that already has a `level-2` job).
       ADR 0246 (2026-10-02, N6): the hold also counts `analysis`-target questions — pending, or
       still queued in `pending_stage_questions.analysis` while analysis is on the stage path —
       and `flush_pending_stage_questions("analysis")` itself calls `_release_held_level_2`
       (a flush whose questions were all reused opens nothing to answer).
       ADR 0246 (D2): the §12 ratify no longer queues the Design `plan` job unconditionally —
       `_helpers.start_or_hold_design_run` queues it, or, while a `design`-target question is
       pending/queued, stores `{analysis_packet_id, dossier_id, repo_connection_id}` in
       `__dossier_meta__.held_design_run`; `_approve_planning_question` / `_reject_planning_question`
       / the design flush call `_release_held_design_run`, which queues it once (skipped for a
       closed request or a packet that already has a Design job).
       ADR 0258 §1 (2026-10-05): the queue step is `_helpers.queue_design_after_analysis_sign`, run by
       BOTH the §12 ratify and `POST /api/packets/{id}/sign` on an Analysis-phase `feature_spec` — a
       request whose §12 is `not_required` is signed only through the Sign route, which queued
       nothing before. ADR 0258 §2/§3: `GET /api/dossiers/{id}` derives `stall`; the owner's
       `POST /api/dossiers/{id}/restart-stage` re-runs the same starter (Design) or `_enqueue_level_2`
       (Analysis) while stalled — no poller, no write on read.
       [ADR 0267](../../../decisions/0267-a-queued-question-is-not-a-waiting-question-answering-rejecting-or-killing-a-question-opens-the-live-steps-queued-questions.md) (2026-10-13): `_helpers.advance_live_stage` = `_open_next_sequence_step` (flushes the
       live stage's `pending_stage_questions`) → `_release_held_level_2` → `_release_held_design_run`.
       `_approve_planning_question` / `_reject_planning_question` call it instead of the two releases
       (an answer that makes Analysis live opens its queued question, which then holds the jobs); the
       packet Sign route and the §12 ratify call it after `queue_design_after_analysis_sign`. A held run
       or queued question with no pending card is a stall (`cause: "unopened"`), and Restart runs the helper.
       ADR 0246 (D3): `_open_planning_question_gates` (replay-less callers: brief intake/queued
       flush, `_ask_spec_decisions`) reuses an answered twin (row written already resolved,
       `resolved_via` + `reused_answer`) or shares an open twin (`closes_spec_rows` on its
       payload) instead of asking again; "same decision" = same `decision_id`, else equal
       wording, else same persona + ≥0.6 word overlap (`plan_submissions._same_decision`).
    4. RATIFY the required-persona set (unit D10, ADR 0100 §3 — THE ONLY place a dossier
       persona gate opens): ratified = body.ratified_personas, else the computed `proposed`
       set stored on the dossier (claims_json.__dossier_meta__.required_personas.proposed).
       _open_ratified_persona_gates opens ONE gate per ratified persona —
       business_stakeholder→feature_scope (§01), product_manager→feature_spec (§03),
       qa_test_owner→test_coverage (§10; carries patch_data.build_evidence — G4b), ux_designer→ux_intent (section-less),
       security_compliance→security_review (section-less — unit D17, ADR 0109 §1); tech_lead /
       domain_expert ratify §11/§12 by status flip.  A section whose persona is NOT ratified
       is marked `not_required` so the close condition stays reachable (so is a section whose
       stage is off the stage path, ADR 0220 §2).  ADR 0269 §4 (2026-10-15): a `not_required`
       section whose persona is ratified AND whose stage is on the path goes back to
       `unstarted` — a stage or person added back at a re-opened level-1.  Empty ratified set
       ⇒ zero persona gates; the dossier still reaches close via _maybe_open_closing_gate's
       go/no-go (persona = business_stakeholder if ratified, else `architect` fallback signer) — which waits for no merge decision ([ADR 0230](../../../decisions/0230-the-app-holds-no-merge-decision-release-readiness-reviews-every-pr-against-the-request-and-a-person-closes.md) supersedes ADR 0179).
    5. SUPERSEDE (ADR 0100 §6): if this dossier already had a ratified set, record it in
       .history, mark dropped personas' STILL-PENDING gates `withdrawn` (never deleted),
       leave resolved gates resolved, regenerate nothing downstream (Review Note 12).
    6. KIND CORRECTION (unit D15, ADR 0104 §5, spec phase-d/23 `tasks/03` step 7): if
       body.work_kind is given and differs from dossiers.work_kind,
       _record_work_kind_correction appends {from, corrected_by, corrected_at} to
       claims_json.__dossier_meta__.work_kind.history, then db.update_dossier_work_kind
       writes the new value directly.  NEVER re-runs compute_required_personas (ADR 0015 —
       the hosted app never executes); this edits the ratified answer, exactly as an edited
       persona set already does.

POST /api/approvals/{id}/reject   → same resolve gate as approve above (step 0); records the
  scoping is not sanctioned; no touches, no hand-off; the dossier stays open for a fresh
  level-1 pass

GET /api/dossiers/{id}/handoffs/{connection_id}  → the stored document VERBATIM, including its
  §05 version stamp.  404 until the gate resolves.  Never regenerated on read (ADR 0094 §3) —
  if it were, the version stamp would be meaningless and `tasks/09`'s callback count
  unfalsifiable.
GET /api/dossiers/{id}  → gains `level_1` (the newest gate, or null) and `handoffs` (the stored
  documents) so the SPA renders both with no extra fetch.
  → spec phase-b/58 (ADR 0187, additive, no store change): also `session_id` (the bound session or null)
    and `section_artifacts` — `{"03"|"10": {source}, "01": {source:"request", text?, version?,
    last_signed?, prose_diff?}, "12"|"11": {source:"baseline_section", text?, version?, last_signed?,
    prose_diff?}}`, composed by `_helpers.dossier_section_artifacts` from the product baseline row +
    the newest resolved `section_ratification` snapshot; `prose_diff` comes from the one shared
    `_helpers.prose_diff` the delta route also calls. A missing row/snapshot omits fields.
    → spec phase-b/63 (unit U14, ADR 0192 §3): `"01"` gained the same baseline-field composition as
      `"12"`/`"11"` (via the shared `_merge_baseline_fields` helper) — `source` stays `"request"`,
      never `"baseline_section"`, since §01 is not a direct-ratify section. The §01 card renders this
      only while the section is `pending_review` (the intake card); at the closing go/no-go the card
      switches to the RICE estimate block instead (see also `feature_score`/`risk_score` below).
```

**Why the hand-off is stored, not a message.** The §05 version it was cut from must stay
resolvable after §05 moves on, so that a later disagreement is attributable to a specific picture
of the product (ADR 0094 §3). `dossier_handoffs` was created by `tasks/06`'s migration `0042` —
`tasks/07` only writes the row.

**Not verified:** live SPA rendering of the panel and hand-offs against a real backend (no
browser run this session — backend criteria verified via a throwaway `TestClient` test, deleted
after, K7); Postgres (same pre-existing `alembic_version` wall as `0040`–`0042`).

## R15b — Release readiness: the PR goal review and the human close ✅ — [ADR 0230](../../../decisions/0230-the-app-holds-no-merge-decision-release-readiness-reviews-every-pr-against-the-request-and-a-person-closes.md)

```
Verification passes (QA approves test_coverage) → _approve_dossier_gate → _open_next_sequence_step
  → request_sequence(...).live_stage == "release_readiness"
  → enqueue_pr_goal_reviews(conn, org, dossier)          # also from _maybe_open_closing_gate (legacy go-live)
      for link in request_pr_links(dossier):              # never dossiers.pr_url
          link has a pr_reviews entry? → skip             # auto-review once per link
          enqueue_pr_goal_review(..., trigger="release_readiness")
              pr_goal_review_in_flight? → None             # one queued/running job per link
              set_pr_review(status=queued) → db.create_job("pr-goal-review", --org-id --dossier-id --pr-url)
  → _maybe_open_closing_gate → second feature_scope (no merge-ledger wait)
      compute_request_action_state → next_action {item_id: "section-01"}  # the closing go/no-go; a pr-goal-review job never counts as job_running (2026-10-03)
PUT /api/dossiers/{id}/pr-url (add) or POST /api/runs (build report) → _open_next_sequence_step → same enqueue (a link added while live)
POST /api/dossiers/{id}/pr-reviews {pr_url}  ("Review again": Tech Lead / admin, 404 not a link, 409 in flight)
  → enqueue_pr_goal_review(..., trigger="review_again")
worker: agent-cli pr-goal-review
  link still on the request? else exit 0, no model call, no comment
  set_pr_review(running) → start_run_record(action="pr-goal-review", dossier_id)
  org-scoped repo connection → resolve_git_credential → fetch_pr_diff_via_api (full diff) → cap_diff(160,000)
  criteria: latest live feature_spec (this repo's first; signed, else draft — labelled)
  build report: request_build_evidence()["builds"][link] ; verification: newest test_coverage + _test_coverage_test_plan
  PrGoalReviewAgent.review → {criteria[verdict,evidence], changes, summary, recommendation (derived: ready iff all met)}
  failure anywhere → set_pr_review(status=failed, error=plain words), run failed, return 1
  upsert_sticky_pr_comment(header="pr-goal-review")  # list/POST/PATCH issue comment only; 403 → comment.error
  set_pr_review(status=done, ...) → finish_run_record(succeeded)
GET /api/dossiers/{id} → pr_reviews = pr_reviews_view (current links only; stale in-flight entry → failed)
closing feature_scope resolved → close side-effects unchanged; stage_gate_passed("release_readiness") reads only it
```

Advisory by construction: nothing in this flow resolves, blocks or reopens an approval.

## R16 — The `seam_change` callback and the callback benchmark ✅ — [ADR 0094](../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §4/§5/§6/§7

Unit D8 · spec [phase-d/17](../../specs/phase-d/17-product-brain-and-block-roster/tasks/08-seam-change-approval.md)
`tasks/08`+`tasks/09` (session B5, **built 2026-09-06**). `tasks/08` is the mid-flight callback;
`tasks/09` was the close-time drift check. **Since [ADR 0250](../../../decisions/0250-the-close-asks-no-drift-question-what-the-work-did-not-meet-goes-into-the-digest-and-the-two-human-stops-are-level-1-and-go-no-go.md)
(2026-10-03) the close opens no `drift_check`**; the two mandatory touchpoints are R15's level-1
gate and the closing go/no-go. No migration in either task: `seam_change` and `drift_check` are
`type` values on the existing `approvals` table (migration `0070` only withdrew the pending
`drift_check` rows).

```
POST /api/seams/{seam_key}/changes   {product_id, dossier_id, repo_connection_id?,
                                       breaks_existing_callers, proposed_change?,
                                       caused_by_unknown_consumer?}
  breaks_existing_callers is REQUIRED (422 if omitted) and taken VERBATIM — the platform holds
  no seam schema (ADR 0093 §1) and computes nothing here (grep for infer/predict/auto-detect
  over this path returns nothing, Review Note 6)
  → db.create_seam_change_approval(...)  — type='seam_change', run_id NULL, tenant_id = org,
    persona/assigned_to from the seam's owner_persona through dossiers.claims_json.
    patch_data = {product_id, seam_key, dossier_id, proposed_change, consumers (with each
    evidence), consumers_state, consumers_message, breaks_existing_callers,
    unknown_consumer_caused, notified_connections: [], notification_incomplete, landed: false}
  → IF breaks_existing_callers: notifications.notify_seam_change_consumers(...) — every
    connection holding a block_realizations row for a consuming block, ONE call per connection,
    through P4's notify_approval_created (no second notifier) — fires BEFORE the approval
    resolves. An evidence='unknown' consumer contributes no connection (it has no block to
    realize) and the payload is marked notification_incomplete=true; the platform NEVER
    renders "no consumers" for that case (ADR 0093 §5)
  → unticked: zero notifications, approval still opens

POST /api/approvals/{id}/approve   (type == seam_change)
  → _helpers._approve_seam_change  (assignee-or-admin substitute against the raising dossier)
    1. apply proposed_change.fields to product_seams (db.upsert_product_seam) and
       proposed_change.consumers to seam_consumers (db.upsert_seam_consumer)
    2. resolve_approval(approved)
    3. agent_core.agents.product_import.derive_section_05_from_roster(...) — the UNMODIFIED
       ADR 0048 input gate; bumps baseline_sections."05".version and stales its signer via D3's
       untouched recompute_section_staleness (best-effort — a missing model logs and never
       fails the approval)
    4. IF breaks_existing_callers: re-notify every consuming connection that it LANDED;
       patch_data.landed = true

POST /api/approvals/{id}/reject   (type == seam_change)   → writes NOTHING — seam and consumers
  untouched, no §05 re-derivation, no landed notification (assert seam.updated_at unchanged)

--- dossier close (no new route; hooked into the existing closing feature_scope approve) ---
  → benchmark.write_actual_touches(conn, org, dossier)
      actual = seams named by this dossier's seam_change approvals + their provider/consumer
      blocks + describing_section, UNION sections this dossier actually ratified — real
      signals, NEVER copied from `predicted` (task 09 Step 1). §03 is EXCLUDED
      (`benchmark._NOT_A_TOUCH_SECTIONS`, 2026-09-18): since ADR 0151 §1 dropped the PM's
      `feature_spec` gate, level-1 approval ratifies §03 on every dossier, so its status is
      an automatic consequence of the flow, not a signal of what the work touched — and
      §03, a dossier section, is never a block's or seam's describing_section and so never
      lands in `predicted`. Counting it opened a drift_check on EVERY close
  (no drift_check opens — ADR 0250 §1; `open_drift_checks` is removed)
  → _close_bound_session_for_dossier → _write_session_digest_stage1 → _assemble_decision_record
      record["not_met"] = {unpredicted, unreached} from benchmark.touch_difference (the same
      sets the benchmark counts) + every PR-review criterion whose verdict is not `met`
      (request_pr_reviews, status done).  Rendered as `### Not met at close` inside
      `## The decision record` — deterministic, no model call; Stage 2 keeps the record
      block verbatim, and `close-update` reads it in the stored digest

Old drift_check rows only (history; none open since migration 0070 withdrew the pending ones):
POST /api/approvals/{id}/approve   (type == drift_check)  → classification="fine".
POST /api/approvals/{id}/reject    (type == drift_check)  → classification="something_wrong";
  the reject reason is the note.  NEITHER writes section text.

GET /api/products/{id}/benchmark   → agent_monitoring.benchmark.compute_benchmark — COMPUTED AT
  REQUEST TIME from approvals + dossier_touches, no cache, no stored score:
    - callbacks per feature = seam_change approvals grouped by raising dossier_id
    - unknown_consumer_callbacks = the subset whose patch_data.unknown_consumer_caused is true
    - matched / unpredicted / unreached predicted-vs-actual counts, human_classification
      (fine｜something_wrong｜not_classified): an answered old drift_check keeps its answer;
      a difference with no answer (no drift_check, or a withdrawn one) is not_classified —
      never "pending" (ADR 0250 §3).  No miss count.
    - joint_reading: low callbacks + predicted≈actual = success; low callbacks + predicted≠actual
      = silent drift — the two signals are reported side by side, never one collapsed score
  It gates NOTHING — no threshold, no warning banner, no blocked dossier anywhere in this path
```

**Why the benchmark reads `approvals` + `dossier_touches` directly instead of a stored
aggregate.** A cached number is exactly the "collapsed score" ADR 0094 §5 warns against, and a
periodic recompute job would be the poller ADR 0068 forbids. Two consecutive calls after a new
`seam_change` row reflect it immediately — no invalidation step exists because nothing is cached.

**Not verified this session:** Postgres (same pre-existing `alembic_version` wall as
`0040`–`0042` — no migration in this pair of tasks, so the wall is unchanged, not widened); a
real LLM call for the seam-change approve path's §05 re-derivation (a stubbed `BaselineDeriver`
and a stubbed LLM-client factory were used — the version-bump and staleness behaviour are
model-independent, same posture as R15); live email/Slack delivery for
`notify_seam_change_consumers` (P4's own channels are best-effort and already unverified live —
this session verified the call count, not delivery); live SPA rendering of the `seam_change` /
`drift_check` panels and the benchmark table against a running backend (`tsc -b` and
`npx vitest run` — 47 passed, unchanged — are the signals; no browser this session).

---

## R17 — The derived yellow label ✅ — [ADR 0099](../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md) §4 + [ADR 0039](../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)

Unit D10, spec phase-d/19 `tasks/03`+`tasks/04` (session B2, 2026-09-06). Yellow is a **query,
not a state machine** — the same shape as the callback benchmark (R16): computed from real
signals on every read, stored nowhere, and gating nothing.

```
DECLARE A PACKET ABSENT (tasks/03)
  POST /api/packets/absent  {type, subject_id, reason}
    reason blank/whitespace           → 400  (an unexplained absence is the thing this prevents)
    type not one of the six           → 400  (names the six)
    else → db.create_packet(producer='absent', produced_by=NULL,
                            payload_json={"reason": …}, status='signed', signed_by=caller)
  `absent` is a FIRST-CLASS producer value, not a missing row (ADR 0099 §4, Review Note 1).
  db.create_packet now rejects any producer ∉ {agent, customer_upload, absent} (both backends).
  Declaring absent writes ONE packet row and touches nothing else — no run is failed, no gate moves.

"HERE IS WHAT WE NEED FROM YOU" (tasks/03)
  GET /api/dossiers/{id}/required-packets
    → per required type: the declared shape (packet_types), the owing persona, that persona's
      assignee (dossiers.claims_json), and the current packet or null
    required set = the full six types until phase-d/19 tasks/06 lands the computed persona set
      (`required_set_source` says exactly this)

CUSTOMER UPLOAD + THE BOUNDED SHAPE REVIEW (tasks/07, session B4, 2026-09-06)
  POST /api/packets/upload  {type, subject_id, document, repo_connection_ids?}
    document JSON > 256 KiB           → 413  (nothing stored)
    type not one of the six           → 400  (names the six)
    else → the bounded class-C shape-review pass runs BEFORE the row is written
             (agent_core/packet_shape_review.py::review_shape — ADR 0083 shape, NOT a new agent;
              workload class C: model glm-5p3-flash, temp 0.2 (ADR 0116), grammar mode; agent key "shape_review"
              added to class C, ADR 0069):
               - any required field absent/empty       → verdict "missing_fields" (deterministic, no model call)
               - else one model call                   → "usable" | "thin" + the field list
               - the pass raised / timed out / off-contract → ShapeReviewUnavailable
           then db.create_packet(producer='customer_upload', produced_by=<caller>, status='draft',
                                 payload_json = document + {shape_review: {verdict, fields}} on success,
                                                 or document alone on ShapeReviewUnavailable)
  THE REVIEW INFORMS; IT NEVER SIGNS (ADR 0035, ADR 0099 §5, VD9).  A 'usable' verdict leaves the
  packet 'draft'.  Only POST /api/packets/{id}/sign — a human — moves it to 'signed'.  No auto-sign
  branch, no config that creates one (grep: the sole caller of sign_packet is api_sign_packet).
  Storing the document never depends on the review succeeding.

COMPUTE YELLOW (tasks/04, extended by tasks/07)  —  agent_monitoring/yellow.py::compute_yellow(conn, org_id, subject, *, inputs=())
  subject = (subject_type, subject_id).  Reads the current (non-superseded/withdrawn) packet
  per type for the subject.  A subject is yellow when any current packet is:
    - producer == 'absent'                                    → reason condition "absent"
    - status  == 'signed'                                     → clears (a human ratified it, ADR 0099 §4)
    - unsigned & producer == 'customer_upload':
        shape_review.verdict ∈ {thin, missing_fields}         → "shape_review_thin_or_missing"
        no shape_review verdict (review unavailable/not run)  → "unreviewed_upload"
        verdict == 'usable'                                   → "unsigned"
    - unsigned, any other producer                            → "unsigned"
  PROPAGATION is by walking, not stamping: each pair in `inputs` has its own reasons folded in,
  re-walked on every call.  A release view showing yellow re-walks; it never reads a stored flag.
  It issues only SELECTs — zero INSERT/UPDATE/DELETE during a computation (asserted by a
  write-counting connection wrapper in tests/agent_monitoring/test_yellow.py).

  Call sites, all render-or-response (NONE gates — ADR 0039):
    GET /api/dossiers/{id}                 → response field  "yellow"
    GET /api/runs/{run_id}                 → response field  "yellow"  (the run's dossier, if any)
    GET /api/dossiers/{id}/required-packets → response field "yellow"
  No caller raises, returns non-zero, or branches to a refusal on the result.
```

**Why yellow has no column.** A stored flag must be re-written on every event that could change
it — a packet signed, superseded, uploaded, declared absent, a shape review returning — and the
first missed event makes it lie (ADR 0099 rejected alternative). Deriving it costs one
`list_packets` per subject and cannot go stale. There is no "clear yellow" action because there
is nothing stored to clear: it clears when the condition clears, on the next read.

**Not verified this session:** Postgres (`PACKET_PRODUCERS` guard mirrored into `db_postgres.py`
by inspection; no live PG — same wall as every D8/D9/D10-B1 session; no migration in B2, so the
wall is unchanged); live SPA rendering of the packet inspector's declare-absent form and the
yellow label against a running backend (`npx tsc --noEmit` clean; API-level tests are the
signal, no browser).

---

## R18 — The admission boundary reaches every gate: the `cloud_change` consumer + the completeness invariant ✅ — [ADR 0103](../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §6/§7

Unit D13, spec phase-d/22 `tasks/05`+`tasks/06` (session B3, 2026-09-06). Closes the unit: the
last of D11's four deliberately-unwired consumers (`deployment_view`), and the invariant that
proves the whole set — this row plus B1's `feature_intent`/ratified-set spine and B2's
`test_plan`/`repo_handoff` — is wired, rather than asserted in prose.

```
INFRASTRUCTURE PRODUCES, NO CHECK (VD11) — agent_core/cli/infra.py::_cmd_infra_audit_inventory
  `agent-cli infra-audit --cloud <c> [--question ...] [--live]`, non-dry-run success:
    db.create_packet(type='deployment_view', producer='agent', produced_by='infrastructure',
                      subject_type='dossier' (the registry's fixed shape — no dossier is invented;
                      subject_id is a synthetic 'cloud:<cloud>' key, not a dossier row),
                      payload_json={resources, drift?}, status='draft')
  Prints the packet id. A human with the `sre_ops` slot signs it through D10's existing sign
  route — no new signing path. Infrastructure consumes nothing and proposes nothing — it gets
  no admission call at all (grep: no `require_admitted_packet` / `admit-packet` reference in
  agent_core/agents/infrastructure.py or claude_plugin/skills/infrastructure/SKILL.md).

DEVOPS CONSUMES BEFORE POSTING (VD11) — every caller of hosted_client.post_cloud_proposal
  `agent-cli infra-propose --packet-id <id> ...` (BREAKING — new, optional-shaped flag but a
  REQUIRED one on this path), and the two pipeline proposal commands that also reach
  `post_cloud_proposal` (`pipeline-rerun-proposal`, `pipeline-author` — DevOps is one agent
  regardless of which read produced the proposal): each calls
  agent_core.packet_admission.require_admitted_packet(packet_id, expected_type='deployment_view')
  BEFORE building or posting the proposal. Missing/unsigned/wrong/unreachable ⇒ exit 1, the
  four-part diagnostic, NO HTTP POST, NO `cloud_change` approval. No override flag. Signed ⇒
  proceeds exactly as R12b (unchanged) — one `cloud_change` approval, SRE/Ops assignee.
  No hosted-side guard was added — `_approve_cloud_change_gate` / `_require_cloud_change_approver`
  are untouched; the one enforcement site is here, in the runtime, before the post (VD11).

SRE GETS NEITHER (VD11 / ADR 0061 §1) — agent_core/agents/sre.py, claude_plugin/skills/sre/SKILL.md
  No packet, no admission call, no Step 0 — a problem-finder that opens no approval has no gate
  to guard. Adding one here is the specific error spec Review Note 9 exists to catch.

THE COMPLETENESS INVARIANT (tasks/06) — agent_monitoring/packet_types.py
  PacketTypeSpec gains `producer_call_site` / `consumer_call_site` (dotted paths) for all six
  registered types. `verify_packet_wiring()` imports and resolves both for every type — frozen-
  dispatch style, RAISES `RuntimeError` naming the type and the path on any failure, never warns.
  `agent-cli doctor` runs it and reports per-type wiring alongside the existing hosted-reachability
  probe — except where `fastapi` is not installed (a customer install without the `monitoring`
  extra), where it reports the check as skipped (still passing) rather than failing on the import. Three agent outputs (Product Understanding, Change Impact, Incident Learning → Code
  Correction) are recorded in the module docstring as legitimately outside the packet model
  (VD12) — Incident Learning's the one place a seventh type may be argued, gated on unit A2.

  | Type | Subject | Producer call site | Consumer call site |
  |---|---|---|---|
  | `feature_intent` | dossier/run | `agent_monitoring.db.create_packet` (the generic D10 upload/create/sign routes; the ticket-ingress producer was retired, [ADR 0226](../../../decisions/0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md)) | `agent_core.cli.plan_build.cmd_plan` (the human path's `--packet-id`; **not owed by a ratified set** since [ADR 0225](../../../decisions/0225-a-ratified-persona-owes-only-the-documents-the-flow-produces-a-sign-off-persona-owes-no-packet.md), 2026-09-28) |
  | `feature_spec` | dossier/run | `agent_core.cli.plan_build._run_feature_planning` | `agent_core.cli.plan_build.cmd_build` |
  | `ux_intent` | dossier | `agent_monitoring.db.create_packet` (human-produced only, generic route) | none owed since [ADR 0225](../../../decisions/0225-a-ratified-persona-owes-only-the-documents-the-flow-produces-a-sign-off-persona-owes-no-packet.md) (2026-09-28) — the UX Designer's contribution is the `ux_intent` **gate**; `verify_packet_wiring` still resolves `_admit_ratified_set` |
  | `test_plan` | dossier | `agent_core.cli.qe_draft.cmd_qe_draft` (hosted `qe-draft` job, unit U18) | none at Step 0 (`_admit_ratified_set` excludes it); QA signs it at Verification's `test_coverage` gate — the merge-gate admission is gone ([ADR 0230](../../../decisions/0230-the-app-holds-no-merge-decision-release-readiness-reviews-every-pr-against-the-request-and-a-person-closes.md) §7) |
  | `repo_handoff` | dossier | `agent_monitoring.api._helpers._approve_level_1_decision` | `agent_core.cli.plan_build.cmd_level_2` |
  | `deployment_view` | dossier (fixed shape; no dossier row exists) | `agent_core.cli.infra._cmd_infra_audit_inventory` | `agent_core.cli.infra.cmd_infra_propose` |
```

**All four of D11's deliberately-unwired consumers are now closed**, verified in one transcript
(`plan --request` with no packet refuses `feature_intent`; `build --dossier-id` on a QA-ratified
dossier refuses `test_plan` before `feature_build_pr` opens, with the draft PR left named and
zero approval rows; `level-2` with the wrong `--repo-connection-id` refuses `repo_handoff`
(`wrong_addressee`); `infra-propose` with no `--packet-id` refuses `deployment_view`) — four
non-zero exits, four diagnostics, ad hoc (K7 — the transcript is in the phase-d implementation
log's phase-d/22 entries), boundary-monkeypatched
at the hosted-HTTP seam the same way the B1/B2 verify scripts were.

**Not verified this session:** live cloud credentials / a real hosted app (the hosted-HTTP
boundary is monkeypatched throughout, as above); Postgres (same wall as every prior D8–D13
session).

## R19 — Recycle regenerates a packet from the reviewer's reason ✅ — [ADR 0102](../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md) §2

Unit D12, spec phase-d/21 `tasks/02`. Dispatches on the packet's **producer**, not only its
type — the same type can arrive from an agent, a customer upload, or a declared absence (D10).

```
POST /api/approvals/{id}/decision {decision: "recycle", packet_id, reason}
  agent_monitoring.api._helpers.resolve_approval_decision
    -> before touching the row: resolve target packet (packet_id, or approval.patch_data
       fallback keys); packet.type in {repo_handoff, feature_intent} => ValueError/400
       (VD10/VD11) — no job, no packet row change, approval stays pending
    -> reject_approval() + db.set_approval_decision(..., "recycle")   [same as plain reject]
    -> _regenerate_recycled_packet(conn, org_id, packet, reason):
         packet.producer == "absent"          -> notify_approval_created("packet_recycle", ...)
                                                  re-ask; NO packet row created, NO job (Step 5)
         packet.producer == "customer_upload" -> notify_approval_created("packet_recycle", ...)
                                                  carries `reason`; NO job (Step 4)
         packet.producer == "agent"           -> unit R19 tasks/05 (VD11): if `_recycle_argv`
                                                  names only a local `--repo-path` and no
                                                  `--repo-connection-id` (a pre-R19 stash) ->
                                                  db.set_approval_reason(approval_id, ...); NO
                                                  supersede, NO job — never replayed against /app
                                                  else: db.mark_packet_superseded(packet.id)  [eager —
                                                  a failed regeneration job then leaves the old
                                                  packet inert and the failure visible, never
                                                  auto-retried, Review Note 5]
                                                  argv = packet.payload_json["_recycle_argv"]
                                                       + ["--recycle-of", id, "--recycle-reason", reason]
                                                  enqueue_job(payload_json["_recycle_action"], argv, org_id)

THE THREE REGENERABLE TYPES (an on-demand agent producer exists) — the reason is folded into
the producer's actual input, not just recorded, and the producer stashes `_recycle_action` /
`_recycle_argv` on every packet it writes (recycle or not) so a *later* recycle has something
to replay:
  | Type              | `_recycle_action` | Producer (re-invoked)                              | Reason folded into |
  |-------------------|--------------------|-----------------------------------------------------|---------------------|
  | `feature_spec`    | `plan` / `level-2` | `agent_core.cli.plan_build._run_feature_planning`    | the feature request text |
  | `test_plan`       | `qe-draft`         | `agent_core.cli.qe_draft.cmd_qe_draft` (unit U18)    | n/a — the reason is recorded (`--recycle-reason`) but not yet folded into the draft's own input |
  | `deployment_view` | `infra-audit`      | `agent_core.cli.infra._cmd_infra_audit_inventory`    | the narration question |
  On success each calls `db.supersede_packet(recycle_of, ...)` — new packet `version` = old + 1,
  `supersedes` = old id; old packet re-asserted `superseded` (idempotent with the eager mark
  above).

NO CASCADE (Review Note 4) — nothing derived from the recycled packet is touched, marked, or
enqueued for; D2/D3's staleness machinery surfaces the consequence, exactly as it does today.
`ux_intent` has no agent producer at all (registry-fixed) — every packet of that type arrives
via `customer_upload` or `absent`, so it never reaches the agent branch above.
```

**Verified** ad hoc against a throwaway SQLite DB (K7 — the transcript is in the phase-d
implementation log's phase-d/21 entry): every recycle path above exercised — one job per recycle
with the reason verbatim in argv, downstream packets untouched, `ValueError` (400) on the
non-replayable types, no packet row or approval side effects.

**Not verified this session:** the regeneration job actually running to completion (the
subprocess `agent-cli <action> <argv>` itself — LLM calls, sandbox tests, live cloud reads);
Postgres; the SPA's recycle confirmation UI (Step 8 — a distinct, deliberate action naming the
agent that will re-run, never auto-retried) is not built this session.

## R20 — WikiSkill: a terminal close compiles page 6 + the per-agent skills ✅ — [ADR 0112](../../../decisions/0112-skills-are-compiled-from-completed-work-one-product-digest-one-product-wiki-per-agent-unsigned-skills.md) §4/§5/§6/§8

Unit D18, spec phase-d/27 `tasks/03` + `tasks/04`. Two legs: the **compile** (a terminal
close ⇒ a bounded class-C pass rewrites the wiki) and the **materialization** (a run ⇒ the
compiled skills land in the working tree, never committed).

```
LEG 1 — compile (at terminal close ONLY; a recycle enqueues NOTHING — VD6/VD8)
  closing-gate approve  -> _approve_dossier_gate -> _record_experience_entry(event="closed")
                        -> `close-update` job (shipped only; kill, recycle and the admin hand-close never enqueue it)
  kill (dossier subject)-> resolve_approval_decision -> _record_experience_entry(event="killed")
    _record_experience_entry:
      db.write_experience_entry(...)                    [outcome half, ADR 0112 §2]
      if event in {closed, killed}:                     [NOT recycled]
        db.create_job(action="compile-skills",
                      args_json={argv:["--tenant", org, "--work-kind", kind]})   best-effort
  orchestrator (JobWorkerPool) -> subprocess: agent-cli compile-skills --tenant .. --work-kind ..
    agent_core.cli.skills.cmd_compile_skills:
      entries = db.list_experience_entries(org, work_kind)
      if not entries: exit 0  (NO-OP — fresh tenant loads the shipped SKILL.md, Review Note 7)
      wiki.ensure_wiki_seeded(org)
      authored = pages 1-5 (READ context)   learned = every learned:<kind>   skill_rows = agent:*
      client = load_config(agent="skill_compile") -> class-C model/temp/reasoning_effort pinned
               (ADR 0069, ADR 0156 — effort `low`; unpinned, GLM-5.3's unset default burned the
               whole 4000 ceiling on reasoning and returned no content — prod 2026-09-25)
               (no creds -> exit 1, NOTHING written — Review Note 5)
      learned:<kind>:  digest == stored input_digest ? SKIP (zero calls, zero version bump)
                       else compile_learned_page(SkillCompileInput, llm_client) -> one call
                            db.upsert_wiki_page(origin="compiled", input_digest=..)
      each agent:<key>: digest == row.input_digest ? SKIP
                        else compile_agent_skill(..) -> one call ; upsert origin="compiled"
      any SkillCompileUnavailable -> logged, previous row stands, job exits non-zero

  skill_compiler.py is HANDLE-FREE (VD7): SkillCompileInput is a closed 7-field set (import-time
  guard); grep for sqlite3|psycopg|agent_monitoring|subprocess|requests|httpx|Path( is empty;
  exactly one LLMClient.call site; the AUTHORED_PAGE_KEYS guard (not the prompt) keeps pages 1-5
  un-writable (VD9). Nothing it writes is signed / stale / a gate (VD10).

LEG 2 — materialize (one hosted read per run; ADR 0096 §6 shape reused)
  agent-cli onboard-repo (--repo-path / reindex), org-scoped:
    cmd_onboard_repo resolves compiled_skills:
      customer runtime (AGENT_PLATFORM_API_URL/_PAT) -> hosted_client.get_compiled_skills
                                                        GET /api/wiki/pages?scope=agent:*&origin=compiled
      hosted worker (DB) -> db.list_wiki_pages(origin="compiled") filtered scope=agent:*
      any failure / no tenant / empty -> None  (fall back)
    RepoOnboarder.run -> after materialize(): skill_materializer.materialize_compiled_skills(
        clone_dir, fetched=compiled_skills)
      for each of the nine shipped agent keys:
        fetched has a compiled body ? write it, source="hosted"
        else                         write claude_plugin/skills/<key>/SKILL.md, source="fallback"
      -> <repo-profile-dir>/skills/<key>/SKILL.md   (.sdlc-agent*/ — git-ignored, NEVER committed)
    best-effort: a materialization failure never fails an onboard (VD11)
```

**Verified** ad hoc (K7 — the transcript is in the phase-d implementation log's D18 entry);
the `scope=agent:*` prefix route verified via the in-process TestClient.

**Not verified this session:** a live hosted deployment answering `get_compiled_skills` (the
fetch was exercised against the in-process route, not a live hosted app); a real class-C model
call producing a compiled body (the pass ran against a stub `LLMClient`); Postgres.

## R21 — The product description **and §11** are derived once, off the clone ✅ — [ADR 0135](../../../decisions/0135-the-product-description-is-derived-from-product-scoped-stored-inputs-not-from-one-repositorys-clone.md) §1/§2/§3 + [ADR 0136](../../../decisions/0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md) §1/§2

Gap **G4** · spec [phase-d/28](../../specs/phase-d/28-product-scoped-baseline-derivation/spec-plan.md)
`tasks/01`+`tasks/02`, 2026-09-15 · stream `agent-context`. **Replaces** unit D1's per-clone
onboarding step (`cli/onboard.py::_derive_onboarding_baseline_sections` + the `derive_baseline`
callback, both deleted). Arc42 **01/03/12** describe the *product*; before this they were drafted
from whichever repository onboarded last, against a **product-scoped** stored `input_digest` that
could therefore never match once a second repository existed — so every onboard or re-index of any
repository redrafted all three, bumped `version`, and staled every signature through D3.

```
TRIGGER A: end of run_product_import (the ordered import) — beside _maybe_derive_section_05
TRIGGER B: end of cmd_onboard_repo's DB-direct `org_id` + `connection_id` branch — but,
             since unit U3 tasks/04 (ADR 0141 §3, VD12, 2026-09-16), gated by `--trigger`:
             it fires only for `first_read` once VD2's `all_read` turns true, and for
             `new_repo`. A `webhook`/`reread` trigger stops after `record_repo_connection_
             reindexed` — no derivation call at all. See R22 for the full gate; this
             section still describes derive_product_sections_from_inputs itself unchanged.
           ...both into ONE function. VD3: one derivation path, always, single-repo orgs included.

  → agent_core.agents.product_import.derive_product_sections_from_inputs(conn, org_id, product_id)
      0. resolve the LLMClient ONCE, up front — no credential ⇒ RAISE (the D11 hard-fail that
         moved off the clone with the derivation; deliberately NOT §05's swallowed helper).
         onboard-repo then exits 1 while the onboard itself stays `succeeded` — onboarding no
         longer needs a model at all.
      1. _load_product_inputs(conn, org_id, product_id)   — NO clone, NO codebase map (ADR 0135 §4; ADR 0015 §5)
           roster            = product_blocks + product_seams(+seam_consumers) + block_realizations,
                               each realization's repo_connection_id resolved to its connection's
                               (remote_url, scan_root)                        [ADR 0143 §4]
           connections       = every repo_connections row, each with its top-level README* rows
                               from doc_mirror_files (unit D7) — a README-less connection is a
                               NAMED entry with empty prose, never omitted
           profile_answers   = get_profile_answers (unit D6)
         every collection key-sorted at the loader, so DB row order cannot move the digest;
         a repository's key is (remote_url, scan_root) — NEVER repo_connection_id, which is
         re-minted on every delete + re-add and is absent from the document  [ADR 0143]
      2. for section in ("01", "03", "12"):
           assemble_input_document(section, roster=, connections=, profile_answers=)
           compute_input_digest(section, doc, prompt_version)        [01/03/12 → prompt_version 4]
           stored baseline_sections row carries that digest?  → SKIP: no model call, no write,
                                                                 version untouched
           else  BaselineDeriver.derive → upsert_baseline_section → (version moved?)
                 D3's recompute_section_staleness       — all four reused UNMODIFIED (VD4)
```

Since 2026-09-19 the version bump inside `upsert_baseline_section` also withdraws any still-pending
sign-off request for that section opened against an older version (`status='withdrawn'`,
`decision='stale'`, [ADR 0168](../../../decisions/0168-a-sign-off-request-whose-section-was-redrafted-is-withdrawn-by-the-system.md)),
in the same write and before D3 runs. This holds for every caller of the upsert, not just this flow.

Section **11 joined this same flow on 2026-09-15** — gap **G4b**, [ADR 0136](../../../decisions/0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md) §1,
spec [phase-d/29](../../specs/phase-d/29-product-scoped-risk-section/spec-plan.md) `tasks/01`+`tasks/02`.
It is a named second block **inside `derive_product_sections_from_inputs`**, not a second entry point
(VD1/VD4): same trigger, same single up-front LLM client, same four-step tail. Only its input
document differs, and it is loaded separately and lazily:

```
  _load_product_incident_inputs(conn, org_id, product_id)   [sorted by (remote_url, scan_root) at
      every repo_connections row in the org                  the loader — ADR 0143, never by the
        + its doc_mirror_files rows under `incidents/`        re-minted repo_connection_id]
                                                           [files sorted by file_path; D7/ADR 0075]
      → {"connections": [{remote_url, scan_root, incident_files: [...]}, ...]}
           ^ a connection with no incidents is a NAMED entry with an empty list, never omitted

  no incident file anywhere in the product?  → SKIP, reason="empty_corpus"
                                               no draft, no row, no model call, no exception
  else  assemble_input_document("11", incident_connections=…)   [prompt_version 4]
        → the same compute_input_digest / skip-if-equal / derive / upsert /
          recompute_section_staleness tail as 01/03/12, reused UNMODIFIED
```

The corpus is **never** filtered to one PR's modified files and **never** read through
`IncidentLearningAgent` (that agent reads the *clone* and matches modified files — it is the
dossier-scoped path being removed). The **reliability digest is not an input**: it attaches to the
§11 ratification gate, and two independently-cadenced triggers must not both be able to bump one
section's version (ADR 0073 stands).

Section **10** is now derived by **nothing** ([ADR 0136](../../../decisions/0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md) §2): it has no agent producer, stays a
valid `BASELINE_SECTIONS` key for the ingest and hand-authoring paths, and is authored through
`POST /api/baseline/sections`. `assemble_input_document("10", …)` **raises** — asking for its input
document is a bug and fails loudly rather than returning a stale shape.

Section **05** keeps its own derivation, prompt and trigger, byte-unmodified (VD6).

**Verified** ad hoc (K7 — the two-connection and one-connection fixture transcript is in the
phase-d implementation log's phase-d/28 entry).

**Not verified:** a live hosted onboard/re-index end-to-end against a real model and a real product
with several connected repositories.

## R22 — When understanding runs: first read, all read, new repo, a click — never a push ✅ — [ADR 0141](../../../decisions/0141-product-shows-a-parts-tree-understanding-re-runs-on-a-click-or-a-new-repo-never-on-a-push.md) §2/§3

Unit U3 `tasks/04`, spec [phase-b/41](../../specs/phase-b/41-repos-in-settings-ai-led-understanding-on-product/spec-plan.md), 2026-09-16 · stream `agent-context`. Narrows R21's Trigger B and folds
`tasks/03`'s interview passes (`run_repo_pass`/`run_cross_repo_pass`/`run_fit_pass`,
`agent_core/onboarding_interview.py`) into `cmd_onboard_repo` for the first time — the
call site was dead (`ImportError`) until this session (VD12).

```
--trigger, threaded end to end (enqueue_reindex_job → job argv → cmd_onboard_repo):
  cmd_reindex_push (the push webhook fan-out)        → enqueue_reindex_job(..., trigger="webhook")
  POST .../repos/{id}/reindex (Settings Re-read)      → enqueue_reindex_job(..., trigger="reread")
  POST .../repos/{id}/onboard (first connect)         → enqueue_reindex_job(..., trigger=None)  [derived]

cmd_onboard_repo, `--trigger` omitted → derived from this connection's + the product's history:
  connection.last_reindexed_at already set?             → "reread"
  else product_profiles.last_understood_at already set? → "new_repo"  (a repo added after the fact)
  else                                                   → "first_read"

webhook | reread  → materialize()/`_finish()` run as always (repo_reachable, map_built [now
                     carrying VD13's folder report], docs_bridge); `run_interview` is left `None`
                     — NO interview call. Post-persist: record_repo_connection_reindexed only,
                     NO run_understanding call at all. 0 LLM calls, last_understood_at untouched.

first_read | new_repo → `run_interview` callback IS set → mid-onboarding, after map_built:
                     run_understanding(org_id, product_profile_id, "repo", repo_id=connection_id,
                                        clone_dir=, map_data=)
                       → onboarding_interview.run_repo_pass(evidence) — evidence built by
                         `_repo_evidence()`: detect_answers + the repository's mirrored doc
                         corpus under the ADR 0161 per-repo budget (walked from the clone, not
                         the not-yet-populated D7 mirror) + a config-file-NAME presence check
                         (names only, never contents) + build_folder_report_with_totals
                         (directories only, dot-directories excluded — VD13/ADR 0142)
                       → proposals stored via ingest_profile_answer(produced_by="auto"),
                         questions via create_product_questions — NO derivation, NO
                         last_understood_at stamp (that would break the new_repo check above —
                         VD12's "every pass sets last_understood_at" is read here as every
                         pass that completes a derivation cycle, not the bare repo pass; see
                         the 2026-09-16 implementation-log entry for the reasoning)
                     best-effort — `_finish()`'s existing try/except around `run_interview`
                     swallows a failure into the `interview` step's state, never fails the onboard

                     post-persist (record_repo_connection_reindexed already ran):
  first_read:          repos_readiness(conn, org_id)["all_read"] just turned true?
                          → run_understanding(..., "cross_repo")
                        else → nothing further this run
  new_repo:            → run_understanding(..., "new_repo", repo_id=connection_id)   [always]

  run_understanding("cross_repo")  → sync_roster_from_parts FIRST, so the pass reads THIS run's
                                      roster on a re-run rather than the previous run's
                                    → run_cross_repo_pass(product_evidence) — `_product_evidence()`
                                      reshapes _load_product_inputs (roster/connections/profile
                                      answers) + each drafted 01/03/12 baseline_sections row
                                    → store (ADR 0167: `cross_repo`/`new_repo` pass the model
                                      `existing_answers` WITHOUT "I don't know" rows; a proposal
                                      for one of those fields becomes an open, cited
                                      `product_questions` row — never an `auto` row) →
                                      sync_roster_from_parts (ADR 0159) →
                                      _maybe_derive_section_05 (best-effort; §05 is drafted from
                                      the roster and 01/03/12 embed §05's projection, so it goes
                                      first — without it the understand path left §05 undrafted
                                      forever, its only other callers being import-product and
                                      the seam-change resolve) →
                                      derive_product_sections_from_inputs (R21) →
                                      set_product_last_understood_at
  run_understanding("new_repo")    → run_fit_pass(new_repo_evidence, product_evidence) — the new
                                      repo's evidence is read back from STORAGE (clone_dir is
                                      gone by post-persist): its D7 mirror rows under the ADR 0158
                                      budget (already populated — report_docs_mirror ran earlier
                                      in `_finish`) + the folder report persisted on this
                                      connection's onboarding_state.steps.map_built.folders
                                      (preceded by the same pre-pass sync_roster_from_parts)
                                    → store → sync_roster_from_parts → _maybe_derive_section_05
                                      → derive_product_sections_from_inputs →
                                      set_product_last_understood_at

  sync_roster_from_parts(conn, org_id, product_id) — DB-side, NO model call, NO migration
  (ADR 0159). One product_blocks row per *ticked part* (repo_url + path, folder grain — not
  one per repository, which is import_repo_proposal's grain and stays its own) plus one
  block_realizations row each, resolved by matching repo_connections.remote_url to the part's
  repo_url. Spec phase-b/91 (ADR 0244 §3–§4): a part with a labelled proper ancestor in the same
  repo (segment-wise; the repo root is everyone's ancestor) writes NO block and NO realization —
  reported as `folded: [{path, into}]`, an already-stored block for it is left in place. After the
  blocks it writes SEAMS (supersedes ADR 0159 §3): each connection's `verified` `route` links in its
  repo docs (`"<METHOD> <path>"`, handler file in `target_path`) → seam `{provider_block_key}:{METHOD}:{path}`
  (`contract_kind http`), provider = the block of the longest ticked path holding the handler file,
  plus one `unknown`/`unknown` consumer row unless a `declared`/`derived` one exists; a stored seam
  with another provider is left (`seam_conflicts`), a link with no method or no ticked part holding
  its handler lands in `seams_skipped`; nothing is deleted. `run_understanding("cross_repo")` returns
  it as `roster`, and `understand-product` prints it. A stored block
  whose identity a human changed is left alone — this runs unattended, so it never halts on a
  conflict the way import_repo_proposal does. Idempotent: an unchanged parts tree writes nothing.
  `understand-product --fresh` (spec phase-b/91 VD10, Start fresh) first calls `db.clear_product_roster`
  (seam_consumers, product_seams, block_realizations, product_blocks — one transaction), then
  `_reread_repos_needing_docs(fresh=True)` (every read connection full-written, `offer_all` so every skip
  mark is re-offered), then this flow; the plain click never deletes a roster row.
  It runs BEFORE the derivation so §05 and 01/03/12 read the roster in the same run.
  Closes the gap where onboarding through the Product tab wrote no roster row at all.
  Unit U41 (phase-b/84 VD14): each block's `purpose` is the part's folder page `summary` from the
  repo docs (else the nearest parent page's, else the template sentence); a stored `purpose` is
  replaced only when it equals the template, that summary, or the summary before its last rewrite
  — anything else is a person's edit and stays.

  Either branch's credential hard-fail (moved off the clone with R21's, ADR 0135 §2 consequences)
  raises inside run_understanding; cmd_onboard_repo's try/except turns that into the command's
  loud, non-zero exit — never best-effort (Review Note 4), unlike the mid-onboarding repo pass.

click: POST /api/products/{id}/understand (admin-only, unchanged gate) enqueues an
       `understand-product` job (`--org-id`, `--product-id`) → agent-cli understand-product →
       cmd_understand_product → run_understanding(org_id, product_id, "cross_repo") — no read.

Journey payload (`_runtime_config_body`, GET /api/orgs/{id}/runtime-config): now also carries
`last_understood_at` (product_profiles row) and `code_changed_since_understood` (any connection's
last_reindexed_at newer than it) — the banner input `tasks/05`'s Product page renders.
```

**Verified** against a recording-stub `LLMClient` (no `pytest`/`vitest` this session — the user
runs and verifies both; the transcript is in the phase-b implementation log / the agent-context
ledger): the trigger matrix, the per-repo/cross-repo/derivation call pattern, the admin-only
click route, and the folder-report bounds all checked.

**Not verified:** Postgres; a live hosted push end-to-end; `tasks/05`'s Product page (not started
this session — it is the only remaining consumer of `code_changed_since_understood` and the parts
tree/questions UI).


**Unit U41 (phase-b/84, ADR 0233 §4) — the `repo_docs` step on every read, and the click's re-read.**
On the hosted path every read (`first_read`, `new_repo`, `reread`, `webhook`) ends `_finish` with the
`repo_docs` callback: `check_repo_docs_links` compares each stored link's file blob (`git ls-tree -r
HEAD`) with what was written — a moved blob or a missing file marks the link, and the page, `stale`.
`first_read`/`new_repo` also run the AI pass first (all pages in one transaction, or none — a failure
is the step's `error` and `cmd_onboard_repo` exits 1). A push never runs the AI. `cmd_understand_product`
(the click, admin "Re-run understanding") first re-reads, one connection at a time through the same
`cmd_onboard_repo` (`trigger="reread"`, `reindex=True`, `rewrite_stale_repo_docs=True`), every repo with a
`stale` page — a repo whose pages are all `current` is not read — rewriting only those pages and the
Overview, and (VD12 amendment 2026-10-01, `_reread_repos_needing_docs`) every repo read once that holds
**no** pages, with `write_all_repo_docs=True` so the AI pass writes all its pages as a first read would; a repo that cannot be read keeps its pages `stale`, its `repo_docs` step reads "couldn't
re-read: <reason>", the cross-repo pass still runs, and the command exits 1 naming it. One job, no
chaining; the route and its args are unchanged. Nothing waits on a stale page (ADR 0039).

**Spec phase-b/91 (U48, ADR 0244 §1) — a ticked folder is read in full, after a skip check.** In a full
write the labelled paths of the connection in the parts answer (`repo_docs.ticked_paths`) are *ticked*; every
folder under one that directly holds a non-never-open file gets a `folders/<path>` page at any depth, and its
files are read whole. One skip-check call per ≤ 400 new or changed files (prompt `skip_check.md`, key
`repo_docs`; input path + size + first 20 lines; a skip counts only for an offered path with a reason; any
failure → no skip, `skip_check_failed` in the step detail and a `warning:` line in the job output) precedes the
reads. A folder's files are packed in path order into calls of ≤ 60,000 characters (system + user), a larger
file is sent as consecutive "part i of n" slices, folders are written deepest-first, and a folder of more than one call
or with ticked subfolders gets one more call (`folder_summary.md`: its own notes + each subfolder's summary) for its
"what it does" line, so a part's purpose covers its subtree (spec 91 VD4, 2026-10-02); a failed call fails the repo's write (nothing half-written).
The page lists every file: read `` - `path` ``, `- Skipped: <path> — <reason>`, `` - `path` — not read: over 1 MiB ``
(each with a `file` link carrying `blob_sha`); a file whose blob equals a stored mark is neither re-offered nor
re-read when its folder is unchanged — that page keeps its summary and body, so a second run with no file
change writes identical pages. A folder of written docs (`.md .mdx .txt .rst`, no code) is read whole and
described (VD3). Folders outside the ticked set keep spec phase-b/84 VD9 exactly. The step records
`read_rules: 2` and `ticked_paths` (sorted) on a finished full write; a link check or partial rewrite carries
them forward from the connection's prior `onboarding_state`; `_reread_repos_needing_docs` full-writes a
connection read once whose `read_rules` is absent or < 2 or whose `ticked_paths` differ from the current ones.

**Unit U42 (phase-b/85) — the `brain_claims` step: retired** ([ADR 0254](../../../decisions/0254-the-web-apps-brain-claim-check-is-retired-and-its-stored-marks-are-dropped.md), unit U51, spec [phase-b/94](../../specs/phase-b/94-retire-the-web-apps-brain-claim-check/spec-plan.md)). Setup and "Re-run understanding" no longer check the drafted brain after `run_understanding`; no `brain_claims` step is recorded. `cmd_onboard_repo` exits 1 only when the product sections or the repo docs fail; `cmd_understand_product` only when a repo could not be re-read. The shipped-close pass opens its cards without marks, and the keep-or-remove route is gone.

**Unit U43 + D19 (phase-b/86, ADR 0235/0237) — the `close-update` job.** Enqueued by `_approve_dossier_gate`
right after the closing go/no-go writes its `closed` experience entry (best-effort; it can never undo or
block the close) and run by the worker as `cmd_close_update`. It refuses a dossier that is not closed. It
reads each PR link's `merged` flag from GitHub read-only, over `github` connections and `generic` ones whose
URL is on github.com (an import-made row), always through the GitHub App adapter; a PR that is not merged,
has no connection or no token is named in `skipped`, and a GitHub read that raises is a per-repo failure
(2026-10-01) — the other repos and the brain half still run. Output names repos `owner/name`, never the raw URL. Per connection with a merged PR it first refreshes the clone-cache mirror (`_clone.refresh_cache`, ADR 0193 §2b; best-effort, prints `code cache for <repo>: refreshed|created|skipped: …`), then makes the Re-run click's re-read
(`cmd_onboard_repo(trigger="reread", rewrite_stale_repo_docs=True, extra_repo_docs_pages=…)`), where the extra
pages are the stored `folders/<p>` pages that the PR's *added* files fall under, minus any already written
from a commit that contains the merge (`compare_commits`). It then writes the request's `decisions/request-<id>`
page and the `decisions` index line, then opens the brain proposal cards, and prints one JSON line
(`repos_updated`, `pages_rewritten`, `repo_adr_pages`, `cards_opened`, `skipped`, `failures`). A failed half
does not stop the other; any failure exits 1. A close with nothing merged prints "nothing merged for this
request yet — Re-run understanding after merging" and still proposes from the signed record. When something
merged, the brain half also reads the merged code (ADR 0251): each PR file's diff (`list_pull_request_files`
returns `patch`; same read, no second one) and the repo-docs pages the re-read rewrote, handed to
`propose_close_amendments(merged_code=…)`. The evidence check and the identifier check accept a line or name
from either source; the code wins where it disagrees. At most 60,000 characters of diff and 20,000 of pages;
what does not fit is named under "Not shown" in the prompt and in `skipped`, never cut silently. Approving a
proposal card writes and ratifies one new section version; rejecting writes nothing.
**Unit U52 (phase-b/95 session A, [ADR 0253](../../../decisions/0253-the-close-writes-a-brain-card-only-for-a-code-backed-behaviour-change-or-a-wrong-claim-and-each-section-shows-when-it-was-last-checked-against-code.md)) — brain cards only from code.** This replaces the evidence rule and the
"still proposes from the signed record" sentence above. Before the re-read, `cmd_close_update` reads this request's build records
(`_helpers._dossier_build_records`, called directly so a failed lookup prints `build records not read: <reason>`)
and routes each `wrong` result by its evidence item's `source`/`ref`: a brain section in `CANDIDATE_SECTIONS` → a
finding block for that section's call; a repo-docs page → added to `extra_repo_docs_pages` of each merged repo
that holds it (never skipped by the commit compare), or printed `repo-docs page <key> not rewritten: no re-read
ran for its repo`; §05/07/09/10/11 → printed `not written (section closed to the close)`. `propose_close_amendments`
(prompt pack v3) keeps an op only when its evidence is in the read diff (label `behaviour`) or in a finding's
`code_ref`/`note` (label `correction`); the label is set by code; an op backed only by the signed record is dropped
and counted `dropped_record_only`. With a read diff every candidate section is called; without one, only sections
with a finding (no diff, no finding → 0 calls). Merged code that could not be read — a PR link with no connection,
no token or a failed GitHub read, or a merged repo where no file has a diff — gives `merged code not read: <reason>`
and one `gate: close_update` line on the request's brief (`append_dossier_feature_brief`); "nothing merged" is not
printed then. Every run ends with `close-update: <cards> cards; behaviour ops <n>; correction ops <n>;
dropped_record_only <n>; merged code <read|not read|no PR>`. The JSON line gains `merged_code`,
`merged_code_not_read`, `model_calls`, `dropped_record_only`, `build_records`, `build_records_error`,
`findings_used`, `repo_docs_pages_from_findings`, `findings_not_written`, `findings_unrouted`.
Two couplings the code will not show (spec Review Note 16): (1) the repo-ADR page's `Changes:` line reads
`pages_rewritten` from U41's `repo_docs` step detail on `onboarding_state` (`repo_docs.py`, set at the
`detail["pages_rewritten"]` line), so renaming or reshaping that key silently empties the line; (2) the
`decisions/request-*` pages survive a full repo-docs write only because `write_repo_docs_pages` is the sole
caller of `replace_repo_docs_pages(only_page_keys=None)` (`agent_core/repo_docs.py`, `only_page_keys=None if only
is None …`) — a second full-replace caller would delete them.
---

## R23 — The hosted critical-promise audit (view-only) ✅ — [ADR 0171](../../../decisions/0171-the-whole-repo-audit-reports-only-documented-promises-the-code-does-not-keep.md) §7–§9

1. An org admin clicks **Run audit** on the Product Overview tab → `POST /api/orgs/{org}/products/{product}/audit` (`_require_org_admin`) → `_helpers.enqueue_audit_job` inserts one `jobs` row (`action="audit"`, argv `--org-id --repo-connection-id --product-id`) per repo connection. Never through `POST /api/jobs` / `ALLOWED_HTTP_JOB_ACTIONS`; nothing is scheduled.
2. The worker runs `agent-cli audit …` → `cmd_audit` → `per_run_checkout(org, connection)` — every checker reads only the yielded clone; documents come from the doc mirror, baseline text from `baseline_sections` (map/01 F18). **Unit R22, [ADR 0193](../../../decisions/0193-the-per-connection-clone-cache-git-objects-may-rest-for-24-hours-an-adr-0015-amendment.md):** the checkout is cloned from the connection's cache mirror (hit/miss/refresh/fallback, objects at rest ≤24 h, never a credential, fresh-clone fallback intact) and is still a throwaway deleted on exit.
3. Two class-B LLM calls (cached extraction, ranked narration), evidence rule in code, then one `audit_reports` row `kind="critical_promises"` + a run record visible in Activity.
4. Any member reads: `GET …/audit/reports[/{id}]` → the report screen (limits line, delta, ranked cited findings) and `?format=markdown`; Home links the newest report once per viewer. **Nothing fires from the report** — no schedule, no trigger, no work request; a human raises work by hand.

## R24 — "How it is deployed" (§07) and the Check deployment button (view-only) ✅ — [ADR 0173](../../../decisions/0173-baseline-section-07-is-the-infra-audit-report-reused-and-extended-and-the-deployment-button-reads-the-stored-findings.md)

1. The org admin or the `sre_ops` holder clicks **Read the cloud** on the Product Overview tab → `POST /api/orgs/{org}/products/{product}/read-cloud` → `_helpers.enqueue_read_cloud_job` (`action="infra-audit"`, argv `--org-id --product-id --report-baseline`, a queued one reused).
2. The worker runs `agent-cli infra-audit --org-id …` → `_cmd_infra_audit_hosted`: inventory per active `infra_read` grant (`_tenant_env_from_grant`, ADR 0079 seam), pipeline read per stored binding (`_read_pipeline_findings`, trigger proposed LLM-free), narration by Infrastructure/DevOps, `audit_reports` `infra`/`pipeline` rows under one `run_id`, then one product-scoped §07 via `_post_or_spool_baseline(org_id=…)` with the findings digest. A failed read posts nothing.
3. The `sre_ops` holder signs §07 through the existing section ratification — the one confirm (VD3).
4. On Activity, a succeeded Feature Build row with a PR, in an org whose signed §07 findings list a `merge_to_main`/`tag` pipeline, shows **Check deployment** (`can_check_deployment`). Pressing → `POST /api/orgs/{org}/check-deployment` → `pipeline-status` job → PR read → merge-commit run (or labelled newest-run fallback, or "not merged yet") → `audit_reports kind="pipeline_status"`; the card reads it back on the next press. **Nothing fires** — no poller, no deploy, no re-run.



## R25 — The hosted worker's internal admission credential (unit R21) ✅ — [ADR 0191](../../../decisions/0191-the-hosted-worker-admits-packets-with-a-platform-minted-internal-credential-one-per-org-never-a-persons-pat.md)

**Note the number clash:** this flow's number (R25) is this file's own flow-numbering sequence — it
has no relation to the unit-catalog's unit id **R21**, which this flow implements. Flow numbers here
and unit numbers in `unit-catalog.md` are two independent sequences that happen to share a letter.

1. `JobWorkerPool._run_job` (`agent_core/orchestrator.py:233-260`) resolves `job_org_id =
   job["tenant_id"]`, then calls `auth.resolve_internal_credential(conn, job_org_id)` — lazy mint
   (missing/never-minted) or lazy rotation (expired or within 7 days) in one function, immediate
   cutover on rotation (the old hash is revoked before the new row is inserted) — and injects the
   plaintext into the subprocess `job_env` as `AGENT_PLATFORM_PAT`, alongside
   `AGENT_PLATFORM_HOSTED_WORKER=1`. Resolution failure: the reason is logged and written to the job
   row's `error` column (advisory — `complete_job` overwrites it on completion), and the job starts
   without the variable — one code path.
2. The hosted job (e.g. `agent-cli level-2`) calls `require_admitted_packet`
   (`agent_core/packet_admission.py`), which reads `AGENT_PLATFORM_PAT` from its own environment
   exactly as it always has — it does not know or care whether the value is a human's PAT or the
   platform's internal one. It calls `GET /api/packets/{packet_id}` with that bearer.
3. `get_identity` (`agent_monitoring/api/_helpers.py:5515`) tries the cookie branch, then the bearer
   (`api_tokens`) branch, then — new — hashes the bearer and looks it up in
   `internal_service_credentials`. A match resolves `Identity(org_id=row.org_id, user_id=None,
   auth_source="internal")`, but **only** for `GET /api/packets/{packet_id}` — every other path with
   this credential is a flat `403` (`_INTERNAL_CREDENTIAL_ALLOWED_PATH`), enforced before any route
   handler runs.
4. Missing or expired credential (no PAT reaches `require_admitted_packet`, or the hosted app
   rejects a stale one): the refusal, gated on `AGENT_PLATFORM_HOSTED_WORKER=1`, names the required
   packet type, that the packet is signed and waiting (true by construction — a hosted job's
   `packet_id` only ever comes from a hand-off cut at signing), that the platform's internal
   credential for this org failed, and that the fix is platform-side — re-dispatch via a fresh
   `POST /api/jobs` with the original argv. It never suggests minting a personal token on this path.
5. `agent-cli doctor`, run with `AGENT_PLATFORM_HOSTED_WORKER=1` set, reports per-org credential
   liveness (`live` / `expiring in N days` / `missing`) via `db.list_all_orgs` +
   `db.get_internal_service_credential_by_org`, then probes the hosted app with one resolved
   credential (`hosted_client.probe_hosted`, unchanged). Without the marker, `doctor`'s output is
   unaffected — the developer-machine PAT check stays exactly as it is.

**Not verified this session:** a live deploy against the production App Service, or a real
signed-packet round trip through it — both are `tasks/03` (spec phase-b/62, a separate session, not
started). Everything above is verified against a local `TestClient` and a scratch SQLite DB.

## G13 — Every request-bound gate is decided on the request page ✅ — [ADR 0184](../../../decisions/0184-a-request-can-be-found-followed-and-decided-sessions-live-inbox-decides-on-the-page-features-archive.md) §2–§5 (spec phase-b/56)

```
GET /api/approvals            → each row + request {heading, kind, requested_by}   (read fresh; null = not request-bound)
Inbox card                    → request line + "Open the request to decide" → /orgs/:org/dossiers/:id#<gate section>
Request page                  → decides the gate (scope, sections 01/03/10, or the Decisions list) via the UNCHANGED resolve routes (ADR 0151 checks)
closing go/no-go              → dossiers.status = 'closed' → Product → Features entry (benchmark figures + digest)
kill on the closing go/no-go   → dossiers.status = 'closed' + bound session closed; no close-update, no benchmark (ADR 0230 2026-10-03; send-back there → 422)
admin hand-close (ADR 0186)    → POST /api/dossiers/{id}/close → pending gates rejected/kill + close_dossier + experience entry (+ owed/acknowledged, ADR 0188 §3)
                                 → _close_bound_session_for_dossier: same Stage-1 digest (with `## The decision record`), materialise + index, write-session-digest job as the closing go/no-go (ADR 0188 §1/§2)
GET /api/activity             → each row + request {dossier_id, heading, gate_type}; WorkRow / Home link to the request
```

## R26 — An open page learns of a change by push (unit U55) 🟡 — [ADR 0265](../../../decisions/0265-open-pages-learn-of-changes-through-one-org-change-stream-and-re-read-through-their-own-routes.md) + [ADR 0266](../../../decisions/0266-a-change-record-written-by-database-triggers-tells-the-web-app-what-changed.md)

Spec [phase-b/99](../../specs/phase-b/99-pages-learn-of-changes-by-push/spec-plan.md). Built and verified on a local stack;
not yet deployed.

```
any write (web route or agent-cli job subprocess) to one of the 11 tables
  → AFTER trigger, same transaction      → change_log row (org_id, kind, key, seq)
org loop (_ChangeStreamLoop, 1 s tick)   → db.list_changes_since(org, last seq)   [asyncio.to_thread]
                                         → one frame per (kind, key): id = version = seq
                                         → db.prune_changes(now − 1 h), at most once a minute per process
GET /api/changes/stream (one per tab)    → api.ts::subscribeToChanges → useLiveRead(match)
page whose match fits (request / repo / job; key "" = every page of that kind)
                                         → re-reads through its own route (no row data in the frame)
stream down                              → usePoll fallback (3 s request page, 2 s checklist / Product job), ADR 0264
Last-Event-ID inside the 100-frame buffer → missed frames replay; below it or unknown → event: reset → every page re-reads
```
