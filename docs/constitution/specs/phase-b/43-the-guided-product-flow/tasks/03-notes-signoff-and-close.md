# U5 · tasks/03 — The note box, the out-of-date signal, inline sign-off; the spec closes

**Session C.** Stream `frontend-ux`. **SPA only** — it consumes session A's two routes and the existing
approval routes; no backend file, no migration. Files: `api.ts`, `types.ts` (if the note row needs a
type), `pages/Product.tsx`. Closes the spec. Sessions A and B must be closed in the implementation log
with their criteria verified; if not, stop and say so.

## ⚠️ Before you start

- Read [ADR 0145](../../../../../decisions/0145-product-is-one-five-step-guided-flow-a-derived-section-is-changed-by-a-note-the-model-reads.md)
  §2–§4, [ADR 0144](../../../../../decisions/0144-a-derived-baseline-section-cannot-be-hand-overwritten-only-re-derived-or-instructed.md),
  the spec's VD6, VD9, VD11, VD12 and Review Notes 5 and 7, and session A's log entry for the routes'
  actual response shapes.
- **Closed, not choices:** the note box appears on §01, §03, §12 **only** — never §05/§11, never in
  `VisionSections.tsx`, never product-wide. Notes do not redraft by themselves; the admin's existing
  *Re-run understanding* does. Approve is the existing sign-off; **Send back** is the existing reject,
  and the server already withdraws the section's notes (session A) — the SPA does **not** call withdraw
  after a reject. The old wording is **not** restored and no copy may say it is. `Approvals.tsx` is not
  edited. No proposal state, no text history, no new approval type — if a criterion seems to need one,
  stop and say so.
- Read before editing: `api.ts` `fetchProductQuestions` (~486 — it always sends `?status=`; the notes
  list needs every status), `approveApproval` / `rejectApproval` (~836/~866), `openSectionRatification`
  (~666); `Product.tsx` `ArchitectureDescription` / `SectionTextPanel` (~87–220) and session B's step 4/5
  bodies; `Approvals.tsx`'s `section_ratification` card only to copy its reason-required behaviour.
- Do **not** run `vitest` or `pytest` — the user runs tests later.

## Steps

1. **API.** `fetchProductQuestions(productId, status?: string | null)` omits the query parameter when
   `status` is `null` (the default stays `"open"` so existing callers are unchanged). Add
   `createProductNote(productId, arc42Section, text)` and `withdrawProductNote(productId, noteId)` for
   session A's routes.
2. **Load.** `Product()` loads all questions once (`status: null`) alongside the open list it already
   loads, in `reloadJourney`, with its own error state (D1 pattern). Notes = rows with
   `moment === "note"`, grouped by `evidence` (`arc42_section:NN`), active = `status === "answered"`.
3. **Step 4 — notes (VD6).** Under §01, §03, §12 in `ArchitectureDescription`: the section's active notes
   (text, who, when, **Withdraw**), and **Suggest a change** — a labelled textarea (1–2000 chars, trimmed,
   counter), *Save note*; errors render in that section's own row. Under §05: *"Changes when you
   re-label parts in step 2."* Under §11: *"Changes when a repository gains an incident write-up."*
   After saving or withdrawing, reload the journey.
4. **Step 4 — out of date (VD9).** When the newest `answered_at` over all question rows with status
   `answered` or `dismissed` is later than `runtimeConfig.last_understood_at`: *"Your draft is older than
   your latest answers or notes."* plus the **same** `RerunUnderstanding` element for an admin (Review
   Note 7), or *"An admin can redraft it."* for a member. The `review` step is not `done` while this
   holds — feed the same boolean into `understanding.ts` (still pure).
