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
