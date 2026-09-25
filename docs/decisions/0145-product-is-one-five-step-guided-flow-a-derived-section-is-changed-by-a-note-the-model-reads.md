# 0145. Product is one five-step guided flow, and a derived section is changed by a note the model reads

**Status:** Accepted — Amended by [0164](0164-the-product-pages-layout-is-no-longer-pinned-to-a-vertical-step-list.md) §1 — layout no longer pinned to a vertical step list; §2–§3 unchanged.
**Date:** 2026-09-17
**Unit:** U5 — the guided Product flow · spec
[phase-b/43](../constitution/specs/phase-b/43-the-guided-product-flow/spec-plan.md) · stream `frontend-ux`
**Supersedes in part:** [ADR 0134](0134-the-product-location-shows-four-understanding-stages-each-with-one-next-action-and-a-human-review-entry-point.md)
§1 (four stages → five steps) and its rejected alternative *"Five stages (profile and architecture
split)"*. §2's "one next action" and §3's who-reviews-what stand.
**Completes:** [ADR 0144](0144-a-derived-baseline-section-cannot-be-hand-overwritten-only-re-derived-or-instructed.md)
§2's second bullet (the instruction input it authorized but did not design).
**Bound by, unamended:** [0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
(only a person ratifies), [0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
(staleness surfaced, never a regression), [0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md),
[0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md),
[0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md),
[0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md) (built — the Inbox card stays),
[0140](0140-product-understanding-is-ai-led-a-short-hidden-list-of-must-know-facts-plus-clarifying-questions-with-options.md),
[0141](0141-product-shows-a-parts-tree-understanding-re-runs-on-a-click-or-a-new-repo-never-on-a-push.md) §3
(re-run is an admin click).
**Raised by:** `.audit-reports/product-tab-ux/2026-09-17-product-tab-and-connect-repo.md` D11/D12/D13,
after Steps 0–3 of that report were built (`docs/status/frontend-ux.md`, 2026-09-17).

## Context

After Steps 0–3 the Product tab tells the truth, but it is still a four-stage strip above eight
stacked cards. A person has to work out for themselves that the cards are one journey, in which
order, and that "sign off" happens on a different page. The user's goal, stated for this decision:
**one flow, top to bottom — connect → read → answer → review the draft → sign off — one step at a
time, each with a clear done / in progress / not started / blocked tick.** A simplification, not a
new subsystem.

ADR 0144 closed hand-editing a derived section and authorized "an instruction the model uses" without
designing it. Repository evidence shows it needs almost nothing new: every **answered**
`product_questions` row with no `fact_key` is already passed, as `clarifications`, into the input
document that drafts §01, §03 and §12 (`product_import.py::_load_product_inputs` →
`baseline_deriver._product_input_document`). Because drafting is input-gated (0048), a new such row
changes the digest and the next understanding run redrafts those three sections. §05 (from the parts
roster) and §11 (from mirrored incidents) are drafted from documents that carry no clarifications.

A section stores only its current text and a version number — no history. Sending a sign-off back
(`reject`, shown as **Send back**) closes the request and leaves the text unchanged.

## Decision

### 1. The Product page *is* a five-step flow

1. **Connect your repositories**
2. **Read the code**
3. **Answer our questions**
4. **Review what we drafted**
5. **Sign it off**

The page renders the steps as one vertical list; the current step is open, the others show their
tick and one-line state and can be opened when not blocked. Every existing card becomes the body of
one step or moves into a single collapsed **More about your product** section (import, connections
between parts, benchmark, vision links). Each step shows one of four states in words and an icon —
**done**, **in progress**, **not started**, **blocked** (a step whose inputs do not exist yet), plus
the existing **failed**. Built on the existing `StageStrip` and `understanding.ts` derivation, still
derived purely in the SPA from reads that already exist. A signature gone stale stays a *needs
re-signing* badge and never moves a step back (0039).

### 2. A note, not an edit, changes a derived section

On §01, §03 and §12 — and only there — step 4 offers **Suggest a change**: free text the model reads
on the next drafting pass. A note is stored as a `product_questions` row that is already answered and
has no `fact_key`, so it reaches drafting through the existing `clarifications` path with **no
migration and no drafting change**. Any org member may write a note (as any member answers a
question, 0134 §3); redrafting stays the existing admin-only *Re-run understanding* (0141 §3). §05 and
§11 say plainly what changes them instead (labelling parts; an incident write-up).

A note stays in force for every later draft until it is **withdrawn**; withdrawn notes stop reaching
drafting.

### 3. Approve is sign-off; send back withdraws the note

Approving a redraft is the existing `section_ratification` sign-off — no new approval type. Sending a
`section_ratification` back also **withdraws every active note on that section**, on the server, so
it holds from the Inbox and from Product alike; an admin then redrafts without it. The old wording is
**not** restored word for word — there is no text history, and none is built.

Step 5 shows each open section sign-off inline with the same **Sign it off / Send back** decision the
Inbox uses, through the same approval routes. The Inbox card is unchanged.

### 4. "Your draft is older than your answers" is derived, not stored

Step 4 says the draft is out of date when the newest answered-or-withdrawn question time is later than
the product's `last_understood_at`. Both are already readable. The stored flag Step 0 deferred is not
built.

## Consequences

- One page, one order, no second trip to sign — and every piece reuses a route, store or component
  that exists. The server gains one note route, one withdraw route, two store functions per backend,
  and a withdraw inside the existing send-back branch. No migration.
- A note redrafts §01, §03 and §12 together, not one section alone — that is what the input document
  is. Accepted.
- Opening a sign-off, then redrafting, makes the open request stale-on-arrival (0047's existing
  refusal); step 5 offers *Ask again*.
- The flow reads as a sequence while owners may act in parallel — the objection 0134 raised. Accepted:
  a later step is only *blocked* when its inputs do not exist, never merely because an earlier step
  is unfinished.

## Rejected alternatives

- **Keep the strip as a summary over the stacked cards** — smallest diff, but it is the unguided page
  the review found.
- **Four stages, with Drafted expanded into two parts** — keeps 0134 whole but gives the two halves no
  tick of their own.
- **Notes on every derived section** — needs clarifications in the §05 and §11 input documents,
  moving both digests and staling every signature on them once.
- **One product-wide note box** — honest about what redrafts, but does not let a person say which
  section is wrong.
- **Hold a redraft as a proposal until approved** — restores exact wording on reject, but needs a
  proposal store, a second approval kind and a drafting change. The scope creep this unit exists to
  avoid.
- **A new approval type for redrafts** — the section sign-off already is that decision.
- **Hand-editing a derived section** — closed by 0144.
