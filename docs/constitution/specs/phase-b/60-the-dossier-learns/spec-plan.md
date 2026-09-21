# Spec Plan: The dossier learns — one append-only learning ledger feeds the later cards, planning re-runs and the build

**Status:** `built` · 2026-09-22 · unit U12 · Session A (tasks 01–02) and Session B (task 03) done; all criteria verified by scratch scripts + Chromium walkthrough + `tsc -b`/`npm run build` exit 0; pytest 689 passed, 12 skipped before and after each session (no tests added); not verified: the Postgres backend and the `_regenerate_recycled_packet` append (only the `_maybe_resume_planning` path was exercised) · streams `agent-context` → `frontend-ux` · one migration (0063)
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** U12 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) · **Stream:** `agent-context` → `frontend-ux`
**Depends on:** U10 (phase-b/58, built) and U11 (phase-b/59, built) — this spec's read paths render
on the surfaces they built and fill the boundary ADR 0188 VD5 parked as U12's.
**Governing ADR:** [0189](../../../../../decisions/0189-the-dossier-learns-one-append-only-dossier-learnings-ledger-feeds-the-later-cards-planning-reruns-and-the-build.md)
(read in full before any task). Also binding:
[0093](../../../../../decisions/0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md) ·
[0039](../../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) ·
[0062](../../../../../decisions/0062-recommendations-are-their-own-record-type-never-an-approval-row.md) ·
[0099](../../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md) §3 ·
[0103](../../../../../decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §7 ·
[0176](../../../../../decisions/0176-the-request-form-picks-no-repo-the-dossier-opens-product-scoped-and-pr-evidence-attaches-to-the-prs-own-connection.md) ·
[0185](../../../../../decisions/0185-gates-open-in-sequence-one-live-step-per-request-the-order-is-llm-finalized-at-open-dossier-and-no-admin-override-exists.md) ·
[0151](../../../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) ·
[0024](../../../../../decisions/0024-ticketing-webhook-intake-is-the-job-queues-first-automatic-submitter.md)'s
one-authored-source discipline ·
[0188](../../../../../decisions/0188-the-digest-carries-a-decision-record-a-hand-close-ships-the-full-digest-and-the-close-dialog-acknowledges-missing-evidence.md) VD5 ·
[0187](../../../../../decisions/0187-the-dossier-page-shows-the-work-object-every-section-card-renders-the-document-its-step-acts-on.md) ·
[0162](../../../../../decisions/0162-the-ui-explains-itself-content-first-one-primary-action-no-text-doing-the-layouts-job.md) ·
[0184](../../../../../decisions/0184-a-request-can-be-found-followed-and-decided-sessions-live-inbox-decides-on-the-page-features-archive.md) §2

## Problem

A request's decisions do not learn from each other. The one forward loop is `planning_question`
(ADR 0108) — the gate's answer re-invokes planning with `--clarifying-answers`. Everything else
dead-ends in code: a §11/§12 send-back reason is written to `section_sent_back` meta and read
later only by U11's close-time digest; `approve_with_conditions` conditions and
`RecommendationsBlock` entries render once and reach no machine; ADR 0185 sequences the decisions
but carries no information between them — the §11 signer's card opens with no trace of why §12
was sent back two steps earlier. ADR 0188 VD5 left the while-open accumulation explicitly to this
unit.

## Existing System Fit

Everything the write paths need is already resolved in code at the moment of writing:

- The send-back route (`api_send_back_dossier_section`, `_app.py:5120`) already holds the reason,
  actor, section key and persona check; the ledger write sits beside the existing meta write.
- The shared resolve dispatch (`_helpers.py:5114` `LEGAL_DECISIONS`, conditions stored at
  `:5305`) already holds the verb, reason and `conditions_json` for every dossier-bound gate.
- The promotion verb's check is `_require_assigned_or_substitute` — ADR 0151 §2's shape, already
  used by every persona-checked route.
- `_maybe_resume_planning` (`_helpers.py:4823`) already composes a file and appends a flag to the
  stashed replay argv — `--dossier-learnings` rides exactly that mechanism.
- `packet_types.py`'s frozen registry carries `optional_fields` per type — a one-line widening of
  `feature_spec`'s declared shape; `create_packet`/`list_packets` exist in both backends.
- The read paths reuse `request_sequence` (ADR 0185's one ordering source) and
  `api_get_dossier`'s additive-key precedent (`section_artifacts`, `session_id` — ADR 0187).

## Functional Behavior

Every gate resolution that says something worth carrying — a send-back reason, conditions, a
rejection reason, a promoted recommendation — writes one append-only `dossier_learnings` row,
deterministically, server-side, with no LLM in the write path. When a later step goes live, its
card pre-fills a read-only "What earlier steps learned" block: the ledger entries whose origin
step precedes the live step in the request's stored sequence (all entries, time-ordered, on a
grandfathered non-sequenced request). When planning re-runs on the dossier, the ledger rides the
replay argv as `--dossier-learnings <path>`; when planning (re)drafts the `feature_spec` packet,
the ledger rides its payload as a structured `dossier_learnings` array the build consumes through
the existing admission path. While the request is open, the page renders a "What was learned so
far" block (distinct from U11's close-time decision record). Nothing re-invokes a drafter for a
dossier's own section text — ADR 0176 stands (owner, 2026-09-21).

## API Contract

One new route (guardrail K3, decided in ADR 0189 §2):

```
POST /api/dossiers/{dossier_id}/recommendations/{recommendation_id}/promote
  → persona-checked (owning persona of the attached gate, or org admin substitute — ADR 0151 §2),
    CSRF-protected; copies the recommendation body into a new ledger entry
    (origin_kind="recommendation", origin_id=<the row>); the recommendations row is never mutated.
  → 404 unknown recommendation/dossier · 403 not the owning persona/admin · 409 dossier closed
```

Additive, read-only key on `GET /api/dossiers/{dossier_id}` (the `section_artifacts` precedent —
absent on older API responses):

```
learnings: [ { event, text, origin_kind, origin_type, origin_id,
               author_persona, author_user_id, created_at } ]   // newest first
```

Planning's replay argv gains one optional flag: `--dossier-learnings <path>` (appended by the
composition helper; absent when the ledger is empty). The `feature_spec` packet's optional payload
fields gain `dossier_learnings: [{event, text, origin_type, origin_id, author_persona, created_at}]`.

