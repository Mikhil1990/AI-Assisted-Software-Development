# U5 · tasks/02 — Five steps, and the stepper becomes the page

**Session B.** Stream `frontend-ux`. **SPA only — no backend file, no migration, no new route beyond calling session A's rename, no new
API field.** Files: `pages/understanding.ts` (derivation), `pages/Product.tsx` (layout), `api.ts` (one rename call), plus
`index.css` for the step list. Session A must be closed in the implementation log with its criteria
verified; if it is not, stop and say so.

This session moves existing components into steps. It does **not** build the note box, the
out-of-date signal or the inline sign-off — those are session C. If you find yourself writing any of
them, stop.

## ⚠️ Before you start

- Read [ADR 0145](../../../../../decisions/0145-product-is-one-five-step-guided-flow-a-derived-section-is-changed-by-a-note-the-model-reads.md)
  §1, [ADR 0134](../../../../../decisions/0134-the-product-location-shows-four-understanding-stages-each-with-one-next-action-and-a-human-review-entry-point.md)
  §2/§3 (still binding), and the spec's VD1–VD4, VD13, VD15 and Review Notes 6, 7, 9 and 10; ADR 0146 §3.
- **Closed, not choices:** five steps with VD1's keys and labels; `blocked` means *inputs don't exist
  yet*, never *earlier step unfinished* (Review Note 6) — Review stays openable while questions are open;
  the stepper **is** the page (no stacked cards left below it except the one collapsed
  **More about your product**); today's components are reused as step bodies, not rewritten; one
  `RerunUnderstanding` state for the whole page (Review Note 7). The derivation stays **pure** — it
  fetches nothing, and nothing new is added to any API payload.
- **Keep what Steps 1–3 built working:** per-panel error states (D1), the `retry_checklist` action
  (D5), the job poll for re-run (U4 VD11), the tree's three empty states, the read-only
  `SectionTextPanel`, `CodeChangedBanner` without its own button. Read the 2026-09-17 Step 1–3 entries in
  `docs/status/frontend-ux.md` for what each one is.
- Read before editing: `understanding.ts` whole (322 lines); `Product.tsx` `StageStrip` (~1152–1260),
  `STAGE_MARKER` (~1140), and the `Product()` render (~1860–1939). `understanding.ts` is imported only by
  `Product.tsx` (checked 2026-09-17).
- Agree with the user at the start where screenshots come from (local run, per the Step 1 recipe in
  `docs/status/frontend-ux.md`; a deploy needs their yes — K8).
- Do **not** run `vitest` or `pytest` — the user runs tests later.

## Steps

1. **Derivation.** In `understanding.ts`: `StageKey` becomes `"connect" | "read" | "answer" | "review" | "signoff"`;
   `StageState` gains `"blocked"`. Rewrite the stage list to VD3's rules exactly — reuse the existing
   *Connected* and *Scanned* computations for `connect`/`read`, split today's *Drafted* into `answer`
   and `review`, and keep today's *Confirmed* rule as `signoff`'s `done`. `needsReSigning` moves to
   `signoff`. Add `openStep: StageKey | null` to the journey = first step neither `done` nor `blocked`.
   Inputs the rules need that the derivation does not take yet (`repos.all_read`, `last_understood_at`)
   are passed in from data `Product.tsx` already holds. Update the header comment to cite ADR 0145.
2. **Next action per step.** Each step carries the actions it already had: `connect` —
   `finish_installing` / `connect_repo` / `local_command`; `read` — `set_up` / `rescan` / `retry_checklist`;
   `answer` — `answer_questions` (now opens step 3 instead of scrolling); `review` — none yet (session C);
   `signoff` — `sign_profile` / `ask_for_signoff` / waiting-on. Drop `review_answers` only if nothing
   still produces it (grep).
3. **Marker.** `STAGE_MARKER` gains `blocked` with its own icon and the word **blocked**; each step shows a
   one-line detail saying *what* is missing ("No repository is read yet", "Nothing drafted yet").
4. **The page.** Replace the strip + stacked cards with one ordered list of five step rows. Each row:
   marker, number, label, state word, detail; clicking a non-blocked row opens it; the open row renders
   its body (VD4): `connect` → `YourRepos`; `read` → `CodeChangedBanner` + `ProductPartsTree`;
   `answer` → `ProductQuestions` (with the one `RerunUnderstanding`); `review` → `ArchitectureDescription`;
   `signoff` → the profile sign-off link, the ask-for-sign-off action, and the waiting-on text. A blocked
   row is not openable and is announced as such to assistive tech (`aria-disabled`). Rows are buttons or
   have `aria-expanded`; keyboard alone can open each step.
