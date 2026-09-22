# tasks/02 — SPA: the go/no-go card carries the estimate; the intake card carries the product's own words

**Spec:** [phase-b/63 — the RICE estimate is go/no-go advice](../spec-plan.md) · **Session:** A
(same grouped session, starts only when tasks/01's criteria are all verified) · **Stream:**
`frontend-ux`
**Decides nothing** — ADR 0192 §1–§4 and the spec's Verified Decisions VD1–VD9 closed every
question below; this file renders them.

## ⚠️ Before you start

1. Read [ADR 0192](../../../../../decisions/0192-the-rice-value-estimate-is-gonogo-advice-it-renders-only-at-the-closing-gonogo-never-at-intake.md)
   §1–§4 in full, then the spec's §*Review Notes* — all nine name regressions a naive reading
   ships. Note especially Review Notes 1 (legacy requests), 2 (§01 `not_required` still gets its
   go/no-go estimate), 6 (poll stability) and 9 (the honest-copy line renders on both intake
   shapes).
2. tasks/01's Evaluation Criteria are verified in full — the grouped-session rule. The
   `section_artifacts["01"]` shape you render is VD3's; if what the route returns differs, stop and
   reconcile the spec first — never code against a guessed shape.
3. **Rendering is presentation only** (ADR 0113 §2): no control's availability changes — every
   `canAct`/`canResolve`/sequence guard renders exactly as received; the estimate block, the
   baseline block and the honest-copy line never gate, never disable a verb (ADR 0039, ADR 0110 §3).
   There is no threshold anywhere in the copy or the code (ADR 0102 §4).
4. Reuse, do not duplicate (N10/A5): `FeatureScoreBlock`, `BaselineArtifact`, `ArtifactEmpty`,
   `sessionLink` and the `:789` `approveLabel` logic all exist in `Dossier.tsx` — this task moves a
   render condition and re-uses blocks, it does not build a second estimate card or a second
   baseline renderer.

## Steps

1. **The §01 render condition (VD1).** In `SectionCard`, the `FeatureScoreBlock` call
   (`Dossier.tsx:682–689`) renders only when: §01's `gate` is a **pending** `feature_scope` **and**
   §01's status is not `pending_review` (the closing go/no-go — §01 `ratified`, or `not_required`
   when the PM fallback signs; Review Note 2), **or** `dossier.status === "closed"` (the record).
   While §01 is `pending_review` — the intake scope gate live or pre-ratification — the block never
   renders, on sequenced and legacy requests alike (Review Note 1). The `approveLabel` logic at
   `:789` and `findGateApproval` are untouched.
2. **The intake §01 card's content (VD7, Review Note 9).** While the estimate block is suppressed,
   the §01 card renders, in order: the product's own §01 baseline text via the existing
   `BaselineArtifact` (when `section_artifacts["01"]` carries `text` — delta lead included, the
   U10-shipped block, unmodified); then the honest framing line — "The value estimate is completed
   when the final go/no-go opens, where it is decided." — followed by "Follow the work in the
   session." linked when `dossier.session_id` exists, else the honest why-line alone, never a dead
   anchor. No input fields, no numbers, no "first-pass"/"preliminary" wording anywhere.
3. **The go/no-go block's Reach entry (VD5).** `FeatureScoreBlock` renders as shipped — inputs with
   their `set by a person` / `estimated` split, the Reach entry, the manual Re-estimate button, the
   risk line separate — with no new gating of its internals. Its internal empty state ("RICE needs a
   reach…") stays for a go/no-go whose Reach is not yet entered; the entry's submit reports any
   route failure inline (Review Note 7 — the card must never read `0` or `—` from a missing row).
4. **The green-field Impact line (VD6, Review Note 8).** Inside the block, when
   `dossier.pr_url` is absent and `score.impact_source === "derived"`: one muted line — Impact has
   no PR-diff basis to derive from; set it yourself. Never on a PR request; never when a human set
   Impact.
5. **The closed request's record (Review Note 5).** On `dossier.status === "closed"`, the block
   renders the stored latest version — no client-side derivation, no rescore call on render, the
   number is the one the decision was made on.
6. **Poll stability (Review Note 6).** The 3-second poll re-renders everything; keep the §01 card's
   baseline disclosure state, scroll position and copy stable across polls (the U10 Review Note 9
   rule, extended to the new renders); the closing-gate-open transition renders the estimate block
   without resetting any other card's state.
7. **Real-browser walkthrough** (record what you verified, and what you could not):
   - A sequenced no-PR request at the Business Stakeholder's intake step: §01 shows the product's
     §01 words + the framing line + the session link; **no number, no inputs**.
   - The same request at the Tech Lead's live step: §11's card shows its baseline text and the
     Sign off control is usable (tasks/01's open flip) — on an in-flight no-PR request still at
     `waiting_for_pr` if you have one, the same usability from the dual-status acceptance.
   - The same request at the closing go/no-go: the §01 card shows the full estimate block (inputs,
     sources, risk line), the green-field Impact line (no `pr_url`), and — after entering Reach —
     the RICE number; then approve and confirm the closed page still shows the block as the record.
   - A PR request: intake §01 suppressed identically; at its closing go/no-go the block renders
     with **no** green-field Impact line; a PR request with human-edited Impact likewise.
   - A §01-`not_required` request (PM fallback signer): the go/no-go card still carries the
     estimate block (Review Note 2).

## Evaluation Criteria

All verified with real signals before the spec's Status flip. **The suite runs once, at the end
of the session, after this task is done** (owner's instruction, spec VD9 — the phase-b/51
precedent, not the "owed" posture):

- `npx tsc -b` and `npm run build` in `agent_monitoring/frontend/` both exit 0.
- Source-level checks (grep, named in the log with their output): the `FeatureScoreBlock` call site
  is wrapped in the VD1 condition and there is exactly **one** call site; the intake framing line
  exists and contains no digits and no Reach/input controls; the green-field Impact line is
  conditioned on both `pr_url` absence and `impact_source === "derived"`; the closed-dossier branch
  makes no `rescore`/`editFeatureScore` call on render.
- The step-7 walkthrough is recorded in the implementation log entry with, per screen, what was
  seen — and any screen not walked is named as not verified, with why (CLAUDE.md §5; the
  phase-b/54 standing rule for request-path sessions).
- `docs/status/phase-b-implementation-log.md` gains the session's dated entry (files touched,
  criteria verified and by what signal, the end-of-session `pytest`/`vitest` counts against the
  baseline, where the next session starts), and the spec's Status line is flipped only after the
  criteria above are met.
