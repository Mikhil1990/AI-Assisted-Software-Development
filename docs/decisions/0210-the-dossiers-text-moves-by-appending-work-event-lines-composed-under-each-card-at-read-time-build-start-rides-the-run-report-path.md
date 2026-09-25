# 0210. The dossier's text moves by appending work-event lines, composed under each card at read time; build start rides the run-report path

**Status:** Accepted — decided 2026-09-24 (Mode A, unit **U23**, stream `agent-context`). Spec
[phase-b/72](../constitution/specs/phase-b/72-a-dossiers-cards-fill-in-as-the-work-moves/spec-plan.md).
**Date:** 2026-09-24
Request [01-open-dossier](../constitution/requests/01-open-dossier/request.md) — decided by the
decider's [contract.md](../constitution/requests/01-open-dossier/contract.md) C1, C2, C4; expanded
here per [ADR 0209](0209-the-unit-of-work-is-the-owners-request-statements-are-captured-verbatim-and-read-back-before-decisions-close.md)
§6 (a writer expands a closed contract, it never re-decides it).
**Builds on:** [ADR 0195](0195-the-feature-brief-accumulates-by-same-call-appends-and-read-time-composition-it-joins-the-u12-and-u13-ledgers-never-duplicates-them.md)
(the brief accumulates by same-call append and is composed at read time from three sources, never
a fourth store), [ADR 0176](../constitution/specs/phase-b/60-the-dossier-learns/spec-plan.md) (no
drafter is ever re-invoked to refresh a dossier section), [ADR 0044](0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)
(one run-report ingest channel, fail-open, spooled), [ADR 0107](0107-a-native-run-carries-the-admission-provenance-that-joins-it-to-its-work-request.md)
(a native run carries `dossier_id`/`packet_id`), [ADR 0208](0208-a-features-risks-start-from-product-incidents-and-are-filled-in-for-the-feature-at-spec-writing-and-after-the-build.md)
(§11's own layered risks — untouched by this ADR).

## Context

The owner opens a feature's dossier expecting to see its text update as the work happens, without
re-running anything (statement #12, the request's scenario). Today the brief already accumulates
by append (ADR 0195), but only five of seven work moments write to it, the log renders as one
undifferentiated list under every card rather than under the card each entry belongs to (so most
cards look empty even once work has happened), and nothing on the server ever hears that a build
has *started* — only that one finished. The owner's ruling (statements #13–#16, closed in
[contract.md](../constitution/requests/01-open-dossier/contract.md) C1–C5):

- text only ever gains lines; no section's existing text is ever rewritten, and no model call is
  ever invoked to make it move ("13 both hold" — no re-draft, yet new text still appears);
- each event shows under the card it belongs to, and also in the one "what happened so far" log,
  composed at read time from records that already exist;
- seven moments add text, two of which — build started, build finished — do not exist today;
- build finished already has a channel (`agent-cli report-run --dossier-id`); build started must
  reuse that same channel rather than open a second one.

## Decision

### 1. Text moves only by appending; no re-draft, ever (contract C1)

Every one of the seven moments below writes through the same `db.append_dossier_feature_brief`
guarded read-modify-write unit U15 already built (ADR 0194 §2, ADR 0195 §1) — the same mechanism
`plan_submissions.py`, `_helpers.py::_approve_level_1_decision`, and
`_helpers.py::_append_gate_question_brief` already use. No new store, no new drafter, no LLM
client on any of these seven write paths. A section's own text (its baseline row, its packet
payload) is never touched by any of these appends — only the brief's `appends[]` array grows.

### 2. Each entry renders under its own card, and also in the one full log (contract C2, C5)

Every append entry already carries a `gate` key (`level_1_decision`, `feature_spec`/`level_2`,
`gate_question`, `test_coverage`, and the two new ones this ADR adds: `build_started`,
`build_finished`). The dossier page composes the same `feature_brief_log` it already composes
(`_compose_feature_brief_log`, unchanged) and the SPA adds one mapping — a `gate` → section `key`
table, sibling to the existing `GATE_STEP`/`SECTION_STEP` maps — so each `SectionCard` filters the
one composed list to the entries whose `gate` maps to its own `key` before passing it to
`FeatureBriefLogView`. The full, unfiltered list continues to render as today's "what happened so
far" log (currently rendered a second time at the closing gate, ~`Dossier.tsx:1874`). No second
read, no second store: one list, filtered twice at render time by a pure lookup.

The routing table, by moment (contract C5):

| Moment | `gate` value | Card |
|---|---|---|
| Dossier opened | *(existing `brief`-origin entries with no append `gate` — the drafted-at-open brief itself, rendered by `FeatureBriefLead`, already lands on §01/§03; no change)* | 01 |
| Plan submitted | `feature_spec` / `level_2` | 03 |
| Question answered | `gate_question` | 03 (the only gate that opens a `planning_question` today — see §3) |
| Spec approved | `level_1_decision`, and every other resolved gate approval (`origin: "approval"` entries, already keyed by `a.get("type")`) | 03 (`level_1_decision`, `feature_spec`) or the gate's own card |
| Build started | `build_started` (new) | 10 |
| Build finished | `build_finished` (new) | 10 |
| PR reported (test plan) | `test_coverage` | 10 |
| PR reported (risks) | `test_coverage.risks` | 11 (already ADR 0208 — untouched) |

