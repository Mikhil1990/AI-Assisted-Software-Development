# U4 · tasks/02 — The tree: `react-arborist`, per-node confirm, an honest empty state, ungated

**Session B.** Stream `frontend-ux`. **No migration.** One component (`ProductPartsTree` in
`Product.tsx`), one dependency, one copy change. No backend file is edited in this session.

Session A must be closed in the phase-b implementation log with its criteria verified. If it is not,
stop and say so.

## ⚠️ Before you start

- Read [ADR 0142](../../../../../decisions/0142-the-parts-tree-is-a-real-tree-breadth-first-folders-to-depth-3-per-node-confirmation-and-an-honest-empty-state.md)
  §2–§5, the spec's VD5–VD10, and Review Notes 2, 3, 5, 6, 7, 8 and 9.
- **Closed, not choices:** `react-arborist`, pinned exact; per-node confirm (the whole-tree "Confirm
  suggested labels" button is **removed**); one answer row and one POST per save; absent `folders`
  and `folders: []` reach different copy; `all_read` stops gating the **tree** and keeps gating the
  **questions**; `repos_readiness` and Settings are not edited.
- Read before editing: `pages/Product.tsx` whole (the `ProductPartsTree` component is lines ~355–527
  today, plus its `parsePartItems` / `nodeKey` / `PartLabel` helpers and the call site in the page
  body), `types.ts` (`ProductFolder`, `OnboardingChecklist`, `ProfileAnswer`), `index.css` (the
  `.parts-*` block), and `react-arborist`'s row-renderer API.
- Agree with the user at the start where screenshots come from: a local run, or app.vyomgrid.com
  after a deploy (a deploy needs their yes — K8).
- Do **not** run `vitest`. The user runs and verifies it.

## Steps

1. **Add the dependency.** `react-arborist` in `agent_monitoring/frontend/package.json`
   `dependencies`, **exact version, no caret**. Install and commit the lockfile change in the working
   tree (no git commit — K8).
2. **Build the node list.** From each connection's `checklist.steps.map_built.folders`, build the
   nested node shape `react-arborist` wants: product root → one node per connection (`owner/name` via
   the existing `repoLabel`) → folders nested by path. Nest by splitting on `/` — **do not** filter on
   `depth === 1` / `depth === 2`; the report is now three levels deep and the component must not
   re-impose a cap of its own (Review Note 4's sibling defect).
3. **Row renderer.** Each row: the indent/chevron `react-arborist` provides, the folder name, and the
   existing `PartLabel` select inline (four roles + "no label"). Keep `setRole`'s behaviour — it posts
   the whole `parts` value through the existing profile-answer call — and have it write
   `produced_by: "human"` on the item it changes, leaving every other item's `produced_by` alone.
4. **Per-node confirm** (VD5). A row whose item is `produced_by: "auto"` (or has no `produced_by` —
   read as `auto`) renders as a suggestion, with its own small **Confirm** control. Confirming rewrites
   that one item as `"human"` and posts the whole value. **Delete** the `repoHasSuggestion` /
   "Confirm suggested labels" block and the tree-wide `const suggested = partsAnswer?.produced_by === "auto"`.
5. **The three empty states** (VD6), decided from the raw checklist — read
   `checklist?.steps?.map_built` and branch on whether `folders` is **absent** vs `[]`. Do **not**
   write `?? []` at the top and branch on length (Review Note 5):
   - absent → "We haven't captured this repository's folders yet." + a **Re-read this repository**
     link to Settings' *Reached and read* row;
   - `[]` → "This repository has no sub-folders to label — label the whole repository above.";
   - non-empty → the tree.
   A connection with no successful read keeps its existing "not read yet" leaf.
6. **Ungate** (VD7). Remove the `if (!allRead) return …` early return from `ProductPartsTree` only.
   The questions section keeps its `all_read` gate exactly as it is. The `allRead` prop is either
   dropped from the component or left unused-and-removed — do not leave a dead prop.
7. **Chrome** (VD9): **Expand all** / **Collapse all** buttons, a **filter box** on folder path
   (`react-arborist`'s `searchTerm` — matching nodes stay visible with their ancestors), and a header
   line per repository: "*N* folders · *D* levels". When `folders_truncated` is true, add "showing the
   first 800 of *N* folders" using `folders_total` (VD2).
8. **Copy** (VD10): replace the section hint with — "Labels tell us which part of your product each
   folder is — they scope how your architecture description and product understanding are written.
   They never change what we read: the whole repository is always read."
9. **`types.ts`**: `OnboardingChecklist`'s `map_built` gains `folders_truncated?: boolean` and
   `folders_total?: number`; the `parts` item type gains `produced_by?: "auto" | "human"`.
10. Help copy: if the Product help page describes the parts tree, update it and regenerate with
    `uv run python scripts/render_help_docs.py --write` then `--check` — never hand-edit
    `helpContent.generated.ts`.

## Evaluation Criteria

| # | Criterion | Signal |
|---|---|---|
| 1 | Three levels render | Fixture repo with `apps/web/src`, `apps/api/src`, `packages/shared/lib` → all three are visible and each has its own role select. **Screenshot**, plus a note of the click path to reach `apps/web/src`. |
| 2 | It reads as a tree | Screenshot showing indent guides/chevrons, Expand all / Collapse all, the filter box, and the "*N* folders · *D* levels" header. |
| 3 | Filter works and keeps ancestors | Type `src` → `apps/web/src` and `apps/api/src` visible with their parents; `packages` hidden. Screenshot. |
| 4 | Per-node confirm is per node | Fixture with 3 `auto` items. Confirm one → **network log** shows one `POST /api/profile/answers` with `field_key: "parts"`; the posted body has exactly one item `produced_by: "human"` and two still `"auto"`. Paste the request body. |
| 5 | Whole-tree confirm is gone | `grep -n "Confirm suggested labels\|repoHasSuggestion" src/pages/Product.tsx` → no output. |
| 6 | Still one answer row, one POST | The same network log shows exactly **one** POST per confirm and per label change, and no job enqueued (`GET` jobs before/after). (Review Note 2.) |
| 7 | Completeness unchanged | A tree of all-`auto` items → completeness reports `parts` not answered; after confirming every node → answered. JSON before/after. (Review Note 1.) |
| 8 | Absent vs empty | Two fixtures: `map_built` with **no** `folders` key → the "haven't captured" copy + a working Re-read link; `folders: []` → the "no sub-folders" copy. **Two screenshots.** |
| 9 | No early `?? []` | `grep -n "folders ?? \[\]\|folders \|\| \[\]" src/pages/Product.tsx` → either no output, or every hit is provably after the absent/empty branch. Paste the grep and the surrounding lines. |
| 10 | Ungated, and questions still gated | Fixture `all_read: false` with one read repo → the **tree renders** with that repo's folders, and the questions section still shows its one gating sentence. Screenshot of both on one page. |
| 11 | Truncation shown | Fixture with `folders_truncated: true`, `folders_total: 1240` → "showing the first 800 of 1240 folders". Screenshot. |
| 12 | Keyboard only | Tab into the tree, expand a repository, move to a folder, change its label, confirm a suggestion — all without a mouse. Write out the key sequence. (U3 `tasks/05` criterion 9 must not regress.) |
| 13 | Dependency pinned | `grep -n "react-arborist" package.json` shows an exact version, no `^` or `~`. |
| 14 | Nothing out of scope moved | `git diff --stat` lists only `pages/Product.tsx`, `types.ts`, `index.css`, `package.json`, the lockfile and docs. `repos_readiness`, `ReposSection.tsx` and every backend file are absent. Paste it. |
| 15 | U3 does not regress | On one page: the stage strip, the questions queue, the code-changed banner and exactly one vision link all still render. Screenshot. |
| 16 | Build + tests | `npx tsc --noEmit` exit 0, `npm run build` exit 0. `npx vitest run` — **owed by the user**. Name any existing assertion about the old tree that you updated. |

## Close the loop

One dated entry in `docs/status/phase-b-implementation-log.md` naming stream `frontend-ux` **and the
new dependency** (Review Note 8); `map/05` Product surface rows; `docs/status/backend-ui.md`'s
Product section; every section the `docs_sync` hook names;
`uv run python scripts/spec_status_rollup.py --check` exit 0. Do not start `tasks/03`. K7, K8, N18.
