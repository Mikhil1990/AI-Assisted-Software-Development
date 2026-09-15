# U3 · tasks/05 — Product page: parts tree and "Questions for you"

**Session E.** Stream `frontend-ux`. No migration. Closes the spec (flip the Status line to `built`).

## ⚠️ Before you start

- Read ADR 0140 §5, ADR 0141 §1, ADR 0138, the spec's VD14 and Review Notes 1, 2 and 7.
- **Closed:** no questionnaire rows on Product; the tree is labels only (one select per node with the four
  roles, plus "no label"); questions are cards with radio options + Other + I don't know + Dismiss; one
  Product vision link. The strip keeps its four stages.
- Read before editing: `pages/Product.tsx` (whole), `pages/Settings/ProductProfilePanel.tsx` and
  `ProfileQuestion.tsx` (being removed from Product), `understanding.ts`, `api.ts`, `index.css` (the
  `.profile-*` and `.stage-*` blocks), and the journey payload shape from tasks/01–04. Record
  `npx vitest run` before the first edit.

## Steps

1. `api.ts`: `fetchProductQuestions(productId)`, `answerProductQuestion(productId, qid, body)`,
   `startUnderstanding(productId)`; journey types gain `repos`, `last_understood_at`,
   `code_changed_since_understood`.
2. **"Your repos" line** (VD2): "*read* of *declared* repositories read" + link "Manage in Settings" while
   `!all_read`; while `!all_read` the questions and tree sections render one plain sentence instead
   ("Questions start once every repository is read.").
3. **Banner** when `code_changed_since_understood`: "Code changed since we last understood your product."
   + admin button **Re-run understanding** (members see "An admin can re-run this.").
4. **Parts tree** component (`ProductPartsTree`): product root → one node per connection (URL shortened to
   `owner/name`) → folders from `onboarding_state.steps.map_built.folders` (depth-2 collapsed under depth-1).
   Each node shows its label chip from `parts` (AI suggestion styled as "suggested", person-set as plain)
   and a small select to change it; a whole-repo label is the repo node's select. Saving posts the full
   `parts` value via the existing profile-answer call (`produced_by: "interview"`). Confirm-all-suggestions
   button per repo. Keyboard accessible (`<details>`/`<summary>` or `role="tree"` with arrow keys — pick
   one, native preferred). Repo not yet read → "not read yet".
5. **Questions for you** (`ProductQuestions`): open questions newest-moment-first (`new_repo`, `cross_repo`,
   `repo`), each a card: sentence, radio options, "Other" text, **Save**, links *I don't know* · *Dismiss*,
   and a muted "from: *repo names*" line. After save, refetch questions + journey (stage may advance).
   Empty state: "No open questions."
6. Remove from Product: `ProductProfilePanel` mount and the *Parts of your product* block list. Keep the seams
   list. If `ProductProfilePanel.tsx`/`ProfileQuestion.tsx` have no other importer, delete them and their CSS
   (`grep` first); Settings must not re-mount them.
7. `ProductVisionLinks` → exactly one link (ADR 0138); check off that backlog item.
8. Help copy: update the Product help page sections that describe the profile rows.
9. Close the spec: Status line → `built · <date>`, implementation log entry, `map/05` Product surface rows,
   `docs/status/backend-ui.md` Product section.

## Evaluation Criteria

| # | Criterion | Signal |
|---|---|---|
| 1 | No questionnaire rows on Product | `grep -n "ProductProfilePanel\|ProfileQuestion" src/pages/Product.tsx` → no output; screenshot |
| 2 | Tree renders both shapes | local fixtures: one repo with `web/`, `api/`, `db/` labelled → 3 labelled folder nodes; three repos each whole-repo labelled → 3 labelled repo nodes (two screenshots) |
| 3 | Label change is an answer, not a read | network: changing a label → one `POST /api/profile/answers` with `field_key: "parts"`; no job enqueued (`GET` jobs before/after) |
| 4 | Suggestions never count until confirmed | fresh AI-labelled repo: completeness `parts` not answered; after Confirm-all → answered (JSON before/after) |
| 5 | Questions answer + advance | answer the last open question on a fixture where facts and sections are done → strip shows *Confirmed by your team* (screenshot + journey JSON) |
| 6 | Gated until all read | fixture with `all_read:false` → tree/questions show the one sentence (screenshot) |
| 7 | Banner + member view | `code_changed_since_understood:true` → banner; admin sees the button, member sees the sentence (two screenshots) |
| 8 | One vision link | with 3 repos, `document.querySelectorAll` count of vision links on Product → 1 |
| 9 | Accessible tree | keyboard only: tab into tree, expand a repo, change a label (short note of the key sequence) |
| 10 | Build + tests | `npx tsc --noEmit` exit 0, `npm run build` exit 0, `npx vitest run` count ≥ baseline; `uv run python scripts/spec_status_rollup.py --check` exit 0 after the Status flip |
