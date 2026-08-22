# Journeys

Concrete, persona-first walkthroughs of the full plan→build→approve→merge cycle through the
dashboard. Compare [../vision/minimum-viable-cases.md](../vision/minimum-viable-cases.md), which
walks the same territory customer-archetype-first ("skeptical eng lead," "move-fast startup") — these
journeys instead walk it persona-first, matching the dashboard-first HITL model in
[hitl-decision-model.md](hitl-decision-model.md).

**Legend:** ✅ this step works today · ⬜ step described but not yet built.

> **Not yet walked with real time attached.** No journey below has been timed end to end. Journey 1
> chains five human gates in series; whether that is usable in practice is
> [open question 6](approval-model.md) in the approval model, and it is the assumption most likely
> to invalidate the current design.

## Journey 1 — "Add a discount code field to checkout" (full six-persona cycle)

1. **Business Stakeholder** opens the dashboard, submits/approves a plain-language feature intent:
   "customers should be able to apply a discount code at checkout." ⬜
2. **Product Manager** refines it into a feature problem statement and kicks off Feature Planning. ⬜
3. **Feature Planning** asks 2–3 clarifying questions using Product Understanding's repo context.
   One goes to the **Product Manager** ("should codes stack with existing promotions?"), one goes to
   the **Domain Expert** ("does the discount apply before or after tax, per current pricing rules?").
   Both answer in a dashboard thread. ⬜
4. Feature Planning produces a spec + task breakdown. **Product Manager** approves it in the
   dashboard before any code is written. ⬜
5. **Feature Build** implements the task file, self-checks its own diff through **Change Impact
   Analysis** (blast-radius score computed deterministically, LLM narrative citing any past checkout
   incidents from **Incident Learning**), and opens a **draft** PR — synced to GitHub, visible on the
   dashboard's run detail page. ✅ (this half of the pipeline is built)
6. **QA / Test Owner** reviews the generated tests and sandboxed test-run output on the run detail
   page. ⬜
7. Because checkout is flagged as high blast-radius, the merge approval routes to **Tech Lead**
   instead of a plain Developer approval. ⚠️ (the blast-radius routing flag exists; persona labeling
   doesn't)
8. **Tech Lead** approves in the dashboard; the draft PR flips to ready and merges. The PR shows the
   same approval state the dashboard recorded — no separate PR-side sign-off needed. ✅

## Journey 2 — "Last time this changed, it caused an outage" (built today)

1. A PR touching the payment retry logic is opened.
2. **Product Understanding** scopes context to the modified files; **Change Impact Analysis** computes
   a deterministic blast-radius score and an LLM narrative citing **Incident Learning**'s record of a
   3-hour outage this code caused in November 2024.
3. **Code Correction** generates a safeguard patch (an idempotency test) and — because
   `--require-patch-approval` is set — pauses before touching the repo.
4. **Developer** sees the pending patch in the dashboard's approval inbox, reviews the diff, approves.
5. The patch is applied, tested in a sandbox, pushed, and a PR is opened; **Developer** approves the
   merge in the dashboard; the PR reflects the same state.

Status: ✅ every step of this journey works end-to-end today — it's the existing demo hook from
[status/current-implementation.md](../status/current-implementation.md), now read through the persona lens.

## Journey 3 — "Does this change break our UI?" (product-cycle gap)

1. **Feature Build** opens a draft PR that touches a frontend component.
2. Today, nothing distinguishes this diff as UI-relevant — it goes straight to the same
   Developer/Tech Lead merge-approval queue as any other change. ⬜
3. **UX Designer**'s review step (per [hitl-decision-model.md](hitl-decision-model.md) row 6) doesn't
   exist yet: no file-path-based routing, no rendered-diff/screenshot view, no dashboard screen scoped
   to non-technical UI review.

This journey is deliberately left incomplete — it's the clearest illustration of the gap between
"the six-agent loop is built" and "all eight personas can actually use the dashboard," which is the
concrete next-build priority this restructure surfaces.
