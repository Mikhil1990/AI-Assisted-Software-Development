# Task 01: Run Initiator, Per-Agent Stamps, Approval Resolver & Actor Filter

**Spec:** [Actor Chain & Attribution Trail](../spec-plan.md) — Implementation Plan steps 1–5, 7
(step 6, outward-artifact attribution, is dropped — D2 keeps attribution internal-only)

**Depends on:** [phase-d/01](../../01-accounts-orgs-and-repo-connections/spec-plan.md), complete —
`Identity` (with `.email`), org scoping, and the Alembic chain
(`agent_monitoring/migrations/versions/0001`–`0004`) all exist and this task builds on them.

All decisions answered: D1 (local-CLI actor = git `user.email`, else `unknown`), D2 (attribution
stays internal-only — no PR-comment change), D3 (chain depth is run → agent only, no tool-call
level), D4 (a resumed run keeps its original `initiated_by`; the resumer is captured separately via
`approvals.resolved_by`), D5 (`initiated_by` is a nullable FK to `users` for hosted/signed-in runs,
free text for local/anonymous), D6 (the approval-actor column is `resolved_by`, no `persona` column).

---

## ⚠️ Before you start — address these first

**1. Size check.** This is one task file covering five implementation-plan steps across a migration,
both DB backends, `agent_core/cli.py`, `agent_core/orchestrator.py`, `agent_monitoring/api.py`,
`agent_core/context/context_bus.py`, and four frontend files. That is at least as large as
phase-d/02's single task. If you cannot implement *and verify* all of it in one sitting, stop after
step 4 (`initiated_by` and `resolved_by` are populated and visible via the API) and say so — do not
start step 5 (rendering) or step 7 (filtering) without room to verify them.

**2. The hard part is not the column — it's the boundary the human is captured at, and there are
two different boundaries in this codebase.**
   - A **hosted, UI-initiated run** starts at `POST /api/jobs` (`agent_monitoring/api.py:713`,
     `api_create_job`), where `Identity.email` is available. But the run itself does not start
     there — `api_create_job` only inserts a `jobs` row. The actual `agent-cli <action>` subprocess
     is spawned later, asynchronously, by `JobWorkerPool._run_job` (`agent_core/orchestrator.py:203`),
     which has **no `Identity`** — it only has the `jobs` row. So the human captured at
     `api_create_job` must be persisted onto the **`jobs` row** (`jobs.initiated_by`, a new column)
     and read back by `_run_job` when it builds the subprocess argv.
   - A **local, direct CLI run** (`agent-cli review`/`impact`/`correct`/`plan`/`build`, `cli.py:70,
     146, 220, 352, 424`) has no `Identity` at all — it must resolve `git config user.email` itself
     (D1), falling back to `unknown`.
   - **Do not solve this by having `cli.py` "look up the current user."** That is exactly the
     regression the spec's own invariant names: an agent/CLI that resolves identity mid-run couples
     `agent_core/` to the hosted platform and gives a different answer on a resumed run. The correct
     shape: `api_create_job` captures once → `jobs.initiated_by` carries it → `_run_job` passes it
     down as an explicit CLI flag (e.g. `--initiated-by <value>`) → `cli.py`'s run-starting code uses
     that flag verbatim if present, and only falls back to the git-email lookup when the flag is
     absent (i.e., no job wrapped this invocation at all).

**3. `resolve_approval` gains an actor parameter that must reach it from three call sites, not one.**
`agent_monitoring/api.py:222` (`resolve_approval` in `db_sqlite.py:222`/`db_postgres.py`) is called
from `approve_approval`, `reject_approval`, **and** `_approve_patch_approval` (`api.py:150`, the
resume-pattern function `_approve_patch_approval` calls internally on both its success and failure
branches). All three need the resolving actor threaded in from the route handler
(`api_approve`/`api_reject`, `api.py:790,804`, and the HTML-form equivalents at `api.py:877,888`),
which already have `Identity` via `Depends(require_csrf_header)`. Missing one of the three call sites
means some approvals resolve with an actor and others silently don't.

