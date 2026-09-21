# Spec Plan: The decision ledger — what must be settled before build, recorded on the spec the signer signs

**Status:** `built` · 2026-09-22 · unit U13 · decisions closed 2026-09-22 (ADR 0190); tasks/01–02 built and verified in one grouped session, no migration
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** U13 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) · **Stream:** `agent-context` → `frontend-ux`
**Depends on:** U12 (phase-b/60, built) — not for its code: for the boundary
[ADR 0189](../../../../../decisions/0189-the-dossier-learns-one-append-only-dossier-learnings-ledger-feeds-the-later-cards-planning-reruns-and-the-build.md)
pre-drew. This spec writes no `dossier_learnings` row and grows no `dossier_learnings` key.
**Governing ADR:** [0190](../../../../../decisions/0190-the-decision-ledger-rides-the-feature-spec-packet-rows-close-through-the-existing-answer-channels-and-the-mark-ready-signature-ratifies-them.md)
(read in full before any task). Also binding:
[0099](../../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
§3 ·
[0100](../../../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)
§3 ·
[0102](../../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
§2 ·
[0152](../../../../../decisions/0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md)
§4 ·
[0151](../../../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md)
§1 ·
[0039](../../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) ·
[0108](../../../../../decisions/0108-the-planning-question-is-a-routed-gate-whose-answer-reruns-planning.md) ·
[0113](../../../../../decisions/0113-approval-cards-show-what-they-ask-you-to-sign-content-first-one-primary-action.md)
§1 ·
[0024](../../../../../decisions/0024-ticketing-webhook-intake-is-the-job-queues-first-automatic-submitter.md)'s
one-authored-source discipline

## Problem

The product ships the pipeline without the methodology. A `feature_spec` packet carries what the
feature *is* (summary, spec_markdown, acceptance criteria, alternatives) but nothing that says
**what must be settled before this is buildable** — the `Decisions Required` rows every Mode A
session in this repo opens with — nor **what was settled, by whom, and where the answer is
recorded**. The Tech Lead's mark-ready
([ADR 0152](../../../../../decisions/0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md)
§4) signs a plan that cannot say "I am not ready until X is answered," and the build admits a spec
whose open questions ride along silently.

## Existing System Fit

Everything the write and read paths need already exists:

- **The payload is the sanctioned extension point** — `feature_spec`'s `optional_fields` gained
  `dossier_learnings` nine days ago by exactly this move
  ([ADR 0189](../../../../../decisions/0189-the-dossier-learns-one-append-only-dossier-learnings-ledger-feeds-the-later-cards-planning-reruns-and-the-build.md)
  §3c); no migration, no admission change, no seventh type.
- **The write site is one place**: planning composes the payload at
  `agent_core/cli/plan_build.py:504–514` (the local `cmd_plan` path) and its hosted counterpart —
  optional keys added only when the agent produced rows (the A7 pattern: omitted, never `""`/`[]`).
- **The answer channels already record a human answer and re-run planning**: a `planning_question`
  gate resolved with `answers` (`agent_monitoring/api/_helpers.py:4724`) triggers
  `_maybe_resume_planning` (`_helpers.py:4849`); U12's `dossier_learnings` rows carry a structured
  `origin_id`.
- **The ratifying gate already signs the packet**: `_approve_feature_spec_build_approval`
  (`_helpers.py:1085`) signs the `feature_spec` packet on the Tech Lead's mark-ready click and
  queues nothing.
- **The signer already reads the packet payload before signing**: `PacketContents.tsx`'s per-type
  field map renders each declared key
  ([ADR 0113](../../../../../decisions/0113-approval-cards-show-what-they-ask-you-to-sign-content-first-one-primary-action.md)
  §2) — a new key on the map is a new block in front of the Sign control, with no new read path.

## Functional Behavior

When planning drafts a `feature_spec` packet it may emit **`decisions_required`** rows —
`{question, owner_persona, why_blocks}`: what must be settled before the spec is buildable, the
persona whose answer closes it, why it blocks readiness. When planning re-drafts (a
`planning_question` answer's replay, a recycle's regeneration, a re-cut), rows that the recorded
answers settle move into **`decisions_verified`** — `{question, answer, closed_by_persona,
origin_id}` — the answer carried verbatim and attributed by structured reference
([ADR 0024](../../../../../decisions/0024-ticketing-webhook-intake-is-the-job-queues-first-automatic-submitter.md)
discipline). The Tech Lead's mark-ready renders both blocks in front of the Sign control; the click
is never disabled or gated by an open row
([ADR 0039](../../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md),
[ADR 0190](../../../../../decisions/0190-the-decision-ledger-rides-the-feature-spec-packet-rows-close-through-the-existing-answer-channels-and-the-mark-ready-signature-ratifies-them.md)
§3) — the signature ratifies the closed set exactly as it signs the plan. The build admits a
signed packet carrying the keys exactly as one without them; the closed set rides the build inside
the payload it already reads.

## API Contract

**None new.** No route, no gate type, no verb, no admission change, no dossier read key
(guardrail K3 untriggered;
[ADR 0190](../../../../../decisions/0190-the-decision-ledger-rides-the-feature-spec-packet-rows-close-through-the-existing-answer-channels-and-the-mark-ready-signature-ratifies-them.md)
§2). The only contract change is the two optional payload keys on the `feature_spec` type,
declared in `packet_types.py` and published in the packet-shape docs the same way
`dossier_learnings` was.

## Data Changes

**None.** The payload is JSON; both keys are optional and omitted when empty. No migration, either
backend.

## Decisions Required Before Implementation

All closed 2026-09-22 — decisions 1–5 from the bound ADRs, repo evidence and the unit's Done-when
default; the two owner-shaped calls in decision 2 (lifecycle verb, block-vs-surface) confirmed by
the product owner the same day and recorded in
[ADR 0190](../../../../../decisions/0190-the-decision-ledger-rides-the-feature-spec-packet-rows-close-through-the-existing-answer-channels-and-the-mark-ready-signature-ratifies-them.md).
Struck through — **never re-opened, never taken as a fork**:

| # | Decision | State |
|---|---|---|
| 1 | ~~Scope/shape: packet keys vs dossier-level object vs separate packet type~~ | closed — ADR 0190 §1 (two optional keys on the `feature_spec` payload; the U12 boundary pre-drew this) |
| 2 | ~~Lifecycle: who closes a row, at which step, with which verb; block vs surface at mark-ready~~ | closed — ADR 0190 §2–§3 (**owner, 2026-09-22**): rows close via the existing answer channels (routed question / recorded learning), planning's superseding re-draft moves them, the mark-ready signature ratifies; open rows **surfaced, never blocked** (ADR 0039 stands unamended) |
| 3 | ~~Per-task decomposition (the `tasks/` concept with per-task criteria)~~ | closed — **deferred** (ADR 0190 §5); revisit when a signed org's build needs per-task criteria in-product |
| 4 | ~~Review notes as a free-text packet key~~ | closed — **deferred** (ADR 0190 §5); revisit when an org loses work to a naive-reading regression |
| 5 | ~~Build incorporation mechanism~~ | closed — ADR 0190 §4 (**named, not built**): the packet is the input; a signed packet carrying the keys admits unchanged |

**No open rows.**

## Verified Decisions

Implementation-shape answers, closed from repo evidence — restated so no task re-derives them:

1. **The keys are payload-only.** `feature_spec`'s `required_fields` are untouched; the two new
   names append after `dossier_learnings` in `optional_fields`
   (`agent_monitoring/packet_types.py`). `verify_packet_wiring()` still resolves all six types —
   no producer/consumer call site changes.
2. **Rows are omitted, never empty** (the A7 pattern, `plan_build.py:509–514` precedent): a plan
   with no open questions emits no `decisions_required` key at all — not `[]`, not `null`. Same
   for `decisions_verified`.
3. **Planning moves rows; planning never authors answers.** `decisions_verified.answer` is the
   human's recorded answer verbatim (from the resolved `planning_question`'s answers payload or
   the cited learning's text), attributed by `closed_by_persona` and a structured `origin_id` —
   never a planning paraphrase, never an id inside the answer prose
   ([ADR 0024](../../../../../decisions/0024-ticketing-webhook-intake-is-the-job-queues-first-automatic-submitter.md)).
4. **A superseding re-draft is the only way a row changes state.** The draft packet in flight is
   never edited in place — the re-draft's payload carries the updated ledger and `supersedes`
   points at the old packet
   ([ADR 0102](../../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
   §2), whose record stays readable.
5. **Rendering is additive and skip-on-absent.** `PacketContents.tsx`'s `FIELD_MAP` gains two
   `feature_spec` entries after the existing ones; a packet without the keys renders exactly as
   today (the existing `undefined → skip` behaviour, no empty bordered box — the
   [ADR 0187](../../../../../decisions/0187-the-dossier-page-shows-the-work-object-every-section-card-renders-the-document-its-step-acts-on.md)
   §3 empty-state contract).
6. **The mark-ready control is never disabled, refused or confirmation-gated by a row.** The open
   rows are content in front of the Sign control
   ([ADR 0113](../../../../../decisions/0113-approval-cards-show-what-they-ask-you-to-sign-content-first-one-primary-action.md)
   §1); nothing in the resolve path
   (`_approve_feature_spec_build_approval`) reads them
   ([ADR 0039](../../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
   discipline, verified in the diff).
7. **No admission change, no build change.** A signed packet with both keys admits through
   `_admit_ratified_set`/`cmd_build` exactly as one without them — the closed set rides the build
   as payload, full stop
   ([ADR 0190](../../../../../decisions/0190-the-decision-ledger-rides-the-feature-spec-packet-rows-close-through-the-existing-answer-channels-and-the-mark-ready-signature-ratifies-them.md)
   §4).
8. **Test close-out — no suite run in-session (owner's standing instruction, the phase-b/58/59/60
   precedent).** The backend task verifies with scratch scripts against real composition/admission
   calls (verification scripts, deleted after); the SPA task verifies with `npx tsc -b` and
   `npm run build` exit 0 plus a real-browser walkthrough of the signer path (the phase-b/54
   standing rule). No new tests (K7). The pytest run is owed once at session end and recorded as
   owed-then-run, never claimed without signal. Suite baseline for reference: **691 passed**
   (CLAUDE.md §8).

## Review Notes

The regressions a naive reading of the success criteria would ship. **Read at implementation
time, not at review time.** The first four are the unit's non-negotiable boundaries — verify each
in the diff:

1. **This is not a second U12.** Nothing writes a `dossier_learnings` row; the
   `dossier_learnings` packet array gains no decision-row keys; no `dossier_learnings`-shaped
   table, column or read key appears
   ([ADR 0189](../../../../../decisions/0189-the-dossier-learns-one-append-only-dossier-learnings-ledger-feeds-the-later-cards-planning-reruns-and-the-build.md)'s
   boundary, both directions). A diff that adds a `decisions` block to the request page's
   while-open learnings area, or reads rows anywhere outside the packet payload, has crossed it.
2. **No new mandatory stop.** No gate type, no approval row, no resolve-path guard reads
   `decisions_required` — the rows are rendered and signed over, nothing else. A resolve path that
   422s/409s on open rows is a blocking edge in disguise
   ([ADR 0039](../../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md);
   VD6).
3. **Planning never invents a closure.** A re-draft may only move a row to `decisions_verified`
   when a recorded answer exists to cite (`origin_id`); a re-draft that "resolves" a row because
   the model decided the question was probably settled is the failure
   [ADR 0100](../../../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)
   §3 exists to stop. Uncited rows stay open across every re-draft.
4. **One authored source per fact.** The answer text is quoted from the record it cites, and
   `origin_id` is the reference; the `planning_question` approval row and the learning entry are
   never rewritten, marked, or consumed by this feature
   ([ADR 0024](../../../../../decisions/0024-ticketing-webhook-intake-is-the-job-queues-first-automatic-submitter.md);
   [ADR 0062](../../../../../decisions/0062-recommendations-are-their-own-record-type-never-an-approval-row.md)'s
   copy-never-mutate discipline, applied to answers).
5. **The legacy-packet regressions.** Every `feature_spec` packet written before this ships lacks
   both keys: `PacketContents` must render nothing new (no `undefined` leak, no empty block), and
   no code path may assume the keys exist — including the raw-payload disclosure, which already
   prints whatever is there.
6. **Empty and all-closed are different honest states.** A packet with no `decisions_required`
   key (nothing was open) and one whose rows all moved to `decisions_verified` (everything was
   settled) must both render truthfully — the second shows the verified rows, it does not hide
   them because "there is nothing to decide now."
7. **`owner_persona` is a display fact, not a routing input.** v1 does not wire the row's persona
   into gate routing, assignment or notification — the answer still arrives through the
   `planning_question` routing that exists
   ([ADR 0108](../../../../../decisions/0108-the-planning-question-is-a-routed-gate-whose-answer-reruns-planning.md)).
   Wiring the persona into routing would be a second routing table to keep correct.

## Out of scope — stop and say so if a diff reaches these

- Per-task decomposition (the `tasks/` concept) — deferred, ADR 0190 §5.
- A review-notes packet key — deferred, ADR 0190 §5.
- A signer-side close affordance at mark-ready — deferred, ADR 0190 §5; the signer's recourse is
  send-back (reject with a reason).
- Blocking, refusing or confirmation-gating mark-ready on open rows (ADR 0039; VD6).
- A seventh packet type, or any change to the packet envelope/admission (ADR 0099 §3).
- Writing or reading `dossier_learnings` rows, or growing that packet key (U12's boundary).
- Any route, gate type, verb, or dossier-read key (this spec's API contract is "none new").
- What the build does with the verified set beyond carrying it (ADR 0190 §4 — deliberately
  unspecified; a follow-up unit if a signed org asks).

## Start here

**One grouped session; the grouping is the session unit** (CLAUDE.md §2). **No migration.** Each
task's Evaluation Criteria are verified in full, with real signals, before the next task starts —
not in one pass at the end. A session that cannot verify the task it is on stops there and closes
the loop.

| Task | Session | Stream | What it does | Touches | Depends on |
|---|---|---|---|---|---|
| [tasks/01](tasks/01-the-ledger-keys-and-the-planning-write-path.md) | A | `agent-context` | The two optional keys in `packet_types.py`; planning emits `decisions_required` at draft and moves cited rows to `decisions_verified` at re-draft | `agent_monitoring/packet_types.py`, `agent_core/cli/plan_build.py` (+ the hosted planning payload composition it shares) | — |
| [tasks/02](tasks/02-the-signer-sees-the-ledger.md) | A (same grouped session) | `frontend-ux` | `PacketContents` renders both blocks on the `feature_spec` packet; open rows sit in front of the mark-ready Sign control, never gating it | `agent_monitoring/frontend/src/components/PacketContents.tsx`, `agent_monitoring/frontend/src/copy.ts` | tasks/01's criteria verified in full |

**Test baseline:** record `uv sync --extra dev --extra monitoring && uv run pytest` before the
first edit. Last recorded: **691 passed** (spec rollup, 2026-09-21); if yours differs, say so
before starting rather than absorbing it. **Environment note:** `~/.local/bin/uv` may be a broken
symlink — use `/home/mikhil-shetty/snap/code/current/.local/share/pipx/venvs/uv/bin/uv` or fix it
first.