## Data Changes

**One migration (`0063`), both backends — the spec's only migration**, in tasks/01: the
`dossier_learnings` table (`id` PK · `dossier_id` · `tenant_id` · `origin_kind` · `origin_type` ·
`origin_id` · `event` · `text` · `author_persona` · `author_user_id` · `created_at` ·
`visibility`), append-only by construction (no UPDATE/DELETE path), store helpers
`create_dossier_learning` / `list_dossier_learnings` added to `db.py`, `db_sqlite.py` **and**
`db_postgres.py` together, re-exported from `db.py` (guardrail A7). No dossier column; no change
to `approvals`, `recommendations` or `packets`.

## Decisions Required Before Implementation

All closed 2026-09-21 — decisions 1–3 from repo evidence + the bound ADRs, decisions 3c and 2's
promotion-verb call and decision 4 with the product owner (recorded in
[ADR 0189](../../../../../decisions/0189-the-dossier-learns-one-append-only-dossier-learnings-ledger-feeds-the-later-cards-planning-reruns-and-the-build.md)).
Struck through — **never re-opened, never taken as a fork**:

| # | Decision | State |
|---|---|---|
| 1 | ~~The object: table vs JSON column; entry shape; append-only discipline~~ | closed — ADR 0189 §1 (table; migration 0063; append-only) |
| 2 | ~~Write paths: which events write; is promotion a human verb or automatic~~ | closed — ADR 0189 §2 (four events, deterministic, no LLM; promotion is a **human verb** — owner, 2026-09-21) |
| 3 | ~~Read paths a–d: card pre-fill, planning argv, build packet, while-open block~~ | closed — ADR 0189 §3 (exactly these four; cards filter by sequence position, not persona; 3c **extends the `feature_spec` payload**, no seventh packet type — owner, 2026-09-21) |
| 4 | ~~ADR 0176: does anything re-invoke a drafter for a dossier's own section text~~ | closed — **ADR 0176 stands** (owner, 2026-09-21): the ledger is input to humans and to planning/build runs; no second ADR needed |

**No open rows.**

## Verified Decisions

Implementation-shape answers, closed from repo evidence — restated so no task re-derives them:

1. **The ledger is a table, not a JSON column** (ADR 0189 §1). Four concurrent write sites
   read-modify-writing one dossier row is the lost-update shape; `claims_json` already holds one
   dead-end blob. Migration `0063` is the spec's only migration and lives in tasks/01.
2. **`origin_id` is a structured reference, always** (ADR 0024's discipline, per the unit's
   boundary): every entry carries the approvals/recommendations row id it came from in its
   `origin_id` column and in the packet array's `origin_id` field — ids live in data, never
   embedded in `text` prose. The packet array is composed from ledger rows at draft time; it never
   invents ids.
3. **Cards filter by sequence position, not persona** (ADR 0189 §3a): the block shows entries from
   earlier steps only, using `request_sequence` — ADR 0185's one ordering source. A grandfathered
   (`sequenced: false`) request has no sequence to compare; its block shows all entries in
   `created_at` order. Persona-filtering was rejected — it re-creates the blind hand-off.
