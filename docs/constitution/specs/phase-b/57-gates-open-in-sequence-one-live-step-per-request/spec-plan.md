# Spec Plan: Gates open in sequence — one live step per request, the order LLM-finalized at open-dossier, no admin override

**Status:** `built` · 2026-09-21 · unit G14 · Session A (tasks 01–02, server) and Session B (task 03, SPA) done; pytest 689 passed, 12 skipped (unchanged, no new tests — K7); request page shows the whole sequence, sign controls only on the live step, browser-verified as member / step holder / admin / deadlocked admin-requester / legacy request · stream `frontend-ux` · no migration
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Depends on:** specs [phase-b/54](../54-submission-opens-the-level-1-gate/spec-plan.md) (level-1 opens at intake),
[phase-b/55](../55-a-request-carries-a-short-heading-and-sessions-becomes-the-live-view/spec-plan.md) (the heading),
[phase-b/56](../56-the-inbox-opens-the-request-and-product-gains-features/spec-plan.md) (decisions on the request page) — all built.
**Governing ADR:** [0185](../../../../../decisions/0185-gates-open-in-sequence-one-live-step-per-request-the-order-is-llm-finalized-at-open-dossier-and-no-admin-override-exists.md)
(read in full before any task). Also binding:
[0182](../../../../../decisions/0182-submitting-a-work-request-opens-the-level-1-gate-at-the-intake-route-not-the-job.md) ·
[0184](../../../../../decisions/0184-a-request-can-be-found-followed-and-decided-sessions-live-inbox-decides-on-the-page-features-archive.md) ·
[0151](../../../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) ·
[0045](../../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) §5 ·
[0100](../../../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) §3 ·
[0094](../../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §7 ·
[0113](../../../../../decisions/0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md) §1 ·
[0038](../../../../../decisions/0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md)/[0053](../../../../../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md) ·
[0177](../../../../../decisions/0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md) ·
[0179](../../../../../decisions/0179-the-closing-gate-waits-for-every-live-hand-offs-merge-gate-decision.md) ·
[0039](../../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) (§9 of the ADR draws the boundary line).

## Context

Today `_open_ratified_persona_gates` (`agent_monitoring/api/_helpers.py:4022`) opens one gate per
ratified persona **simultaneously** at level-1 approval, and nothing on any resolve path checks
that predecessors resolved — ADR 0151's checks are about *who*, never *when*. An org admin, whose
Inbox shows every stakeholder's approvals, can approve a build or test result before the plan and
sign-offs that should precede it. The product owner directed (2026-09-21): enforce the order
server-side; show an approval to no one — not even its own persona — until it is that step's turn
("the Inbox is sacred"); the request page shows the whole sequence with not-yet-live steps
read-only.

## Decisions Required

All closed 2026-09-21 with the product owner (progressively, over four rounds); recorded in
[ADR 0185](../../../../../decisions/0185-gates-open-in-sequence-one-live-step-per-request-the-order-is-llm-finalized-at-open-dossier-and-no-admin-override-exists.md).
Struck through — **never re-opened, never taken as a fork**:

- ~~**Q1 — Sequence strictness.**~~ **Closed:** strictly one live step at a time; the order is
  dynamic — the `open-dossier` job selects personas, then an LLM pass finalizes the sign-off order
  for the request, stored on the request. LLM authority covers sign-offs only; plan → UI review →
  merge → go/no-go stay fixed after (causal, not procedural). Fail-open to the default order
  (scope → domain → tech lead → tests) with a recorded failure note (ADR 0183's posture).
  Level-1 ratification **prunes, never re-orders** (ADR 0185 §2).
- ~~**Q2 — In-flight requests.**~~ **Closed:** grandfathered; the sequence governs requests
  submitted after ship; discriminator = presence of a stored order; no migration (ADR 0185 §7).
- ~~**Q3 — What "its turn" means.**~~ **Closed:** `not_required` / not-ratified conditional →
  skipped, never a turn; unassigned slot → the step is live, the admin sees it as first substitute;
  auto-delegated → the sequence waits for the agent's decision in its turn (ADR 0185 §4).
- ~~**Q4 — Send-back / re-cut / planning questions.**~~ **Closed:** park at the sent-back step,
  earlier approvals stay valid, planning-question rounds keep the step live; a re-cut freezes
  completed steps, skips dropped personas, re-runs the LLM order pass for not-yet-started steps
  only (ADR 0185 §5).
- ~~**Q5 — Admin override.**~~ **Closed:** strictly none for anyone; stuck requests unstuck by
  persona-slot reassignment (ADR 0151 §1), not a skip (ADR 0185 §6).
- ~~**Q6 — Upcoming steps on the request page.**~~ **Closed:** label, persona, "waiting for
  \<earlier step\>", read-only, no controls; one shared server sequence behind page, Sessions and
  Inbox (ADR 0185 §8).
- ~~**Q7 — Notifications & counts.**~~ **Closed:** notifications, badge counts, Home "Needs you"
  and Activity fire and count only the live step — a stated acceptance criterion (ADR 0185 §8).
- ~~**Approach A vs B.**~~ **Closed:** Approach A — gates open just-in-time; a not-yet-live gate
  has no approvals row, so no reader can forget a filter. Approach B (open all + filter) and
  display-only ordering are rejected in ADR 0185 §3.

## Verified Decisions

Implementation-shape answers, closed from repo evidence — restated so no task re-derives them:

1. **No migration.** The finalized per-request order is stored in the dossier's meta claims
   (`DOSSIER_META_CLAIMS_KEY`, the same home as the heading error, `_helpers.py:1525–1530`). The
   discriminator for grandfathering is the stored order's absence. **Postgres parity is a read/
   write-shape concern only** — `db_postgres.py` mirrors `db_sqlite.py`; any claim read/write added
   in one is added in the other, verified or named not verified per the phase-b/54 precedent.
2. **Section `03` is never a turn.** The PM's level-1 approval ratifies §03; the `feature_spec`
   gate is never opened again (`_helpers.py:1355–1360`). The sequence's persona steps are
   `feature_scope` (§01), `ux_intent` (conditional), §12 domain (direct-ratify), §11 tech lead
   (direct-ratify), `security_review` (conditional), `test_coverage` (§10).
3. **Direct-ratify sections 11/12 resolve by section state, not approvals row.** The one sequence
   helper treats `sections[k] == "ratified"` as resolution for `_DIRECT_RATIFY = {"11","12"}`
   (`_helpers.py:1400–1405`) — a "turn" does not require an approvals row.
4. **The resolve routes' authority checks are unchanged.** Sequencing adds the *when*
   (the gate must be live); ADR 0151's *who* checks (`canAct`/`canResolve`) stay exactly as built.
5. **The closing go/no-go's condition is re-derived, not relaxed.** `_maybe_open_closing_gate`
   (`_helpers.py:3569`) currently assumes persona gates were all pre-opened; it reads the sequence
   helper instead: close opens when the sequence reaches it — all sign-off steps resolved, the
   build chain done, every live hand-off's merge-gate decided (ADR 0179 unchanged).
6. **Notifications fire at open time.** `notify_approval_created` moves with the opening — the
   moment of opening *is* the moment of notifying (ADR 0185 §3).
7. **Test close-out.** Per the product owner's standing instruction (2026-09-21): every Mode B
   session for this spec runs the existing suite before and after its work, and **Session B's last
   step is a full-suite run that gates the Status flip** (`.venv/bin/python -m pytest`; `uv` is
   broken in this environment — use `.venv/bin/python`). Baseline at spec close: **691 passed**.
   No new tests unless asked (K7).
8. **Order sign-offs only (product owner, 2026-09-21, Session A).** The sequence governs the persona
   sign-offs; the build chain (`feature_spec_build` → `ui_review` → `feature_build_pr`) keeps opening from
   its own triggers. §11/§10 have no material until a PR/build exists, so holding the chain behind
   sign-offs would deadlock. Close still waits for sign-offs + chain + merge ledger.
9. **Fail-open stores the default order plus `sequence_error`** (not "nothing"): ADR 0185 §2 says fall
   back to the default order, and "order present" is the sequenced discriminator. A pre-ship dossier has
   neither key ⇒ legacy.
10. **Re-cut keeps completed steps and the stored order; it does not re-run the LLM in the request
    path** (ADR 0015). Re-running the pass for unstarted steps needs a background job — carried forward.

## Review Notes

The regressions a naive reading of the success criteria would let through:

1. **A not-yet-live step leaking into any surface.** A check that looks only at the request page
   misses the Inbox card, the Inbox badge count, Home's "Needs you", and Activity's waiting rows.
   For a sequenced request, a non-live step must be absent from **all four** — because its row does
   not exist. A row found by any reader for a non-live step of a sequenced request is a failure.
2. **A request that can no longer close.** If the new close condition is written against the old
   assumption (all persona gates pre-opened), a sequenced request reaches the end of its stored
   order and the go/no-go never opens. The close condition must be derived from the sequence
   helper's "sequence exhausted, build chain done, merge-ledger clear" state — verify a sequenced
   request actually opens the go/no-go and closes.
3. **Direct-ratify sections 11/12 stalling the sequence.** They have no approvals row; a sequence
   engine that waits for an approval on them waits forever. Resolution is the section flip
   (`sections[k] == "ratified"`). Verify the sequence advances through both.
4. **`not_required` skipping done twice, or not at all.** A persona marked `not_required` at
   level-1 must advance the sequence exactly once — not block it, and not consume a "turn" that
   marks the *next* step live twice (double-opening). Same for a conditional gate absent from the
   ratified set.
5. **Auto-delegation resolving out of turn.** An auto-delegated agent that polls and decides a
   gate before its turn breaks the whole guarantee. The gate must not exist as a row until its
   turn; the auto-decision path resolves only live rows (it already goes through the same resolve
   route — verify no side door).
6. **Send-back leaving the sequence parked forever, or rewinding it.** A send-back at step N must
   re-live exactly N — not N-1, not the whole sequence — and a later approval must resume from
   N+1. A planning-question round must keep N live without advancing.
7. **A re-cut re-ordering completed steps.** The re-run LLM order pass (Q4b) touches
   **not-yet-started steps only**. A pass that rewrites the positions of already-resolved steps
   invalidates signatures people gave in good faith. Completed = frozen.
8. **The paired logic drifting into a third copy.** `request_summary` (`_helpers.py:1408`), the
   sequence helper, and `featureStages`/`yourTurn` (`Dossier.tsx:1394,1421`) must be one source
   plus its readers. A new order constant anywhere else is the bug this spec exists to prevent.
9. **The admin-requester deadlock message lost.** Sequencing must not hide ADR 0182 §4's deadlock
   message — the admin who is also the requester still sees it on the page, and the level-1 step is
   still live for them (barred from acting, message shown).
10. **Grandfathered requests regressing.** Every surface must render both shapes: a request with a
    stored order (sequenced) and one without (legacy, all gates open). A renderer that assumes the
    sequence exists breaks every pre-ship request; a resolve path that sequence-checks a legacy
    request breaks in-flight work. The discriminator is the stored order's absence, and legacy
    behavior is today's behavior exactly.
11. **Postgres parity.** `db_postgres.py` mirrors `db_sqlite.py`; the meta-claims read/write and
    any sequence-shaped query added to one must land in the other. Verified or named not verified
    (no live Postgres here), per the phase-b/54/56 precedent.
12. **The just-built G13 card and page-mode keep working for the live step.** phase-b/56 made every
    request-bound gate decide on the request page; the live step's card/page-mode must be unchanged
    — sequencing removes *future* controls, never the live one's artifact and buttons (ADR 0113 §1).
13. **The order pass failing silently.** An LLM failure must fall back to the default order AND
    record the failure note (ADR 0183 §3's shape) — a request whose sequence silently looks
    "default" is indistinguishable from one the LLM ordered; the note is what keeps it honest.
    Test with and without LLM credentials (the phase-b/54 lesson).

## Start here

Three task files, two grouped sessions. **One migration: none.** Each task's Evaluation Criteria
are verified in full before the next task starts; Session B's final step is the full-suite close-out
that flips the Status line.

| Session | Task | What it does |
|---|---|---|
| A | [tasks/01](tasks/01-the-sequence-of-record-one-helper-owns-which-step-is-live.md) | The sequence of record: one server helper ("which step is live + what's ahead"), the LLM order pass in the open-dossier job (fail-open, stored in meta claims), prune-at-ratify, grandfather discriminator |
| A | [tasks/02](tasks/02-just-in-time-gate-opening-and-the-bend-rules.md) | Just-in-time opening: level-1 opens the first live gate only; each resolve opens the next; direct-ratify turns; close condition re-derived; send-back park, re-cut freeze/re-order; notifications at open |
| B | [tasks/03](tasks/03-surfaces-show-the-whole-sequence-count-only-the-live-step.md) | SPA surfaces: request page upcoming steps read-only; `request_summary`/`featureStages`/`yourTurn` paired to the helper; Inbox/badge/Home/Activity count only the live step; full-suite close-out, Status flip, docs/map reconciliation |

**Reconcile set (each task names its slice):** `docs/constitution/product/map/01` (agents/flows),
`map/03` (feature→file rows for `_helpers.py`, `Dossier.tsx`, the open-dossier job; R15, G13 rows),
`map/05` (approval data contract: the live/not-yet-open distinction), `map/README` index if a row
is added;
`docs/architecture/workflows/02-persona-work-cycle.md` (the work cycle now says steps open in
sequence);
`docs/product/approval-model.md` and `docs/product/hitl-decision-model.md` (gate lifecycle gains
"opens when its turn comes");
`docs/help/*` pages that describe the approvals flow (grep for "approve" in `docs/help/`).
The `docs_sync` hook names the same set per edit — that list is the reconcile set.

## Constitutional Alignment

No code in this session (N17 — Mode A). The spec keeps the seams: storage through `db.py` (both
backends, no migration), the LLM call in the runtime job behind `LLMClient`/`load_config` (ADR
0015), fail-open surfacing (ADR 0039 — and §9 of ADR 0185 draws the boundary line between
sequencing and staleness enforcement), the server owns authority and ordering while the SPA renders
it (ADR 0151/0184), one shell for every member (ADR 0018/0037), honest states and one primary
action (ADR 0162). The change is a surface/contract change — the `map/` rows are listed for update
in the tasks, per the Ask-First rule ("who approves what / when"), which this spec satisfied by
asking (ADR 0185 records the product owner's answers).