5. **Step 5 — inline sign-off (VD11).** For each open `section_ratification` whose section belongs to
   this product: section label, *Read it* (opens step 4 at that section), **Sign it off** →
   `approveApproval(id)`, **Send back** → reason textarea (required, as the Inbox) → `rejectApproval(id, reason)`.
   A person the server refuses sees the server's message; show *"Waiting for sign-off by …"* instead of
   the buttons where the page already knows the assignee is someone else. A stale-on-arrival refusal
   (ADR 0047) shows the message and **Ask again** (`openSectionRatification`) — never a silent retry
   (Review Note 5). Sections with no open request keep **Ask for sign-off**.
6. **Copy after send-back (VD12).** If that section had active notes before the reject: *"Sent back. Your
   note on this section was withdrawn — redraft to get a version without it."* plus re-run for an admin.
   Otherwise: *"Sent back."*
7. **Docs and close.** `map/05` Product rows (note box, inline sign-off, notes read). Product help section
   source for "suggest a change" and step 5 → `render_help_docs.py --write` then `--check`.
   `docs/status/backend-ui.md` Product section. Flip the spec Status line to
   `` `built` · <date> · unit U5 · tests owed by the user · sessions A–C built ``, then
   `uv run python scripts/spec_status_rollup.py --write` and `--check`.

## Evaluation Criteria

Local run (scratch SQLite, dummy OIDC, minted cookie — the Step 1 recipe in `docs/status/frontend-ux.md`),
seeded with a product that has derived §01/§03/§05/§11/§12 rows.

| # | Criterion | Signal |
|---|---|---|
| 1 | Box only where it steers | DOM count of *Suggest a change* textareas in step 4 = **3**, next to §01, §03, §12; §05 and §11 show their sentences. Screenshot. `grep -n "Suggest a change" src/pages/VisionSections.tsx` → nothing. |
| 2 | Saving a note | Save one on §01 → network `POST /api/products/{id}/notes` `201`; the note appears under §01 with Withdraw; `GET …/questions?status=open` in the same log does not include it. |
| 3 | Validation | Empty / whitespace note → *Save note* disabled or an inline message, no request sent; 2001 chars blocked by the counter. |
| 4 | Withdraw | Click Withdraw → `POST …/notes/{id}/withdraw` `200`; note gone from the list. |
| 5 | Out-of-date signal | After criterion 2, step 4 shows the out-of-date sentence and `review` is **not** done; after a successful re-run (or `last_understood_at` set later in the scratch DB) it disappears. Screenshots. If no model credentials are available locally, use the DB timestamp route and say so. |
| 6 | One re-run control | While step 4 shows the signal, exactly **1** *Re-run understanding* in the DOM. Count pasted. |
| 7 | Inline sign | Open a gate on §01, sign it from step 5 → `POST /api/approvals/{id}/approve` `200`; the section shows signed and `signoff`'s state updates. |
| 8 | Send back withdraws, copy is honest | With an active note on §03, open a gate, *Send back* with a reason → `POST …/reject`; the §03 note list is empty after reload; the VD12 sentence is shown; `grep -n "restor" src/pages/Product.tsx` finds no claim the old text is restored. |
| 9 | Reason required | *Send back* with an empty reason sends no request. |
| 10 | Stale-on-arrival | Open a gate, bump the section `version` in the scratch DB, click *Sign it off* → the server's refusal is shown with **Ask again**; clicking it opens a fresh gate. Screenshot. |
| 11 | Inbox untouched | `git diff --stat` shows no change to `src/pages/Approvals.tsx` and no `.py` file. Paste it. |
| 12 | Build, help, status | `npx tsc --noEmit` exit 0; `npm run build` exit 0; `render_help_docs.py --check` exit 0; `spec_status_rollup.py --check` exit 0 after the flip. `vitest` and `pytest` **owed by the user**. |

## Close the loop

Spec Status → `built`; one dated entry in `docs/status/phase-b-implementation-log.md` naming stream
`frontend-ux`, every criterion's signal, what could not be verified (Postgres; a real model redraft if no
credentials), test counts owed by the user, files touched, docs reconciled. Every section the `docs_sync`
hook names. Name plainly that this surface still has no tests and they were deferred by the user. K7, K8,
N18.