4. **The planning flag composes at replay time** (ADR 0189 §3b): `_maybe_resume_planning` (and any
   enqueue resuming planning on a dossier) composes the learnings file and appends
   `--dossier-learnings <path>` to the stashed argv. The stored argv of in-flight requests
   predates the flag and is never migrated; an empty ledger means no flag, no file — argv
   byte-identical to today's.
5. **The packet extension is payload-only** (ADR 0189 §3c): `feature_spec`'s `optional_fields`
   widens in `packet_types.py`; producer/consumer/subject/admission are untouched. No seventh
   packet type (ADR 0099 §3; ADR 0103 §7's one legitimate candidate is unit A2's, not this).
   Planning writes the array when it (re)drafts the packet; build consumes it through the existing
   admission path — no admission change.
6. **The while-open block and U11's close-time record are different surfaces of different data**
   (ADR 0188 VD5's boundary, now filled): `learnings` on the dossier read renders the ledger
   while open; `## The decision record` renders only on the closed digest. Non-promoted
   recommendations never appear in `learnings` — they render in their own ADR 0062 blocks.
7. **A learning write never fails a resolution** (ADR 0189 §2): the ledger write is best-effort
   within the resolution's own transaction semantics — a failure is logged and surfaced, and the
   human's decision of record stands. No gate waits, blocks or times out on a learning (ADR 0039).
8. **Promotion's 409 is `dossier closed`, nothing else** (ADR 0189 §2): a promotion is allowed
   while the dossier is open, against any recommendation on it (pending or resolved attachment —
   the advice's worth carrying is the human's judgement, which is why promotion is a verb); a
   closed dossier's ledger is complete, and U11's close-time digest owns the closed story.
9. **Test close-out — no suite run in-session (owner's standing instruction, the phase-b/58/59
   precedent).** SPA tasks verify with `npx tsc -b` and `npm run build` exit 0 plus a real-browser
   walkthrough (the phase-b/54 standing rule); API/store tasks verify with scratch scripts against
   a temp DB and real TestClient calls (verification scripts, deleted after — the phase-b/30
   precedent). No new tests (K7). The pytest run is owed once at the end of each session and
   recorded as owed-then-run, never claimed without signal. Suite baseline for reference: **691
   passed** (CLAUDE.md §8).

## Review Notes

The regressions a naive reading of the success criteria would ship. **Read at implementation
time, not at review time.** The first five are the unit's non-negotiable boundaries — verify each
in the diff:

1. **Nothing auto-writes a section (ADR 0093).** No ledger write, read, or packet field may feed
   a mutation of `baseline_sections` or `dossiers.sections_json`. The send-back path writes the
   ledger entry *beside* the status-preserving meta write — the section stays `pending_review`,
   exactly as today. A diff that flips a section state as a "learning consequence" has crossed
   the boundary.
2. **No gate waits, blocks or times out on a learning (ADR 0039).** The sequence reads
   *resolution* only (ADR 0185 §9); the ledger is never an input to `_open_next_sequence_step`,
   `_maybe_open_closing_gate`, or any resolve-route guard. A card renders entries; it never
   disables a sign control because of one (ADR 0113 §1 — rendering never changes what is signed).
   A promotion route that 409s on a *pending attached decision* (rather than a closed dossier —
   VD8) would be a blocking edge in disguise.
3. **Recommendations stay their own record type (ADR 0062).** Promotion copies; it never mutates,
   moves, deletes or re-anchors the recommendation row, and the resolution path still cannot see
   the ledger (a promotion must never satisfy a gate — structurally, not by discipline). The
   ledger entry's author is the *promoter*; `text` is the recommendation body verbatim, attributed
   in data, never rewritten.
4. **Sequence order and owners are untouched (ADR 0185, 0151).** The ledger adds no step, no gate
   type, no owner, no turn; `request_sequence`'s output is unchanged for a request with or without
   entries. The promotion verb's persona check reuses `_require_assigned_or_substitute` on the
   *attached gate's* owning persona — it must not invent a second ownership rule.
5. **One authored source per fact (ADR 0024).** The ledger references `origin_id`; the packet array
   references ledger rows/approval ids; planning's file composes from `list_dossier_learnings`.
   No entry text embeds an approval id in prose; no read path copies a reason out of
   `section_sent_back` meta into the ledger (the meta stays the send-back route's own record —
   the route writes both at once, side by side, from the same strings).
6. **The legacy-request regressions.** Grandfathered (`sequenced: false`) requests: the card block
   must fall back to all-entries time order (VD3), not render empty or crash for lack of a
   sequence. A request closed before this ships has no entries: the block says so honestly, the
   planning flag is absent, the packet array is absent — never `null`-typed into the payload.
7. **The 3-second poll must not thrash the new blocks.** `api_get_dossier` is polled while open;
   the `learnings` key is recomputed per read (bounded to `list_dossier_learnings` — one query).
   Keep the SPA's rendering stable across polls: no collapse-state reset, no flash, no duplicate
   key warning on repeated entries (React keys from `id`, not from text).
8. **Empty ledger degrades to nothing, not to an empty block.** A dossier with zero entries
   renders no "What was learned so far" heading on the request page and no pre-filled block on
   cards (or an honest `_none yet_` line per the ADR 0187 §3 empty-state contract — pick the
   state the card's actor-link pattern already uses, and keep it consistent across the five
   cards). Never an empty bordered box.
9. **The learnings file is per-replay-composition, not per-read.** Compose once per enqueue, write
   to the temp dir, append the path; do not point the flag at a long-lived path that could change
   between enqueue and run. The file's encoding and Q/A-composition must not disturb the
   `--clarifying-answers` file composed by the same helper — two files, two flags, one call site.
10. **Both DB backends, one store function each** (guardrail A7, N5): `create_dossier_learning`
    and `list_dossier_learnings` land in `db.py`, `db_sqlite.py` **and** `db_postgres.py` in the
    same task; no import of `db_sqlite`/`db_postgres` outside `db.py`. The migration mirrors in
    both backends; verify the postgres DDL against the sqlite DDL column-for-column.

## Out of scope — stop and say so if a diff reaches these

- Any re-invocation of a drafter for a dossier's own section text (ADR 0176 stands — owner,
  2026-09-21; a diff that drafts a section from a learning is a direction change, not a detail).