### 3. A `gate_question` entry routes to §03 — the only gate that asks one today

`_append_gate_question_brief` is called from exactly two places
(`_approve_planning_question`, `_reject_planning_question`), and both resolve the one gate type
that ever asks a planning question: `planning_question`, opened only at `stage in {"plan",
"level-2"}` (`plan_submissions.py::_open_planning_question_gates`) — both pre-spec stages that
land on §03. Contract C5's "the card of the gate that asked it" is therefore §03 for every
`gate_question` entry that exists today; no new lookup is needed. If a future gate type grows its
own question flow, its append gains a `section` key at that time — not speculatively here.

### 4. Build started reuses the run-report path; build finished gets its own explicit append (contract C4)

**Build started.** `POST /api/runs` (`RunIngestRequest.status`) accepts a new literal `"started"`
in addition to the three terminal values in `_TERMINAL_RUN_STATES`. A `"started"` report:

- is never passed to `AgentHistoryEngine.record_terminal_run` (which requires a terminal status —
  unchanged, ADR 0044);
- does nothing but, when `dossier_id` is present (verified to belong to the caller's org exactly as
  every other optional id already is — Review Note 5 of ADR 0107), append one
  `{"gate": "build_started", "text": ...}` entry to that dossier's feature brief;
- returns `202 {"acknowledged": true}` — no `run_id`, because no run row is created;
- is best-effort exactly like the existing side effects on this route: an append failure is logged
  and swallowed, never a 5xx (mirrors `_append_gate_question_brief`'s own try/except shape).

`agent-cli report-run` gains no new flag: `--status started` is already a legal value of the
existing `--status` argument, and the CLI's fail-open spool/flush machinery is unchanged (a spooled
`started` report simply flushes as a `started` report later — stale by the time it lands, but
harmless, since it only ever appends a line, never blocks anything downstream). The
`feature-build` skill's Step 0 calls `agent-cli report-run --action build --status started
--started-at <now> --dossier-id <id>` immediately after admission succeeds, before Step 1 begins;
a failure to report is swallowed by the existing fail-open contract and never blocks the build
(contract C4: "best-effort and never blocks the build").

This is a public-surface change to `POST /api/runs` and to `agent-cli report-run`'s accepted
`--status` values — `map/05-surface-map.md` is updated in the same task that makes the change
(contract C4's own note).

**Build finished.** No new channel. `api_ingest_run`'s existing terminal-`succeeded`/`failed`
handling for a `build`/`feature-build` action with a `dossier_id` gains one additional, independent
best-effort append: `{"gate": "build_finished", "text": ...}`, summarizing action/status/PR from
the report body already on hand. This runs regardless of whether the run also ratifies
`qa_test_owner` and enqueues `qe-draft` (unit U18, unchanged, ADR 0202) — "build finished" is its
own moment, distinct from "test plan drafted."

### 5. No push channel; the existing 3-second poll already satisfies "without re-running anything" (contract C6)

The dossier page's existing 3-second re-fetch while open (`Dossier.tsx:2100-2108`, unchanged) is
sufficient: a build-started append lands well within one poll interval of admission succeeding,
and every other moment already lands synchronously with the action that causes it. No websocket,
no SSE, no new poll interval.

## Rejected alternatives

- **A new "build events" endpoint or channel** for build-started, rather than reusing
  `POST /api/runs`. Rejected: it would open a second ingest channel for a fact-shape (a run's
  lifecycle) `POST /api/runs` already owns (ADR 0044's one-channel principle).
- **Re-invoking a drafter whenever the work moves**, to keep a section's prose "current." Rejected
  outright by contract C1 / statement #13 — it breaks the append-only guarantee ADR 0176 already
  established and would re-open the door to unbounded model calls on every gate resolution.
- **A per-card copy of each entry, written at event time.** Rejected: a second ledger that can
  drift from the composed log ADR 0195 already established as the single source. Filtering the one
  composed list at render time keeps exactly one write path per moment.
- **Websocket/server push** for near-real-time cards. Rejected — the owner sees no gain over the
  existing 3-second poll (contract C6), and it adds an operational channel.

## Consequences

- Two new `gate` values (`build_started`, `build_finished`) and one new `RunIngestRequest.status`
  literal (`"started"`), handled by `api_ingest_run` without touching
  `AgentHistoryEngine.record_terminal_run`'s terminal-only contract.
- One SPA change: a `gate` → section-`key` routing table, and each `SectionCard` filters
  `dossier.feature_brief_log` by it before rendering `FeatureBriefLogView`; the existing
  unfiltered instance stays as the full log.
- `feature-build/SKILL.md` Step 0 gains one `agent-cli report-run --status started` call.
- `map/05-surface-map.md`'s `POST /api/runs` and `report-run` rows are updated for the new
  `started` status and its dossier-append side effect.
- No migration — everything rides the existing `feature_brief_json` column and the existing
  `approvals`/`dossier_learnings` sources `_compose_feature_brief_log` already reads.
