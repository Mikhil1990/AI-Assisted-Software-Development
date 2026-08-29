# Stream ledger: agents — context sharing & management

One of the four session streams ([CLAUDE.md §10](../../CLAUDE.md)). Dated ledger —
append, never rewrite.

**Scope:** how the six agents acquire, share, and bound context — `agent_core/context/`,
the `LLMClient` protocol seam, per-agent model/config, prompt assembly, the codebase
graph as a context source, what each agent is and isn't allowed to see. Docs-lane
only: design questions, ADRs, and spec notes here; agent code goes through the spec
lane or `/tech-change` locally.

**Related authoritative docs:**
- Seam: `LLMClient` protocol — [CLAUDE.md §8](../../CLAUDE.md), `agent_core/models/client.py`
- What each agent does → [docs/architecture/blocks/](../architecture/blocks/README.md)
- Wiring → [docs/constitution/product/map/](../constitution/product/map/README.md)

## Entries

### Stream opened (2026-08-27)
Created alongside the §10 session model. No open items yet — see
[backlog.md](backlog.md).

### Phase re-cut for separability — the unit catalog (2026-08-28)

Docs lane, stream `agent-context`. Took the top queued item in
[backlog.md](backlog.md); it is now checked off.

**Delivered.** [roadmap/unit-catalog.md](../roadmap/unit-catalog.md) — 28 units across six navigational
tracks, no order, every unit answering the four-part separability test in writing with a done-condition
stated as a named command and its expected output. Plus three ADRs:
[0041](../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md) (the re-cut),
[0039](../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) (closes
[#16](../vision/open-questions.md)) and
[0040](../decisions/0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md) (closes
[#22](../vision/open-questions.md)). [#20](../vision/open-questions.md) is closed by 0041. Full reasoning
in [direction-wedge.md](direction-wedge.md)'s entry of the same date; this ledger records what it means
for the agent/context stream.

**What this stream now owns.** Track D in its entirety — **D1** (baseline object + `Section` entity with
`ratified_against_version`), **D2** (persisted section→artifact correspondence edges, Phase C re-aimed
from this repo's docs at a customer's), **D3** (staleness propagation, unblocked today by ADR 0039),
**D4** (the after-the-code half — release sign-off over sections 07/11), **D5** (the greenfield vision
section, new work no spec covers). Also **P2** (native skill runs reaching run history — the ADR 0032
defect, and the "most-used path is the least observed" gap), **P5** (session/org context memory),
**P6** (cost and prompt-version telemetry), and Track A.

**Two findings worth carrying forward.**

1. **D4 is much smaller than it reads.** Its drafting agents already exist: `agent-cli infra-audit`
   (phase-4/02, including `--live` Azure query) derives the deployment view = arc42 section 07, and the
   compliance/architecture audit (phase-4/01) derives risks = section 11. What is missing is only the
   sign-off object on top. The after-the-code half has been described as unowned and unscheduled since
   the roadmap was written; the agent work for it was quietly built in August.
2. **D1 was proposed to the user as two units and merged into one, deliberately.** A baseline object with
   no `Section` entity is a blob nobody can ratify *against*, so splitting them yields two units where
   neither alone passes separability test 3. The user agreed. If a later session wants them split, that
   argument is what it has to beat.

**Not done, and not assumed.** `phase-d/06`'s dossier is now the generalisation target (ADR 0040) but
nothing has been generalised — D1 and D5 are the units that do it. No code was written. No spec was
renumbered. No `tasks/` files were created; each unit still needs its own Mode A session before it is
buildable.

**Where the next session in this stream starts.** Nothing in the catalog is decision-complete-and-unbuilt
in Track D — every unit here needs Mode A first. **D2 is the cheapest genuine start** (it is startable
cold, independent of D1, and verifiable against this repo's own docs before any customer baseline
exists); **D1 is the highest-leverage** (first link of three chains). Neither is scheduled — per ADR 0033
as amended, a signed org's requirement outranks both.

### 2026-08-29 — Unit P2 (native skill runs reach run history): Mode A complete

Closed every decision for **P2**, wrote
[ADR 0044](../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md) and
the spec ([phase-b/13](../constitution/specs/phase-b/13-native-skill-runs-reach-history/spec-plan.md),
`tasks/01`–`03`). No code — Mode A. Full rationale in
[direction-wedge.md](direction-wedge.md#2026-08-29--unit-p2-decisions-closed-native-skill-runs-get-a-hosted-backend-reporting-path).

**What was decided.** Native runs report to the hosted backend through a **new authenticated
`POST /api/runs` endpoint** (bearer PAT; server stamps `initiated_by` + `tenant_id`), reported **once
as a terminal record** (no live "running" state). The `agent-cli` learns the backend from
`AGENT_PLATFORM_API_URL` + `AGENT_PLATFORM_PAT` (env, no `agent-cli login`). Reporting is **fail-open
with a local spool** and opportunistic replay — a scoped, deliberate departure from ADR 0042's
fail-closed rule, for the execution runtime only. Rejected: reusing `POST /api/jobs` (pollutes the
`jobs` table / fleet view forever) and local-only JSONL+SQLite (never reaches the hosted backend).

**Findings worth carrying forward.**
1. **The subprocess path (`agent-cli impact`/`correct`) is fine as-is** — it writes the store directly
   because it runs *co-located* with it (server or customer CI). Only the native, un-co-located path
   needed a transport. P2 adds a path; it does not migrate one (VD6).
2. **`_resolve_initiated_by` (`agent_core/cli.py:79`) must never be the model for the native path.** It
   resolves the local git identity — which is exactly what ADR 0032 says not to trust. The native path's
   identity comes from the server-verified PAT. The two must not be conflated during implementation.
3. **Every current `start_run_record` call hardcodes `tenant_id="local"`.** The ingest endpoint must
   write `tenant_id = identity.org_id` or the run is invisible to `list_runs`. Called out as Review
   Note 2 because it passes a naive reading.

**Where the next session in this stream starts.** P2 is buildable (Mode B), task 01 first (the server
endpoint, independently `curl`/`pytest`-testable). Or P5 (session/org context memory) / phase-3/04
reopen, both still needing Mode A. P2 is not scheduled — a signed org's requirement still outranks it.

### 2026-08-29 — phase-b/13 task 01 (P2): `POST /api/runs` built (Mode B)

The ingest endpoint is done. `POST /api/runs` (bearer PAT) → `AgentHistoryEngine.record_terminal_run`
(new; JSONL start+complete + one SQLite row) + `save_context_snapshot`. `initiated_by`
(`identity.email or user_id`), `tenant_id` (`identity.org_id`), `deployment_model="native"` are all
server-stamped — the request model has no such fields. Terminal `status` only (`422` for `running`),
`401` unauthenticated. Verified by TestClient script against every task-01 criterion (org scoping,
body-spoof ignored, context roundtrip, JSONL dual-event). **126 → 126 pytest** (K7: user declined
suite tests). `agent_core/` untouched (VD6). Files: `agent_monitoring/{api,history}.py` + maps 02/04/05
+ architecture 05/08. **Next: task 02** — `agent-cli report-run` + hosted client + fail-open spool.
Code against the `RunIngestRequest` model / spec § API Contract; do not send the server-stamped fields.

### 2026-08-29 — phase-b/13 task 02 (P2): `agent-cli report-run` + fail-open spool built (Mode B)

New `agent_core/hosted_client.py` — `post_run(body, *, api_url, pat, timeout=10)` over **stdlib
`urllib.request`** (no `requests`/`httpx`, though `requests` is a runtime dep and would be allowed —
matched the VS Code extension's dependency-free `fetch` posture per the task). New `agent-cli
report-run` subcommand: reads `AGENT_PLATFORM_API_URL` + `AGENT_PLATFORM_PAT`; builds the body from
`--action/--repo/--pr/--status/--started-at/--completed-at/--report-file/--error/--context-file`
(never the server-stamped fields); prints `AGENT_PLATFORM_RUN_ID:<id>` to **stdout** on success.
**Fail-open:** the only non-zero exit is a usage error (bad `--status`, missing required arg). Any
network/auth/5xx failure appends the record to `~/.agent-platform/spool/runs.jsonl` and exits `0`
(stderr warning iff a PAT is set). Every invocation **flushes the spool oldest-first first** (atomic
temp-file rewrite, keeps the un-sent tail on partial failure); `--flush-only` for manual recovery;
500-record / 5 MB drop-oldest cap. **126 → 126 pytest** (K7: user declined suite tests — verified by a
throwaway stub-HTTP-server script, 23 assertions green, deleted). Files: `agent_core/hosted_client.py`
(new), `agent_core/cli.py` + maps 02/05 + architecture 05/07 + `runbook.md`. **Next: task 03** — wire
the "report the run" step into the four SKILL.md files, delete their "Known gap" sections, and run the
real end-to-end (local `agent-cli serve` + minted PAT → native `change-impact` → `GET /api/runs`) —
the one criterion task 02 could not exercise in-room.

## 2026-08-29 — phase-b/13 task 03: native skills wired to report; spec built

**Stream:** `agent-context` · **Mode B** · spec [phase-b/13](../constitution/specs/phase-b/13-native-skill-runs-reach-history/spec-plan.md), task 03 — **spec now complete (all 3 tasks)**.

Added a "report the run" step to all four native SKILL.md files
(`change-impact` Step 3, `code-correction` Step 5, `feature-build` Step 5, `incident-learning`
"Report the run"): each calls `uv run agent-cli report-run` with the run's status (from the
`apply-patch` JSON for the two PR-opening skills — `proposed` → `succeeded --pr <n>`, else
`failed --error`), report file, and context file; best-effort, never blocks surfacing the
report/PR. The three "## Known gap" headings are gone (`grep -rn 'Known gap' claude_plugin/skills/`
→ nothing); `code-correction`/`feature-build` keep a one-line note that the run-history gap is
closed but the `code_correction_pr` approval-item gap is not. Plugin `0.4.0` → `0.5.0`
(cross-skill change, matching phase-b's prior minor-bump convention); `claude plugin validate
--strict` passes.

**End-to-end (the criterion tasks 01–02 could not run in-room):** started a local `agent-cli serve`
with OIDC config from Key Vault (`oidc-client-secret-local` / `session-secret-local`, both added to
`vyomgriddashboardkv` this session — the `vyomgrid-local` Auth0 app secret was never stored anywhere
before). Minted a real bearer PAT directly into the dev SQLite DB (a throwaway bootstrap script —
the Auth0 browser-login UI is phase-b/12's concern, not this spec's). Then, against the live server:
`agent-cli report-run` → `201`, run visible in `GET /api/runs` with `deployment_model="native"`,
`initiated_by="shetty.mik@gmail.com"` and `tenant_id="org-local-e2e"` **both server-stamped from the
token** (not the body); `GET /api/runs/{id}/context` returned the `context_snapshot`; unsetting
`AGENT_PLATFORM_API_URL` → spooled + exit 0 + stderr warning; re-setting + `--flush-only` → flushed
oldest-first, spool emptied. `curl` transcripts in the session.

**Not exercised:** an actual `change-impact` skill invocation *through Claude Code* (SKILL.md is an
instruction file, not executable) and the Auth0 interactive login (out of scope — phase-b/12). The
report path the skill instructs (`agent-cli report-run`) was run directly against the real endpoint
with real PAT auth.

**pytest:** 126 → 126 (no `agent_core`/`agent_monitoring` code changed in task 03; K7 — no suite
tests added).

**Files:** `claude_plugin/skills/{change-impact,code-correction,feature-build,incident-learning}/SKILL.md`,
`claude_plugin/.claude-plugin/plugin.json`, `docs/architecture/07-deployment-view.md` (Key Vault +
Auth0 rows for the local-dev secrets), `CLAUDE.md` §8, `docs/status/{not-built,backend-ui}.md`,
`docs/constitution/specs/README.md`, `docs/roadmap/unit-catalog.md` (P2), `docs/vision/open-questions.md`
(#9), the spec plan (Status + Success Criteria), `docs/status/phase-b-implementation-log.md`.

**Key Vault change:** `az keyvault secret set` added `oidc-client-secret-local` and
`session-secret-local` to `vyomgriddashboardkv`. Not consumed by any deployed resource — developer
convenience so a local `agent-cli serve` boots without each person holding a copy. The client secret
transited the chat in plaintext → **rotate it in Auth0 and re-set the KV secret when convenient**
(low urgency: dev app, localhost-only callback).

**Next:** phase-b/13 is done. Per CLAUDE.md §2.4, next `agent-context` work is phase-d/09 (unit P5,
Mode A — context memory) or phase-b/11 (unit P6 — native-run cost/token capture, which this spec
deliberately left out).

---

## 2026-08-29 — Unit P6 (phase-b/11) decisions closed — Mode A session

Closed every decision for **unit P6 — cost, token & prompt-version telemetry**. Wrote
[ADR 0046](../decisions/0046-cost-and-prompt-version-telemetry-what-v1-captures-and-its-deliberate-gaps.md)
(product-shape) and an 11-row **Verified Decisions** table + **Start here** + **Review Notes** in
[phase-b/11/spec-plan.md](../constitution/specs/phase-b/11-cost-and-prompt-telemetry/spec-plan.md);
Status flipped ❌ deferred → *decisions closed 2026-08-29; ready to schedule (Mode B)*. Wrote three
task files (`tasks/01`–`03`).

**Decisions (user answered 4 forks):**
- **Q1 engine coverage → Option A.** SDK-engine: real cost + tokens. Legacy-engine: tokens only,
  `cost_usd` null (no rate table — deliberate gap). Native: both null; `POST /api/runs` gains optional
  passthrough fields for a future mechanism. All nulls recorded as intentional in the ADR.
- **Q2 seam → side-channel `client.last_usage`.** `call() -> str` unchanged (K1 seam, ADR-covered).
  Multi-call runs accumulate onto the `ContextBus`.
- **Q3 prompt stamp → one hash/run, primary agent, effective prompt, hash-only.** `sha256:`+16 hex over
  resolved system.md (+detection-mode block) + resolved user template. Last-writer-wins; primary agent
  runs last, no action→agent map. No prompt registry (later unit).
- **Q4 UI → per-run detail + dashboard aggregate.** `RunDetail.tsx` cost/tokens/hash; `GET /api/stats`
  `total_cost_usd` (NULLs skipped) surfaced on the Activity view.
- **Confirmed OUT:** Evaluation Engine (scope item 6), Fireworks-vs-Claude side-by-side (item 7) —
  triggers kept.

**Task order:** 01 schema + record plumbing (columns, `LLMUsage`, `ContextBus` fields, Alembic `0015`,
`finish_run_record` wiring) → 02 capture at the engines (SDK `ResultMessage`, legacy `usage` block,
`effective_prompt_hash` into the 5 primary agents) → 03 surfaces (native passthrough, stats aggregate,
run-detail UI). Baseline to record at task 01: ≈ **137 passed** (phase-b/10 unit S1 closed there).

**Files:** `docs/decisions/0046-*.md` (new); `docs/constitution/specs/phase-b/11-cost-and-prompt-telemetry/`
(`spec-plan.md`, `tasks/01`–`03` new); `docs/status/direction-wedge.md`; `docs/constitution/specs/README.md`
(phase-b/11 row → 🟡 decisions closed); `docs/roadmap/unit-catalog.md` (P6 entry + status table row);
this file. The parallel phase-b/10 session had already landed (unit S1 built, `137 passed`) by the time
these edits ran — no write race. Did **not** touch `CLAUDE.md` §8 (its P6 "Not built" line is fair
until the unit ships; the S1 line is another session's).

**No code** (Mode A / N17). No `decisions-required.md` register exists for phase-b, so no counts to
update.

**Next `agent-context` work:** phase-b/11 is now Mode B (buildable). Or phase-d/09 (unit P5, Mode A —
context memory).

## 2026-08-29 — Unit D1 (phase-d/10) decisions closed — Mode A session

Closed every decision for **D1 — the baseline object and the `Section` entity**. Wrote
[ADR 0047](../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md),
created spec [phase-d/10](../constitution/specs/phase-d/10-baseline-object-and-section-entity/spec-plan.md)
(`spec-plan.md` + `tasks/01`–`02`, Verified Decisions D1–D8). Full rationale in
[direction-wedge.md](direction-wedge.md) 2026-08-29 entry; the context-stream-relevant parts:

- **Baseline sections are a new context source with a stored, versioned identity** — separate from
  `codebase-map.json` (code graph) and the Phase C docs bridge. `baseline_sections` holds derived
  arc42 prose per section, hosted-side, `observed` until a human signs.
- **Derivation runs in the runtime, not hosted-side** (ADR 0015). New `agent-cli report-baseline`
  reports section text to `POST /api/baseline/sections` (PAT-auth, fail-open spool) — sibling of
  phase-b/13's `report-run`. The agents whose output is captured: Product Understanding (01/03/12),
  Change Impact + Incident Learning (11), Feature Build evidence (10). **They are not invoked
  differently** — this captures existing output.
- **The version-bump rule is a pure content hash** — no LLM "is this material?" judgement on the
  signature trust path (ADR 0006 / ADR 0035). Normalization of section text must be deterministic or
  the hash churns; `tasks/01` pins and tests it.
- **No `LLMClient` seam change.** Derivation uses the agents as they are; the new surface is store +
  API + CLI subcommand.
- **Coverage is deliberately partial** — 5 sections max today, 3 straight after onboarding (11/10
  need a PR). Seven sections have no drafting agent and get no row. A future drafting agent for
  02/04/05/06/07/08/09 is what extends coverage.

**No code** (Mode A / N17). No `decisions-required.md` register for this new spec — its Decisions
Required table ships resolved. `specs/README.md`, `unit-catalog.md` (spec-mapping + D1 entry),
`direction-wedge.md`, ADR 0034 (forward-pointer) all updated.

**Next `agent-context` work:** phase-d/10 is now Mode B (start `tasks/01` — schema + ingest +
onboarding derivation, local VS Code only). Or phase-b/11 Mode B, or phase-d/09 Mode A.

## 2026-08-29 — Unit S2 decisions closed — Mode A session

Checked S2's build status first (per CLAUDE.md §2.1): no spec directory existed, so this ran as a
Mode A session rather than the Mode B implementation the user initially asked for. Closed all four of
S2's decisions and wrote spec
[phase-b/14](../constitution/specs/phase-b/14-per-person-approval-queue/spec-plan.md) (`spec-plan.md` +
one task file, `tasks/01`, Verified Decisions VD1–VD4). No new ADR — every call was
implementation-shaped against ADR 0035 (requires `assigned_to`) and ADR 0040 (scopes S2 to dossiers),
not a new product-shape decision.

- Two questions asked of the user and answered (both took the recommended, narrower option): (1)
  `?assigned_to=` supports only the literal `"me"`, not an arbitrary user id — no admin/oversight view
  in this unit; (2) no SPA change — API/store only.
- Traced the actual write sites by reading code rather than assuming: `feature_scope`/`feature_spec`
  gates are created together in `agent_core/cli.py::_open_dossier_scope_and_spec_gates`; `test_coverage`
  is created separately, also in `agent_core/cli.py`; the claim endpoint
  (`agent_monitoring/api.py::api_claim_dossier_persona`) already writes `dossiers.claims_json` and is
  where the backfill side-effect attaches. This is what let the task file cite real call sites instead
  of a vague "wherever gates are created."
- Full rationale in [direction-wedge.md](direction-wedge.md) 2026-08-29 entry.

**No code** (Mode A / N17). `specs/README.md` (new row 14), `unit-catalog.md` (S2 entry + "no existing
spec" list), `direction-wedge.md` updated. `docs/product/approval-model.md`'s "What the schema does not
have" table still lists `assigned_to` as missing — correctly, since it isn't built yet; task 01 strikes
it when the column ships.

**Next `agent-context` work:** phase-b/14 `tasks/01` is now Mode B (buildable — local VS Code only:
touches `agent_monitoring/` and `agent_core/`). Or phase-b/11 Mode B, or phase-d/10 `tasks/01` Mode B,
or phase-d/09 Mode A.

---

## 2026-08-29 — phase-b/14 `tasks/01` built (unit S2, Mode B)

`approvals.assigned_to` and the per-person queue filter shipped in one session. **Test baseline
137 → 140 passed** (`uv sync --extra dev --extra monitoring && uv run pytest`).

- **Migration `0015_approvals_assigned_to`** — plain additive nullable `ADD COLUMN` on both dialects,
  `down_revision = "0014_org_member_roles"`, `downgrade` drops via `batch_alter_table`. Verified:
  fresh `init_db` → column present, head `0015_approvals_assigned_to`; `downgrade -1` removes it;
  `upgrade head` restores it.
- **Store (both backends, mirrored — ADR 0007):** `create_approval` gained `assigned_to: Optional[str]
  = None` (included in the INSERT). New `set_pending_approvals_assignee(conn, org_id, run_id, persona,
  user_id)` — `UPDATE approvals SET assigned_to=? WHERE tenant_id=? AND run_id=? AND persona=? AND
  status='pending'`. `list_approvals` gained an optional `assigned_to` filter (dynamic WHERE-clause
  build). `db.py` re-exports `set_pending_approvals_assignee` in both backend blocks. The other three
  `create_*_approval` helpers were left untouched (VD1 — no persona; NULL is the column default).
- **Write path — 4 call sites** resolve the persona's existing claim from `dossiers.claims_json`:
  `agent_core/cli.py::_open_dossier_scope_and_spec_gates` (new `_dossier_claims` helper) for
  `feature_scope`/`feature_spec`; the standalone `test_coverage` create in `cli.py` (`qa_test_owner`);
  and `agent_monitoring/api.py::_maybe_open_closing_gate` (the closing `feature_scope` gate).
- **Backfill:** `api_claim_dossier_persona` calls `set_pending_approvals_assignee` after
  `update_dossier_claims`, guarded by `if dossier["primary_run_id"]`. Only pending rows change
  (Review Note 4).
- **Read:** `api_list_approvals` gained `assigned_to: Optional[str] = None`; `"me"` → `identity.user_id`,
  any other value ignored (permissive param, no 422 — VD3).
- **Tests (K7 — user chose "core subset"):** 3 new store-level tests in `tests/agent_monitoring/test_db.py`
  — two-user filter isolation, backfill-only-matching-pending-rows, resolved-row-untouched.
- **API walk-through** (scratch script, not committed): two real users claim different personas on one
  dossier; `GET /api/approvals?assigned_to=me` returns disjoint single-row results; the non-dossier
  `code_correction_pr` row stays `assigned_to=null` and out of both filtered views; a junk
  `?assigned_to=<id>` value falls back to unfiltered. All asserts pass.

**Docs reconciled:** `map/04-data-contracts.md` (`approvals` column), `map/05-surface-map.md` (query
param), `docs/product/approval-model.md` (struck `assigned_to` from "What the schema does not have",
added schema-table row), `docs/architecture/05-building-block-view.md` (`api.py` row), spec Status
line, `specs/README.md` row 14, `unit-catalog.md` S2. **Migration-number bump:** phase-b/14 took
`0015`, so `phase-b/11`'s unbuilt plan was rebased to `0016` and `phase-d/10`'s to `0017` (both are
defensively written to re-check `alembic heads` at build time).

**Not verified:** Postgres (no live PG in this env — `set_pending_approvals_assignee` / `list_approvals`
mirror the SQLite SQL exactly and the migration uses backend-neutral `op.add_column`). Running-browser
SPA — N/A, VD4 (no SPA change).

**Next `agent-context` work:** phase-b/11 Mode B (`tasks/01`, now `0016`), or phase-d/10 `tasks/01`
Mode B (now `0017`), or phase-d/09 Mode A.

---

## 2026-08-29 — phase-b/11 `tasks/01` built (unit P6, Mode B) — schema + record plumbing

Cost/token/prompt-version telemetry, step 1 of 3. **Additive nullable columns only — no capture yet**
(task 02 populates them). Full detail: `phase-b-implementation-log.md` entry of the same date.

- **Schema:** migration `0016_run_cost_and_prompt_telemetry` — `runs.cost_usd` (`Float`),
  `input_tokens`/`output_tokens` (`Integer`), `prompt_hash` (`String`), all `nullable=True`, no default,
  no backfill. `down_revision = 0015`.
- **`LLMUsage`** value object + `last_usage: Optional[LLMUsage]` attr on the `LLMClient` protocol and both
  concrete clients (set to `None` — task 02 populates).
- **`ContextBus`** gains `llm_cost_usd`/`llm_input_tokens`/`llm_output_tokens`/`prompt_hash` +
  `accumulate_llm_usage()` (per-field null-safe sum).
- **Record path:** `record_run_complete` (both backends), `AgentHistoryEngine.complete_run`,
  `_write_sqlite_complete`, `record_run_start` INSERTs, `record_terminal_run` and
  `instrumentation.finish_run_record` all thread the 4 values from the `ContextBus` totals.
- **Cross-unit fix:** an untracked `0017_baseline_sections` (D1 WIP) had `down_revision = 0015`, creating
  two heads once `0016` also chained off `0015`. Rebased `0017` onto `0016` (one line) — exactly what
  phase-d/10 `tasks/01` plans. Chain is now linear `0015 → 0016 → 0017`.
- **Verified:** `PRAGMA` shows 4 cols; alembic `downgrade -1 ×2 / upgrade head` clean; 4 fields round-trip
  `record_run_complete → get_run`; omitted params → `NULL` not `0`; `accumulate_llm_usage` sums + survives
  `to_json`/`from_json`. `uv run pytest` **140 → 140** (no new tests — user declined K7).
- **Not verified:** Postgres (no live PG; SQL mirrored exactly, migration backend-neutral).
- **Docs reconciled:** `map/04-data-contracts.md`, `docs/architecture/08-crosscutting-concepts.md`.

**Next `agent-context` work:** phase-b/11 `tasks/02` (capture at the engines), then `tasks/03` (surfaces).

---

## 2026-08-29 — phase-b/11 `tasks/02` built (unit P6, Mode B) — capture at the engines

Populated the telemetry side-channel task 01 declared, and stamped the effective-prompt hash.

- **`effective_prompt_hash(system_prompt, user_content)`** helper in `agent_core/agents/base.py` →
  `"sha256:" + sha256(sys + "\x00" + user)[:16]` (23 chars).
- **`ClaudeAgentSDKClient._call_async`** — reset `last_usage = None` on entry; on a non-error
  `ResultMessage` set `LLMUsage(cost_usd=total_cost_usd, input_tokens/output_tokens from .usage)`, all
  `getattr`/`.get` guarded (absent → `None`, never raises).
- **`UnifiedLLMClient`** — reset `last_usage = None` at the top of `call()`; new `_capture_openai_usage`
  (OpenAI + Fireworks: `prompt_tokens`/`completion_tokens`), inline Anthropic parse
  (`input_tokens`/`output_tokens`); `cost_usd` stays `None` (no rate table).
- **Four LLM-calling primaries** (Change Impact, Code Correction, Feature Planning, Feature Build):
  `context.prompt_hash = effective_prompt_hash(...)` before the call, `context.accumulate_llm_usage(
  self.llm_client.last_usage)` after. Feature Build captures its hash and re-asserts it after the
  self-check's Change Impact call (that call would otherwise be last writer).
- **Product Understanding + PR Review: no change** — neither makes an LLM call in the current code
  (PU deterministic; PR Review delegates to PU + Change Impact). VD8's PU wiring / VD7's 5th stamp
  have no call site — recorded as deviations, not skipped.
- **Verified:** scratch script — accumulation `0.02 / 20 / 10`; 23-char `sha256:` hash; `None`-usage
  path leaves totals `None` with no exception; `--detection-mode` flips the hash. SDK + legacy capture
  checked structurally with fakes. `uv run pytest` **142 → 142** (no new tests — K7).
- **Not verified:** end-to-end against a live model (no SDK auth / provider key locally). Engine
  capture, agent wiring, and `finish_run_record` are each verified in isolation.
- **Docs reconciled:** `docs/architecture/08-crosscutting-concepts.md`,
  `docs/constitution/product/map/04-data-contracts.md`.

**Next `agent-context` work:** phase-b/11 `tasks/03` (surfaces: `RunIngestRequest` passthrough,
`GET /api/stats` `total_cost_usd`, `RunDetail.tsx`), plus one live-model run to confirm non-null
columns end to end.

---

## 2026-08-29 — phase-b/11 `tasks/03` built (unit P6, Mode B) — surfaces; **unit P6 complete**

- **`RunIngestRequest`** — optional `cost_usd` / `input_tokens` / `output_tokens` passthrough onto the
  `AgentRunRecord` (`api_ingest_run`). No `prompt_hash`. `agent-cli report-run` unchanged (nothing to
  populate them yet).
- **`get_stats` (both backends)** — `total_cost_usd = SUM(cost_usd) WHERE tenant_id = …`; `NULL` skipped,
  `None`/`null` when every row is `NULL` (UI renders "—", never "$0").
- **Frontend** — `Run` type gains `cost_usd`/`input_tokens`/`output_tokens`/`prompt_hash`; `Stats` gains
  `total_cost_usd`. `RunDetail.tsx` shows a cost / tokens / prompt-hash line under the header (`—` when
  not captured). `Activity.tsx` shows "Total spend" in the header from `fetchStats()`. `tsc --noEmit`
  clean.
- **Verified:** scratch script — ingest with fields → `get_run` returns them; without → `NULL`; stats
  `SUM` over a mixed DB → `0.05`; all-null DB → `None`. `uv run pytest` **142 → 142** (no new tests — K7).
- **Not verified:** one live-model end-to-end run (`agent-cli impact` → `GET /api/runs/{id}` non-null) —
  no SDK/provider credentials in the build env; the chain is verified in three isolated pieces.
- **Docs:** `map/04-data-contracts.md`, `map/05-surface-map.md`, plus the full unit close-out
  (`spec-plan.md`, `specs/README.md`, `unit-catalog.md`, `CLAUDE.md` §8, `runbook.md`,
  `direction-wedge.md`).

**Next `agent-context` work:** none in the Mode-B queue — unit P6 is done. Next is a Mode A session
(D1 step 6 / P3 / P5). Fold the one P6 live-model check into whichever session next has provider keys.

---

## 2026-08-29 — unit D1 (`phase-d/10`) step-6 decision closed (Mode A) — [ADR 0048](../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)

- **The gap:** `tasks/01` steps 1–5 shipped a working `baseline_sections` table + ingest + `agent-cli
  report-baseline` with **no caller** — the spec assumed an agent drafts arc42 prose for 01/03/12.
  None does (`ProductUnderstandingAgent` = structured context, no LLM; Change Impact = one free-form
  narrative; the dossier flow flips status strings).
- **Decided:** section text is drafted by a thin **`BaselineDeriver`** helper (`agent_core/baseline_deriver.py`)
  — an `LLMClient` + per-section prompt templates, **not** a seventh agent, no capability card.
  Drafting is **input-gated**: a deterministic per-section input document → `input_digest`; the
  runtime skips the LLM call on a `GET /api/baseline/sections/digest` match, the backend no-ops
  `upsert_baseline_section` on a stored-digest match — an unchanged re-index costs no LLM call and
  bumps no version (the churn ADR 0047 §2 rejected). New nullable `input_digest` column (additive
  migration). `agent-cli onboard-repo` **now requires LLM credentials** (hard-fail).
- **Recorded gap (user asked to review):** hosted onboarding makes **zero** LLM calls today;
  `generate_product_constitution` (LLM product-constitution generation) is stranded in
  `scripts/bootstrap_repo.py`, never wired into `RepoOnboarder`. Logged in [not-built.md](not-built.md)
  as a separate unspecced unit — ADR 0048 wires only the baseline derivation.
- **Output:** ADR 0048, Verified Decisions D9–D12 in `phase-d/10/spec-plan.md`, `tasks/03` (new, build
  first) + `tasks/01` step 6→6a + `tasks/02` step 6→6b rewritten. specs/README, unit-catalog,
  runbook, direction-wedge, spec-ontology reconciled. **No code.** `pytest` not run (no code change;
  tree carries another session's in-progress P6 work).
- **Next:** Mode B on `phase-d/10` — `tasks/03` first (`BaselineDeriver` + input-gate + migration +
  digest endpoint), then step 6a, then `tasks/02`.

---

## 2026-08-29 — unit D1 (`phase-d/10`) `tasks/03` built (Mode B) — the BaselineDeriver + input-gate

- **`agent_core/baseline_deriver.py`** (new) — `assemble_input_document` (deterministic dict from the
  loop agents' outputs), `canonical_json` + `compute_input_digest`, `load_section_prompt` (reads a
  `<!-- prompt_version: N -->` marker), `BaselineDeriver(llm_client).derive` (one `LLMClient.call`
  per section), `PRODUCED_BY`. Prompts `agent_core/prompts/baseline/{01,03,12,11,10}/`. **Not** a
  registered agent, no capability card (ADR 0048 §3).
- **Input-gate** — `baseline_sections.input_digest` (Alembic `0018`, nullable). `upsert_baseline_section`
  no-ops on a stored-digest match (no version bump, any text) *before* the content-hash rule.
  `GET /api/baseline/sections/digest` + `hosted_client.get_baseline_section_digest` +
  `cli.derive_and_report_baseline_section` (computes digest → GET → skip LLM on match, else draft →
  fail-open spool). `report-baseline` gains `--input-digest`.
- **Verified:** `uv run pytest` 142 → 144 (the 2 named tests: input-doc determinism, "no 2nd LLM call
  on unchanged re-derivation"). Alembic `0018` up/down clean on SQLite. API via `TestClient`: digest
  `401`/`404`/`200`, no-op ingest keeps `version` at 1, changed digest+text bumps to 2. CLI fail-open
  spool (incl. `input_digest`) exit 0. **Postgres not verified** (no local PG; dialect-neutral).
- **Not in this task:** the onboarding/dossier callers (step 6a/6b) — `tasks/01`/`tasks/02`.
- **Files:** `agent_core/baseline_deriver.py`, `agent_core/prompts/baseline/**`,
  `agent_monitoring/migrations/versions/0018_*.py`, `db_sqlite.py`, `db_postgres.py`, `api.py`,
  `agent_core/hosted_client.py`, `agent_core/cli.py`, `tests/agent_core/test_baseline_deriver.py`;
  `map/02`,`map/04`,`map/05`, spec-plan, phase-d impl log, runbook.
- **Next `agent-context` work:** `tasks/01` step 6a — wire `derive_and_report_baseline_section` into
  `cmd_onboard_repo`/`RepoOnboarder` for 01/03/12 with the LLM-config hard-fail (D11), then `tasks/02`.

## 2026-08-29 — Correction: phase-d/09 (unit P5) is built, not Mode A

Earlier entries in this ledger point a future `agent-context` session at "phase-d/09 (unit P5) Mode
A". That is stale. `phase-d/09` (Session & Organizational Context Memory) had its decisions closed
2026-08-24 (Verified Decisions D1–D6, no new ADR) and `tasks/01` + `tasks/02` were built and verified
the same day — see `phase-d-implementation-log.md`'s two 2026-08-24 `phase-d/09` entries and the
spec-plan Status line ("Spec 09 is complete for its v1 scope"). One seam was settled mid-build:
`AGENT_REPO_ROOT` env var for the digest filesystem path (local/single-repo only; routes 503 when
unset; a per-repo resolver is deferred). Reconciled across `specs/README.md`, `runbook.md`,
`unit-catalog.md`, `CLAUDE.md`, `not-built.md` on 2026-08-29 (docs-lane only, no code). **Next
`agent-context` work stays `phase-d/10` `tasks/01` step 6a**, as the entry above says.

### 2026-08-29 — phase-d/10 (unit D1) `tasks/01` step 6a built (onboarding derives 01/03/12)

- **Wiring only** — `RepoOnboarder.run` gains an optional `derive_baseline` callback (invoked after
  the `product_rules` step, before clone cleanup); `cmd_onboard_repo` supplies it **only** when
  `--org-id` and `--connection-id` are both set. `cli._derive_onboarding_baseline_sections` loads
  `load_config(clone_dir, agent="baseline_deriver")`, **raises without credentials** (D11 — fails
  onboarding, `derive_baseline: error` in `onboarding_state`), else reads product-rules/README, runs
  `ProductUnderstandingAgent` (deterministic, best-effort), and drives
  `derive_and_report_baseline_section` for 01/03/12 (the `tasks/03` input-gate).
- **Verified:** scratch e2e (`scratchpad/verify_6a.py`) — 3 observed v1 rows w/ `input_digest` + 3
  LLM calls on first onboard; 0 calls on unchanged re-onboard; §01 → v2 on a README change; exit 1 +
  no rows without creds; standalone onboard skips the step; `get_baseline_section(s)` require
  `org_id` positionally. `uv run pytest` 144 → 144 (no new committed tests — none named for 6a).
- **Not verified:** Postgres branch (no local PG); a change scoped to *only* §03; live model.
- **Files:** `agent_core/agents/onboarding.py`, `agent_core/cli.py`; docs `map/01`,`map/02`,`map/05`,
  spec-plan, `tasks/01`, phase-d impl log, runbook.
- **Next `agent-context` work:** `tasks/02` — 11/10 derivation in `cmd_open_dossier`, the
  `section_ratification` gate + resolve-path denormalization + the ineligible-write guard (test
  ships), the two `GET …/baseline` routes, the minimal SPA panel. Re-record pytest (144) first.

## 2026-08-29 — Unit P5 (`phase-d/09`) Mode A: the session machinery gets its trigger ([ADR 0049](../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md))

**Stream:** `agent-context` · **Mode A** (no code / N17).

The 2026-08-29 doc reconciliation had flipped P5 to "✅ BUILT — done-condition met". Checked build
status per CLAUDE.md §2.1 and found the reconciliation over-claimed: `tasks/01` + `tasks/02` are
built and verified (2026-08-24), **but nothing opens a session** — `open_session` is called only from
tests, and both `phase-d/09` implementation-log entries flagged this as *"genuinely unscoped by this
spec, not deferred by choice."* Same shape as `phase-d/10` D1 step 6 (built ingest, no caller) → same
treatment: a Mode A session.

**Closed D7–D10 (recorded as Verified Decisions in the spec; ADR 0049 for the product-shape core):**

- **D7** a session binds **1:1 to a Feature Dossier** — opens in `api_open_dossier`, closes on the
  dossier-close path (`_approve_dossier_gate` → `close_dossier`). `sessions.dossier_id` (nullable,
  unique). Narrows D1: the explicit human act is opening a dossier. Rejected a standalone "start
  session" control and auto-open-per-repo (user picked the dossier binding from four options).
- **D8** `session_runs` = the dossier's 1–2 runs; linked where `set_dossier_primary_run_id` is called.
- **D9** **two-stage digest** — deterministic `render_digest` synchronously at close (never blocks),
  then an async `write-session-digest` job: deterministic input document → `input_digest` →
  **no-op on match** (zero LLM calls on unchanged re-close, the ADR 0048 §2 gate) → else LLM re-draft
  of the four narrative sections, PATCH back, `reviewed` stays false. **Fail-open** (unlike ADR 0048
  §4 onboarding — a close is a mid-review user action). User asked for exactly this hybrid.
- **D10** `AGENT_REPO_ROOT` single-repo seam stays the v1 limit (implementation-shape, no ADR).

**Findings worth carrying forward.**
1. **The digest LLM pass must run in the runtime, not the API handler** (ADR 0015) — hence the async
   `write-session-digest` job, a sibling of `open-dossier`. Drafting synchronously in
   `_approve_dossier_gate` would put an LLM call on the hosted request path and give dossier close a
   new failure mode. `tasks/03` step 5/6 pin this.
2. **`tasks/03` touches no retrieval or UI code.** `_load_session_digests` already reads whatever
   `digest_markdown` materialises to; Stage 2 changes the content, not the path. The diff is schema
   + `api.py` close-path + `cli.py` job + `session_digest.py` + a prompt template.
3. **The working tree is dirty with two other sessions' uncommitted work** (`phase-d/10` step 6a:
   `onboarding.py`/`cli.py`; P6 live-run). `pytest` not run (no code change this session). Whoever
   builds `tasks/03` should re-baseline (`runbook.md` says 144) after those land.

**Output:** ADR 0049; `phase-d/09/spec-plan.md` (Status, Start here, Verified Decisions D7–D10,
Risks item resolved, Implementation Plan steps 8–10, Success Criteria); `tasks/03` (new). Reconciled
`specs/README.md`, `unit-catalog.md`, `not-built.md`, `CLAUDE.md`, `runbook.md`,
`decisions-required.md`, `direction-wedge.md`.

**Next `agent-context` work:** `phase-d/09` `tasks/03` (Mode B).

---

## 2026-08-29 — phase-d/10 (unit D1) `tasks/02` — Mode B — **D1 COMPLETE**

Built the last task of unit D1: `cmd_open_dossier` derives `baseline_sections` rows 11 (Change Impact +
Incident Learning outputs) and 10 (matched Feature Build evidence) through the input-gated
`BaselineDeriver` — best-effort, the dossier still opens on a derivation failure. Added the
`section_ratification` `approvals` gate type (app-level constant, **no migration** — the type set
isn't schema-enforced): `POST /api/baseline/sections/{id}/ratification` opens it against the section's
current `version`; `api._approve_section_ratification` (in `approve_approval`) is the **only** path to
`status='ratified'`, via `db.ratify_baseline_section`, and it **refuses with 409** if the version moved
since gate-open (no silent ratify-against-old, no staleness behaviour — that's D3). `upsert_baseline_section`
gains a `status` kwarg that raises `ValueError` for anything but `observed` (the invariant guard; its
test ships). Read: `GET /api/orgs/{id}/repos/{repo_id}/baseline[/{arc42_section}]`, org-scoped. SPA:
`Settings.tsx::BaselinePanel`, display-only.

**Verified:** scratch e2e (`TestClient`, two orgs) — read routes, cross-org 403, open/approve/reject,
stale-gate 409, guard `ValueError`; `uv run pytest` **144 → 145**; `npm run build` clean.
**Not verified:** full dossier-open e2e (no LLM creds — wiring mirrors the verified tasks/01 step 6a);
Postgres (no local PG — dialect-neutral, mirrors sqlite).

**Output:** `db_sqlite.py`/`db_postgres.py`/`db.py`, `api.py`, `cli.py`, `frontend/src/{api.ts,pages/Settings.tsx}`,
`tests/agent_monitoring/test_baseline_sections.py`; `map/{01-feature-map,04-data-contracts,05-surface-map}.md`,
`architecture/08-crosscutting-concepts.md`, spec-plan + `tasks/02`, `phase-d-implementation-log.md`.
**D1 unblocks D3 / D4 / D5.**
