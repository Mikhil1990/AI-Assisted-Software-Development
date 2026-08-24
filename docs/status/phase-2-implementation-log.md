# Phase 2 — Implementation Log

Dated entries only. Append; never rewrite an earlier entry. See
[docs/constitution/specs/phase-2/](../constitution/specs/) for the specs this log tracks.

---

### 2026-08-24 — phase-2/03 (Ticketing Intake), Mode A then task 01

**Mode A (decision session).** All six of phase-2/03's spec-local decisions (D1–D6) closed with
the user — see the spec's **Verified Decisions** section for the full table and rationale. D4 (is
this the job queue's first automatic submitter) was recorded as
[ADR 0024](../decisions/0024-ticketing-webhook-is-first-auto-submitter-to-job-queue.md) rather than
only in the spec, because it sets a pattern [phase-4/03](../constitution/specs/phase-4/03-scheduled-audit-runner/spec-plan.md)
and [phase-1/07](../constitution/specs/phase-1/07-serverless-webhook-adapters/spec-plan.md)'s own
item 12 gap can reuse. The spec's three `tasks/` files predated this session and still branched on
the open decisions ("only if Decision 3 puts write-back in v1") — rewritten in place against the
resolved text; the pre-existing draft was not implemented as-is. Spec status flipped to *decisions
closed 2026-08-24; ready to schedule*. Full detail in
[direction-wedge.md](direction-wedge.md)'s dated entry.

**Mode B, task 01 (Implementation Plan steps 1–3): normalized `Ticket` and ADO Boards client —
done and verified.**

- Test baseline before first edit: `uv run pytest` — **98 passed**.
- Files touched: `agent_core/models/ticket.py` (new — the `Ticket` pydantic model from the spec's
  Data Contract, plus an `is_thin` computed property for Verified Decision D5, not persisted),
  `agent_core/integrations/ado_boards.py` (new — `get_ticket(key_or_url, organization=None,
  project=None) -> Ticket`, following `github_api.py`'s module-function/`requests`/`RuntimeError`
  conventions; credentials resolved only via `agent_core.secrets.default_resolver().resolve("ado-pat",
  env_var="ADO_PAT")`, matching the precedent in
  `cloud_deployment/agent_serverless/adapters/azure_functions.py:122`), `tests/agent_core/test_ado_boards.py`
  (new — added after asking the user per K7, since the task's own step 5 calls for an offline
  fixture and there is no live ADO board to verify against otherwise; user confirmed).
- Evaluation criteria — all five met and verified:
  - `Ticket` carries no provider-specific field outside `provider`/`raw` — verified by
    `Ticket.model_fields.keys()` (`id, key, title, body, acceptance_criteria, labels, url,
    provider, raw`).
  - A real ADO work-item id/URL round-trips into a populated `Ticket` — verified by
    `test_get_ticket_round_trips_from_url` and `test_get_ticket_accepts_bare_id_with_org_project`
    against an anonymized fixture shaped like a real `GET .../_apis/wit/workitems/{id}` response.
  - Acceptance criteria normalize to a list from ADO's custom field — verified by
    `test_acceptance_criteria_normalize_to_a_list` (ADO's single HTML blob field splits into three
    list entries).
  - No credential is read from anywhere but `SecretResolver` — verified by grep: the only
    `os.environ.get` calls in `ado_boards.py` are for `ADO_ORGANIZATION`/`ADO_PROJECT`, which are
    identifiers, not secrets; the PAT is read exclusively through `_resolve_pat()`.
  - Exactly one provider exists in `agent_core/integrations/` after this task — verified by `ls`
    (`ado_boards.py` only).
- Test count after: `uv run pytest` — **105 passed** (98 + 7 new, no regressions).
- Nothing decided outside the recorded set above — D1–D6 already closed the open questions this
  task would otherwise have had to make assumptions about.
