# Surface Map — everything public

The outside edges: CLI, HTTP, skills, config, env. Each row names the internal function it
reaches, so a surface question never needs a grep.

---

## 1. CLI — `agent-cli` (`agent_core/cli/`, entry point in `pyproject.toml`)

| Subcommand | Handler | LLM? | Writes | Used by |
|---|---|---|---|---|
| `review` | `cmd_review` | ✅ | report file | offline PR review |
| `onboard-repo` (alias `onboard`) | `cmd_onboard_repo` → `RepoOnboarder.run` (in-process: `materialize()` then `_finish()`) → `agent_core/context/codebase_map_project.py`; hosted path also → `agent_core/git_credentials.py::resolve_git_credential` (frozen provider dispatch — GitHub App token / `SecretResolver` PAT) injected into `_clone` via `GIT_ASKPASS` (unit X3 / ADR 0070) | ⚠️ since gap G4 `tasks/02` (2026-09-15, [ADR 0135](../../../decisions/0135-the-product-description-is-derived-from-product-scoped-stored-inputs-not-from-one-repositorys-clone.md) §2), narrowed by unit U3 `tasks/04` (2026-09-16, [ADR 0141](../../../decisions/0141-product-shows-a-parts-tree-understanding-re-runs-on-a-click-or-a-new-repo-never-on-a-push.md) §3, VD12) — `_finish()` still runs **no** baseline-derive step, and now `run_interview`/the post-persist derivation only fire for `--trigger first_read｜new_repo`, never `webhook｜reread`; see [map/03](03-runtime-flows.md#r22--when-understanding-runs-first-read-all-read-new-repo-a-click--never-a-push) R22 for the full gate | target repo: `codebase-map.json`; no durable server-side copy; **no credential persisted** (ADR 0070 §2) | connected-org onboarding (F7b), `POST /api/orgs/{id}/repos/{repo_id}/onboard`. Accepts `--repo-path <checkout>` as an alternative to `--repo-url` (unit X3 / ADR 0070 §4 — skips the clone step entirely, never deletes the checkout); `--flush-only` flushes `~/.agent-platform/spool/onboarding-state.jsonl` and exits. `--trigger first_read｜reread｜webhook｜new_repo` (unit U3, R22) — omitted, derived from this connection's + the product's history. `--reindex` (G6, 2026-09-15 — threaded through to `RepoOnboarder.materialize`/`_onboard-materialize`) marks the run as a re-index of a connection that already onboarded successfully once: a `map_built` step whose map has 0 files reports `"error"` (and `materialize` raises) without it, `"warning"` (non-blocking) with it — a genuinely-empty-or-unmappable checkout, not a `--scan-root` mismatch (`build_map` does not filter by `root`, see `map/04` § `repo_connections.scan_root`); the same step now also carries the folder report (`map_built.folders`, breadth-first, depth 1-3, ≤800 entries, plus `folders_truncated`/`folders_total` — unit U4, [ADR 0142](../../../decisions/0142-the-parts-tree-is-a-real-tree-breadth-first-folders-to-depth-3-per-node-confirmation-and-an-honest-empty-state.md) §1/VD2, 2026-09-16, superseding VD13's depth-2/200 shape). On the sandboxed hosted path the parent relays the child's `progress.jsonl` into `onboarding_state` every 2 s while the child runs, not only after it exits; with no PAT the mirror and interview outputs are stored in-process through `api/_helpers.py::ingest_*` ([ADR 0131](../../../decisions/0131-the-hosted-worker-stores-runtime-ingest-in-process-through-the-routes-own-function.md)), and a step whose output was only spooled or not saved reports `error`. On a `local` connection (default), `on_progress` reports over `POST …/onboarding-state` (`agent_core.hosted_client.post_onboarding_state`) instead of a direct DB write — fail-open to that spool when `AGENT_PLATFORM_API_URL`/`AGENT_PLATFORM_PAT` are set but the hosted API is unreachable. With `--org-id`/`--connection-id` but no `AGENT_PLATFORM_PAT` **and** no local row for that connection (a customer runtime, not the hosted worker), it prints a `WARNING: AGENT_PLATFORM_PAT is not set` block to stdout and carries on — announced, not refused (unit X1, phase-b/38 `tasks/04`, VD6). On a **`hosted`** connection cloning a URL (`tasks/03` Step 8, ADR 0070 §5), `cli._run_materialize_sandboxed` runs `RepoOnboarder.materialize` inside `agent_core/sandbox.py` via the hidden `_onboard-materialize` subcommand (`argparse.SUPPRESS` — not documented, invoked only by this path): the subprocess gets `_sandboxed_env()` (no `ANTHROPIC_*`/`GITHUB_APP_*`/`DATABASE_URL`), rlimits, a timeout, and its own explicit `network="bridge"` policy (`sandbox.py`'s `DEFAULT_NETWORK="none"` is untouched); progress/result cross back via `--progress-file`/`--result-file` since the sandboxed env has no `DATABASE_URL` to persist directly |
| `import-product` | `agent_core/cli/onboard.py::cmd_import_product` | ❌ | `product_blocks`/`product_seams`/`seam_consumers`/`block_realizations` via `POST /api/products/{id}/import` | unit D8 / [ADR 0095](../../../decisions/0095-the-onboarding-interview-learns-repository-roles-and-per-repo-build-and-test.md) §2, spec phase-d/17 `tasks/04`. The ordered, conflict-stopping first import that populates the product roster from the `repositories` ontology answer — see [map/03](03-runtime-flows.md#r14--the-ordered-first-import-that-populates-the-product-roster) R14. `--org-id` (required); `--order` (comma-separated repo URLs overriding the role-derived order); `--resolutions` (JSON resuming past a block-key conflict); `--initiated-by` (accepted, unused). Stops on the first unresolved conflict |
| `understand-product` | `agent_core/cli/onboard.py::cmd_understand_product` → `run_understanding(..., "cross_repo")` | ✅ | `product_profile_answers` (proposals), `product_questions`, `baseline_sections` 01/03/12/11, `product_profiles.last_understood_at` | unit U3 `tasks/04` ([ADR 0141](../../../decisions/0141-product-shows-a-parts-tree-understanding-re-runs-on-a-click-or-a-new-repo-never-on-a-push.md) §3, VD12, **built 2026-09-16**). No read — the cross-repo pass + product derivation alone. `--org-id` and `--product-id` (both required); `--initiated-by` (set by the worker, unused — without it the job exited 2, fixed 2026-09-17). `--fresh` (spec phase-b/91 VD10, Start fresh): `db.clear_product_roster` (the four roster tables, one transaction) → every read connection full-written again with every skip mark re-offered → the normal understanding (no claim marks since ADR 0254); sections, approvals, the parts answer, `doc_mirror_files` and `decisions/request-*` pages are never touched; an unreadable repo is named and the job exits 1. Job-queue only, enqueued by `POST /api/products/{id}/understand`; see R22 |
| `close-update` | `agent_core/cli/close_update.py::cmd_close_update` → `cmd_onboard_repo(trigger="reread", rewrite_stale_repo_docs=True, extra_repo_docs_pages=…)` (merged-PR connections), `close_proposals.propose_close_amendments` (reads the merged code too, [ADR 0251](../../../decisions/0251-the-close-reads-the-merged-code-as-a-second-source-and-the-code-wins-over-the-signed-record.md)) | ✅ (brain half) | `repo_docs_pages` (re-read pages, `decisions/request-*` `origin=close`, `decisions` index), `approvals` (`section_ratification` cards with `patch_data.close_proposal`) — never `baseline_sections` | unit U43 + D19 / [ADR 0235](../../../decisions/0235-a-shipped-feature-updates-only-what-it-changed-in-the-repo-docs-and-the-product-brain.md)/[0237](../../../decisions/0237-a-close-proposal-waits-on-its-sign-off-card-section-09-lists-both-kinds-of-record-and-its-contradictions-use-the-claim-check.md), spec phase-b/86 — enqueued by `_approve_dossier_gate` on the closing go/no-go only (`db.create_job(action="close-update")`, argv `--org-id --dossier-id`), never by `POST /api/jobs`; kill/recycle/hand-close never enqueue it |
| `open-dossier` | `agent_core/cli/dossier.py::cmd_open_dossier` | ✅ | `dossiers` section/claims state + a `primary_run_id` run | worker-facing — enqueued by `POST /api/orgs/{id}/dossiers` (§2). **Spec phase-b/57, narrowed by spec phase-b/82 ([ADR 0220](../../../decisions/0220-stages-hand-out-turns-an-answered-earlier-stage-question-re-opens-the-sign-offs-ai-picks-and-the-ordering-pass-is-retired.md) §5, 2026-09-27): `_compute_and_store_signoff_order` no longer calls a model — it stores the default order as `sequence` only as the "sequenced" flag (and clears `sequence_pending`); the stages decide who signs when.** **Default path clones nothing and calls no model for sections** (01/03/12 → `pending_review` from stored product rows, 10/11 `waiting_for_pr`); with `--pr-url` it clones **that PR's own connection** (`--pr-connection-id`, re-verified worker-side) and runs Incident Learning + Change Impact + blast radius; also `compute_required_personas` (best-effort, opens no gate — `predicted` touches + `repo_handoff` packets are cut later, on level-1 approve). `--org-id`, `--dossier-id` (required); `--pr-url`, `--pr-connection-id`, `--initiated-by` (`--repo-url`/`--scan-root`/`--connection-id` removed 2026-09-20, ADR 0176) **Heading pass (spec phase-b/55, [ADR 0183](../../../decisions/0183-every-request-carries-a-short-system-written-heading-with-a-kind-prefix.md)):** after the persona pass `_compute_and_store_heading` asks the model for a few words → `set_dossier_title` (open dossiers only); fail-open — `heading_error` in `claims_json.__dossier_meta__`, the intake fallback stands, run stays `succeeded`. **Unit R22 ([ADR 0193](../../../decisions/0193-the-per-connection-clone-cache-git-objects-may-rest-for-24-hours-an-adr-0015-amendment.md)):** the `--pr-url` clone runs through the per-connection clone cache inside `per_run_checkout` — hit/miss/refresh/fallback (one `cache: …` event line on the job's log), objects at rest ≤24 h, never a credential, fresh-clone fallback intact; argv unchanged. **Unit U33 ([ADR 0217](../../../decisions/0217-the-stage-path-is-suggested-at-intake-and-confirmed-at-triage-analysis-and-design-are-separate-planning-runs.md) §1, spec phase-b/76):** the same `compute_required_personas` call also proposes `stage_path` (an ordered subset of `REQUEST_STAGES`'s seven keys) and, only when it disagrees with the requester's `work_kind`, a `kind_suggestion` — two more independent, fail-open halves. Stored on `claims_json.__dossier_meta__` as `stage_path: {proposed, suggestion_error}` and `kind_suggestion: {suggested, reason, error}`; **VD2 — the one place this differs from every sibling field**: an empty/unparseable `stage_path` is stored as the FULL `REQUEST_STAGES` path, never an empty list (an empty stage path would strand every downstream stage gate, unlike an empty persona/terms/constraints/ux_intent set). Spec phase-b/82 (ADR 0220 §2) is the first reader: `_helpers._stage_skipped` skips a stage outside `stage_path.ratified` (else `.proposed`); planning runs still ignore it. |
| `impact` | `cmd_impact` | ✅ | report file, `runs` + JSONL | CI, skill `change-impact`/`incident-learning` |
| `propose-guardrail` | `agent_core/cli/docs_ops.py::cmd_propose_guardrail` | ❌ | a `policy_guardrail` `approvals` row (via the hosted API when `--connection-id` is set; else resolves `write_failed`) | unit D9 / [ADR 0097](../../../decisions/0097-the-policy-guardrail-writer-stops-writing-git-and-policy-guardrail-pr-is-retired.md) §1. Persists a candidate constitution rule **authored natively by the calling session** — no LLM call, never touches the working tree. `--category {always_do,ask_first,never_do}`, `--rule-text`, `--source-incident` (required); `--implicated-files`, `--rationale`, `--org-id`, `--connection-id` |
| `plan` | `cmd_plan` | ✅ | spec plan + task file | the hosted job queue (Analysis/Design runs); the `feature-planning` skill is retired in plugin 0.7.0 (spec phase-b/93, [ADR 0252](../../../decisions/0252-design-ends-with-an-evidence-page-claude-code-checks-it-against-the-code-in-a-local-mode-a-and-reports-back-one-way.md) §9). **BREAKING (unit D13, [ADR 0103](../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §2/§3, spec phase-d/22 `tasks/02`, 2026-09-06):** `--packet-id` (a signed `feature_intent`) is **required on the human-invoked path** (`--request` / `--request-file`) — `cmd_plan` calls `require_admitted_packet` before any LLM client or run record; missing / unsigned / wrong / unreachable ⇒ exit 1, four-part diagnostic, **no run record**. Optional `--dossier-id` (VD4): given ⇒ packets are `subject_type='dossier'` and the dossier's whole ratified set is also admission-checked; absent ⇒ `subject_type='run'`, single-type only. **No un-admitted path:** the `--from-ticket` ingress exemption (VD6) and `--ado-organization`/`--ado-project`/`--ticket-provider`/`--ticket-thin` were retired with the ticket chain ([ADR 0226](../../../decisions/0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md)); `--ticket-key`/`--ticket-url` remain as an optional PR-linkage reference. **Unit R22 ([ADR 0193](../../../decisions/0193-the-per-connection-clone-cache-git-objects-may-rest-for-24-hours-an-adr-0015-amendment.md)):** the hosted clone behind `--repo-connection-id` runs through the per-connection clone cache inside `per_run_checkout` — hit/miss/refresh/fallback (one `cache: …` event line on the job's log), objects at rest ≤24 h, never a credential, fresh-clone fallback intact; argv unchanged. |
| `build` | `cmd_build` | ✅ | branch/PR, the PR added to the request's links and recorded on the run (`runs.pr_number`); **no merge gate since [ADR 0230](../../../decisions/0230-the-app-holds-no-merge-decision-release-readiness-reviews-every-pr-against-the-request-and-a-person-closes.md)** (see below) | skill `feature-build`. **BREAKING (unit D11, [ADR 0101](../../../decisions/0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md), spec phase-d/20 `tasks/01`, 2026-09-06):** `--packet-id` is now **required** — the id of a signed `feature_spec` packet. `cmd_build` calls `agent_core.packet_admission.require_admitted_packet` before reading the task file or recording a run; a missing / unsigned / wrong-type / wrong-org / wrong-addressee packet **or an unreachable hosted app** ⇒ exit 1, a four-part diagnostic on stderr (type · owing persona · assignment state · sign｜upload｜declare-absent), **no run record**. **No `--no-packet-check` / offline override** (VD3) — a hosted outage stops gated builds, stated and accepted. The primary flow supplies it automatically: `cmd_plan` creates the `draft` `feature_spec` packet, the PM's approval of the `feature_spec_build` gate signs it (`_approve_feature_spec_build_approval`), and `--packet-id` is threaded into the enqueued build. **Unit D13 (ADR 0103 §2/§4, spec phase-d/22 `tasks/02`+`tasks/03`, 2026-09-06):** `build` gains an optional `--dossier-id` — given ⇒ the dossier's **whole ratified required set, except `test_plan`,** is admission-checked **in addition to** the unconditional `feature_spec` check (never instead of it — Review Note 5, the no-dossier path still refuses without `feature_spec`); `ux_intent` is demanded exactly when `ux_designer` is ratified. `agent-cli plan`'s human path is now `--packet-id`-gated (see the `plan` row) and the ADO ingress *produces* a `feature_intent` rather than consuming one. **The QA merge gate is wired (`tasks/03`, VD8/VD9):** when `qa_test_owner` is ratified and the build produces a patch, `cmd_build` drafts one `test_plan` packet (`producer='agent'`, `produced_by='feature_build'`, `cases` derived from the diff's own tests) — skipped if one already exists for the subject — then, immediately before creating the **existing** `feature_build_pr` approval (no new approval type), admits a **signed** `test_plan` via `native._admit_ratified_set(dossier_id, only_types=("test_plan",))`. Unadmitted ⇒ exit 1, the draft PR URL named in the refusal, **no `feature_build_pr` row created**. **Unit D17 (ADR 0109 §3/§4, spec phase-d/26 `tasks/02`, 2026-09-08):** a **second** conditional pre-merge-gate step, composed immediately after the `test_plan` admission — when `ux_designer` is ratified **and** any changed path in `result.patch` matches the frozen `agent_core.ui_touching` rule (UI suffixes + conventional UI directory segments — no LLM, no scoring), `cmd_build` opens a `ui_review` approval (persona `ux_designer`, assigned from `claims_json`, `patch_data` = `{dossier_id, pr_url, matched_paths}`) via `db.create_ui_review_approval` and returns non-zero **without** creating `feature_build_pr`, naming the draft PR + the owed persona + its assignment. Neither pre-merge step lets `feature_build_pr` be created while the other is unmet. No `--dossier-id` ⇒ neither step runs (headless path byte-for-byte as before). Still unwired: the level-2 session (see the new `level-2` row) is wired by `tasks/04`; the `cloud_change` gate (`deployment_view`) is `tasks/05`'s |
| `pr-goal-review` | `agent_core/cli/pr_goal_review.py::cmd_pr_goal_review` | ✅ | `pr_reviews[<link url>]` in the request's meta + one PR comment (header `pr-goal-review`) + a `runs` row (`action="pr-goal-review"`) | hosted job only ([ADR 0230](../../../decisions/0230-the-app-holds-no-merge-decision-release-readiness-reviews-every-pr-against-the-request-and-a-person-closes.md)): enqueued by `_helpers.enqueue_pr_goal_reviews` / `enqueue_pr_goal_review` when Release readiness is live, or by `POST /api/dossiers/{id}/pr-reviews`. `--org-id --dossier-id --pr-url` (+ `--initiated-by`). A link no longer on the request exits 0 with no model call and no comment; any failure is stored as `status: failed` with a plain reason, exit 1. Never in `ALLOWED_HTTP_JOB_ACTIONS`. |
| **`level-2`** | `cmd_level_2` | ✅ (via the shared `_run_feature_planning` planning flow `cmd_plan` also calls) | spec plan + task file; a `draft` per-repo `feature_spec` packet + `feature_spec_build` approval | **unit D13, [ADR 0103](../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §5, spec phase-d/22 `tasks/04`, 2026-09-06.** New subcommand: `agent-cli level-2 --handoff-packet-id <id> --repo-connection-id <id> --repo-path <…>`. Admits the `repo_handoff` packet **keyed on `--repo-connection-id`** (`require_admitted_packet(..., expected_type="repo_handoff", repo_connection_id=...)`) — a multi-repo feature's repo A refuses repo B's packet, `wrong_addressee`. Plans against the admitted packet's `slice`/`seam_contracts` (not the whole feature description) via the same `_run_feature_planning` helper `cmd_plan` calls (no new agent, no new LLM path — VD10) and writes **that repo's own** `draft` `feature_spec` with `repo_connection_ids=[<repo>]`, opening the identical `feature_spec_build` gate a human signs — admitted by the unchanged `build` path above. Enqueued **once per repo** by `_approve_level_1_decision` (map/03 R15) carrying the packet id it just cut; a repo skipped there (hand-off already existed) enqueues nothing. Also directly runnable — its own command, not an `agent-cli plan` overload and not a skill-only path (ADR 0031, VD10). `repo_handoff` stays write-once — a re-run with the same `--handoff-packet-id` admits the same packet, never cuts a second one (Review Note 12). **Unit R22 ([ADR 0193](../../../decisions/0193-the-per-connection-clone-cache-git-objects-may-rest-for-24-hours-an-adr-0015-amendment.md)):** the hosted clone behind `--repo-connection-id` runs through the per-connection clone cache inside `per_run_checkout` — hit/miss/refresh/fallback (one `cache: …` event line on the job's log), objects at rest ≤24 h, never a credential, fresh-clone fallback intact; argv unchanged. |
| **`admit-packet`** | `cmd_admit_packet` | ❌ | nothing (read + verdict only); since spec phase-b/93 a `--expected-type feature_spec` admission also writes `.sdlc-agent/work/<packet_id>.md` in the current directory | **skill `feature-build` (`feature_spec`, with `--approval-id --print`, plugin 0.7.0)**; the retired `feature-planning` skill used `--expected-type feature_intent` — unit D11 / [ADR 0101](../../../decisions/0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md) §3, spec phase-d/20 `tasks/03`. The **shared entry point** the `claude_plugin` native-skill path reaches so both doors run the one `agent_core.packet_admission.require_admitted_packet` — `cmd_build` calls it inline, the plugin skills shell to this. `--packet-id` + `--expected-type {the six types}` for the single-type door; `--org-id` / `--repo-connection-id` optional. Fails closed identically to `cmd_build`: same `PacketAdmissionError`, same four-part `format_refusal` on stderr, exit 1. A human-declared `absent` packet passes (exit 0, prints the yellow note). **No skip / force / offline flag** (VD3). **Unit D13 ([ADR 0103](../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §1, spec phase-d/22 `tasks/01`):** a second, mutually-exclusive mode `--dossier-id <id>` admits the dossier's **whole ratified required set in one call** (`_admit_ratified_set`) — reads `GET /api/dossiers/{id}/required-packets` (`hosted_client.get_dossier_required_packets`), then loops the **one** `require_admitted_packet` per owed type (never a second copy — VD2/Review Note 6; the loop is in the runtime, not `SKILL.md` prose). `no_ratified_set` ⇒ refuse exit 1 · `empty_ratified_set` ⇒ proceed exit 0 · first failing type ⇒ that type's four-part diagnostic, exit 1, no further types · a required type with no packet ⇒ `missing` refusal · all admitted ⇒ exit 0, one line per type. Passing both `--dossier-id` and `--packet-id` is a usage error (exit 2, no HTTP call); creds unset ⇒ `unreachable` refusal (phase-d/20 Review Note 1 applies). **Work file (spec phase-b/93 VD5/VD6):** after the admitted line, `_write_work_file` writes four headings — `## Spec plan` (`payload_json.spec_markdown`), `## Evidence page` (one line per `evidence.items` entry, or "No claims to check for this request — <reason>" when the key is missing, `failed` or `empty`), `## Task file` (`patch_data.task_file_content` of `--approval-id`'s approval via `hosted_client.get_approval` → `GET /api/approvals/{id}`; "Not fetched" without the flag), `## Mode A results` (empty, the skill fills it); embedded headings are pushed two levels down. An existing file is kept ("work file kept"), never overwritten. A refused packet writes nothing. An approval that fails to load or belongs to another packet → exit 1, no file. `--print` prints the absolute path. The `--dossier-id` door writes no work file. **2026-10-04 (VD5 note, review F2):** only `feature_spec` writes the file — any other type (the `devops` skill's `deployment_view`) prints only the admitted line, exit 0; a failed `mkdir`/write prints "admitted, but the work file was not written: <reason>" to stderr, exit 0 |
| **`context`** | `cmd_context` | ❌ | JSON to `--output` | **skills `change-impact`, `code-correction`** |
| **`plan-context`** | `cmd_plan_context` | ❌ | JSON | **skill `feature-build`** (and the retired `feature-planning`). **[ADR 0122](../../../decisions/0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md) §5 (2026-09-12):** the payload gains `past_incidents` and `incident_blind_spots` — `cmd_plan_context` now runs `IncidentLearningAgent` (deterministic, no LLM, no client), matching what `context` has always emitted. Additive keys only; `product_understanding` and `product_rules_full` are unchanged. Without it the planning skill's generated rules ([ADR 0106](../../../decisions/0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md)) would have named a "Past incidents" section the native caller never received **Unit U44 (spec phase-b/87 `tasks/04`, [ADR 0238](../../../decisions/0238-every-planning-run-reads-the-runtime-context-bundle-which-gains-repo-docs-session-digests-answers-and-learnings.md) §3, 2026-10-01):** with `--repo-connection-id` and a PAT, `cmd_plan_context` and `cmd_context` call `agent_core/cli/run_inputs.render_run_inputs` (`run_inputs` — the one slicer the hosted planning runs use) and the payload gains `repo_docs`, `repo_docs_pages`, `feature_brief`, `intake_answers`, `dossier_learnings`, `session_digests`, `context_version`, `context_manifest`. With no bundle those keys are absent and the output is unchanged. **[ADR 0248](../../../decisions/0248-the-ais-pick-and-a-typed-delegation-are-kept-nothing-past-a-cap-is-dropped-and-claude-code-planning-gets-the-design-runs-inputs.md) (2026-10-03):** with a bundle it also gains `build_commands`, `gate_conditions` and `not_in_slots` (the text past each cap); plugin 0.6.19. **[ADR 0261](../../../decisions/0261-a-planning-run-reads-the-repo-docs-pages-that-fit-the-request-whole-chosen-from-a-table-of-contents.md) (spec phase-b/96 VD13, 2026-10-12): unchanged.** `render_run_inputs` is not edited for repo docs; the page choice is applied after it, in `run_inputs.apply_repo_docs_choice`, only on the hosted and DB-direct planning runs. So `plan-context` still gives the repo docs under the old cap, and its output is byte-identical to before (spec tasks/01 criterion 5, tasks/02 criterion 10) |
| **`apply-patch`** | `cmd_apply_patch` | ❌ | branch + test run; PR base = the checked-out branch, or with `--default-branch-base` (0.7.2, feature-build and headless `build`) the repo's default branch, refused (`apply_failed`) from any other checkout — `github_pr.require_on_default_branch`; `open_draft_pr` (cloud-ops `--open-pr`) applies the same rule when no `base` is passed | **skills `code-correction`, `feature-build`** |
| **`report-run`** | `cmd_report_run` → `agent_core.hosted_client.post_run` | ❌ | `POST /api/runs` (hosted); `~/.agent-platform/spool/runs.jsonl` on failure | **skills `change-impact`, `code-correction`, `feature-build`, `incident-learning`** (phase-b/13; the retired `feature-planning` also called it, unit D14 `tasks/03`). Reads `AGENT_PLATFORM_API_URL` + `AGENT_PLATFORM_PAT`; both unset ⇒ spool silently. Fail-open: only a usage error exits non-zero. Flushes the spool oldest-first at the start of every call; `--flush-only` for manual recovery. **Optional `--dossier-id` / `--packet-id`** (unit D14, [ADR 0107](../../../decisions/0107-a-native-run-carries-the-admission-provenance-that-joins-it-to-its-work-request.md) §1) — the id(s) admitted at Step 0, passed through to the ingest body **and** carried by the spool on flush; `feature-build` always passes `--packet-id` **and** `--dossier-id` (the latter is what finds the build record, VD4 note), `change-impact`/`code-correction` only when the invocation named one (they have no admission step and routinely run with neither). **`--status started`** (unit U23, ADR 0210 §4) is a now-documented use, called from `feature-build`'s Step 0 right after admission succeeds, before Step 1 begins — no new flag, `cmd_report_run` already passes `--status` through unvalidated; fire-and-forget, its exit code and output are never inspected by the skill. **`--build-record <path>`** (spec phase-b/93 VD7): a JSON object sent as the body's `build_record` (map/04); unreadable, not JSON, not an object, or not the server's own `BuildRecord` shape (`agent_monitoring/build_record.py` — enum, `code_ref` on `wrong`, 2,000 chars, 200 items) → exit 2 with the field and reason, before the spool flush, nothing posted or spooled; the spool keeps the field. **422 never blocks the spool (2026-10-04, VD7 note, ADR 0044 correction note):** a `422` on the current post or on a flushed line moves that one record to `~/.agent-platform/spool/runs.rejected.jsonl` (one stderr line, never retried) and the flush continues; any other failure retries as before |
| **`ask`** | `agent_core/cli/native.py::cmd_ask` → `agent_core.hosted_client.post_questions` | ❌ | `POST /api/runtime/questions` (hosted) → one `planning_question` approval per question | **skill `feature-build`** Step 3 (unit U19, [ADR 0204](../../../decisions/0204-questions-are-asked-when-the-work-needs-them-from-any-stage-to-any-stakeholder-and-only-a-blocking-question-pauses-its-work.md) §3). `--dossier-id`, `--stage` (default `build`) and **exactly one** of `--question "[persona|kind] text"` (repeatable) or, since spec phase-b/98 VD1 (plugin 0.7.5), `--questions-file <json>` — `{"questions": [{question, persona, kind, target_stage?, options?: [{text, recommended, flow?, users?, trade_off?}]}]}`, sent as read. Both forms check persona and kind against `GATE_QUESTION_PERSONAS` / `QUESTION_KIND_OWNERS`; the file form also refuses (exit 1, naming the question) an option without `text`, a non-string `flow`/`users`/`trade_off`, or more than one `recommended`. Needs `AGENT_PLATFORM_PAT`; prints the route's JSON. |
| **`report-baseline`** | `cmd_report_baseline` → `agent_core.hosted_client.post_baseline_section` | ❌ | `POST /api/baseline/sections` (hosted); `~/.agent-platform/spool/baseline.jsonl` on failure | unit D1 / [ADR 0047](../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md). One derived arc42 section per call (`--repo-connection-id`, `--arc42-section`, `--text`/`--text-file`, `--produced-by`, `--input-digest`). Same fail-open + spool + `--flush-only` discipline as `report-run` (separate spool file, separate flusher). **Caller: `cli.derive_and_report_baseline_section`** (`tasks/03`, ADR 0048) — computes `input_digest`, GETs `/api/baseline/sections/digest` to skip the LLM pass on a match, else `agent_core.baseline_deriver.BaselineDeriver(llm_client).derive(...)` then reports. Wired into `cmd_onboard_repo` (01/03/12) by `tasks/01` step 6a — **built 2026-08-29** via `RepoOnboarder.run(derive_baseline=…)`, `cli._derive_onboarding_baseline_sections`; the derive step **hard-fails onboarding (exit 1) when no LLM credentials are configured** (Verified Decision D11 / ADR 0048 §4), and standalone CLI use with no `--org-id`/`--connection-id` skips it. **`cmd_open_dossier` no longer derives any section** — gap **G4b** / [ADR 0136](../../../decisions/0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md) §1/§2, spec [phase-d/29](../../specs/phase-d/29-product-scoped-risk-section/spec-plan.md) `tasks/02` (2026-09-15). Both `_derive_dossier_baseline_section` calls, the helper itself and the `assemble_input_document`/`structural_artifacts` calls that fed them are deleted; `grep -n "assemble_input_document\|_derive_dossier_baseline_section" agent_core/cli/dossier.py` returns nothing. §11 is derived **product-scoped** at onboard/re-index time instead (`product_import.derive_product_sections_from_inputs`, `produced_by="baseline-deriver:product-incidents"`, `prompt_version` 3); §10 is derived by nothing and is hand-authored through `POST /api/baseline/sections`. `cmd_open_dossier`'s own **credential hard-fail is unchanged** — Change Impact still needs a model and still exits 1 without one; what left is the section derivation, not the gate on the agents. The dossier's own `sections_json` state (`waiting_for_pr`/`waiting_for_build`) and the `build_runs` lookup are unchanged. |
| **`report-docs-mirror`** | `cmd_report_docs_mirror` → `agent_core.hosted_client.post_docs_mirror_files` | ❌ | `POST /api/docs-mirror/files` (hosted); `~/.agent-platform/spool/docs-mirror.jsonl` on failure | unit D7 / [ADR 0075](../../../decisions/0075-the-documentation-mirror-holds-a-durable-verbatim-copy-of-customer-docs-a-named-exception-to-adr-0015.md), spec phase-d/15 `tasks/01`. Sibling of `report-baseline`: same fail-open + spool + `--flush-only` discipline, its own spool file and its own flusher (`_flush_doc_mirror_spool`). `--repo-connection-id` + `--files-json` (a JSON file holding `[{"path", "text"}, ...]` — the **complete** current file set for the connection; the backend reconciles to exactly this list, ADR 0075 Decision 3). Both required unless `--flush-only`. The **only** non-zero exit is a usage error (2); a rejected PAT, unreachable host, 5xx or timeout all spool and exit 0. Wired into `cmd_onboard_repo` by `tasks/02` (**built 2026-09-01**): `RepoOnboarder.run/_finish(report_docs_mirror=…)` → `cli._discover_and_report_docs_mirror` → `onboarding.discover_doc_mirror_files` (doc-root walk + extension allowlist + 1 MiB ceiling) then the same ingest/spool path; best-effort (never fails the onboard), skipped for standalone CLI use with no `--org-id`/`--connection-id`. **2026-10-04:** the flush moves a batch the server answers `404`/`422` (unknown connection, bad body) to `~/.agent-platform/spool/docs-mirror.rejected.jsonl` and continues, as `report-run` does for a `422` run — one stale connection id no longer blocks every later batch; onboarding's append prints the count it drops at the 500-line cap. |
| `sync-docs` | `cmd_sync_docs` | ❌ | local markdown from Confluence/Notion | F13 |
| `index-docs` | `cmd_index_docs` | ❌ | `.agent-docs-bridge.db` | F12, Stop hook |
| `materialize-session-digests` | `cmd_materialize_session_digests` | ❌ | `<repo>/session-digests/*.md` + `.agent-docs-bridge.db` | F12, phase-d/09 |
| `write-session-digest` | `cmd_write_session_digest` | ❌ | `sessions.digest_markdown` / `.input_digest` + `<repo>/session-digests/*.md` | phase-d/09 task 03 ([ADR 0049](../../../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md)). Stage 2 of the digest, enqueued as a `write-session-digest` job by the dossier-close path. `--session-id`, `--org-id`, `--repo-path` (default `$AGENT_REPO_ROOT`). Input-gated: no-ops (zero LLM calls) when the recomputed `input_digest` matches `sessions.input_digest`. Fail-open — no LLM creds / draft error / ingest error all exit 0 and leave the Stage-1 digest. Prompt: `agent_core/prompts/session_digest/` (`prompt_version` marker). |
| `resign-pick` | `agent_core/cli/dossier.py::cmd_resign_pick` → `_helpers.reopen_stage_signoffs` | ✅ | dossier `sections_json` (re-opened sections → `pending_review`), meta `section_signatures_history`/`resign_pending`, fresh `ux_intent`/`security_review` rows, one feature-brief line | spec phase-b/82 ([ADR 0220](../../../decisions/0220-stages-hand-out-turns-an-answered-earlier-stage-question-re-opens-the-sign-offs-ai-picks-and-the-ordering-pass-is-retired.md) §3). Enqueued by `_approve_planning_question` → `_maybe_queue_resign` when an answered question targets Analysis/Design/Verification and someone already signed that stage (sequenced requests only). `--dossier-id`, `--org-id`, `--stage {analysis,design,verification}`, `--question-approval-id`, `--initiated-by`. One model call (`product_understanding` config) names which already-signed signers sign again; **fail-closed** — any failure re-opens all of them. Releases the stage's `resign_pending` lock and re-runs `_open_next_sequence_step`. |
| `eval` | `cmd_eval` | ✅ | eval output | F15 |
| `enqueue` | `cmd_enqueue` | ❌ | `jobs` row | F10 |
| `reindex-push` | `cmd_reindex_push` → `agent_monitoring.api.enqueue_reindex_job` (shared gate) | ❌ | `repo_connections.last_push_seen_at` + per-connection `onboard-repo` `jobs` rows (an already-`queued` one is reused) | worker-facing only — enqueued by `GitHubWebhookHandler._handle_push` (unit R3 / [ADR 0059](../../../decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md) §3). `--repo-full-name`; `--initiated-by` (set by the worker when enqueued through `POST /api/jobs`, unused — without it that path exited 2, fixed 2026-09-17); no match → exit 0. No credentials. Output JSON is `{"reindexed": [...]}` (unit R19, spec phase-d/30 `tasks/04`, 2026-09-17 — every connection is hosted, so this always enqueues) |
| `impact-pr` | `cmd_impact_pr` | ❌ | `runs` + JSONL + a pending `pr_review` `approvals` row | worker-facing only — enqueued by `GitHubWebhookHandler.handle_request` (ADR 0026). Runs PU → CIA via `pipeline.run_model_b_pr_pipeline`, then **parks at a `pr_review` gate — posts no PR comment** (unit R11 / [ADR 0064](../../../decisions/0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md)). `--repo-full-name`, `--pr`, `--action`, `--tenant-id` |
| `impact-pr-publish` | `cmd_impact_pr_publish` | ❌ | one sticky PR comment (via `pipeline.run_model_b_pr_publish`) | worker-facing only — enqueued by `agent_monitoring/api/`'s approve/reject handlers when a member resolves a `pr_review` gate (unit R11 / [ADR 0064](../../../decisions/0064-the-hosted-pr-review-gate-posts-on-a-human-decision-and-never-blocks-merge.md)). `--approval-id`, `--decision {approve,reject}`, `--tenant-id`. Approve = assessment under an approved header; reject = ADR 0013 blocking comment + the stored reason. GitHub App token exchange happens here, not the API request path (ADR 0059). No merge-blocking signal |
| `compile-skills` | `cmd_compile_skills` | ✅ (class C, `skill_compile`; fail-open) | `wiki_pages` rows: `learned:<kind>` (page 6) + each `agent:<key>` skill, all `origin='compiled'` | worker-facing only — enqueued by `_helpers._record_experience_entry` on `event='closed'`/`'killed'` (never `'recycled'`), unit D18 / [ADR 0112](../../../decisions/0112-skills-are-compiled-from-completed-work-one-product-digest-one-product-wiki-per-agent-unsigned-skills.md) §4, spec phase-d/27 `tasks/03`. `--tenant`, `--work-kind`. No experience entries ⇒ exit 0 no-op; `input_digest` unchanged ⇒ zero model calls, zero version bump; no creds / a failed call ⇒ exit non-zero, previous rows stand. Never writes pages 1–5 (`AUTHORED_PAGE_KEYS` guard). Nothing it writes is signed or a gate (VD10) |
| `jobs {list,show,pause,resume,cancel}` | `cmd_jobs` | ❌ | `jobs` row | F10 |
| `schedules {list,show,add,remove,enable,disable}` | `agent_core/cli/jobs.py::cmd_schedules` | ❌ | `schedules` row | Scheduled Audit Runner (phase-4/03 `tasks/03`). `add NAME CRON ACTION [argv…]` with `--tenant-id` / `--overlap-policy {skip,queue,cancel_previous}` / `--timeout-seconds` / `--disabled`; `list` takes `--tenant-id` / `--enabled-only`. The SPA `Settings/SchedulesSection.tsx` is read + enable-toggle only — creation stays CLI/API-only (`POST /api/schedules`, §2) |
| `worker` | `cmd_worker` | ❌ | runs jobs as subprocesses | F10 |
| `serve` | `cmd_serve` | ❌ | starts uvicorn | F8/F9 dashboard |
| `doctor` | `cmd_doctor` | ❌ | stdout only (no writes) | unit R2 / [ADR 0052](../../../decisions/0052-runtime-distribution-is-a-private-org-scoped-marketplace.md). Preflight check for a runtime install: `AGENT_PLATFORM_API_URL` / `AGENT_PLATFORM_PAT` are set, and (with `--repo-path`) the target repo has `codebase-map.json`. One line per check; exits non-zero if any fails. Pointed at from `claude_plugin/README.md` § Prerequisites. **[ADR 0215](../../../decisions/0215-agent-cli-reuses-whatever-cbm-an-org-already-has-and-bundles-its-own-as-the-fallback.md) (2026-09-25):** the `codebase-memory-mcp` check calls `codebase_map_project.resolve_binary_with_reason()` — override (`--binary`/`CODEBASE_MEMORY_MCP_BIN`), else the org's own copy on `PATH` if a `--version` liveness check answers, else the copy bundled in `agent-cli`'s own venv (pinned in `pyproject.toml`, next to `sys.executable`) — and reports the resolved path, version, and which tier picked it. With `--repo-path` it also runs one real `query_graph` against that repo's indexed project and fails the check if the result doesn't parse, rather than accepting a binary that merely exists. **Unit D11 ([ADR 0101](../../../decisions/0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md) §Consequences, spec phase-d/20 `tasks/02`):** when `AGENT_PLATFORM_API_URL` is set it also probes `GET /healthz` then `GET /api/me` with the PAT (`agent_core.hosted_client.probe_hosted`) and reports *reachable + authenticated* / not — so an operator hitting a fail-closed `agent-cli build` refusal can tell the hosted app being down is why. That is the one check that touches the network. **Unit D13 ([ADR 0103](../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §7, spec phase-d/22 `tasks/06`):** also runs `agent_monitoring.packet_types.verify_packet_wiring()` — a code-level check, no network — and reports `N/6` types resolving both a producer and a consumer call site, naming the type and the broken dotted path on any failure. **Skipped, not failed, when `fastapi` is not installed** (customer install without the `monitoring` extra): the line reads "skipped — server-side check, needs the monitoring extra". **2026-10-04 ([ADR 0257](../../../decisions/0257-doctor-fails-when-the-installed-cli-is-older-than-the-newest-the-hosted-app-knows.md)):** a check "agent-cli is the newest version" compares the installed version with `cli_version` from the hosted `GET /healthz` (`hosted_client.fetch_newest_cli_version`); FAILS when older, no line when the app is unreachable / too old to say / a checkout. **2026-10-04:** a check "native context commands can run (context, plan-context)" renders an empty bundle through `run_inputs.render_run_inputs` and FAILS with the import error when that path cannot run on this install (it imported FastAPI through `api._helpers` up to 0.7.1) |
| `logdigest` | `agent_core/cli/logdigest.py::cmd_logdigest` | ❌ | one JSONL file at `--out` (default `./logdigest-<UTCtimestamp>.jsonl`) **and always** `<out>.md` beside it; nothing else | a human or coding-agent session during a live test — unit A12 / [phase-3/10](../../specs/phase-3/10-live-log-digest-for-agent-sessions/spec-plan.md); the CLAUDE.md §6 routing row points sessions at it for the hosted web app. `--file` (repeatable), `--since`/`--until` (ISO; files windowed only when both given), `--window` (cloud window, default `30m`), `--provider` (`azure｜aws｜gcp` queried on the developer's own sign-in — spec phase-b/48: `--platform-logs` reads Azure's Log Analytics platform tables instead of App Insights, `--log-group`/`--region` for CloudWatch Logs, `--project` for Cloud Logging; `supabase` → note + file-only; anything else → the family's `query_observability` `ValueError`, exit 2), `--workspace-id`, **`--org-id`/`--product-id`** (ADR 0174: with `--product-id` the digest reads/updates that product's `signal_records` memory and its `log-profile` wiki row — candidates (`new`/`returned`) on top of the `.md`, every already-shown or `known` signal collapsed to one count line, JSONL records gain `signature` + `signal_state`; **absent → the output is byte-for-byte the old one**), `--correlation-id` (`OperationId` substring), `--max-rows` (default 200, max 1000), `--all` (default keeps `warning｜error｜critical｜unknown` only, and App Insights uses the fixed problems-only query: exceptions, failed requests, `SeverityLevel >= 2` traces). Record keys: `ts, source (file:<path>｜appinsights), level, message, correlation_id, service, exception_signature, attrs, count` — identical records are merged into the first with `count`, `attrs.last_ts`, up to 5 `attrs.correlation_ids`; `attrs` omits empty and already-promoted columns. stdout: `Read first: <md>`. **One-shot, never polls** (ADR 0068); read-only. Credentials: federated → `SecretResolver` SP → local `az login` ([ADR 0126](../../../decisions/0126-the-log-digest-window-query-may-fall-back-to-the-local-az-cli-sign-in.md)). Any cloud-half failure ⇒ exit 0, file-only, and a classified `App Insights was NOT read: <fix>` note (SDK missing ｜ `az` not installed ｜ not signed in ｜ other) on stderr **and** at the top of the `.md` (VD4) |
| `POST /api/products/{id}/signals/{sid}/state` · `GET …/signals` · `GET …/incident-candidates` · `POST …/incidents` · `GET …/found` · `GET/PUT …/log-profile` · `POST …/log-profile/draft` | `agent_monitoring/api/_signals.py` | mark/record/draft/confirm: **cookie session only** (PAT → 403, ADR 0151); mark + draft + confirm need a Tech Lead / SRE-Ops slot or org admin (ADR 0174 §4); reads take a PAT | unit U8 `tasks/02`. `known` marks are org-wide per product; `echo_to_section_11` is the only signal→§11 path (409 if §11 is agent-derived); a draft is returned, never stored; `log-profile` wiki rows are hidden from `GET /api/wiki/pages`. |
| `--version` (top-level flag) | `_installed_version` | ❌ | stdout only | [ADR 0228](../../../decisions/0228-distribution-is-a-public-marketplace-repo-plus-a-release-attached-wheel.md). Prints `agent-cli <installed vyomgrid-agent-platform version>` (`unknown` from a bare checkout); the proof an install from the release wheel worked. **Distribution surface:** `https://github.com/Mikhil1990/sdlc-agent-loop-marketplace/releases/download/v<X.Y.Z>/vyomgrid_agent_platform-<X.Y.Z>-py3-none-any.whl`, built and published by `.github/workflows/release-pair.yml` on a `v*` tag; the same workflow keeps a `latest` release holding only the newest wheel (`--find-links …/releases/expanded_assets/latest`). Distribution renamed from `agent-platform` 2026-10-04 — [ADR 0256](../../../decisions/0256-the-distribution-is-named-vyomgrid-agent-platform-and-a-latest-release-carries-the-newest-wheel.md) |
| `package-webhook` | `cmd_package_webhook` | ❌ | a per-cloud bundle directory under `--out` | unit R1 / [phase-b/19](../../specs/phase-b/19-webhook-receiver-packaging/spec-plan.md) `tasks/02` (VD3). `--cloud {azure,gcp,aws}` (required), `--out <dir>` (required), `--ref <tag>` / `--manifest <path>` (optional). Reads `cloud_deployment/webhook-bundle.json` and emits provider-native config (Azure `host.json` + `function_app.py` + `.funcignore`; GCP `main.py`; AWS `build.sh` + `bundle/`), plus `requirements.txt` (provider SDK + the [ADR 0052](../../../decisions/0052-runtime-distribution-is-a-private-org-scoped-marketplace.md) pinned git ref, `[azure]` for Azure), `.env.example` (manifest `env[]` names grouped, **no** cloud-credential name — [ADR 0060](../../../decisions/0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md)) and `DEPLOY.md`. Deterministic: **no LLM, no network**, exits 0 on a valid manifest / non-zero with a named error otherwise. Same no-LLM/no-network contract as `context` / `doctor` |

| `audit` | `cmd_audit` | ✅ | `audit_reports` (`kind` arg) + `runs` | F18 architecture-compliance audit. **Unit R22 ([ADR 0193](../../../decisions/0193-the-per-connection-clone-cache-git-objects-may-rest-for-24-hours-an-adr-0015-amendment.md)):** the hosted clone behind `--repo-connection-id` (no `--repo-path`) runs through the per-connection clone cache inside `per_run_checkout` — hit/miss/refresh/fallback (one `cache: …` event line on the job's log), objects at rest ≤24 h, never a credential, fresh-clone fallback intact; argv unchanged |
| `infra-audit` | `cmd_infra_audit` / `_cmd_infra_audit_inventory` | ⚠️ narration only | `audit_reports` (`kind="infra"`, optional `repo_connection_id`) + `runs`; `--report-baseline` also → `baseline_sections("07")` via `report-baseline`; **the `--cloud` inventory path also writes one `deployment_view` packet (below)** | F19 (template/`--live` drift, Azure+Bicep) and **F20a** (`--cloud {azure,gcp,aws}` live inventory + `--question`, spec phase-b/21 R6). Read-only cloud call — one `list` per adapter, never a write. `--region` for aws/gcp. `--repo-connection-id` (optional) tags the `audit_reports` row for D4's repo-scoped §11 lookup. **`--report-baseline`** (unit D4, ADR 0073/VD1/VD2/VD7, opt-in): posts the `--cloud` narrative as arc42 section 07 through the existing `report-baseline` path — `_report_infra_audit_baseline` computes a hand-rolled `input_digest` from `{cloud, inventory, drift}` (never the narrative) via `baseline_deriver.canonical_json`, so an unchanged cloud doesn't bump §07's version despite fresh LLM wording each run; requires `--repo-connection-id`; no-ops with a warning when narration failed/absent rather than posting empty text. §07 never joins `baseline_deriver.BASELINE_SECTIONS` — no second LLM pass, no prompt pair. **Unit D13 (ADR 0103 §6, VD11, spec phase-d/22 `tasks/05`, 2026-09-06): `_cmd_infra_audit_inventory` PRODUCES one `deployment_view` packet** on a non-dry-run success (`producer='agent'`, `produced_by='infrastructure'`, `status='draft'`, `payload_json={resources, drift?}`, `subject_type='dossier'` per the frozen registry shape, `subject_id='cloud:<cloud>'` — no dossier is invented for the cloud path). Prints the packet id. Infrastructure gets **no admission check** — it consumes nothing, proposes nothing. Skill `infrastructure` **Unit R20 ([ADR 0173](../../../decisions/0173-baseline-section-07-is-the-infra-audit-report-reused-and-extended-and-the-deployment-button-reads-the-stored-findings.md) §2, spec phase-b/47, 2026-09-19): `--org-id <org> [--product-id] --report-baseline` is the hosted §07 run** (`_cmd_infra_audit_hosted`) — binds every read from stored org state (`_tenant_env_from_grant` over each active `infra_read` grant; pipelines via `_hosted_pipeline_reads`: GitHub per repo connection, AWS on `pipeline_read`, ADO when runtime config names org+project), stores `infra`/`pipeline` rows under the org with one shared `run_id`, posts ONE product-scoped §07 with `input_digest = infra_audit.section_07_digest(section_07_source(…))` (inventory + pipelines with triggers, no runs); any failed read posts nothing. Enqueued only by `POST …/read-cloud` |
| `infra-propose` | `cmd_infra_propose` | ⚠️ one LLM call | `POST /api/cloud-proposals` (hosted) → `cloud_change` approval; `~/.agent-platform/spool/cloud-proposals.jsonl` on failure. `--open-pr` → a **draft** PR (`github_pr.open_draft_pr`) | **F20b** (spec phase-b/22 R7). `--cloud` + `--change` required; `--repo-path` / `--open-pr` / `--dry-run`. Propose-only — prints `ChangeProposal.to_markdown()` and stops; the runtime never runs a `commands[]` entry (grep-enforced across `agent_core/cloud_ops/`). **BREAKING (unit D13, [ADR 0103](../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §6, spec phase-d/22 `tasks/05`, 2026-09-06): REQUIRED `--packet-id`** naming a signed `deployment_view` packet (the one `infra-audit --cloud` produces, signed by a human with the `sre_ops` slot) — `require_admitted_packet` is called **before any read**, so a missing/unsigned/wrong/unreachable packet ⇒ exit 1, four-part diagnostic, **no live-inventory read, no HTTP POST, no `cloud_change` approval**. No override flag. DevOps consumes; Infrastructure produces and is unchecked; SRE gets neither (VD11 / [ADR 0061](../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md) §1) |
| `infra-verify` | `cmd_infra_verify` | ❌ | `POST /api/cloud-proposals/{id}/verification` (hosted) | **F20b** tasks/02. `--proposal <id>` required. Runs the proposal's read-only `expected_check` via `cloud_ops/verify.run_expected_checks` and posts `pass｜fail｜unverified` onto the gate; exit `2` if not fully verified |
| `pipeline-audit` | `cmd_pipeline_audit` | ⚠️ narration only | `audit_reports` (`kind="pipeline"`, optional `repo_connection_id`) + `runs` | **F20c** (spec phase-b/23 R8). `--system {github,azure,aws}` required; `--question` / `--repo-path` / `--repo-slug` / `--region` / `--dry-run` / `--repo-connection-id` (optional, unit D4). Read-only — `pipeline_query.list_pipelines`/`recent_runs` issue `GET`/`list_*` only, per-system adapter. GitHub rides the existing App token; Azure needs an ADO PAT with Build (read); AWS uses the R6 `AGENT_AWS_*` read cred. Skill `devops` **Unit R20 (2026-09-19):** each pipeline in the findings carries `trigger` (`merge_to_main｜tag｜manual｜schedule｜null`, LLM-free `agent_core/pipeline_triggers.py::propose_trigger` over the definition `pipeline_query.pipeline_definition` fetched read-only) and each run `branch` (`PipelineRun.branch`) |
| `pipeline-status` | `cmd_pipeline_status` | ❌ no LLM | `audit_reports` (`kind="pipeline_status"`, `tenant_id=org`, `run_id`=the build run) — nothing else | **Unit R20** ([ADR 0173](../../../decisions/0173-baseline-section-07-is-the-infra-audit-report-reused-and-extended-and-the-deployment-button-reads-the-stored-findings.md) §4, spec phase-b/47 tasks/02). `--org-id --run-id` required. Refuses a run `_helpers.deploy_check_eligible` rejects. Reads the build run's PR read-only (`github_api.get_pull_request`, App token): not merged → every applicable pipeline "no run found yet — the PR isn't merged yet" with **no pipeline read**; merged → `recent_runs` per §07-confirmed `merge_to_main`/`tag` pipeline, the run whose `head_sha` = `merge_commit_sha`, else the newest run on the PR base branch labelled "the pipeline's newest run — not necessarily this commit's". States running/passed/failed/no_run/not_merged. No run record, no job column. Enqueued only by `POST /api/orgs/{org}/check-deployment` |
| `pipeline-rerun-proposal` | `cmd_pipeline_rerun_proposal` | ⚠️ one LLM call (narration path shared) | `POST /api/cloud-proposals` (hosted) → `cloud_change` approval; `~/.agent-platform/spool/cloud-proposals.jsonl` on failure | **F20c** (spec phase-b/23 R8). `--system` + `--run <id>` required; `--pipeline` / `--repo-path` / `--dry-run`. `DevOpsAgent.propose_rerun` → `ChangeProposal` whose `commands[]` is the literal re-run text for a human (`gh run rerun` / `az pipelines run` / `aws codepipeline start-pipeline-execution`) + a read-only `expected_check`. **No `--trigger`/`--now` flag** — the runtime never calls a CI API. **BREAKING (unit D13, [ADR 0103](../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §6, spec phase-d/22 `tasks/05`, 2026-09-06): REQUIRED `--packet-id`** naming a signed `deployment_view` packet — admitted via `require_admitted_packet` **before** any read or any `post_cloud_proposal` call; missing/unsigned/wrong/unreachable ⇒ exit 1, four-part diagnostic, no HTTP POST, no approval. No override flag |
| `pipeline-author` | `cmd_pipeline_author` | ⚠️ one LLM call (rationale only) | `POST /api/cloud-proposals` (hosted) → `cloud_change` approval; `--open-pr` → a **draft** PR (`github_pr.open_draft_pr`) | **F20d** (spec phase-b/24 R9). `--system` required; `--repo-path` / `--section-07 <path>` / `--open-pr` / `--dry-run`. `DevOpsAgent.author_pipeline` grounds the pipeline file in the repo's real build (VD2), generates it deterministically as valid YAML, emits it as `ChangeProposal.iac_patch`. **No `--deploy`/`--apply` flag** — authoring only. **BREAKING (unit D13, ADR 0103 §6, spec phase-d/22 `tasks/05`, 2026-09-06): REQUIRED `--packet-id`** — same signed `deployment_view` admission, same enforcement point, as `pipeline-rerun-proposal` above (shared `agent_core.cli.pipeline._require_deployment_view` helper) |
| `sre-digest` | `cmd_sre_digest` | ⚠️ narration only | `audit_reports` (`kind="reliability"`, optional `repo_connection_id`) + `runs` | **F20e** (spec phase-b/25 R10). `--cloud {azure,gcp,aws}` / `--system {github,azure,aws}` / `--repo-path` / `--dry-run` / `--repo-connection-id` — all optional; a missing signal source is recorded `absent`, never fatal (VD3). `sre_digest.collect_signals` (deterministic, no LLM) → `SREAgent` posture digest → Activity. **No gate, no proposal, no command** — the SRE agent is a problem-finder (grep-enforced). `--repo-connection-id` (unit D4) is read by D4's §11 release-sign-off attach lookup — the digest itself is unchanged. Skill `sre` |

The three **bold** commands are the plugin's deterministic contract: **no LLM, no network** ever
([../guardrails.md](../guardrails.md) A9). Adding a subcommand = `cmd_*` + `add_parser` + `set_defaults(func=…)`, and it is ask-first (K3).

Common flags on the diff-taking commands: `--repo-path`, `--local`, `--base`, `--head`, `--pr`,
`--output`, `--dry-run`; plus `--detection-mode` (impact).

---

## 2. HTTP — `agent_monitoring/api/`

A package since [ADR 0088](../../../decisions/0088-a-large-surface-may-be-a-package-the-import-path-is-the-seam.md):
all routes below are still declared inline in `create_app` (`_app.py`); helpers and Pydantic bodies
are in `_helpers.py`. `agent_monitoring.api.create_app` is unchanged. Layer B (routes →
`routes/<family>.py` APIRouter modules) is pending.

**Waiting users (unit P8, [ADR 0091](../../../decisions/0091-org-founding-is-founder-link-only-new-signins-wait.md), spec phase-b/36 `tasks/01`):**
`Identity.org_id` is `Optional[str]` — a session with zero org memberships carries `org_id=None`.
`GET /api/me`, `GET /api/orgs`, and `POST /api/session/switch-org` handle that explicitly (the
first two don't need an org at all; the third scopes by the body's `org_id`, never the identity's).
Every other route below that reads `identity.org_id` as an implicit tenant scope now depends on
`require_org_identity`/`require_org_csrf_header` instead of `get_identity`/`require_csrf_header`
— a `403 "No org membership yet"` for a waiting caller, rather than querying or writing with a
null tenant scope. The full site-by-site list lives in the implementation log's 2026-09-05 entry,
not repeated per-row here.

**In-app org creation retired (unit P8 `tasks/03`, ADR 0091 VD10):** `POST /api/orgs` is kept
registered but `403`s unconditionally for every caller, admin included — there is no exception
path, and no request body is read. Founder-link mint/consume (`POST /api/founder-invites`,
`GET /auth/founder/{token}`, above) is the only way to found an org.

Routes marked 🍪 are `require_cookie_decider` ([ADR 0151](../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) §4,
spec phase-d/30 `tasks/01`, 2026-09-17): a bearer PAT gets `403 "Decisions are made in the app, not
with an API token (ADR 0151 §4)"` — cookie session only.

### JSON API

| Method + path | Calls | Notes |
|---|---|---|
| `GET /api/runs` | `db.list_runs(tenant_id, status, limit, offset)` | filters + paging (the route passes no `dossier_id`; that keyword is for `_dossier_build_records`) |
| `POST /api/ping` | `db.get_org` | Auth + org echo ([ADR 0227](../../../decisions/0227-the-send-direction-gets-a-stateless-ping-and-append-only-session-notes-a-report-channel-never-a-decision-channel.md)). Cookie (CSRF-checked) or bearer PAT; returns `{org_id, org_name, user_email, auth_source}`. No state, no side effect. The internal credential gets `403` (POST is never on its allow-list) |
| `POST /api/dossiers/{id}/notes` | `db.create_dossier_note` | Append a session note `{text ≤4000, kind: progress｜blocker｜note}`; any org member, PAT or cookie (CSRF on cookie); author/org/`auth_source` stamped from the `Identity`. `404` for a missing or other-org dossier. Append-only, display-only — never a gate input (ADR 0227) |
| `GET /api/dossiers/{id}/notes` | `db.list_dossier_notes` | The request's notes, oldest first. The same list also rides `GET /api/dossiers/{id}` as `session_notes` (what the request page renders from its 3 s poll) |
| `POST /api/runs` | `AgentHistoryEngine.record_terminal_run` (+ `db.save_context_snapshot`) | bearer PAT; ingest an already-completed **native-skill** run (phase-b/13, ADR 0044). `initiated_by`/`tenant_id`/`deployment_model="native"` stamped server-side from the `Identity`, never the body. Terminal `status` only (`succeeded`/`failed`/`pending_approval`) creates a run row — `422` for anything else except `started`. `201 {run_id, ...}`. **Optional `dossier_id`/`packet_id`** (unit D14, ADR 0107 §1/§2) — each verified to belong to the caller's org via `db.get_dossier`/`get_packet` before storing (`404 "Dossier/Packet not found"` on a cross-org or nonexistent id, Review Note 5); both `NULL` when omitted, never `""`. **Unit U18 side effect** (ADR 0202 §1, VD1): when `action` is `build`/`feature-build`, `status == "succeeded"` and `pr_number` is set, resolves the run's dossier (from `dossier_id` or the named `packet_id`'s subject) and, if it ratifies `qa_test_owner`, enqueues one hosted `qe-draft` job (`_helpers.enqueue_qe_draft_job`) — enqueue only, no GitHub call, no clone, no model call in this request (ADR 0059). The response carries `qe_draft_job_id` on success or a plain-language `qe_draft` string naming why not (no dossier named, dossier doesn't ratify `qa_test_owner`, or the enqueue itself failed) — never fails the ingest. **`status == "started"`** (unit U23, ADR 0210 §4) is a separate, non-terminal branch handled before the terminal-status check: creates **no** run row, no history-engine record, no context-snapshot save and never reaches `record_terminal_run`; `dossier_id`/`packet_id` ownership is still verified (`404` on a cross-org/nonexistent id), then — if a dossier resolves — best-effort appends `{"gate": "build_started", "text": "Build started[ for PR #N]."}` to `feature_brief_json` (failures logged and swallowed, mirroring the `build_finished` append above); always returns `202 {"acknowledged": true}`. **2026-09-30 (ADR 0216 correction (c), [ADR 0229](../../../decisions/0229-a-request-carries-any-number-of-pr-links-and-qa-is-always-a-person.md)):** a `build`/`feature-build` report's full `report` text is kept in the run's `context_snapshots` row as `feature_build.{status, self_check_report}` (merged into any `context_snapshot` sent — the body shape is unchanged), and a succeeded report's PR link is **appended** to the request's links (`_helpers.set_request_pr_links`), never replacing one |
| `POST /api/baseline/sections` | `db.upsert_baseline_section` | cookie or bearer PAT; ingest one derived arc42 **baseline section** (unit D1, [ADR 0047](../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)), or author a **vision section** (unit D5, [ADR 0076](../../../decisions/0076-vision-sections-are-baseline-sections-rows-authored-not-derived.md)). Product-scoped since unit D8 ([ADR 0092](../../../decisions/0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md) §1): `tenant_id` from the `Identity`; `repo_connection_id` still names the caller's connection for the `404` auth check (not the caller's → `404`) but no longer scopes the row — `product_id` is resolved server-side via `get_or_create_org_product_profile`. Body `{repo_connection_id, arc42_section, text, produced_by, input_digest}` — unit D2's `correspondence` field was **retired** by unit D8 `tasks/03` ([ADR 0093](../../../decisions/0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md) §3); realization now lives in `block_realizations`, populated by the import (`tasks/04`), never by this route. **Auth-source branch (D5, narrowed by [ADR 0144](../../../decisions/0144-a-derived-baseline-section-cannot-be-hand-overwritten-only-re-derived-or-instructed.md) §1):** a **cookie**-authenticated call stamps `produced_by="authored:<identity.email>"` server-side (`"authored:unknown"` if the identity carries no email) and ignores any client-supplied `produced_by`/`input_digest` — **but only when the existing row's stored `produced_by` is empty or already `authored:*`**. If the existing row is currently agent-derived (`produced_by` set and not `authored:*`), the cookie write is refused with **`409`** naming the two real paths (re-run understanding, or a future instruction the model acts on) — `_helpers.ingest_baseline_section(..., guard_against_derived_overwrite=True)` raises `DerivedSectionOverwriteRejected`, caught in the route. No coverage restriction otherwise — any of the twelve arc42 sections may be authored when unfounded or already authored. A **bearer PAT** call (the runtime reporting a real derivation) is unchanged and never guarded: no-ops on a stored `input_digest` match (ADR 0048); else idempotent on `sha256(normalize(text))` — same text twice → one row, unchanged `version`; changed text → `version+1`, still `observed`. `201 {arc42_section, version, status}`, or `409 {detail}` on the derived-overwrite guard |
| `GET /api/baseline/sections/digest` | `db.get_baseline_section` | cookie or bearer PAT; `?repo_connection_id&arc42_section` → `{input_digest, version}` or `404` (no row / not the caller's connection). `repo_connection_id` is the auth check only (unit D8) — the lookup resolves the org's product via `get_or_create_org_product_profile`. The runtime's pre-draft input-gate (unit D1, [ADR 0048](../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md) §2) — a match means `report-baseline` skips the LLM pass |
| `GET /api/products/{product_id}/baseline` (+ `/{arc42_section}`) | `db.get_baseline_sections` / `db.get_baseline_section` | cookie or bearer PAT (unit D8, ADR 0092 §1, **built 2026-09-05**); the product-scoped replacements for the two repo-scoped GET routes below — same response shape. `404` if `product_id` is not this org's. Each row also carries `code_checked_at` (string or `null`; spec [phase-b/95](../../specs/phase-b/95-the-close-writes-brain-cards-only-from-code-and-dates-each-check/spec-plan.md) VD7) — shown as "Not checked against code since <date>" / "Never checked against code" on the Product page sections (`sections.tsx::codeCheckedLine`, Overview, write-up) and the section sign-off card (`Approvals.tsx`). The section lookup no longer carries `claim_checks`, and the keep-or-remove route under it is gone ([ADR 0254](../../../decisions/0254-the-web-apps-brain-claim-check-is-retired-and-its-stored-marks-are-dropped.md), spec [phase-b/94](../../specs/phase-b/94-retire-the-web-apps-brain-claim-check/spec-plan.md)) |
| `GET`\|`POST /api/products/{product_id}/blocks` | `db.list_product_blocks` / `db.upsert_product_block` | cookie, `get_identity`\|`require_org_csrf_header` (unit D8, ADR 0093 §2, **built 2026-09-05**); the block roster. POST body `{block_key, name, purpose, kind, owner_persona?, describing_section?}`; `422` if `kind` not in `service｜app｜library｜datastore｜job｜external`. Plain upsert-by-`block_key` — conflict detection against an existing block is the import's (`tasks/04`), never this route's. `404` if `product_id` is not this org's |
| `GET`\|`POST /api/products/{product_id}/seams` | `db.list_seams_with_consumers` / `db.upsert_product_seam` | as above (ADR 0093 §1/§5). GET returns each seam with its consumer rows joined in, plus the serialized unknown-consumer rule: `consumers_state` (`known`\|`unknown`) and `consumers_message` (`null`, or the literal `unknown consumers — human check`) — implemented once in `db.list_seams_with_consumers`, never per route. POST body `{seam_key, provider_block_key, contract_kind, identifier, owner_persona?, stability?, relationship?, describing_section?}`; `422` if `provider_block_key` is empty — a seam has exactly one provider |
| `GET`\|`POST /api/products/{product_id}/seams/{seam_key}/consumers` | `db.list_seam_consumers` / `db.upsert_seam_consumer` | as above. POST body `{consumer_block_key, evidence}`; `422` if `evidence` not in `derived｜declared｜unknown`. Spec phase-b/91 VD7: a `declared` row removes the seam's `unknown` row in the same commit (`upsert_seam_consumer(replace_unknown=True)`, both backends — never zero rows); `{seam_key:path}` so a route seam key containing `/` (`…:POST:/v1/ask`) matches (the same converter on `POST /api/seams/{seam_key}/changes`). The Connections tab's admin-only *Add caller* is its only SPA caller |
| `GET`\|`POST /api/products/{product_id}/realizations` | `db.list_block_realizations` / `db.upsert_block_realization` | as above (ADR 0093 §4) — the `section_correspondence_edges` replacement, a block in the middle so one block may span repos. POST body `{repo_connection_id, block_key, path, source}`; `404` if `repo_connection_id` is not this org's. Populated by the import below (unit D8 `tasks/04`) |
| `POST /api/products/{product_id}/import` | `agent_core.agents.product_import.run_product_import` | cookie, `require_org_csrf_header` (unit D8, ADR 0095 §2, **built 2026-09-05**); the ordered, conflict-stopping first import — see [map/03](03-runtime-flows.md#r14--the-ordered-first-import-that-populates-the-product-roster) R14. Body `{order?, resolutions?}`. Runs **synchronously** (not job-queued — see R14's "Not verified" note). **admin-only since unit U2** (phase-b/40 VD8, ADR 0134 §3, 2026-09-15 — `db.get_org_role(...) != "admin"` → `403`, before `run_product_import`; the route accepted any org member before). `404` if `product_id` is not this org's; `404` if the product has no product profile |
| `GET /api/products/{product_id}/questions[?status=open]` | `db.list_product_questions` | cookie, `get_identity` (unit U3, ADR 0140 §2/§4/§9, spec phase-b/41 `tasks/03`, **built 2026-09-16**); any org member may read (ADR 0037). `?status=open` is what Product's "Questions for you" queue reads. With no `status` at all, every row — every status, `moment='note'` rows included — which is what Product's note box and out-of-date signal read (unit U5 session C, `api.ts::fetchProductQuestions(id, status: string｜null = "open")` — `status: null` is the client's own way to omit the query parameter; the server route itself is unchanged, `list_product_questions`'s `status` was already optional). `404` if `product_id` is not this org's |
| `POST /api/products/{product_id}/questions/{qid}/answer` | `answer_product_question` (`api/_helpers.py`) | cookie, `require_org_csrf_header` (as above, **built 2026-09-16**); body `{option?, text?, unknown?, dismiss?}`. A `fact_key`-bearing question writes through `ingest_profile_answer` **first** (`produced_by='interview'`) — a member answering a question that changes workspace settings (e.g. `cloud_provider`) gets the same `403` unit D6 already enforces there, and the question is left `open`. `unknown=true` is "I don't know" (`answered`, both `answer_option`/`answer_text` `null`); `dismiss=true` never touches `product_profile_answers`. `201`; `404` unknown question; `409` question already resolved; `422` bad body. **ADR 0148/0150 (2026-09-17):** a typed `text` on an enum `fact_key` is matched to an option by one small LLM call; landing on `"other"` adds a `warning` string to the `201` body — the connector message for `cloud_provider` (which then routes like `none`), the "nothing reads this answer yet" message for every other enum; no other response changes |
| `POST /api/products/{product_id}/understand` | `db.create_job(action="understand-product")` | cookie, `require_org_csrf_header`, admin-only (as above, **built 2026-09-16**, same gate as `POST .../import`); unit U3 `tasks/04` (ADR 0141 §3, VD12, 2026-09-16) wires this to a job — enqueues `agent-cli understand-product --org-id --product-id`, returns the created job row. Spec phase-b/91 VD9: optional body `{fresh, confirm}` (`ProductUnderstandRequest`) — `fresh` alone enqueues nothing and returns `200 {needs_confirm: true, edited_descriptions, declared_callers, parts}` (`product_import.roster_discard_counts`); `fresh`+`confirm` enqueues the same job with `--fresh` (Start fresh, Product → Connections, admin only; member 403 on both). No body = the plain Re-run, unchanged. No read; see [map/03](03-runtime-flows.md#r22--when-understanding-runs-first-read-all-read-new-repo-a-click--never-a-push) R22 |
| `POST /api/products/{product_id}/notes` | `db.create_product_note` | cookie, `require_org_csrf_header` (unit U5, [ADR 0145](../../../decisions/0145-product-is-one-five-step-guided-flow-a-derived-section-is-changed-by-a-note-the-model-reads.md) §2, spec phase-b/43 `tasks/01`, **built 2026-09-17**); any org member may write. Body `{arc42_section, text}`; `422` unless `arc42_section ∈ {01,03,12}` (only those sections' input document reads `clarifications`) or `text.strip()` is empty/over 2000 characters. `201` = the row, stored as an already-`answered` `product_questions` row with `moment='note'` and no `fact_key` (VD5) — never appears in `?status=open`, reaches drafting unchanged through the existing `clarifications` path (`product_import.py::_load_product_inputs`). No migration, `agent_core/` untouched |
| `POST /api/products/{product_id}/notes/{note_id}/withdraw` | `db.withdraw_product_notes` | cookie, `require_org_csrf_header` (as above); any org member may withdraw. `200` = the row (`status: "dismissed"`); `404` when no active note with that id exists for this product in the caller's org |
| `PATCH /api/products/{product_id}` | `db.rename_product_profile` | cookie, `require_org_csrf_header`, **admin-only** (`_require_org_admin`) (unit U5, [ADR 0146](../../../decisions/0146-the-product-name-is-its-own-fact-seeded-from-the-org-name-once-renamed-by-an-admin.md), spec phase-b/43 `tasks/01`, **built 2026-09-17**); mirrors `PATCH /api/orgs/{org_id}`. Body `{name}`; trimmed, `422` if empty; member → `403`; another org's product → `404`. Touches `product_profiles.name` only — the org's name and `update_org_name` are untouched (Review Note 10) |
| `POST /api/docs-mirror/files` | `db.replace_doc_mirror_files` | cookie or bearer PAT; ingest the **complete** current documentation file set for one repo connection (unit D7, [ADR 0075](../../../decisions/0075-the-documentation-mirror-holds-a-durable-verbatim-copy-of-customer-docs-a-named-exception-to-adr-0015.md)). Body is `{repo_connection_id, files: [{path, text}]}` — **`tenant_id` is not a body field**, the server stamps it from the authenticated `Identity`. Reconciles to exactly the listed set: upserts each path by content hash, deletes any stored row whose path is absent (the customer deleted that file). `404` when the connection is not the caller's org's. `201` → `{repo_connection_id, files: [{file_path, version}]}`. No ratification, no `arc42_section`, no version history (ADR 0075 Decision 2/3) — a durable verbatim copy, the named exception to [ADR 0015](../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md). Written by `agent-cli report-docs-mirror` |
| `POST /api/cloud-proposals` | `AgentHistoryEngine.record_terminal_run` + `db.create_approval(type="cloud_change")` + `db.update_approval_patch_data` | bearer PAT; the execution runtime posts a Track C `ChangeProposal` (unit R7, spec phase-b/22 VD5 / [ADR 0063](../../../decisions/0063-the-sre-ops-approver-is-an-org-scoped-persona-slot-not-a-per-dossier-claim.md) §5). Creates one `pending_approval` run + one `cloud_change` approval, `assigned_to` = the org's `org_personas['sre_ops']` user (earliest org admin as substitute). `tenant_id`/`initiated_by` from the `Identity`. `201 {proposal_id, run_id, assigned_to, assignee_is_substitute, status}` |
| `GET /api/approvals/{id}` | `db.get_approval` | one approval, org-scoped; used by `agent-cli infra-verify`. `404` if not the caller's org's |
| `GET /api/approvals/{id}/delta` | `db.get_baseline_section_by_id` + `difflib.unified_diff` + `db.list_product_blocks` + `db.list_block_realizations` | cookie auth, org-scoped (unit D3, spec phase-d/12, VD2). For a `section_ratification` row (stale resolved, or a superseding pending gate — uses the superseded row's snapshot; since
2026-09-19 any other pending gate on a section signed before uses that section's latest signed
snapshot, so a hand-opened *Re-sign* has a delta too; the diff splits without line ends so a text with
no final newline no longer glues its last removed and added lines): `{signed_version, current_version, prose_diff, current_artifacts}`. A **delta**, never the full current text (product-vision §6.1). `404` for any other approval type or when no signed snapshot exists. `current_artifacts` now reads `block_realizations` (unit D8, ADR 0093 §4) joined through `product_blocks.describing_section == arc42_section` — the product-scoped replacement for the connection-merge unit D8 `tasks/01` used as an interim state |
| `POST /api/cloud-proposals/{id}/verification` | `db.update_approval_patch_data` (merges `verification`) | cookie or bearer PAT; records a read-only `CheckResult` under `patch_data.verification` (unit R7 tasks/02). Never resolves the gate. `404` if not a `cloud_change` approval in this org |
| `GET /api/orgs/{org_id}/personas` | `db.list_org_personas` | any member — display is open to all (ADR 0037). `[{persona, user_id, assigned_by, assigned_at}]` |
| `POST /api/orgs/{org_id}/personas` | `db.set_org_persona` + `db.reassign_pending_cloud_change_approvals` | **admin-only** (unit R7, ADR 0063 §2) — `_require_org_admin`. `{persona, user_id}`; `422` unknown persona or non-member `user_id`. **Allowed personas since [ADR 0151](../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) §2 (spec phase-d/30 VD3, 2026-09-17): `sre_ops｜tech_lead｜product_manager｜architect`** — the slot a dossier-less gate resolves its owner through. Upsert (reassignment is an admin act, not `409`); an `sre_ops` assignment re-points every still-pending `cloud_change` gate (the other three re-point nothing). `200` = the slot row. SPA: `Settings/OrgRolesSection.tsx` (admin picker, member read-only) |
| `POST /api/baseline/sections/{id}/ratification` | `db.get_baseline_section_by_id` + `db.create_section_ratification_approval` | 🍪 (ADR 0151 §4). Opens a `section_ratification` `approvals` row against the section's **current** `version` (unit D1 `tasks/02`, [ADR 0047](../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md) §5). Body `{persona?}`. **Since unit D8 ([ADR 0092](../../../decisions/0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md) §5): `persona` is validated** — `422` unless it equals `_helpers.SECTION_ACCOUNTABLE_PERSONA[arc42_section]` (`01/03 → product_manager`, `02/04/05/06/08/09 → architect`, `07 → sre_ops`, `10 → qa_test_owner`, `11 → tech_lead`, `12 → domain_expert`; the route validated nothing before). `404` if the section id is not the caller's. `201` = the new approval row. Resolved through the existing `POST /api/approvals/{id}/approve\|reject` — approve → section `ratified` + `ratified_against_version` (or `409` if the version moved since gate-open); reject → section stays `observed`. **Since unit U2 (phase-b/40 VD7, ADR 0134 §3, 2026-09-15): `assigned_to` is resolved for *every* persona** through `_resolve_org_persona_assignee` — the org's slot for that persona, else the earliest org admin as substitute (ADR 0045); before this only `sre_ops` resolved and every other persona opened unassigned. The **resolve** permission: `sre_ops` → `_require_section_ratification_approver` (assignee or admin); **every other persona, since [ADR 0151](../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) §1/§2 → `_require_gate_owner`** — the org slot holder of `SECTION_ACCOUNTABLE_PERSONA[section]`, or an org admin (was: self-service) |
| `GET /api/orgs/{org_id}/repos/{repo_id}/baseline` | `db.get_baseline_sections` + `db.list_resolved_section_ratifications` | cookie or bearer PAT, org-scoped (`_require_org_membership`); resolves the connection's org's **product** (unit D8, ADR 0092 §1 — one product per org, no picker) and returns that product's baseline — a list of `{id, arc42_section, version, status, produced_by, ratified_against_version, updated_at, has_stale_ratification}` (`id`/`produced_by` added unit D5 `tasks/02` — the vision-section surface needs the row id to open ratification and `produced_by` to distinguish `authored:` from a derived label; `has_stale_ratification` is unit D3 — true when a resolved ratification for that section has gone stale). Another org's token → `404`. Kept working alongside the product-scoped `GET /api/products/{product_id}/baseline` above rather than breaking every existing caller in one step |
| `GET /api/orgs/{org_id}/repos/{repo_id}/baseline/{arc42_section}` | `db.get_baseline_section` | as above plus the section's current derived `text`; `404` if not derived yet |
| `GET /api/orgs/{org_id}/repos/{repo_id}/docs-mirror` | `db.get_doc_mirror_files` | cookie or bearer PAT, org-scoped (`_require_org_membership`); the repo's documentation mirror (unit D7, [ADR 0075](../../../decisions/0075-the-documentation-mirror-holds-a-durable-verbatim-copy-of-customer-docs-a-named-exception-to-adr-0015.md), spec phase-d/15 `tasks/02`, **built 2026-09-01**) — a list of `{file_path, version, content_hash, updated_at}`, **no `text`**. Another org's token → `404`; unknown repo → `404` |
| `GET /api/orgs/{org_id}/repos/{repo_id}/docs-mirror/{file_path:path}` | `db.get_doc_mirror_file` | as above plus the file's current verbatim `text`; `404` when the path is not in the mirror |
| `GET /api/ontology?org_id=<id>[&version=]` | `agent_core.ontology.load_ontology` | cookie or bearer PAT + `_require_org_membership` on `org_id` (unit D6, [ADR 0071](../../../decisions/0071-the-product-ontology-is-an-authored-schema-the-onboarding-interview-is-llm-run.md), spec phase-d/13 `tasks/01`, **built 2026-09-01**; v2 added unit D8, [ADR 0095](../../../decisions/0095-the-onboarding-interview-learns-repository-roles-and-per-repo-build-and-test.md)); the authored ontology artifact — `{version, categories: [{key, label, fields: [{key, label, question, type, required, consumed_by, enum_values, help, detectable, writes_through_to, item_fields, asked, critical}]}]}`. `item_fields` (v2, `null` unless `type == "record_list"`) is `[{key, label, question, type, required, enum_values, help}]` — the per-item schema. `critical` (v3, [ADR 0155](../../../decisions/0155-critical-vs-good-to-have-product-questions-and-free-text-clarification.md)) is `true` for the 11 fields that feed a live integration or `org_runtime_config` — see `compute_completeness` below. `?version=` defaults to v1; `org_id` is required only to gate the read; the artifact itself is not org-scoped |
| `GET /api/orgs/{org_id}/products/{product_id}/profile` | `db.get_product_profile` + `db.get_profile_answers` | cookie or bearer PAT + `_require_org_membership` (unit D6, **built 2026-09-01**); `{profile, answers}`. `404` if no such product profile in this org |
| `GET /api/orgs/{org_id}/products/{product_id}/profile/completeness` | `agent_core.ontology.compute_completeness` | as above (unit D6, **built 2026-09-01**; `unresolved_critical` added [ADR 0155](../../../decisions/0155-critical-vs-good-to-have-product-questions-and-free-text-clarification.md), 2026-09-18); `{overall, by_category, missing_required, unresolved_critical}`, computed against the profile's own `ontology_version`, never stored. `UNKNOWN_ANSWER`/dismiss always counts as answered now (never in `missing_required`); a `critical` field resolved that way is listed in `unresolved_critical` instead — a warning, never a gate. A `produced_by='auto'` answer (a detected-but-unconfirmed proposal) does not count until re-submitted under a different `produced_by` — the Product page's proposal cards ([ADR 0157](../../../decisions/0157-an-auto-proposal-never-overwrites-a-confirmed-answer-and-a-proposal-is-confirmable-in-the-ui.md) §3, 2026-09-18) are how a person does that; before they existed a `product_name`/`product_description` proposal was unconfirmable and the step could never be finished |
| `POST /api/orgs/{org_id}/products/{product_id}/audit` | `_helpers.enqueue_audit_job` → hosted `agent-cli audit` job per repo connection | cookie + `_require_org_admin` (phase-b/46, ADR 0171 §7, built 2026-09-19); `202 {job_ids}`; `404` unknown product, `409` no repo connection, member `403`. A still-queued job for the same connection is reused. Not in `ALLOWED_HTTP_JOB_ACTIONS` |
| `GET /api/orgs/{org_id}/products/{product_id}/audit/reports` and `…/reports/{report_id}[?format=markdown]` | `db.list_audit_reports` / `db.get_audit_report` + `_helpers.audit_report_view` | cookie or bearer + `_require_org_membership` (any member reads); `kind="critical_promises"` only; each report carries `findings` and a read-time `delta` (new / still_broken / resolved) against the previous report of the same repo connection; `format=markdown` → `text/markdown`, limits line first |
| `POST /api/orgs/{org_id}/products/{product_id}/read-cloud` | `_helpers.enqueue_read_cloud_job` → hosted `agent-cli infra-audit --org-id … --product-id … --report-baseline` | cookie + membership + the `sre_ops` slot holder **or** org admin on the path org (else 403); 404 no product; 409 no repo connection; a queued run for the org is reused. Unit R20, [ADR 0173](../../../decisions/0173-baseline-section-07-is-the-infra-audit-report-reused-and-extended-and-the-deployment-button-reads-the-stored-findings.md) §2. Not in `ALLOWED_HTTP_JOB_ACTIONS` |
| `POST /api/orgs/{org_id}/check-deployment` (body `{run_id}`) and `GET …/check-deployment?run_id=` | `_helpers.deploy_check_eligible` → `enqueue_pipeline_status_job` (hosted `agent-cli pipeline-status`); `_helpers.deployment_check_view` | cookie + `_require_org_membership` — **any member** (it only reads); POST 404 unknown run, 409 not eligible, reuses a queued check for the same run; both return `{run_id, pending, result}` from the newest `audit_reports kind="pipeline_status"` row for the run. Unit R20 VD6/VD7 |
| `POST /api/orgs/{org_id}/products/{product_id}/profile/clarify-critical` | `agent_core.critical_field_clarification.extract_field_clarifications` | cookie + `_require_org_membership` (ADR 0155, 2026-09-18); body `{text}` — one free-text note from the Product-page banner. Proposes, never writes: `{proposals: [{field_key, label, value}], unavailable}` for the profile's current `unresolved_critical` fields, one small class-C LLM call (same shape as `enum_answer_match`, ADR 0150, but a separate seam — it attributes text to a field, never to an enum option). `unavailable: true` on any model failure (no proposals lost, no 500). The person reviews and confirms each proposal through the existing `POST /api/profile/answers` below |
| `POST /api/profile/answers` | `db.upsert_profile_answer` | cookie or bearer PAT (unit D6, spec phase-d/13 `tasks/02`, **built 2026-09-01**); ingest one onboarding-interview answer, the `POST /api/baseline/sections` sibling. `422` on an unknown `field_key` (not in the loaded ontology) or a token-looking `secret_ref` value. A field declaring `writes_through_to: org_runtime_config` is written through via the same validated `PUT /api/orgs/{id}/runtime-config` path (`_validate_binding_reference` still runs, existing bindings preserved) — but only for a confirmed answer (`produced_by != 'auto'`, `unknown=False`); an auto-proposal is stored, never written through. **Since unit U2 (phase-b/40 VD6, ADR 0134 §3, 2026-09-15): a `writes_through_to: org_runtime_config` field is admin-only** — `ingest_profile_answer` raises `PermissionError` → **403** (nothing stored) for a non-`auto`, non-`unknown` answer when `updated_by` is a non-admin member; `updated_by is None` (the hosted in-process path, ADR 0131) is not gated, and the CLI treats a 403 as not saved and never spools it (a retry would be refused forever). After each answer, opens a `profile_ratification` approval per category once that category's required fields are all answered (idempotent), resolved through the existing `POST /api/approvals/{id}/approve\|reject` → `db.ratify_profile_answers`. The `product_profile` row is get-or-created by `POST /api/orgs/{org_id}/product-profile` (below) |
| `POST /api/orgs/{org_id}/product-profile` | `db.get_or_create_org_product_profile` | cookie or bearer PAT + `_require_org_membership` (unit D6, [ADR 0077](../../../decisions/0077-one-product-profile-per-org-auto-provisioned-org-is-the-product-boundary.md), spec phase-d/13 `tasks/03`, **built 2026-09-01**); get-or-create the org's **single** product profile (org ≡ tenant, ADR 0067), named after the org, `ontology_version` pinned to `agent_core.ontology.CURRENT_ONTOLOGY_VERSION` (`2` since unit D8, ADR 0095 §4) for a *new* profile — an existing profile is returned as-is, never re-pinned or backfilled. Idempotent — returns the same row every call. `cmd_onboard_repo`'s interview step and the SPA Product-profile panel both resolve `product_profile_id` here |
| `GET /api/runs/{run_id}` | `db.get_run` + `db.get_dossier_by_run_id` + `yellow.compute_yellow` | 404 if missing. **Unit D10 `tasks/04`:** carries `yellow` (`{yellow, reasons}`) for the run's dossier if it has one, else `{yellow: false, reasons: []}` — derived on read, gates nothing (ADR 0039) |
| `GET /api/runs/{run_id}/context` | `db.get_run` + `db.get_context_snapshot` | returns a whole serialized `ContextBus` + `_stages` |
| `GET /api/stats` | `db.get_stats` + `_helpers.approval_request_line` | dashboard tiles; `pending_items` ([ADR 0211](../../../decisions/0211-the-inbox-and-home-show-one-row-per-request-every-decision-but-close-for-good-happens-inside-the-request.md) §1, 2026-09-25) = distinct pending requests + pending gates tied to no request, computed in the route (both backends), what the Inbox badge and Home read — `pending_approvals` stays the raw gate count; `total_cost_usd` = `SUM(runs.cost_usd)` (NULLs skipped, `null` when all-NULL) added phase-b/11 task 03 — surfaced as "Total spend" in the Activity header |
| `GET /auth/login` | `oauth_client.authorize_redirect` | starts the Auth0 OIDC flow ([ADR 0032](../../../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md) / [ADR 0043](../../../decisions/0043-auth0-is-the-identity-provider-for-the-hosted-deployment.md)); `GET /auth/callback` (below) completes it |
| `POST /auth/logout` | clears the `SESSION_COOKIE_NAME` / `CSRF_COOKIE_NAME` cookies | no DB read; always `{ok: true}` |
| `GET`\|`POST /api/tokens` · `DELETE /api/tokens/{token_id}` | `db.list_api_tokens` / `db.create_api_token` / `db.revoke_api_token` | the caller's own scoped PATs (D9/[ADR 0020](../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md)). `GET` returns prefix + created/last-used only, **never the secret**; `POST` (`ApiTokenCreateRequest` `{name, expires_in_days?}`, `require_org_csrf_header`) returns the plaintext **exactly once**; `DELETE` (`require_csrf_header`) → `{ok}` or `404`. Scoped to `identity.user_id` |
| `GET /api/agents` · `GET /api/agents/{name}` · `PATCH /api/orgs/{org_id}/agents/{name}` | `agent_core.agents.registry.get_agent_registry` + `db.list_org_agent_settings` / `db.get_org_agent_setting` / `db.set_org_agent_setting` | the agent roster with per-org enabled state (`_agent_card`). `GET /{name}` also carries the 10 most recent matching runs; `404` unknown agent. `PATCH` (`AgentSettingUpdateRequest` `{enabled}`, `require_csrf_header` + `_require_org_membership`) toggles an agent for the org — a disabled agent's `POST /api/jobs` is `403` |
| `PUT /api/me/profile` | `db.update_user_profile` (+ `db.get_user_profile`) | Unit U9 / [ADR 0181](../../../decisions/0181-the-profile-is-per-user-first-last-and-job-title-derive-the-display-name-and-email-stays-the-stored-record.md), spec phase-b/53 `tasks/01`. Body `ProfileUpdateRequest {first_name?, last_name?, job_title?}` (trimmed; blank → NULL); writes **`identity.user_id`'s row only** (`require_csrf_header`, no admin gate — ADR 0045 governs org config, not a person's own name); returns the `_me_payload` shape. `GET /api/me` and `switch-org` (`_me_payload`) now also carry `email`, `first_name`, `last_name`, `job_title` and the derived `display_name`; `GET /api/orgs/{org_id}/members` keeps `display_name` in its shape, now computed. |
| `GET`\|`PUT /api/me/notification-preferences` | `db.list_notification_preferences` / `db.upsert_notification_preference` | Phase D spec 08 `tasks/02` (D4/D5) — thin wrappers, no approval logic. `GET` (`require_org_identity`) → the caller's per-`(event_type, channel)` frequency rows; an empty list means all-defaults (immediate for approvals, digest otherwise). `PUT` (`NotificationPreferenceUpdateRequest` `{event_type, channel, frequency}`, `require_org_csrf_header`) upserts one and returns the full list |
| `POST /api/jobs` | `db.create_job` → `db.get_job` | enqueue — **HTTP callers only** (the webhook catcher, `hosted_client.post_job`); in-process enqueues call `db.create_job` directly and never pass here (the argv check below lives in `db.create_job`, so they get it too). `action` must be in `_helpers.ALLOWED_HTTP_JOB_ACTIONS` = `impact-pr`·`reindex-push`·`plan`, else `400`; any `argv` element `--initiated-by` / `--initiated-by=…` → `400` (the worker prepends the real one). `403` disabled agent (2026-09-13 pre-pilot hardening). `422` when the argv does not parse against the `agent-cli` parser — refused by `db.create_job` before a row exists ([ADR 0224](../../../decisions/0224-a-job-is-refused-at-enqueue-when-its-argv-does-not-parse-against-the-cli.md), 2026-09-28). `action="plan"` also runs `plan_submissions.submit_plan(..., check_only=True)` against the caller (its `--dossier-id`, if any) before the job is created — `403` a non-owner (unit R19, ADR 0151 §3, spec phase-d/30 `tasks/07`) |
| `GET /api/jobs` | `db.list_jobs(status, tenant_id)` | |
| `GET /api/jobs/{job_id}` | `db.get_job` | |
| `POST /api/jobs/{job_id}/pause\|resume` | `db.pause_job` / `db.resume_job` | queued jobs only |
| `POST /api/jobs/{job_id}/cancel` | `db.cancel_job` | terminates a running job by pid |
| `POST /api/schedules` | `db.create_schedule` → `db.get_schedule` | Phase 4 spec 03 task 03: `400` if `croniter.is_valid(cron)` fails; `tenant_id` always `identity.org_id`, never client-supplied (JobCreateRequest's convention) |
| `GET /api/schedules` | `db.list_schedules(tenant_id=identity.org_id, enabled)` | |
| `GET /api/schedules/{schedule_id}` | `db.get_schedule` + route-layer tenant check | `404` (not `403`) if the schedule belongs to another org — `get_schedule` itself isn't tenant-scoped |
| `PATCH /api/schedules/{schedule_id}` | `db.update_schedule` | any subset of mutable fields; `400` if a new `cron` fails `croniter.is_valid` |
| `DELETE /api/schedules/{schedule_id}` | `db.delete_schedule` | `204` |
| `POST /api/schedules/{schedule_id}/run-now` | `agent_core.orchestrator.enqueue_job` | `202 {job_id}`; does not touch `last_fired_at` — the scheduler loop's own next tick is unaffected |
| `GET /api/activity` | `db.list_activity(org_id, repo, agent, actor, status, limit, offset)` | phase-d/05 task 01: merges `jobs`+`runs` into one unified-status feed, filtered/paginated in SQL. Consumed by `frontend/src/pages/Activity.tsx` (task 02, session 2a) **Unit R20:** each row also carries `can_check_deployment` from `_helpers.annotate_deploy_check` (same rules as `deploy_check_eligible`; the SSE stream annotates the rows it emits) Since phase-b/56 each row gains `request` (`_helpers.annotate_request` — `{dossier_id, heading, closed, gate_type}`; nothing stored), so a run links to its request and a waiting row opens the gate's section. |
| `GET /api/activity/stream` | `db.list_activity(org_id, repo, agent, actor, status, limit=200)` polled every 2.5s, one loop per `(org_id, repo, agent, actor, status)` | phase-d/05 task 02 step 4 (D2 — SSE): `StreamingResponse` (`text/event-stream`), org-scoped via `get_identity`, poll-and-diff over the same query (this feed does not read `change_log`; the org change stream below does). Takes the same `repo`/`agent`/`actor`/`status` filters as the plain GET route — filtering happens in the query, never in the browser (live-feed-session-1, 2026-09-25). **Live-feed session 2 (2026-09-26):** the poll loop moved from one per connection to `_app.py::_ActivityStreamLoop`, one per `(org_id, repo, agent, actor, status)`, shared by every subscriber with the same filters (`_get_activity_loop`, a module-level registry inside `create_app`) — N open tabs on the same filters cost one DB read per tick, not N; the loop's task starts with the first subscriber and is cancelled when the last one leaves. Emits only rows whose `unified_status` changed since the last tick, keyed by `(kind, id)`; a key that vanishes between ticks (a job folding into its run, a row aging out of the 200-row window, or leaving the filter) is announced on a separate named `event: removed` frame carrying `[{kind, id}]`. Every frame carries a monotonic `id:` (per-loop counter) and is kept in a 100-frame ring buffer; a new subscriber sends `Last-Event-ID` (the browser's `EventSource` does this automatically on its own reconnect) — if it's still inside the buffer, only the missed frames replay, otherwise the subscriber gets a fresh snapshot capped at 50 rows (`ACTIVITY_STREAM_SNAPSHOT_SIZE`, matching `GET /api/activity`'s default, not the loop's internal 200-row poll window). Response headers: `Cache-Control: no-cache`, `X-Accel-Buffering: no`; first frame is `retry: 3000`. `frontend/src/api.ts::subscribeToActivity` now holds one `EventSource` per filter key in a module-level, ref-counted map (`_activityStreams`) instead of one per caller — `Home`/`Agents`/`Activity` mounting `useActivityFeed` with the same filters share the connection, and it closes 5s after the last subscriber leaves rather than immediately (a route change reuses it); listens for `removed` via `addEventListener`; falls back to polling `GET /api/activity` on `onerror`, which `useActivityFeed.ts` pauses while `document.hidden`. `_helpers.annotate_request` (called by both the GET route and the stream's per-tick annotation) batches its dossier/run lookups into three set-based reads (`db.get_dossiers_by_run_ids`/`get_runs_by_ids`/`get_dossiers_by_ids`, both backends) instead of up to three queries per row. |
| `GET /api/changes/stream` | `db.list_changes_since(org_id, seq)` once a second per org; `db.prune_changes` (rows older than 1 h, at most once a minute per process) | Spec phase-b/99, [ADR 0265](../../../decisions/0265-open-pages-learn-of-changes-through-one-org-change-stream-and-re-read-through-their-own-routes.md) + [ADR 0266](../../../decisions/0266-a-change-record-written-by-database-triggers-tells-the-web-app-what-changed.md). `async`, org from the signed-in identity only (never a query parameter); `401` without a session. One `_ChangeStreamLoop` per `org_id` (`_get_change_loop`, a registry inside `create_app`), started by the first subscriber, cancelled when the last leaves; every DB read in `asyncio.to_thread`. Source: the `change_log` table that database triggers fill (`map/04`, revision `0074`) — so a write by a job subprocess is seen too. Frame: `id: <seq>` / `event: change` / `data: {"kind": "request"｜"repo"｜"job", "key": "<id>"｜"", "version": <seq>}` — one frame per `(kind, key)` per tick, no row data; the page re-reads through its own route. First frame `retry: 3000`; `: keep-alive` every 10 s (App Service closes a connection idle for 230 s); headers `Cache-Control: no-cache`, `X-Accel-Buffering: no`. A 100-frame ring buffer serves `Last-Event-ID` replay; an id below the buffer (so below any pruned row) or above the loop's last `seq` gets one `event: reset` (data `{}`). Client: `frontend/src/api.ts::subscribeToChanges` (one ref-counted `EventSource` per tab, closed 5 s after the last subscriber) + `hooks/useLiveRead.ts`; the request page, the checklist and the Product page read on a matching frame and poll (`usePoll`) only while the stream is down (ADR 0264). |
| `GET /api/approvals` | `db.list_approvals(status, assigned_to, stale)` | inbox; `?assigned_to=me` (phase-b/14) filters to the caller's `identity.user_id` — only the literal `"me"` is honored, any other value ignored (permissive param, no 422). `?stale=true` (unit D3, spec phase-d/12) filters to the flagged resolved `section_ratification` rows — the persona's record that a section moved under a sign-off they gave. Each row carries a derived **`age_days`** (`api._age_days` from `created_at`, floored at 0 — no stored column; phase-b/27 unit S5) plus the `urgency_raised_by｜urgency_reason｜urgency_raised_at` and `stale｜stale_against_version｜section_snapshot_version` columns **Since spec phase-b/56 ([ADR 0184](../../../decisions/0184-a-request-can-be-found-followed-and-decided-sessions-live-inbox-decides-on-the-page-features-archive.md) §2):** each row carries `request` (`_helpers.approval_request_line` — `{dossier_id, heading, kind, requested_by, closed}` read fresh from the dossier through `_gate_dossier`; `null` when the gate is not request-bound). The Inbox card renders it and links to the request page, where the gate is decided; only `request: null` gates keep in-card controls. **Since 2026-09-28 (stream `frontend-ux`):** each row also carries **`your_turn: bool`** (`_helpers.approval_your_turn_ids`) — true only for a request-bound row that is its request's current `next_action` (`compute_request_action_state`, ADR 0222, computed once per request) **and** whose owner check (`_require_gate_owner`, the approve route's own) passes for the caller — the holder or the admin. `requestLinks.ts::itemState` (Inbox row badge, *Waiting on you* tile) and Home's *Needs you* count `your_turn` rows, plus direct assignments of gates tied to no request. `?assigned_to=me` is unchanged. |
| `GET /api/requests/in-progress` | `db.list_open_dossiers` + `_helpers.in_progress_requests` (`_gate_dossier`, `current_live_stage_key`) | cookie or PAT, `require_org_identity`, org-scoped (2026-10-04, [ADR 0211](../../../decisions/0211-the-inbox-and-home-show-one-row-per-request-every-decision-but-close-for-good-happens-inside-the-request.md) correction note). Open requests with **no pending card**, newest first: `{dossier_id, heading, kind, requested_by, closed, stage_key, stage_label}` — the stage is the request page's live stage. A request with a pending card is skipped (it has its row in `GET /api/approvals`); a closed request never appears. The Inbox's Pending and All tabs list them after the card rows; the badge and Home do not read it |
| `POST /api/approvals/{id}/urgency` | `db.set_approval_urgency` | phase-b/27 (unit S5, [ADR 0035](../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) amendment) — any org member **except the item's `assigned_to`**, CSRF. `{reason}`; **`400` empty/missing reason**, `403` the caller is the assignee, `404` not the caller's, `409` the decision is not `pending`. Deterministic, no LLM. Colour bands are a display concern — the SPA maps `age_days`, the API returns the number |
| `POST /api/approvals/{id}/approve` | `approve_approval` | 🍪 (ADR 0151 §4). **Owner check first ([ADR 0151](../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) §1/§2):** before any branch or write, a gate with no approver check of its own goes through `_require_gate_owner` — owner persona from `GATE_OWNER_PERSONA` (`feature_spec_build｜feature_build_pr｜code_correction_patch｜policy_guardrail｜policy_guardrail_pr｜pr_review` → `tech_lead`, `profile_ratification` → `product_manager`), a `planning_question`'s tagged persona, a `section_ratification`'s accountable persona; the dossier's claim when `_gate_dossier` finds one, else the `org_personas` slot, else an org admin; else `403`. `feature_spec_build` → `_approve_feature_spec_build_approval` **marks the plan ready**: signs the `feature_spec` packet and resolves `approved`; writes no task file and **queues nothing** ([ADR 0152](../../../decisions/0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md) §4, `tasks/02`). patch type → apply+test+PR; PR type → merge via `_github_pr_write` (GitHub REST + org App installation token). **`ui_review` (unit D17, [ADR 0109](../../../decisions/0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md) §4)** → `_approve_ui_review`: gated by `_require_ui_review_approver` (the dossier's `ux_designer` slot from `patch_data.dossier_id`, or an org-admin substitute), then **creates the `feature_build_pr` merge gate** on the same run + PR url and notifies — the one thing that opens it. `reject`/`kill` → `_reject_ui_review`: no merge gate, PR stays draft, the reason posted to the PR via `_post_pr_rejection_blocker` (the one ADR 0013 poster, extracted from `reject_approval`'s generic path); `recycle` → `422`. dossier closing go/no-go → also closes the bound session, writes the Stage-1 digest, and enqueues a `write-session-digest` job (phase-d/09 task 03, `_close_bound_session_for_dossier` — a side effect, never fails the approval). **Unit D10 ([ADR 0100](../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) §3):** an **optional** JSON body `{ratified_personas: [...], ratified_repos: [...]}` is honoured **only** on a `level_1_decision` gate — the signer's edited required-persona set and edited repo set (`ratified_repos` is filtered through `dispatch.repos`; hand-offs and `predicted` touches follow it, an empty set is legal, a dropped repo's live packet is `withdrawn` with its reason and its queued `level-2` job cancelled — [ADR 0177](../../../decisions/0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md) §1/§4, [ADR 0178](../../../decisions/0178-a-withdrawn-packet-records-why-and-no-longer-blocks-a-re-cut-hand-off.md)); omit either and the computed set stands. On that gate's approve, `_open_ratified_persona_gates` opens one gate per ratified persona (`feature_scope`/`test_coverage`/`ux_intent`/`security_review` — the last added by unit D17; the PM's `feature_spec` is no longer opened and level-1 approval sets dossier §03 `ratified` instead, ADR 0151 §1 / spec phase-d/30 VD5, [ADR 0109](../../../decisions/0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md) §1) and `_maybe_open_closing_gate` runs — this is the only place a dossier persona gate opens. **Step zero (ADR 0185 amendment 2026-09-21):** a `level_1_decision` approve is refused **`409`** ("still being prepared", before any write) until the `open-dossier` pass has landed (`dossiers.primary_run_id` set); the gates it opens pass `tenant_id=org_id` to `db.create_approval` (new optional arg, both backends) so the row never depends on the run existing. **Gap G4b ([ADR 0136](../../../decisions/0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md) §2/§3, spec [phase-d/29](../../specs/phase-d/29-product-scoped-risk-section/spec-plan.md) `tasks/03`, 2026-09-15):** the `test_coverage` gate — and only that one — is opened carrying **its own dossier's** Feature Build evidence in `patch_data.build_evidence` (`_test_coverage_build_evidence` → the new optional `extra_patch_data` argument on `db.create_approval`, [ADR 0073](../../../decisions/0073-release-evidence-attaches-to-a-ratification-gate-it-never-merges-into-the-sections-text.md)'s attach shape; payload in `map/04` §4). The PR number comes from the **existing** `github_pr.parse_pr_url` on the dossier's `pr_url` — the gate opens server-side, where there is no `pr_number` — and **no matched build run attaches nothing at all**, not an empty object. This replaced the `test_coverage` auto-persona verdict's read of the product §10 baseline row, which ADR 0136 §2 stopped deriving; that verdict now **fails closed** when no evidence is attached. **No migration, no new route.** **Unit D15 ([ADR 0104](../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md) §5, spec phase-d/23 `tasks/03`):** the body also takes an **optional** `{work_kind}` — honoured only on `level_1_decision`, the signer's corrected kind, written straight to `dossiers.work_kind` (`db.update_dossier_work_kind`) and recorded in `claims_json.__dossier_meta__.work_kind.history`; **never re-runs `compute_required_personas`** (ADR 0015). `level_1_decision`'s resolve gate — `_require_level_1_eligible_or_substitute` — grants the `product_manager` alone since ADR 0151 §1 (was any ONE of `architect｜product_manager｜tech_lead`), plus the org-admin substitute, and `_require_not_requester` refuses `dossiers.requested_by` even when that requester is an org admin. **Unit U33 ([ADR 0217](../../../decisions/0217-the-stage-path-is-suggested-at-intake-and-confirmed-at-triage-analysis-and-design-are-separate-planning-runs.md) §2, spec phase-b/76 VD5):** the body also takes an **optional** `{ratified_stages: [...]}`, honoured only on `level_1_decision` — any `REQUEST_STAGES` key is kept, other keys are ignored, Intake/Triage/Release readiness are always added ([ADR 0269](../../../decisions/0269-the-triage-approver-may-add-a-stage-the-ai-dropped-not-only-remove-one.md) §2, 2026-10-15; was "filtered through `stage_path.proposed`"), so a ratified path is never empty — and, unlike `ratified_repos`, **re-sorted to `REQUEST_STAGES`'s own key order** rather than the caller's; recorded on `patch_data.ratified_stages`/`.computed_stages` and merged into dossier meta as `stage_path.ratified`/`.ratified_at`/`.ratified_by`. **Omitting it leaves `stage_path.ratified` unset** and `.proposed` standing — unlike `required_personas.ratified`, which always records a set. **Unit D16 ([ADR 0108](../../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md) §3):** `ApproveRequest` also takes an **optional** `{answers: [...]}`, honoured only on a `planning_question` gate — **`422` if absent there** (`_approve_planning_question`); recorded on `patch_data.answers`, and when the run's last `planning_question` resolves, `_maybe_resume_planning` re-enqueues `agent-cli plan … --clarifying-answers <file>`. **`_require_nonempty_gate_artifact` (unit U25, ADR 0212 §3):** refuses **`409`** ("nothing to approve yet …") on `security_review`/`ux_intent`/`policy_guardrail`/`profile_ratification` when their payload key is empty. **Unit U32 (spec phase-b/75, ADR 0216 §3, 2026-09-27) widens this**: every other gate type `REQUEST_STAGES` attributes to a stage section (today: `feature_scope`, `test_coverage`) falls through to the same `_helpers.section_artifact_ready` check §11/§12's ratify route runs — `test_coverage` is now refused until a `test_plan` packet **and** a succeeded `build` run both exist for the dossier's PR. **Unit U35 (spec phase-b/78, ADR 0216 §2, 2026-09-27) extends this to `ui_review`**: Implementation's must-exist ("an actual PR") is wired — `section_artifact_ready("implementation", …)` returns `bool(dossier.get("pr_url"))` — so a `ui_review` approve is refused while the dossier carries no `pr_url`. **Fixed (ADR 0216 Correction/Ruling 2026-09-27):** `dossiers.pr_url` used to be written only at `create_dossier` (a PR-originated request's own PR); `cmd_build` now writes its own PR back onto the dossier (`db.update_dossier_pr_url`) the moment it exists, so a non-PR-originated request's `ui_review`/`test_coverage` approve resolves normally once the build has run. That write's tenant resolution also fixed a pre-existing bug where `cmd_build`'s run — and so every `ui_review`/`feature_build_pr` approval it creates — was tenant-stamped `"local"` for every org, not just local dev use **2026-10-03 ([ADR 0207](../../../decisions/0207-a-pr-built-in-claude-code-carries-a-qa-sign-off-github-check-that-passes-only-when-the-test-plan-is-signed.md) correction note):** approving a `test_coverage` gate also signs the dossier's current `test_plan` packet when it is not already signed/superseded/withdrawn (`signed_by` = the approver) and queues `qa-check` `success`, best-effort; reached from `/decision` approve and approve_with_conditions too. |
| `POST /api/approvals/{id}/reject` | `reject_approval` | 🍪 (ADR 0151 §4). Same owner check as `/approve`, before any write. `reason` form field **required**. **Since unit U5** ([ADR 0145](../../../decisions/0145-product-is-one-five-step-guided-flow-a-derived-section-is-changed-by-a-note-the-model-reads.md) §3, spec phase-b/43 `tasks/01`, built 2026-09-17): **rejecting a `section_ratification` also withdraws every active note on that section** — after the approver check and `db.resolve_approval`, reads `baseline_section_id` from `patch_data`, loads the section, and calls `db.withdraw_product_notes(..., arc42_section=section.arc42_section)`. A section with no active notes is a no-op; no job is enqueued. `profile_ratification` and every other type are unaffected. **The closing go/no-go ([ADR 0230](../../../decisions/0230-the-app-holds-no-merge-decision-release-readiness-reviews-every-pr-against-the-request-and-a-person-closes.md) 2026-10-03 correction note):** a `feature_scope` that `_is_closing_go_no_go` names is refused **`422`** before any write (`_refuse_closing_go_no_go_send_back`, plain words) — nothing re-opens it; the opening `feature_scope` is unaffected |
| `POST /api/approvals/{approval_id}/decision` | `_helpers.resolve_approval_decision` (dispatches to `approve_approval` / `reject_approval` / `db.set_approval_decision`) | 🍪 (ADR 0151 §4). **All six verbs, `hold` included, first pass `_require_gate_resolver`** (each gate's own check, else `_require_gate_owner`) before any other validation or write — a non-owner gets `403`, not `recycle`'s `400`. unit D12 ([ADR 0102](../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md) §1), org-scoped, CSRF (`require_org_csrf_header`). `DecisionRequest` body — `decision` one of the six verbs in `LEGAL_DECISIONS` (`approve`, `approve_with_conditions`, `reject`, `kill`, `hold`, `recycle`; `400` naming all six otherwise); `reason` required for `reject｜kill｜recycle`; `conditions`/`packet_id` for `approve_with_conditions`; `ratified_personas`, `ratified_repos` and `ratified_stages` (unit U33, ADR 0217 §2, spec phase-b/76) honoured only on a `level_1_decision` gate ([ADR 0177](../../../decisions/0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md)). `hold` records the verb and leaves `status='pending'`; `recycle` also regenerates the named packet from the reason (`feature_spec`/`test_plan`/`deployment_view` only). **Unit D16 ([ADR 0108](../../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md) §3/§9, spec phase-d/25):** the body also takes an **optional** `{answers: [...]}` (one string per question on a `planning_question` gate's `patch_data`, same order) — honoured for `approve`/`approve_with_conditions` on that gate type only; **`approve` on a `planning_question` with no `answers` is a `422`**, and **`recycle` on a `planning_question` is a `422`** (checked before packet resolution). **Unit U16 widening** ([ADR 0197](../../../decisions/0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md)–[0199](../../../decisions/0199-a-gate-question-is-purposeful-and-framed-in-the-features-own-record-never-asked-for-its-own-sake.md)): a question may also carry `kind`, validated at open time (not here) against `agent_monitoring.personas.GATE_QUESTION_ROUTING[stage]`; `stage` (`"plan"`|`"level-2"`) rides the same `patch_data` untouched by this route. `reject` on that type re-runs planning with the reason as the answer of record; `kill` abandons the run. **Unit D17: `recycle` on a `ui_review` is also a `422`** (no independently re-invokable producer for the held diff — same precedent). `404｜403｜400｜422｜502` per the failure. The single-verb `/approve` and `/reject` routes above are unchanged and stay for existing callers. **Unit U20 (ADR 0207 §1/§5):** `reject｜kill｜recycle` on a dossier's `test_coverage` gate also enqueues one `qa-check` job (`_helpers.enqueue_qa_check_job(..., outcome="action_required", reason=...)`) that closes the "VyomGrid · QA sign-off" check `action_required`, the reason in its summary — best-effort, wrapped in `try/except`, never fails the decision; no GitHub call in this route itself (ADR 0059). **The closing go/no-go ([ADR 0230](../../../decisions/0230-the-app-holds-no-merge-decision-release-readiness-reviews-every-pr-against-the-request-and-a-person-closes.md) 2026-10-03 correction note):** `reject`/`recycle` → **`422`** before any write; `kill` → `db.close_dossier` after the `killed` experience entry (no `close-update`, no benchmark — like the admin hand-close; spec phase-b/78 VD3, ADR 0235 §1). After any verb, a dossier now `closed` gets `_close_bound_session_for_dossier`, as on `/approve` (a side effect, never fails the decision) |
| `GET /api/approvals/{id}/recommendations` | `db.list_recommendations` | phase-b/26 (unit S4) — any member; `404` if the approval is not the caller's org's. Oldest-first `Recommendation[]` |
| `POST /api/approvals/{id}/recommendations` | `db.create_recommendation` | phase-b/26 (unit S4, [ADR 0037](../../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md) / [ADR 0062](../../../decisions/0062-recommendations-are-their-own-record-type-never-an-approval-row.md)) — **any org member** (membership the only check), CSRF. `{body}`; `422` empty, `404` not the caller's, **`409` the decision is not `pending`**. A recommendation is input, never a signature — its own `recommendations` table, and no gate-resolution path reads it, so attaching one can never move a decision off `pending` |
| `POST /api/dossiers/{dossier_id}/recommendations/{recommendation_id}/promote` | `db.create_dossier_learning` | phase-b/60 (unit U12, [ADR 0189](../../../decisions/0189-the-dossier-learns-one-append-only-dossier-learnings-ledger-feeds-the-later-cards-planning-reruns-and-the-build.md) §2) — cookie-only (a PAT is refused `403`, ADR 0151 §4), CSRF; owning persona of the gate the recommendation is attached to, or org admin (`_require_persona_or_admin`). Copies the body verbatim into the request's learning ledger, author = the promoter; the `recommendations` row is never touched. `404` unknown, `403` not owner, `409` only when the dossier is closed. A second promotion writes a second entry |
| `POST /api/founder-invites` | `db.create_founder_link` | unit P8, [ADR 0091](../../../decisions/0091-org-founding-is-founder-link-only-new-signins-wait.md) §1, spec phase-b/36 `tasks/02` — the only way to found an org. Gated by `identity.email` (lowercased) against the static `AGENT_MONITORING_FOUNDER_EMAILS` allowlist (`auth_config.founder_emails`) — **not** a role, not the ADR 0017 platform-admin boundary. `403` if the caller is not on the allowlist. `{email}` (target, lowercased at write); mints a single-use, 7-day-TTL, email-bound token, emails `/auth/founder/{token}` via `email_client_from_env` (never fails the mint on a channel outage), and returns `{url, email, expires_at}` regardless of send success (VD5). No mint UI shipped — API-only for now |
| `GET /auth/founder/{token}` | (no DB read — the token is validated at consume, not here) | redirects into the normal OIDC flow, stashing `token` in the same transient, signed-cookie `SessionMiddleware` session `authorize_redirect` already uses for its own state/nonce, under its own key. A bad/expired/unknown token here still degrades to an ordinary sign-in — it is only ever checked in `_auth_callback_impl` |
| `GET /auth/callback` (founder-link consume, unit P8) | `db.get_founder_link` + `db.consume_founder_link` + `db.create_org` + `db.add_org_member` | folded into the existing callback (ADR 0091 §2), attempted only when `_resolve_user` resolved `org_id=None` and the transient session carries a `founder_token`. Missing/consumed/expired token → falls through to the ordinary zero-org sign-in path (Task 01), silently. Verified-email mismatch → also falls through, does **not** consume the token, and redirects to `/app?founder_error=email_mismatch` (surfaced by the SPA). A match atomically consumes the token (`WHERE consumed_at IS NULL` — a second consume is a no-op), creates one org named from the signer's email local-part (a default, not a naming prompt — VD4 allows either shape; the new admin renames via the existing `PATCH /api/orgs/{org_id}` control), and adds the signer as `admin` |
| `POST /api/orgs/{org_id}/invites` | `db.add_org_member` | **admin-only** (phase-b/10 S1) — `_require_org_admin`; `403` for a non-admin member. Email lookup is case-insensitive (VD11); on success sends a "you've been added" notification via `email_client_from_env`, never failing the request on a channel outage (unit P8 `tasks/03`, VD8) |
| `PATCH /api/orgs/{org_id}` | `db.update_org_name` | **admin-only** (phase-b/10 S1); org rename |
| `PUT /api/orgs/{org_id}/members/{user_id}` | `db.get_org_role` + `db.count_org_admins` + `db.set_org_role` | **admin-only** (phase-b/10 S1, VD6); wired into a Members role control in Settings (unit P8 `tasks/03`, VD9). Body `{role: "admin"｜"member"}`. `422` bad role · `404` target not a member · `409` would leave the org with zero admins (surfaced in the UI, not pre-blocked client-side) · `200 {user_id, role}` |
| `POST /api/orgs/{org_id}/repos` · `DELETE /api/orgs/{org_id}/repos/{repo_id}` | `db.create_repo_connection` / `db.delete_repo_connection` | **admin-only** (phase-b/10 S1). `POST` validates `remote_url` at write time via `api.py::_validate_remote_url` (unit X3 / [ADR 0070](../../../decisions/0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md) §5) → `422` (nothing stored) for any transport other than `https://`/`ssh://`/`git@host:owner/repo`, a leading `-`, embedded `user:pass@` in an `https://` authority, or whitespace/newline/NUL. `POST` body also takes `scan_root` (G6 Layer 2, `None` keeps the column's `'src'` default, not validated); the row's `scan_root` is returned by `GET`/`POST`. **`execution_mode` is dropped** (unit R19, spec phase-d/30 `tasks/04`, 2026-09-17): `RepoConnectionCreateRequest` no longer has the field, so a stale client still sending it is silently ignored (pydantic extra), never a `422`. `DELETE` resolves the org's product id (`_resolve_org_product_id`) and passes it to `delete_repo_connection(..., product_id=…)`, which cascades — doc-mirror files (ADR 0075 Decision 4, unchanged) plus, since unit U3 ([ADR 0139](../../../decisions/0139-settings-repos-is-declare-connect-and-read-the-admin-states-how-many-repos-make-the-product.md) VD3, spec phase-b/41 `tasks/01`, 2026-09-16), that connection's `block_realizations` rows and its items in the `parts` profile answer — scoped to the removed connection alone, another repo's rows/items untouched. A repo is never edited, only removed and re-added, warned in the SPA both under the connect form and in the remove confirm |
| `POST /api/orgs/{org_id}/repos/{repo_id}/github-install` | `auth.create_github_install_state` | unit X1 ([ADR 0127](../../../decisions/0127-repo-access-runs-through-one-vyomgrid-owned-github-app-an-accepted-exception-to-the-credential-free-posture.md) §4, spec phase-b/38 `tasks/03`, 2026-09-14). **admin-only + CSRF.** Starts or resumes the one-click install: returns `{install_url, expires_in_seconds}` — `https://github.com/apps/$GITHUB_APP_SLUG/installations/new?state=…`, the state an HS256 token over `session_secret` with `purpose=github-app-install`, `{org_id, connection_id}`, 15-minute `exp`. Writes nothing. `404` unknown connection · `422` provider not `github` · `409` connection is `local` · `503` `GITHUB_APP_SLUG` unset |
| `GET /auth/github/install/callback` | `auth.decode_github_install_state` + `github_app.exchange_user_authorization_code` + `github_app.user_can_access_installation` + `db.set_repo_connection_github_installation_id` | unit X1, [ADR 0127](../../../decisions/0127-repo-access-runs-through-one-vyomgrid-owned-github-app-an-accepted-exception-to-the-credential-free-posture.md) §4 + [ADR 0128](../../../decisions/0128-the-install-callback-proves-the-installation-belongs-to-the-caller-through-github-user-authorization.md). The App's **Callback URL** (OAuth-during-install on). Requires an existing session (cookie; `401` otherwise) — **issues no session, sets no cookie** (ADR 0032). Query `state`, `installation_id`, `setup_action`, `code`. Checks in order, each refusal `{"detail": {"reason", "message"}}` ending *"Nothing was saved."*: `state_missing` 400 · `state_expired` 400 · `state_invalid` 400 · `state_wrong_purpose` 400 · `not_org_admin` 403 (caller not admin of the state's org) · `setup_action_not_install` 400 (only `install`/`update`) · `installation_id_not_integer` 400 · `connection_not_found` 404 · `authorization_code_missing` 400 · `github_app_not_configured` 503 · `github_check_failed` 502 · `installation_not_yours` 403 (id absent from the caller's `GET /user/installations`; user token used once, never stored). Success → writes the id to that connection and `303` to `/app/orgs/{org_id}/settings?github_install=connected&repo={id}` |
| `GET /api/orgs/{org_id}/runtime-config` | `db.get_org_runtime_config` | any member — display is open (ADR 0037). The org's runtime routing config for the **SPA settings view**, or defaults + `configured:false` when unset. Unit P7 / [ADR 0065](../../../decisions/0065-the-hosted-org-is-the-tenant-runtime-routing-config-is-served-from-the-hosted-db.md). The execution runtime reads `GET /api/runtime/tenant-config` (below), not this path. Since unit U3 ([ADR 0139](../../../decisions/0139-settings-repos-is-declare-connect-and-read-the-admin-states-how-many-repos-make-the-product.md) VD1/VD2, spec phase-b/41 `tasks/01`, 2026-09-16) the body also carries `expected_repo_count` (nullable) and a server-computed `repos: {declared, connected, read, all_read}` (`repos_readiness`, `agent_monitoring/api/_helpers.py`) — this is the one payload both Settings → Connected repos and the Product page fetch, so the two screens can never disagree on the count |
| `PUT /api/orgs/{org_id}/expected-repo-count` | `db.set_org_expected_repo_count` | unit U3 ([ADR 0139](../../../decisions/0139-settings-repos-is-declare-connect-and-read-the-admin-states-how-many-repos-make-the-product.md) VD1, spec phase-b/41 `tasks/01`, 2026-09-16). **admin-only**, CSRF. `{expected_repo_count: int}`, `422` if `< 1`. Its own route rather than a field on `PUT .../runtime-config`: that route is a full replace submitted by the (separate) cloud runtime-config form, which does not carry this field and would null it out on every unrelated save. `200` = the same body `GET .../runtime-config` returns |
| `GET /api/runtime/tenant-config` | `_build_tenant_config_dict` (`db.get_org_runtime_config` + `db.list_repo_connections`) | the hosted source behind `TenantRegistry` (unit P7 task 02, ADR 0065 §3). Scoped-PAT (or same-org cookie) via `get_identity`; the runtime never touches the hosted DB (ADR 0060). No selector ⇒ the caller's own org; `?tenant_id=`｜`?repo=`(full-name)｜`?installation_id=` resolves another key to an org via `db.find_org_id_by_*`, which must still be the caller's own org — else `403` (a `tenant_id`/`installation_id`/`repo` belonging to another org) or `404` (no match). `422` for >1 selector. Returns a `TenantConfig`-shaped body carrying secret-store binding **references** only, never a resolved secret; no artifact URIs (per-run cache, ADR 0015). Distinct path from the SPA's `/api/orgs/{id}/runtime-config` (which task 01 built with a different body shape + member gate) |
| `PUT /api/orgs/{org_id}/runtime-config` | `db.upsert_org_runtime_config` | **admin-only** (`_require_org_admin`, ADR 0045), CSRF. `{cloud_provider?, key_vault_uri?｜secrets_manager_arn?｜secret_manager_project?, github_installation_id?, ado_organization?, ado_project?}` (`deployment_model` dropped, unit R19, 2026-09-17 — a stale client still sending it is silently ignored, pydantic extra, never validated). `422` bad `cloud_provider`, binding not matching `cloud_provider`, binding without a provider, or a token-looking binding value (a binding is an ADR 0015 *reference*, never a credential). `200` = the config row. Unit P7 / ADR 0065 |
| `GET /api/runtime/context` | `agent_monitoring.runtime_context.build_runtime_context` | the mid-task context bundle (unit R19, [ADR 0152](../../../decisions/0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md) §1, spec phase-d/30 `tasks/06`). `?repo_connection_id=<id>[&dossier_id=<id>]`, PAT or cookie via `require_org_identity`. Returns exactly `repo` (id/remote_url/repo profile+version), `product` (baseline sections present, plus `absent` — the arc42 numbers with no row yet, out of the full 12-key `SECTION_ACCOUNTABLE_PERSONA` roster), `blocks` (this connection's realized blocks with the seams they provide/consume and each seam's consumers), an optional `dossier` (its section statuses + baseline text, its required-packets state, and this connection's `repo_handoff` verbatim), and `context_version` — VD12's `sha256:` hash over every included item's `[kind, key, version]`, sorted before hashing so an unchanged bundle hashes identically across calls. `404` for a `repo_connection_id`/`dossier_id` in another org. **Never** `work_kind` (ADR 0107 §4), the docs mirror, compiled skills, or the digest. **Unit U15 (2026-09-23, spec phase-b/65 `tasks/03`, [ADR 0196](../../../decisions/0196-the-feature-brief-is-rendered-versioned-and-pinned-never-signed-never-blocking.md) §3):** the `dossier` half also carries `feature_brief` (verbatim `db.get_dossier_feature_brief`, `null` when intake has not drafted one) and `feature_brief_log` (`_helpers._compose_feature_brief_log`), and `context_version` gains a `["feature_brief", dossier_id, version]` item only when a brief exists — a call with no `dossier_id` is byte-identical to before. `agent_core.hosted_client.get_runtime_context` is the client; `agent-cli context`/`plan-context --repo-connection-id [--dossier-id]` call it when `AGENT_PLATFORM_PAT` is set and materialize `repo.repo_profile` to `.sdlc-agent/AGENTS.md` (added to `.git/info/exclude`, never committed) **Unit U44 (spec phase-b/87 `tasks/01`, [ADR 0238](../../../decisions/0238-every-planning-run-reads-the-runtime-context-bundle-which-gains-repo-docs-session-digests-answers-and-learnings.md) §2):** the bundle gains top-level `repo_docs` and, in the `dossier` half, `intake_answers`, `dossier_learnings`, `session_digests` — read by `agent_core/cli/run_inputs.py` (`run_inputs`); still never the docs mirror, compiled skills, the section digest or `work_kind`. **Unit U53 (spec phase-b/96 `tasks/01`, [ADR 0261](../../../decisions/0261-a-planning-run-reads-the-repo-docs-pages-that-fit-the-request-whole-chosen-from-a-table-of-contents.md) §2, VD15):** the bundle gains top-level `repo_docs_toc` — one entry per org connection with repo-docs pages, own repo first then by repo name: `{repo_connection_id, repo, realizations: [{block_key, path}], pages: [{page_key, kind, title, folder_path, summary, version, content_hash, links_to: ["<repo>:<page_key>"], body_md}]}`; `body_md` only for the other repos; `links_to` only to pages that exist. Not part of `context_version`; `plan-context` output unchanged |
| `POST /api/runtime/plan-submissions` | `agent_monitoring.plan_submissions.submit_plan` | the one submit route a plan drafted anywhere lands through (unit R19, [ADR 0152](../../../decisions/0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md) §3, spec phase-d/30 `tasks/07`, VD13). PAT or cookie via `require_org_csrf_header` — drafting is checked by the `feature_spec` packet's owner persona (`_require_packet_owner`, ADR 0151 §3: the dossier's Tech Lead claim, else the org `tech_lead` slot, else the admin), not by auth source. Body: `submission_key` (idempotency — a repeat returns the same ids, `200` not `201`), optional `dossier_id`/`run_id`/`handoff_packet_id`/`repo_connection_id`/`context_version`/`supersedes_packet_id`/`task_file`, and either `feature_spec` (mints a `draft` packet + `feature_spec_build` approval assigned to the Tech Lead) or `questions` (opens `planning_question` gates instead, no packet). **Unit U34 ([ADR 0217](../../../decisions/0217-the-stage-path-is-suggested-at-intake-and-confirmed-at-triage-analysis-and-design-are-separate-planning-runs.md) §3, spec phase-b/77):** an optional `analysis_only: bool` field, set only by a client-dispatched `agent-cli plan --phase analysis` run — `submit_plan` still writes the `feature_spec` packet but opens no `feature_spec_build` approval, returning `{packet_id, approval_id: None, idempotent: False, questions: None}`. `?check_only=true` runs only the drafting check and writes nothing — `204` or `403` (VD15). `403` a non-owner; `404` a `dossier_id` in another org. **The subject is `dossier_id` if given, else `run_id`** — `run_id` was added 2026-09-18 as a bug fix: without it the ticket-ingress / headless / CI shapes submitted with no subject at all and `packets.subject_id` (NOT NULL) rejected the insert. It names the packet's subject ONLY; the `feature_spec_build` approval's `run_id` still comes from `submit_plan`'s parameter, because `approvals.run_id` is a foreign key into `runs` and a developer's local run need not exist hosted. The hosted planning path (`_run_feature_planning`) calls the same `submit_plan` function DB-direct with `identity=None` (an automatic trigger, no persona check) — never a second copy **Unit U46 (spec phase-b/89 VD1):** the body `agent-cli submit-plan` sends now carries `feature_spec.acceptance_criteria` parsed from the spec file's `## Acceptance Criteria` list (`[]` when the spec has no such heading); a risk row may carry an optional `criterion` ([ADR 0240](../../../decisions/0240-a-named-risk-is-checked-by-an-acceptance-criterion-written-in-the-same-analysis-reply.md)). |
| `GET /api/runtime/ready-work` | `agent_monitoring.plan_submissions.ready_work` | the work ready for the calling person (unit R19, ADR 0152 §5, VD14). PAT or cookie via `require_org_identity` — a read, not a decision. Four lists scoped to the caller's dossier assignments or org-scoped slots (an admin sees the whole org): `ready` (signed `feature_spec_build`-gated packets with no `runs` row carrying `action='feature-build' status='succeeded' packet_id=<this packet>` yet — computed from `runs`, never approval status alone, Review Note 10), `sent_back` (`feature_spec_build` rejected and not yet superseded, with the reason), `fix_ready` (approved `code_correction_patch` with `patch_data.ready_for_developer`, ADR 0153 §4), `waiting_on_tech_lead` (a drafted plan: `feature_spec_build` pending, packet unsigned — ADR 0245; a closed request's plans appear in no list), `waiting_on_questions` (the caller's own pending `planning_question` gates). `agent_core.hosted_client.get_ready_work` is the client; `agent-cli ready-work` prints it as JSON Also `answered_questions` (unit U19, VD9): one `{approval_id, dossier_id, stage, question, answer}` per question the caller asked (`patch_data.asked_by`), answered in the last 14 days; not admin-widened. Also `asked_pending` (spec phase-b/93 VD2, ADR 0252 §5): one `{approval_id, dossier_id, question, persona, assigned_to}` per still-open `planning_question` the caller asked (`patch_data.asked_by`; `question` = the gate's question texts, newline-joined; `assigned_to` = display name or `null`); no age limit; not admin-widened. The skill reads it once per run — nothing polls. `waiting_on_questions` filters on `assigned_to` (the gates the caller holds), not on who asked. |
| `POST /api/runtime/questions` | `agent_monitoring.api._app.api_ask_questions` → `plan_submissions._open_planning_question_gates` | a Claude Code session asks product/business questions mid-build (unit U19, [ADR 0204](../../../decisions/0204-questions-are-asked-when-the-work-needs-them-from-any-stage-to-any-stakeholder-and-only-a-blocking-question-pauses-its-work.md) §3, VD7). Body `{dossier_id, stage (default build), questions:[{question, persona, kind, target_stage?, options?: [{text, recommended, flow?, users?, trade_off?}]}]}` (every key kept into `patch_data` as sent — the option diagram keys since spec phase-b/98, no route change) (`text` accepted for `question`, normalised before storage, 2026-10-01); PAT or cookie, asks never answers; 404 foreign dossier, 422 unknown stage, routing mismatch, empty question or missing persona/kind. A question with no `target_stage` gets `personas.default_target_stage(stage)`; one ahead of the live stage is queued through `queue_pending_stage_questions`, not opened ([ADR 0218](../../../decisions/0218-a-question-for-an-earlier-stage-locks-the-live-stage-a-question-for-a-later-stage-does-not-exist-until-it-and-every-question-blocks.md) §2/§3). Returns `{opened:[approval_id…], queued:<count>}`. Client `hosted_client.post_questions`, CLI `agent-cli ask`. |
| `GET /api/tenants` | `agent_core.tenant_registry.TenantRegistry.list_tenants` | unit P7 task 04 (ADR 0065, spec § API Contract) — the credential-free tenant list. `get_identity` (follows the `/api/runs` shape); resolves through `TenantRegistry`, so it serves `config/tenants.json` on the local-dev / self-hosted path and is `[]` on the hosted path (the SPA org switcher — `org_id ≡ tenant_id`, VD1 — is the shipped tenant switcher there). Each row is `{tenant_id, repos[], cloud_provider}` and **nothing else** (`deployment_model` dropped, unit R19, 2026-09-17) — never a secret-store binding (`key_vault_uri` / `secrets_manager_arn` / `secret_manager_project`) or credential; `tenant_id` is not an authorization decision (ADR 0065 §6). A `TenantRegistryError` (unreadable/contradictory file) degrades to `[]`, not a `500` |
| `POST /api/orgs/{org_id}/repos/{repo_id}/onboard` | `agent_monitoring.api.enqueue_reindex_job(conn, org_id, repo, initiated_by)` — module-level, shared with `/reindex` and `cmd_reindex_push` | phase-d/06 task 01, hosted-only since unit R19 (spec phase-d/30 `tasks/04`, 2026-09-17) — enqueues `agent-cli onboard-repo`, first-run onboarding, or returns the job already **`queued`** for that connection (not a `running` one), so repeated pushes/clicks before a run starts collapse into one run (2026-09-15). The created or reused job is written into the checklist as `onboarding_state = {"status": "queued", "job_id", "steps"}` (phase-b/40 VD2, 2026-09-15). Optional body `{"scan_root": "..."}` (G6 Layer 2) persists a correction before the job is built — `enqueue_reindex_job`'s job argv carries the stored `scan_root` (replacing the old hardcoded `"src"`) plus `--reindex` once `onboarding_state` shows a prior attempt. **admin-only** (phase-b/10 S1) |
| `POST /api/orgs/{org_id}/repos/{repo_id}/reindex` | `enqueue_reindex_job(..., trigger="reread")` (same gate as `/onboard`) | phase-d/06 task 02 Step 8 — the manual half of D6's "re-index on webhook push, plus manual"; the push half is `GitHubWebhookHandler._handle_push`. Same `local`/`hosted` branching and optional `scan_root` body as `/onboard`. Since unit U3 `tasks/04` (2026-09-16, R22) passes `trigger="reread"` — read-only, never the interview or the derivation. **admin-only** (phase-b/10 S1) |
| `GET /api/orgs/{org_id}/repos/{repo_id}/onboarding` | reads `repo_connections.onboarding_state`/`last_push_seen_at`/`last_reindexed_at` | checklist state — per-step status/counts/errors, not all-or-nothing; plus a computed `stale` boolean (Step 9); `status` is `not_started`\|`queued`\|`running`\|`succeeded`\|`failed` (`queued` since phase-b/40 VD2 — the checklist polls while `queued` or `running`; a `failed` state with no steps carries the job's redacted `error`); step `error` strings are redacted by `agent_core.git_redaction.redact_git_output` (unit X3 / ADR 0070 §3); a `credential_in_url` boolean flags a legacy `remote_url` still carrying an embedded PAT (the stored value is not rewritten — admin must rotate). Also returns `scan_root` (G6 Layer 2, the stored value, default `"src"`), and `prerequisites` — a list of `{key, label, status (ok\|missing\|warn\|unknown), detail, action}` for repo-reachable, runtime-config, secret-store binding and AI-model credentials, in plain language (unit D6, spec phase-d/13 `tasks/03` Step 3). `execution_mode`/`awaiting_runtime`/`local_onboard_command` and the "where onboarding runs" prerequisite are dropped (unit R19, spec phase-d/30 `tasks/04`, 2026-09-17 — every connection is hosted, so there is nothing to ask or report on that axis). AI-model credentials are a runtime-side fact the hosted app cannot check pre-onboard, so that row reads `unknown` until an onboard's `interview` step reports its state |
| `POST /api/orgs/{org_id}/repos/{repo_id}/onboarding-state` | `db.update_repo_connection_onboarding_state` (+ `db.record_repo_connection_reindexed` on a `succeeded` report) | **PAT-authenticated** (`get_identity`, the `POST /api/runs` shape — not cookie/admin), body `{"onboarding_state": {...}}`. Reports a connection's per-step onboarding progress; `identity.org_id` must equal the path `org_id` (else `404`). When `steps.repo_reachable.default_branch` is a non-empty string, also calls `db.set_repo_connection_default_branch_if_empty` (phase-b/40 VD3 — fills an empty branch, never overwrites). Unit R19 (spec phase-d/30 `tasks/04`, 2026-09-17) dropped the `awaiting_runtime`-clearing behavior and the client-side `agent_core.hosted_client.post_onboarding_state`/spool that used to call this route from a local runtime — the route itself survives as a plain progress report, no longer called by anything in this repo |
| `POST /api/orgs/{org_id}/repos/{repo_id}/repo-profile` | `db.set_repo_connection_repo_profile` | `{action: "template"\|"skip"}` — unit D9 (renamed from `/product-rules`, ADR 0096 §1), never blocks onboarding. The customer's free edit is `GET`/`PUT` on the same path (`tasks/04`, below) |
| `GET /api/orgs/{org_id}/repos/{repo_id}/repo-profile` | `db.get_repo_connection_repo_profile` | unit D9, ADR 0096 §4, `tasks/04`. `{body, version}` — `version` is a content hash (`agent_monitoring.baseline_sections.section_content_hash`, ADR 0047 §2's rule reused), `null` until the first `PUT`. No `updated_at` (no column for it; the task's Migration is `none`, and ADR 0096 §4 wants no staleness/timestamp state beyond the hash anyway) |
| `PUT /api/orgs/{org_id}/repos/{repo_id}/repo-profile` | `db.set_repo_connection_repo_profile` (with a version) | unit D9, ADR 0096 §5, `tasks/04`. `{body, version}` — **org membership only, not admin** (ADR 0045 gates configuration; a wrong command here is meant to be a thirty-second self-fix, per §5). `version` must equal what's currently stored (strict equality, `None` included) or `409` with `{error, body, version}` — refuse and hand back, never merge. Identical text re-submitted is a no-op (same content hash, no bump). **Creates no `approvals` row, calls no `notify_*`, ever** (VD9) |
| `GET /api/orgs/{org_id}/repos/{repo_id}/repo-docs` | `db.list_repo_docs_pages`, `db.get_repo_connection_repo_profile` | unit U41, ADR 0232 §4, VD13. Page list (no bodies) with `status`/`version`/`commit_sha`, the Profile entry, the `repo_docs` onboarding step, `remote_url` (redacted) + `provider`, and `read` (false until the connection was read once). Org membership only; `404` for a connection outside the org. **No write route**. Caller: Product → Repo docs tab (`?tab=repo-docs`, `RepoDocsTab`), once per repo per visit (ADR 0270) |
| `GET /api/orgs/{org_id}/repos/{repo_id}/repo-docs/pages/{page_key:path}` | `db.get_repo_docs_page` | unit U41, VD13. One page's `body_md` and its `links`; `404` for another org's connection or an unknown page. Caller: the Repo docs tab — the selected page, plus every `folder` page of the picked repo once per visit for the tree's file rows (ADR 0270) |
| `POST /api/orgs/{org_id}/dossiers` (**spec phase-b/49, [ADR 0176](../../../decisions/0176-the-request-form-picks-no-repo-the-dossier-opens-product-scoped-and-pr-evidence-attaches-to-the-prs-own-connection.md): the old repo-scoped intake route was deleted 2026-09-20, no alias; a `pr_url` is matched to its own connection by `owner/repo` — `404` naming an unmatched one — and passed as `--pr-connection-id`; session `repo` label = product name**) | `_resolve_org_product_id` + `db.create_dossier` + `db.open_session(dossier_id=…)` + `db.create_job(action="open-dossier", ...)` | phase-d/06 task 02 — enqueues `agent-cli open-dossier`. phase-d/09 task 03: also opens the session bound 1:1 to this dossier (D7/ADR 0049). **Unit D8 (ADR 0094 §2):** the dossier row is keyed to the org's `product_id` (resolved server-side); no repo is in the path or the form. **Unit D15 ([ADR 0104](../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md) §1/§2, VD4/VD11, spec phase-d/23 `tasks/02`) — this is now the work-request intake.** `{request_text, work_kind}` **required**, `{pr_url}` **optional** (a bug report, incident write-up or compliance change is not a pull request). `work_kind` validated against `_helpers.WORK_KINDS` in the route — `422` naming the nine legal values on an unknown kind; `other` is a first-class value, never a 422. `requested_by` is the acting `Identity`, never taken from the body. **Spec phase-b/54 ([ADR 0182](../../../decisions/0182-submitting-a-work-request-opens-the-level-1-gate-at-the-intake-route-not-the-job.md) §1): also opens the pending `level_1_decision` approval in the same request** through `_helpers.open_level_1_for_dossier` (the description is the stored `request_text`; `required_personas.proposed` is empty until the job refreshes it), and the `201` body carries `level_1_approval_id`. Membership, not admin (`_require_org_membership`, unchanged) — any persona may raise a request. `201` = the new dossier. A request with no `pr_url` reaches the existing `waiting_for_pr` partial state on sections 11/10 through `cmd_open_dossier`'s unmodified no-PR branch — not rewritten by this unit **phase-b/55:** stores `dossiers.title` (migration `0062_dossier_title`, nullable) = the deterministic fallback `<Kind>: <first ~8 words>` (`agent_monitoring/request_heading.py`) in the same request — no model call ([ADR 0183](../../../decisions/0183-every-request-carries-a-short-system-written-heading-with-a-kind-prefix.md)). |
| `GET /api/dossiers/{dossier_id}` | `db.get_dossier` + `db.list_approvals` (filtered to the dossier's `primary_run_id`) + `db.list_persona_delegations` + `db.list_recommendations` per gate + `db.find_level_1_decisions` + `db.list_packets` | sections, claims, the dossier's own gate approvals, `auto_delegations` (`{persona: {enabled_by, enabled_at, model_ref}}` — phase-b/17, member-open like `claims`), and `recommendations` (`{approval_id: Recommendation[]}` — phase-b/26, member-open). The row carries `product_id`, not `repo_connection_id` (unit D8). **Unit D8 `tasks/07`:** also `level_1` (the newest `level_1_decision` gate, or `null`) and `handoffs` (unit D10, ADR 0099 §3 — this dossier's `type='repo_handoff'` packets, reshaped into D8's byte-identical hand-off view by `_helpers._handoff_view`), so the SPA renders the level-1 panel with no extra fetch. **Unit D10 `tasks/04`:** also `yellow` (`{yellow: bool, reasons: [{packet_type, persona, condition}]}` — `yellow.compute_yellow`, recomputed on every read, ADR 0099 §4 / ADR 0039, gates nothing). **Unit D10 `tasks/06` ([ADR 0100](../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) §3):** also `required_personas` (`{proposed: [{persona, reason, confidence_note}], over_inclusive, over_inclusive_note, ratified: [...]｜null, history}`) — `ratified` is `null` until the level-1 gate approves. `claims` has the reserved `__dossier_meta__` key stripped by `_helpers.dossier_persona_claims` so the SPA sees only `{persona: user_id}`. **Unit D12 `tasks/04` ([ADR 0102](../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md) §4/§5):** also `feature_score`/`risk_score` — `agent_monitoring.feature_score.as_response(db.get_latest_feature_score(...))`, always these two distinct top-level keys, `null`/`null` before the dossier's first score exists. **Spec phase-b/63 (unit U14, [ADR 0192](../../../decisions/0192-the-rice-value-estimate-is-gonogo-advice-it-renders-only-at-the-closing-gonogo-never-at-intake.md)):** `Dossier.tsx`'s `showFeatureScore` const renders the block only at the closing `feature_scope` gate (§01 status not `pending_review`) or on a closed dossier — never at the intake gate; the pre-ratification §01 card instead renders `section_artifacts["01"]`'s baseline text (now populated — map/03's `GET /api/dossiers/{id}` shape) plus a fixed framing line, never a number. **Spec phase-b/51 ([ADR 0179](../../../decisions/0179-the-closing-gate-waits-for-every-live-hand-offs-merge-gate-decision.md) §4):** also `merge_gate_ledger` — `_helpers.dossier_merge_gate_ledger` (the same LLM-free helper `_maybe_open_closing_gate` reads): `{handoffs: [{repo: {connection_id, name, remote_url}, built, merge_gate_state: no_build_yet｜build_failed｜ui_review_pending｜feature_build_pr_pending｜decision_recorded, decision?, resolved_by?, resolved_at?, reason? (reject/kill)}], totals: {repos, merge_gate_decisions_recorded}}`, computed per render from `runs` + `approvals` + `packets`, never stored **phase-b/57 ([ADR 0185](../../../decisions/0185-gates-open-in-sequence-one-live-step-per-request-the-order-is-llm-finalized-at-open-dossier-and-no-admin-override-exists.md) §8):** adds `request_sequence` (`_helpers.request_sequence` — `{sequenced, steps: [{key, persona, kind, state: resolved｜live｜upcoming｜skipped, user_ids, waiting_for}], live}`; `sequenced: false` = a request that predates the order, rendered as before) — the one source the page's step strip, "Your turn" and the §11/§12 sign controls read **phase-b/55:** adds `heading` (stored `title`, else the derived fallback — never blank; legacy null-title rows read through it) and `heading_error` ([ADR 0183](../../../decisions/0183-every-request-carries-a-short-system-written-heading-with-a-kind-prefix.md)). **phase-b/60:** adds `learnings` (`db.list_dossier_learnings`, newest first, one query per read; entries `{id, event, text, origin_kind, origin_type, origin_id, author_persona, author_user_id, created_at}`; absent on older API responses) ([ADR 0189](../../../decisions/0189-the-dossier-learns-one-append-only-dossier-learnings-ledger-feeds-the-later-cards-planning-reruns-and-the-build.md) §3d). **Unit U15 ([ADR 0194](../../../decisions/0194-the-feature-brief-is-one-living-dossier-scoped-document-drafted-in-the-persona-passs-own-call-and-stored-as-one-json-column-on-dossiers.md)–[0196](../../../decisions/0196-the-feature-brief-is-rendered-versioned-and-pinned-never-signed-never-blocking.md)):** adds `feature_brief` (verbatim, `null` when intake has not drafted one) + `feature_brief_error` (tasks/01–02, 2026-09-23), and `feature_brief_log` (tasks/03, 2026-09-23 — `_helpers._compose_feature_brief_log`, a read-time join of the brief's `appends[]`, `db.list_dossier_learnings` and `dossier_gate_approvals`'s resolved rows in timestamp order, one degraded-read `"notice"` entry on partial failure). **Unit U31 (spec phase-b/74, [ADR 0216](../../../decisions/0216-a-request-moves-through-stages-one-gate-per-stage-and-a-gate-opens-only-on-its-complete-handover.md) §1-§2, 2026-09-26):** `request_sequence`'s each `step` gains `stage` (one of `REQUEST_STAGES`' seven keys); adds `stages` (`_helpers.request_stages_view` — `[{key, label, gate_question}]`, the seven-stage table) and `section_signers` (`_helpers.request_section_signers` — `[{key, persona, direct_ratify, stage}]`, the five ratifiable arc42 sections and who signs each) — the one source `Dossier.tsx` reads instead of its own hardcoded `SECTIONS`/`DIRECT_RATIFY_SECTIONS`/`featureStages` copy. **Unit U32 (spec phase-b/75, ADR 0216 §4, 2026-09-27):** each `stages[]` entry gains `passed` (`_helpers.stage_gate_passed` — `True` iff every one of that stage's required sections is resolved-approved or ratified; a derived read, no stored flag). **Request 04 S7 VD6 (spec phase-b/80, 2026-09-27):** each `stages[]` entry gains `gate_types` — that stage's section-less sign-off gate types, derived from `REQUEST_STAGES`' signer tuples (Design `ux_intent`/`security_review`, Implementation `ui_review`); the request page groups its per-stage blocks by `stages` + `section_signers[].stage` + `gate_types`. **Unit U35 (spec phase-b/78, 2026-09-27):** `release_readiness`'s `passed` is no longer the empty-signers `True` shortcut — a bespoke branch reads `dossier_merge_gate_ledger` (`False` while any live repo's state is not `decision_recorded`, vacuously true with zero live hand-offs) and the closing go/no-go (the newest `feature_scope` approval on `primary_run_id` — `list_approvals` is newest-first — passed on `status != "pending"`, approved or rejected/killed alike). Not yet rendered by `Dossier.tsx` — S7's job. **Spec phase-b/82 (unit U39, [ADR 0220](../../../decisions/0220-stages-hand-out-turns-an-answered-earlier-stage-question-re-opens-the-sign-offs-ai-picks-and-the-ordering-pass-is-retired.md), 2026-09-27):** `request_sequence` adds `live_steps` (every unresolved signer of the live stage — several at once, any order) and `live_stage` (the first stage after Intake not passed, by the same pure helpers `stage_gate_passed` reads); `live` = `live_steps[0]`; an upcoming step's `waiting_for` is the live **stage key** (or `level_1`); steps are in stage order, the stored order is only the sequenced flag. Each `stages[]` entry gains `skipped` (outside the stage path — passes, never live). `passed` now also needs Implementation's `pr_url`, reads the **newest** row of a section-less gate, treats an absent `ui_review` as passed, and is held by `resign_pending` (an answered earlier-stage question awaiting its `resign-pick` job). **Unit U40 follow-up ([ADR 0222](../../../decisions/0222-the-server-computes-the-requests-one-clickable-item-and-refuses-anything-else.md), spec phase-b/83 VD10, 2026-09-28):** adds `next_action` (`{item_id, kind}｜null`) and `waiting` (`{item_id, reason_code: job_running｜artifact_missing, job_kind?, section?}｜null`) — `_helpers.compute_request_action_state`, the one server-computed answer to "what may this request show as clickable right now," across every open sign-off, gate and the level-1 decision; exactly one of the two is non-null, or both are null with nothing pending. **[ADR 0230](../../../decisions/0230-the-app-holds-no-merge-decision-release-readiness-reviews-every-pr-against-the-request-and-a-person-closes.md):** adds `pr_reviews` (`_helpers.pr_reviews_view` — the goal review of each current PR link) and drops `merge_gate_ledger`. **[ADR 0258](../../../decisions/0258-a-stalled-stage-is-derived-on-read-and-the-owner-restarts-it-from-the-last-passed-gate.md) §2:** adds `stall` (`_helpers.stalled_stage` — `{stage_key: analysis｜design, reason, can_restart}｜null`): the live gate is in progress, no job for the request is queued or running (`_request_jobs` — argv names the dossier or one of its packets), no pending approval/question on the request, no unsigned spec, and (Design) §11's artifact not ready. A failed run counts; the reason says so. **[ADR 0267](../../../decisions/0267-a-queued-question-is-not-a-waiting-question-answering-rejecting-or-killing-a-question-opens-the-live-steps-queued-questions.md):** a held run or a question queued for the live stage is *not* something to answer — only a pending `planning_question` card is; with none, the stall is `{reason: "Questions for this step were never opened", can_restart: true, cause: "unopened"}`. Derived on read, writes nothing; any read error → `null`; a closed request → `null`. `Dossier.tsx` `StallNotice` renders the reason under the stage strip. **[ADR 0269](../../../decisions/0269-the-triage-approver-may-add-a-stage-the-ai-dropped-not-only-remove-one.md) (2026-10-15):** each `stages[]` entry gains `suggested` (the intake pass picked it; every stage when there is no proposal), `fixed` (Intake/Triage/Release readiness — never skipped) and `personas` (the sequenced signers whose turn the stage is) — the Triage card's stage checklist and its "ask N people" count, which leaves out a ticked person whose stage is unticked. |
| `POST /api/dossiers/{dossier_id}/close` ([ADR 0186](../../../decisions/0186-the-inbox-decides-in-place-again-and-an-admin-can-close-a-request-by-hand.md)) | `db.resolve_approval` (pending gates → rejected/`kill`) + `db.close_dossier` + `_record_experience_entry(event="killed")` + `db.close_session` | admin only (`_require_org_admin`), cookie session only, CSRF; body `{reason}` required (`400` blank), plus — [ADR 0188](../../../decisions/0188-the-digest-carries-a-decision-record-a-hand-close-ships-the-full-digest-and-the-close-dialog-acknowledges-missing-evidence.md) §3 (spec phase-b/59) — optional `owed_evidence: string[]` (the owed list the dialog showed, point-in-time) and `acknowledged_missing_evidence: bool`; **`400` when `owed_evidence` is non-empty and not acknowledged** (records an acknowledgment, never blocks a close on missing evidence); both land in the terminal experience entry's payload. `404` unknown, `409` already closed. The session/digest half is `_close_bound_session_for_dossier` (ADR 0188 §2 — Stage 1 + materialise/index + `write-session-digest` job, same as the approved close; `AGENT_REPO_ROOT` unset = logged skip, never a `503`). Returns the closed dossier. The request page's *Close this request* card calls it (the dialog lists what is owed and requires a tick when the list is non-empty); since [ADR 0211](../../../decisions/0211-the-inbox-and-home-show-one-row-per-request-every-decision-but-close-for-good-happens-inside-the-request.md) the Inbox row's admin-only *Close for good…* calls it through the same `CloseRequest` component, rendered inline |
| `POST /api/dossiers/{dossier_id}/sections/{section}/send-back` ([ADR 0186](../../../decisions/0186-the-inbox-decides-in-place-again-and-an-admin-can-close-a-request-by-hand.md)) | `_require_assigned_or_substitute` + `request_sequence` guard + `update_dossier_claims` (meta `section_sent_back`) | §11/§12 only; the section owner (or admin) declines to sign with a required reason (`400` blank, `403` not owner, `409` not pending / not live). Section stays `pending_review`; the note is returned on `GET /api/dossiers/{id}` as `section_sent_back` and shown on the card |
| `POST /api/dossiers/{dossier_id}/sections/{section}/send-back` ([ADR 0186](../../../decisions/0186-the-inbox-decides-in-place-again-and-an-admin-can-close-a-request-by-hand.md)) | `_require_assigned_or_substitute` + `request_sequence` guard + `update_dossier_claims` (meta `section_sent_back`) | §11/§12 only; the section owner (or admin) declines to sign with a required reason (`400` blank, `403` not owner, `409` not pending / not live). Section stays `pending_review`; the note is returned on `GET /api/dossiers/{id}` as `section_sent_back` and shown on the card |
| `GET /api/dossiers/{dossier_id}/feature-score` | `agent_monitoring.feature_score.as_response` + `db.get_latest_feature_score` | unit D12 ([ADR 0102](../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md) §4/§5), org-scoped, `404` if the dossier doesn't exist. A standalone re-fetch of the same `{feature_score, risk_score}` shape `GET /api/dossiers/{id}` already carries |
| `POST /api/dossiers/{dossier_id}/feature-score/rescore` | `agent_monitoring.feature_score.rescore` | unit D12 (ADR 0102 §4), CSRF, gated by `_require_assigned_or_substitute(..., "business_stakeholder", ...)` — `403` for anyone else. Re-derives Effort/Confidence/Impact fresh (deterministic, no `LLMClient`); Reach and its snapshot risk score carry forward unchanged from the latest version. Always **inserts** the next version — never updates |
| `PATCH /api/dossiers/{dossier_id}/feature-score` | `agent_monitoring.feature_score.edit_feature_score` | unit D12 (ADR 0102 §4, VD8), CSRF, same `business_stakeholder`-or-admin gate as the rescore route above. Body `FeatureScoreEditRequest` — any subset of `reach｜impact｜confidence｜effort`; each given field is recorded `*_source='human'`, the rest carry forward unchanged. `404` (`LookupError`) if the dossier has no score row yet (`rescore` must run at least once first — it does, automatically, at dossier-open). Always inserts the next version |
| `PUT /api/dossiers/{dossier_id}/pr-url` | `_app.py::api_set_dossier_pr_url` → `db.update_dossier_pr_url(..., tenant_id=)` | [ADR 0216](../../../decisions/0216-a-request-moves-through-stages-one-gate-per-stage-and-a-gate-opens-only-on-its-complete-handover.md) correction 2026-09-30, CSRF, assigned Tech Lead or org admin (`_require_assigned_or_substitute`), GitHub PR link only (422 plain words), PAT allowed (not a decision), body `{pr_url, action?: add｜remove｜replace, old_url?}` (**2026-09-30, [ADR 0229](../../../decisions/0229-a-request-carries-any-number-of-pr-links-and-qa-is-always-a-person.md) §1**: default `add` **appends** through `_helpers.set_request_pr_links`, never overwrites; `replace` needs `old_url`, else 422; any number of links, none required), returns the dossier. Then, on add/replace, `_helpers._open_next_sequence_step` (correction 2026-09-30 (b)) — opens whatever sign-off is now due, never twice |
| `POST /api/dossiers/{dossier_id}/pr-reviews` | `_app.py::api_review_pr_again` → `_helpers.enqueue_pr_goal_review(trigger="review_again")` | [ADR 0230](../../../decisions/0230-the-app-holds-no-merge-decision-release-readiness-reviews-every-pr-against-the-request-and-a-person-closes.md) §5 — "Review again" beside a PR link. Body `{pr_url}`. CSRF; assigned Tech Lead or org admin (`_require_assigned_or_substitute`), a PAT allowed (not a decision). 404 unknown request or a URL that is not a current link; 409 closed request or a review of that link already queued/running; 403 otherwise. Changes no link, reopens no sign-off, re-drafts no test plan. Returns `{job_id, pr_reviews}`. |
| `GET /api/dossiers/{id}` (phase-b/56) | `_helpers.dossier_gate_approvals` | `approvals` is now **every** gate bound to the request (`_gate_dossier`: payload `dossier_id`, spec packet, run, primary run) — the request page decides them all — plus `digest_markdown` (the bound session's ADR 0049 digest, null until written). Product → **Features** (`?tab=features`) reads `GET /api/products/{id}/benchmark`, whose `per_feature` rows gained `heading`, `work_kind`, `closed_at`, `digest_markdown`; `BenchmarkPanel` moved there from Connections. **ADR 0216 correction 2026-09-30 (b):** `sections` comes from `_helpers.dossier_display_sections` — §10's stored `waiting_for_pr`/`waiting_for_build` is derived on read (build evidence found → `pending_review`; a link but none → `waiting_for_build`), never written back; `section_artifacts["10"].build_evidence` carries the same lookup live, which the §10 card falls back to when its gate's own `patch_data` has none. **Correction 2026-09-30 (c) / [ADR 0229](../../../decisions/0229-a-request-carries-any-number-of-pr-links-and-qa-is-always-a-person.md):** the response also carries `pr_links` (every PR link, oldest first; `pr_url` = the newest); `section_artifacts["10"]` carries `builds` (this request's newest build per link, each with `pr_url`) beside `build_evidence` (the newest), both from `_helpers.request_build_evidence` — only this request's runs count; the §10 card reads this **live** copy first and the gate's saved copy only when it is absent. |
| `GET /api/dossiers/{dossier_id}/touches` | `db.list_dossier_touches` | unit D8 ([ADR 0094](../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §2), org-scoped (`require_org_identity`). `{dossier_id, touches: DossierTouch[]}` — the blocks / seams / sections this dossier touches, each `kind` `predicted` (written by the level-1 gate, `tasks/07`) or `actual` (written at close, `tasks/09`). `?kind=predicted｜actual` filters (`422` on any other value); `404` dossier not the caller's. Read-only here |
| `POST /api/dossiers/{dossier_id}/level-1` | `agent_monitoring.level_1.compute_level_1_dispatch` + `db.create_level_1_decision_approval` | unit D8 ([ADR 0094](../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §1/§2), org-scoped, CSRF. **Body optional — empty is legal** ([ADR 0182](../../../decisions/0182-submitting-a-work-request-opens-the-level-1-gate-at-the-intake-route-not-the-job.md) §1/§2, spec phase-b/54): the description is server-derived from `dossier.request_text` (a passed `feature_description` is ignored); `409` naming the approval when a `pending` `level_1_decision` already exists (a resolved one does not trip it — the ADR 0100 §6 superseding re-decision). Shares `_helpers.open_level_1_for_dossier` with the intake route, so this is now the **re-open**. The `open-dossier` job refreshes the still-pending gate's `dispatch.required_personas` (`db.refresh_level_1_dispatch_personas` — newest and `pending` only, both stores). Computes the dispatch as a **pure join** over the roster — no codebase map, no repo file path (Review Notes 8/9) — and opens a `level_1_decision` `approvals` row (`run_id` NULL, `patch_data.dispatch`, persona `product_manager`, `assigned_to = claims_json["product_manager"]` — was `architect` until [ADR 0151](../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) §1). 🍪 (ADR 0151 §4). **Always opened** — no confidence branch, no auto-approve (ADR 0094 §2). **Unit D10 ([ADR 0100](../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) §3):** the dispatch also carries `required_personas` (`{proposed, over_inclusive, over_inclusive_note, suggestion_error, previously_ratified}`), read LLM-free from what the `open-dossier` job stored on the dossier. **Unit D15 ([ADR 0104](../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md) §3/§5, spec phase-d/23 `tasks/03`):** the dispatch also carries `request_text`, `work_kind` and `requested_by`, copied verbatim from the dossier row — the write-up **is** this approval. `201` = the new approval. Re-runnable — a second call opens a **superseding** gate. Resolved via `POST /api/approvals/{id}/approve｜reject`: **approve** → one `predicted` `dossier_touches` row per touched block/seam/section (idempotent) + one `type='repo_handoff'` packet per affected repo, `"05"`-version-stamped, written once; **then ratify the persona set** (body `{ratified_personas}` or the computed set), **optionally correct the kind** (body `{work_kind}` — never re-runs `compute_required_personas`), set dossier §03 `ratified` (ADR 0151 §1), and open one persona gate per ratified persona (`_open_ratified_persona_gates`, never `feature_spec` again), marking non-ratified sections `not_required`, then `_maybe_open_closing_gate`; a superseding gate withdraws dropped personas' still-pending gates (ADR 0100 §6). **reject** → nothing written, dossier stays open. **Resolve gate:** `_require_level_1_eligible_or_substitute` — the `product_manager` alone since ADR 0151 §1 (unit D15's any-ONE-of-three set is superseded), plus the org-admin substitute — **and** `_require_not_requester`, which refuses `dossiers.requested_by` even as an admin substitute. Every other dossier gate keeps the single-slot `_require_assigned_or_substitute` unchanged |
| `GET /api/dossiers/{dossier_id}/handoffs/{connection_id}` | `db.get_dossier_handoff` | unit D8 ([ADR 0094](../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §3), org-scoped (`require_org_identity`). The stored per-repo hand-off **verbatim**, including its `section_05_version` stamp — this repo's block slice with realization paths, and the seam contracts it must honour with owners and consumer states (a seam with unknown consumers carries `unknown consumers — human check`, never "no consumers"). **Never regenerated on read.** `404` until the level-1 gate resolves, or if this connection is not in the dispatch |
| `POST /api/seams/{seam_key}/changes` | `agent_monitoring.api._helpers.open_seam_change` + `db.create_seam_change_approval` | unit D8 ([ADR 0094](../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §4, spec phase-d/17 `tasks/08`, **built 2026-09-06**), org-scoped, CSRF. Body `{product_id, dossier_id, repo_connection_id?, breaks_existing_callers, proposed_change?, caused_by_unknown_consumer?}` — `breaks_existing_callers` is **required** (`422` if omitted) and taken verbatim; nothing here computes or defaults it (ADR 0093 §1). Opens a `seam_change` `approvals` row (`run_id` NULL, `type='seam_change'`, `persona`/`assigned_to` from the seam's `owner_persona` through `dossiers.claims_json`, `patch_data` carries the proposal + the current consumer list + `consumers_state`/`consumers_message`). **Ticked ⇒ every connection realizing a consuming block is notified through P4's `notify_approval_created` at open time, before the approval resolves** (`agent_monitoring.notifications.notify_seam_change_consumers`); unticked notifies nobody. `404` if the seam or dossier is not the caller's. `201` = the new approval. Resolved via `POST /api/approvals/{id}/approve｜reject`: **approve** → applies the proposed change to `product_seams`/`seam_consumers`, re-derives §05 through the **unmodified** ADR 0048 input gate (bumps `"05"`'s version, stales its signer via D3's untouched path), and re-notifies every consuming connection that the change **landed**; **reject** → nothing written. `git diff` shows no new migration and no change to `agent_monitoring/staleness.py` |
| *(dossier close, no new route)* | `agent_monitoring.benchmark.write_actual_touches`, called from `_approve_dossier_gate`'s existing closing-gate branch | unit D8 ([ADR 0094](../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §5, spec phase-d/17 `tasks/09`, **built 2026-09-06**; drift check removed by [ADR 0250](../../../decisions/0250-the-close-asks-no-drift-question-what-the-work-did-not-meet-goes-into-the-digest-and-the-two-human-stops-are-level-1-and-go-no-go.md), 2026-10-03). When `db.close_dossier` fires (the closing `feature_scope` approve), one `actual` `dossier_touches` row is written per block/seam/section really reached (derived from this dossier's `seam_change` approvals + its ratified sections — never copied from `predicted`). **No `drift_check` opens.** The planned-vs-actual difference (`benchmark.touch_difference`) and every PR-review criterion not `met` land in the session digest's `## The decision record` → `### Not met at close` (`_assemble_decision_record`'s `not_met`). Old `drift_check` rows stay readable and still resolve via `POST /api/approvals/{id}/approve｜reject` (`fine`｜`something_wrong`); migration `0070` withdrew the pending ones (`withdrawn`/`stale`). Best-effort — a bookkeeping failure here never blocks the close |
| `GET /api/products/{product_id}/benchmark` | `agent_monitoring.benchmark.compute_benchmark` | unit D8 ([ADR 0094](../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §5, spec phase-d/17 `tasks/09`, **built 2026-09-06**), org-scoped. **Computed at request time from `approvals` (`seam_change` rows) and `dossier_touches`** — no stored score, no cache, no threshold, no gate. Returns callbacks (total and per closed-dossier feature), the unknown-consumer sub-tally, `matched`/`unpredicted`/`unreached` predicted-vs-actual counts, each feature's human classification (`fine｜something_wrong｜not_classified` — an answered old `drift_check` keeps its answer; a difference with no answer reads `not_classified`, never pending; ADR 0250 §3), and a `joint_reading` string — low callbacks with `predicted ≈ actual` reads as success, low callbacks with `predicted ≠ actual` reads as silent drift (never a single collapsed score). `404` if `product_id` is not this org's |
| `POST /api/dossiers/{dossier_id}/assignments` | `db.update_dossier_claims` + `db.set_pending_approvals_assignee` | phase-b/15 (unit S3, [ADR 0050](../../../decisions/0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md)) — **admin-only** (`_require_org_admin`), CSRF. `{persona, user_id}`; `422` bad persona (`persona ∈ _helpers.DOSSIER_PERSONAS` — **`architect` joined in unit D8 ([ADR 0092](../../../decisions/0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md) §5), `ux_designer` in unit D10 ([ADR 0100](../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) §1, VD13)** — both vocabulary only, neither in `ALLOWED_ORG_PERSONAS`) or non-member `user_id`, `404` dossier not the caller's. Reassignment overwrites (`200`, not `409`) and re-backfills the persona's **pending** approvals. Replaces `POST .../claim` (deleted with `DossierClaimRequest` / `claimDossierPersona`). |
| `POST /api/dossiers/{dossier_id}/auto-delegations` | `db.set_persona_delegation` (+ `db.create_job` per pending covered gate) | phase-b/17 (unit S6, [ADR 0053](../../../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md)) — **admin-only** (`_require_org_admin`), CSRF. `{persona, model_ref?}`; persona ∈ `business_stakeholder` (`422` with the plain-words `AUTO_QA_REFUSED` for `qa_test_owner` since 2026-09-30 — [ADR 0229](../../../decisions/0229-a-request-carries-any-number-of-pr-links-and-qa-is-always-a-person.md) §4, QA is always a person; `422` for `product_manager` — its `feature_spec` gate is gone, ADR 0151 §1 — `tech_lead`/`domain_expert` or unknown — auto is not available for sections 11/12). `404` dossier not the caller's. Re-enabling overwrites (`200`). No precondition (ADR 0053 §6). Enqueues one `auto-persona-decision` job for each already-pending covered gate of that persona. |
| `DELETE /api/dossiers/{dossier_id}/auto-delegations/{persona}` | `db.delete_persona_delegation` | phase-b/17 — **admin-only**, CSRF. `200 {disabled: true}`; `404` if no delegation exists. Removes the standing delegation only — a past auto decision keeps its `patch_data` payload and stands (ADR 0053 §5–6). |
| `POST /api/dossiers/{dossier_id}/sections/{section}/ratify` | `db.update_dossier_sections` | 🍪 (ADR 0151 §4). `section` must be `11` or `12` (422 otherwise) — gated by `_require_assigned_or_substitute` (the assignee **or** any org admin), status flip, no `approvals` row (D5). **ADR 0246 (§12):** the Design `plan` job is held while a design-stage question is open. **ADR 0243:** 409 `open_decisions` (the refusal plus each open question) while a spec-decision question for the section's stage is pending or queued — on every request, after the artifact check. **Spec phase-b/63 (unit U14, ADR 0192 §4, VD4b):** `409` unless the section is `pending_review`, or (`section == "11"` only) `waiting_for_pr` — an in-flight no-PR dossier's §11 leftover status; every other ratifiable section stays `pending_review`-only. **Unit U32 (spec phase-b/75, ADR 0216 §3, 2026-09-27):** `409` (named reason — since unit U40, `personas.refusal_text("artifact_missing_<section>", <section persona>)`) when `_helpers.section_artifact_ready` says the section's must-exist artifact is not yet present — §11 needs a `feature_spec` packet **and** a `feature_spec_build` approval carrying non-empty `task_file_content`; §12 needs a `feature_spec` packet **with a non-empty `acceptance_criteria`** (unit U34 below corrected this from mere packet-existence). This runs before the sequence guard. The sequence guard (live-step-only, ADR 0185) is unchanged and still governs *when*. **Unit U34 ([ADR 0217](../../../decisions/0217-the-stage-path-is-suggested-at-intake-and-confirmed-at-triage-analysis-and-design-are-separate-planning-runs.md) §3, spec phase-b/77, 2026-09-27):** on a successful `section == "12"` ratify, after the status flip/signature/sequence-advance, the route signs the dossier's `feature_spec` packet (`db.sign_packet`, if not already signed) and enqueues an in-process `db.create_job(action="plan", args_json={"argv": ["--phase", "design", "--analysis-packet-id", <id>, "--dossier-id", <id>, "--org-id", <org>, "--repo-connection-id", <packet's repo_connection_ids[0]>]})` (repo pair added by unit U40, spec phase-b/83 VD8 — no repo on the packet: logged, nothing enqueued). **Unit U40 ([ADR 0221](../../../decisions/0221-the-corner-pop-up-is-a-requests-only-action-surface-hosted-planning-runs-analysis-first-and-every-request-refusal-is-worded-in-the-readers-register.md) §3):** every state refusal on this route, `/send-back`, and the request-bound `approve`/`reject`/`decision` paths reads `personas.REQUEST_REFUSALS` through `refusal_text(key, persona)` — `tech` wording for `TECHNICAL_PERSONAS`, else `plain`; the key list is spec phase-b/83's VD7 list — best-effort, mirrors `api_sign_packet`'s QA-check-enqueue `try/except: logger.exception` shape; a failure here never turns the `200` into an error. **[ADR 0258](../../../decisions/0258-a-stalled-stage-is-derived-on-read-and-the-owner-restarts-it-from-the-last-passed-gate.md) §1:** the enqueue is now `_helpers.queue_design_after_analysis_sign`, shared with `POST /api/packets/{id}/sign` — it also skips a closed request, a skipped Design stage, a non-Analysis packet and a packet that already has a Design job. Idempotent: the sequence guard above already refuses a second flip of an already-`"ratified"` section, so this never double-enqueues |
| `POST /api/dossiers/{dossier_id}/restart-stage` | `db.create_job` (via the starters below) | 🍪 + CSRF. **[ADR 0258](../../../decisions/0258-a-stalled-stage-is-derived-on-read-and-the-owner-restarts-it-from-the-last-passed-gate.md) §3:** "Restart this step". `404` outside the caller's org; `409` unless `stalled_stage` says stalled now (and `409` when `can_restart` is false); `403` unless `_require_packet_owner` passes for the passed gate's packet (`feature_spec` for Design, `repo_handoff` for Analysis — the persona or an org admin, ADR 0151). `_helpers._restart_plan`: Design → `start_or_hold_design_run` for the current signed Analysis spec; Analysis → `_enqueue_level_2` for each signed hand-off whose repo has no `feature_spec` yet. **[ADR 0267](../../../decisions/0267-a-queued-question-is-not-a-waiting-question-answering-rejecting-or-killing-a-question-opens-the-live-steps-queued-questions.md):** when `stall.cause` is `unopened`, it runs `_helpers.advance_live_stage` instead (opens the live step's queued questions, then releases held runs nothing holds now — never a held run past its question); `queued` = jobs added. Returns `{stage_key, queued}`. Never signs, withdraws, edits or answers anything; a second call finds the job or the open card and refuses `409`. |
| `GET /api/packet-types` | `packet_types.PACKET_TYPES` | unit D10 (ADR 0099 §3, spec phase-d/19 `tasks/02`), org-scoped read. The six frozen declared shapes — required/optional fields, producing persona/agent, consumer, `subject_type` |
| `GET /api/packet-types/{type}` | `packet_types.get_packet_type_spec` | one type's declared shape; `404` on an unregistered type |
| `POST /api/packets` | `db.create_packet` | unit D10, org-scoped, CSRF. `{type, producer, subject_id, payload_json, repo_connection_ids?, produced_by?}` — `subject_type` is **not** client-supplied, fixed per `type` by the registry. `400` on an unregistered type (names the six legal values) or a second `repo_handoff` for the same `(subject_id, repo_connection_id)`. `201` = the new `draft` packet |
| `GET /api/packets/{packet_id}` | `db.get_packet` | org-scoped; `404` (not `403`, matching the dossier routes) if the packet is another org's |
| `GET /api/packets` | `db.list_packets` | `?subject_type=&subject_id=&type=` filters, org-scoped |
| `POST /api/packets/{packet_id}/sign` | `db.sign_packet` | 🍪 (ADR 0151 §4). **ADR 0243:** a dossier `feature_spec` returns 409 `open_decisions` while any spec-decision question on the request is open (so does the `feature_spec_build` mark-ready). **Owner ([ADR 0151](../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) §1):** `_require_packet_owner` — the type's `producer_persona_or_agent` (agent-produced `feature_spec` → `tech_lead`), the dossier's claim when the subject is a dossier, else the org slot, else an org admin; `403` otherwise. unit D10 (ADR 0035, ADR 0099 §5) — **the only path that moves a packet to `signed`**, always the calling identity; no service path, no agent key reaches it. `{signed_against?}` — defaults to the packet's own `version`. `404` if not the caller's org's. **Unit U20 (ADR 0207 §1/§5):** when the signed packet is `type == "test_plan"` on a `subject_type == "dossier"`, also enqueues one `qa-check` job (`_helpers.enqueue_qa_check_job(..., outcome="success", ...)`) that closes the "VyomGrid · QA sign-off" GitHub check — best-effort, wrapped in `try/except`, never fails the sign; no GitHub call in this route itself (ADR 0059). **[ADR 0258](../../../decisions/0258-a-stalled-stage-is-derived-on-read-and-the-owner-restarts-it-from-the-last-passed-gate.md) §1:** when the signed packet is a dossier `feature_spec` from the Analysis run (`context_manifest.phase == "analysis"`; a packet without a manifest counts when its `acceptance_criteria` is non-empty and its `spec_markdown` is empty; it must also be the request's current `feature_spec`), also runs `_helpers.queue_design_after_analysis_sign` — the same step the §12 ratify runs: open request, Design on the stage path, a repo on the packet, no Design job for it yet → `start_or_hold_design_run` (ADR 0246 hold). Best-effort like the QA-check block |
| `POST /api/packets/absent` | `db.create_packet` (`producer='absent'`) | 🍪 (ADR 0151 §4). Same `_require_packet_owner` check as `/sign` (after the reason/type `400`s). unit D10 (ADR 0099 §4, spec phase-d/19 `tasks/03`), org-scoped, CSRF. `{type, subject_id, reason, repo_connection_ids?}` — declares a required packet **absent**: a human at the customer produced nothing for this step. Writes `producer='absent'`, `produced_by=NULL`, `payload_json={"reason": …}`, `status='signed'` (the declaration is the signature), `signed_by` the caller. **Blank/whitespace reason ⇒ `400`**; unregistered type ⇒ `400` naming the six. `absent` is a first-class value, not a missing row (Review Note 1). It makes the feature **yellow** and does nothing else — no run failed, nothing blocked (ADR 0039). `201` = the new packet |
| `POST /api/packets/upload` | `agent_core.packet_shape_review.review_shape` + `db.create_packet` (`producer='customer_upload'`) | unit D10 (ADR 0099 §5, spec phase-d/19 `tasks/07`), org-scoped, CSRF. `{type, subject_id, document, repo_connection_ids?}` — a customer uploads a document they produced themselves. `document` JSON > 256 KiB ⇒ **`413`, nothing stored**; unregistered type ⇒ `400` naming the six. A **bounded class-C hosted pass** (ADR 0083 shape, **not a new agent**; ADR 0116 class C — `glm-5p3-flash`, temp 0.2, grammar mode, agent key `shape_review`) checks the document against the type's declared shape and returns exactly one of `usable｜thin｜missing_fields` + the field list, stored under the reserved `payload_json.shape_review` key. **It informs; it never signs** — a `usable` verdict leaves the packet **`draft`**; only `POST /api/packets/{id}/sign` (a human) signs (ADR 0035, VD9). **Failure-safe:** if the pass raises/times out, the document is stored with **no** verdict and the feature reads yellow (`unreviewed_upload`). `201` = the new `draft` packet |
| `GET /api/dossiers/{dossier_id}/required-packets` | `_helpers.dossier_required_personas` + `_helpers.required_packet_types_for_personas` + `db.list_packets` + `_helpers._pending_planning_question_target_stages` + `yellow.compute_yellow` | unit D10 (ADR 0099 §4), **narrowed to the ratified set by unit D13** (ADR 0103 §1, spec phase-d/22 `tasks/01`). Org-scoped **read** — grows no refusal (Review Note 11). `{dossier_id, required_set_state, required_set_source, ratified_personas, required_types, entries: [{type, shape, owing_persona, assignee, packet｜null}], persona_assignees, blocking_target_stages, yellow}`. **`persona_assignees`** (`{persona: user_id｜null}` for the ratified set, [ADR 0225](../../../decisions/0225-a-ratified-persona-owes-only-the-documents-the-flow-produces-a-sign-off-persona-owes-no-packet.md) §4, 2026-09-28) — where `cmd_build` reads the `ui_review` assignee now that `ux_intent` is not owed. `required_set_state` ∈ `no_ratified_set` (level 1 unapproved — `entries: []`, a consumer refuses) · `empty_ratified_set` (approved, none required — `entries: []`, a consumer proceeds, ADR 0100 §3) · `ratified` (one entry per owed type). `required_types` derived from `PACKET_TYPES` producer personas — `feature_spec` (agent-produced) never appears (Review Note 5). **`feature_intent` and `ux_intent` never appear either** (ADR 0225, 2026-09-28: the Business Stakeholder and UX Designer contribute through their sign-off steps, not a packet — `_helpers.SIGNOFF_SATISFIED_PACKET_TYPES`); a set of only such personas is `ratified` with `entries: []`, and `_admit_ratified_set` proceeds. **`blocking_target_stages`** (unit U36, ADR 0218 §5/VD6, spec phase-b/79 `tasks/02`): every `REQUEST_STAGES` key strictly before `"implementation"` named by a still-pending `planning_question` on this dossier — the one field `cmd_build`'s Implementation-line refusal reads, through this same channel, rather than a second hosted-only enforcement point. `404` dossier not the caller's |
| `GET /api/sessions` | `db.list_sessions` (+ `docs_bridge.docs_relevant_to_files` when `?file=` given) + per-row `request` = `_helpers.request_summary` (heading, kind, stage, `waiting_on.{persona,personas,user_ids}` — `personas` every live signer of the live stage, `user_ids` their union, spec phase-b/82, joined through `dossier_id`, org-filtered) | phase-d/09 task 02; **spec phase-b/55 ([ADR 0184](../../../decisions/0184-a-request-can-be-found-followed-and-decided-sessions-live-inbox-decides-on-the-page-features-archive.md) §1):** the `repo`/`actor` filters are gone; `file` needs `AGENT_REPO_ROOT` (503 otherwise); `request` is null for a session bound to no request |
| `GET /api/sessions/{id}` | `db.get_session` + `db.list_session_runs` | 404 outside caller's org; `participants` = opener + every linked run's `initiated_by` |
| `POST /api/sessions/{id}/close` | `db.close_session` → `_write_session_digest_stage1` (`render_digest` → `save_session_digest`) → `_materialize_and_index_session_digests` | needs `AGENT_REPO_ROOT` (503 otherwise). Standalone path for manual re-materialisation; the primary close path is the dossier's go/no-go gate (task 03) |
| `PATCH /api/sessions/{id}/digest` | `db.review_session_digest` → re-runs `materialize_session_digests`+`build_index` | sets `reviewed_by`/`reviewed_at`; D3 — optional, not a gate |
| `GET /api/files/context?path=…` | `docs_bridge.docs_relevant_to_files` (one retrieval path — no second query) | needs `AGENT_REPO_ROOT`; returns `{digests, docs}` split on the `session-digests/` prefix |
| `GET /api/wiki/pages` | `wiki.ensure_wiki_seeded` → `db.list_wiki_pages(scope=, origin=)` | unit D18 (ADR 0112 §6/§7/§8, spec phase-d/27 `tasks/02`), route module `agent_monitoring/api/_wiki.py`. Tenant-scoped via `require_org_identity` (`org_id ≡ tenant_id`). First call on a tenant seeds the five `authored` `scope='product'` pages + nine `scope='agent:<key>'` `SKILL.md` rows (byte-identical), then returns all rows. Optional `scope` / `origin` filters — **`scope=<prefix>:*` is a prefix match** (the runtime's `scope=agent:*&origin=compiled` compiled-skill fetch, unit D18 `tasks/04`); a plain `scope` value stays exact. **No `learned:` page is seeded**; **no route here creates a sign-off row or is reachable from a decision queue** (VD10) |
| `GET /api/wiki/pages/{scope}/{page_key}` | `wiki.ensure_wiki_seeded` → `db.get_wiki_page` | unit D18. One page; `404` if absent. `scope` is `product` or `agent:<key>` |
| `PUT /api/wiki/pages/{scope}/{page_key}` | `db.upsert_wiki_page(origin='authored')` | unit D18, **admin-gated** (`_require_org_admin`, ADR 0045 — product configuration), CSRF. Body `{body_md, version?}` — `version` mismatch ⇒ `409` with the current page. **Only the five authored `product` pages are editable**: a `learned:<kind>` or `agent:<key>` page ⇒ `403` (the compile writes those, `tasks/03`). Writes no sign-off row, calls no `notify_*` (VD10). `version` bumps on every write |

**Org-configuration admin boundary (phase-b/10 unit S1, VD3):** `_require_org_admin` (=
`_require_org_membership` then a `db.get_org_role == "admin"` check, keeping the `404` absent-org /
`403` non-member split) gates the six org-config mutation routes above plus
`PUT /api/orgs/{org_id}/members/{user_id}`. Every `GET`, `POST /api/session/switch-org`, and
**`POST /api/approvals/{id}/approve｜reject`** stay open to any member *with a browser session* at the route layer. **Since [ADR 0151](../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) (spec phase-d/30 `tasks/01`, 2026-09-17) every gate has one owner:** a gate type with no check of its own is refused (`403`) unless the caller holds its owner persona (dossier claim when a dossier is reachable, else the `org_personas` slot) or is an org admin — see the `/approve` row; for the
dossier gate types (`feature_scope`/`feature_spec` — legacy rows only, never opened since ADR 0151 — /`test_coverage`/`ux_intent`/`security_review`) they are gated by `_require_assigned_or_substitute` (phase-b/15 / ADR 0050
§2) — the user assigned to the gate's persona slot, **or** any org admin acting as tier-1b substitute
decider ([ADR 0045](../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) §5),
unenforced. The acting human is `resolved_by`; a substitution is inferred (`resolved_by` is an admin
and `!= assigned_to`), never a stored column. **(phase-b/17 / unit S6)** a covered gate on a persona the
admin has turned to *auto* may instead be resolved by the `auto-persona-decision` job — through these
same routes, with a synthetic identity for the enabling admin, `resolved_by` = that admin, and
`patch_data.auto === true` carrying the model recommendation. Auto vs substitute is read from
`patch_data.auto`, not from "resolver is an admin". **(unit R7 / ADR 0063)** a `cloud_change` gate is
resolved through the same two routes but gated by `_require_cloud_change_approver` — the user in the
org's `org_personas['sre_ops']` slot **or** any org admin (substitute). Approving records sanction
and runs nothing (no on-approve hook, ADR 0057). **(task 03)** `GET /api/me` and the `switch-org` response (`_me_payload`)
expose `role` = the caller's role in the effective org, and `role` on each `orgs[]` entry; the SPA
gates admin-only controls on it (`Settings/`, `CommandPalette.tsx`) — cosmetic, the routes above
are the real boundary.

**Error mapping (consistent across both approval routes):** `LookupError` → 404 · `DossierGateForbidden`
(neither the assigned persona nor an org admin resolving a dossier gate) → 403 · `ValueError` → 409 on approve / 400 on reject
· `RuntimeError` (a `gh` failure) → 502. `POST /api/approvals/{id}/approve\|reject` now also handles
the dossier gate types (`feature_scope`/`feature_spec`/`test_coverage`/`ux_intent`/`security_review` — the last two added by units D10/D17, both section-less persona gates resolved through `_approve_dossier_gate`) — no new approval
routes, per phase-d/06 task 02's Before-you-start #3. **`ui_review` (unit D17) is *not* one of `DOSSIER_GATE_TYPES`** — it opens at build time, not level-1, flips no section, and is dispatched by its own `_approve_ui_review`/`_reject_ui_review` with its own approver check `_require_ui_review_approver`; `_maybe_open_closing_gate`'s pending-gate set is unchanged.

### Web UI — SPA only (server-rendered pages retired)

| Path | Purpose |
|---|---|
| `GET /` | redirects to `/app` |
| `POST /api/session/switch-org` | re-mints the session cookie for a different org the caller is a member of (cookie sessions only) |
| `GET /app`, `/app/{full_path}` | React/Vite SPA from `agent_monitoring/frontend/dist` — the only web UI |

The Jinja2 server-rendered pages (`GET /`, `GET /runs/{run_id}`, `GET /approvals`,
`POST /ui/approvals/{id}/approve\|reject`, `agent_monitoring/templates/`) are **retired**
([ADR 0021](../../../decisions/0021-retire-server-rendered-ui-spa-only.md), phase-d/04 D1) — carrying
both UIs through the four-location shell and every screen queued behind it would have doubled the
cost of each one. This narrows, but does not supersede, [ADR 0008](../../../decisions/0008-local-first-distribution-via-claude-code-plugin.md)'s
local-first guarantee, which is about the agent platform (plugin/`agent-cli`), not this fallback UI.

**SPA client-side routing (phase-d/04 spec 04 task 02; index route updated phase-d/05 task 02
session 2a; `product` added unit U1, spec phase-b/39 `tasks/01`, ADR 0129; **Home** added and
Activity moved off the index 2026-09-18, [ADR 0163](../../../decisions/0163-home-is-the-landing-location-what-needs-you-what-is-running-what-was-found.md)):** every entity route is
org-scoped — `/app/orgs/:orgId/{runs/:runId, approvals, activity, product, agents, agents/:name, settings,
settings/:section, sessions, sessions/:sessionId, dossiers/:dossierId}` *(Settings is `settings/team｜cloud｜notifications｜advanced` since 2026-09-19, [ADR 0165](../../../decisions/0165-repository-connection-and-onboarding-live-on-the-product-page-settings-keeps-team-cloud-notifications-and-advanced.md); bare `/settings` opens Team, or Product's Repositories tab when the org has no repository, and forwards the GitHub-install callback's `?github_install=…&repo=…` there)*, plus the index (`/app/orgs/:orgId/`) for
`Home.tsx` (the landing page; `/` and unknown paths redirect there). `Activity.tsx` lives at
`/app/orgs/:orgId/activity` and reads `?repo|agent|actor|status|group` — the command palette's repo
entry opens `/activity?repo=…`. The standalone `/runs` list route and `Dashboard.tsx` are **removed** (D4: Activity
absorbs both). `:orgId` is a display/deep-link concern only, never an authorization boundary —
`App.tsx`'s `OrgShell` compares it to `identity.org_id` on mount and calls
`POST /api/session/switch-org` to resync (or renders `ErrorState`'s 403 view if the caller isn't a
member). Eight top-level nav locations (`Nav.tsx`): **Home** (index only, first), Inbox (`/approvals`, badged with
`stats.pending_items`, falling back to `pending_approvals` — one per request, [ADR 0211](../../../decisions/0211-the-inbox-and-home-show-one-row-per-request-every-decision-but-close-for-good-happens-inside-the-request.md)), Activity (`/activity`), **Product** (`/product` — four views since 2026-09-18,
[ADR 0164](../../../decisions/0164-the-product-pages-layout-is-no-longer-pinned-to-a-vertical-step-list.md):
Overview · Setup · **Repositories** *(added 2026-09-19, ADR 0165)* · **Repo docs** *(added 2026-10-18, ADR 0270; `&repo=<connection id>&page=<page key>`)* · Full write-up · Features · Connections, chosen by `?tab=overview|setup|repos|repo-docs|writeup|features|connections`
(no `tab` = Overview) with `&step=connect|read|answer|review|signoff` for Setup's open step; the
Inbox's *Ask again on Product* opens `?tab=setup&step=signoff`, the (removed) Settings repos panel's *Go to Product to answer
questions* opened `?tab=setup&step=answer`; repo links from Home, the Setup steps, the parts tree and the questions now open `?tab=repos`. The Full write-up tab is **the** one product write-up
([ADR 0138](../../../decisions/0138-the-product-page-shows-one-product-vision-link-not-one-per-repo.md)),
embedded rather than linked; the old standalone route `/orgs/:orgId/repos/:repoId/vision-sections`
still works and renders the same `pages/product/WriteUp.tsx`. Same for every member, no
role/persona branch; see "Session 4 built" under § design system),
Agents, Sessions, Settings, Help.

**The request page (`dossiers/:dossierId`, `Dossier.tsx`) has one action surface — the corner dock, which since unit U54 ([ADR 0262](../../../decisions/0262-a-question-or-sign-off-opens-in-a-large-centred-panel-on-the-persons-click-the-corner-dock-is-only-its-launcher.md), spec phase-b/97, 2026-10-12) is only the *launcher* of the large centred `DecisionPanel` (`pages/DecisionPanel.tsx`; opens only on a click, one question at a time, a sign-off as document + rail) — formerly the corner pop-up (unit U38 ADR 0219 §2-§5; unit U40 [ADR 0221](../../../decisions/0221-the-corner-pop-up-is-a-requests-only-action-surface-hosted-planning-runs-analysis-first-and-every-request-refusal-is-worded-in-the-readers-register.md) §1, spec phase-b/83, built and deployed `8eb519f` 2026-09-28).** `pages/requestFlow.ts::requestFlowController(dossier, {userId, assignedToMe, isAdmin})` is the one owner of what the viewer can act on: every open sign-off and every pending non-section gate, each with `mine`, `stageKey` (a question's `patch_data.questions[0].target_stage`, else the served stage whose `gate_types` lists its type; omitted, never guessed), and `waitingReason` when it isn't clickable. **`canAct` is narrowed to at most one item on the whole request** ([ADR 0222](../../../decisions/0222-the-server-computes-the-requests-one-clickable-item-and-refuses-anything-else.md), spec phase-b/83 VD10, request 04 statement #64): the server computes `Dossier.next_action`/`Dossier.waiting` (`agent_monitoring/api/_helpers.py::compute_request_action_state`) — the one item that may be clicked, and why every other pending item (including a live stage's other concurrent signers, ADR 0220 §1) waits: a queued/running job naming this dossier, a missing must-exist artifact (the section's own ratify guard), or simply not its turn. The server also refuses an out-of-turn approve/ratify (`_require_current_turn`), worded through `REQUEST_REFUSALS`'s new `out_of_turn` key. `RequestActionDock` (fixed bottom-right) shows **all** items as tabs — a tab the viewer cannot act on renders read-only with its `waitingReason`, or "For <persona> — only they or an admin can answer" when there is none; each tab opens with `About: <stage>`. The page itself carries no controls except the scope panel (`level_1_decision`, phase-b/81 carve-out): stage blocks and section cards are read-only (phase-b/80), including the persona assignee (`assignDossierPersona`, ADR 0050) — the admin-only picker lives in the panel's footer only (unit U54, ADR 0262 §11: `AssigneeFooter` — "Assigned to <name> · Change" on every question and sign-off, with the Auto checkbox on a covered persona's sign-off; it replaced `SignoffTabBody`'s `<select>` and, for a question, the earlier (unit U40 follow-up, [ADR 0223](../../../decisions/0223-an-unclaimed-question-persona-defaults-its-displayed-assignee-to-the-orgs-earliest-admin.md), request 04 statement #71) `RequestDecisionCard`'s `QuestionAssigneeRow` for a `planning_question` card — shown only on the one card the controller designated, defaulting the displayed assignee to the org's earliest admin when nothing is claimed. Both call the same `POST /api/dossiers/{id}/assignments` route; neither is a new permission, since an admin could already act on any gate via `isAdmin`. `#decisions` is read-only rows (title · For · About · age), and *Waiting on you* lists the items the viewer can click — `canAct`, the pop-up's own predicate, so the two never disagree (at most one under ADR 0222; a not-yet-live stage's item is never listed) — each opening its pop-up tab, beside the level-1 *Agree the scope* link (`yourTurn` — the PM holder or the admin, never the requester, matching the scope panel's buttons and the server's `_require_not_requester`). The card is always shown; with nothing clickable it says so (`copy.ts::WAITING_ON_YOU_NONE`, 2026-09-28, stream `frontend-ux`). An item in a stage after the live one reads `WAITING_REASON.notLiveYet(<stage>)` instead of the generic *earlier item* line. The server's ADR 0151 checks remain the authority; `canAct` only decides whether buttons render.

**Product is one five-step guided flow (unit U5, spec phase-b/43 `tasks/02`, [ADR 0145](../../../decisions/0145-product-is-one-five-step-guided-flow-a-derived-section-is-changed-by-a-note-the-model-reads.md) §1, built 2026-09-17 — supersedes unit U2's four-stage strip, [ADR 0134](../../../decisions/0134-the-product-location-shows-four-understanding-stages-each-with-one-next-action-and-a-human-review-entry-point.md) §1; §2/§3 still stand):**
*(Layout superseded 2026-09-18 by [ADR 0164](../../../decisions/0164-the-product-pages-layout-is-no-longer-pinned-to-a-vertical-step-list.md) and "Session 4 built" under § design system: the five steps are now the Setup view's stepper, not the whole page, and `StepList`/`.step-list` are gone. The step names, order, word states, the derivation, `manualOpen`, the per-step bodies, the notes, the inline sign-off and every contract below still hold.)*
the page **is** the stepper — one ordered `<ol className="step-list">` of five rows, `connect`
*Connect your repositories* → `read` *Read the code* → `answer` *Answer our questions* → `review`
*Review what we drafted* → `signoff` *Sign it off* — each showing an icon **and** its state in words
(never colour alone): **done**, **in progress**, **not started**, **blocked**, **failed**. `blocked`
means the step's inputs do not exist yet — never that an earlier step is merely unfinished; `review`
stays openable while `answer` still has open questions. Step state is **derived in the SPA** by the
pure `pages/understanding.ts::deriveUnderstandingStage` from reads that already exist (repo
connections, each connection's `GET …/onboarding`, `GET …/profile/completeness`,
`GET …/products/{id}/profile`, `GET /api/products/{id}/baseline`, `GET /api/approvals`, the org's
`repos.all_read` and `last_understood_at` off `GET …/runtime-config`): **no step field, route or
migration exists on the server, and none may be added** (spec Review Note 9). A step is never shown
done from an `auto` answer, an `observed` section, or an *opened* sign-off; a stale signature adds a
"needs re-signing" badge on `signoff` and never moves a step back ([ADR 0039](../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)).
The open row is the first neither `done` nor `blocked` (`journey.openStep`); a person may instead
open any non-blocked row by hand (`Product.tsx`'s `manualOpen` state), which shows that row's body —
today's reused components, unchanged: `connect` → `YourRepos`; `read` → `CodeChangedBanner` +
`ProductPartsTree`; `answer` → `ProductQuestions` (which owns the **one** `RerunUnderstanding`);
`review` → `ArchitectureDescription`, plus (unit U5 session C, spec phase-b/43 `tasks/03`, built
2026-09-17) the out-of-date banner and its own copy of the **same** `RerunUnderstanding` element when
the newest `answered_at` over every `answered`/`dismissed` `product_questions` row is later than
`last_understood_at` (`Product.tsx`'s own `draftStale`, computed from `allQuestions` — a second,
unfiltered read of `fetchProductQuestions(id, null)` alongside the open queue); `signoff` →
`SectionSignoffList` (unit U5 session C, VD11) — one row per drafted section, each with *Read it*
(opens `review` at that section, `openArc42Section` lifted out of `ArchitectureDescription` into
`Product()`), and either *Ask for sign-off*/*Re-sign* (no gate open), *Sign it off* + a reason field +
*Send back* (a gate is open, calling `approveApproval`/`rejectApproval` directly — not
`resolveDecision`, not `Approvals.tsx`), or "Waiting for …" when the caller is neither the assignee
nor an org admin (`waitingOnSomeoneElse`; since 2026-09-19 for every persona, matching the server's
ADR 0151 §2 owner-or-admin check — it had hidden the buttons for `sre_ops` alone, so a plain member
was shown buttons that returned `403`). An open gate's row also carries the shared
`components/SectionDelta.tsx` *What changed since it was last signed* panel, the same one the Inbox
card uses (ADR 0113). `signoff`'s own derived `action`
(`StepAction`) no longer renders — `SectionSignoffList` replaced it entirely, same as `answer`/
`review`. A `409` stale-on-arrival approve ([ADR 0047](../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md))
shows the server's message and an **Ask again** button (re-opens a fresh gate via
`openSectionRatification`, the same call `handleAskOne` already made) — never a silent retry. Each
step's own action (reused: `startGithubInstall` / `startOnboarding` / `reindexRepo`,
`isInstallUnfinished` exported from `ReposSection.tsx`) renders inside its own open body —
*Finish installing*, *Set up* or the local command, *Re-scan*, *Ask for sign-off* (opens every
drafted, unrequested section at once); a non-admin sees "An admin needs to …" instead of a disabled
button. Onboarding is polled while any connection is `queued` or `running`.

*(Layout superseded 2026-09-18 by "Session 4 built" under § design system: the name and admin-only Rename are the page header; the *More about your product* block is gone — connections and the rework tracker are the Connections tab, and the write-up link became the Full write-up tab.)*
**Product's page after unit U3 (spec phase-b/41 `tasks/05`, VD14, [ADR 0140](../../../decisions/0140-product-understanding-is-ai-led-a-short-hidden-list-of-must-know-facts-plus-clarifying-questions-with-options.md) §5 / [ADR 0141](../../../decisions/0141-product-shows-a-parts-tree-understanding-re-runs-on-a-click-or-a-new-repo-never-on-a-push.md) §1), unit U4 (spec phase-b/42, `tasks/02` + `tasks/03`, [ADR 0142](../../../decisions/0142-the-parts-tree-is-a-real-tree-breadth-first-folders-to-depth-3-per-node-confirmation-and-an-honest-empty-state.md), built 2026-09-16, spec closed) and unit U5** —
above the step list, the product's own name ([ADR 0146](../../../decisions/0146-the-product-name-is-its-own-fact-seeded-from-the-org-name-once-renamed-by-an-admin.md), VD14/VD15 — a fact separate from the org's, `product_profiles.name`,
seeded once from the org name at profile creation); an admin gets an inline **Rename** → text field
with *Save*/*Cancel* calling `PATCH /api/products/{product_id}` (`renameProduct` in `api.ts`) and
updating `profile` state so the heading and the parts tree root both show the new name without a
reload — a member reads the name only, `OrgSection.tsx` is untouched. Below it, the five-step list,
each step's body the reused component named above; after step 5, one collapsed `<details>`
**More about your product** holding `ImportPanel`, `ConnectionsBetweenParts`, `BenchmarkPanel` and
`ProductVisionLinks`, unchanged.

- **There are no questionnaire rows on Product.** `ProductProfilePanel.tsx` and `ProfileQuestion.tsx`
  are **deleted** (nothing else imported them), with their `.profile-*` CSS; Settings does not
  re-mount them. Per-category sign-off is neither created nor deleted (VD6 / Review Note 7).
- **Notes on §01/§03/§12 only** (`NoteBox`, unit U5 session C, VD6, spec phase-b/43 `tasks/03`, built
  2026-09-17): in `ArchitectureDescription`'s per-section row, exactly on those three sections — never
  §05/§11 (a hint sentence instead: "Changes when you re-label parts in step 2." / "Changes when a
  repository gains an incident write-up."), never `VisionSections.tsx`, never one product-wide box.
  Lists that section's active notes (text, who, when, **Withdraw** → `withdrawProductNote`) and a
  **Suggest a change** textarea (1–2000 characters, `maxLength` + a disabled *Save note* enforce it
  client-side) → `createProductNote`. Local busy/error state per box — a rejected save on one
  section's note never blanks the whole card. `ArchitectureDescription`'s own `openSection` moved from
  internal state to a controlled prop pair (`openSection`/`onToggleSection`, lifted into `Product()`
  as `openArc42Section`) so step 5's *Read it* can open step 4 at a specific section.
- **Parts tree** (`ProductPartsTree`, unit U4): a static product-name header above one
  **`react-arborist`** `<Tree>` (the SPA's first new runtime dependency since it was built — pinned
  `3.16.0` exact, no caret) whose top-level array is one node per connection (`owner/name`, host and
  any embedded credential dropped); folders nest by splitting `map_built.folders`' `path` on `/` (never
  by `depth === 1`/`depth === 2` — the report is three levels deep, VD1). A custom row renderer
  (`PartsTreeRow`) carries the chevron, the folder/repo name, a per-repo "*N* folders · *D* levels"
  header (plus "showing the first 800 of *N* folders" when `folders_truncated`), and the existing
  `PartLabel` select. **Three empty states** read from the raw `map_built` step, never from a `?? []`
  that would erase the distinction (VD6, Review Note 5): `folders` **absent** → "We haven't captured
  this repository's folders yet." + a **Re-read this repository** link into Settings; `folders: []` →
  "This repository has no sub-folders to label — label the whole repository above."; non-empty → the
  subtree. `all_read` no longer gates this component (VD7) — it renders for whatever repos are already
  read; the questions section below keeps its own `all_read` gate unchanged (Review Note 6).
  **Skip the parts tree** (unit U5, VD13, Review Note 9, spec phase-b/43 `tasks/02`): the first
  focusable element of the card, a `.skip-link` visually hidden until it has keyboard focus and
  visible when it does; activating it calls `onSkipTree` (`Product.tsx`), which moves real DOM focus
  — `stepRefs.current.answer?.focus()` — to step 3's own header button, never a scroll. Arrow-key-only
  row movement (roving tabindex) is **not** built — the filter box above stays the way to cut how many
  rows a keyboard user tabs through; VD8's per-row `<select>` stays an ordinary focusable control.
  **Chrome:** Expand all / Collapse all (`treeApi.openAll()`/`closeAll()`) and a filter box on folder
  path (`searchTerm` restricted to folder nodes — matching nodes keep their ancestors via
  `react-arborist`'s own default `searchMatch` behaviour, VD9). A change posts the **whole** `parts`
  value through the existing `POST /api/profile/answers` with `produced_by: "interview"` and
  **enqueues no job** — labels never reach indexing, `scan_root` or `build_map` (Review Note 1/3).
  **Keyboard:** `react-arborist`'s own container intercepts a bare `Tab` and jumps focus straight past
  the whole tree (`getFocusable` excludes everything inside it); a custom `renderRow`
  (`PartsTreeRowWrapper`) stops `Tab`'s propagation at the actually-focused row element so the
  browser's default in-row Tab order still reaches the row's own chevron, `<select>` and Confirm button
  — verified live: Tab into the tree focuses the first repo row, arrow keys move/expand, Tab (×2) from
  a folder row reaches its `<select>`, and changing it fires exactly one save (U3 `tasks/05` criterion
  9's keyboard-only promise carried forward, VD8).
- **Per-node confirm** (VD5, replacing U3's answer-level suggestion flag). Each `parts` **item** now
  carries its own `produced_by: "auto" | "human"` (absent reads as `auto`); a node whose item is
  `auto` shows its chip as "suggested" with its own small **Confirm** button. Confirming rewrites only
  that item to `"human"` and posts the whole value unchanged otherwise — still one answer row, one
  POST (Review Note 2). The answer row's own `produced_by` (what `loader.py`'s completeness reads)
  flips to `"human"`/`"interview"` as soon as *any* item is confirmed or hand-labelled, per ADR 0142
  §2 — confirming every suggestion is the natural full-completion flow, not a requirement to flip it.
  The tree-wide *Confirm suggested labels* button and the `suggested`-per-answer flag are **removed**.
- **The re-run control lives in "Questions for you", not in the banner** (2026-09-17, review finding
  D11). It was reachable from exactly one place — the button inside `CodeChangedBanner`, which renders
  only on `code_changed_since_understood`, a flag computed from `last_reindexed_at` vs
  `last_understood_at` and therefore **from code, never from answers**. A person could answer every
  question and find no control that applied them. `RerunUnderstanding` is now its own component,
  rendered by `ProductQuestions` in every non-error state and **unconditional for an admin**, with copy
  naming what it uses ("Uses your answers and the current code…"); a member still reads "An admin can
  re-run this." The banner keeps only its own statement and no button, so the two can never render two
  controls doing the same thing. `POST /api/products/{id}/understanding` is unchanged — this is which
  control calls it, not a new route. **A "your answers are newer than the last run" badge is
  deliberately not built**: it needs a new stored field (a K1 seam) — see the 2026-09-17 Step 0 entry
  in `docs/status/frontend-ux.md`.
- **Code-changed banner's button reports its own job** (unit U4 `tasks/03`, [ADR 0142](../../../decisions/0142-the-parts-tree-is-a-real-tree-breadth-first-folders-to-depth-3-per-node-confirmation-and-an-honest-empty-state.md)
  §6, built 2026-09-16; since 2026-09-17 this polling belongs to `RerunUnderstanding` above —
  unchanged in every other respect). `startUnderstanding` returns the full `jobs` row (`{job_id, status, ...}` —
  its TS type was corrected from a nonexistent `id` field in the same session); `handleRerunUnderstanding`
  keeps that `job_id` in state instead of discarding it. `api.ts` gains `fetchJob(jobId)` →
  `GET /api/jobs/{job_id}`; a `setInterval` (the same 2 s shape the onboarding-checklist poll already
  uses) polls it while status is `queued`/`running`, clearing on unmount or a terminal status. The
  button is disabled and reads **Queued…** then **Running…**; on `succeeded` it used to read **Done**
  (superseded 2026-09-18 by [ADR 0157](../../../decisions/0157-an-auto-proposal-never-overwrites-a-confirmed-answer-and-a-proposal-is-confirmable-in-the-ui.md)
  §5 — a terminal-state word on a control that starts a job, held until unmount, on the one step a
  person was trying to finish. The label is now always *Re-run understanding* outside
  `queued`/`running`, and the terminal state moved to a status line under the button:
  "Last run finished." / "The last run failed.") and
  `reloadJourney` runs exactly once, at that point; on `failed` it reads **Failed** and the job's
  `error` surfaces through the existing `actionError` banner. No backend change, no new route, no
  migration — **deliberately no checkpointing**: `_run_loop`/`derive_product_sections_from_inputs`
  still persist nothing until each finishes, so nothing finer than job status exists to poll (VD12,
  a separate future unit). A page reload mid-job loses the poll — the job id is not persisted, by
  design (VD11).
- **Questions for you** (`ProductQuestions`): one card per open question — the sentence as a
  `<legend>` over its radio group, *Other* with a text box, **Save**, *I don't know* · *Dismiss*, and
  a muted "from: *repo names*" line; ordered `new_repo`, `cross_repo`, `repo`. Questions and journey
  both refetch after every save, so answering the last one can advance the strip in the same breath.
  A member's `403` on a settings-changing question renders on the card and the question stays open
  (Review Note 5). An answer that comes back with a `warning` (ADR 0148 — typed text that landed on
  `"other"`) shows as one status line under the heading, "*question*" — *warning*, held by
  `ProductQuestions` (not the card, which unmounts when the answered question leaves the open queue)
  until the next answer.

  **Above** the open queue, the `auto` **proposal cards** ([ADR 0157](../../../decisions/0157-an-auto-proposal-never-overwrites-a-confirmed-answer-and-a-proposal-is-confirmable-in-the-ui.md)
  §3, 2026-09-18) — one per `autoProposalKeys(completeness, answers)` entry, i.e. an answer row whose
  `produced_by` is `'auto'` and whose field is still in `missing_required`, minus `parts` (the parts
  tree owns that one, ADR 0142 §2). Each card: the field's `label` from `GET /api/ontology` (never a
  second hardcoded map), the proposed value, and **Confirm** · **Change** · *I don't know*. All three
  POST the existing `POST /api/profile/answers` (`produced_by: "interview"` fixed client-side);
  *Change* opens the enum radio group built from the field's own `enum_values`/`option_labels` plus
  *Other* free text, or a text input for a `string` field. **No Dismiss** — on a question it is a
  question-row status change whose only profile effect is `unknown=True` (ADR 0155 §3), so here it
  would duplicate *I don't know*. A member's `403` on `cloud_provider` (write-through to
  `org_runtime_config`) renders on the card and the proposal stays, the way `QuestionCard` behaves.
  These cards render in **every** non-error state including "no open questions" — that state with
  unconfirmed proposals was the bug ADR 0157 fixes: the step read "3 to confirm" over a body that
  offered nothing to confirm, and no control in the SPA could finish the step. A failed ontology read
  still renders the cards, named by raw `field_key` with a free-text input, rather than hiding the
  blocker. `rerun` is rendered once, below both lists.

  Below the open queue, a second list (ADR 0155, 2026-09-18) shows every
  fact-bound question resolved "I don't know"/dismissed whose field is still in
  `unresolved_critical` — each with a yellow `badge-pending_approval` marker, tooltip "This affects
  *label* — it may not work as expected."
- **Critical-field warning banner** (`Product.tsx`, ADR 0155, 2026-09-18): a standing `.product-banner`
  section, visible whenever `completeness.unresolved_critical` is non-empty (not only at the moment
  of dismissal) — "Some features may not work as expected: *names*" (names from the ontology's
  `label`, fetched once via `GET /api/ontology` and looked up client-side, never hardcoded). Carries
  the free-text clarification box: a textarea + *Get suggestions* → `POST …/profile/clarify-critical`
  → a checklist of proposed `{label, value}` pairs → *Confirm* posts each accepted one through
  `POST /api/profile/answers` and reloads the journey. The same yellow marker (`badge-pending_approval`)
  appears a third time on the "Answer our questions" step badge (`understanding.ts::Stage.hasUnresolvedCritical`,
  set when `answerDone && unresolved_critical.length > 0` — the same "done, but…" shape as the
  existing `needsReSigning` flag, never a fifth `StageState`).
- **"Questions for you" tells its states apart** (2026-09-17, review finding D13; extended
  2026-09-17, review finding F-1). One sentence, *"Questions start once every repository is
  read."*, used to cover several distinguishable situations. Now, in order: a failed
  `GET …/questions` renders `ErrorState` (never "No open questions."); a failed
  `GET …/runtime-config` renders "We couldn't check which repositories are read" (never a `0 of 0`
  count derived from the read that failed); `!all_read` renders "*read* of *declared* repositories
  read — questions start once every repository is read." plus a link into Settings; read with
  `last_understood_at` null and no interview-moment question ever answered renders "Every
  repository is read — we haven't worked out any questions yet." plus the re-run control; read
  with `last_understood_at` still null but at least one `new_repo`/`cross_repo`/`repo` question
  `answered`/`dismissed` (`hasAnsweredAny`, derived from the `status: null` `allQuestions` fetch
  `Product.tsx` already holds for `draftStale`) renders "Every question is answered —
  understanding hasn't been worked out from them yet." plus the re-run control — the case a person
  hits right after finishing the interview, before a derivation run; read with a `last_understood_at`
  and an empty queue renders "Read and understood — no open questions." plus the re-run control.
  **A run that never happened and a run that failed deliberately still share wording** — nothing
  stored tells those two apart, and the honest sentence and the useful control are the same either
  way. All inputs (`repos`, `last_understood_at`, `allQuestions`) already ride on payloads
  `Product.tsx` fetches for other reasons: no new field, no new route.
- **Every panel that can render empty can render broken** (2026-09-17, review finding D1). `Product.tsx`
  discarded **eight** fetch rejections, four of which became a confident, wrong statement ("No open
  questions.", "No repository is connected yet." with a *Connect a repository* button on an org with
  repos connected, the whole "Your repos" card vanishing, the architecture description spinning
  forever). Each read now keeps its own error state, rendered by the panel that owns it — the three-way
  `error ? … : !rows ? <Loading/> : …` shape `ArchitectureDescription` already used — and the stage
  strip, which is derived from eight reads at once, carries a line saying when any of them failed
  rather than deriving a stage from what did load. `ensureOrgProductProfile`'s failure is the page's
  own (without a product id nothing downstream is even requested) and feeds the architecture
  description so it cannot spin. **Two rejections stay swallowed, deliberately:** `fetchProductBlocks`
  (only shrinks the import panel's merge-target list, which falls back to the same state) and
  `fetchOrgMembers` (renders user ids instead of names) — degraded, never a false statement.
- **A parts-tree save reports in the parts card** (2026-09-17, finding D8). `actionError` renders under
  `PageHeader`, four cards above a tree that scrolls in its own 480 px box, so a `403`/`422` on a label
  change was never seen. `handleSaveParts` now throws and `ProductPartsTree` catches it, rendering the
  error in its own card (the shape `QuestionCard` already used), and the disabled state is scoped to
  the single row being saved instead of the whole tree. *Expand all* / *Collapse all* are no longer
  gated on the save flag (finding D9) — they are view operations. A filter matching nothing renders
  *No folders match "term"* rather than an empty box (finding D6), from the same predicate
  `react-arborist`'s `searchMatch` uses, named once as `folderMatches` so the two cannot disagree.
- **A repo whose checklist could not be read is its own state** (2026-09-17, finding D5). Such a repo
  landed in **none** of `deriveUnderstandingStage`'s `succeeded`/`inFlight`/`failed`/`neverRun` buckets
  (`neverRun` requires `checklist != null`), so Scanned fell through to `current` / "Not read yet" and
  the next action to `none` — no button, no reason, indefinitely. `understanding.ts` takes a
  `checklistErrors` map (still pure — already-fetched data, it fetches nothing) and derives a fifth
  bucket: Scanned reads `failed` with "we couldn't check *N* repositories" and the next action is a
  new `retry_checklist` kind, which re-reads the checklists. The parts tree gives the same repo a
  "We couldn't check this repository — reload to try again." leaf instead of "not read yet".
- **While `!all_read`** the tree and the question queue each render one sentence instead.
- `deriveUnderstandingStage` is now passed a real `openQuestionCount` (it has accepted one since
  `tasks/03`), and the *Confirmed* stage needs every question closed (ADR 0140 §5).
- The Import panel's precondition moved with the data: a confirmed **`parts`** answer, not
  `repositories` (VD5) — the old check would never have matched a v3 profile again.
Two rules from the pre-U3 question-answering panel still hold on today's question cards: an enum's
stored value is shown through `copy.ts::optionLabel`, which reads an ontology field's own
`option_labels` when the field carries one, falling back to `copy.ts::OPTION_LABEL`, then to the raw
stored value (`copy.ts:400`); and a `writes_through_to == "org_runtime_config"` question is read-only
for members with "An admin answers this one." (see the "no questionnaire rows" bullet above).

**Sign-offs, import, and the roster (`tasks/06`, ADR 0134 §2/§3/§5, VD7/VD8/VD10/VD11):** each
architecture-description row (`ArchitectureDescription` in `Product.tsx`) carries its own action —
*Ask for sign-off* on an `observed` section with no open gate, *Re-sign* on a stale one (the same
`openSectionRatification(sectionId, persona)` call, reusing the exported
`SECTION_OWNERSHIP` persona table (in `pages/product/sectionOwnership.ts` since 2026-09-18) so the section↔persona mapping is never duplicated), or "Waiting for
<assignee>" once a gate is open — read from `understanding.ts`'s own exported `openSectionGates` map,
never a second scan of `approvals`. Since 2026-09-19 the wording follows the server's own answer,
`patch_data.assignee_is_substitute` (`map/04`): "Waiting for <name> (<Persona>)" for the persona's
slot holder, "Waiting for <name>, standing in for <Persona>" only for the admin covering an empty
slot, plain "Waiting for <name>" on an older row with no flag (`sections.tsx::waitingForText`, strings
in `copy.ts` `SECTION_RATIFICATION`). An org admin who is not the assignee also sees *You can sign
this as an org admin*, which opens step 5 (ADR 0151 §2). The Inbox card's *standing in* marker reads
the same flag. It was once computed as "any persona but `sre_ops`", which called a Product-manager
slot holder a substitute. **A new
`ImportPanel`** calls `POST /api/products/{id}/import` (admin-only on the server, 403 otherwise;
synchronous — no job, no polling) once the `repositories` answer is confirmed; a conflict response
renders one row per `block_key`/`seam_key` with the server's own `options` in plain words (*Keep
what's there* / *Use the new one* / *Combine them* / *Keep both as separate parts*) and **Continue**
re-posts with `resolutions`. Hidden once this admin's own visit has completed one import — never
re-derived from whether any block already exists, which a conflict's own non-conflicting repos can
create mid-run. **A new `BlocksAndSeams`** reads `GET …/blocks`, `GET …/seams`, `GET …/realizations`
(all pre-existing routes, unit D8) read-only, hidden entirely while there are no blocks. One honesty
line under the architecture description — "Other sections are not drafted automatically yet." — is
the whole of VD11; no documentation-mirror or wiki card, matching phase-b/39 Review Note 4.

**Inbox (`Approvals.tsx`) — three changes from unit U2:** `?type=<approval type>` filters the rendered
list (a **display** filter over what `GET /api/approvals` already returned — no query param was added
to the route), with a "Showing … only · Show everything" line; Product's *Sign the profile* links to
`/approvals?type=profile_ratification`. The card's "Run …" reference now renders **only when
`run_id` is set**: every `profile_ratification` and `section_ratification` has `run_id` NULL (a row,
not a run, is the subject), and reading `.slice` off that null threw out of `ApprovalCard` and
blanked the whole Inbox — a pre-existing crash on exactly the rows U2 sends a signer to. And a
`section_ratification` card's meta line carries the same substitute-persona note as Product (`tasks/06`).

*(Superseded 2026-09-19 by ADR 0165: the repository panel is `pages/product/Repositories.tsx` on Product's Repositories tab; Settings has no repositories page.)* `Settings → Connected repos` (`ReposSection.tsx`) no longer
renders the product profile, architecture description or rework tracker — those three panels moved
to Product. **Since unit U3 (ADR 0139 §1, spec phase-b/41 `tasks/01`, 2026-09-16, superseding the U1
`tasks/02` single-table layout below), it is exactly two `<section>`s, each its own `<h2>`, and
nothing about what the product *is* appears here:**
- **"Your repositories"** — while `expected_repo_count` is `null`, shows only the declare-count
  input (admin; a member sees "An admin sets this.") via `PUT .../expected-repo-count`. Once set:
  "*connected* of *declared* connected" followed, **for an admin only**, by *Change how many
  repositories make up your product*, which reveals the same `DeclareRepoCount` form pre-filled with
  the current value plus a *Cancel* (2026-09-17, review finding D2 — the form used to render **only**
  while the value was `null`, so an over-declaration could never be corrected and `repos_readiness`'s
  `all_read` (`connected >= declared`) gated Product's "Questions for you" permanently. [ADR 0139](../../../decisions/0139-settings-repos-is-declare-connect-and-read-the-admin-states-how-many-repos-make-the-product.md)
  already says the count is "editable by an admin at any time", so this restores the decided
  behaviour — no new route, no store change, both backends were already upserts). An invalid entry
  ("1.5", a pasted space) now says *"Enter a whole number of repositories — 1 or more."* instead of a
  bare `return` that made *Save* do nothing at all (finding D3). Then `ConnectRepoForm` (mounts
  directly with zero repos, else behind "Connect another repo" — U1 VD7, unchanged), and a warning line — "A connected repository
  can't be edited. To change it, remove it and add it again — this clears everything learned from
  it." When `repos.all_read` (from `GET .../runtime-config`, VD2), a banner replaces nothing but adds
  "All *N* repositories are read. **Go to Product to answer questions →**" (`Link` to
  `/orgs/:orgId/product?tab=setup&step=answer` since 2026-09-18).
- **"Reached and read"** — one row per repo: Repository, **Reachable** (from
  `checklist.steps.repo_reachable`: "Yes" / "No" + `step.error`, or "not checked yet"), **Read**
  (`checklist.status` → "not yet"/"waiting to start"/"reading…"/"read *time ago*"/"failed" + a "Why"
  `<details>`), then *Set up*/*Re-read* (`handleStart()`, unchanged) and *Remove*. *Remove* expands an
  inline confirm naming the exact repo ("Remove https://…") and repeating the same warning line
  verbatim, with *Cancel* — never `window.confirm` (native dialogs can't be grepped or screenshotted,
  and the spec's evaluation criteria check for the rendered text). The row's own `<details>` **"More"**
  now holds the *whole* `OnboardingPanel` (the Needed/Extras checklist split, the local command +
  token mint, project notes) — none of it renders by default any more.
- (U1 `tasks/02`'s single-table layout is superseded — ADR 0129 as narrowed by ADR 0139.)
  `isInstallUnfinished` (still exported, still shared with `understanding.ts`) and
  `useOnboardingChecklist`/`OnboardingPanel.tsx` are unchanged underneath; only where their output
  renders moved.

**Customer help pages — ✅ built, code lane 2026-09-12.** `/app/help` (redirects to
`/app/help/getting-started`) and `/app/help/:slug` are the **only routes deliberately outside the
`/orgs/:orgId` shell**: help carries no org-scoped data, needs no persona/role, and must open for an
org that has connected nothing yet — which is exactly the state of a user who goes looking for it.
An unknown slug falls back to the first page rather than 404ing. Content comes from the bundle, not
an API call: `scripts/render_help_docs.py` renders the four customer pages under `docs/help/` —
slug `getting-started` (`connect-your-repo-and-cloud.md`), `roles-and-reviews` (`roles-and-reviews.md`,
nav "Working on a request"), `claude-code` (`local-setup-and-integration-qa.md`, nav "Using Claude
Code") and `onboarding` (`onboarding.md`, nav "Security & cloud reference") — into the generated
module `agent_monitoring/frontend/src/helpContent.generated.ts`, which `pages/Help.tsx` imports.
Slugs never change once published (bookmarks); nav labels may. **The markdown is the only authored
copy** — no prose is retyped into a `.tsx`. Since 2026-09-30 `docs/help/` holds only published pages:
the three cloud field records and the GCP propagation note moved to `docs/archive/help/`, the
connector playbook to `docs/roadmap/`. `Markdown.tsx` gained one additive, opt-in prop (`headingIds`) so
in-page `#…` links have anchors to land on; `skipHtml`, the absence of `rehype-raw`, and
images-as-links are **unchanged**, and `Help.tsx` keeps `target="_blank"` for every external link,
intercepting clicks only for `/app/help/…` and `#…` hrefs.

**Theme (2026-09-09):** **light is the default**; dark is the opt-in, stored as
`localStorage["vyomgrid-theme-v2"]` and applied at parse time by an inline `<script>` in
`index.html` (not `main.tsx`, which no longer touches the theme — one bootstrap, no flash).
`:root` carries the light palette and `:root[data-theme="dark"]` the dark override, because
`Nav.tsx` *deletes* the attribute for the default theme. The key is versioned: the previous
`vyomgrid-theme` was written on every mount rather than only on toggle, so every existing user
had a `"dark"` value whether or not they chose it — persisting now happens only in the toggle's
own handler. Inter is **self-hosted** (`src/assets/inter-*.woff2`, one variable file per subset,
`@font-face` at the top of `index.css`): `--font-sans` had named Inter since the design system
was written while no font was ever loaded, so the app had always rendered in the system UI font.
No Google Fonts CDN — the hosted app must not phone out on a cold load. This supersedes the
2026-08-26 dark-default entry in `docs/status/backend-ui.md`, which stands as history.

**Theme — the third state (2026-09-18, visual system upgrade session 1):** the preference is now
**light｜dark｜system**, and `system` is the default. The key still holds only a deliberate choice,
so `system` is expressed by **removing** `vyomgrid-theme-v2` rather than by writing a third value —
which is what keeps the pre-paint script in `index.html` a single boolean test. An absent key now
resolves through `window.matchMedia("(prefers-color-scheme: dark)")` instead of always to light, so
a viewer whose OS is dark gets dark on first load; this supersedes the light-by-default position in
the paragraph above, which stands as history. `Nav.tsx` cycles light → dark → system, labels the
button with the state it is in *and* what the click does (the icon alone cannot carry three
states), and subscribes to the media query while in `system` so an OS flip re-themes an open tab.
jsdom ships no `matchMedia`, so `src/test/setup.ts` polyfills it — the shell throws on mount
without it.

**Design system — current description (2026-09-19; the ADR 0162 redesign plan is complete).** One description of what is true now; the session-by-session paragraphs after the *History* line below keep the reasoning and are superseded wherever they disagree with this block.

- **Stack.** React + Vite, Tailwind v4 utilities, shadcn/ui-style components on Radix (`react-tabs`, `react-dropdown-menu`, `react-tooltip`, `react-avatar`, `react-slot`, `react-dialog`), `lucide-react`, `class-variance-authority`. No component library beyond that; a new Radix package needs a named reason in the diary (ADR 0162 §3).
- **Tokens.** `src/tokens.css` (unlayered) is the one token file: Inter `@font-face`, the space/type/radius/leading/motion scale, the light palette on `:root` and the dark one on `:root[data-theme="dark"]`, selection, scrollbars, reduced-motion. `src/styles.css` is `@layer theme, base, components, utilities`: Tailwind theme, **preflight in `base`**, an `@theme inline` block exposing the palette as utilities (`bg-surface`, `text-muted`, `border-border`, `text-success`…) and an `@theme` block restating the scale (`--text-sm 13px`, `--radius-sm 8px`, `--leading-normal 1.55`), the `rail:` variant, the keyframes, a short `@layer base` block of document element rules (links, inline `code`, `kbd`, `h2`/`h3`, plain tables, the global `:focus-visible` ring, the pointer on live buttons) and `.prose-agent`. There is no other stylesheet; `index.css` is gone.
- **Components.** `src/components/ui/`: `button` (default/success/secondary/ghost/danger/link × sm/default/lg/icon, `loading`), `badge` (six tones, always a word), `avatar`, `tabs`, `switch`, `tooltip`, `dropdown-menu`, `dialog`, `brand-mark`, `skeleton`, `disclosure`. `StatusBadge` maps a status word to a `Badge` tone. Shared card pieces live in `components/card-parts.tsx` (`PROSE`, `INPUT`, `Clamped`, `Reveal`, headings). Agents keep one icon and tint everywhere (`agentIdentity.tsx`).
- **Card anatomy** (Inbox card, Feature page, Home rows): content first, at most one explanatory sentence, one primary action, the rest behind *Send back* / the ⋯ menu; long agent text is clipped by `Clamped` with a mask fade and a *Show all* toggle that carries `aria-expanded`. A state is never colour alone.
- **Prose.** Agent-written markdown renders through `Markdown.tsx` into `.prose-agent` — the single stylesheet for headings, lists, quotes, code and tables. `skipHtml`, images-as-links and new-tab links are unchanged (ADR 0113); card wrappers step the headings down with `PROSE`.
- **Overlays.** `ConfirmDialog`, `RaiseRequestModal`, `CommandPalette` and the phone menu are Radix Dialogs (`ui/dialog.tsx`: focus trap, Escape, `aria-modal`, a labelled title; placements centre / top / left sheet). The palette keeps ⌘K and moves with the arrow keys. `Toast` is a polite live region restyled in place.
- **Shell.** `components/AppShell.tsx` is the one signed-in shell: *Skip to content* (first focusable) → `Nav` → `<main id="main">` → the palette and raise-a-request overlays; `App.tsx` and the story harness both render it. Four locations plus Settings/Help, same for every member (ADR 0018/0037).
- **Phone shell.** Below 768 px the sidebar is a `<header>` bar whose menu button opens the same links, same order and badge, as a left sheet; 768–860 px keeps the icon rail (`rail:` variant); at full width it is the 240 px sidebar. Product and Settings tab bars wrap instead of scrolling; the parts tree keeps its fixed 30 px rows (react-arborist).
- **Admin-only controls.** Config controls are hidden or replaced by words for a member, and the server refuses a member's write. The Agents on/off switch is admin-only in the UI ([ADR 0166](../../../decisions/0166-turning-an-agent-on-or-off-is-org-configuration-so-it-is-admin-only.md)); the matching server check is still queued in `status/backlog.md`, so that one gate is cosmetic today.
- **Accessibility.** Landmarks (`<header>` on the phone bar, `<nav>`, `<main>`), skip link, `aria-live="polite"` on toasts and the async Home/Activity sections and the Product job status lines, `aria-expanded` on disclosures and *Show all*, `aria-label` on icon-only buttons, Radix arrow-key roving on tabs and menus. Text pairs measured ≥ 4.5:1 in both themes (light status tones darkened in session 6a).
- **Tests.** vitest (`npx vitest run`, 60 tests / 8 files) covers behaviour; `npm run test:visual` (Playwright, `src/test/visual/ui.pw.ts` against the story harness `story.tsx`, time frozen, viewport tall, not `fullPage`) holds 21 baselines: the Inbox and eight views in both themes, plus shell + Inbox at 390 px. Real-backend verification recipe: scratch `AGENT_MONITORING_DB_PATH`, dummy OIDC env + a 32-byte session secret, cookies minted with `auth.create_session_token` (session **and** csrf), `agent-cli serve` + `npx vite`, `AGENT_ORCHESTRATOR_MAX_WORKERS=0`.

**History — how the design system was built (kept for its reasoning; the block above is current).** The paragraphs below are dated build records. Where they name `index.css`, `.btn`/`.card`/`.md`, `legacy-ui.tsx`, "preflight off" or the `legacy` layer, those no longer exist — see the description above. The session diaries in `status/frontend-ux.md` hold the signals.

**Design system — the size scale and the shared primitives (2026-09-10, unit A6 session 1):**
type, spacing and radius are CSS custom properties defined **once on a bare `:root`**, ahead of
both palettes and independent of them — a 13px label is 13px in either theme, so these have no
business in a theme block (`--radius-*` and the font stacks previously sat in the light block and
reached dark only by accident of `:root` matching everywhere). The ladder is `--space-1..9`
(2/4/8/12/16/20/24/32/48px), `--text-xs..--text-3xl` (12/13/14/15/17/20/24/30px), `--radius-sm｜
--radius｜--radius-lg｜--radius-xl｜--radius-pill` (8/10/14/20/999px), plus `--leading-*`,
`--tracking-*` and the motion pair `--dur-fast｜--dur-base` with `--ease-out｜--ease-spring`.

**Retuned 2026-09-18 (visual system upgrade, session 1).** The ladder was previously *derived from
the literals `index.css` already used*, ranked by frequency, with off-ladder values left alone on
the grounds that snapping them would be a visual change rather than a refactor. That was right for
a refactor and wrong as a permanent position: it faithfully reproduced a broken hierarchy in which
body text was 14px and `h3` was **13px**, so a heading rendered smaller than the paragraph beneath
it. The ladder above is now a real scale and the element rules sit on it — `h1` 24px, `h2` 17px,
`h3` 15px, body 14px. Spacing is a 4px grid from `--space-3` up, with 2px/4px kept as hairline
rungs so component-internal padding did not have to double. Surfaces are a five-step ladder
(`--bg`, `--surface-sunken`, `--surface`, `--surface-raised`, `--surface-overlay`) separating by
shadow in light and by **lightness** in dark; `--bg-raised`/`--surface-2`/`--surface-3` remain as
aliases onto it because ~2,400 lines still name them. The accent is indigo-violet (`#5b4bd6` light,
`#a5a0ff` dark); the former teal survives as the brand gradient's second stop. Every foreground/
background pair in both palettes is **≥4.5:1** — the light `--green` moved to `#0b8253` because the
proposed `#0d8f5b` measured 4.12:1 as `.btn-success`'s background. A global
`@media (prefers-reduced-motion: reduce)` block now exists; there was none before. `src/components/ui.tsx` carries the primitives that wrap the existing class hooks —
`Button` (`.btn` + variant/size), `Card` (`.card`, passing `id` through because cards are
`#run-<id>` deep-link anchors), `Field` (generates the id and hands it to the caller, so the
`<label htmlFor>` binding cannot be forgotten), `Disclosure` and `Chip` — alongside the existing
`BrandMark`/`PageHeader`/`SkeletonRows`. Two class hooks were renamed into the primitives, each
having had exactly one caller: `.decision-field` → `.field`, `.age-band` → `.chip` (its three
`age-band-*` tone modifiers stay, passed through by `Approvals.tsx`). **`Disclosure`'s `open` is a
plain boolean that every caller passes as a literal and must never derive from role, persona slot
or permission** — [ADR 0018](../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)
and [ADR 0037](../../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)
want one shell rendering the same content in the same default state for every member. Migrated so
far: `Approvals.tsx` and `DecisionActions.tsx` only; the rest of the SPA still hand-assembles its
markup and carries ~107 inline `style={{}}` (sessions 2–3).

**Direction changed 2026-09-18 — not built yet.** [ADR 0162](../../../decisions/0162-the-ui-explains-itself-content-first-one-primary-action-no-text-doing-the-layouts-job.md)
replaces the "same screens, same words" upgrade above with a redesign. Layout and wording are free;
the six presentation principles are the standard; the stack moves to Tailwind v4 + shadcn/ui
(Radix), with the tokens above mapped into Tailwind's theme and preflight off until `index.css` is
gone. [ADR 0163](../../../decisions/0163-home-is-the-landing-location-what-needs-you-what-is-running-what-was-found.md)
adds a Home landing location, and
[ADR 0164](../../../decisions/0164-the-product-pages-layout-is-no-longer-pinned-to-a-vertical-step-list.md)
unpins Product's vertical step list.

**Session 1 built (2026-09-18) — the foundation, the shell and the Inbox card.**
- **Stylesheet entry is `src/styles.css`** (imported by `main.tsx` and the visual story), not
  `index.css`. It declares `@layer legacy, theme, base, components, utilities` and imports
  `index.css` into `legacy`, the lowest layer, so a Tailwind utility beats any legacy element rule
  without `!important`. Unmigrated screens use no utilities and render as before.
  - **Preflight is not imported.** New components set every property a browser gives a
    `<button>`/`<h3>`/`<p>` by default.
  - `@theme inline` maps the index.css tokens to Tailwind colours (`bg-surface`, `text-muted`,
    `bg-accent`, `text-success`, `border-border`, …). A second `@theme` block resets and restates
    Tailwind's colliding namespaces (`--text-*`, `--radius-*`, `--leading-*`, `--tracking-*`,
    `--ease-*`, `--font-*`) with the legacy values, because Tailwind's theme layer sits above
    `legacy` and would otherwise resize unmigrated screens. `dark:` keys off `[data-theme="dark"]`.
- **shadcn components live in `src/components/ui/`** (`button`, `badge`, `tooltip`,
  `dropdown-menu`, `avatar`), plus `cn()` in `src/lib/utils.ts` and an `@/` → `src/` alias in
  `vite.config.ts`, `vitest.config.ts` and `tsconfig.json`.
  - The old primitives file is renamed `components/legacy-ui.tsx`; its 17 importers are repointed,
    and nothing else about it changed.
  - `Tooltip` carries its own Radix provider, so no tree needs a wrapper.
  - `Badge` always renders a word; colour is reinforcement (ADR 0145).
- **`Nav.tsx`**:
  - same seven links, order and badge;
  - *New request* is a real primary button;
  - Search is a field-shaped button;
  - Settings and Help are pinned to the bottom;
  - the org picker stays a native `<select>` (label *Switch organization*);
  - the account menu (avatar) holds the theme choice (light｜dark｜system, chosen directly
    rather than cycled — same storage rule) and *Sign out*.
- **The Inbox card (`Approvals.tsx`).** Order: header (title, who it is for, age, badges) →
  the artifact, inline → *What changed since it was last signed* → background reveals →
  comments → a sticky decision bar.
  - A `section_ratification` card holds its approve verbs back until the version check has settled
    (section text loaded, or the product id or text failed to load): *Checking the section is still
    the version you were asked to sign…* in their place, then either the verbs or the version notice
    with *Ask again on Product*, so Approve never appears and then vanishes (2026-09-19). A failed load
    still leaves signing open, since the server is the real check.
  - *What changed since it was last signed* is `components/SectionDelta.tsx`, shared with Product's
    step 5. It loads on first open. A `404` reads "has not been signed before, so there is nothing to
    compare"; any other failure is said inline and never blocks deciding.
  - A `section_ratification` card shows the section text **always**, clipped with *Show all*,
    including when the request has moved on and when it supersedes an earlier one. Before, both
    cases hid or demoted the text.
  - The primary verb is labelled per type from `APPROVE_LABEL`. Unknown types fall back to
    *Approve*, never *Approve & merge*: that fallback had offered to merge on section, profile and
    policy sign-offs.
  - When the section has moved on (`ratificationVersionMismatch`), `DecisionActions`'
    `approveUnavailable` removes both approve verbs and shows one line plus *Ask again on Product*.
  - *Raise urgency* moved from an always-open input into the ⋯ menu (`onRaiseUrgency`).
- **`DecisionActions`**: primary verb + *Send back* + ⋯ (approve with a note, not right now,
  another attempt, mark as urgent, close for good). This supersedes the two layout paragraphs
  below.
  - A verb that needs words opens one composer whose confirm stays disabled until they exist.
  - The recycle composer replaces the `ConfirmDialog`: its confirm button is the confirmation.
  - `approveBlockedHint` explains a disabled approve in a tooltip.
  - Same six wire values, same routes, same `answers`/`conditions`/`reason` payloads. A plain
    *Approve* no longer sends a reason; *Approve with a note* carries words.
- **`RecommendationsBlock`** is one *Comment*/*n comments* button that opens the thread and an
  input. Its root class is `.recommendations`; `.dossier-recommendations` and
  `.recommendation-body` stay only for `Dossier.tsx`'s own hand-off list. *(Superseded by session 2:
  both classes are deleted.)*
- **`ErrorState`**: the generic failure and the CSRF *Action failed* state both offer a *Reload*
  button.
- **Deleted from `index.css`:** every `.decision-*` rule, `.approval-card` and
  `.approval-card-header`.
- **Not yet migrated:** every other screen, and the per-type bodies inside the Inbox card
  (session 2). `Dossier.tsx` renders the new `DecisionActions` inside its old layout.
  *(Superseded by session 2 below: the type bodies and `Dossier.tsx` are migrated.)*

**Session 2 built (2026-09-18) — the Inbox list, every approval body, and the Feature page.**
- **Shared card parts, `src/components/card-parts.tsx`:** `PROSE`, `Clamped` and `Reveal` moved
  out of `Approvals.tsx`, plus `SubHeading` (a small uppercase label over one part of a body) and
  `RawJson` (the one *Raw data* view). `Reveal` always starts closed, for every viewer.
- **`PipelineStages.tsx` exports `StageStrip`**: steps with an icon *and* a word each
  (Done｜In progress｜Failed｜Not run｜Not yet), joined by a rule on wide screens and wrapping on
  narrow ones. `PipelineStages` maps a run's stages into it. The link rule changed:
  - a *failed* stage no longer links to the Inbox;
  - when `RunDetail` passes `waitingOnDecision` (`run.status === "pending_approval"`), the last
    reached stage reads *Waiting for a decision* and links to
    `/orgs/:org/approvals#run-<id>`. The old link also lacked the org prefix.
  - `.pipeline-row`/`.pipeline-stage*` are deleted from `index.css`.
- **The Inbox list (`Approvals`):**
  - a plain `h1` with no description;
  - the status tabs are a Tailwind button group with `aria-pressed` (same four labels);
  - a summary strip on *Pending*/*All* counts, from the list already loaded: waiting, urgent,
    waiting 7+ days, and assigned to you (`assigned_to === identity.user_id`);
  - `?type=` is unchanged, shown as a *Showing … only* badge plus *Show everything*;
  - the empty state is *All clear* plus one line, with *Show everything* as the next step under a
    type filter.
  - `PageHeader`, `EmptyState` and the `.segmented` CSS are gone from this page.
- **Card header (all types):**
  - a PR is a *View pull request ↗* link in the meta line, never the raw URL;
  - no assignee reads *unassigned*, with a tooltip saying an org admin can decide;
  - `standingIn` also covers `cloud_change.assignee_is_substitute`;
  - a planning question's round (>1) is a badge;
  - a resolved card never prints the decision enum (`RESOLVED_LABEL` gained `hold`; anything else
    falls back to *Closed*);
  - on narrow screens the badges wrap under the title and the type icon is hidden.
- **Type bodies**, each with content first, at most one explanatory sentence, and raw data behind
  `Reveal`:
  - *code fix*: explanation, then the diff.
  - *plan*: the summary leads, then *Asked for*, then the plan inside `Clamped`. The "nothing builds
    here" sentence is a tooltip on the title. Repository root and task file sit behind *Build
    notes*.
  - *cloud change*: summary, then a risk `Badge` with its word, then under `SubHeading`s: Why,
    Commands (the "we never run these" line is a tooltip), Checks, Infrastructure change,
    Rollback, and Verification (a badge with icon). Raw data is behind a reveal.
  - *shared-interface change*: one lead line, one compact warning when the list may be
    incomplete, a *What depends on it* list with evidence badges, and a tooltip for who was told.
  - *drift check* (old rows only — none open since ADR 0250): one sentence and two humanised lists (*Predicted* / *Actually touched*). The
    classification is a badge. `target_type:target_key` is never printed.
  - *planning question*: the three-verb paragraph is gone. Each question is a block with option
    chips (`Button sm secondary`, *Recommended* badge) above its textarea.
  - *security review*: one sentence.
  - *UI review*: screens, then wording, with files behind a reveal. The approve/reject paragraph
    and the "nobody assigned" line are gone.
- **Deleted from `index.css`:** `.planning-question*`, `.approval-card-meta`, `.risk-*`,
  `.verification-*`, `.segmented`, `.dossier-recommendations`, `.recommendation-body`.
  `.approval-actions` stays (SessionDetail).
- **`copy.ts`:** `PLAN_READY.explainer`, `CLOUD_CHANGE.{neverRun,iacHeading,rawProposalSummary}`,
  `PACKET_CONTENTS.{unknownType,rawPayloadSummary,noSummaryProduced}` and
  `UI_REVIEW.{screensNone,pathsSummary,captureFailed}` were shortened and lost *packet*, *payload*
  and *technical detail*.
- **`PacketContents`:** `objectLine` humanises keys, headings are `SubHeading`s, raw data is behind
  `Reveal`, and the `repo_handoff` labels read *Parts it touches* / *Shared interfaces*.
- **`Dossier.tsx` (the Feature page), top to bottom.** This supersedes the layout described in
  the *Feature Dossier UI* paragraphs below; their API wiring still holds.
  - A back link to Settings.
  - The title from the first line of `request_text`, a status badge (*In progress*/*Closed*),
    kind, dates and *View pull request ↗*.
  - A `StageStrip`, derived client-side: Request → Scope agreed → Sign-offs n/5 → Built → Closed.
    **Since phase-b/58 (ADR 0187):** that strip renders only for grandfathered and closed requests — a
    sequenced open request shows the sequence strip alone. The header links *Run details* and *Session
    transcript* (each only when its id exists). Each section card now renders its artifact before any
    control: §12/§11 the product baseline text (`section_artifacts`) led by an open-by-default
    "what changed since last signed" diff (never gates), §10 one block per PR link — `section_artifacts["10"].builds` read **live first**, the gate's
    saved `patch_data.build_evidence` only when there is none (2026-09-30, ADR 0216 correction (c)) — each
    with its PR, full report (collapsed behind "Show all", never truncated) + run link, and a plain-words
    note when no test plan was drafted because the spec is unsigned, §03 the spec packet; every empty state names its actor and links its producer or
    says why there is none. **Unit U17 (ADR 0200/0201, 2026-09-23):** §10 also renders the QE agent's
    drafted `patch_data.test_plan` — a plain panel (`TEST_PLAN.panelLabel`) listing `plain_summary`,
    `coverage_notes` and each case (name/description/source), read the same way as `build_evidence`
    and never persona-branched (ADR 0113 §4's one-card rule); a `test_plan_error` renders as a plain
    `Test plan NOT drafted: …` note instead of the panel; neither present yet renders a stated "none
    drafted" fallback. Four render groups total for §10 now: build evidence, test plan, test-plan
    error, and the "not yet" fallbacks. `Approvals.tsx`'s `test_coverage` card renders the identical
    shape off the same `patch_data` keys. **Unit U21 (ADR 0208, spec phase-b/71 `tasks/01`,
    2026-09-24, SPA only, no store change):** §11 now shows three layers instead of one —
    `BaselineArtifact` (product incidents, unchanged) plus two new `FeatureRiskLayer` blocks read
    client-side from data the page already fetches: the spec-writing layer from the newest
    non-superseded `feature_spec` packet's `payload_json.risks`, the after-build layer from the
    newest `feature_brief.appends` entry with `gate === "test_coverage"` carrying `risks`. Neither
    is a new route — `FEATURE_RISK` shape `{risk, why, source}` (`types.ts`), copy in
    `FEATURE_RISKS`. §12 keeps the single `BaselineArtifact`-or-empty rendering, with its wrong
    "an org admin re-runs understanding" text replaced by `BUSINESS_TERMS_EMPTY`. The VD6
    read-only `feature_risks` field was not needed — both sources were already on the page's
    fetched data. `tasks/02` (session B, after U18/phase-b/68) is what actually populates these
    two `risks` lists server-side; until then both feature layers render their honest empty text.
    The collapsed Evidence header leads with an *Owed:* list (missing documents
    first, then yellow conditions on other documents, `EVIDENCE_GAP` wording). §03's ratified line now
    states the consequence. Product's review-step list gained `id="section-<key>"` anchors.
  - A *Your turn* strip listing the viewer's own open items (their level-1 or section
    assignments, as anchors). It is data, not a role branch.
  - *Scope and who signs off* (was `Level1Panel`):
    - the request text, then humanised chips for parts, shared interfaces and repositories, plus
      section → signer rows;
    - the unknown-users warning is one line with detail in a tooltip, and the dispatch note is a
      tooltip on the title;
    - the persona checklist carries reasons as tooltips and *not suggested* badges;
    - the repository checkboxes (spec phase-b/90, [ADR 0241](../../../decisions/0241-the-brief-pre-ticks-level-1s-repo-checkboxes-the-keyword-join-stays-the-ceiling.md)):
      a proposed repo (`dispatch.repos`) is ticked iff the brief names it (`patch_data.brief_repos`);
      when none is in both, every proposed repo is ticked and the card says *the brief named no repos*.
      A repo the brief did not name carries *not in the brief — proposed because the request text
      matched <blocks>* (just *not in the brief* beside the *Matched nothing* label). A brief repo
      outside `dispatch.repos`, and each `brief_repos_unmatched` name, is a text note, never a
      checkbox. The card re-seeds once when `brief_repos` first lands (never over a PM's edit) and
      **always** sends the ticked set as `ratified_repos` on approve (`Dossier.tsx`; wording in
      `copy.ts` `LEVEL_1_REPOS`);
    - the footer's primary is *Approve scope · ask N people*. *Send back* opens the reason box only
      after it is clicked. The calls are the same (`approveApproval(id, personas, kind)` /
      `rejectApproval`);
    - hand-offs are behind *What each repository received*.
  - Five section cards in the Inbox card anatomy:
    - the header carries the title, *Signed by the …*, a status badge, and a compact assignee
      control (admin `<select>`, member read-only name, *Auto* badge or checkbox);
    - the body carries section 03's spec (`PacketContents` in `Clamped`), section 01's *Value
      estimate*, the resolver line, the agent's rationale behind a reveal, and comments;
    - the footer carries `DecisionActions`, *Sign off*, or one *Waiting on …* line;
    - `id="section-<key>"`.
  - *Other sign-offs* (was `SectionlessGates`): a badge, the persona, the question, and *Open
    Inbox*.
  - *Evidence* (was `PacketInspector`):
    - a collapsed card (state starts `false`) whose header counts documents and unsigned ones,
      with a *n missing or unsigned* badge whose tooltip holds the reasons;
    - inside, each document shows its contents before a `Button` *Sign*;
    - *declare absent* and *upload* are each behind a reveal;
    - a side panel was not used: it needs `@radix-ui/react-dialog` for no gain over a collapse.
  - There are no inline `style={{}}` left in `Dossier.tsx`, and no *packet*, *yellow* or *vN* in
    its on-screen text.
- **Story harness:** `?view=dossier` renders the real Feature page in the shell, with a fixture
  dossier, packets and required packets. Its fixtures gained `security_review`, a plan
  `plain_summary` and a two-question planning request with options. The story's user id is now
  `user-1`, so *assigned to you* and *Your turn* have data.
- **New packages:** none.

**Session 3 built (2026-09-18) — Home, Activity at `/activity`, and the run page ([ADR 0163](../../../decisions/0163-home-is-the-landing-location-what-needs-you-what-is-running-what-was-found.md)).**
- **Routing:** `pages/Home.tsx` is the org index route and the one eager import in `App.tsx`;
  `Activity.tsx` is lazy, at `path="activity"`. `Nav.tsx` has eight locations with **Home**
  (`House`, `end`) first; Activity points at `/orgs/:org/activity`. The command palette's repo
  entry and the Agents page's *Recent work →* (`?agent=`) open `/activity?…`. The org-switch
  reloads still land on `/orgs/:org/`, now Home.
- **Agent identity, `src/agentIdentity.tsx`:** `agentIdentity(action) → {name, icon, tone}`
  and `AgentAvatar`. The name is still `copy.ts::agentLabel`; `AGENT_LABEL` gained the
  `agent-cli` command names runs actually carry (`impact`, `correct`, `plan`, `build`,
  `understand-product`, `onboard-repo`, …). Unknown actions get `Bot` and `humaniseKey`. Used on
  Home, Activity and the run page; Agents gets it in session 5.
- **One work row, two pages, `components/WorkRow.tsx`:** `workState()` → `WORK_STATE_LABEL`
  (`copy.ts`): *Queued* (job, no run) / *Starting* (queued, run exists) / *Running* / *Paused* /
  *Waiting on you* (the run is in the viewer's own `assigned_to=me` list — data, not a role
  branch) / *Waiting on a person* / *Done* / *Failed* / *Stopped* (cancelled) / *Sent back*.
  `WorkStateBadge` always pairs an icon with the word. A row shows the agent, "on *repo*", the
  state, "Started 12m ago · by …", a compact `StageStrip`, and *Open the decision* when waiting.
  The title link covers the row and opens `/runs/:id`. `JobControls` (moved from Activity's
  `RowControls`) keeps the same pause/resume/cancel rules and confirm; with two controls the
  second (Cancel run) is in a ⋯ menu.
- **Feed hook, `src/hooks/useActivityFeed.ts`:** `useActivityFeed(filters)` owns
  `GET /api/activity` + the SSE merge + the 3 s polling fallback, extracted from Activity (it
  also fixes two old faults: the poll kept the first render's filters, and every poll flashed the
  loading skeleton). `useNow(30s)` drives elapsed times. `useRunContexts(ids, refreshMs)` reads
  `GET /api/runs/{id}/context` for a capped list: ≤5 newest in-flight runs (re-read every 30 s)
  and, on Home, ≤3 newest finished runs (read once, for the first line of the impact report).
- **`StageStrip` / `PipelineStages`:** `size="sm"` (icons + labels, the word as `sr-only`) and a
  `className` prop. `inProgress` shows the stages the server calls `skipped` as *Not yet* while
  the run is still going — `api/_helpers.py::derive_pipeline_stages` marks every unreached stage
  `skipped`, and only `impact`/`correct` runs have stages at all.
- **Home:** with zero repo connections (a read that *succeeded* empty), one *Connect a
  repository* card → Settings and nothing else. Otherwise: a summary line (*n need you · n in
  progress · n failed today*, each part only once its read is in), then *Needs you* (the
  viewer's pending decisions, urgent first then newest, each row opening its Inbox card,
  *n more in the Inbox* from `stats.pending_approvals − mine`), *Working now* (≤5 rows, then
  *+n more running* → Activity) and *Recently finished* (8 rows, outcome first). Each section has
  its own loading, empty and failed state.
- **Activity:** `h1` + a *Live*/*Checking* badge; `SummaryTiles` (Running, Waiting on a person,
  Failed, Total spend); a search box + *Filters* button that opens the five selects (always open
  while a filter is set, when the button is hidden); active filters as removable badges; *In
  flight* and *History* as `WorkRow` lists, grouping kept. Same `searchParams` keys.
- **Run page (`RunDetail.tsx`):** header (agent avatar, "*Agent* on *repo*", state badge, started,
  duration, by; *Open in IDE* ghost, and *Open the decision* when `pending_approval`); the error;
  *What this change affects* in `Clamped`; the stage strip; *What each agent did* as rows, each
  with its JSON behind *Raw data*; cost, tokens, finish time, prompt fingerprint and run
  reference behind *Run details*. No hash in the main view. `FileSessionHistory` is unchanged
  (session 5).
- **`card-parts.tsx`** gained `SummaryTiles`, now shared by the Inbox and Activity.
- **Deleted from `index.css`:** `.live-indicator`, `.search-input`.
- **Story harness:** `?view=home` (`&empty=1` for setup), `?view=activity` (`&filtered=1`),
  `?view=run`, in the real shell. `window.EventSource` is a no-op stub (no stream, no polling).
  The fake server ignores query strings, so a filtered view still lists every row.
- **New packages:** none.

**Session 4 built (2026-09-18) — the Product page ([ADR 0164](../../../decisions/0164-the-product-pages-layout-is-no-longer-pinned-to-a-vertical-step-list.md)).**
- **Split first, as a pure move:** `Product.tsx` (2,839 lines) keeps the page's state, reads and
  handlers; its parts moved to `src/pages/product/` — `sections.tsx` (section text, `NoteBox`,
  `ArchitectureDescription`, `SectionSignoffList`), `repos.tsx` (`YourRepos`, `CodeChangedBanner`,
  `RerunUnderstanding`), `PartsTree.tsx`, `questions.tsx`, `steps.tsx` (`Stepper`, `StepAction`),
  `connections.tsx`, `BenchmarkPanel.tsx` (moved from `Settings/`, its only importer was Product),
  `sectionOwnership.ts` (`SECTION_OWNERSHIP`, moved from `VisionSections.tsx`), plus new
  `Overview.tsx`, `WriteUp.tsx` and `ui.ts` (the card anatomy classes). `INPUT` moved from
  `Dossier.tsx` to `card-parts.tsx`.
- **Four views on shadcn `Tabs`** (`components/ui/tabs.tsx`, on `@radix-ui/react-tabs` — the one
  package added, ADR 0162 §3), kept in the URL (`?tab=`, `&step=`; routing paragraph above). The
  header is the product's name with the admin-only *Rename* (same `renameProduct` call). Page-level
  notices sit above the tabs: action/profile errors, the "couldn't load everything" line, and the
  ADR 0155 critical warning as **one line** with *Clarify* → Setup step 3 (hidden when already there
  or when no repository is connected).
- **Zero repositories** (a repo read that *succeeded* empty — Home's rule): the header, the notices
  and one *Connect a repository* card; no tab bar.
- **Overview:** "n of 5 steps done · n of 12 sections drafted"; one next-step card from
  `journey.openStep` (primary *Open this step* → `?tab=setup&step=<key>`; all done → *Read the full
  write-up*); **What we know about your product** — one card per drafted section, state as a word
  badge (*Drafted* / *Signed* / *Needs re-signing* / *Waiting for sign-off*), text through
  `<Markdown>` (`skipHtml`) in `Clamped` for **at most 3** sections (01/03/12 first) via the
  existing `fetchProductBaselineSection`, the rest a *Read it in the full write-up* link;
  *Suggest a change* (`NoteBox`) on 01/03/12 only; *Review and sign* → step 5 only when the viewer
  can act (`waitingOnSomeoneElse`, the same rule as step 5). No new read: everything else is the
  page's existing state, and the journey is `understanding.ts`'s one derivation, computed once.
- **Setup:** `Stepper` — five buttons, a row from `lg:`, a column below; each with *Step n*, the
  label, a lucide icon and the same five words (done / in progress / not started / blocked /
  failed), `aria-current="step"` on the open one, `aria-disabled` + a tooltip with the reason on a
  blocked one, *Needs re-signing* / *Needs attention* badges. The open step (URL `step` unless
  blocked, else `journey.openStep`) is one card: *Step n*, label, the derivation's `detail`, the
  body, and for steps 1–2 a footer with `StepAction`. Bodies:
  - Connect: "n of m repositories read" + *Manage in Settings*.
  - Read: the code-changed line, then the parts tree — chrome restyled (sub-heading, one
    sentence, `Button`s, filter field); the arborist config, the 30 px rows and their renderer,
    the three empty states, the truncation sentence and per-node *Confirm* are unchanged. The skip
    link now moves focus to the step card's footer (`#skip-parts-tree-target`), which follows the
    tree, since the stepper sits above it.
  - Answer: *Check what we found* — `ProposalCard` reads "We found: **value**. Is that right?" with
    *Yes, that's right* / *Change* / *I don't know* (same `POST /api/profile/answers`); open
    questions split into *Needed so your connected tools work* and *Good to have* by the ontology
    field's `critical` flag (one list when the ontology can't be read); a question's `evidence`
    (not a note's `arc42_section:` marker) shows as a clipped "Based on …" line with its source
    repos; option names come from the field's `option_labels`; the resolved-critical *Needs
    attention* group; the clarification box behind *Clarify these* (same calls); one
    `RerunUnderstanding`, secondary unless nothing is left to answer, its explanation a tooltip.
  - Review: the out-of-date line + the same rerun control, then section rows with word badges
    (no `vN`), *Read*/*Hide*, *Ask for sign-off*/*Re-sign*/"Waiting for …", `NoteBox` on 01/03/12,
    the 05/11 sentence.
  - Sign off: `SectionSignoffList` rows — badge, "Signer: <persona>", *Read it*, *Send back*
    (opens its reason field first) and *Sign it off* (same `approveApproval`/`rejectApproval`),
    409 → *Ask again*; loading and failed now render as such instead of "nothing drafted".
- **Full write-up (`WriteUp.tsx`):** twelve cards in `SECTION_OWNERSHIP` order with
  `ARC42_SECTION_LABEL` names, one header sentence, a badge, "Written from your code / Written by a
  person / Nobody has written this yet · signer: …", the text in `Clamped`, and *Write it* / *Edit*
  (a real textarea, same `saveBaselineSection`) plus *Send for sign-off* on a hand-written unsigned
  section. A derived section offers no editor (ADR 0144). On Product it gets Product's own
  `baseline` rows — `GET /api/orgs/{org}/repos/{repo}/baseline` resolves the org's product and
  returns the same rows — and `repos[0].id` for its section reads; the standalone route fetches
  its own rows. No note box here (ADR 0145 Review Note 6).
- **Connections:** `ConnectionsBetweenParts` always renders a card now (an empty roster says so);
  consumers named, an `unknown` one only as the warning badge. The rework tracker below it uses
  `SummaryTiles` and plain words; the four server `joint_reading` strings are mapped to sentences
  (an unknown one is shown as sent).
- **Deleted from `index.css`:** `.step-list`/`.step-row`/`.step-header`/… (the whole step block),
  `.parts-root`, `.parts-chrome`, `.question-*`, `.product-banner`. `.parts-row`/`.parts-name`/
  `.parts-label`/`.skip-link` stay (the tree rows). No `style={{}}` object is left in Product's
  files; the `#8a6d00` colour is gone.
- **Story harness:** `?view=product&stage=empty|mid|done` (`&tab=`, `&step=` pass through) and
  `?view=writeup-route`, fixtures in `src/test/visual/productFixtures.ts`.

**Session 5 built (2026-09-19) — Settings, Connect cloud, Agents, Sessions, Help, and the repository move ([ADR 0165](../../../decisions/0165-repository-connection-and-onboarding-live-on-the-product-page-settings-keeps-team-cloud-notifications-and-advanced.md)).**
- **Settings is four sub-pages** behind a left sub-nav (a scrolling tab bar under `md`):
  `/orgs/:orgId/settings/team｜cloud｜notifications｜advanced`. Team = Organization, Members, Roles;
  Cloud = Connect cloud; Notifications; Advanced = *Model & connection settings* (was *Runtime routing
  config*), API tokens (*Create a token*, was *Mint a token*), Schedules. Bare `/settings` (`SettingsLanding`) forwards
  the GitHub install callback's query to Product, else opens Team — or Product → Repositories when a
  read that *succeeded* empty says there is no repository. Each panel is `pages/Settings/parts.tsx`'s
  `Panel` (title, a summary line, at most one primary action) over `RowList`/`Row` — the 8 hand-rolled
  tables are gone. Admin controls are hidden or disabled exactly as before; the layout never
  branches on role.
- **Repositories moved to Product** (ADR 0165): a fifth tab, `?tab=repos`, `pages/product/Repositories.tsx`
  (summary line, declared count, connect form, one card per repository), `onboarding.tsx` (the
  checklist, **visible** on each card — the three needed steps always; *Why did this fail?*, *More
  detail* and *Project notes* behind reveals) and `ConnectRepoForm.tsx`. The zero-repo Product page is
  this same panel. Same handlers, API calls, admin gates and the plain-words remove warning.
  `isInstallUnfinished` is exported from `Repositories.tsx` (`understanding.ts` imports it). Home, the
  Setup steps, the parts tree and the questions link to `?tab=repos`.
- **Connect cloud** (`components/ConnectCloud/`): each grant is a status card — cloud, state as icon + word
  (*Connected｜Not verified｜Check failed — retry｜Awaiting setup｜Revoked｜Not connected*), one next-step line, then
  the flow. Small shared pieces in `ui.tsx` (`Disclosure` on native `<details>`, `Callout`, `Field`, `Choice`).
  The verification report is behind a `Disclosure` that starts **open when the grant is not `active`**, so a
  failure is never hidden; `OverPrivilegeBanner` stays a plain always-visible band. Copy blocks stay
  copy-only. The wrong "Runtime routing config above" reference is fixed: the GCP note links to Settings →
  Advanced → *Model & connection settings*. No `style={{}}` is left in the folder.
- **Agents:** cards show identity (`AgentAvatar` + name), a one-line description, a running/last-result line and the
  on/off `Switch` (`components/ui/switch.tsx`, a native checkbox with `role="switch"` — no new package). Provider,
  model and the doc links are behind *Details*. `agentIdentity.tsx` gained a `does` line for the 15 registry
  agents and `canonicalAgent(action)` (activity `action` → registry key); an action with no sure mapping
  (`infra_propose`, `pipeline_*`, `reindex*`) shows no line rather than a wrong one. The toggle is **not**
  admin-gated, as before (the route checks membership only). The detail page leads with recent results as `WorkRow`s
  (`runAsWorkItem` in `WorkRow.tsx`).
- **Sessions (re-faced 2026-09-21, spec phase-b/55, [ADR 0184](../../../decisions/0184-a-request-can-be-found-followed-and-decided-sessions-live-inbox-decides-on-the-page-features-archive.md) §1):** the live view of every request in flight — each row is the request's heading, kind, stage (Request → Scope agreed → Sign-offs → Built → Closed), a "Waiting on <person｜role>" line, and age, newest first, whole row → `/orgs/:orgId/dossiers/:dossierId`; a "Waiting on me" checkbox filters the same list by `waiting_on.user_ids` (data, not a rendering branch); the digest-preview list and the repo/actor filters are gone (the session detail keeps the digest). The request page's h1 is the same `heading`. Earlier: rows showed title, *Still open｜Closed*, *Checked by X* and a plain-text preview of the digest
  (`digestPreview`, first ~2 lines, no request per row). The detail page leads with *What was learned* (PROSE, the
  frontmatter stripped for display only), then *Correct anything wrong* (a real editor; Save still PATCHes the full
  text), participants as avatars, and *Related runs* (`WorkRow`).
- **Help:** the reader is a sticky side nav (a scrolling row under `md`) and a PROSE column; the *On this page*
  list keeps its anchors. `docs/help/*.md` were updated (Settings → Cloud, Product → Repositories, *Create a token*)
  and `helpContent.generated.ts` regenerated.
- **`FileSessionHistory`** stays on the run page as a *Earlier work on these files (n)* reveal.
- **Deleted from `index.css`:** 91 rules for `.settings-*`, `.onboarding-*`, `.cloud-*`, `.agent-tile*`/`.agent-grid`,
  `.file-chip*`, `.agent-section`, `.token-*`, `.help-*`.
- **Story harness:** `?view=settings&section=…`, `?view=agents`, `?view=agent`, `?view=sessions`,
  `?view=session&id=s1|s2`, `?view=help`, and `?view=product&tab=repos&stage=repos`; `&role=member` renders every
  screen as a member; fixtures in `src/test/visual/settingsFixtures.ts`.
- **New packages:** none.

**Session 6a built (2026-09-19) — the legacy stylesheet is gone; Tailwind's reset is on.** `index.css` and `legacy-ui.tsx` are deleted. `src/tokens.css` (unlayered) holds the `@font-face` blocks, the size scale, both palettes, selection, scrollbars and reduced-motion; `src/styles.css` is `@layer theme, base, components, utilities` with Tailwind preflight in `base`, the `@theme` restatement of the scale, a short `@layer base` block of document element rules (links, inline code, `kbd`, `h2`/`h3`, plain tables, the `:focus-visible` ring, `button:not(:disabled){cursor:pointer}`) and one `@layer components` block, `.prose-agent` — the single stylesheet for agent-written markdown (`Markdown.tsx`, ADR 0113 rules unchanged). Every other component is utilities. New in `components/ui/`: `dialog.tsx` (Radix Dialog; centre, top and left-sheet placements; `aria-modal`), `brand-mark.tsx`, `skeleton.tsx`, `disclosure.tsx` (`open` is still a literal, never derived from the viewer); `StatusBadge` now wraps `Badge` (tone map by status word). `ConfirmDialog`, `RaiseRequestModal` and `CommandPalette` are Radix dialogs (focus trap, Escape, labelled title; the palette keeps ⌘K and adds arrow-key movement). `Toast` is restyled in place with `aria-live="polite"`. `components/AppShell.tsx` is the one signed-in shell (skip link → nav → `<main id="main">` → the palette and raise-a-request overlays), used by `App.tsx` and the story harness. **Phone shell:** below 768 px the sidebar is a `<header>` bar with a menu button opening the same links in the same order as a left sheet (`Nav.tsx`, `data-close` on items that should close it); 768–860 px keeps the icon rail via the `rail:` variant; Product and Settings tab bars wrap instead of scrolling. The *Show all* fade is a CSS mask on the clipped box. `pages/Agents.tsx`: the on/off switch is admin-only in the UI, a member sees "On/Off · an admin can change this" ([ADR 0166](../../../decisions/0166-turning-an-agent-on-or-off-is-org-configuration-so-it-is-admin-only.md); the server check is queued in `status/backlog.md`). Light-theme `--green/--yellow/--red/--blue` were darkened so badge text on its soft fill is ≥ 4.5:1 (5.2–5.4 measured). New dependency: `@radix-ui/react-dialog`. The real-backend walk, the Playwright rebaseline and the rewrite into "Design system — current description" were session 6b.


**Shared renderers — `Markdown` and `UnifiedDiff` (unit S7, [ADR 0113](../../../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md), `tasks/01`, 2026-09-11).**
Two frontend dependencies were added, exact-pinned: `react-markdown@10.1.0` +
`remark-gfm@4.0.1` (VD2). `src/components/Markdown.tsx` wraps `react-markdown` with
`skipHtml` — **no `rehype-raw`, no `dangerouslySetInnerHTML`** — so raw HTML in a
`customer_upload` packet or an agent's output is never executed; its `a` override opens
links in a new tab (`rel="noopener noreferrer"`) and its `img` override renders a **link**
to the image URL rather than an `<img>`, so agent or customer text never makes the
viewer's browser fetch a third-party resource. `src/components/UnifiedDiff.tsx` is an
in-house parser (VD3, no `react-diff-viewer`, no syntax highlighting): unified-diff text
becomes per-file `Disclosure`s with `+n −n` counts, lines classed `diff-add｜diff-del｜
diff-hunk｜diff-ctx`; all files open when a diff has three or fewer, all closed otherwise
— data-derived from the diff itself, never from the viewer (VD10); input it cannot parse
falls back to a plain `<pre className="report">` and never throws. Both live on the same
`--space-*`/`--text-*` scale and add no inline `style={{}}`.

Every `<pre className="report">` site that held markdown or a diff was swapped: the
`section_ratification` reliability narrative and its `prose_diff` delta, the
`code_correction_patch` diff, the `feature_spec_build` `spec_markdown` and
`task_file_content` (all in `Approvals.tsx`), the Change Impact report (`RunDetail.tsx`),
and both session-digest sites (`SessionDetail.tsx`, `FileSessionHistory.tsx`). What
stayed `<pre className="report">` on purpose (VD4): the `seam_change` `proposed_change`
JSON dump (`Approvals.tsx`), the per-agent `context[section.key]` JSON dump
(`RunDetail.tsx`), and a `planning_question` answer, which is human-typed text, not agent
markdown.

**The `cloud_change` card (unit S7, [ADR 0113](../../../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md), `tasks/02`, 2026-09-11).**
`Approvals.tsx`'s `isCloudChange` branch renders the stored `ChangeProposal`
(`patch_data.proposal`) exactly as written by `POST /api/cloud-proposals` and merged by
`POST /api/cloud-proposals/{id}/verification` — nothing inferred (VD5): the summary as the
lead, the risk level as a `Chip` beside the risk text, the rationale through `<Markdown>`,
each command in the existing `src/components/ConnectCloud/CopyBlock.tsx` (copy-only — the
platform never runs a command, ADR 0057) with its purpose, the read-only
`expected_check[]` list, `iac_patch` through `<UnifiedDiff>` when present, the rollback
through `<Markdown>`, the recorded `verification` (pass/fail per check with its observed
value), the existing "Nobody is assigned yet — an org admin can sign off instead." wording
when `assignee_is_substitute`, and the raw `proposal` JSON behind a `Disclosure` with
`open={false}`. `APPROVAL_TITLE.cloud_change` and the `CLOUD_CHANGE` copy block
(`src/copy.ts`) carry its headings and verb copy. **Finding, not a fix:** `recycle` on a
`cloud_change` row always fails server-side — `_resolve_recycle_packet_id` finds no
`packet_id`/`feature_spec_packet_id`/… key in this type's `patch_data` and no caller ever
supplies one, so `resolve_approval_decision` raises `"'recycle' requires packet_id..."`
(400) every time. The verb stays visible (VD1 — a verb-visibility change is out of scope
for this task); a follow-up unit would either hide it or teach recycle a `cloud_change`
producer.

**`RecommendationsBlock` is now shared, and renders on every Inbox card, not only Dossier
gates (unit S7, `tasks/02`).** Lifted from `Dossier.tsx` into
`src/components/RecommendationsBlock.tsx`, with `fetchRecommendations` added to `api.ts`
for the existing `GET /api/approvals/{id}/recommendations` route. Props: the approval, an
**optional** `recommendations` list, `membersById`, `onAction`. The Dossier page still
passes its dossier-detail map (no new request there); `Approvals.tsx` renders it on every
card, after the artifact and before `DecisionActions`, with no `recommendations` prop, so
each Inbox card fetches its own list. Its former inline `style={{}}` are now the
`.dossier-recommendations` / `.recommendation-body` classes in `index.css` (A6 scale).

**`PacketContents` — packet contents before every Sign (unit S7, [ADR 0113](../../../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md), `tasks/03`, 2026-09-11).**
`src/components/PacketContents.tsx` renders one packet's `payload_json` for a reader —
a per-type field map (label + order) mirroring `PACKET_TYPES`' `required_fields` +
`optional_fields` (`agent_monitoring/packet_types.py`), plus `spec_markdown` for
`feature_spec` (the document a PM actually signs, not declared in the type registry).
How a field renders is decided from its runtime value: a string through `<Markdown>`, a
list of strings as a `<ul>`, a list of objects as one line per item, an empty list as
"none given". Keys starting `_` (`_recycle_action`, `_recycle_argv`) and `shape_review`
never appear in the field map, so they never render outside the raw payload — every key,
unfiltered — behind a `Disclosure` with `open={false}`. An unrecognised `type` renders the
raw disclosure only. `Dossier.tsx::PacketInspector` now renders `PacketContents` for every
non-`absent` packet, **before** its Sign button when the packet is a `draft` (ADR 0113 §1);
`sign()` itself is unchanged (VD11). `Dossier.tsx`'s `fetchPackets("dossier", id)` moved to
page level (`DossierPage`) so `PacketInspector` and the section-03 row share one request;
the section-03 `SectionRow` renders the latest non-superseded `feature_spec` packet
(highest `version` among `status !== "superseded"`) through the same `PacketContents`, or
"No spec has been produced for this feature yet."

**The decision ledger is read before Sign (unit U13, [ADR 0190](../../../decisions/0190-the-decision-ledger-rides-the-feature-spec-packet-rows-close-through-the-existing-answer-channels-and-the-mark-ready-signature-ratifies-them.md), 2026-09-22).**
`FIELD_MAP.feature_spec` gains `decisions_verified` ("Verified decisions") then `decisions_required` ("Decisions required before build"), labels in
`copy.ts` `PACKET_CONTENTS`; skip-on-absent, so legacy packets render unchanged. The mark-ready card (`Approvals.tsx`, fed by the approval's `patch_data`, not the
packet) renders the same two lists between "The plan" and the footer. Display only: **Mark ready to build is never disabled or gated by a row.**

**The evidence page is read before Sign (spec [phase-b/92](../../specs/phase-b/92-design-ends-with-an-evidence-page/spec-plan.md) VD9, [ADR 0252](../../../decisions/0252-design-ends-with-an-evidence-page-claude-code-checks-it-against-the-code-in-a-local-mode-a-and-reports-back-one-way.md) §1, 2026-10-04).**
`FIELD_MAP.feature_spec` gains `evidence` last; `PacketContents.tsx::EvidencePage` renders it as a list under "Evidence page — not checked against code" (`copy.ts` `PACKET_CONTENTS.evidence*`): `written` = one entry per item (id · "Product brain §N" / "Repo docs: <page_key>", the quote, the why line); `failed` = one line with the error; `empty` = one line; key absent = nothing (skip-on-absent). Since [ADR 0259](../../../decisions/0259-the-evidence-page-keeps-every-good-batch-retries-a-failed-one-and-spends-the-design-runs-remaining-time.md): `partial` = the item list plus one "Not checked — these parts could not be read: …" line naming the sources and reasons from `failed_batches` (`EvidenceNotRead`); `partial` with no items = "No statement was found in the parts that were read." plus that line; `failed` adds that line when `failed_batches` is present. Never JSON on the card — the raw disclosure is unchanged. SPA only; display only, Sign is unchanged (ADR 0113).

**The summary leads (unit A7, [ADR 0114](../../../decisions/0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
§1/§2/§3, `tasks/04`, 2026-09-12).** `plain_summary` is `FIELD_MAP`'s first entry on
`feature_spec`/`deployment_view`; existing fields keep their order after it, and
`alternatives_considered` is placed right after `spec_markdown`, the detail it explains.
`plain_summary` is the one field where `value === undefined` does **not** silently skip —
it renders `PACKET_CONTENTS.noSummaryProduced` instead, so an absent summary is stated,
never blank (VD7). Every other missing optional field is unchanged (silently omitted). No
toggle, no per-viewer layout — one rendering for every signer (VD6). The Inbox
`feature_spec_build` card mirrors the same lead-with-summary / stated-absence rule from
`patch_data.plain_summary`, above the existing "The plan" disclosure; nothing else about
that card moved. `alternatives_considered` also feeds `DecisionActions`' new
`suggestedReasons` prop on both surfaces that show a `feature_spec` (the Inbox card and
this section-03 row) — see below.

**The `section_ratification` card shows the section text (unit S7, ADR 0113 §5/VD8,
`tasks/03`, 2026-09-11).** `api.ts::fetchProductBaselineSection(productId, arc42Section)`
wraps the existing `GET /api/products/{product_id}/baseline/{arc42_section}`. In
`Approvals()`, the product id is resolved **once per Inbox load**, only when at least one
`section_ratification` card is present in that load's approvals, via the idempotent
`ensureOrgProductProfile(identity.org_id)` — the same get-or-create `Settings.tsx` already
calls (VD1: no new route). Each `section_ratification` `ApprovalCard` then reads
`patch_data.arc42_section`/`target_version`/`supersedes` (written by
`create_section_ratification_approval`, `agent_monitoring/db_sqlite.py:478`) and fetches
that section. Four outcomes, checked in this order — a failed load or a version that has
moved since the gate opened take priority over the text itself. Neither one hides the delta
toggle. A failed load leaves every decision verb in place; a moved version withdraws only the
approve verbs, and *Send back* stays (ADR 0113 §1, the fail-open-on-display rule of ADR 0110 §3; the
approve hold-back while checking is in the Inbox card list above): a failed fetch says so plainly; a section `version` that no longer equals
`target_version` says approving will be refused; otherwise, **no `patch_data.supersedes`**
(a first ratification) leads with the full text through `<Markdown>`, headed with the
version being signed, ahead of the existing "View delta" toggle; **`supersedes` present**
(a superseding gate opened by staleness propagation, unit D3) leaves the existing delta as
the lead and puts the full text behind a `Disclosure` with `open={false}`, placed after the
delta toggle (product-vision §6.1 — a delta review, not a full re-read).

`Approvals.tsx` (phase-b/27 unit S5): each pending card shows an age pill from the row's
`age_days`, colour-banded by `ageBand()` (0–2 / 3–6 / ≥ 7 days — display constants, tunable
without an ADR). The band **labels** are read by non-technical signers and live in `src/copy.ts`
as `AGE_BAND_LABEL` ("new" / "waiting a few days" / "overdue"; the internal band names
`fresh`/`aging`/`stalled` survive only as `className` suffixes). Also: a `.urgency-banner` when
`urgency_raised_by` is set; and a labelled "Raise urgency" reason input (`raiseUrgency` →
`POST /api/approvals/{id}/urgency`) for any viewer who is not the item's assignee.

**Card copy is centralised (`src/copy.ts`, 2026-09-09).** `PERSONA_LABEL`/`personaLabel()`,
`APPROVAL_TITLE`, `DECISION`, `DOSSIER_SECTION_LABEL`, `ARC42_SECTION_LABEL` and
`REQUIRED_PERSONA_GATE` are the single source for every user-facing name, and the tests assert
those constants rather than literals (the pattern `ConnectCloud/copy.ts` established). Wire values —
approval `type`, `decision` verbs, persona keys, arc42 section keys — are unchanged; only labels
live here. The house rule for the file: no ADR numbers, unit IDs, `§NN`, or `snake_case` in
rendered text. **Extended 2026-09-09 (part 2)** with the maps the rest of the SPA needed:
`AGENT_LABEL`/`agentLabel()` (run and job `action` values, which arrive in both `snake_case` and
`kebab-case` and are normalised before lookup), `STATUS_LABEL`/`statusLabel()` (every run/job
status — `rejected` reads as "Sent back", the same words as the verb that produces it),
`FAILURE_CLASS_LABEL`/`failureClassLabel()` (the ten frozen classes of
`agent_core/connector_failures.py`, as short badge text; the *remediation* prose stays in
`ConnectCloud/copy.ts::CLOUD_FAILURE_CLASS_COPY`), `DEPENDENCY_EVIDENCE_LABEL`
(`derived｜declared｜unknown`), and the shared `humaniseKey()` every lookup falls back to —
acronym-aware sentence case, so an unmapped key renders "UX designer", never "ux designer".
`personaLabel()` now shares that fallback. **No `.replace(/_/g, " ")` remains in any non-test
`.tsx`**, which is the property that keeps a raw key off a screen.

`Approvals.tsx` also resolves `assigned_to` to a display name via
`fetchOrgMembers` + `src/members.ts::memberName` (a failed members fetch degrades to the raw id
and never blocks the inbox), and renders `run_id` as a short link to the run rather than a bare
UUID — the `id={`run-${run_id}`}` deep-link anchor is unchanged.

*Superseded 2026-09-18 by the ADR 0162 session-1 paragraph under § design system; this and the next
paragraph stand as history.* **`DecisionActions` layout (unit D12 verbs unchanged, 2026-09-09):** the six verbs are no longer one
flat row of equal weight. `approve` (filled) / `approve_with_conditions` / `reject` lead; `hold`,
`recycle` and `kill` sit behind an "Other options" `<details>` whose `open` is a **constant** — never
derived from the viewer, per [ADR 0018](../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)/[ADR 0037](../../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md).
Each verb's consequence is visible text (it was a `title=` tooltip, unreachable on touch and
unreliable under a screen reader); the reason and note inputs have real `<label>`s. A decision now
raises a toast — before this, approving gave no feedback at all while *Raise urgency* beside it did.

**Correction and follow-through (2026-09-18, `/tech-change` on `ui-ux-review` findings P1–P4).** The
sentence above was **half true when written**: the consequence line reached only the three verbs
behind the disclosure, so the primary three showed a label and nothing else and the surface read as
two different UIs. All six now carry it, the primary three in a `.decision-primary-option` column
that keeps them side by side (they are the everyday path and must not get slower to reach). Two more
changes from the same findings: the three reason-gated verbs (`reject`, `kill`, `recycle` — named
once in `REASON_GATED`, so the guard and the marker cannot drift) each render a **"Needs a reason"**
marker whenever the reason box is empty, which disappears the moment it is filled; and a blocked
submit now focuses and scrolls to the Reason input rather than only printing an error that can land
a screen away from the field it means. The marker is a **word**, not a colour — the amber is
reinforcement only. The reason/note inputs are grouped in `.decision-inputs` but are deliberately
**not** collapsed behind a disclosure: the review proposed that, and hiding the Reason box is the
opposite of the fix, with no selected-verb state to key "show it now" off. **The review's P2 as
literally written — "mark it required once that verb is chosen" — is not implementable here: this
component has no selection step, every button acts on click.** The "Other options" grouping and the
two-primary split are untouched, per that report's hand-off.

**`seam_change` card (unit D8, [ADR 0094](../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §4, rewritten 2026-09-09):**
this card's whole payload is wire-shaped (`seam_key`, `consumer_block_key`, `evidence`,
`breaks_existing_callers`) and the 2026-09-09 part-1 pass deliberately left it alone rather than
half-rewrite it. It now opens with **"This change alters something other parts of the product
depend on"** and the seam rendered through `humaniseKey()`; `breaks_existing_callers` is stated as
a claim with its source — *"the person proposing it says it will / will not break what currently
depends on it"* — because the server takes that flag verbatim and holds no opinion of its own on it
(`_helpers.open_seam_change`, spec Review Note 6). The consumer list is headed **"What depends on
it"** with each `evidence` value as `DEPENDENCY_EVIDENCE_LABEL` ("found in the code" / "declared by
its owner" / "not confirmed"); an `unknown` `consumers_state` says the list may be incomplete in
those words rather than emitting "unknown consumers — human check". `proposed_change` stays a raw
JSON dump behind its existing `<details class="tech-detail">` (summary: "Exactly what is being
changed"), and the raw keys stay visible there — nothing is hidden, only demoted.

**`planning_question` card (unit D16, [ADR 0108](../../../decisions/0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md) §6, spec phase-d/25 `tasks/03`, 2026-09-08):**
`Approvals.tsx` renders the clarifying-question thread from `patch_data` — each question with one
`<textarea>` answer field (once resolved, the answer sits beside its question), the target `persona` and
`assigned_to` (both in the card header, as display names; when unassigned, "nobody is assigned yet
— an org admin can answer instead"), and `round n` as plain text. **No round governor** — no threshold comparison on `round`, no colour
change, no warning, no disabled control at any count (VD8; [ADR 0039](../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)).
`DecisionActions` gains `hideRecycle` (the `planning_question` card shows the other five verbs only —
VD11) and `answers` / `approveBlocked` (the answers ride `approve`/`approve_with_conditions`; the
approve control is disabled until every field is filled, so the server-side `422` is a guarantee, not
the primary UX — Review Note 4). The reject path is spelled out on the card: a rejection's reason
becomes the answer of record and planning re-runs; `kill` abandons the run.

**The thread is data-driven, not type-keyed (unit U16, [ADR 0197](../../../decisions/0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md)
§6, VD7, spec phase-b/66 `tasks/03`, 2026-09-23).** `Approvals.tsx`'s `isPlanningQuestion`
(`approval.type === "planning_question"`) is now `hasQuestionThread` — true when the parsed
`patch_data.questions` is a non-empty array, computed the same way for every approval type
(a card of any other type simply parses no `questions` and stays unaffected). The headline
(`copy.ts`'s `PLANNING_QUESTION_TITLE_BY_STAGE`) is looked up by the payload's `stage`
(`"plan"`/`"level-2"`, default `"plan"`) rather than a single fixed string — the two live
stages read identically today (personas.py's own routing table comment), so this is
plumbing for a future stage's wording, not a visible change yet. `hideRecycle`/`answers`/
`approveBlocked`/the round badge/the reason placeholder all follow the same renamed flag,
unchanged in behaviour.

**Answer options (unit A7, [ADR 0114](../../../decisions/0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
§4/VD9, `tasks/04`, 2026-09-12).** When a question's `patch_data` entry carries `options`,
`Approvals.tsx` renders each beneath that question's answer `<textarea>` as a button
(marked `(recommended)` when so flagged); clicking one **fills** `answerDraft[i]` and
nothing else — the box still starts empty on first render, `approveBlocked` is computed
from `answerDraft` exactly as before, and the reviewer may edit before approving. No
option is ever preselected (Review Note 8).

**Answer source line (spec phase-b/88 VD4, [ADR 0239](../../../decisions/0239-every-question-carries-one-recommendation-and-an-answer-records-whether-it-was-the-recommendation-a-human-still-answers.md), 2026-10-01).** On a resolved
question, under each answer, one line from `copy.ts`'s `ANSWER_SOURCE`, read from
`patch_data.answer_sources[i]`: "Recommendation accepted — <name>, <date>", "Picked an option —
<name>, <date>", "Own words" or (ADR 0246) "Left to the AI — <name>, <date>", ending " (as substitute)" when `answered_as_substitute`. Each unanswered question card also carries an "AI can decide" button (fills the box with that text; the server records the delegation); a spec's decision ledger line for it reads "decided by the AI — its choice: …" (`copy.ts` `decisionRowLine`). A row
with no `answer_sources` (answered before 2026-10-01) shows no line. The brief's "Decisions"
list on the request page (`Dossier.tsx`) prints each option's `text`, a legacy string as
itself.

**One-click recycle reasons (unit A7, ADR 0114 §4/VD10, `tasks/04`, 2026-09-12).**
`DecisionActions` gains an optional `suggestedReasons: {label, hint, reason}[]` prop. Each
renders as a `Button` that only calls the component's own `setReason(reason)` — it never
opens the recycle confirmation dialog, never calls `resolveDecision`, and never chooses a
verb (Review Note 9); the reviewer still picks `recycle` and still confirms. Wired from a
`feature_spec` packet's `alternatives_considered` on both surfaces that show one: the
Inbox `feature_spec_build` card (`patch_data.alternatives_considered`) and the Dossier
section-03 `SectionRow` (the latest non-superseded `feature_spec` packet's
`payload_json.alternatives_considered`) — same shape, two call sites, `PRODUCING_AGENT_LABEL`'s
recycle-confirmation copy unchanged.

**`ui_review` card (unit D17, [ADR 0109](../../../decisions/0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md) §4, spec phase-d/26 `tasks/03`, 2026-09-08):**
`Approvals.tsx` renders the PR link (the shared `approval.pr_url` block), the `ux_designer` persona and
its `assigned_to` (as display names in the card
header; when unassigned, "nobody is assigned yet — an org admin can sign off instead"), and one
sentence stating plainly, **in the reviewer's terms rather than the schema's**, that approving makes
the change ready to merge and sending it back keeps it a draft with the reason posted on it
(the ADR 0013 blocker is the mechanism; since [ADR 0230](../../../decisions/0230-the-app-holds-no-merge-decision-release-readiness-reviews-every-pr-against-the-request-and-a-person-closes.md) approving creates no `feature_build_pr` merge gate — merging happens in GitHub).

**Stage A — the card shows the change, not the paths ([ADR 0110](../../../decisions/0110-the-ui-review-gate-shows-the-change-not-the-file-paths-capture-is-runtime-side-attached-and-best-effort.md), 2026-09-09).**
Until this, the card answered "does this look and behave as intended?" with
`patch_data.matched_paths` — a list of repository paths, in front of a persona who is non-technical
by definition. It now leads with two derived things and demotes the paths behind a
`<details class="tech-detail">` whose `open` is a **constant** (ADR 0018/0037):

- **"What this changes"** — the screens the changed paths affect ("Approvals *(1 file)*",
  "Settings *(2 files)*"), with named screens first and the generic buckets
  (*Parts shared across several screens* / *Styling and layout* / *Tests covering the interface* /
  *Other parts of the interface*) last.
- **"Wording that changed"** — user-facing string literals as before/after
  ("'Reject' *becomes* 'Send back'"), or as separate added/removed lists when a hunk's counts do not
  match. Never fuzzily paired.

Derived in the **execution runtime** by the new pure module `agent_core/ui_change_summary.py`
(ADR 0110 §1 — the hosted app still never executes; ADR 0015 untouched), called from `cmd_build`
right where it already computes `ui_paths`. **`agent_core/ui_touching.py` is unchanged** — its rule
is frozen and decides *whether* a human reviews; this decides only *what* they are shown, and
consumes its output. The result **attaches** as `patch_data.ui_evidence` **beside**
`matched_paths`, which keeps its meaning as the record of why the gate opened (ADR 0110 §2, the
ADR 0073 rule). Capture is **best-effort and never blocks the gate** (§3): `summarise_ui_change`
cannot raise, and on failure the card shows `UI_REVIEW.captureFailed` and still renders the gate and
the paths. **No migration** — `patch_data` is opaque JSON, and a `ui_review` row written before
Stage A has no `ui_evidence` key and falls back to the paths. Card copy is `UI_REVIEW` in
`src/copy.ts`; the shape is `UiReviewEvidence` in `src/types.ts`. `agent-cli build`'s own stderr
summary prints the same screens and wording-change count, so the CLI and the inbox tell one story.
**Stage B (screenshots, opt-in per repo via `repo_connections.repo_profile`) is specified in ADR 0110
§4 and not scheduled**; ADR 0109 §5 / VD7's per-repo UI-path override stays **open** (ADR 0110 §5). `DecisionActions` gets `hideRecycle` for this type too (recycle is a server `422`). No new
nav location ([ADR 0018](../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)) — `Nav.tsx` untouched.

**Activity/fleet view UI (phase-d/05 task 02, sessions 2a+2b done 2026-08-24 — spec's frontend task
complete):** *(Route superseded 2026-09-18 by ADR 0163: Home is the index, Activity is at `/activity`; layout superseded by "Session 3 built" under § design system.)* `Activity.tsx` replaces `Dashboard.tsx` and `RunList.tsx` at the org index route.
Renders an in-flight section (`queued`/`running`/`waiting_on_human`/`paused`) above a history
section, both fed by `GET /api/activity` on load and merged with live rows from
`subscribeToActivity` (SSE); a `live-indicator` shows live vs. polling. Filters
(`repo`/`agent`/`actor`/`status`) and grouping (`repo`/`action`/`actor`) persist in the URL query
string (`useSearchParams`, same pattern `RunList.tsx` used); scroll position persists per-org via
`sessionStorage` (session 2b). Each in-flight row gets Pause/Resume/Cancel buttons, shown only for
the `unified_status` values the backend actually accepts for that action (`pauseJob`/`resumeJob`/
`cancelJob` in `api.ts` → existing `POST /api/jobs/{id}/pause\|resume\|cancel`), cancel gated by an
in-product `ConfirmDialog` modal (the native `confirm()` was retired in the 2026-08-26 visual
redesign). New `components/CommandPalette.tsx` (⌘K/Ctrl+K, mounted in `App.tsx`'s shell)
jumps to a run/repo/agent, deep-links a `waiting_on_human` row to `/approvals#run-{id}`, and starts
onboarding/reindex on a connected repo — reusing the existing `startOnboarding`/`reindexRepo`
entry points rather than a new raw `POST /api/jobs` form, since that endpoint's `argv` contract is
agent-specific and has no defined repo→argv mapping for arbitrary actions.

**Sessions UI (phase-d/09 task 02, done 2026-08-24; copy pass 2026-09-09)** *(layout superseded 2026-09-19 by "Session 5 built" under § design system)*: `Sessions.tsx` (list, the same
fetch/filter pattern the old `RunList.tsx` used) and `SessionDetail.tsx` (digest as preformatted
text — no Markdown renderer dependency exists in this frontend yet — participants, linked runs,
reviewed/unreviewed marker,
and an edit-and-save control that `PATCH`es the digest; D3: reviewing as-is is a save with the text
unchanged, there is no separate approve action). **phase-b/11 task 03:** `RunDetail.tsx` shows a
cost / tokens / prompt-hash line under the header *(moved behind "Run details" 2026-09-18, "Session 3 built")* ("—" when not captured); `Activity.tsx` shows
"Total spend" from `fetchStats().total_cost_usd`. `RunDetail.tsx` gained a "Session history" section
(`components/FileSessionHistory.tsx`) listing the run's modified files — no dedicated per-file view
exists elsewhere to reuse — each backed by `GET /api/files/context`. All four routes 503 cleanly
when `AGENT_REPO_ROOT` is unset rather than erroring past it.

**Both were rewritten for a reader in the 2026-09-09 part-2 copy pass.** *(RunDetail's layout superseded 2026-09-18 by "Session 3 built" under § design system.)* `RunDetail.tsx`'s six
`<details>` accordions are each now a heading plus one sentence saying what the reader is looking at ("Read the product",
"Checked past incidents", "Worked out the impact", "Corrected the code", "Planned the work", "Built
it"), with the ContextBus blob demoted behind a `<details class="tech-detail">` whose `open` is a
**constant** ([ADR 0018](../../../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)/[ADR 0037](../../../decisions/0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)).
The full `run_id` UUID and the `prompt_hash` no longer sit in body text — both are 8-character
`<code>` chips carrying the full value in `title`. `Sessions.tsx`/`SessionDetail.tsx` lost
"digest"/"ratify"-shaped vocabulary: the column reads "What it was about", the section is
**"Summary"**, the close button is **"Finish and summarise"**, and the reviewed markers are
"Summary checked" / "Summary needs checking" / "Nobody has checked this yet." `Agents.tsx` stops
printing the `hitl_rows` index numbers from `docs/product/hitl-decision-model.md` (a reference for
us, meaningless to a reader) and shows only how many situations the agent asks a person to decide;
the enable toggle reads On/Off. `Activity.tsx`'s agent filter, "Agent" column and by-agent grouping
all go through `agentLabel()`, its status filter through `statusLabel()`, and the live indicator no
longer says "SSE" or "Polling" to a customer.

**Both large SPA surfaces are folders (2026-09-04)** *(Settings is now four sub-pages and `ReposSection`/`OnboardingPanel`/`ConnectRepoForm` live in `pages/product/` — see "Session 5 built")*. `pages/Settings/` holds one module per
panel (`OrgSection`, `MembersSection`, `ReposSection` + its `ConnectRepoForm`, `RuntimeConfigSection`, `TokensSection`,
`SchedulesSection`, `NotificationPreferencesSection`, `ProfileSection` (unit U9 — the `/settings/profile` sub-page, reached from the nav account dropdown), plus the three per-repo panels
`OnboardingPanel` / `BaselinePanel`, and — until unit U3 deleted it on 2026-09-16 —
`ProductProfilePanel`) with `index.tsx` composing them;
`components/ConnectCloud/` holds `copy.ts`, `validation.ts` and one module per component, with
`index.tsx` carrying `ConnectCloudSection` + `DelegatedConnect` and re-exporting the copy
tables. Both keep their old module specifier, so `App.tsx`'s two lazy imports and
`Settings/`'s default import of the panel are unchanged. `CloudGrantCard.tsx` is still the
largest module in the panel on purpose — playbook §4 / ADR 0082 §6 keep the three clouds as
three flows, not one parameterised column.

**Onboarding checklist (phase-d/06 task 01, done 2026-08-24)** *(moved to `pages/product/onboarding.tsx`, shown as a visible checklist on each repository card, ADR 0165)*: `Settings/OnboardingPanel.tsx`
renders under each connected-repo row — a set-up trigger and a polling (2s interval
while `status: "running"`) per-step checklist (☑/☐/⚠️ with counts/errors) against
`GET .../onboarding`. When the `repo_profile` step reports `found: false`, the panel offers
"start from a template" / "skip this" (`POST .../repo-profile`), matching D3's never-blocks contract.
The panel's trigger button is `POST .../onboard` on first run and `POST .../reindex` once already
onboarded (Step 8) — same underlying job, two routes for UI clarity — and shows an out-of-date hint
plus a last-read timestamp when `GET .../onboarding`'s `stale` flag is set (Step 9).
**Copy rewritten 2026-09-09 (part 2)** — this panel is the first screen a new admin sees, and it was
naming our artefacts rather than their repository. The trigger now reads **"Set up" / "Re-scan" /
"Setting up…"**; the four step labels are **"We can reach your repository" / "Your code has been
read" / "Your project notes" / "Your documentation has been read"** (`CHECKLIST_STEP_LABELS`); the
`map_built` counts render as *files · links between them · endpoints · data types* rather than
`edge(s)`/`entit(y|ies)`, which are the indexer's vocabulary and not an admin's; `materialized (…)`
is now `saved in …`; the raw `status: <wire value>` hint goes through `statusLabel()`; and the
prerequisite heading is **"Before setup can succeed"**. **Unit D6 (spec phase-d/13 `tasks/03`, ADR 0077):** the same panel gained a
"Before an onboard can succeed" prerequisite list (from `GET .../onboarding`'s `prerequisites`) and
a prominent rotate-and-re-enter warning when `credential_in_url` is set. **Unit R19 (spec phase-d/30
`tasks/04`, 2026-09-17):** the `local_onboard_command` block, its `export AGENT_PLATFORM_PAT=…` +
"Mint a token for this command" button (`LocalTokenMint`, unit X1 spec phase-b/38 `tasks/04` VD6),
and the "where onboarding runs" prerequisite are removed — onboarding is hosted-only, so there is no
command to hand out.

**Runtime routing config (unit P7 task 01, ADR 0065)** *(renamed "Model & connection settings", under Settings → Advanced, 2026-09-19)*: `Settings/RuntimeConfigSection.tsx` — the
org's `GET｜PUT /api/orgs/{id}/runtime-config`. **The "Deployment model" row is removed** (unit R19,
spec phase-d/30 `tasks/04`, 2026-09-17): there is no more company-wide switch to derive or override,
so ADR 0147's derive-on-connect write (`_derive_deployment_model_from_connect` →
`_write_through_org_runtime_config`) and the field itself are gone. An admin sets `cloud_provider`,
the matching secret-store binding *reference*, and ADO org/project;
a non-admin sees the same values read-only (ADR 0037). The form submits the whole config each save
(full replace). task 02 wires the execution runtime to read this same endpoint over a scoped PAT.
**The org-level GitHub installation id is display-only** (unit X1, spec phase-b/38 Review Note 6,
2026-09-14): labelled *"Org-level GitHub installation (fallback)"*, sent back unchanged on save.
Ids arrive per connection through the install callback; the `PUT` route itself still accepts the
field (no API change).

**Connect a repo (unit X1, spec phase-b/38 `tasks/03`, ADR 0127 §5; rewired for unit R19, spec
phase-d/30 `tasks/04`, 2026-09-17):** `Settings/ConnectRepoForm.tsx` *(now `pages/product/ConnectRepoForm.tsx`, on Product's Repositories tab, ADR 0165; Tailwind, the `cloud-*` classes are gone)* under Connected repos, in R14's
visual language (`cloud-grant-card`, `cloud-outcome`, `cloud-artifact-reveal`, `cloud-scope`
radios). Provider radios GitHub / GitLab / Azure DevOps (`azure_devops`) / Bitbucket — every
connection is hosted now, so there is no local/hosted choice on the form. GitHub always installs
the App: `POST` (no `execution_mode` field — dropped from `RepoConnectionCreateRequest`), then
calls `POST …/github-install` and navigates to GitHub, with a *"Show me exactly what this grants"*
disclosure. The other three connect and state that onboarding needs a read-only token in the org's
secret store (`gitlab-token` / `ado-pat` / `bitbucket-token`) — no wizard (VD3). `isInstallUnfinished`
(`ReposSection.tsx`) dropped its now-meaningless `execution_mode !== "hosted"` guard, which — with
the field gone from `RepoConnection` — would otherwise have always compared `undefined !== "hosted"`
and returned `false`, silently hiding every unfinished GitHub install. **Superseded by unit U3**
(2026-09-16, see above): the dedicated Access column is gone — "install not finished" renders
inline in the Reachable cell of "Reached and read", *Finish installing* unchanged; the return notice
on `?github_install=connected&repo=…` is unchanged.

**Schedules UI (phase-4/03 task 04, done 2026-08-25):** `Settings/SchedulesSection.tsx` — a
table (name, cron, next fire, last fired, last job status linked to `RunDetail.tsx` via
`last_run_id`, overlap policy, enabled toggle) fed by `GET /api/schedules`. `next_fire_at`/
`last_job_status`/`last_run_id` are computed server-side by `api.py::_enrich_schedule` (the
former via `agent_core/scheduler.py::next_fire_after_last`, the same function `SchedulerLoop`
itself acts on — not a client-side cron re-derivation that could drift) rather than in the SPA.
Toggling enabled calls `PATCH /api/schedules/{id}`. No create-schedule form — Task 04's own
Steps only ask for visibility + the enabled toggle, schedule creation stays a CLI/API-only
action (`agent-cli schedules add`, Task 03). End-to-end verified against a real `JobWorkerPool` —
see [phase-4-implementation-log.md](../../../status/phase-4-implementation-log.md), 2026-08-25.

**Raise-a-request intake (unit D15, [ADR 0104](../../../decisions/0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md) §1/§2, spec phase-d/23 `tasks/02`):**
`components/RaiseRequestModal.tsx` — mounted once at the app shell (`App.tsx`), opened by a
`window` `CustomEvent("agent-platform:raise-request")`. Two triggers dispatch it: the shell-level
**"Raise a request"** button in `Nav.tsx` (no repo pre-selected) and, since D15, Settings'
per-repo button in `ReposSection.tsx` (dispatches the event with `detail: {repoId}` instead of
POSTing). The modal collects `requestText` + `workKind` (the shared `WORK_KINDS` list it also
exports for `Dossier.tsx`'s level-1 kind-correction `<select>`) and performs the
`POST /api/orgs/{id}/dossiers` — the work-request intake, `pr_url` optional.

*(Layout superseded 2026-09-18 by "Session 2 built" under § design system; the wiring below still
holds.)* **Feature Dossier UI (phase-d/06 task 02 Step 7, done 2026-08-24):** `Dossier.tsx`
(`/app/orgs/:orgId/dossiers/:dossierId`). Since unit D15 the "Open Dossier" affordance no longer
POSTs directly — it opened the Raise-a-request modal above with the repo pre-selected; unit U1
(phase-b/39 `tasks/02`) removed the per-repo button, so the sidebar's *Raise a request* is the one
entry. Page title reads **Feature** (VD6, display-only). Polls
`GET /api/dossiers/{id}` every 3s while `status: "open"`; renders the five sections with
approve/reject (the three `approvals`-backed gates, reusing `approveApproval`/`rejectApproval`
from `Approvals.tsx`'s pattern) or ratify (sections 11/12, `POST .../sections/{s}/ratify`).
**Unit U15 (2026-09-23, spec phase-b/65 `tasks/04`, [ADR 0196](../../../decisions/0196-the-feature-brief-is-rendered-versioned-and-pinned-never-signed-never-blocking.md) §2):** `SectionCard` gains a `FeatureBriefLead` sibling block on §01/§03, above the *unchanged* `BaselineArtifact` call — the brief's version/staleness header, `meaning`, and `decisions_needed` as plain text, with `touches` joined against the level-1 gate's own already-computed dispatch for names (never re-derived). Every `SectionCard` and `RequestDecisions`' sectionless-gate list also render `FeatureBriefLogView` (exported from `Approvals.tsx`, the one shared "what happened so far" component — see its own row below) fed by `dossier.feature_brief_log`, no new fetch. A brief-less dossier renders both as `null` — byte-identical to a pre-U15 page.
**phase-b/15 (unit S3):** each persona line is an admin-only assignee `<select>` from
`GET /api/orgs/{id}/members` (`assignDossierPersona` → `POST .../assignments`); a non-admin sees the
assignee read-only. The Approve/Reject/Ratify controls are enabled for the assignee **or** any org
admin (`canAct`); a gate resolved by an admin who is not its assignee renders "Resolved by ‹name›
(substitute)" (inferred from `resolved_by`/`assigned_to`, no API flag). The self-service claim row
and `claimDossierPersona` are deleted.
**phase-b/17 (unit S6):** for the three covered personas an admin also sees an "Auto" checkbox
(`setAutoDelegation`/`clearAutoDelegation` → `POST｜DELETE .../auto-delegations`); with auto on, the
assignee `<select>` is replaced by "⚙️ Auto — enabled by ‹admin›" (a non-admin sees the same,
read-only). A gate whose `patch_data.auto === true` renders "⚙️ Decided by auto — delegated by
‹admin› · ‹model›" with the model rationale in a `<details>` — visibly distinct from both a plain
"Resolved by" and the substitute line (now "— standing in for the assignee", not "(substitute)"). The Approve/Reject controls stay enabled for a human
while such a gate is unresolved (auto locks no one out, VD6).
**unit D10 `tasks/06` ([ADR 0100](../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) §3):** `Level1Panel` renders the computed required-persona set at the level-1 gate — a per-persona checklist (each proposed persona pre-checked, with its one-line reason and the over-inclusive note), which the signer edits before approving; `approveApproval(gate.id, [...ratified])` sends the edited set. An empty selection shows the "no persona gates — proceeds to the go/no-go alone" hint. Once the gate is resolved the panel lists the ratified set → which gate each opened. The persona gates themselves (`feature_scope`/`feature_spec`/`test_coverage`/`ux_intent`/`security_review`, the last added by unit D17) now appear only after level-1 approval, and only for ratified personas; `REQUIRED_PERSONA_GATE` now lives in `src/copy.ts` and carries a plain-language ask for each rather than the wire name (`security_compliance` → "Sign off on the security and compliance rules"); the checklist renders `personaLabel(p)`, not the raw key, which is what it showed before 2026-09-09. **unit D15 (ADR 0104 §5, spec phase-d/23 `tasks/03` step 8):** `canAct` widens from "assigned architect or admin" to "assigned architect, product_manager or tech_lead, or admin" (`LEVEL_1_ELIGIBLE_PERSONAS`); a requester-self-block is **not** duplicated client-side (`requested_by` may be an email the SPA's `Me` does not carry) — a self-resolve attempt surfaces the server's `403` as the ordinary error banner. A "Work request" block renders `request_text`/`requested_by` when present, and a kind-correction `<select>` (options from the shared `WORK_KINDS` list `RaiseRequestModal.tsx` exports) seeds from `dispatch.work_kind`/`dossier.work_kind` and is sent as `approveApproval(gate.id, [...ratified], workKind)`'s third argument.
**phase-b/26 (unit S4), now also every Inbox card (unit S7 `tasks/02`):** under every gate —
in the Dossier **and** in `Approvals.tsx` — the shared `RecommendationsBlock`
(`src/components/RecommendationsBlock.tsx`) lists that gate's recommendations as distinct
"💬 Recommendation" rows (author + timestamp + italic body) and, while the gate is
`pending`, shows any member an input + "Add recommendation" button (`addRecommendation` →
`POST /api/approvals/{id}/recommendations`). A recommendation renders
nothing like a sign-off and never affects the gate.
Once `status: "closed"`, shows Step 10's next-steps handoffs — a link to Settings' invite flow, and
honest "not yet available" text for the VS Code extension (spec 07) and Slack (spec 08), both
unbuilt.

---

## 3. Plugin skills → CLI helpers

`claude_plugin/skills/<name>/SKILL.md`; the frontmatter `description` **is** the auto-trigger.

| Skill | Deterministic helper it calls | Reasoning done by | Extra scripts |
|---|---|---|---|
| `product-understanding` | `agent-cli onboard-repo`, `sync-docs` | the session | `scripts/run_pu.py` |
| `incident-learning` | `agent-cli impact`, **`report-run`** | the session | `scripts/run_incident_learning.py` |
| `change-impact` | **`agent-cli context`**, **`report-run`** | the session | — |
| `code-correction` | **`agent-cli context`**, **`apply-patch`**, **`report-run`** | the session | — |
| `feature-build` | **`agent-cli ready-work`** (Step 0, reads `asked_pending` once), **`admit-packet --approval-id --print`** (Step 1, writes the work file; or `--dossier-id` whole-set — never demands `test_plan`, unit D13 `tasks/03`), Mode A (the session tests each evidence item against the code; `## Mode A results`), **`ask --questions-file`** (Step 3, routed questions with options and a recommendation — and `flow`/`users`/`trade_off` for a 3+ step flow change, spec phase-b/98, plugin 0.7.5 — then stop), **`plan-context`**, **`apply-patch`**, **`report-run --dossier-id … --build-record`** (spec phase-b/93, plugin 0.7.0) | the session | — |
| `infrastructure` | `agent-cli infra-audit --cloud ...` | the `InfrastructureAgent` (LLM narration) | — |
| `devops` | **`agent-cli admit-packet --expected-type deployment_view`** (Step 1.5, before `pipeline-rerun-proposal` / `pipeline-author` — unit D13, ADR 0103 §6, spec phase-d/22 `tasks/05`), `agent-cli pipeline-audit`, `pipeline-rerun-proposal --packet-id`, `pipeline-author --packet-id` | the `DevOpsAgent` (LLM narration / proposal) | — |
| `sre` | `agent-cli sre-digest` | the `SREAgent` (LLM narration) | — |

`infrastructure`/`devops`/`sre` are Track C's cloud-operations skills (ADR 0061) — they shell to
`agent-cli` subcommands that run an LLM-backed agent in-process (unlike the native/session-
reasoning skills above them), so their "Reasoning done by" column names the agent, not the
session. **Unit D13 (spec phase-d/22 `tasks/05`, 2026-09-06):** `infrastructure`'s `infra-audit
--cloud` PRODUCES the `deployment_view` packet and has no Step 0 of its own (it consumes and
proposes nothing); `devops` CONSUMES it and gets the Step 0 above on every command that reaches
`hosted_client.post_cloud_proposal`; `sre` gets neither — a problem-finder that opens no approval
has no gate to guard (ADR 0061 §1, VD11, Review Note 9).

The four execution skills (`change-impact`, `code-correction`, `feature-build`,
`incident-learning`) end with a best-effort `agent-cli report-run` that posts a terminal run
record to the hosted backend (`POST /api/runs`, bearer PAT from `AGENT_PLATFORM_PAT`) — plugin
`0.5.0`, phase-b/13 / [ADR 0044](../../../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md).

Prerequisites every skill states: the target repo is onboarded (`codebase-map.json` +
`constitution/product/product-rules.md`) and `agent-cli` is installed from the pinned release
ref — `pip install "agent-platform @ git+…@<tag>"`, **not** an editable checkout (unit R2 /
[ADR 0052](../../../decisions/0052-runtime-distribution-is-a-private-org-scoped-marketplace.md),
[ADR 0054](../../../decisions/0054-connected-orgs-get-read-access-to-the-monorepo-for-runtime-resolution.md)).
`claude_plugin/README.md` § Prerequisites is the canonical list; `agent-cli doctor` checks it.

**The three native-reasoning skills carry a generated rules block** (unit D14 / spec
[phase-d/24](../../specs/phase-d/24-one-authored-source-per-agent/spec-plan.md),
[ADR 0106](../../../decisions/0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md)).
`change-impact`, `code-correction` and `feature-build` each hold the
agent's behavioural rules between `<!-- BEGIN/END GENERATED: agent-rules <agent> -->`
markers, rendered verbatim from `agent_core/agents/<agent>.py::SHARED_RULES` — the single
authored copy the subprocess path also composes into `DEFAULT_SYSTEM_PROMPT`. The block is
**never hand-edited**.

| Deterministic surface | `--write` | `--check` |
|---|---|---|
| `scripts/render_agent_rules.py` (stdlib only — reads `SHARED_RULES` with `ast`, imports nothing from the repo) | (re)renders each registered agent's block into its `SKILL.md` | exit 1 on drift (block ≠ `SHARED_RULES`), a missing marker pair, an empty/truncated rules block, or a native skill with no registered block; runs on **Stop** beside `spec_status_rollup.py` |
| `scripts/proddb.py` (stdlib only; operator-only, **not in the customer wheel** — ADR 0255; was `agent-cli proddb`) | downloads a read-only snapshot of the hosted app's production SQLite DB over the App Service Kudu VFS (SCM creds from the operator's own `az login`) and writes a data-quality digest: one JSONL at `--out` (default `./proddb-<UTCtimestamp>.jsonl`), `<out>.md` beside it, the snapshot at `--keep-db`; `uv run python scripts/proddb.py` | exit 1 when the fetch fails or the file is not SQLite; never writes back; run by hand, no hook |
| `scripts/render_help_docs.py` (stdlib only — reads `docs/help/*.md`, imports nothing from the repo) | renders the four customer help pages into `agent_monitoring/frontend/src/helpContent.generated.ts` | exit 1 on drift (generated module ≠ the markdown) **and** on any banned reference in a published page, naming file and line; runs on **Stop** beside `render_agent_rules.py` |

The six non-native skills (`product-understanding`, `incident-learning`, `infrastructure`,
`devops`, `sre`, `local-onboard`) get **no** block — they do no native reasoning step and have
no second copy to converge (ADR 0106 §5); they are the renderer's explicit allow-list.

---

## 4. Config file — `config/config.example.json` → `config/local.json`

| Key | Consumer |
|---|---|
| `llm.{provider,api_url,api_key,model,max_tokens,temperature,top_p,top_k}` | `cli_config.load_config` → `LLMConfig` |
| `llm.agents.<agent_name>.*` | per-agent override; unset fields fall back to `llm.*` |

Lookup ([ADR 0130](../../../decisions/0130-a-target-repos-config-file-never-shadows-the-platform-llm-table-or-redirects-a-platform-key.md)): `repo_root/config/local.json`, `repo_root/config/config.example.json`, `repo_root/config.json`, then the platform's own two files; a file with no `llm` key is skipped, and a target repo's `api_url` is ignored unless that file also supplies `api_key`. The image ships `config/config.example.json`.
| `guinea_pig.{repo,scan_root}` | F7 onboarding |
| `sandbox.{docker_image,timeout_seconds,memory,cpus,network}` | `cli_config.resolve_sandbox_config` → `sandbox.py` |
| `codebase_graph.{generator,binary,map_path,index_mode}` | map generation |

Agent-override keys: `product_understanding`, `change_impact`, `incident_learning`,
`code_correction`, `feature_planning`, `feature_build`, `pr_review`.

---

## 5. Environment variables (complete, grouped)

| Group | Variables | Effect |
|---|---|---|
| **Engine** | `AGENT_LLM_PROVIDER`, `AGENT_LLM_PROVIDER_<AGENT>`, `AGENT_LLM_MODEL_<AGENT>` | provider/model, globally or per agent (agent name upper-cased) |
| **Fireworks** | `FIREWORKS_API_KEY`, `FIREWORKS_API_URL`, `FIREWORKS_MODEL`, `FIREWORKS_PROVIDER` | legacy HTTP client |
| **Anthropic / SDK** | `ANTHROPIC_API_KEY`, `CLAUDE_AGENT_SDK_MODEL` | `ClaudeAgentSDKClient` |
| **Storage** | `AGENT_MONITORING_DB_BACKEND` (`sqlite`\|`postgres`), `AGENT_MONITORING_DB_PATH`, `SUPABASE_DB_URL`, `DATABASE_URL` | which store, and where |
| **Audit** | `AGENT_HISTORY_PATH` | JSONL location |
| **Sandbox** | `AGENT_SANDBOX_DOCKER_IMAGE`, `_TIMEOUT_SECONDS`, `_MEMORY`, `_CPUS`, `_NETWORK` | test-run limits; loosening is ask-first (K10) |
| **Orchestrator** | `AGENT_ORCHESTRATOR_CLI_COMMAND`, `_MAX_WORKERS`, `_MAX_PER_TENANT` | how jobs are shelled and throttled |
| **Digest scheduler** | `AGENT_DIGEST_INTERVAL_SECONDS` (default `3600`) | `DigestScheduler`'s wake interval — phase-d/08 task 02, [ADR 0023](../../../decisions/0023-digest-scheduler-is-a-thread-in-the-existing-process.md) |
| **Connector remediation** | `CONNECTOR_REMEDIATION_TIMEOUT_SECONDS` (default `20`) | the model-call timeout for the T1 Guide pass (`agent_core/connector_remediation.py`, unit R15 `tasks/01`, [ADR 0083](../../../decisions/0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md)) — a hang on this interactive screen fails open to the knowledge base. Engine/provider vars (`AGENT_LLM_PROVIDER=fireworks` + `FIREWORKS_API_KEY`) enable the model call; with none, the pass answers KB-only |
| **Connector remediation — external lookup** | `CONNECTOR_REMEDIATION_EXTERNAL_LOOKUP` (default `true`) | unit R15 `tasks/02`, ADR 0083 §4 — the per-deployment switch. `false` (or `0`/`no`/`off`) stops every call to `self.llm_client` inside the pass (KB-hit phrasing included); a KB/cache miss then returns `unclassified`'s shape rather than a per-class guess. The knowledge base and the shared cache (`connector_remediation_cache`, migration `0037`) still answer with it off — not load-bearing. Also gates T2's model-judged (non-deterministic-class) trigger and T3's escalation judgment (`tasks/03`) — T2's three fixed classes need no model and are unaffected |
| **Connector remediation — T3 escalation** | `AGENT_PLATFORM_ESCALATION_PUBLISH` (default **off**), `CONNECTOR_REMEDIATION_ESCALATION_RATE_LIMIT` (default `5`), `CONNECTOR_REMEDIATION_ESCALATION_RATE_WINDOW_SECONDS` (default `3600`), `AGENT_PLATFORM_REPO_ROOT` (default: process cwd) | unit R15 `tasks/03`, ADR 0083 §5, VD10, [ADR 0089](../../../decisions/0089-the-t3-escalation-git-gh-side-effects-are-an-injectable-publisher-off-by-default.md). `AGENT_PLATFORM_ESCALATION_PUBLISH` (`1｜true｜yes｜on`) swaps `api.py::ConnectorEscalationPublisher` for `_GitWorktreeEscalationPublisher` — **off by default, so a `/validate` call (the test suite included) builds the evidence and runs the dedup/rate-limit queries but never touches a working tree, a remote or `gh`, and creates no approval row** (`t3.status == "disabled"`). With it on, the publisher writes in a throwaway `git worktree` off `AGENT_PLATFORM_REPO_ROOT` (never that checkout's own `HEAD`/index), path-scoped-adds the one evidence file, pushes the branch and opens the PR. `CONNECTOR_REMEDIATION_ESCALATION_RATE_LIMIT`/`_WINDOW_SECONDS` are the rate-limit backstop (independent of the signature dedup, which has no limit of its own by design: one signature is always one open escalation, however many escalations that is over time) |
| **Scheduled audit runner** | `AGENT_SCHEDULER_POLL_INTERVAL_SECONDS` (default `60`) | `agent_core/scheduler.py::SchedulerLoop`'s wake interval — phase-4/03 task 02, mirrors ADR 0023's shape for `schedules` rows |
| **Sessions** | `AGENT_REPO_ROOT` | filesystem path to the connected repo, read once at `create_app()` — phase-d/09 task 02's local-mode-only resolution for the routes that touch `session-digests/*.md` (`close`, digest `PATCH`, `/api/files/context`); unset → those routes 503 rather than guessing a path. `SESSION_DIGEST_RETENTION_MONTHS` (default `6`) — `session_digest.compute_expires_at`, phase-d/09 task 01 D6 |
| **Secrets** | `AGENT_SECRETS_VAULT_PATH`, `VAULT_ADDR`, `VAULT_TOKEN` | `secrets.SecretResolver` |
| **GitHub** | `GITHUB_APP_ID`, `GITHUB_APP_PRIVATE_KEY`, `GITHUB_WEBHOOK_SECRET`; `GITHUB_APP_SLUG`, `GITHUB_APP_CLIENT_ID`, `GITHUB_APP_CLIENT_SECRET` (unit X1) | App auth + webhook signature. `GITHUB_APP_ID`/`GITHUB_APP_PRIVATE_KEY` are VyomGrid platform secrets (Key Vault references on the App Service), with the org's own secret store as the fallback — `SecretResolver` env-var-then-store ([ADR 0127](../../../decisions/0127-repo-access-runs-through-one-vyomgrid-owned-github-app-an-accepted-exception-to-the-credential-free-posture.md) §1). The last three serve only the install flow ([ADR 0128](../../../decisions/0128-the-install-callback-proves-the-installation-belongs-to-the-caller-through-github-user-authorization.md)): the slug builds the install URL (unset → start route `503`); client id + secret (`github-app-client-secret` via `SecretResolver`) prove ownership in the callback (unset → `github_app_not_configured` `503`). Slug and client id are identifiers, not secrets |
| **Azure Pipelines** | `ADO_PAT` (via `SecretResolver`, secret `ado-pat`); org/project from the Settings **Azure Pipelines** fields (`ado_organization`/`ado_project`) or `ADO_ORG_URL`/`ADO_PROJECT` | `pipeline_query_azure._resolve_pat` — the DevOps/SRE pipeline read (Build: read). The ADO Boards ticket credentials (`ADO_WEBHOOK_AUTH_HEADER`, `ADO_TRIGGER_STATE`) were retired with the ticket chain ([ADR 0226](../../../decisions/0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md)) |
| **Webhook catcher → hosted enqueue** | `AGENT_PLATFORM_API_URL`, `AGENT_PLATFORM_PAT` | when set, `adapters/_webhook_queue.enqueue_webhook_job` `POST`s `/api/jobs` (bearer PAT) instead of a local DB write — the catcher runs standalone with no DB ([ADR 0060](../../../decisions/0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md)). Same two vars `agent-cli report-run`/`report-baseline` already use |
| **Internal service credential** | `INTERNAL_CREDENTIAL_ENCRYPTION_KEY` | unit R21, [ADR 0191](../../../decisions/0191-the-hosted-worker-admits-packets-with-a-platform-minted-internal-credential-one-per-org-never-a-persons-pat.md) §2 — the Fernet key `auth.resolve_internal_credential` uses to encrypt/decrypt each org's internal admission credential at rest. Platform-wide (no `tenant_env`), resolved via `default_resolver()`, same Key Vault channel as `GITHUB_APP_PRIVATE_KEY`. **`AGENT_PLATFORM_PAT` is now two credentials sharing one variable name**: a developer's own human PAT on their machine, or — inside a hosted job's subprocess environment only, injected by the orchestrator, never set by hand — this org's internal credential |
| **Connectors** | `CONFLUENCE_BASE_URL`, `CONFLUENCE_EMAIL`, `CONFLUENCE_API_TOKEN`, `NOTION_API_KEY`, `SLACK_WEBHOOK_URL`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, `SMTP_USER`, `SMTP_PASSWORD` | F13 |
| **Notification links** | `AGENT_MONITORING_APP_BASE_URL` | deep link appended to an email/Slack notification body — phase-d/08 D6 |
| **Cloud grant issuer** — ✅ *built, unit R12 (`tasks/01`), live on `app.vyomgrid.com`* | `AGENT_CLOUD_ISSUER_URL`, plus the signing-key secret names resolved through `SecretResolver` | the OIDC issuer a customer's cloud trusts — **AWS and GCP only** ([ADR 0078](../../../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md) §1 as amended by [ADR 0080](../../../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md), [phase-b/30](../../specs/phase-b/30-customer-granted-cloud-access/spec-plan.md) `tasks/01`). More than one key must be publishable at once — rotation overlaps (publish before signing, retire after expiry) or every connected customer breaks at once |
| **Azure cloud grant anchor** — ✅ *built, unit R12 (`tasks/04`)* | `AGENT_AZURE_GRANT_UAMI_CLIENT_ID`, `AGENT_AZURE_GRANT_APP_CLIENT_ID` | the user-assigned managed identity in `rg-vyomgrid-prod` (attached to the `vyomgrid-dashboard` App Service) and our multi-tenant Entra app registration, which together form the Azure leg's federated identity credential ([ADR 0080](../../../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md) §2, [phase-b/30](../../specs/phase-b/30-customer-granted-cloud-access/spec-plan.md) `tasks/04`). **Both are identifiers, neither is a secret.** The Azure leg does not use `AGENT_CLOUD_ISSUER_URL` at all, and is unavailable off Azure compute — the adapter then returns `None` and falls back (ADR 0080 §4) |
| **Tenancy** | `TENANT_REGISTRY_PATH` | `tenant_registry.TenantRegistry` |
| **Graph / hooks** | `CODEBASE_MEMORY_MCP_BIN`, `CLAUDE_PROJECT_DIR` | map generation, hook scripts. A 2026-09-16 attempt to set `CBM_CACHE_DIR=/home/data/cbm-cache` for cross-restart persistence broke onboarding (cbm's cache-private ancestry check refuses App Service's SMB-mounted `/home`) and was reverted the same day — `docs/status/agent-context.md` § 2026-09-16 supersession entry |

Precedence in `load_config`: per-agent env → per-agent config → global env → global config →
built-in default. **Every value is resolvable without editing code** — that is the config-only-swap
property the seams exist to protect.

---

## 6. Other surfaces

| Surface | Entry file | Talks to the platform via |
|---|---|---|
| VS Code extension | `vscode_extension/src/extension.ts` | shells `agent-cli` for on-demand checks (unchanged); `vscode_extension/src/apiClient.ts` (global `fetch`, no new dependency) + `platformSession.ts` (bearer PAT in `SecretStorage`, `agentPlatform.signIn`/`signOut`) hit `GET /api/me` and `GET /api/approvals?status=pending` for the signed-in status-bar count — phase-d/07 task 01. `inboxPanel.ts` (Webview, reuses `markdown.ts`) + `repoFilter.ts` (client-side join against `GET /api/runs`, since `Approval` carries only `run_id`) add the approval inbox — `agentPlatform.openInbox` is the status-bar item's click target — phase-d/07 task 02. **The panel is READ-ONLY as of 2026-09-18** (reconciling the break ADR 0151 §4 introduced on 2026-09-17): it authenticates with a bearer PAT and every decision route now refuses one, so `approve`/`reject` could only ever return `403 "Decisions are made in the app…"`. Both `ApiClient` methods and the webview's Approve/Reject buttons are **removed**; each card deep-links into the app instead and says why. Reading the inbox is unchanged. Task 03 (spec now fully built): `repoFilter.ts`'s `filterRunsForRepo` surfaces in-flight (`status === "running"`) runs in the same panel, polled — a stand-in for spec 05's fleet-view UI — the web `Activity.tsx` view now exists (task 02 session 2a), but this extension panel has not been updated to point at it or at the live `/api/activity/stream`; `extension.ts` registers a `vscode://agent-platform.agent-platform-change-impact/openRun` URI handler that fetches `GET /api/runs/{id}/context` and reuses `parseDiffHunks` to jump to the run's first changed file/line (web → IDE); "Open in web" links use the canonical `/orgs/{org}/runs/{id}` URL for runs and the `#run-{run_id}` anchor `agent_monitoring/frontend/src/pages/Approvals.tsx` already renders for approvals (no per-id approval route exists yet, per spec 04); `agent_monitoring/frontend/src/pages/RunDetail.tsx` gets the matching "Open in IDE" link; `package.json`'s `contributes.menus["scm/title"]` adds a palette-independent entry point |
| Cloud webhooks | `cloud_deployment/agent_serverless/adapters/*.py` | `GitHubWebhookHandler` → validate/filter/resolve-tenant (in-memory) → `adapters/_webhook_queue.enqueue_webhook_job` (ADRs 0026/0059 — the pipeline *and* all enrichment I/O run later in the worker job). Full per-trigger contract: §6.1 below |
| Local cloud emulation | `{azure,gcp,aws}_local_runner.py` | same handler, local HTTP |
| Slack | `agent_monitoring/notifications.py` | outbound webhook only, unrouted broadcast (phase-d/08 D2) |
| Email | `agent_monitoring/notifications.py` + `agent_core/integrations/email.py` | per-org-member, stdlib SMTP; only fires when a caller passes `conn`/`org_id` (hosted mode) — immediate sends fire from the request path, digest-frequency sends are bundled by `DigestScheduler` and sent from its own thread (phase-d/08 task 02) |

---

### Deliberately unauthenticated routes — ✅ built, unit R12 (`tasks/01`, 2026-09-03) + R13 (`tasks/03`, 2026-09-04)

`GET /.well-known/openid-configuration` and `GET /.well-known/jwks.json`
([phase-b/30](../../specs/phase-b/30-customer-granted-cloud-access/spec-plan.md) `tasks/01`,
[ADR 0078](../../../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md) §1)
and `GET /api/cloud-grant-templates/aws?token=<JWT>`
([phase-b/31](../../specs/phase-b/31-connector-validation-evidence-and-failure-taxonomy/spec-plan.md) `tasks/03`,
[ADR 0084](../../../decisions/0084-customer-facing-cloud-artifacts-carry-per-grant-names.md) §3)
are the **only** routes in `agent_monitoring/api/` that are public by design. AWS STS and GCP STS
fetch the `/.well-known/` pair anonymously from outside during every credential exchange, and AWS
CloudFormation's own backend fetches the template URL anonymously when a customer opens a
quick-create stack — so putting them behind the session cookie or the PAT check (the default for
everything else here) makes them fail in production while passing every test. The `/.well-known/`
pair expose the issuer metadata and public signing keys and nothing else. The template route serves
one grant's CloudFormation document, gated by a **signed, short-lived (~30 min), purpose-scoped
`token` query parameter** (`auth.create_cloud_template_token` / `decode_cloud_template_token`,
HS256 over the deployment session secret) that carries `{purpose, org_id, cloud, exp}` and
**never the grant's audience** — the audience is in the served body, where it must be (it is the
trust-policy pin). A bad signature, a tampered payload, an expired `exp` or a wrong `purpose` are
one `403` with no body. Minting a token touches nothing on the grant, so re-issuing an expired link
(the panel's "new link" control, or just re-fetching `…/template`) never re-mints `audience` or
`external_id` ([ADR 0082](../../../decisions/0082-the-connect-flow-is-a-durable-delegable-server-side-record.md) §1).
`GET …/cloud-grants/aws/template` (admin, or a delegation capability for that grant — see below)
returns a `quick_create` block
(`console_url` / `template_url` / `stack_name` / `expires_in_seconds`) alongside the inline template;
download-and-upload stays the primary, always-visible path ([ADR 0082](../../../decisions/0082-the-connect-flow-is-a-durable-delegable-server-side-record.md) §4).

The grant surface itself is the opposite — `GET｜POST /api/orgs/{org_id}/cloud-grants`,
`PATCH｜DELETE /api/orgs/{org_id}/cloud-grants/{cloud}` (`tasks/01`; the `POST` and `PATCH`
bodies also carry `preflight_can_create_identity` — `yes｜no｜unknown` — since unit R14
`tasks/01`, [ADR 0082](../../../decisions/0082-the-connect-flow-is-a-durable-delegable-server-side-record.md) §2,
a `400` on any other value),
`GET /api/orgs/{org_id}/cloud-grants/{cloud}` (single-grant read, new in R14 `tasks/02`),
— every one of them returning `_cloud_grant_body`, which since 2026-09-05 also carries
**`aws_stack_name`**: the per-grant CloudFormation stack name
([ADR 0084](../../../decisions/0084-customer-facing-cloud-artifacts-carry-per-grant-names.md) §1),
derived server-side by `_helpers._aws_grant_stack_name` and `null` for a non-AWS grant or one
minted before `external_id` existed. It exists so the panel's revocation command names the stack
that actually exists; the SPA must never rebuild it from `AWS_STACK_NAME_BASE` in TypeScript.
Since unit R17 `tasks/03` (2026-09-05, [ADR 0090](../../../decisions/0090-cloud-grant-artifacts-are-idempotent-and-azure-revocation-is-org-scoped-by-default.md)
§3) it also always carries **`azure_role_removal_commands`** (`[]` for a non-Azure grant, or an
Azure one with no resolvable scope yet — the exact `az role assignment delete` lines for this org's
own access, mirroring `render_azure_grant_template`'s `assignments`, same "derived server-side,
never rebuilt in TypeScript" convention as `aws_stack_name`) and **`other_orgs_share_tenant`**
(`true` only for an `active` Azure grant with an `active` sibling grant sharing its
`azure_tenant_id` — a same-database, count-only read via `db.count_other_active_cloud_grants_by_tenant`,
`false` for every other cloud/status, computed on the single-grant `GET` and on `DELETE` only, never
the sibling's id/name/count — VD5). The single-grant `GET` is where the Connect-cloud panel's confirm
dialog reads it, **before** the irreversible click —
`GET /api/orgs/{org_id}/cloud-grants/{cloud}/template` and
`POST /api/orgs/{org_id}/cloud-grants/{cloud}/validate` (`tasks/02` AWS + `tasks/03` GCP +
`tasks/04` Azure — **all three clouds live; the `501` branch is gone**) — **admin-only for every
mutation**, with two deliberate exceptions: `GET /api/orgs/{org_id}/cloud-grants` requires **org
membership only** (amended in `tasks/05`, 2026-09-03; it was admin-only in `tasks/01`), and the
single-grant read / `…/template` / paste-back `PATCH` / `…/validate` are also reachable under an
R14 **delegation capability** for that one `(org, cloud)` (see *The delegation capability* below).
[ADR 0045](../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
gates configuration *mutation*, and a read is not a mutation — "which clouds are we connected to,
and are they healthy?" is state every member of the org should see, and the Connect-cloud panel's
read/write split is unbuildable without it (a member would get a `403` and see nothing at all).
Create, patch, template, validate and delete are all unchanged. None of them can return credential
material, because none exists. The **aws** branch of `…/template` now renders a **per-grant** IAM
role name — `VyomGridFederatedReadRole-<first 8 chars of external_id>` — and the same suffix on the
quick-create stack name (`cloud_credentials.aws_grant_role_name` / `aws_grant_stack_name`, unit R13
`tasks/03`, [ADR 0084](../../../decisions/0084-customer-facing-cloud-artifacts-carry-per-grant-names.md) §1).
It is **never a lookup key**: `validate_aws_grant` parses whatever ARN the customer pasted back, so a
grant deployed under the old bare name keeps validating untouched (Review Note 7).

**The AWS account/role split — ✅ built, unit R17, `tasks/01` (2026-09-05,
[ADR 0090](../../../decisions/0090-cloud-grant-artifacts-are-idempotent-and-azure-revocation-is-org-scoped-by-default.md)
§1).** `GET …/cloud-grants/aws/template` now takes a **required** `?account_state=new|existing`
query parameter with **no silent default** — omitting it, or passing anything else, is a `400`
naming the fix, matching R16's AWS-regions precedent. `account_state=new` renders
`cloud_credentials.render_aws_combined_template` — today's single-stack artifact, byte-identical in
shape, with `quick_create`. `account_state=existing` renders `render_aws_role_template` (the
`AWS::IAM::Role` alone, taking the account's OIDC provider ARN as a template `Parameter` rather than
a same-stack `{Ref}`) and adds `add_client_id_command` / `list_providers_command` to the response
body instead of `quick_create` — there is no quick-create link for this branch, since the provider
ARN is not known in advance. The signed public template route
(`GET /api/cloud-grant-templates/aws?token=…`, above) only ever backs the `new`-account quick-create
flow and always renders the combined template — the `existing` branch's role-only stack is deployed
by upload, never by that link. `render_aws_issuer_trust_template` (the provider alone) exists for
completeness but has no route of its own in this task; nothing here writes to a customer's account
(ADR 0090 §1's rejected custom-resource Lambda).
The **azure** branch of `…/template` is the one route here that does **not** require
`AGENT_CLOUD_ISSUER_URL`: the Azure leg federates through a managed identity in our own tenant
and our issuer has no part in it ([ADR 0080](../../../decisions/0080-the-azure-leg-federates-through-a-managed-identity-in-our-tenant-not-through-our-own-issuer.md)
§1), so it returns `200` where the AWS and GCP branches would `503`. It `503`s instead when
`AGENT_AZURE_GRANT_APP_CLIENT_ID` is unset — a deployment fault, not something the admin can
fix, which is why it is not a `400`.

`…/validate` is the **only** path to `status == "active"`, and it runs **on demand only**: one live
exchange plus one live read per granted scope. There is deliberately no scheduled re-validation, no
drift sweep and no "re-check daily" convenience — that is the poller
[ADR 0068](../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
forbids (VD4). `…/template` renders text only; it never reaches a customer's cloud, so
[ADR 0015](../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) is not in
tension.

**The delegation capability — ✅ built, unit R14, `tasks/02` (2026-09-04,
[ADR 0082](../../../decisions/0082-the-connect-flow-is-a-durable-delegable-server-side-record.md) §3).**
`POST｜DELETE /api/orgs/{org_id}/cloud-grants/{cloud}/delegation` are **admin-only + CSRF**
(`_require_org_admin`): the `POST` body is `{recipient}` (free text, name or email, ≤200 chars, `422`
otherwise; `409` if the grant is already `active`) and mints a signed single-purpose JWT
(`auth.create_cloud_delegation_token` / `decode_cloud_delegation_token`, HS256 over the deployment
session secret, `{purpose: "cloud-grant-delegation", org_id, cloud, jti, exp}`, **14-day** `exp`,
`auth.CLOUD_DELEGATION_TOKEN_TTL_SECONDS`) plus a copy-me link
`{base}/app/?delegation_token=…&org=…&cloud=…`. It is **never mailed**. The `DELETE` revokes now.
State is seven nullable columns on `org_cloud_grants` (migration `0035`:
`delegation_jti｜recipient｜issued_by｜issued_at｜expires_at｜opened_at｜revoked_at`), written only by
`db.set_org_cloud_grant_delegation` / `mark_org_cloud_grant_delegation_opened` /
`revoke_org_cloud_grant_delegation` — `audience` and `external_id` are in none of those statements, so
issuing or re-issuing never re-mints them (VD2). The wait state (`recipient｜issued_by｜issued_at｜
expires_at｜opened_at｜revoked_at｜active`) rides on every `_cloud_grant_body` as `grant.delegation`
(row-derived, `null` until issued, never the `jti` or the token).

The capability is enforced **server-side on every route it could reach**
(`_authorize_cloud_grant_action`), never by hiding client controls. It is accepted **only** for its
four operations, each for exactly its `(org, cloud)`: `GET /api/orgs/{org_id}/cloud-grants/{cloud}`
(single-grant read — new in `tasks/02`; the first capability read stamps `delegation_opened_at`),
`GET …/{cloud}/template`, `PATCH …/{cloud}` (paste-back — a body carrying `feature_scopes` or
`preflight_can_create_identity` under a capability is a `403`, not a silent drop: a link cannot widen
scope), and `POST …/{cloud}/validate`. A valid capability is checked against the row every request —
`jti` must still equal `delegation_jti`, and the row must be neither revoked nor past
`delegation_expires_at` — so a revoke or a re-issue lands within the same request cycle, no cached
allow. Every **other** route (`…/cloud-grants` list, `PATCH｜DELETE …/{cloud}`'s config paths, the
`…/delegation` routes themselves, and every non-grant route) keeps `_require_org_admin` /
`_require_org_membership` / `get_identity`; a delegation JWT presented there is not a PAT hash, so it
is a `401`. Paste-back / validate done under a capability record `updated_by` / `validated_by` as
`delegation:<jti>` — attributed to the link, never to the issuing admin. The delegate's browser view
is `ConnectCloud/index.tsx::DelegatedConnect`, rendered by `App.tsx` **instead of** the authenticated shell
when the URL carries `delegation_token`, before `fetchMe` — so a delegate never sees the sign-in
screen; an expired / revoked / tampered link shows a self-explaining dead-end with no org data and no
login funnel.

**`…/validate` also durably persists what it found — ✅ built, unit R13, `tasks/01` (2026-09-03,
[ADR 0081](../../../decisions/0081-connector-validation-evidence-is-durable-and-failures-are-classified.md)
§1/§2).** The route wraps its call to `cloud_credentials.validate_*_grant` in its own
`try/except`: the normal path (the customer's cloud answered — `active`/`invalid`/`pending`)
persists the full outcome (`checks`/`warnings`/`write_capable_roles`) via
`set_org_cloud_grant_validation`; a fourth status, **`status == "check_failed"`**, is
persisted instead — leaving that evidence untouched — only when the call raises an
exception the validators deliberately let escape (currently a missing optional SDK,
`ImportError`), never from anything the customer's cloud itself returned. `GET
…/cloud-grants` and `GET …/cloud-grants` (the read routes) now return that stored evidence
too, so `CloudGrantCard` in `components/ConnectCloud/` (its own module since R14
`tasks/01`, and its own file — `CloudGrantCard.tsx` — since the panel became a folder
on 2026-09-04; `Settings/` mounts it) renders from the fetched grant row rather than
from a validate response held in component state — the over-privilege warning (Azure's
`write_capable_roles`, or AWS/GCP's prose in `warnings`) survives a page reload, which it
did not before this unit.

**`…/validate` now also classifies the failure — ✅ built, unit R13, `tasks/02` (2026-09-04,
[ADR 0081](../../../decisions/0081-connector-validation-evidence-is-durable-and-failures-are-classified.md)
§3–§5).** The route persists the outcome's top-level `failure_class` (one of the ten
connector-generic classes in `agent_core/connector_failures.py`) into
`validation_failure_class`, and the validate response carries it as
`CloudGrantValidation.failure_class`; per-failing-check `failure_class` / `remediation` ride
inside `validation_checks`. `check_failed` writes leave it `null` (a platform-side failure is
not typed into the connector taxonomy). `Settings/` keys its failure message on the stored
class, not on `last_error` prose, and shows the exact `gcloud services enable …` line for
`service_disabled` (unit R14 `tasks/01` keeps that message keyed on the class, not on
message text, and renders R13's per-check classes on the class too).
`is_evidence_of_least_privilege` (`permission_denied` only) is the guard
any evidence surface must consult.

**`…/validate` now also returns a T1 Guide — ✅ built, unit R15, `tasks/01`–`02` (2026-09-04,
[ADR 0083](../../../decisions/0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md)).**
For a **non-`active`, non-`check_failed`** outcome the response carries `remediation`
(`CloudRemediationGuide` — the cause in plain words, the exact command, `retry_offered`,
`provenance`, deterministic `steps`), else `null`. `api.py::_attach_connector_remediation` calls
`agent_core.connector_remediation.guide(...)` — **the first LLM call reachable from the hosted
platform**, behind the `LLMClient` protocol, input-gated to ADR 0083 §2's six fields, fail-open. The
guide is **not persisted** (a per-attempt aid); a `model_pass_telemetry` row is (migration `0036`).
**`tasks/02`:** every call to the model is redacted first at the one egress call site
(`redact_text`/`_redact_document`, VD7 — known-value substitution over the grant's reference fields
plus a shape-based regex catch-all for ARNs, GUIDs, service-account emails and the 48-hex opaque
`audience`/`external_id` shape); a knowledge-base miss is checked against the org-wide
`connector_remediation_cache` (migration `0037`, keyed on class + a redacted signature, no
`tenant_id`) before any model call, so a second org hitting the same failure costs no egress (VD8).
`api.py::_DbRemediationCache` is the DB-backed `RemediationCache` `guide(...)` is called with.

**`…/validate` also gains `t2`/`t3` — ✅ built, unit R15, `tasks/03` (2026-09-04, ADR 0083 §1/§3/§5)
— UNIT R15 COMPLETE.** Same non-`active`/non-`check_failed` gate as `remediation`. `t2`
(`CloudRendererCorrection`, else `null`) fires deterministically for `scope_mismatch`/
`resource_conflict`/`input_invalid` — no model call — by re-invoking the SAME renderer that produced
the artifact the customer ran, from the grant's CURRENT structured values
(`api.py::_t2_render_correction` → `agent_core.connector_escalation.render_correction`); for every
other class, one added bounded judgment call (`connector_escalation.judge_escalation`, its own prompt
pair) may return `verdict == "rerender"` and trigger the same path. The grant drops to `pending`
(`db.set_org_cloud_grant_status`); `audience`/`external_id` are never re-minted. `t3`
(`CloudRemediationEscalation`, else `null`, **ops-facing only**) fires on `verdict == "renderer_bug"`:
`api.py::_maybe_escalate_connector_failure` dedups by `connector_remediation.cache_signature_and_redacted_text`
across **every** org (`db.find_open_connector_escalation`), rate-limits
(`db.count_recent_connector_escalations`), then — **only when `AGENT_PLATFORM_ESCALATION_PUBLISH` is
set** ([ADR 0089](../../../decisions/0089-the-t3-escalation-git-gh-side-effects-are-an-injectable-publisher-off-by-default.md);
otherwise `t3.status == "disabled"` and it stops here) — hands the branch, one evidence file and the
PR text to `api.py::ConnectorEscalationPublisher`, whose enabled form (`_GitWorktreeEscalationPublisher`)
writes in a throwaway `git worktree` (never this checkout's own `HEAD`/index), path-scoped-adds the
one file, pushes and opens the PR, and a **second producer** of R11's `pr_review` approval
(`db.create_pr_review_approval(..., persona="sre_ops", assigned_to=<resolved>)`) — no new approval
type, no migration. `approve_approval`/`reject_approval` branch on `persona == "sre_ops"` before
reaching R11's own unassigned `_approve_pr_review` path, gated by
`_require_pr_review_escalation_approver` (assignee-or-admin). Approving grows the shared
`connector_remediation_cache` so the next org with the same signature is answered with no lookup
(Criterion 10); **never merges or deploys the PR** (ADR 0064) — a human does that in GitHub, outside
the platform. `agent_core/connector_escalation.py` makes no git/`gh`/cloud-SDK call at all; every
write lives in `agent_monitoring/api/`, mirroring `_write_guardrail_rule_locked`.

**The evidence panel — ✅ built, unit R14, `tasks/03` (2026-09-04,
[ADR 0082](../../../decisions/0082-the-connect-flow-is-a-durable-delegable-server-side-record.md) §5 +
[ADR 0081](../../../decisions/0081-connector-validation-evidence-is-durable-and-failures-are-classified.md) §5).**
`api.py::_cloud_grant_body` now derives `validation_denial_is_evidence` (top-level) and per-check
`denial_is_evidence` from `connector_failures.is_evidence_of_least_privilege` — the client reads the
booleans, never re-deriving the rule. `components/ConnectCloud/` gains `OverPrivilegeBanner`
(rendered right after `cloud-grant-head`, a plain `<div>` — never a `<details>` — keyed on the stored
`over_privileged` class so the AWS/GCP prose-only signal is caught, not just Azure's
`write_capable_roles`; visible to members too) and `EvidencePanel` (rendered for `active` grants):
not-requested scopes shown as *not readable*; stored denials branched strictly on `denial_is_evidence`
— a *verified boundary* vs *inconclusive, in those words* for `service_disabled`; the pinning /
least-privilege check inversion stated inline (`checked: true` ⇒ over-privileged, matched by shape
not a fixed name set); per-cloud audit-trail links (CloudTrail / Cloud Audit Logs / Activity Log)
with the AWS assumed-role identity shape; a GCP script-output evidence note; a gathered-at date. No
probe runs on view (ADR 0068). The write-capable warning moved out of `ValidationReport` into
`OverPrivilegeBanner`.

**The AWS card's region multi-select — ✅ built, unit R16, `tasks/03` (2026-09-04,
[ADR 0087](../../../decisions/0087-aws-multi-region-reads-are-per-grant-and-never-silently-default.md)
§2/§3 — UNIT R16 COMPLETE).** The `PATCH /api/orgs/{org_id}/cloud-grants/aws` body carries
`aws_regions: string[]` (`CloudGrantUpdateRequest.aws_regions`, read-merge-write like `aws_role_arn`:
`null` keeps the stored value, `[]` clears it to unconfigured — never a fallback, VD2); `GET`/`POST`
`…/cloud-grants` echo it back as `aws_regions` on the grant body, `[]` when unset. In
`components/ConnectCloud/` the AWS `CloudGrantCard` gains `AWS_REGION_CHOICES` (a short closed
list, the same convention as `CLOUD_SCOPES`) rendered as scope-style checkboxes with a *Save regions*
button (`updateCloudGrant(..., { aws_regions })`, delegate-reachable — the server only 403s
`feature_scopes`/pre-flight on a capability, not this). `grantStep`'s AWS arm now requires
`aws_role_arn` **and** ≥1 region before advancing to `verify`, so the Verify button cannot render on
a region-less grant — the same precondition gate the ARN already used. `ValidationReport` groups the
check list by each check's `region` key (`CloudGrantCheck.region`, added by `validate_aws_grant`'s
per-`(scope, region)` probe) when present, and renders the flat list unchanged for GCP/Azure and
pre-R16 grants. `AWS_REGION_LIMITATION_COPY` and its two render sites are removed; GCP and Azure
cards are byte-for-byte unchanged.

**Connector result presentation — ✅ built, frontend-ux code lane (2026-09-10). Presentation only:
no route, contract or `CloudGrant`/`CloudGrantCheck` field changed, and no verification substance
moved.** Two new modules in `components/ConnectCloud/`:

- `ProviderResponse.tsx` — the single place a raw provider string reaches the screen.
  `RawProviderResponse` renders it **verbatim, selectable, monospace** behind a *"Show provider
  response"* `<details>` (`.cloud-raw-block`); `summariseDetail()` derives the one-line lead for a
  compact row and reports whether anything was left over, and the disclosure renders **only when
  something was** — a short detail is already its own verbatim text. `ProviderFailure` composes the
  hedged headline, the unrecognised-copy fallback and the raw block. Nothing here has a branch that
  truncates, edits or suppresses the provider's text ([ADR 0081](../../../decisions/0081-connector-validation-evidence-is-durable-and-failures-are-classified.md) §5,
  [ADR 0083](../../../decisions/0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md) §4.3 / VD11).
- `knownErrors.ts` — `KNOWN_ERROR_RULES` (12 ordered rules) + `matchKnownError()`, a **pure
  frontend display heuristic**. A match adds one **hedged** sentence ("This usually means…") above
  the raw block; a miss returns `null` and today's *"We do not recognise this error"* wording
  stands. It is **not** a classifier and nothing may key behaviour on it — `failure_class` and
  `denial_is_evidence` remain the server's, and this file gates no action, badge or content. A
  throwing pattern degrades to `null`, never to a blank panel.

`ValidationReport` now renders each check as `CheckRow` (one `.cloud-check-line`: icon · name ·
state badge · class badge, with the one-line outcome and the disclosure beneath) grouped by
`CheckGroup`, which says the two standing explainers — `CLOUD_UNVERIFIABLE_COPY` and the
least-privilege inversion — **once per group instead of once per row**. The three states, the
region grouping and the provisional hold are unchanged; `checkState()` is the extracted
three-state derivation, and `tests/agent_monitoring/test_connect_cloud_panel.py::test_validate_report_renders_three_states_not_two`
is re-anchored on `const CHECK_STATE_BADGE` to keep covering it. The stored `grant.last_error`
banner — the reload path, which previously carried no reading at all — now goes through
`ProviderFailure`. `EvidencePanel`'s two halves are `.cloud-evidence-card` sections with one
rhythm, its denials render through `DenialRow` (still branching **strictly** on
`denial_is_evidence`), and the gathered-at staleness line is unchanged and still never chased
([ADR 0068](../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)).
`RemediationGuide` routes `explanation` through `ProviderFailure` **only** when `guide.unrecognised`
is set — that is the one case where the field holds the provider's byte-equal text
(`agent_core/connector_remediation.py`, the `unclassified` branch); our own class prose still
renders as prose. `OverPrivilegeBanner` is untouched and still a plain `<div>`.

## 6.1 Adapter / trigger contract

**The contract every webhook trigger role satisfies.** One row per trigger role, from source.
Track C (units R6–R9), A1 (ticketing) and A2 (live incident ingestion) each **extend
this table** with a new row — they do not re-derive what a handler must do. Deploy shape:
one function per cloud, `POST /github-webhook` as its route (the ADO `/ado-webhook` row was retired, [ADR 0226](../../../decisions/0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md))
([ADR 0058](../../../decisions/0058-the-webhook-receiver-packages-as-one-function-per-cloud-with-multiple-routes.md)).
The handler's synchronous job is exactly authenticate → parse → filter → resolve tenant from
payload fields → **one** `enqueue_webhook_job(...)` call; every external fetch / DB query runs in
the dispatched worker
([ADR 0059](../../../decisions/0059-webhook-handlers-enqueue-payload-only-enrichment-runs-in-the-worker.md),
building on [0024](../../../decisions/0024-ticketing-webhook-is-first-auto-submitter-to-job-queue.md) /
[0026](../../../decisions/0026-github-pr-webhook-enqueues-instead-of-running-inline.md)). When the
catcher runs standalone in a customer's cloud, `enqueue_webhook_job` is **one authenticated
`POST /api/jobs` to the hosted API** (bearer PAT, `agent_core.hosted_client.post_job`) — no DB, no
queue in the function
([ADR 0060](../../../decisions/0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md),
built by phase-b/19 `tasks/02` 2026-08-30). When `AGENT_PLATFORM_API_URL` / `AGENT_PLATFORM_PAT`
are unset (catcher co-located with the platform), the same call resolves to a local
`orchestrator.enqueue_job` write — the seam decides. All three cloud entry points expose
the one `/github-webhook` route. `agent-cli package-webhook --cloud <c>` emits the per-cloud bundle.

| # | Trigger role | Source | Handler + method | Route | Auth scheme | Filter predicate | Tenant / org resolution key | Job `action` | Job argv contract |
|---|---|---|---|---|---|---|---|---|---|
| 1 | GitHub PR `opened` / `synchronize` / `reopened` | GitHub App | `GitHubWebhookHandler.handle_request` | `POST /github-webhook` | GitHub HMAC SHA-256 `X-Hub-Signature-256` (`validate_github_signature`) | `action ∈ {opened, synchronize, reopened}` (the `tenant_config.deployment_model == "A"` skip is dropped, unit R19, spec phase-d/30 `tasks/04`, 2026-09-17 — no more per-tenant mode to skip on) | `repository.full_name` → `TenantRegistry.lookup_by_repo`, else `installation.id` → `lookup_by_installation` (in-memory JSON scan, no request-path I/O) | `impact-pr` | `["--repo-full-name", <full_name>, "--pr", <number>, "--action", <action>, "--tenant-id", <tenant_id>]`, `enqueue_webhook_job("impact-pr", argv, org_id=tenant_id)` |
| 2 | GitHub `push` to a branch (D6 re-index) | GitHub App | `GitHubWebhookHandler._handle_push` (same method, dispatched on payload shape) | `POST /github-webhook` (shared) | same HMAC | `action is None and "commits" in payload and str(payload["ref"]).startswith("refs/heads/")` | **none in the request path** — the worker (`agent-cli reindex-push`) does the `remote_url` → `repo_connections` match + per-connection fan-out (ADR 0059 §3) | `reindex-push` (fan-out job) | `["--repo-full-name", <owner/repo>]`, `enqueue_webhook_job("reindex-push", argv, org_id=WEBHOOK_FANOUT_ORG)` (`"_webhook"` sentinel — the per-connection `onboard-repo` reindex jobs the worker then enqueues carry the real `org_id`) |

Deliveries that fail the **filter predicate** are a `200` no-op (`{"status": "ignored"}`) — an ADO
or GitHub hook that errors on uninteresting events gets disabled by the sender. A push that
passes the filter but matches no `repo_connections` row is **not** filtered out here: it enqueues
one `reindex-push` job that then exits 0 with "nothing to reindex" (the resolution is worker-side).

> **Note:** the argv cells are exercised by `tests/cloud_deployment/test_github_webhook.py`.

---

### The internal service credential — a third, scoped auth class (unit R21, [ADR 0191](../../../decisions/0191-the-hosted-worker-admits-packets-with-a-platform-minted-internal-credential-one-per-org-never-a-persons-pat.md), built 2026-09-22)

Not a sibling of "Deliberately unauthenticated routes" above — this caller **is** authenticated,
just not as a cookie or a human's PAT. `get_identity` (`agent_monitoring/api/_helpers.py:5515`)
resolves a bearer whose hash matches a live `internal_service_credentials` row to
`Identity(org_id=..., user_id=None, auth_source="internal")`. This identity reaches **exactly two
routes**, enforced at the identity layer itself (`_INTERNAL_CREDENTIAL_ALLOWED_PATH`, a regex on
`request.url.path`, not left to downstream checks): `GET /api/packets/{packet_id}` — the single-type
door `require_admitted_packet` calls — and, since 2026-09-28 (ADR 0191 §1 amendment),
`GET /api/dossiers/{dossier_id}/required-packets` — the whole-ratified-set door `_admit_ratified_set`
calls on the Design-phase `plan` job and on `cmd_build`'s Step-0 admission. Both routes share the
same `require_org_identity` dependency and neither branches on `identity.user_id`, so the internal
identity is treated identically by both once the path allowlist admits it. Every other path with this
credential is a flat `403` before any route handler runs, including reads like `GET /api/approvals`
that a human's PAT may use freely — and `GET /api/runtime/context` / `GET /api/runtime/ready-work`,
which the internal credential does not yet reach (owed, not broken — not yet exercised as a hosted
job under this credential). `user_id=None` by construction also means every persona/membership/gate
check this identity might otherwise reach degrades to its own `403`, never a `500` (verified:
`_require_assigned_or_substitute` guards every comparison on `identity.user_id and ...`).

Minted per org by `auth.resolve_internal_credential` (lazy mint = the backfill, lazy rotation at
90-day expiry minus a 7-day window, immediate cutover — no grace window), stored with both a
`token_hash` (the same `hash_api_token` the human-PAT bearer branch uses) and a Fernet-encrypted
`token_encrypted` (the platform must re-present the plaintext, unlike a human's hash-only PAT — the
retrievable-at-rest risk is named and accepted in ADR 0191 §2). Injected into a job's subprocess
environment as `AGENT_PLATFORM_PAT` by the orchestrator (`agent_core/orchestrator.py:233-260`) at
dispatch, per job — `require_admitted_packet` itself is unchanged; only the value a hosted job sees
differs from a developer's own PAT.

**Env var (added to §5 below):** `INTERNAL_CREDENTIAL_ENCRYPTION_KEY` — the Fernet key, sourced via
`agent_core.secrets.default_resolver()`, platform-wide (no `tenant_env`), same secret channel as
`GITHUB_APP_PRIVATE_KEY`.

---

## 7. Known deviations from the constitution (verified 2026-08-22)

Recorded here rather than silently tolerated. Neither is fixed — both are findings.

**Both D1 and D2 are now dev-sandbox-scoped.** They live in `scripts/bootstrap_repo.py`,
which since [ADR 0056](../../../decisions/0056-onboarding-is-job-a-only-the-deploy-demo-scaffolding-is-retired.md)
is an internal dev-sandbox script only — not a customer-reachable surface (the `agent-cli
deploy` subcommand that exposed it was deleted). The code is unchanged, so the findings
stand; they no longer describe a shipped onboarding path. The connected-org path
(`agent-cli onboard-repo` → `RepoOnboarder`) is not affected by either.

**D1 — `scripts/bootstrap_repo.py` bypasses the `LLMClient` seam.** It defines its own
`load_llm_config()` (Fireworks-only, reading `config/local.json` / env directly) and calls
`requests.post(config["api_url"], …)` inline, instead of going through
`cli_config.load_config` → `build_llm_client` → `LLMClient`. Consequence: the dev-sandbox
pipeline does **not** honor `AGENT_LLM_PROVIDER`, per-agent overrides, or the Claude Agent
SDK client — the config-only-swap property ([ADR 0005](../../../decisions/0005-llmclient-protocol-as-model-agnostic-seam.md)) does not hold on that
script. Every other LLM call in the repo does respect it.

**D2 — a stale path in `bootstrap_repo.py::…_product_rules`.** The eShop shortcut looks for
`META_REPO_ROOT / "specs" / "phase-0" / "03-product-constitution" / "templates" /
"eshop-product-rules.md"`, but `specs/` moved under `docs/constitution/specs/`. The file now lives
at `docs/constitution/specs/phase-0/03-product-constitution/templates/eshop-product-rules.md`, so
the `is_file()` check fails and onboarding a repo named "eshop" silently falls through to LLM
generation instead of copying the reviewed template.