5. **More about your product.** One `<details>` after step 5 containing `ImportPanel`,
   `ConnectionsBetweenParts`, `BenchmarkPanel`, `ProductVisionLinks`, unchanged.
6. **Skip the parts tree (VD13).** In `ProductPartsTree`, before the *Filter by folder path…* box, a
   **Skip the parts tree** link: visually hidden until focused (reuse an existing visually-hidden /
   skip-link class in `index.css` if one exists; otherwise one small class), visible on focus. Activating
   it moves keyboard focus to the element right after the tree — step 3's row — which gets
   `tabIndex={-1}` if it is not already focusable (Review Note 9). Do not change the filter box, the row
   controls or react-arborist's own keyboard handling.
7. **Product name and rename (VD15).** Above the step list, show `profile.name`. For an admin (`identity.role === "admin"`),
   a **Rename** button opens an inline labelled text field with *Save* / *Cancel*; *Save* calls a new
   `renameProduct(productId, name)` in `api.ts` (session A's `PATCH /api/products/{product_id}`), updates the
   page's `profile` state on success, and shows the error beside the field on failure. Empty/whitespace →
   *Save* disabled. A member sees the name only. Do not edit `OrgSection.tsx`.
8. **Page-level errors** (`actionError`, `profileError`, the "couldn't load everything" line) stay above the
   list.
9. **Docs.** `map/05-surface-map.md` Product rows (page order, five steps, More section, the skip link, the product name + rename). Any Product help
   section that describes the four stages — edit its source, regenerate with
   `uv run python scripts/render_help_docs.py --write`, then `--check` (never hand-edit the generated file).

## Evaluation Criteria

| # | Criterion | Signal |
|---|---|---|
| 1 | Five steps, right labels | Screenshot of the list showing the five VD1 labels in order, each with icon + state word. |
| 2 | `blocked` means missing inputs | Scratch org with one connected, unread repo: `answer`, `review`, `signoff` show **blocked**; screenshot. Then with a read repo and a drafted section but open questions: `answer` **in progress** and `review` **openable** (not blocked); screenshot (Review Note 6). |
| 3 | Open step is the first unfinished one | For the two states in criterion 2, the open row is `read`, then `answer`. Screenshot or DOM `aria-expanded` values pasted. |
| 4 | Every existing card lives in exactly one place | `grep -n "<YourRepos\|<ProductPartsTree\|<ProductQuestions\|<ArchitectureDescription\|<ImportPanel\|<ConnectionsBetweenParts\|<BenchmarkPanel\|<ProductVisionLinks\|<StageStrip\|<RerunUnderstanding" src/pages/Product.tsx` — each component rendered once (paste). |
| 5 | More section collapsed by default | Screenshot with it closed; one with it open showing the four panels. |
| 6 | One re-run control | On a page where step 3 is open: exactly **1** *Re-run understanding* button in the DOM (count pasted). Clicking it still polls the job (U4 VD11) — network log of `POST …/understand` then `GET /api/jobs/{id}`. |
| 7 | Steps 1–3 behaviour kept | Abort `/questions` → step 3 body renders the error, not "No open questions."; abort one `…/onboarding` → step 2 shows **failed** with *Try again*. Paste text checks (as the Step 1 entry did). |
| 8 | Keyboard | Written-out sequence: Tab to step 3's row, Enter opens it, Tab reaches the first answer control; a blocked row does not open on Enter. |
| 9 | Derivation still pure | `grep -n "fetch\|import .*api" src/pages/understanding.ts` shows no fetch and no API-function import (type imports only). |
| 10 | No backend moved | `git diff --stat` for the session contains no `.py` file. Paste it. |
| 11 | Skip link works | Written-out keyboard sequence with step 2 open: Tab once from step 2's row → focus is on **Skip the parts tree** and it is visible (screenshot); Enter → `document.activeElement` is step 3's row (paste its text/`aria-expanded`), not a tree row. With no focus on it, the link is not visible (screenshot). |
| 12 | Rename from Product | As admin: Rename → type *VyomGrid* → Save → network `PATCH /api/products/{id}` `200`; the page heading and the parts tree root both read *VyomGrid* without a reload (screenshot). Settings → Org still shows the old org name (screenshot). As a member: no Rename button (DOM count 0). |
| 13 | Build | `npx tsc --noEmit` exit 0; `npm run build` exit 0. `vitest` **owed by the user**. |

## Close the loop

One dated entry in `docs/status/phase-b-implementation-log.md` naming stream `frontend-ux`, Steps done,
each criterion's signal, test counts owed by the user, files touched, `map/05` rows edited, and that
session C starts next. Every section the `docs_sync` hook names. `spec_status_rollup.py --check` exit 0.
Leave the Status line at `decisions-closed`. Do not start tasks/03. K7, K8, N18.
