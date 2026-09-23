# Spec Plan: The Feature Brief — one living, dossier-scoped context document at every human gate

**Status:** `built` · 2026-09-23 · unit U15 · tasks/01–04 all built across two grouped Mode B sessions, one migration — see `docs/status/phase-b-implementation-log.md` 2026-09-23 Session B entry
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** U15 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) · **Stream:** `agent-context` → `frontend-ux`
**Depends on:** U12 (phase-b/60, built) and U13 (phase-b/61, built) — as *boundaries to keep*, not code to change (see [ADR 0195](../../../../../decisions/0195-the-feature-brief-accumulates-by-same-call-appends-and-read-time-composition-it-joins-the-u12-and-u13-ledgers-never-duplicates-them.md) §2)
**Governing ADRs:** [0194](../../../../../decisions/0194-the-feature-brief-is-one-living-dossier-scoped-document-drafted-in-the-persona-passs-own-call-and-stored-as-one-json-column-on-dossiers.md) (identity, storage, sections, intake producer) · [0195](../../../../../decisions/0195-the-feature-brief-accumulates-by-same-call-appends-and-read-time-composition-it-joins-the-u12-and-u13-ledgers-never-duplicates-them.md) (append contract, ledger relationship) · [0196](../../../../../decisions/0196-the-feature-brief-is-rendered-versioned-and-pinned-never-signed-never-blocking.md) (rendering, versioning, the context bundle). Also binding: [0094](../../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §1/§2 · [0099](../../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md) §3 · [0103](../../../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §7 · [0114](../../../../../decisions/0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md) §1 · [0113](../../../../../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md) §1/§4 · [0187](../../../../../decisions/0187-the-dossier-page-shows-the-work-object-every-section-card-renders-the-document-its-step-acts-on.md) §1/§3 · [0183](../../../../../decisions/0183-every-request-carries-a-short-system-written-heading-with-a-kind-prefix.md) §3 · [0182](../../../../../decisions/0182-submitting-a-work-request-opens-the-level-1-gate-at-the-intake-route-not-the-job.md) §3 · [0185](../../../../../decisions/0185-gates-open-in-sequence-one-live-step-per-request-the-order-is-llm-finalized-at-open-dossier-and-no-admin-override-exists.md) · [0189](../../../../../decisions/0189-the-dossier-learns-one-append-only-dossier-learnings-ledger-feeds-the-later-cards-planning-reruns-and-the-build.md) · [0190](../../../../../decisions/0190-the-decision-ledger-rides-the-feature-spec-packet-rows-close-through-the-existing-answer-channels-and-the-mark-ready-signature-ratifies-them.md) · [0152](../../../../../decisions/0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md) §1/§2 · [0151](../../../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) · [0039](../../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) · [0035](../../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) · [0176](../../../../../decisions/0176-the-request-form-picks-no-repo-the-dossier-opens-product-scoped-and-pr-evidence-attaches-to-the-prs-own-connection.md) §3

## Problem

A work request opens the level-1 gate correctly (ADR 0182), but the personas deciding on it are
shown the wrong things: the product's entire §01 introduction where the feature's own scope
should be; no dispatch (computed, stored on `patch_data`, never rendered); no staleness; no
synthesis of what the request *means*; and no accumulating "what happened so far" across gates.
The PM signs "the scope" without seeing it. The Feature Brief closes this: one living,
dossier-scoped document — drafted at intake by the existing persona pass, appended by every
gate's producing call, composed with the ledgers that already exist — rendered identically to
every viewer at every gate.

## Existing System Fit

Nothing here needs a new object class, a new queue, or a seventh packet type:

- **The intake's strongest context read already happens** — `_compute_and_store_required_personas`
  (`agent_core/cli/dossier.py`) reads the product profile, every connection's mirrored docs and
  every stored repo profile (ADR 0176 §3) in one class-A call. The brief rides that call's reply.
- **The dispatch already exists and is already stored** on the level-1 gate's `patch_data.dispatch`
  (`_helpers.open_level_1_for_dossier` → `level_1.compute_level_1_dispatch`, LLM-free, ADR 0094
  §2). Only the render is missing.
- **The ledgers already exist** — `dossier_learnings` (migration `0063`, ADR 0189) and the
  `decisions_required`/`decisions_verified` payload rows (ADR 0190). The brief joins them; it is
  not a third ledger.
- **The one plan-landing helper already exists** — `plan_submissions.submit_plan`, shared by the
  DB-direct and developer-machine shapes (ADR 0152 §3). The planning append rides it.
- **The fail-open job-pass pattern already exists three times over** — `suggestion_error`,
  `sequence_error`, `heading_error` (ADR 0182 §3 / ADR 0183 §3). `brief_error` is the fourth.
- **The bundle and its pinning already exist** — `runtime_context.build_runtime_context` and
  `context_version` (ADR 0152 §1/§2). The brief joins the dossier half and the version items.

## Functional Behavior

1. **Intake (the `open-dossier` job, both paths):** the persona pass's one class-A call now
   returns the persona set *and* the brief draft. The brief is stored as v1 on
   `dossiers.feature_brief_json`; a failure stores `brief_error` and leaves the column NULL.
   Intake is never blocked (ADR 0194 §2).
2. **Level-1:** the card shows the brief, the dispatch (blocks / seams with consumer states /
   repos) and the staleness line, identical for every viewer. Resolving the gate appends a
   deterministic entry (ratified personas, kind correction, repos, signer) — brief v2 (ADR 0195
   §1, ADR 0196 §2).
3. **Planning and level-2:** the call that drafts the `feature_spec` packet also writes one short
   append — what this plan decides, what it asks — landed by `submit_plan` when it creates the
   packet; each `planning_question` round appends again. Level-2's entries are labelled with the
   repo and hand-off packet (ADR 0195 §1).
4. **Every other gate** (feature_scope, test_coverage, ux_intent, security_review, ui_review,
   mark-ready, §11/§12 flips): a deterministic resolve-time append from the resolution's own
   strings. No model call is added anywhere (ADR 0195 §1).
5. **Every gate card** renders the composed "what happened so far" log above the artifact; the
   dossier's §01/§03 cards lead with the brief and keep the `BaselineArtifact` below it (ADR 0196 §2).
6. **The runtime bundle** returns the brief + composed log in its `dossier` half and pins
   `["feature_brief", dossier_id, version]` into `context_version` (ADR 0196 §3).

## Data Changes

- **Migration `0065`**: one nullable `TEXT` column `feature_brief_json` on `dossiers`, both
  backends. Store/append helpers land in `db.py` + `db_sqlite.py` + `db_postgres.py` together
  (guardrail A7). No other table changes. **One migration total.**
- `ProductUnderstandingAgent.compute_required_personas`' reply contract widens (prompt + parse):
  the persona-set fields are unchanged, `brief` is optional, the two halves fail independently.

## API Contract

No new route family (K3 untriggered). The brief rides `GET /api/dossiers/{id}` (the row the SPA
already fetches) and `GET /api/runtime/context` (whose dossier half gains two keys, an amendment
to ADR 0152 §1's list — recorded in ADR 0196 §3). The append write path is internal (`submit_plan`
and the resolve sites); no `/api/*` write surface is added.

## Risks

- **Prompt-widening regression:** the persona pass's reply must keep parsing when the model omits
  `brief`. Mitigated by independent fail-open halves and the three-precedent pattern.
- **Log composition cost:** the composed read joins three stores per card render — bounded by
  the dossier's gate count (~10 appends + learnings rows); no pagination question arises at this
  scale.
- **Bundle drift:** including the brief in `context_version` means brief appends move the pinned
  version for plans drafted later. That is the intended surfaced-not-enforced semantics
  (ADR 0152 §2's own pattern), not a defect.

## Implementation Plan — two grouped sessions (one migration, per CLAUDE.md §2's grouping rule)

| Session | Tasks | Stops when |
|---|---|---|
| **A** (`agent-context`) | `tasks/01` (migration + store/append helpers + intake producer) → `tasks/02` (level-1 deterministic append + card render: brief, dispatch, staleness) | Each task's Evaluation Criteria verified in full before the next starts |
| **B** (`agent-context` → `frontend-ux`) | `tasks/03` (planning/level-2 same-call appends via `submit_plan`, the composition helper, the runtime bundle) → `tasks/04` (dossier §01/§03 brief lead; the "what happened so far" log on every gate card) | Same; session B's SPA work verifies with `tsc -b` + build + a real-browser walkthrough |

## Constitutional Alignment

- **N17 honored** — this session wrote ADRs, this plan and task files; no code.
- **ADR 0094/0015** — the brief is drafted in the `open-dossier` job; the level-1 gate and every
  render path stay LLM-free; the hosted app never executes.
- **ADR 0099/0103** — no seventh packet type; the brief is human-gate context, deliberately
  outside the admission boundary.
- **ADR 0114** — every LLM-written word in the brief (intake draft, planning appends) is written
  in the call that produces that gate's artifact; signed summaries are cited, never paraphrased.
- **ADR 0113/0187/0037** — one card for every viewer; the signed artifact stays on the card;
  additive skip-on-absent rendering.
- **ADR 0189/0190/0066** — the brief writes no `dossier_learnings` row, grows no U13 key, and
  composes rather than copies — one authored source per fact.
- **ADR 0039/0035** — staleness and brief version are surfaced, never enforced; the brief is
  `observed`-grade, never ratified; no resolve path reads it.
- **A7/K7/K8** — both backend store-function sets land together; no new tests unless asked; no
  commit unless asked.

## Decisions Required Before Implementation

All closed 2026-09-23 — every row from the bound ADRs and repo evidence; no owner ruling was
needed beyond the intent already fixed in the unit's brief. Struck through — **never re-opened,
never taken as a fork**:

| # | Decision | State |
|---|---|---|
| 1 | ~~Identity & storage: column on `dossiers` vs new versioned table vs packet payload~~ | closed — [ADR 0194](../../../../../decisions/0194-the-feature-brief-is-one-living-dossier-scoped-document-drafted-in-the-persona-passs-own-call-and-stored-as-one-json-column-on-dossiers.md) §1 (one JSON column, migration `0065`; in-JSON monotonic version; table and packet rejected on read-path and admission grounds) |
| 2 | ~~Sections of the brief~~ | closed — [ADR 0194](../../../../../decisions/0194-the-feature-brief-is-one-living-dossier-scoped-document-drafted-in-the-persona-passs-own-call-and-stored-as-one-json-column-on-dossiers.md) §1 (exactly the owner's five: `meaning`, `touches` (keys + why, joined to the live dispatch), `decisions_needed` (options only where genuinely asking/choosing), `sources` (staleness), `appends[]`) |
| 3 | ~~The intake producer: widen the persona call vs a second call; fail-open contract~~ | closed — [ADR 0194](../../../../../decisions/0194-the-feature-brief-is-one-living-dossier-scoped-document-drafted-in-the-persona-passs-own-call-and-stored-as-one-json-column-on-dossiers.md) §2 (same call widened, ADR 0114 economy; `brief_error` fail-open, intake never blocked, halves fail independently) |
| 4 | ~~The per-gate append contract: which gates append, how, and where~~ | closed — [ADR 0195](../../../../../decisions/0195-the-feature-brief-accumulates-by-same-call-appends-and-read-time-composition-it-joins-the-u12-and-u13-ledgers-never-duplicates-them.md) §1 (same-call prose where a producing call exists — plan/level-2 via `submit_plan`; deterministic resolve-time appends everywhere else; **the QA/`test_plan` same-call append stays an open row pointing at Session 3** — dependency recorded, not designed here) |
| 5 | ~~Relationship to U13's ledger (and U12's): absorb, feed-from, or coexist~~ | closed — [ADR 0195](../../../../../decisions/0195-the-feature-brief-accumulates-by-same-call-appends-and-read-time-composition-it-joins-the-u12-and-u13-ledgers-never-duplicates-them.md) §2 (coexist with a named division of labor; the brief authors nothing the ledgers already author and composes their facts at read time — the ADR 0066 drift guard) |
| 6 | ~~Rendering: the §01 dump, the level-1 card, every later gate card~~ | closed — [ADR 0196](../../../../../decisions/0196-the-feature-brief-is-rendered-versioned-and-pinned-never-signed-never-blocking.md) §2 (brief leads, `BaselineArtifact` stays — addition not replacement; level-1 gains brief + dispatch + staleness; every gate card gains the composed log; one card for every viewer) |
| 7 | ~~Signature semantics: what each append does to signed versions~~ | closed — [ADR 0196](../../../../../decisions/0196-the-feature-brief-is-rendered-versioned-and-pinned-never-signed-never-blocking.md) §1 (the brief is never signed; monotonic `version`, surfaced never enforced; ADR 0114 binds production, not attestation) |
| 8 | ~~The context bundle: in or out, and named either way~~ | closed — [ADR 0196](../../../../../decisions/0196-the-feature-brief-is-rendered-versioned-and-pinned-never-signed-never-blocking.md) §3 (**included** in the `dossier` half + one `context_version` item; the exclusion would have re-litigated at build time, so it is named here) |

**One open row, by instruction:** the QA/`test_coverage` gate's *same-call* append (decision 4)
waits on Session 3's QA agent spec (`test_plan` today is a regex, `plan_build.py:75`). Until that
spec lands, the QA gate appends deterministically at resolve like every other human-resolved
gate — nothing in U15 waits on it.

## Verified Decisions

Implementation-shape answers, closed from repo evidence — restated so no task re-derives them:

1. **Column and shape.** `dossiers.feature_brief_json` (nullable `TEXT`, both backends, migration
   `0065`; `NULL` never backfilled — the `work_kind` precedent). Stored shape exactly as
   [ADR 0194](../../../../../decisions/0194-the-feature-brief-is-one-living-dossier-scoped-document-drafted-in-the-persona-passs-own-call-and-stored-as-one-json-column-on-dossiers.md)
   §1's JSON. The append helper bumps `version` and refuses a stale read-modify-write (retry
   once, then surface) — insurance, not enforcement.
2. **The reply contract widens additively.** `compute_required_personas` returns its existing
   keys unchanged plus an optional `brief` object; the brief half and persona half fail
   independently; `brief_error` joins `suggestion_error`/`sequence_error`/`heading_error` in the
   dossier's meta claims (`merge_dossier_meta`).
3. **`touches` stores keys, the card joins.** The pass stores `block_keys`/`seam_keys`/`repos`
   plus one line of "why" prose; the dispatch (and roster rows) remain the single authority on
   what is touched — the card joins at render time, never copies lists.
4. **The planning append rides `submit_plan`** — one post-creation step inside the helper both
   shapes call (DB-direct and developer-machine, ADR 0152 §3); the entry lands only when a packet
   is created (a questions-only submission appends when its round resolves and the re-draft lands).
   Entries are omitted, never empty (the A7 pattern).
5. **The log view is composed, never stored.** One helper (`_compose_feature_brief`-shaped, next
   to `_compose_dossier_learnings_file`) joins `appends[]` + `dossier_learnings` + resolved
   dossier-gate approvals in sequence order; the implementation picks **either** a sibling
   deterministic write at the resolve sites **or** reading the approvals rows directly — one read
   shape, recorded here as: **read the approvals rows directly; no second write path** (fewest
   writers, zero new resolve-site code beyond what decision 4 already requires for the brief).
6. **Rendering is additive and skip-on-absent.** `Dossier.tsx`'s §01/§03 cards lead with the
   brief when present and render exactly as today when absent; `BaselineArtifact` is untouched in
   shape and stays on the card. The level-1 card's additions render from `patch_data.dispatch`
   (already stored — the unknown-consumer message carried through verbatim, ADR 0093 §5). No
   rendering path or default varies by viewer persona (ADR 0113 §4).
7. **No resolve path reads the brief.** Nothing in `approve_approval`, `resolve_approval_decision`,
   `_approve_level_1_decision`, `_approve_feature_spec_build_approval`, `_maybe_open_closing_gate`
   or the sequence machinery reads `feature_brief_json` or the composed log (ADR 0039; verified
   in the diff at build time).
8. **The bundle change is additive and pinned.** `build_runtime_context`'s `dossier` half gains
   `feature_brief` (verbatim stored brief) and `feature_brief_log` (composed); `context_version`
   gains `["feature_brief", dossier_id, version]`; a `dossier_id`-less call is byte-identical to
   today's. The stored brief's version, not the log's row count, is the version item.
9. **Test close-out — no suite run in-session (owner's standing instruction; the phase-b/58–61
   precedent).** Backend tasks verify with scratch scripts against real store/append/compose
   calls (verification scripts, deleted after); SPA tasks verify with `npx tsc -b`, `npm run build`
   exit 0 and a real-browser walkthrough of the level-1 and §01 signer paths. No new tests (K7).
   The pytest run is owed once at each session's end and recorded as the before/after count in the
   implementation log; the spec-status `tests` field carries the after-count.

## Start here (Mode B — sessions A then B)

| Task | Session | Stream | Summary |
|---|---|---|---|
| [tasks/01](tasks/01-brief-storage-and-intake-producer.md) | A | `agent-context` | Migration `0065` + store/append helpers + the intake producer (widen the persona call, fail-open) |
| [tasks/02](tasks/02-level-1-append-and-card.md) | A | `agent-context` → `frontend-ux` | Level-1's deterministic append + the level-1 card (brief, dispatch, staleness) |
| [tasks/03](tasks/03-appends-composition-and-the-bundle.md) | B | `agent-context` | Planning/level-2 same-call appends via `submit_plan`, the composition helper, the runtime bundle |
| [tasks/04](tasks/04-dossier-cards-and-the-log.md) | B | `frontend-ux` | §01/§03 brief lead with `BaselineArtifact` kept; the "what happened so far" log on every gate card |

## Review Notes

1. **The brief is not a packet.** A naive reading of "shared context at every gate" reaches for
   `packets` (admission! signing! versioning!). ADR 0194 §1 forecloses it: no admission, no
   required-set entry, no `packet_types.py` edit, no `verify_packet_wiring()` change. If a task
   diff touches `packet_types.py`, it has drifted.
2. **A brief failure must not disturb the persona set, and vice versa.** The two halves of the
   widened reply fail *independently* — a malformed `brief` with a valid persona set stores the
   personas and the `brief_error`; the reverse too. One try/except around both is the bug.
3. **The composed log has one read shape.** Verified Decision 5 names it: read the approvals rows
   directly. Adding a second, resolve-site log write "for completeness" creates the third ledger
   ADR 0195 §2 exists to prevent.
4. **`BaselineArtifact` is not deleted, repointed or reshaped on §01.** The brief leads; the
   signed product §01 stays below it, same component, same props. "Replace the dump" was the
   problem statement's words for the *lead*, not for the artifact — ADR 0196 §2 is explicit.
5. **The level-1 dispatch render must not call `compute_level_1_dispatch`.** The dispatch is
   already on `patch_data`; the card joins its stored keys to roster rows at read time. Re-running
   the join in a render path is a hosted-side execution (ADR 0015) and a second authority (ADR 0024).
6. **`submit_plan`'s append must be idempotent with the submission.** A repeated `submission_key`
   returns the existing ids and must not append a second entry (key the append on the packet id it
   already created — the idempotency the helper already implements, extended by one write).
7. **The bundle without `dossier_id` is byte-identical.** `agent-cli context --repo-connection-id`
   (no dossier) must compose exactly today's keys — the brief rides the dossier half only.
8. **Sequencing is not enforced by the brief.** `decisions_needed` suggesting "answer §12's
   question before §03" is prose. Nothing may order, gate or block on it — ADR 0185 owns ordering,
   ADR 0039 owns enforcement. If a diff makes any resolve path read the brief, it has crossed a
   Never Do (ADR 0195 §3 / Verified Decision 7).