**4. Per-agent stamps use one mechanism for all six agents, not per-model special-casing.** Only
four of `ContextBus`'s agent-produced fields have a dedicated Pydantic model
(`ProductUnderstandingContext`, `CodeCorrectionResult`, `FeaturePlanResult`, `FeatureBuildResult`);
`change_impact_report` is a plain string and `past_incidents` is a list with no per-run wrapper.
Adding a `produced_by` field to four models and leaving two fields unstamped is inconsistent. Use
`ContextBus.metadata["produced_by"]` — a `Dict[str, str]` keyed by the same field names
`RunDetail.tsx`'s `AGENT_SECTIONS` constant already uses (`product_understanding`, `past_incidents`,
`change_impact_report`, `code_correction`, `feature_plan`, `feature_build`) — set by each of
`cli.py`'s five `cmd_*` functions right after it assigns that field, to that command's own action
name. No new model class.

**5. `runs.initiated_by` is never rewritten (D4, append-only contract).** A resumed run's later
steps still show the original initiator. Do not add any code path that updates `runs.initiated_by`
after `record_run_start`.

**6. Migration, not raw DDL.** Per [ADR 0019](../../../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md),
new revision `agent_monitoring/migrations/versions/0005_actor_attribution.py`, chained after
`0004_org_agent_settings.py` — not hand-written `ALTER TABLE` in `db_sqlite.py`/`db_postgres.py`
init code.

**7. Re-check the baseline.** `uv sync --extra dev --extra monitoring && uv run pytest` before your
first edit. Record the count. Do not add tests unless asked (K7) — but do run the suite and report
the real result (A10).

---

## Steps

1. **`initiated_by` columns, migration + accessors, both backends.** New revision
   `0005_actor_attribution.py`: `runs.initiated_by` (nullable text — D5's free-text/local case;
   hosted case stores the `users.id` value as text, no enforced FK per D5's "nullable FK... or
   free-text" — a text column that *may* hold a user id keeps both backends and the local/no-DB-of-
   users case simple, matching how `tenant_id` already works), `jobs.initiated_by` (nullable text,
   same shape — the carrier between `api_create_job` and `_run_job`), `approvals.resolved_by`
   (nullable text). Update `AgentRunRecord` (`agent_monitoring/history.py:16`) to add
   `initiated_by: Optional[str] = None`, flowing into the JSONL line via the existing `_append`.
   `AgentHistoryEngine.start_run` (`history.py:45`) and `instrumentation.start_run_record`
   (`agent_monitoring/instrumentation.py:11`) both gain an `initiated_by: Optional[str] = None`
   parameter, threaded into `record_run_start` (`db_sqlite.py:78`, `db_postgres.py`).
