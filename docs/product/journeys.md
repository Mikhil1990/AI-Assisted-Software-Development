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
2. The diff **is** distinguished as UI-relevant ✅ — unit D17
   ([ADR 0109](../decisions/0109-the-ux-diff-review-and-the-security-compliance-gate-are-two-more-conditional-persona-gates.md) §5,
   2026-09-08) routes on a frozen, deliberately over-inclusive file-path rule
   (`agent_core/ui_touching.py`), and `cmd_build` opens a `ui_review` gate instead of creating the
   merge gate.
3. **UX Designer**'s review step (per [hitl-decision-model.md](hitl-decision-model.md) row 6) exists,
   in the shared Inbox rather than a persona-scoped screen ([ADR 0018](../decisions/0018-phase-d-four-location-nav-supersedes-dashboard-spec.md)
   retired per-persona rendering). Since
   [ADR 0110](../decisions/0110-the-ui-review-gate-shows-the-change-not-the-file-paths-capture-is-runtime-side-attached-and-best-effort.md)
   Stage A (2026-09-09) the card shows **what changed** ✅ — the screens the change affects and the
   user-facing wording it alters, before/after — rather than the list of file paths it shipped with.
   **A rendered screenshot view is still absent** ⬜: that is ADR 0110's Stage B, opt-in per repo and
   deliberately unscheduled until Stage A has been used in anger.

What remains of this journey is the pixels, not the routing: a reviewer can now see *what* a change
does without reading a diff, and cannot yet see *how it looks*.
