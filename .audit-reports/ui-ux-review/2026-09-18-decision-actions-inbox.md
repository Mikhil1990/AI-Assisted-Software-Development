## ui-ux-review — 2026-09-18 — scope: path:agent_monitoring/frontend/src/components/DecisionActions.tsx — screen: Inbox (Approvals.tsx) decision card

Signals: vitest 60 passed (8 files) · tests reaching this screen: src/pages/Approvals.test.tsx
Standards loaded: ADR 0035 (only a human decision ratifies), ADR 0113 (every approval card shows the
artifact it asks a person to sign), ADR 0018 (one shell, same defaults for everyone), 2026-09-09
legibility precedents (plain language, colour never the only carrier of state)

**The user's report, answered first.** Two claims, both true, and the code confirms why:

1. *"close for good required reason it was written but i missed it"* — the requirement is real
   (`DecisionActions.tsx:92`, enforced before the request is even sent) and it *is* written
   (`:152`, "Required to send back, close for good, or ask for another attempt."). The user didn't
   miss a missing affordance — they missed a present one. The **Reason** field sits between the
   three primary buttons and the collapsed "Other options" disclosure (`:148-164`, `:188-211`); its
   hint is static grey text, identical whichever of the six verbs is selected, with no visual tie
   (asterisk, border colour, inline placement) to "Close for good" itself, which is a *separate*
   button nested inside a section the user must first expand. The gating condition is dynamic
   (`:92`: only reject/kill/recycle need it) but the field's presentation is not — so on the two
   buttons where it doesn't matter (Approve, Approve with a note) the same "Required to..." text
   sits right there doing nothing, training the eye to skip it.
2. *"other options is helpful ux is correct"* — confirmed as a deliberate, documented redesign, not
   an accident: the code comment at `:9-19` records that these three verbs used to be equal-weight
   buttons with their meaning hidden in an unreachable `title=` tooltip, and this two-primary /
   three-behind-a-disclosure split with visible consequence text per option was written specifically
   to fix that. Keep this shape in any revamp — see Hand-off.

| # | Sev | Type | Evidence | What a user sees | What's required | Smallest fix | Lane | Verdict |
|---|---|---|---|---|---|---|---|---|
| P1 | medium | P | `DecisionActions.tsx:148-164` vs `:188-211` | One static "Reason" field with one hint sentence naming three verbs, positioned above a collapsed section containing those same three verbs' buttons | The field's required-ness should be visible *at* the control it gates, not only in a sentence a screen-length away that never changes | Move the Reason field (or a copy of its hint) inside "Other options", right above the three buttons it actually governs; keep Reason visible for Send back (a primary button) only | tech-change | CONFIRMED |
| P2 | low | P | `:150-153` hint text is identical regardless of which decision is selected | No moment tells the user *"this one needs a reason"* until after they click and the field turns out empty | Standard required-field practice: mark the field required only when the selected action needs it (e.g. swap hint to "Send back needs a reason" only once that verb is chosen, or show the requirement inline on the button itself) | tech-change | CONFIRMED |
| P3 | low | P | primary row `:118-135` has no `<span className="hint">` next to any button, while every "Other options" button does (`:194`, `:201`, `:208`) | The consequence-text pattern the user likes is only applied to the three rare verbs — Approve, Approve with a note, and Send back show label only | Extend the same one-line consequence text to the primary three for a consistent hierarchy (`DECISION.approve.consequence` etc. already exist in `copy.ts:131-146`, unused here) | tech-change | CONFIRMED |
| P4 | low | P | Card composition: artifact/delta block, `RecommendationsBlock`, then six-verb `DecisionActions` all render open, unconditionally, in one card (`Approvals.tsx:378-847`) | Six decision buttons, two text fields, and a recommendation panel are all visible at once even before the user has decided anything | Progressive disclosure already exists for the rare verbs (Disclosure) and the technical detail (nested Disclosures at `:386`, `:402`, `:508`, `:596`, `:642`, `:821`) — the same pattern isn't yet applied to Reason/Note, which render open even when the selected action doesn't need them | tech-change / product-change (whether Reason/Note should be collapsed-until-relevant is a UI call; whether the recommendation panel belongs above or below decision verbs is a layout call, not obviously wrong today) | PLAUSIBLE |

Watch (no failure scenario yet): none.
Still open from earlier runs: none — first run of this skill.
Left unexamined — screens ranked but not reviewed this run: `Dossier.tsx`'s own gate rows reuse the
same `DecisionActions` component (per the file's own header comment, `:9-11`) and inherit P1-P4
unchanged — review next since a fix here should be verified there too, not treated as covered by
this run (rule 12: cap is one screen).
Not verified: the app was not launched in a browser this run — every visual claim above is from
reading `DecisionActions.tsx`, `copy.ts`, and `Approvals.tsx` directly, not from a rendered screen or
screenshot.
Verdict: ACT (P1-P3; P4 needs a smaller product call before it's purely a UI fix)

### Ledger lines appended
See `.audit-reports/ui-ux-review/ledger.md`.

### Hand-off

**Use best practices when this gets picked up for a revamp:**

- **Required-field affordance and error timing.** A requirement that's true for 3 of 6 actions and
  false for the other 3 should never be communicated by one static sentence of hint text sitting
  apart from both the field and the button. Co-locate the requirement with the control that triggers
  it (P1), and prefer marking it required only in the moment it applies (P2) over a permanent
  disclaimer the eye learns to skip. This is the same lesson the header comment at `:9-19` already
  drew about hiding meaning in a `title=` tooltip — don't reintroduce the same distance problem for
  the reason field that was just fixed for the verb buttons.
- **Visual hierarchy for a 6-action decision surface.** Two everyday choices lead, three rare ones sit
  behind a disclosure — keep this split, it works and the user confirmed it. Extend the same
  "control + one-line plain-language consequence" pattern consistently to *all six* verbs (P3), not
  just the three behind the disclosure, so the hierarchy reads as one system rather than two
  different UIs stitched together.
- **Progressive disclosure, applied further.** The card already uses `Disclosure` five separate times
  for technical detail and rare verbs — the same instinct should decide whether Reason/Note need to
  render open before an action that needs them is even selected (P4). That's a real UI simplification,
  not a scope change — nothing here proposes removing a verb, a field, or the recommendation panel,
  only asks when each becomes visible.
- Do **not** remove or restyle the "Other options" grouping itself, and do not collapse the two
  everyday choices behind anything — that's the part confirmed as good UX.

would change: `agent_monitoring/frontend/src/components/DecisionActions.tsx` (P1-P3), possibly
`agent_monitoring/frontend/src/pages/Approvals.tsx` card layout (P4) — once a follow-up
`/tech-change` session applies this.
needs a decision: whether Reason/Note should render collapsed-until-relevant, and whether that
changes anything for `Dossier.tsx`'s reuse of the same component — small enough to likely resolve
inside the same `/tech-change` session rather than needing its own `/product-change`.
open: 3 medium/low (P1-P3) + 1 plausible (P4), 0 high.