2. **Populate `initiated_by`, `unknown` when absent.**
   - `api_create_job` (`api.py:713`): pass `identity.email or "unknown"` into
     `db.create_job(..., initiated_by=...)` — new column, new accessor parameter in `db.py` +
     `db_sqlite.py` + `db_postgres.py` together (A7).
   - `JobWorkerPool._run_job` (`orchestrator.py:203`): read `job["initiated_by"]`, append
     `--initiated-by <value>` to the subprocess `cmd` list before `argv`.
   - `cli.py`: add a shared `--initiated-by` argument (global, or repeated on each of `cmd_review`,
     `cmd_impact`, `cmd_correct`, `cmd_plan`, `cmd_build`'s subparsers). Each command's
     `start_run_record(...)` call passes `args.initiated_by` if given; if not given, resolve
     `git config user.email` via `subprocess.run(["git", "config", "user.email"], ...)` in the repo
     root, falling back to the literal `"unknown"` if the command fails or returns empty (D1).
3. **Actor stamp on result models.** In each of `cmd_review`, `cmd_impact`, `cmd_correct`,
   `cmd_plan`, `cmd_build` (`cli.py:70,146,220,352,424`), immediately after the line(s) that assign
   the corresponding `ContextBus` field, set
   `context.metadata.setdefault("produced_by", {})["<field_name>"] = "<action-name>"` — e.g.
   `cmd_correct` stamps `"code_correction": "correct"` and also `"past_incidents":
   "incident_learning"` if it re-derives incidents itself (check whether `cmd_correct` computes
   `past_incidents` fresh or receives it from an upstream context file — if the latter, do not
   overwrite an existing stamp already present in the loaded context, since the field was carried
   forward, not produced this run).
4. **`resolved_by` on approvals; thread the caller through all three resolve sites.**
   `resolve_approval` (`db_sqlite.py:222`, `db_postgres.py`) gains `resolved_by: Optional[str] =
   None`, sets the new column in the same `UPDATE`. `approve_approval`, `reject_approval`, and
   `_approve_patch_approval` (`api.py:150,163,181`) each gain a `resolved_by: str` parameter and
   pass it to every `resolve_approval` call they make. The four route handlers that call these
   (`api_approve`, `api_reject` at `api.py:790,804`, and the `/ui/approvals/...` form handlers at
   `api.py:877,888`) pass `identity.email or "unknown"`.
5. **Render the chain on run detail.** `RunDetail.tsx`: show `run.initiated_by` (or `"unknown"`)
   near the top, alongside the existing status badge. Extend the existing `AGENT_SECTIONS` render
   loop to read `context.metadata?.produced_by?.[section.key]` and show it as a small label next to
   each section heading when present (a section with no stamp is data carried forward from an
   earlier run, not produced by this one — render it unlabeled rather than guessing). Approvals:
   wherever a resolved approval is shown (approvals list/detail — check `Approvals.tsx` and the
   `/approvals` route in `api.py:865` for both the SPA and the HTML template path), show
   `resolved_by` next to `resolved_at`. Update `Run` and `Approval` in `types.ts` to add
   `initiated_by: string | null` and `resolved_by: string | null` respectively.
6. **Filter runs by actor.** `GET /api/runs` (`api.py:613`, `api_list_runs`) gains an optional
   `actor` query param, threaded into `db.list_runs` → `db_sqlite.py:148` / `db_postgres.py`
   (`AND initiated_by = ?` when given, same pattern as the existing `status` filter). `RunList.tsx`
   gets an actor filter control (a text input or a dropdown sourced from distinct `initiated_by`
   values already on the page — do not add a new distinct-actors endpoint, this is a client-side
   filter-and-refetch, matching how `status` filtering already works there).

---

## Evaluation Criteria

- [ ] A run started through `POST /api/jobs` records `initiated_by` = the caller's `identity.email`
      (verify: create a job as an authenticated identity, then `GET /api/runs/{id}` shows it)
- [ ] A local `agent-cli` run with git `user.email` configured records that email as `initiated_by`
      in both the JSONL line and the `runs` row; with `user.email` unset, both record `"unknown"`
- [ ] `runs.initiated_by` is never present as an empty string or `null` where a value was knowable —
      it is either a real value or the literal `"unknown"`
- [ ] Approving or rejecting an approval — through `/api/approvals/{id}/approve`, `/reject`, **and**
      the patch-approval resume path (`_approve_patch_approval`) — records `resolved_by` from the
      resolving identity in all three cases
- [ ] `GET /api/runs/{id}/context` shows `metadata.produced_by` mapping at least one field name to
      the agent action that produced it, for a run that actually computed that field itself
- [ ] `GET /api/runs?actor=<value>` returns only runs with that `initiated_by`; omitting the param
      is unchanged from today
- [ ] Resuming an approval never changes the parent run's `initiated_by` — only `resolved_by` on the
      approval itself records the resumer (D4)
- [ ] No PR-comment write path changed (D2) — `grep` the diff for the PR-comment code path and
      confirm it is untouched
- [ ] No tool/action-call-level attribution was added (D3) — the stamp exists only at the
      `ContextBus` field level, nothing inside individual tool invocations
- [ ] `uv run pytest` passes at the pre-change baseline count or higher
