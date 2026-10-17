# Task 02 — The tree of pages under their code folders, with the files each page links

**Spec:** [phase-b/100](../spec-plan.md) · VD6–VD11, VD13 · session A · no migration · SPA only
**Contract:** C2, C6, C7, C8, C9, C10, C13 · acceptance A4, A5, A6

## ⚠️ Before you start

- Task 01's criteria are verified and logged.
- Read the spec's **Review Notes** 1–3; they are the three ways this tree passes a count and is still wrong.
- Read `pages/product/PartsTree.tsx` for how `react-arborist` is used here (row height, one-line rows,
  `title` for the full name). Use the same library and the same row style. No new dependency.
- The tree shape is closed (ADR 0270, VD7–VD9): rows exist only for pages and for the one **Workflows**
  group; a folder with no page never gets a row; file rows sit only under the folder page that links them.

## Steps

1. In `RepoDocs.tsx`, write one pure function that takes the repo's page list and the folder pages read so
   far and returns the tree's nodes, following VD7 (top order), VD8 (nearest-ancestor parent, joined labels),
   VD9 (file rows: distinct `target_path` of `file` links, not `repo-docs:`) and VD11 (worst link status).
   Every page of the list becomes exactly one node.
2. On picking a repo with pages, read every `folder` page in parallel (VD6) into a map kept for the visit;
   `PageView` uses the map entry when it has one.
3. Replace task 01's flat list with a `react-arborist` `Tree` over those nodes: selecting a page row writes
   `page` (VD4); the Workflows row only opens and closes; a file row is an `<a>` from `fileHref` with
   `target="_blank" rel="noopener noreferrer"` on GitHub, plain text otherwise (VD10). Rows on the path to
   the selected page start open; all others closed. Page rows show "Out of date" / "Failed"; file rows show
   "Out of date" / "Not linked to a file" (VD11).
4. Widen the grid to `md:grid-cols-[18rem_minmax(0,1fr)]` (VD13).
5. Delete `SECTIONS` and `PageButton` if nothing uses them any more.
6. `npx tsc --noEmit` and `npm run build`.

## Evaluation Criteria

Data: the scratch copy of the production snapshot from task 01 (personalAgent `e5f6cc06…`, 31 pages, all at
`79971d7`; agentWhatsAppInterface `8e67a085…`, 10 pages, at `5044fee`). "Expand all" = open every row
in Playwright before counting.

1. `npx tsc --noEmit` exits 0; `npm run build` exits 0.
2. **(A4)** personalAgent, expand all: the page rows number 31, each `page_key` of
   `select page_key from repo_docs_pages where repo_connection_id='e5f6cc06-24e2-4c6e-8d6b-10de05d89f8d'`
   reached exactly once (assert by clicking each row and reading `?page=`). The top-level rows, in order:
   `Profile` (only if the repo has a profile), `Overview`, `Entry points`, `Contracts`, `Workflows`,
   `Decisions`, `android`, `backend`, `deploy`, `docs`. `Workflows` has 7 children; `Decisions` has 1.
   These 4 rows exist with exactly these labels: `src/main` and `src/test/java/com/personalagent/collect`
   (under `app` under `android`), `java/com/personalagent` and `res/xml` (under `src/main`). No row is
   labelled `src`, `java`, `com` or `res`.
3. **(A5)** For each repo, the number of file rows (expand all) equals the output of
   `sqlite3 <scratchpad>/c13.db "select count(*) from (select distinct p.page_key, l.target_path from repo_docs_links l join repo_docs_pages p on <the link→page join> where p.repo_connection_id='<id>' and p.kind='folder' and l.target_kind='file' and l.target_path not like 'repo-docs:%')"`
   (write the join from `0068_repo_docs.py`; record the query and both numbers). On personalAgent,
   expanding `app` under `android` shows a `build.gradle.kts` row whose link is
   `https://github.com/<owner>/personalAgent/blob/79971d7<…>/android/app/build.gradle.kts` with
   `target="_blank"`; clicking it opens a new tab and the right pane does not change. agentWhatsAppInterface
   shows 10 page rows; top level `Overview`, `Entry points`, `Contracts`, `Workflows` (3), `app`, `deploy`,
   `docs`, `tests`; no `Decisions` row.
4. **(A6)** After `update repo_docs_pages set status='stale' where page_key='folders/backend/app' and repo_connection_id='e5f6…'`
   and setting one `file` link of `folders/android/app` to `status='stale'`, a reload shows "Out of date" on
   the `app` row under `backend` and on that file row, and nowhere else. Restore both rows after.
5. With the Repo docs tab open on personalAgent, the browser's network log shows exactly 19 reads of
   `…/repo-docs/pages/folders/…` after picking the repo and none repeated on clicking between folder pages.
6. Phone width (390 px): the tree sits above the page; no horizontal page scroll.

Log each criterion with its signal before task 03 starts.
