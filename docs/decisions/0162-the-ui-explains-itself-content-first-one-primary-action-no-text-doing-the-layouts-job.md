# 0162. The UI explains itself — content first, one primary action, no text doing the layout's job

**Status:** Accepted
**Date:** 2026-09-18
**Raised by:** the user, reviewing the SPA after the 2026-09-18 "visual system upgrade":
*"I had asked for complete UI revamp — not to change any components' UX, only the UI — but all I
see is some very minimal cosmetic change … the UI should be self-explanatory without using too
much text … it doesn't have latest front-end designs, it looks old school; this is an agentic
application but it doesn't feel like it."*

## Context

The SPA works, and its flows are right. What fails is how each screen presents them. A three-part
review of every page (2026-09-18, recorded in `docs/status/frontend-ux.md`) found the same pattern
everywhere:

- **Controls first, content last.** Drafted product sections are behind a *Read* button and styled
  as grey hint text. The twelve-section write-up is one link at the bottom of a collapsed block. A
  run's result is the last thing on its page. Agent output is shown as JSON.
- **Text doing the layout's job.** One section sign-off card carried about sixteen always-visible
  explanatory lines. There are 211 `<p>` elements across the SPA, and ~100 KB of help pages
  compensate for screens that don't explain themselves.
- **No single obvious action.** Three equal-weight verbs with a sentence under each, and four
  always-open inputs.
- **Buttons that cannot work.** A stale section sign-off still offered *Approve* after telling the
  reader approving "will be refused", and it was labelled *Approve & merge* although nothing merges.
- **Nothing reads as agents at work.** You land on filters over two tables. There is no "needs you",
  no agent shown running, and no findings.

Three causes made the previous upgrade a reskin rather than a redesign, and each is corrected here:

1. The plan declared *"the same screens, the same words, the same flows"* and treated layout and
   wording as UX. **Layout, hierarchy, density and wording are UI.** Only flows, actions and what
   is signed are UX.
2. It forbade new dependencies. The menus, side panels, popovers and tooltips a current interface
   is built from would each have had to be hand-written with their own focus handling, so none
   were.
3. `ui-ux-review` is barred from judging presentation ("taste is not a standard"). With no
   decided standard for density or hierarchy, every fix it prompted added words. This ADR is that
   standard.

## Decision

### 1. Six principles every screen is built and reviewed against

1. **Content first.** What an agent produced, or what a person is asked to sign, is the first
   thing on its card or page. It is shown inline, clipped with *Show all* when long, and never only
   behind a *Read* link. Raw data (JSON, ids, hashes) sits behind one *Raw data* disclosure.
2. **One primary action per card**, labelled for what it actually does. Secondary actions go into
   a ⋯ menu or a quieter button. A field that only one verb needs, such as a reason, opens **after
   that verb is chosen**, not before.
3. **No control that cannot work.** When state blocks an action, the action bar is replaced by
   one line saying why and one control for the next step. The dead button is not rendered.
4. **At most one explanatory sentence per card.** Any further explanation goes in a tooltip or is
   removed. Internal vocabulary — *gate, delta, packet, dossier, arc42, seam, Level-1, observed,
   ratification*, raw `vN` versions, wire enums — does not appear in user-facing text.
5. **Agents are visible actors.** Each agent has a consistent icon and colour. Running work shows
   the agent, what it is working on, elapsed time and the stages it has reached. Finished work
   leads with what it found.
6. **Summaries before lists.** A page with a list opens with the counts and states that matter.
   Tables come after.

### 2. What still binds — substance, not layout

The redesign is free to reorder, merge, rename, shorten and remove text. It is **not** free to:

- show a sign control without its artifact, or transform what is signed ([ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md) §1–3);
- render differently by persona or role — one screen for every member ([ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md) §4, [ADR 0018](0018-phase-d-four-location-nav-supersedes-dashboard-spec.md), [ADR 0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md));
- carry state by colour alone ([ADR 0145](0145-product-is-one-five-step-guided-flow-a-derived-section-is-changed-by-a-note-the-model-reads.md)) — a word or an icon always goes with it;
- remove an action a person can take today, or change which API call it makes;
- fake an honest state ([ADR 0142](0142-the-parts-tree-is-a-real-tree-breadth-first-folders-to-depth-3-per-node-confirmation-and-an-honest-empty-state.md)'s empty / loading / broken distinction).

The redesign is **frontend-only**: no route, table, migration or response shape changes. Where a
principle would need a fact the server does not expose (for example a live "current step" for a
running agent), the screen shows what exists — reached stages, elapsed time — and the gap is
recorded, not faked.

### 3. The styling stack is Tailwind v4 + shadcn/ui (Radix primitives)

New dependencies, accepted here ([K2](../constitution/product/guardrails.md)): `tailwindcss` and
`@tailwindcss/vite`, `class-variance-authority`, `clsx`, `tailwind-merge`, the `@radix-ui/*`
packages each adopted shadcn component needs, and `sonner` for toasts. shadcn components are copied
into `src/components/ui/` and owned as source, not imported as a library. `lucide-react` stays the
icon set.

The existing tokens in `index.css` (palette, surface ladder, type and spacing scale, motion,
the `[data-theme]` dark mode and its measured ≥4.5:1 contrast) are **mapped into Tailwind's theme**,
not discarded. The migration runs screen by screen, and each screen's old CSS is deleted when it
moves. Tailwind's reset (preflight) stays off until `index.css` is gone, so unmigrated screens do
not shift underneath the work.

Rejected: **keep the hand-written stylesheet and redesign within it.** It is feasible, but it means
hand-building accessible menus, popovers, dialogs and drawers, each with its own focus trap, which
is the cost that kept the last upgrade to tokens only.

### 4. Superseded hand-offs

The 2026-09-18 `ui-ux-review` hand-off's instruction to leave `DecisionActions`' "two-primary /
three-behind-a-disclosure split exactly as it is" is superseded: that split is layout, and
principle 2 now decides it. The same entry's rejection of "collapse Reason/Note until relevant"
(*"there is no selected-verb state"*) is also reversed. The redesign adds that state in the UI.
The API calls are unchanged.

## Consequences

- `ui-ux-review` gains a check against these six principles, so a presentation defect becomes a
  finding with a standard behind it rather than an unreportable matter of taste.
- The help pages stop being the way a person learns a screen. They stay as reference.
- Existing vitest assertions written against old markup and wording are updated to the new
  markup. No new tests are added (K7).
- `map/05-surface-map.md` § design system records the Tailwind/shadcn layer. The earlier "migrated
  so far" lines stand as history.
- Companion ADRs: [0163](0163-home-is-the-landing-location-what-needs-you-what-is-running-what-was-found.md)
  (a Home landing location) and
  [0164](0164-the-product-pages-layout-is-no-longer-pinned-to-a-vertical-step-list.md)
  (Product's layout).