- Auto-writing or mutating `dossiers.sections_json` or `baseline_sections` from a learning (ADR 0093).
- Any blocking, waiting, timeout or ordering effect on gates (ADR 0039; the sequence's order and
  owners — ADR 0185 §1/§6, 0151 §1).
- Mutating the `recommendations` row on promotion, or letting the ledger satisfy a gate (ADR 0062).
- A seventh packet type, or any change to the packet envelope/admission (ADR 0099 §3, 0103 §7).
- Duplicate planning answers into the ledger (D16's `--clarifying-answers` channel is the only
  carrier for them — ADR 0024's discipline).
- U13's objects: `decisions_required`/`decisions_verified` rows on the feature_spec packet are a
  different record; this spec neither writes nor reads them.
- The digest's `## The decision record` (ADR 0188 — the close-time record is built; this spec only
  adds the *while-open* surface).

## Start here

**Two grouped sessions; the grouping is the session unit** (CLAUDE.md §2). **One migration per
session, at most:** the spec's only migration is in tasks/01 (session A). **Each task's Evaluation
Criteria are verified in full, with real signals, before the next task starts** — not in one pass
at the end. A session that cannot verify the task it is on stops there and closes the loop.

| Task | Session | Stream | What it does | Touches | Depends on |
|---|---|---|---|---|---|
| [tasks/01](tasks/01-the-learning-ledger-and-its-write-paths.md) | A | `agent-context` | Migration `0063` (`dossier_learnings`, both backends), paired store helpers, the four deterministic write paths + the promotion route | `agent_monitoring/migrations/versions/0063_*.py`, `db.py`, `db_sqlite.py`, `db_postgres.py`, `api/_helpers.py`, `api/_app.py` | — |
| [tasks/02](tasks/02-what-was-learned-renders-while-open.md) | A (same grouped session) | `frontend-ux` | The additive `learnings` key on the dossier read; "What earlier steps learned" on live cards; "What was learned so far" while open; the promote affordance | `api/_app.py` (read-key only), `frontend/src/types.ts`, `frontend/src/pages/Dossier.tsx`, `frontend/src/components/RecommendationsBlock.tsx` | tasks/01's criteria verified in full |
| [tasks/03](tasks/03-the-ledger-rides-planning-and-the-build.md) | B | `agent-context` | `--dossier-learnings` on planning replays; the `feature_spec` payload's `dossier_learnings` array written at (re)draft; build consumes via existing admission | `api/_helpers.py`, `agent_core/cli/plan_build.py`, `agent_monitoring/packet_types.py` | Session A complete (tasks/01+02 criteria verified) |

**Test baseline:** record `uv sync --extra dev --extra monitoring && uv run pytest` before the first
edit. Last recorded: **691 passed** (spec rollup, 2026-09-21); if yours differs, say so before
starting rather than absorbing it. **Environment note:** `~/.local/bin/uv` may be a broken symlink —
use `/home/mikhil-shetty/snap/code/current/.local/share/pipx/venvs/uv/bin/uv` or fix it first.
