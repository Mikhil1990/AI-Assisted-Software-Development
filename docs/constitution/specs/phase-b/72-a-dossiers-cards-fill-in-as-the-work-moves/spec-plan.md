# Spec Plan: A dossier's cards fill in as the work moves

**Status:** `built` · 2026-09-24 · unit U23 · tasks/01–03 all built across two sessions (A:
`tasks/01`+`tasks/02`, real-signal verified; B: `tasks/03`), no migration — see
`docs/status/phase-b-implementation-log.md` 2026-09-24 Session B entry ·
[ADR 0210](../../../../decisions/0210-the-dossiers-text-moves-by-appending-work-event-lines-composed-under-each-card-at-read-time-build-start-rides-the-run-report-path.md)
**Request:** [01-open-dossier](../../../requests/01-open-dossier/request.md) — [ADR 0209](../../../../decisions/0209-the-unit-of-work-is-the-owners-request-statements-are-captured-verbatim-and-read-back-before-decisions-close.md).
This spec is written from the request's closed [contract.md](../../../requests/01-open-dossier/contract.md)
(rows C1–C6) — none of its decisions are re-opened here.
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** U23 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) · **Stream:** `agent-context`
**Depends on:** nothing to start; independent of phase-b/69 and phase-b/70. Should land after
phase-b/71 `tasks/01` (the §11 empty-text fix — contract's own ordering note, evidence CONFLICTING
#1), so §11's routed `test_coverage.risks` entries have a correct empty state to land under.
**Governing ADRs:** [0210](../../../../decisions/0210-the-dossiers-text-moves-by-appending-work-event-lines-composed-under-each-card-at-read-time-build-start-rides-the-run-report-path.md)
· [0195](../../../../decisions/0195-the-feature-brief-accumulates-by-same-call-appends-and-read-time-composition-it-joins-the-u12-and-u13-ledgers-never-duplicates-them.md)
· [0194](../../../../decisions/0194-the-feature-brief-is-one-living-dossier-scoped-document-drafted-in-the-persona-passs-own-call-and-stored-as-one-json-column-on-dossiers.md)
· [0044](../../../../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)
· [0107](../../../../decisions/0107-a-native-run-carries-the-admission-provenance-that-joins-it-to-its-work-request.md)
· [0176](../../../specs/phase-b/60-the-dossier-learns/spec-plan.md) · [0208](../../../../decisions/0208-a-features-risks-start-from-product-incidents-and-are-filled-in-for-the-feature-at-spec-writing-and-after-the-build.md)

## Start here (Mode B sessions)

| Session | Task files | Reads first |
|---|---|---|
| **A** (`agent-context`) | [`tasks/01-route-each-brief-entry-under-its-own-card.md`](tasks/01-route-each-brief-entry-under-its-own-card.md) | ADR 0210 §1–§3; `_compose_feature_brief_log`; `Dossier.tsx` `GATE_STEP`/`SECTION_STEP` |
| **A** (`agent-context`) | [`tasks/02-build-finished-writes-its-own-line.md`](tasks/02-build-finished-writes-its-own-line.md) | ADR 0210 §4 (build finished half); `api_ingest_run`'s U18 side effect |
| **B** (`agent-context`, after A) | [`tasks/03-build-started-rides-the-run-report-path.md`](tasks/03-build-started-rides-the-run-report-path.md) | ADR 0210 §4 (build started half); `feature-build/SKILL.md` Step 0; `_TERMINAL_RUN_STATES` |

**No migration.** Every moment rides the existing `feature_brief_json` column
(`append_dossier_feature_brief`, unit U15) and the existing `_compose_feature_brief_log` read.

## Problem

The owner opens a feature's dossier expecting its text to update as the work happens, without
re-running anything (request scenario, statement #12). Today: only five of the seven work moments
that should add a line actually do; every entry that does exist renders in one undifferentiated
"what happened so far" log repeated under every card (`Dossier.tsx:775`, `:1874`), so a card whose
own moment already happened can still look empty; and nothing ever tells the server a build has
*started* — only that one finished, and even "finished" writes no explicit line of its own today
(only the QE-draft job's later, separate append does).

## Existing System Fit

- **The append mechanism**, already built and unmodified by this spec: `db.append_dossier_feature_brief`
  (`agent_monitoring/db_sqlite.py:1946-1990`), a guarded read-modify-write with one race retry,
  called from `plan_submissions.py:404` (`feature_spec`/`level_2`), `_helpers.py:4614`
  (`level_1_decision`), `_helpers.py:4864` (`gate_question`), and `qe_draft.py:185`
  (`test_coverage`).
- **The composed log**, already built and unmodified by this spec: `_compose_feature_brief_log`
  (`_helpers.py:4972-5044`) joins the brief's own `appends[]`, `dossier_learnings`, and resolved
  `approvals` rows into one sorted list, each entry already carrying a `gate` (or `origin_type`)
  key.
- **The renderer**, changed by this spec: `FeatureBriefLogView` (`Approvals.tsx:178-215`) renders
  whatever `entries` array it is given, unfiltered. `Dossier.tsx`'s `SectionCard` currently passes
  the *same, full* `dossier.feature_brief_log` to every card (line 775) and again, unfiltered, at
  the closing gate (line 1874).
- **The routing precedent**: `GATE_STEP`/`SECTION_STEP` (`Dossier.tsx:476-483`) already map a gate
  or section-origin type to a sequence step key, for the unrelated `LearningsList` — this spec adds
  a sibling map from `gate` to dossier section `key`, the same shape.
- **The run-report route**, changed by this spec: `POST /api/runs` / `api_ingest_run` requires a
  terminal `status` (`_TERMINAL_RUN_STATES`, `_helpers.py:617`); `AgentHistoryEngine.record_terminal_run`
  (`agent_monitoring/history.py`) is documented to require an already-terminal record, and is the
  only path this route calls — there is no in-process `start_run`/`complete_run` pairing on this
  ingest path today.
- **`agent-cli report-run`** (`agent_core/cli/reporting.py::cmd_report_run`) already accepts any
  string for `--status` and passes it straight through in `body["status"]` — no CLI change is
  needed to send `"started"`, only a server change to accept it.
- **The build skill's Step 0**, changed by this spec: `claude_plugin/skills/feature-build/SKILL.md`
  admits the packet, then proceeds straight to Step 1 today with no run report of any kind until
  Step 5 (`report-run` at the end).
- **§11's risk routing** (`test_coverage.risks`) is phase-b/71's own concern (ADR 0208) and is
  read, not re-decided, here — this spec's routing map sends `test_coverage` (the test-plan text)
  to §10 and leaves `risks` extraction on that same entry to phase-b/71's existing SPA code.

## Decisions Required

All rows closed 2026-09-24 by the owner's ruling on request 01, recorded in the request's
[contract.md](../../../requests/01-open-dossier/contract.md) and expanded into ADR 0210. None may
be re-opened by a build session.

| # | Decision | State |
|---|---|---|
| 1 | ~~Whether a moment ever re-drafts existing text~~ | closed — contract C1 / ADR 0210 §1 (append-only, never; no LLM call on any of the 7 paths) |
| 2 | ~~Where each moment's text is shown~~ | closed — contract C2, C5 / ADR 0210 §2 (under its own card, and in the one full log, composed at read time, no second store) |
| 3 | ~~Which moments add text~~ | closed — contract C3 / ADR 0210 (seven, listed) |
| 4 | ~~How "build started" reaches the server~~ | closed — contract C4 / ADR 0210 §4 (through `POST /api/runs`, a new `"started"` status, best-effort, never blocks the build) |
| 5 | ~~Whether a push channel is needed~~ | closed — contract C6 / ADR 0210 §5 (no; the existing 3-second poll already satisfies it) |

## Verified Decisions

1. **The seven moments and their card, verbatim from ADR 0210 §2's table:** dossier opened → §01
   (unchanged, already the `FeatureBriefLead` brief); plan submitted → §03 (`gate` =
   `feature_spec`/`level_2`, unchanged writer); question answered → §03 (`gate` = `gate_question`
   — ADR 0210 §3: today's only gate-question source is `planning_question` at `stage in {"plan",
   "level-2"}`, both pre-spec and both §03; no per-entry lookup needed); spec approved → §03
   (`gate` = `level_1_decision`, plus any other resolved-approval entry whose `type` maps to §03);
   build started → §10 (`gate` = `build_started`, new); build finished → §10 (`gate` =
   `build_finished`, new); PR reported, test plan → §10 (`gate` = `test_coverage`); PR reported,
   risks → §11 (already ADR 0208, reads the same `test_coverage` entry's `risks` field — untouched
   by this spec).
2. **The SPA routing map.** A new `GATE_SECTION: Record<string, string>` in `Dossier.tsx`, sibling
   to `GATE_STEP`/`SECTION_STEP`: `{feature_spec: "03", level_2: "03", level_1_decision: "03",
   gate_question: "03", build_started: "10", build_finished: "10", test_coverage: "10"}`, plus
   every existing resolved-approval `type` already used elsewhere in the file
   (`feature_scope→01`, `ux_intent`, `security_review` — mapped to their own persona-gate cards if
   those cards exist, else dropped from routing with no error). Each `SectionCard` filters
   `dossier.feature_brief_log` to entries whose `gate` maps to its own `section.key` before
   passing them to `FeatureBriefLogView`. The instance at `Dossier.tsx:1874` (the closing-gate
   full log) keeps the **unfiltered** list — it is the "what happened so far" log contract C2
   requires to keep existing alongside the per-card view, not a second one to remove.
3. **`build_started` and `build_finished` are new `gate` values**, written by the server (§10
   below), never by the SPA. Their `text` is a short, deterministic, non-LLM sentence built from
   the run-report body already on hand (`action`, `pr_number`, `started_at`/`completed_at`) —
   e.g. `"Build started for PR #{pr_number}."` / `"Build {status} for PR #{pr_number}."` — composed
   the same way `_append_gate_question_brief`'s `lines` are, no template library, no model call.
4. **`POST /api/runs` accepts `"started"`** as a fourth literal on `RunIngestRequest.status`,
   handled in a branch that returns before `AgentHistoryEngine.record_terminal_run` is ever
   called: when `dossier_id` is present and belongs to the caller's org (the same
   `db.get_dossier` check the route already runs for `dossier_id`/`packet_id`, Review Note 5 of
   ADR 0107), append `{"gate": "build_started", "text": ...}`; failure to append is logged and
   swallowed (mirrors `_append_gate_question_brief`'s try/except). Response: `202
   {"acknowledged": true}`. No `run_id`, no history-engine row, no context-snapshot save — none of
   the terminal-only side effects run for a `"started"` report.
5. **`api_ingest_run`'s existing terminal-`build`/`feature-build` handling gains one more
   best-effort append**, independent of the existing U18 `qe-draft` enqueue: when `action` is
   `build`/`feature-build`, `status` is `succeeded` or `failed`, and `dossier_id` resolves,
   append `{"gate": "build_finished", "text": ...}`. This runs whether or not the run also
   ratifies `qa_test_owner` — it is its own moment, not conditioned on the QE side effect.
6. **`feature-build/SKILL.md` Step 0 gains one call**, after admission succeeds and before Step 1
   begins: `agent-cli report-run --action build --status started --started-at <now, ISO 8601>
   --dossier-id <the admitted dossier id>` (or `--packet-id`, matching whatever Step 0 admitted).
   Its output and any failure are not surfaced to the user narrative — fail-open, exactly as
   `report-run`'s own contract already guarantees (ADR 0044); the skill does not branch on its
   result.
7. **No push channel.** The dossier page's existing 3-second re-fetch while open is unchanged and
   is the acceptance mechanism for "within 3 s, no reload" (contract's Step acceptance #2).
8. **None of the seven write paths calls an `LLMClient`.** This is a grep-verifiable property
   (acceptance criterion #4 of the contract's Steps table) — every text above is composed from
   strings already on hand, not drafted.
9. **`map/05-surface-map.md` is updated** for `POST /api/runs`'s new `"started"` status and its
   dossier-append side effect, and for `report-run`'s now-documented `--status started` use
   (contract C4's own note; this is a public-surface change).

## Scope boundary — not in this spec

- Re-deriving §01/§11/§12's product-scoped baseline text. Untouched (contract, out of scope).
- Notifications (email/Slack) for any of these seven moments. Parked as P3 (contract, out of
  scope; statement #9).
- Any text change triggered by a timer or schedule. Every moment here is a work event (contract,
  out of scope).
- A websocket or server-push channel (contract C6, closed against it).
- phase-b/71's risk-extraction/rendering logic on the `test_coverage` entry's `risks` field —
  read here only to route the entry's *text* (test plan) to §10; the risks sub-rendering on §11 is
  phase-b/71's own, already-closed concern.
- A `gate`→`section` route for any `planning_question`-adjacent gate that does not exist yet (ADR
  0210 §3's deliberate non-speculation).

## Review Notes

1. **A per-card filter, not a per-card write.** The temptation on this spec is to write each entry
   twice — once to the brief, once "for the card" — creating a second ledger that can drift (the
   alternative ADR 0210 explicitly rejects). Verify `git diff` shows exactly one new
   `append_dossier_feature_brief` call site per new moment (build_started, build_finished), never
   two.
2. **`"started"` must never reach `record_terminal_run`.** A regression here would either 422 every
   `report-run --status started` call (breaking C4 outright) or, worse, corrupt the history
   engine's terminal-status invariant. The evaluation criteria in `tasks/03` grep for this
   explicitly.
3. **The full "what happened so far" log must still exist somewhere on the page** after per-card
   filtering ships — contract C2 keeps both. Do not delete the unfiltered instance at
   `Dossier.tsx:1874` while adding the filtered ones.
4. **Build-started is best-effort by contract** (C4: "never blocks the build"). A build must
   proceed to Step 1 even if `report-run --status started` fails outright (bad PAT, network down,
   spooled) — verify the skill does not gate on this call's exit code or output.
5. **Session B depends on session A having landed the server's `"started"` handling** before the
   skill can usefully call it — but the two are independently testable: A's server change can be
   verified with a raw `curl`/httpx POST before the skill is touched.
