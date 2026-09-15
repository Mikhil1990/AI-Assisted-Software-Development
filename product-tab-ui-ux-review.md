# Review — the new Product tab (UI + UX + "did we think about these questions, or just generate them?")

**Scope:** review only, no code changed. Written to be handed to a coding tool in review mode.
**Date:** 2026-09-16 session. **Stream:** `frontend-ux`.
**Subject:** `agent_monitoring/frontend/src/pages/Product.tsx` (units U1+U2, ADR 0129/0134, spec phase-b/40),
the question set `agent_core/ontology/product_ontology.v2.json` (unit D6/D8, ADR 0071 §7 / 0077 / 0095),
and the styles in `agent_monitoring/frontend/src/index.css` they render with.
**Honesty note:** this is a code-and-CSS-level review; I did not run the app or screenshot it. Two
dynamic behaviours I could not confirm by running are marked **verify** below.

---

## 1. The questions asked

1. The Product tab's UI looks bad — what specifically is wrong?
2. Its UX is confusing and doesn't help — why?
3. The profile questions it asks: were these actually thought through, or are they generated data?
4. What should change — a concrete suggestion list, as a brief a coding tool can execute.

## 2. Direct answer to the "thought through or generated?" question

**The question *set* was thought through; the *presentation* was not, and a handful of individual
questions read as generated leftovers.** Concretely:

