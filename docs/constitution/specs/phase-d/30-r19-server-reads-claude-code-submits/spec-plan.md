# Spec Plan: our servers read, Claude Code writes code and submits, and every step has one owner

**Phase:** D — Product Surfaces (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **R19** — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Governing ADRs:** [0149](../../../../decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) (the split),
[0151](../../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) (one owner per step, admin overrides, a token never decides),
[0152](../../../../decisions/0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md) (context read, submit, ready work),
[0153](../../../../decisions/0153-our-servers-never-change-or-run-a-customers-code-the-github-app-reads-and-comments-only.md) (servers never change or run customer code; GitHub App scope).
**Read all four in full first.** The places a task will look like it may take a cheaper branch and may not: 0151 §1's owner table and §4 (tokens refused), 0152 §3 (a failed submit is an error, not a spool) and §4 (marking ready queues nothing), 0153 §4–§5 (no merge, no PR, no patch, no command run).
**Status:** `built` · 2026-09-17 · unit R19 · decisions closed; **session A built 2026-09-17** (`tasks/01` + `tasks/02`, pytest owed to the user); **session B built 2026-09-17** (`tasks/03`, pytest owed to the user; the App's widened GitHub permissions — Pull requests: write, Actions: read — not yet accepted on installation `161611809`, owner said before committing); **session C built 2026-09-17** (`tasks/04`, the one migration `0057_drop_execution_switches`, pytest owed to the user, Postgres round-trip not run — no local instance); **session D built 2026-09-17** (`tasks/05`, no migration, pytest owed to the user — the 7 Evaluation Criteria verified with real output against a local bare-repo fixture instead); **session E built 2026-09-17** (`tasks/06`, no migration, pytest owed to the user — all 8 Evaluation Criteria verified with real output against a live `agent-cli serve` process); **session F built 2026-09-17** (`tasks/07`, the last task file, no migration, pytest owed to the user — 9 of 10 Evaluation Criteria verified with real output against a live `agent-cli serve` process, criterion 8's grep names two unrelated packet types out of scope, see the implementation log) — **all seven task files built, unit R19 complete** · stream `deployment` · ADRs 0151/0152/0153, VD1–VD15 · seven task files, six sessions A–F · tests owed per task (K7: no new tests unless the user asks).

---

## Start here

- **What this delivers, in one sentence:** the company and per-repo execution switches are gone. Every
  repo read and every non-code job runs on our servers against a per-run clone. Every gate is acted on
  by its one owning persona or the org admin, never by a token. A plan drafted in Claude Code lands in
  the app and is marked ready by the Tech Lead. Claude Code reads its context in one call and pulls
  the work ready for it. Our servers never merge, push, apply a patch or run a customer's commands.
- **The session unit is a named group — six sessions:**
  - **Session A — `tasks/01` + `tasks/02`** (owners). `01` puts the owner/admin check and the token
    refusal on every decision route; `02` removes the PM's duplicate approvals and turns plan approval
    into the Tech Lead's "ready to build". `01`'s criteria are verified in full before `02` starts —
    `02` reassigns gates that `01`'s check must already guard.
  - **Session B — `tasks/03`** (servers never change customer code; one GitHub token path).
  - **Session C — `tasks/04`** (remove the two switches). **The only migration in this spec.**
  - **Session D — `tasks/05`** (every hosted repo-reading job runs against the per-run clone).
  - **Session E — `tasks/06`** (the context read).
  - **Session F — `tasks/07`** (plan submissions, ready work, the CLI and the skills). Depends on 01, 02, 03 and 06.
- **Test baseline:** `669 passed` (the last recorded count; recent sessions deferred the suite). Record
  your own `uv sync --extra dev --extra monitoring && uv run pytest` before the first edit and say so if
  it differs. **An existing test that asserts a superseded behaviour** (any member resolves a gate,
  approval merges, approval applies a patch, `deployment_model` exists) **is updated to the new
  decision, never deleted to go green**, and named in the implementation log. Ask before adding a test.
- **What is genuinely wrong today, verified 2026-09-17 against source:**
  1. **Any org member resolves** `feature_spec_build`, `feature_build_pr`, `planning_question`,
     non-`sre_ops` `section_ratification`, `profile_ratification`, `code_correction_patch`,
     `policy_guardrail`, plain `pr_review` and `hold` on any gate (`agent_monitoring/api/_helpers.py`
     `approve_approval` :3919, `reject_approval`, `resolve_approval_decision` :4232). `POST
     /api/packets/{id}/sign` and `/packets/absent` check org membership only (`_app.py:4414`, `:4434`).
  2. **A PAT passes every decision route** — `_check_csrf` (`_helpers.py:4389`) is the only cookie/bearer difference.
  3. **Plan approval queues `build` on the hosted worker** against `/app` (`_approve_feature_spec_build_approval`, `_helpers.py:1038–1077`).
  4. **Approving `code_correction_patch` applies a patch and runs the repo's test command on our server** (`_approve_patch_approval`, `_helpers.py:867`); **approving a merge gate merges through the App** (`_github_pr_write(merge=True)`, `_helpers.py:766`, fallthrough at `:3969`).
  5. **Three GitHub token sources**: `pipeline.py::_model_b_installation_token` (org-level id), `git_credentials._github_adapter` (per-connection, org fallback), `pipeline_query_github._resolve_token` (`GITHUB_APP_INSTALLATION_ID` env). The App holds read-only permissions, so every write fails.
  6. **A plan drafted on a developer's machine is written to a local SQLite** (`plan_build.py::_run_feature_planning` :423–482).
  7. **Hosted jobs run with `--repo-path .`** = `/app` (audit F3: `_helpers.py:3569`, replay `:3908`; ADO webhook `plan` with no repo path, audit F5).
  8. **`deployment_model` is read by one line** (`azure_functions.py:92`) and stored in 15 files; `execution_mode` spans 19 files (grep over `agent_core agent_monitoring cloud_deployment claude_plugin vscode_extension/src`, excluding migrations).
  9. **No Settings screen assigns an org-scoped persona slot** — `GET|POST /api/orgs/{org_id}/personas` exists (`_app.py:445–480`), nothing in `agent_monitoring/frontend/src` calls it.
- **What is NOT absent, and must not be rebuilt:**
  - The owner/admin check shape: `_require_assigned_or_substitute` (`_helpers.py:1509`), `_resolve_org_persona_assignee` (`:2932`), `_require_cloud_change_approver`. **Reuse; do not write a second permission framework.**
  - Every read the context bundle serves already has a query behind an existing GET (ADR 0152 Context). **Compose them; do not write new SQL where a `db.` function exists.**
  - `POST /api/packets` (draft only), `supersede_packet` (`db_sqlite.py:4132`), `runs.packet_id` (migration 0048), ADR 0108's gate opening in `plan_build.py:~510–545`.
  - The per-run clone: `RepoOnboarder._clone` (`agent_core/agents/onboarding.py:535`) behind `git_credentials.resolve_git_credential`, as `cmd_open_dossier` already uses it (`agent_core/cli/dossier.py:70–75`).
- **Out of scope, named so nobody widens into it:** the `POST /api/schedules` allowlist gap (a separate bug, ADR 0149 Unaffected); GitHub App **event subscriptions** (ADR 0153 §1); Part B of the Mode A brief (section capture — its own unit); drafting agents for 02/04/06/08/09.
- **Carry-over in the working tree at synthesis time:** `scripts/trim_spec_plans.py` (modified) and `.github/workflows/trim-spec-plans.yml` (new) belong to another session. Do not build on them or revert them.

---

## Verified Decisions

Closed 2026-09-17 in the R19 Mode A session. **A task file states these; it never re-opens them.**

| # | Decision |
|---|---|
| **VD1** | **Owner table** is ADR 0151 §1, verbatim. Level-1 = PM; plan draft/ready/build, merge gates, `pr_review`, `code_correction_patch`, `policy_guardrail` = Tech Lead; `planning_question` = its tagged persona; `section_ratification` = `SECTION_ACCOUNTABLE_PERSONA[section]`; `profile_ratification` = PM; packet sign/absent = the type's producer persona (`feature_spec` → Tech Lead); `hold` = whoever may resolve that gate. |
| **VD2** | **The check** is "assigned to the slot, or org admin" — the existing `_require_assigned_or_substitute` shape. A dossier-bound gate reads `dossiers.claims_json`; a dossier-less gate reads `org_personas` for that persona. ADR 0104 §5's not-the-requester rule stays on level-1. |
| **VD3** | **`ALLOWED_ORG_PERSONAS`** becomes `sre_ops`, `tech_lead`, `product_manager`, `architect`. `org_personas.persona` is untyped `Text` (migration 0023) — **no migration**. The roster's `scope` field is not changed; the allowed-org list is its own explicit tuple with a comment citing ADR 0151 §2. |
| **VD4** | **Tokens refused**: every approve / reject / decision (all six verbs) / sign / absent / section-ratify / dossier-section-ratify route returns `403` when `identity.auth_source != "cookie"`, with detail `"Decisions are made in the app, not with an API token (ADR 0151 §4)"`. One helper dependency, `require_cookie_decider`, applied at the route; never an in-handler `if`. |
| **VD5** | **The `feature_spec` dossier gate is never opened again**: `product_manager` is removed from `RATIFIED_PERSONA_APPROVAL_GATE` and `COVERED_AUTO_PERSONAS`; `_approve_level_1_decision` sets dossier §03 to `ratified` on approve. **Gates already pending on existing dossiers drain naturally**: `"feature_spec"` stays in `DOSSIER_GATE_TYPES` so the PM (or admin) can still resolve one, and `_maybe_open_closing_gate`'s pending check lists `"feature_spec"` explicitly beside `RATIFIED_PERSONA_APPROVAL_GATE.values()`, with a comment citing ADR 0151. No migration, no data fix-up. |
| **VD6** | **Closing `feature_scope` fallback signer** becomes `product_manager` (was `LEVEL_1_DECISION_PERSONA` = architect). `LEVEL_1_ELIGIBLE_PERSONAS` becomes `("product_manager",)`; the constant name stays so callers need no rename. |
| **VD7** | **Approving `feature_spec_build`** signs the `feature_spec` packet (existing lines 1058–1065) and resolves the approval `approved`; it writes no task file to the hosted filesystem and calls no `enqueue_job`. The approval is created with `persona="tech_lead"` and `assigned_to` from the dossier's Tech Lead claim, else the org Tech Lead slot, else the earliest admin (substitute). |
| **VD8** | **No server write to a customer repo**: `_github_pr_write` loses `merge=True` (comment-only); approving `feature_build_pr`/`code_correction_pr` resolves the approval and does nothing on GitHub; `_approve_patch_approval` resolves `approved` and records `patch_data.ready_for_developer = true` without calling `apply_and_propose_patch`; `open_draft_pr` raises `RuntimeError` when the environment variable `AGENT_PLATFORM_HOSTED_WORKER=1` is set. **No such marker exists today** (checked `agent_core/orchestrator.py`, 2026-09-17): `JobWorkerPool._run_job` adds it to the `subprocess.Popen` `env` it launches every job with — the only place it is set. |
| **VD9** | **One GitHub token path**: `_model_b_installation_token` and `pipeline_query_github._resolve_token` both call `git_credentials.resolve_git_credential("github", org_id, connection, conn)`. `GITHUB_APP_INSTALLATION_ID` is deleted from code and `architecture/07`. A `403` from GitHub on a comment raises `RuntimeError("GitHub App installation has not granted 'Pull requests: write' — accept the updated permissions in the installation's GitHub settings (ADR 0153 §3)")`, recorded on the run and the approval. |
| **VD10** | **Removal list** is ADR 0149 § Consequences *Removed*, verbatim, plus `ALLOWED_DEPLOYMENT_MODELS` and the onboarding-interview `cloud.md` "`deployment_model` — always ask" line. **One migration** drops `org_runtime_config.deployment_model` (with its CHECK) and `repo_connections.execution_mode`, on both backends. The `runs.deployment_model` column stays (history) but is no longer written with a mode; ADR 0107's `"native"` literal stays. |
| **VD11** | **Hosted repo-reading jobs** (`plan`, `level-2`, `open-dossier`, scheduled `audit`/`sre-digest`/`infra-audit`/`pipeline-audit`, replay, recycle, ADO-webhook `plan`) take `--repo-connection-id` and clone through one helper, `agent_core/cli/_clone.py::per_run_checkout(org_id, connection_id)` — a context manager yielding a temp dir, deleted on exit, never at-rest. `--repo-path .` is never emitted by any hosted enqueue site. |
| **VD12** | **Context read** is `GET /api/runtime/context` exactly as ADR 0152 §1. `context_version = "sha256:" + sha256(json.dumps(sorted(items), separators=(",", ":")))` where each item is `[kind, key, version_or_hash]`. `hosted_client.get_runtime_context` is stdlib-only. |
| **VD13** | **Submit** is `POST /api/runtime/plan-submissions` exactly as ADR 0152 §3. Idempotency: `submission_key` stored in the packet's `payload_json`; a repeat with the same key in the same org returns `200` with the existing ids. The server helper is `agent_monitoring/plan_submissions.py::submit_plan(conn, org_id, identity, body)`; the hosted planning path calls the same function. **No migration.** |
| **VD14** | **Ready work** is `GET /api/runtime/ready-work` exactly as ADR 0152 §5, four lists `ready`, `sent_back`, `fix_ready`, `waiting_on_questions`, each item carrying `dossier_id` (nullable), `repo_connection_id`, `packet_id` or `approval_id`, and `reason` for `sent_back`. |
| **VD15** | **Pre-flight before tokens are spent**: `POST /api/runtime/plan-submissions?check_only=true` runs only the drafting-persona check and returns `204` or `403`, writing nothing. `agent-cli plan`/`level-2` on a developer's machine call it before constructing an LLM client. `agent-cli ready-work` prints the VD14 body as JSON; `agent-cli plan` gains `--supersedes-packet-id`. |

---

## Review Notes

The regressions that pass a naive reading of the criteria. **Read these now.**

1. **Guarding `/approve` but not `/decision`.** `resolve_approval_decision` reaches `approve_approval`/`reject_approval` for four verbs but handles `hold` itself — a check placed only inside `approve_approval` leaves `hold` open. Criteria test all six verbs.
2. **A permission check placed after a side effect.** `_approve_feature_spec_build_approval` used to write a file and enqueue before anything checked; `_approve_patch_approval` applied a patch. The check runs **first**, before any write — verify by calling as a non-owner and asserting no row, file or job changed.
3. **Refusing tokens on reads.** VD4 is decision routes only. `GET /api/approvals`, `GET /api/packets`, the three runtime routes must keep accepting a PAT, or Claude Code goes blind.
4. **The admin override silently skipping the requester rule.** Level-1's `_require_not_requester` applies to the admin too (ADR 0104 §5).
5. **An org slot overriding a dossier assignment.** When a dossier exists, `claims_json` decides; the org slot is only for dossier-less gates (ADR 0151 §2).
6. **Removing `execution_mode` but leaving the `local` branch alive under another name.** `report_over_http` and `awaiting_runtime` go with it; after `tasks/04`, `grep -rn "report_over_http\|awaiting_runtime\|local_onboard_command"` over source returns nothing.
7. **A clone that outlives the job.** ADR 0015's "never at-rest" is the one part not amended. The helper deletes on exit and on exception.
8. **A submit that spools.** ADR 0152 §3: a failed submit exits non-zero. Do not route it through `_spool` because `report-run` does.
9. **The work kind leaking into the context bundle.** ADR 0107 §4. The `dossier` block omits `work_kind`; a criterion greps the response.
10. **"Ready" computed from approval status alone.** A plan built already must leave `ready`; the join is `runs.packet_id` with `status='succeeded'` and agent `feature_build`.
11. **Leaving `--open-pr` in `devops/SKILL.md` as if hosted.** It stays valid in a developer's own session; the hosted refusal is by worker marker, not by removing the flag.

---

## Evaluation Criteria (spec level — each task file carries its own)

1. `uv run pytest` passes; the count is recorded, with every updated superseded-behaviour test named.
2. As a non-owner member (cookie), every gate type in VD1 returns `403` on approve, reject and all six decision verbs; as the owner and as the admin it succeeds. As a PAT caller, every VD4 route returns `403`.
3. `grep -rn "deployment_model\b" agent_core agent_monitoring cloud_deployment vscode_extension/src claude_plugin --include=*.py --include=*.ts --include=*.tsx --include=*.md | grep -v migrations | grep -v "\"native\"\|runs"` is empty; `execution_mode`, `local_onboard_command`, `awaiting_runtime`, `report_over_http` greps are empty.
4. `grep -rn "enqueue_job(\"build\"\|enqueue_job('build'\|merge=True\|apply_and_propose_patch" agent_monitoring` is empty.
5. No hosted enqueue site emits `"--repo-path", "."` (`grep -rn '"--repo-path", "\."' agent_monitoring cloud_deployment` empty).
6. `GET /api/runtime/context` for a seeded connection returns the five blocks, a stable `context_version` across two calls, and no `work_kind` key anywhere.
7. A plan submitted twice with the same `submission_key` creates one packet and one approval; a Tech Lead's cookie approve signs it and it appears under `ready`; a reject moves it to `sent_back` with the reason.
8. `claude plugin validate --strict` passes after the SKILL.md edits.
9. `map/05` has rows for the three runtime routes and the changed decision routes; `architecture/07`'s App permission line reads the four permissions of ADR 0153 §1.