- **Map not updated this session, on purpose.** `agent_core/integrations/ado_boards.py` follows
  the codebase's existing `integrations/*` wildcard edge (already documented in
  [map/02-module-graph.md](../constitution/product/map/02-module-graph.md) — same lazy
  `agent_core.secrets` import pattern as `github_app.py`/`azure_functions.py`), so no new module
  edge exists to record. But nothing in the running system calls `get_ticket` yet — there is no
  webhook receiver, no `enqueue_job()` wiring, no env var actually read outside tests. Recording
  `ADO_PAT`/`ADO_ORGANIZATION`/`ADO_PROJECT` in the map now would describe a feature that isn't
  live. Deferred to task 02's session, when the receiver actually wires this client into a runtime
  path — that is the point the map should reflect it.
- **Next session starts at task 02** (`tasks/02-webhook-receiver-and-submit.md`, Implementation
  Plan steps 4–6): the webhook receiver, trigger-state filtering, and `enqueue_job()` submission
  (D2, D4, D5's thinness signal). Nothing left to settle first — D1–D6 are closed and task 01's
  client is in place for the receiver to call.

---

### 2026-08-24 — phase-2/03 (Ticketing Intake), task 02

**Mode B, task 02 (Implementation Plan steps 4–7): webhook receiver + `enqueue_job()` submission
— done and verified.**

- Test baseline before first edit: `uv run pytest` — **105 passed** (matches the count task 01's
  entry recorded).
- Files touched:
  - `agent_core/models/tenant.py` — `TenantConfig.github_installation_id` made `Optional[int] =
    None` (an ADO-only tenant has no GitHub installation), plus new `ado_organization: Optional[str]`
    and `ado_project: Optional[str]`. Additive; `TenantConfig`/`TenantRegistry` are not in
    `product-rules.md` §7's seam list and the only three importers (`models/tenant.py`,
    `tenant_registry.py`, `azure_functions.py`) were checked before the change — no ADR needed.
  - `agent_core/tenant_registry.py` — new `TenantRegistry.lookup_by_ado_project(project)`,
    following the shape of `lookup_by_repo`/`lookup_by_installation`. Keyed off project name, not
    org name: real ADO Boards service hook payloads carry `System.TeamProject` but not the
    organization name (unlike GitHub's `repository.full_name`), so org name lives on the matched
    `TenantConfig.ado_organization` instead and is passed to `ado_boards.get_ticket()`.
  - `cloud_deployment/agent_serverless/adapters/ado_boards_webhook.py` (new) —
    `validate_ado_signature` (constant-time compare of the full `Authorization` header against a
    configured shared secret — ADO service hooks use HTTP Basic Auth on the subscription, not
    GitHub's HMAC body signature) and `AdoBoardsWebhookHandler.handle_request(body_bytes,
    authorization_header)`: validate → parse → filter to `eventType == "workitem.updated"` and
    the configured trigger state (`ADO_TRIGGER_STATE` env var, default `"Ready for Spec"`, D2) →
    resolve tenant → fetch+normalize the ticket via `ado_boards.get_ticket` → fold D5's thinness
    signal into the `--request` text (no second flag-mapping layer, per step 6) →
    `enqueue_job("plan", argv, org_id=tenant.tenant_id)`. This is a new adapter for a new webhook
    source (ADO work-item events), not a per-cloud fork of `GitHubWebhookHandler`'s PR-event logic
    — product-rules.md §7 item 7's seam is about the latter, so no ADR was needed here either; the
    task's own step 1 asks it to be "modelled on" `handle_request`, not to extend that class.
  - `cloud_deployment/agent_serverless/local_runner.py` — new `simulate_ado_webhook()` (step 7),
    dispatched via `python local_runner.py ado`; exercises the trigger transition, a non-trigger
    event, and an invalid signature, all offline (the ticket fetch fails gracefully with no
    `ADO_PAT`/network, same as any real fetch failure — the handler returns an error dict rather
    than raising).
  - `config/tenants.example.json` — added `ado_organization`/`ado_project` to the example tenant.
  - `tests/cloud_deployment/test_ado_boards_webhook.py` (new — added after asking the user per K7,
    since `cloud_deployment` has zero existing pytest coverage of any webhook adapter and the
    task's Evaluation Criteria need an external signal; user confirmed). Imports `agent_serverless`
    via a `sys.path` insert of `cloud_deployment/` — that package is a separate `uv`-managed
    project (its own `pyproject.toml`, not part of the main dev install; see
    `cloud_deployment/README.md`), so this is the only way to exercise it from the main suite
    without a second `uv pip install -e .`.
- Evaluation criteria — all seven met and verified, each by its own test in
  `test_ado_boards_webhook.py` (see the task file's checklist for the exact mapping); "nothing
  executes synchronously" verified structurally (`grep` shows no agent import in the handler
  module) rather than by a runtime assertion.
- Test count after: `uv run pytest` — **111 passed** (105 + 6 new, no regressions).
- Nothing decided outside D1–D6 (already closed) plus one implementation-shape choice not covered
  by them: how to resolve an ADO tenant, since ADO payloads don't carry an org name the way GitHub
  payloads carry `full_name`. Resolved by keying `TenantRegistry` lookup off project name and
  carrying org name on the tenant config — recorded here and in `map/01-feature-map.md`/
  `05-surface-map.md`, not as a new ADR (additive, contained blast radius, not a listed seam).
- Map updated: `map/01-feature-map.md` F10's Gap line (queue's first automatic submitter is now
  live) and F11 (new `AdoBoardsWebhookHandler` paragraph, explicitly noting no deployed HTTP
  endpoint exists yet); `map/05-surface-map.md`'s "Other surfaces" table and env-var table
  (`ADO_PAT`, `ADO_TRIGGER_STATE`).
- **Not verified / explicitly deferred:** no Azure Functions v2 `@app.route` entrypoint was added
  — task 02's Steps stop at the local simulator (step 7), so there is no deployed path to smoke-test
  against a real ADO board; this mirrors task 01's ADO client, which also has no live-board
  verification available in this environment.
- **Next session starts at task 03** (`tasks/03-writeback-and-linkage.md`, Implementation Plan
  step 8 plus D6): write the resulting spec back as a ticket comment/attachment (D3), and thread
  `Ticket.key`/`Ticket.url` through so the eventual PR references the ticket (D6). Record the
  pre-work test baseline (`uv run pytest` — expect 111 passed) before the first edit.

---

### 2026-08-24 — phase-2/03 (Ticketing Intake), task 03

**Mode B, task 03 (Implementation Plan step 8, D3 + D6): spec write-back and PR↔ticket linkage —
done and verified. Spec is now fully built (tasks 01–03).**

- Test baseline before first edit: `uv run pytest` — **111 passed** (matches task 02's entry).
- Files touched:
  - `agent_core/integrations/ado_boards.py` — new `post_spec(ticket, spec_markdown, thin=False)`
    (step 1/2): posts a work-item comment via ADO's Comments REST API
    (`.../workitems/{id}/comments?api-version=7.1-preview.3`), org/project/id recovered from
    `ticket.url` via the existing `_parse_work_item_ref` regex (no new field needed on `Ticket`).
    New `AGENT_COMMENT_MARKER = "[agent-platform:spec]"` prefix on every posted comment (step 5 —
    greppable, distinguishes agent-authored comments from human ones). Raises `RuntimeError` on a
    non-2xx response — deliberately not swallowed here; task 03 step 3's "non-fatal" requirement
    is the *caller's* responsibility (`cmd_plan` catches it), not this function's, so a caller that
    forgets to catch fails loudly instead of silently losing the failure.
  - `agent_core/cli.py` — `cmd_plan` gained `--ticket-key`/`--ticket-url`/`--ticket-provider
    {jira,ado,linear}`/`--ticket-thin`. After writing `spec.md`/`task.md`, if a ticket key is
    given: (a) appends a `<!-- agent-platform:ticket key=... url=... -->` marker to the task file
    text before writing it — this, not a second CLI flag on `agent-cli build`, is how the ticket
    survives into a later `agent-cli build --task-file ...` invocation, since the task file is the
    only thing that actually crosses that gap in the current wedge (no DB link between a plan run
    and a later build run); (b) calls `ado_boards.post_spec()` wrapped in try/except — a failure
    logs a warning and prints to stderr but does not change the run's exit code or recorded status
    (step 3). New module-level `TICKET_MARKER_PREFIX`/`_TICKET_MARKER_RE`/`_extract_ticket_marker`
    near the top of `cli.py`. `cmd_build` calls `_extract_ticket_marker(task_file_content)` and
    passes the result into `FeatureBuildAgent(ticket_key=..., ticket_url=...)`.
  - `agent_core/agents/feature_build.py` — `FeatureBuildAgent.__init__` gained optional
    `ticket_key`/`ticket_url`, passed through to its `apply_and_propose_patch()` call.
  - `agent_core/agents/code_correction.py` — `apply_and_propose_patch()` /
    `_apply_and_propose_patch_locked()` gained optional `ticket_key`/`ticket_url` (step 4, D6).
    When set: the branch name becomes `{branch_prefix}/{sanitized_ticket_key}-{ts}` (sanitized via
    `re.sub(r"[^A-Za-z0-9_.-]+", "-", ...)` so a ticket key with spaces/slashes can't break `git
    checkout -b`), the PR body gets a `**Ticket:** [key](url)` line, and the PR title is prefixed
    `[key] `. `CodeCorrectionAgent` doesn't pass these yet — no ticket-triggered path exists into
    `agent-cli correct` today (it only ever runs off a diff/incident match), so wiring a CLI flag
    there would be speculative; the shared function already supports it the moment such a path
    exists.
  - `cloud_deployment/agent_serverless/adapters/ado_boards_webhook.py` — `handle_request`'s
    `enqueue_job("plan", argv, ...)` call now also passes `--ticket-key`, `--ticket-url`,
    `--ticket-provider ado`, and `--ticket-thin` (when `ticket.is_thin`) in `argv`.
  - New tests (added after asking the user per K7 — confirmed "Yes, add tests"):
    `tests/agent_core/test_ado_boards.py` (+3: `post_spec` posts a marked/thin-noted comment,
    raises on HTTP error), `tests/agent_core/test_code_correction_ticket_linkage.py` (new file, 3
    tests: ticket key threads into branch/PR, absent ticket key leaves both unchanged, a
    ticket key with spaces/slashes is sanitized), `tests/agent_core/test_cli_ticket_writeback.py`
    (new file, 5 tests: marker embedded in `task.md` and write-back called; write-back failure
    doesn't fail the run; the thin flag reaches `post_spec`; no write-back call when no ticket key
    is given; `cmd_build` extracts the marker and threads it into `FeatureBuildAgent`).
- Evaluation criteria — all five met and verified:
  - PM sees the spec without copy-paste — verified by `test_plan_embeds_ticket_marker_in_task_file`
    (asserts `post_spec` was called with the generated spec text).
  - Thin note present only for thin tickets — verified by `test_plan_thin_flag_reaches_write_back`
    plus `test_post_spec_posts_marked_comment`'s negative assertion (`"thin ticket" not in text`)
    for the non-thin case.
  - Write-back failure doesn't fail the run — verified by
    `test_plan_write_back_failure_is_non_fatal` (exit code 0, run status `succeeded`, spec artifact
    still on disk) with `post_spec` monkeypatched to raise.
  - Agent-authored comments distinguishable — verified structurally: `AGENT_COMMENT_MARKER` is
    asserted present in every `post_spec` test's captured comment text.
  - Resulting PR references the ticket key — verified by
    `test_ticket_key_threads_into_branch_name_and_pr` (branch prefix, PR title prefix, PR body
    line) and `test_build_extracts_ticket_marker_and_threads_to_agent` (the extraction/threading
    half, from task file to agent constructor).
- Test count after: `uv run pytest` — **122 passed** (111 + 11 new, no regressions).
- Nothing decided outside D3/D6 (already closed). One implementation-shape choice not covered by
  them: how the ticket key crosses from a `plan` run to a later `build` run, since this wedge has
  no DB link between the two (each is a separate `agent-cli` invocation, possibly minutes/days
  apart with a human approving the task file in between). Resolved by embedding the ticket as a
  marker inside the task file itself — the one artifact that already crosses that gap — rather
  than a second CLI flag a human would have to remember to pass to `agent-cli build`. Recorded
  here and in `map/01-feature-map.md` (F5/F6), not as a new ADR (additive, contained, not a listed
  seam — `agent_core/cli.py`'s `_extract_ticket_marker` is a pure parsing helper, not a fork of any
  existing seam-listed function).
- Map updated: `map/01-feature-map.md` F4/F5/F6 (new ticketing-intake Note rows) and F11 (task 03
  paragraph); `docs/status/connectors.md`'s ticketing row (⬜ not started → ⚠️ partial, ADO built);
  `docs/constitution/specs/README.md`'s phase-2/03 row (❌ Not built → ✅ Built); spec-plan's Status
  line and Start here section (task 03 done, spec fully built).
- **Not verified / explicitly deferred (both pre-existing, not new to this session):** no Azure
  Functions HTTP entrypoint exists for `AdoBoardsWebhookHandler` — still no way to smoke-test
  against a real ADO board in this environment; only ADO Boards is implemented (Jira/Linear
  clients don't exist), so this spec's write-back/linkage only actually fires for ADO-sourced runs
  today.
- **This closes phase-2/03.** No further session is queued against this spec; the next spec-lane
  session picks a different spec (phase-2/04 or a phase-d spec per §2.4 of `CLAUDE.md`).

## 2026-08-24 — phase-2/04 (Spec Approval UI): decisions closed, Task 01 implemented

**Mode A (decision session), then Mode B, task 01.** Both in one session, per the user's request.

**Decisions closed** (all 5 rows, no new ADR — each applies an already-decided root or is a
spec-local scope call): D1 (auth) — **required**, resolved by phase-d/01 (built 2026-08-23) and
[ADR 0020](../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md). D2
(inline/enqueue) — **`enqueue_job`**, de-risked by
[ADR 0024](../decisions/0024-ticketing-webhook-is-first-auto-submitter-to-job-queue.md) (same
day, phase-2/03). D3 (edit-before-approve in v1) — **no**, approve/reject only. D4 (edit
validation) — moot, falls away with D3. D5 (approval fatigue) — **two separate gates**, per HITL
model rows 4/8 (different personas, different stages). Recorded in spec-plan.md's new *Verified
Decisions* section and in `docs/status/direction-wedge.md`. Three `tasks/` files rewritten against
the resolved text (task 03 renamed `03-spec-renderer-and-editing.md` → `03-spec-renderer.md`).

**Real signatures diverged from the pre-implementation draft** — corrected during Mode B rather
than trusted from the task files: `approve_approval`/`_approve_patch_approval`/
`notify_approval_created` all now carry `org_id`/`resolved_by`/`actor_user_id`;
`FeaturePlanResult.task_file` is a single string, not an array (the spec's original Payload Shape
example used a `task_files` array and a nonexistent `--spec` flag — both corrected in
spec-plan.md's Payload Shape section before implementing against it).

**Type-name collision found and fixed before landing:** the spec's chosen approval type,
`"feature_spec"`, was already in use — `DOSSIER_GATE_TYPES` in `agent_monitoring/api.py` (ADR
0022, phase-d/06 task 02) uses that exact string for the Feature Dossier's PM ratification gate on
section 03, same `product_manager` persona, unrelated mechanism (`_approve_dossier_gate`, no
`build_argv`, no build). Reusing it would have silently misrouted both types through whichever
branch came first in `approve_approval`. Renamed to **`feature_spec_build`** everywhere (model
class `FeatureSpecBuildApproval`, DB functions `create_feature_spec_build_approval`, the stored
`type` value, the notification label) before any test ran against it. Caught by reading
`agent_monitoring/api.py` fresh during Mode B rather than trusting the spec's stale "Existing
System Fit" table, which predated ADR 0022.

- Test baseline before first edit: `uv run pytest` — **122 passed** (matches phase-2/03's
  close-out entry above).
- Files touched:
  - `agent_core/context/context_bus.py` — new `FeatureSpecBuildApproval` model beside
    `FeaturePlanResult` (`spec_markdown`, `task_file_content`, `repo_root`, `request_summary`,
    `build_argv_extra`).
  - `agent_monitoring/db_sqlite.py`, `db_postgres.py` — new `create_feature_spec_build_approval`,
    mirroring `create_patch_approval`'s shape exactly (persona `product_manager`).
  - `agent_monitoring/db.py` — both backend import blocks gained
    `create_feature_spec_build_approval` (missing this broke the first test run with an
    `AttributeError` — the router re-exports every DB function explicitly, by design).
  - `agent_monitoring/notifications.py` — `_LABELS["feature_spec_build"]` added.
  - `agent_core/cli.py` — `cmd_plan` gained unconditional `feature_spec_build` approval creation
    on `result.status == "planned"` (after `spec_path`/`task_path` are written, ticket marker
    included if present), mirroring `cmd_build`'s unconditional `feature_build_pr` creation.
    Deliberately **not** inside `FeaturePlanningAgent` — agents stay pure (`execute(context)`
    only); DB/approval creation is the CLI command's job, matching the existing `cmd_build`
    pattern the task file originally (and incorrectly) said to deviate from.
- Evaluation criteria — verified by a manual smoke run against the same fixture harness
  `tests/agent_core/test_cli_ticket_writeback.py` uses (stubbed LLM client, real git repo, real
  SQLite via `AGENT_MONITORING_DB_PATH`), not committed as a test per K7 (not asked):
  - A `planned` result leaves exactly one pending `feature_spec_build` approval — verified (1 row,
    `type == "feature_spec_build"`, `persona == "product_manager"`).
  - `task_file_content` matches the text written to `task.md` exactly (ticket marker path not
    exercised in this smoke run, but the same `task_file_text` variable feeds both) — verified.
  - `build_argv_extra == ["--repo-path", <repo_root>]` — verified.
  - A `needs_clarification` result creates zero approvals — verified.
  - `FeatureSpecBuildApproval` round-trips through `model_dump_json()`/deserialization — verified
    implicitly (the smoke run reads the stored JSON back via `json.loads` and checks every field).
  - **Not verified this session:** the `GET /api/approvals` auth-gating criterion (already true
    generically, per the existing `get_identity`/`require_csrf_header` dependencies — not
    something this task added, so not re-verified here) and any live-browser/live-auth check.
- Test count after: `uv run pytest` — **122 passed** (no regressions; task 01 added no new
  automated tests, per K7 — not asked, so none added).
- Map updated: `map/01-feature-map.md` F9's Types/Gap rows (new `feature_spec_build` type, and the
  explicit warning that approving one today falls through to the wrong generic branch until task
  02 lands); `map/04-data-contracts.md` §3 (`approvals.persona`) and a new §4 subsection for the
  `feature_spec_build` payload shape; `docs/constitution/specs/README.md`'s phase-2/04 row; spec
  status line and Start-here table (task 01 done, tasks 02–03 not yet built).
- **Explicitly not built this session** (in scope for a future task 02/03 session, not deferred
  silently): the `approve_approval` branch for `feature_spec_build` (`_approve_feature_spec_build_approval`,
  writing `task_file_content` fresh to `feature-plans/approved/<id>.md`, `enqueue_job("build",
  ...)`), the `job_id` column migration Task 02 needs, and the inbox renderer (Task 03). **Until
  Task 02 lands, approving a `feature_spec_build` row today falls through to `approve_approval`'s
  generic `gh pr merge` branch — wrong for this type** — flagged in both the spec's Start-here
  table and `map/01-feature-map.md`'s F9 Gap row so nobody discovers this by surprise.
- Next session starts at **Task 02 — Approve Triggers the Build**
  (`tasks/02-approve-triggers-build.md`), which must add the `feature_spec_build` branch to
  `approve_approval` before this type is safe to approve through the UI.

## 2026-08-24 — phase-2/04 (Spec Approval UI): Task 02 implemented

**Mode B, task 02** (`tasks/02-approve-triggers-build.md`), continuing the same-day session
that closed decisions and shipped task 01.

- Test baseline before first edit: `uv run pytest` — **122 passed** (matches task 01's close-out).
- Real code read fresh before writing, per the task's Before-you-start block: confirmed
  `approve_approval(conn, org_id, approval_id, resolved_by, actor_user_id=None)` and
  `_approve_patch_approval(conn, approval, org_id, resolved_by)` signatures; confirmed
  `enqueue_job(action, argv, org_id=...)`'s real signature in `agent_core/orchestrator.py`.
- **Task file's step 7 was stale and would have shipped a crash**: it claimed reject "already
  works generically" for `feature_spec_build`. Tracing `reject_approval`'s generic fallthrough
  shows it always calls `_run_gh(["pr", "comment", approval["pr_url"], ...])` — `feature_spec_build`
  approvals have no `pr_url` (same as `code_correction_patch`), so rejecting one would have hit
  `_run_gh`'s `except Exception` catch-all (subprocess rejects a `None` arg), returned `code=-1`,
  and raised `RuntimeError`. Fixed by folding `feature_spec_build` into `code_correction_patch`'s
  existing no-PR reject branch (same file, `reject_approval`) rather than trusting the task file's
  claim. Caught before landing, not discovered by a user rejecting a spec.
- Files touched:
  - `agent_monitoring/api.py` — new `_approve_feature_spec_build_approval(conn, approval, org_id,
    resolved_by)`: parses `patch_data` into `FeatureSpecBuildApproval`, writes
    `task_file_content` fresh to `<repo_root>/feature-plans/approved/<approval_id>.md`, builds
    `build_argv = ["--task-file", <path>] + build_argv_extra`, calls `enqueue_job("build",
    build_argv, org_id)`. On `enqueue_job` raising, resolves the approval `"enqueue_failed"` (a
    status distinct from `"approved"`, per the invariant `_approve_patch_approval` sets) with the
    exception text as `reason`, and marks the run `failed` — mirrors `_approve_patch_approval`'s
    failure handling. Registered as a third branch in `approve_approval` (`"feature_spec_build"`,
    alongside `"code_correction_patch"` and `DOSSIER_GATE_TYPES`) and folded into
    `reject_approval`'s no-PR branch (see above).
  - `agent_monitoring/db_sqlite.py`, `db_postgres.py` — `resolve_approval` gained an optional
    `job_id: Optional[str] = None` kwarg, written into the new column; both backends mirrored
    identically (ADR 0007's seam), no signature divergence.
  - `agent_monitoring/migrations/versions/0011_approval_job_id.py` — new revision, additive
    nullable `approvals.job_id TEXT`, following `0003_tenant_scoping_backfill`'s style (per ADR
    0019, both backends share the same Alembic migration).
- Evaluation criteria — verified with a standalone smoke script (not committed, per K7 — not
  asked) exercising `agent_monitoring.api.approve_approval`/`reject_approval` against a real
  SQLite DB built via `db.get_connection()` (migrations run to head automatically) and a real
  `FeatureSpecBuildApproval` payload:
  - Approving a pending `feature_spec_build` approval returns with `job_id` recorded on the
    resolved row, status `"approved"` — verified.
  - A fresh file exists at `feature-plans/approved/<approval_id>.md` under the approval's
    `repo_root`, containing exactly the stored `task_file_content` — verified byte-for-byte.
  - The queued job's stored `args_json.argv` is exactly `["--task-file", <that fresh path>] +
    build_argv_extra` — verified. **Not verified**: an actual `JobWorkerPool` picking up the job
    and running `agent-cli build` end to end — no worker was started in this smoke run, matching
    task 01's level of verification (argv shape confirmed, live execution not exercised).
  - Forcing `enqueue_job` to raise resolves the approval `"enqueue_failed"` (not `"approved"`)
    with a reason, and the associated run resolves `"failed"` — verified.
  - Rejecting a pending `feature_spec_build` approval with a reason resolves it `"rejected"`,
    persists the reason, writes no file, and submits no job (job count unchanged) — verified;
    this is also what caught the stale step-7 claim above, since the reject call would otherwise
    have raised.
- Test count after: `uv run pytest` — **122 passed** (no regressions; no new automated tests
  added, per K7 — not asked).
- Map updated: `map/01-feature-map.md` F9 (Core/Persists/Escalates-to/Gap rows — task 02 done,
  task 03 renderer still open); `map/04-data-contracts.md` (`approvals.status` gained
  `enqueue_failed`; `approvals.job_id` new column note); `docs/constitution/specs/README.md`'s
  phase-2/04 row; spec-plan's Status line and Start-here table (task 02 done).
- **Explicitly not built this session:** the inbox renderer (Task 03) — a `feature_spec_build`
  approval today renders through the inbox's generic view, not a dedicated spec/task-file reader;
  no edit-before-approve UI (out of v1 scope per Verified Decision 3, not deferred silently).
- Next session starts at **Task 03 — Spec Renderer, Approve/Reject Only**
  (`tasks/03-spec-renderer.md`).

## 2026-08-24 — phase-2/04 (Spec Approval UI): Task 03 implemented — spec feature-complete

**Mode B, task 03** (`tasks/03-spec-renderer.md`), frontend-only per its Before-you-start block.

- Test baseline before first edit: `uv run pytest` — **122 passed** (matches task 02's close-out).
- **Step 2 (gate the inbox behind auth) needed no code change**: read `App.tsx` fresh first — every
  route already waits on `fetchMe()` and renders `SignInScreen` on a 401 before any route content
  mounts (not per-route, the whole SPA shell), and `GET /api/approvals` already requires
  `get_identity`. Confirmed this satisfies the task's auth criterion rather than assuming it and
  adding a redundant guard.
- Files touched:
  - `agent_monitoring/frontend/src/pages/Approvals.tsx` — added an `isFeatureSpecBuild` branch
    beside the existing `isPatch` branch: parses `patch_data` into `spec_markdown`,
    `task_file_content`, `request_summary`, `repo_root` (matching the Payload Shape section
    exactly — no new fields invented), renders `spec_markdown` and `task_file_content` verbatim in
    `<pre className="report">` blocks (the same no-reformatting pattern `SessionDetail.tsx` already
    uses for `digest_markdown` — this codebase has no markdown-to-HTML renderer, so plain `<pre>`
    is the existing convention, not a shortcut). Card header and approve-button label get a third
    case (`"Spec pending approval to build"` / `"Approve & build"`). No new component, no new
    route, no edit affordance — the existing generic `approveApproval`/`rejectApproval` calls are
    reused unchanged.
  - No backend, `types.ts`, or `api.ts` change — `Approval.patch_data` was already `string | null`,
    generic enough for the new payload without a type change.
- Evaluation criteria:
  - A pending `feature_spec_build` approval renders `spec_markdown` and `task_file_content` inline
    — verified by code (the parse/render path mirrors the already-verified `isPatch` branch;
    payload field names checked against the spec's Payload Shape section and task 01's stored
    fields).
  - Unauthenticated request does not see spec content — verified by code read (`App.tsx` boot +
    `get_identity` dependency on the route), **not** a live unauthenticated HTTP request or browser
    session — this sandbox cannot bind a listening port, the same limitation flagged in
    phase-d/05's task 02 log entries. Recommend a manual check before this ships to a real user.
  - Approve/Reject work through the existing generic actions, no new endpoints — verified by
    inspection: no new route added, `approveApproval`/`rejectApproval` calls unchanged.
  - No edit affordance — verified: the diff only adds read-only rendering.
  - `tsc --noEmit` — clean (no output). `vite build` — clean, `52 modules transformed`. `uv run
    pytest` — **122 passed** (unchanged; no backend touched, no new tests added per K7 — not
    asked).
- Map updated: `map/01-feature-map.md` F9's Gap row (task 03 done, spec now feature-complete).
  Spec-plan.md: Status line, Start-here table row 3, Planned Scope rows 2/3/5, Success Criteria
  checkboxes, and Review Notes (records the auth-gate finding and closes the task 01/02 review
  question — confirmed no parallel resume path). `docs/constitution/specs/README.md`'s phase-2/04
  row.
- **Not built, and correctly so per Verified Decision 3**: edit-before-approve, the
  `PATCH /api/approvals/{id}/payload` route, `edited_payload`/`edited_at` columns.
- **This closes phase-2/04.** All three tasks done; the spec's Success Criteria are all checked
  (one item — live unauthenticated verification — checked by code reading rather than a live
  request, flagged above rather than silently passed). Next spec-lane session picks a different
  spec per `runbook.md` (phase-2/03, or a phase-d spec per CLAUDE.md §2.4).
