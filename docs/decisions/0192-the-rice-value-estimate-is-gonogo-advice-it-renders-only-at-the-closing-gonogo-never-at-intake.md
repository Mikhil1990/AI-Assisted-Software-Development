# 0192. The RICE value estimate is go/no-go advice — it renders only at the closing go/no-go, never at intake

**Status:** Accepted — decided 2026-09-22 (Mode A, unit **U14**). Spec
[phase-b/63](../constitution/specs/phase-b/63-the-rice-estimate-is-go-no-go-advice/spec-plan.md)
(its own Status line is the home for build state).
**Date:** 2026-09-22
**Stream:** `frontend-ux`
**Builds on:** [ADR 0102](0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
§4/§5 (RICE is advisory, never a threshold — **stands unamended**; see §1 below for why this move
stays inside its letter),
[ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) (surfaced,
never enforced — stands unamended),
[ADR 0176](0176-the-request-form-picks-no-repo-the-dossier-opens-product-scoped-and-pr-evidence-attaches-to-the-prs-own-connection.md)
(open-dossier drafts nothing per dossier — the §01 card reads stored product rows, never drafts),
[ADR 0187](0187-the-dossier-page-shows-the-work-object-every-section-card-renders-the-document-its-step-acts-on.md)
(the dossier page shows the work object — §3's empty-state contract binds every state below;
§4's provenance links unchanged),
[ADR 0136](0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md)
§1 (§11's text is product-scoped — it no longer derives from a PR),
[ADR 0185](0185-gates-open-in-sequence-one-live-step-per-request-the-order-is-llm-finalized-at-open-dossier-and-no-admin-override-exists.md)
(one live step; sequencing orders human gates, never blocks them),
[ADR 0100](0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)
§3 (`not_required` is the level-1 prune word),
[ADR 0162](0162-the-ui-explains-itself-content-first-one-primary-action-no-text-doing-the-layouts-job.md)
(honest states), [ADR 0006](0006-deterministic-scoring-split-from-llm-narrative.md) (deterministic
scoring split from LLM narrative — the rescore stays a pure function, no model in the write path).

## Context

Decided with the product owner in a dossier review (2026-09); every claim below is read from code,
not derived.

The advisory RICE block (unit D12, [ADR 0102](0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
§4/§5, `agent_monitoring/feature_score.py`) renders on the dossier's §01 card at all times —
including the moment of the Business Stakeholder's **first** decision, the intake `feature_scope`
gate ("Agree the scope", the §01 card's first live step). At that moment every derived input is at
its floor by construction:

- **Effort** reads the `feature_spec` packet's task breakdown (`feature_score.py::derive_effort`) —
  no packet exists at intake, so `1`.
- **Impact** is partly derived from the Change Impact run's `BlastRadiusScore`
  (`feature_score.py::derive_impact_from_blast_radius`) — which needs a PR diff, and Change Impact
  does not even run on a no-PR request (`agent_core/cli/dossier.py` returns from the no-PR branch
  before the CIA agent executes), so `1`.
- **Confidence** reads packet provenance (`feature_score.py::derive_confidence`) — no packets exist
  at intake, so the neutral `5`.
- **Reach** is human-only and has no source at all ([ADR 0102] §4; `compute_rice` returns `None`
  without it — Review Note 9).

A score minted there is noise, not advice. The PR-path open-dossier run writes exactly that
floor version (`dossier.py:192–207`, `created_by="system:change_impact"`); a no-PR request writes
**no row at all**, so its §01 card renders "No value estimate yet — the pass that opens the request
writes it" (`Dossier.tsx:863`) — which is false for that shape: the pass deliberately does not write
it.

Meanwhile the Business Stakeholder decides **twice** — scope at intake, and the closing go/no-go
rendered on the §01 card once every required section is resolved (the second `feature_scope`
approval, `_maybe_open_closing_gate`, `Dossier.tsx:789` "Approve (go/no-go)", spec phase-b/51 VD7).
By go/no-go time the spec packet exists (Effort is real), the packets are signed (Confidence is
real) and the PR's diff and blast radius have been read (Impact is real, on PR requests). The
estimate is fully formed — and actually informative — **there**.

The owner's four decisions, made in the review and bound on this unit (recorded here, not re-asked):

1. **NO RICE number at intake** — no floor-defaults score, no weak "first-pass" number.
2. **RICE renders as go/no-go advice** — complete by the closing go/no-go, shown where that
   decision is made.
3. **The §01 card's emptiness is fixed with content, not a number** — the no-PR §01 card surfaces
   the product-scoped baseline text inline (read-only; ADR 0176 stands).
4. **Out of scope:** cloning a repo in the opening pass for extra context (the stored baseline rows
   are enough — ADR 0176's product-scoped open stands); the 24-hour clone-cache idea (a separate
   unit, later — not designed here).

## Decision

### 1. The RICE block renders only at the closing go/no-go — never at intake

`ADR 0102` §4 is not amended, because its letter already permits this: the closing go/no-go **is**
a `feature_scope` approval ("It is a second `feature_scope` approval" — `_maybe_open_closing_gate`),
whose signer is the Business Stakeholder (or the PM fallback per ADR 0151 §1) and whose question is
the worth-it question. What changes is **which** `feature_scope` gate the estimate stands beside:
the closing one, not the intake one. The advisory-only rule, the no-threshold rule and the
value/risk separation all stand exactly as written.

Concretely, on the §01 card:

- **While §01 is `pending_review` (the intake scope gate is live, or the request is pre-ratification):**
  no RICE block — no number, no floor inputs, no live partial view of inputs "as they land". A
  partial-input panel re-creates the floor noise under another name; the card's job at intake is the
  scope decision, and the estimate arrives complete. In its place the card carries the honest
  framing (ADR 0187 §3's contract — actor + link): *the value estimate is completed when the closing
  go/no-go opens, where it is decided*, with the link to the bound session (the live view of the
  work that produces the inputs). A product whose §01 baseline row exists also sees that text inline
  (§3 below) — content, not a number.
- **At the closing go/no-go (the pending `feature_scope` gate that is not the intake one — §01 is
  `ratified` or `not_required`, never `pending_review`):** the full estimate block renders, inputs
  with their `derived`/`set by a person` split, the risk line separate (Review Note 8 discipline),
  and **the human Reach entry lives here** — it must, since the score renders nowhere else, and by
  this point entering Reach completes a fully-derived estimate instead of decorating a floor one.
- **After the decision (dossier closed):** the block keeps rendering as the record of what the
  number was when the decision was made — the reason [ADR 0102] §4 versions `feature_scores` per
  dossier in the first place.

The server routes are unchanged: `GET/POST /api/dossiers/{id}/feature-score*` stay advisory, and
nothing new blocks on a score ([ADR 0039]).

### 2. The estimate is complete at the go/no-go by write-time versioning, not read-time composition

`feature_scores` stays what [ADR 0102] §4 made it — versioned per dossier, every write an INSERT —
and the derivation hooks are named so the version the go/no-go reads is fully formed:

- the existing open-run rescore on the PR path (`dossier.py`, after Change Impact — Impact becomes
  real) stays;
- **one new hook: `_maybe_open_closing_gate` rescores when it opens the closing gate** — the
  derivation is fresh at the moment of the decision, which also guarantees a row exists for a
  no-PR request (whose only prior source was the never-fired open-run rescore), so the Reach entry
  can never hit the `edit_feature_score` "no score row yet" `LookupError`;
- the human paths stay: the Reach entry and input edits (each a new version, `*_source='human'`),
  and the manual Re-estimate button.

Rejected: rescoring at every intermediate "input became real" event (each packet signature, the
mark-ready) — the intermediate versions have no reader once the intake render is gone, and the
closing-gate hook derives everything fresh anyway; and read-time composition — it would delete the
"what the number was when the decision was made" record [ADR 0102] §4 exists to keep, and put a
derivation into the 3-second-polled dossier read. (Implementation shape — events, hook site and the
green-field Impact caveat — is specified in the spec's Verified Decisions.)

### 3. The pre-go/no-go §01 card shows the product-scoped §01 baseline text — read-only

The owner's bound decision 3. The card renders the product-scoped `baseline_sections` row "01"
(the same read, shape and delta-against-last-signature the §12/§11 cards use since
[ADR 0187] §1/§2) — the product's own words about itself, in front of the person agreeing the scope.
Read-only, composed into the existing `section_artifacts` map; nothing is drafted per dossier
([ADR 0176] stands — open-dossier drafts nothing).

This **narrowly supersedes [ADR 0187]'s rejected alternative** ("Rendering the §01 baseline text on
the §01 card — rejected for now"): the "for now" condition has arrived. With no number at intake,
the §01 card would otherwise be near-empty at the Business Stakeholder's first decision, and the
owner chose content over a number. ADR 0187's reason for rejecting ("turning the card into a second
copy of the product page doubles the surface a redraft can make lie") is bounded by ADR 0187 §4's
own mitigation, which stays: the card links the Product page anchor, so the reader can see the
section in its home.

### 4. §11 stops waiting for a PR; §10 keeps waiting, honestly

Verified against the code before deciding: the section status vocabulary is
`unstarted | pending_review | waiting_for_pr | waiting_for_build | ratified | not_required`;
`waiting_for_pr` is written only by the open-dossier run's no-PR branch (`dossier.py:181–182`).

- **§11's `waiting_for_pr` is a gap-G4b leftover and it wedges the sequence.** Since
  [ADR 0136] §1, §11's text is derived product-scoped from the mirrored incidents corpus — nothing
  about it depends on a PR. But the no-PR open still parks it at `waiting_for_pr`, the §11 sign-off
  route refuses anything but `pending_review` (`api_ratify_dossier_section`'s 409 guard), and the
  SPA's direct-ratify control requires the same (`canActDirectly`, `Dossier.tsx:521`) — so on a
  request opened without a PR, the Tech Lead's sequence step goes live with **no verb anywhere**,
  §11 can never be ratified, and the closing go/no-go can never open (`_maybe_open_closing_gate`
  requires all five sections in `ratified`/`not_required`). The state is not merely
  dishonest — it is a dead end. **Fix:** the no-PR open sets §11 to `pending_review` at open,
  exactly like §12 (its sibling direct-ratify section, which has always been `pending_review` from
  open on both paths). The sequence still governs *when* it is decidable ([ADR 0185] — a live step
  only at its turn); the artifact in front of the Tech Lead is the product-scoped §11 text the §11
  card already renders.
- **§10 keeps `waiting_for_pr` on the no-PR path.** Unlike §11, §10's evidence genuinely cannot
  exist before a build run against a PR, its `test_coverage` gate is decidable at its turn regardless
  (the gate opens by sequence; the card shows the honest no-PR empty state [ADR 0187] §3 already
  ships), and its status flips to `ratified` when the gate resolves. "Waiting for a PR" is true.
- **`not_required` is rejected for both.** It is the level-1 prune word ([ADR 0100] §3 — a persona
  not in the ratified set has no section to sign) and it feeds `_SECTION_RESOLVED_FOR_CLOSE`;
  using it to mean "no PR yet" would silently drop two real human decisions from every green-field
  request and overload the one meaning the close condition reads.

## Rejected alternatives

- **A floor-defaults or "first-pass" score at intake.** Rejected by the owner (bound decision 1) —
  a number every input of which is at its floor is noise wearing the form of advice.
- **A live partial view of the inputs as they land (no score).** Rejected: the inputs are at their
  floors exactly when the intake card would show them; the honest framing plus the baseline text is
  the content that is actually true at that moment ([ADR 0162]).
- **Read-time composition of the estimate.** Rejected — §2 above.
- **Rescoring at every packet signature / mark-ready.** Rejected — §2 above.
- **A clone in the opening pass to give Intake real Impact data.** Rejected by the owner (bound
  decision 4) — [ADR 0176]'s product-scoped open stands; stored baseline rows are enough. The
  clone-cache idea is a separate unit, later.
- **Marking §11/§10 `not_required` until a PR exists.** Rejected — §4 above.
- **Blocking the closing go/no-go on a missing or low estimate.** Never considered seriously —
  [ADR 0102] §4's no-threshold rule and [ADR 0039] forbid it; restated so no task invents it.

## Consequences

- The §01 card's render condition changes (spec Verified Decisions name it exactly); the intake
  `feature_scope` gate's card no longer shows any estimate. A stakeholder who wants the number
  before the go/no-go cannot get a false one — that is the point.
- `_maybe_open_closing_gate` gains one deterministic DB write (a `feature_scores` INSERT) in the
  resolve path — no LLM, no new table, no migration ([ADR 0006] discipline holds).
- `dossier_section_artifacts` composes one more existing read (the product §01 baseline row);
  `GET /api/dossiers/{id}` grows additively as it did for phase-b/58.
- The no-PR open-dossier run flips §11 to `pending_review` and updates its own run-report wording.
- Green-field requests become closable end-to-end (the §11 wedge above was structural); existing
  PR-path requests are unchanged on every path except the §01 card's render condition.
- The U10 built page (spec phase-b/58) is **added to, not reworked**: every other card, the delta
  lead, the owed-evidence header, the provenance links and the one-strip rule render exactly as
  shipped.