- The ontology went through a real decision process: `phase-d/13` (ADR 0071 §7, ADR 0077) authored
  v1; v2's per-repo role/build/test fields were added by D8 with authored rationale
  (`docs/status/agent-context.md` ~line 1605: "Not new machinery: extra fields on the built
  onboarding interview… Import order is *derived from those answers*"). The 12 categories and their
  coverage map onto real platform capabilities. That part holds up.
- But look at what a user actually sees, from the code:
  - **`deployment_model` offers the raw options "A" and "B"** (`product_ontology.v2.json:214–215`).
    The question text asks "your own infrastructure, or in ours?" — and the dropdown literally shows
    `A` / `B`, because `ProfileQuestion.renderInput` renders `enum_values` verbatim
    (`ProfileQuestion.tsx:196–202`). These are internal option labels (`tenant.py:45` —
    `Literal["A", "B", "A-prime"]`) leaked straight to the customer. Nothing says which letter is
    which. This is the single strongest "nobody looked at it" signal on the page.
  - **`persona_owners` is a required question with zero consumers and it contradicts the product's
    own ADRs.** It asks who owns "the six agent personas" as a free-text list
    (`product_ontology.v2.json:400–406`); `grep` finds **no code anywhere** that reads a
    `persona_owners` answer, and ADR 0037/0050 decided persona slots are **admin-assigned in the
    product**, not self-declared through a questionnaire. This question should not exist in this form.
  - **24 of the 43 fields are consumed by nothing** (`consumed_by: "none (v1)"`), including **4 of
    the 13 required ones** (`primary_branch`, `environment_names`, `product_name`,
    `product_description`). Answering them changes nothing the platform does, and the UI never says
    "we ask because we'll use this later" — so the page reads like a compliance questionnaire,
    which is exactly the "generated data" feeling.
  - **The same fact is asked three ways** in one category: `repo_urls` (list every URL),
    `repositories` (a record_list that includes the URL again), and `monorepo_or_polyrepo`
    (which the count of repositories answers). Build/test commands are likewise asked per-repo *and*
    category-level (the "monorepo shorthand" help text is the only acknowledgement of the overlap).
  - **`github_installation_id` is asked as a typed question** although the install flow the UI
    already runs (`startGithubInstall`) is what mints the id. Same for `repo_access_model`: the
    connect flow *is* the access model choice. Asking a human to type a number the system already
    knows is the definition of un-thought-through.

So the honest verdict: **designed skeleton, unreviewed surface.** The doubting instinct is correct
for roughly six specific fields, not for the framework.

## 3. UX findings (why it feels confusing)

| # | Finding | Evidence |
|---|---|---|
| UX1 | **The page is a stack of 8 unrelated blocks** — stage strip, profile panel, architecture description, import panel, parts-and-connections, benchmark, vision links — with no grouping, no anchor nav, no sense of which block belongs to which journey stage. The one "next action" the strip advertises scrolls to a panel buried in the middle. | `Product.tsx:719–766` |
| UX2 | **The profile panel opens as a wall of ~40 questions.** The `<details>` disclosure was added "so the twelve-category overview stays readable" — then `open={st.label !== "signed off"}` force-expands every category that isn't fully signed, i.e. ~10 of 12 on any real first visit. The disclosure defeats its own stated purpose. | `ProductProfilePanel.tsx:176` |
| UX3 | **The disclosure state fights the user.** `open` is a React-controlled attribute re-set on every render; every answer save triggers `reloadJourney` → new `completeness`/`answers` identities → re-render. Saving the last answer in a category flips it to "signed off" and force-closes the disclosure the user is standing in; a background poll re-render can snap others. **verify** by hand: answer one question and watch the open/close state. | `ProductProfilePanel.tsx:176`, `Product.tsx:623–630` (2 s polling) |
| UX4 | **Three competing "what do I do next" systems on one page:** the strip's single next-action button, per-category badges + "open the approval inbox" links, and per-question Confirm/Change/I-don't-know buttons — plus a second "Ask for sign-off" per baseline row. A user cannot tell which is authoritative. | `Product.tsx` strip + rows, `ProductProfilePanel.tsx:159–166` |
| UX5 | **"Awaiting your signature" renders as a red (`badge-failed`) badge.** Waiting on a human is not a failure; red here trains panic and dilutes the one real failure state (a failed scan). | `ProductProfilePanel.tsx:81` |
| UX6 | **The strip's "current" stage spins.** `Loader2` (a spinner) for a stage that may sit waiting on a human for days implies the machine is busy when it is actually waiting. "In progress" and "not started" also share the same grey, so two of four stages look identical at a glance. | `Product.tsx:189, 197–299` |
| UX7 | **Members hit a wall of questions they cannot answer.** Admin-only questions are signalled only after opening each one ("An admin answers this one.", `ProfileQuestion.tsx:227–230`). A member sees the same 40-question page with no pre-filtering of what is theirs. | `ProfileQuestion.tsx:99–100` |
| UX8 | **The import-conflict UI speaks in keys and machine sentences:** `"<block_key> — what's there: \"X\", the new one: \"Y\""`, and the merge/new_block path asks for "Name for this part" but stores it as `target_block_key` — a key the user must invent and type correctly. | `Product.tsx:319–323, 433–442` |
| UX9 | **"Parts of your product" shows raw `block_key`s and full git URLs** — developer telemetry, not a product roster a PM can read. | `Product.tsx:483–509` |
| UX10 | **"Product vision" repeats once per connected repo**, each labelled "Product vision — for a product you haven't built yet", directly contradicting the page's own header comment ("org-scoped … not repeated per connected repo, VD3"). | `Product.tsx:159–182` vs comment at lines 1–8 |
| UX11 | **Questions duplicate their own labels.** Every question renders a bold label *and* a question sentence that usually restates it ("Primary branch" + "What is the main branch other work is based on…"), doubling the reading load ×40. | `ProfileQuestion.tsx:218–225` |

## 4. UI findings (why it looks bad)

| # | Finding | Evidence |
|---|---|---|
| UI1 | **The profile panel has no card and no heading.** It renders `div.baseline-panel` — a class that is **defined nowhere in `index.css`** — so it appears as three floating hint paragraphs between two real cards, with the page's weakest text ("Product profile — questions about your product") doing the job an `<h2>` should do. Every other block on the page is `<section class="card"><h2>…</h2></section>`. | `ProductProfilePanel.tsx:120–124`; grep: `.baseline-panel` has zero CSS rules |
| UI2 | **The panel silently renders `null` while loading** (`if (!ontology \|\| !completeness) return null`) — a blank gap between the strip and the Architecture card, contributing to the jumbled look. | `ProductProfilePanel.tsx:65–66` |
| UI3 | **Badges do double duty with no shared scale.** Signed / draft / stale / awaiting-signature / in-progress / not-started all use the same dot-badge vocabulary in the same viewport; the one red "⚠ stale — signed against v…" string alone runs ~50 characters. | `Product.tsx:123–141` |
| UI4 | **The stage strip's four cells carry five pieces of state each** (icon, label, state word, detail line, optional badge) at 13px/12px in a 190px-min column — dense to the point of noise; the detail lines do the label's job. | `index.css:2429–2462` |
| UI5 | **The record_list editor is four labelled inputs per row with a dashed divider, no visual row identity** — for `repositories` this reads as a spreadsheet with no spreadsheet affordances (no numbering, no column alignment guarantee at `min-width: 150px` wrap). | `index.css` `.profile-record-row` block |
| UI6 | **Buttons on every question row** (Save / I don't know / Cancel / Change / Confirm) at `btn-sm` density ×40 questions — the page has more buttons than content. | `ProfileQuestion.tsx:234–276` |

## 5. Suggestions, prioritized

**P0 — mechanical fixes, no product decision needed (one sitting):**

1. Give `deployment_model` real option labels ("Your infrastructure" / "VyomGrid-hosted") — done
   **frontend-only, no ontology change**: add an `ENUM_LABELS: Record<field_key, Record<value,
   string>>` map beside `RESOLUTION_LABEL` in `Product.tsx`, passed down (or imported) so the label
   is applied at **all four places the raw value surfaces** in `ProfileQuestion.tsx` — the `<option>`
   list (line 198), the answered display via `describeValue` (line 223), the readOnly line (229),
   and the "Suggested:" text (235). Fixing only the `<option>`s leaves "Suggested: A" on screen.
   `describeValue` itself stays generic; the call sites resolve field_key → label. (Promoting the
   labels into the ontology JSON as `enum_labels` is the later cleanup — do not touch
   `product_ontology.v2.json` in this pass: stored profiles pin `ontology_version`
   `ProductProfilePanel.tsx:53`.)
2. Make the profile panel a real `<section className="card">` with an `<h2>` (e.g. "Product
   profile") and either define `.baseline-panel` or delete the class.
3. Default every `<details>` to **closed**, and make the summary carry the workload ("8 questions ·
   2 to confirm") instead of force-opening the unsigned ones. The counts need no new fetch: total =
   `cat.fields.filter(f => f.required).length`, to-confirm = that category's `produced_by === "auto"`
   answers, unanswered from `completeness.missing_required` — all already props of
   `ProductProfilePanel`. Track open/closed in component state (`useState` per category, or one
   `Set<category_key>`), never the `open` attribute — fixes UX3 as a side effect.
4. Restyle "awaiting your signature" as attention-not-failure: the correct class **already exists** —
   `badge-waiting_on_human` (`index.css:812`, alongside `badge-pending_approval`). Swap
   `cls: "badge badge-failed"` for it at `ProductProfilePanel.tsx:81`. Do not invent a new class.
   Reserve red (`badge-failed`) for the stale-signature and failed-scan states.
5. Replace the strip's spinner for `current` with a static "→" or half-filled marker; give "in
   progress" a distinct colour from "not started".
6. Rewrite the conflict sentence to plain UI language ("A part called **X** already exists. The new
   scan found **Y**.") and replace the free-text `target_block_key` input with a **dropdown of the
   org's existing block keys for the merge case** (a plain name field is acceptable for `new_block`,
   with the key derived from the name — lowercase, hyphenated). `ImportPanel` currently does not
   receive the block list — pass the already-fetched `blocks` state from `Product.tsx:529` as a new
   prop rather than adding a fetch.
7. Trim per-row button density: "I don't know" belongs beside the input (or as a link), not as a
   peer of Save on every row.

**P1 — a copy + question pass (one design sitting, then one code sitting):**

8. Rewrite all 43 question texts from the user's perspective, one idea per question, killing the
   label/question duplication (show the question once; keep the label as the anchor). Compound asks
   like `repositories`' four-in-one sentence disappear naturally once the record_list carries its
   own per-item questions (it already does — `item_fields[].question` exists and is never rendered).
9. Collapse the triple repo ask: when `repositories` has rows, hide `repo_urls` (or auto-derive it);
   make `monorepo_or_polyrepo` derived from the row count.
10. Stop asking what the flow already knows: remove `github_installation_id` and `repo_access_model`
    as manual questions — the install/connect flow writes these. Until removed, mark them
    auto-detected only (`detectable: true`, never human-required).
11. Split the page visually into the four journey stages with anchor navigation from the strip
    (strip stage → scrolls to the matching block), so the "one next action" lands somewhere legible.
12. On the member view, surface only member-answerable questions by default with a one-line "N
    questions need an admin" summary — the per-question "An admin answers this one." stays as the
    fallback, not the wallpaper.

**P2 — needs a decision first (Mode A, ADRs; do not code these without one):**

13. **`persona_owners`**: it contradicts ADR 0037/0050 (admin-assigned slots) and has zero
    consumers. Removing a required question from the ontology is an ontology-version change —
    raise it as an ADR/amendment, don't silently hide it.
14. **The four required-but-unconsumed questions** (`primary_branch`, `environment_names`,
    `product_name`, `product_description`): either give each a plain-language "why we ask / when
    this gets used" disclosure sourced from `consumed_by`, or demote them to optional until a
    consumer exists. Both are product-shape choices about what "required" means.
15. **Per-repo vision links on an org-scoped page** (UX10): either the links move under their repo
    row in one combined list, or the page keeps one vision entry — pick against VD3 explicitly.

## 6. Brief for the coding tool (review mode)

- The P0 list (§5.1–7) is executable without any decision; touch only `Product.tsx`,
  `ProductProfilePanel.tsx`, `ProfileQuestion.tsx` and `index.css` — **frontend-only, do not touch
  `product_ontology.v2.json`** (stored profiles pin `ontology_version`, `ProductProfilePanel.tsx:53`;
  ontology edits are the §5.13–14 decision lane, not a UI pass).
- Do **not** delete `persona_owners` or demote the unconsumed required fields as part of a UI pass —
  that is §5.13–14, a decision requiring an ADR (the questions are load-bearing in the import order
  and the onboarding interview contract, unit D9).
- Keep the derivation in `understanding.ts` untouched throughout; every P0/P1 change is presentation
  — the strip, the panel and the page must keep reading the same `completeness`/`answers` inputs
  (Review Note 1 of spec phase-b/40).
- After any change: `cd agent_monitoring/frontend && npx tsc --noEmit && npx vitest run`
  (`App.test.tsx`/`Dossier.test.tsx` cover the shell; there is currently **no test on Product.tsx or
  the profile panel** — the visual test at `test/visual/ui.pw.ts` covers approvals only, which is
  why this regressions shipped unreviewed).
- To see it by hand: `cd agent_monitoring/frontend && npm run dev` (Vite; the app shell and the
  other pages come up at the printed localhost URL). Walk one signed-off category and one open one:
  answer a question in the open one and confirm the disclosure you are in does **not** snap shut
  (the §5.3 state-tracking fix), and confirm no raw "A"/"B" appears anywhere on the page.
- Reconcile `docs/status/backend-ui.md` and `map/` rows if any copy becomes contract-bearing.

## 7. One-sentence verdict

The questions were genuinely decided — but the page presents them as an unreviewed dump, and the
five or six fields that read as machine leftovers (`A`/`B`, `persona_owners`, the triple repo ask,
the typed installation id) are precisely the ones nobody looked at after the spec closed: fix the
presentation mechanically (P0), rewrite the copy in one pass (P1), and take the two real product
questions (§5.13–14) to a decision before touching them.
