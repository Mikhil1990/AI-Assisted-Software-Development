# Contract — request 13

Written by the decider ([brief](../decider.md)) from request.md + statements.md + evidence.md only.
One page. The writer expands it into ADRs, specs and task files and never re-decides it; a gap or
conflict goes back to the decider.

**Date:** 2026-10-18 · **Statements covered:** #1–#12 (all dispositioned in statements.md)

## Decisions

| # | Decision | Why | Rejected alternative | Weight |
|---|---|---|---|---|
| C1 | Product gains a **Repo docs** tab, placed after Repositories. It holds a repo dropdown, the tree on the left and the selected page on the right. The **Repo docs** button on each repo card stays and opens this tab with that repo picked; the reader inside the card is removed. One reader, one place. | #1, #4, #5; evidence A1, D17 (moves VD13's placement) | Keep the card reader as well (two readers drift); card only (#4 asks for a tab) | ADR 0270 |
| C2 | The tree is **derived in the web app** from data that exists: pages sit under the code folder they describe; under each folder page, the source files it links to show as links. No source text is stored, no server field, no new route, no migration. | #3; evidence B7, B10, D16 (K3 not hit) | A pages-only tree (option 1); a real file tree with stored file text (option 3, needs new storage, ADR 0149) | ADR 0270 |
| C3 | The dropdown lists **every** connected repo, newest first, labelled `owner/name`. A repo with no pages carries its state in the label: "not read yet", "reading", "read failed", or "no repo docs yet" (read before repo docs existed). Picking it shows today's sentence on the right. | #6; evidence A3, C11, C14 | Hide repos with no pages (a repo seems to be missing) | VD |
| C4 | The address holds the tab, repo and page: `?tab=repo-docs&repo=<connection id>&page=<page key>`. A reload keeps them; a tab switch drops them (today's `openTab`). | #7; evidence C15 | Tab only (a shared link lands elsewhere) | VD |
| C5 | Defaults: no or unknown `repo` → the first repo in the list; no or unknown `page` → Overview, else Profile, else the first page. Picking another repo resets the page to that default. | evidence A2 (today's default) | — | VD |
| C6 | Tree order from the top: Profile (when present, editable as today), Overview, Entry points, Contracts (any `contracts/<slug>` pages under it), a **Workflows** group of the workflow pages (a group row, no page of its own), Decisions (its `decisions/request-<id>` pages under it), then the code folders A to Z. A group or page row with no pages is not shown. | #9; evidence B8 | All 12 loose pages as one flat list | VD |
| C7 | A folder page sits under its **nearest ancestor folder page**; its row label is the rest of its path (`src/main`, `java/com/personalagent`). Folders with no page get no row. A folder page with no ancestor page sits at the top level, labelled with its full path. | #10; evidence B9 (4 cases in personalAgent) | Every folder its own row, greyed when empty (up to 7 clicks) | VD |
| C8 | Under each **folder page**, one row per distinct file path that page links to (`target_kind = file`), even outside its folder; the same file may show under several pages. Loose pages list no files. Class, name and route links stay as chips in the page text, as today. Cross-repo links (`repo-docs:`) are not file rows. | #11, #12; evidence B7 | Each file once at its real path; files under loose pages too; class/name/route rows | VD |
| C9 | A file row on a GitHub repo opens `<repo>/blob/<page commit>/<path>` in a new tab; the right pane does not change. On another provider the row is plain text with the path; nothing opens. The "another repository's docs" chip stays a label. | #3, #8; evidence A2 (`fileHref`) | Open the cross-repo page (#8 picked the label) | VD |
| C10 | Marks: a page row shows "Out of date" (`stale`) or "Failed" (`failed`); a file row shows "Out of date" (link `stale`) or "Not linked to a file" (link `unverified`). The right pane keeps today's page badges and "Written from commit `abc1234`", and the tab shows the repo's "Read <time>". No "main is now …" line. | evidence C11, C13 (no head commit known) | "main is now Y" (needs a new read of the repo) | VD |
| C11 | Every org member sees the tab; nothing is admin-gated. Only the Profile is editable, through its existing editor. | ADR 0045; VD13 | An admin-only tab | VD |
| C12 | Loading: on tab open, the page list of every repo (no bodies) is read once, giving each repo's state. On picking a repo, every folder page of it is read once, in parallel, and kept for the visit; their file links fill the tree. | evidence A4 (list route has no links) | Read a folder page only when its row opens (rows show an arrow before anyone knows it has files); a new server field (K3-adjacent contract change) | VD |
| C13 | The tree uses `react-arborist` (installed, the parts tree's library); the dropdown is a native select. No new dependency, no search box. | evidence A5; ponytail rule | A new tree or select library; a search box for ≤ 31 pages | VD |
| C14 | No new tests (K7). Proof: `npx tsc --noEmit` 0, `npm run build` 0, the help and rollup checks 0, and a browser walk on a local stack with a copy of the production snapshot. | K7; evidence A20 | — | VD |
| C15 | One Mode B session, three task files, SPA and docs only, no migration. | CLAUDE.md §2 | — | VD |

## Steps and acceptance criteria

Data for A2–A6: a local copy of the production snapshot (`scripts/proddb.py --keep-db`), personalAgent 31 pages, agentWhatsAppInterface 10 pages (evidence B8).

| Step (spec/task) | Moves the scenario how | # | Acceptance — what must be true | Proven by (command / demo) |
|---|---|---|---|---|
| phase-b/100 tasks/01 | "I open Product, pick a repo" | A1 | Product shows 7 tabs, "Repo docs" after "Repositories"; the dropdown lists both repos, newest first, as `owner/name`; picking one changes `?repo=`; a repo card's **Repo docs** button lands on `?tab=repo-docs&repo=<that id>` and no reader opens inside the card | Playwright, local stack |
| tasks/01 | a never-read repo | A2 | A connection with no read shows "— not read yet" in the dropdown and "Repo docs appear after this repository is read" on the right | Playwright, scratch connection |
| tasks/01 | "the file I click shows on the right" | A3 | Selecting a page sets `?page=`; a reload shows the same repo and page; a member who is not an admin sees the same tab | Playwright, two cookies |
| tasks/02 | "see its repo docs as a file tree on the left" | A4 | personalAgent: every one of the 31 pages appears exactly once; the top rows read Overview, Entry points, Contracts, Workflows (7 under it), Decisions (1 under it), android, backend, deploy, docs; the 4 joined rows are labelled `src/main`, `java/com/personalagent`, `res/xml`, `src/test/java/com/personalagent/collect` | Playwright, expand all, count rows |
| tasks/02 | linked source files | A5 | The file rows under folder pages equal the SQL count of distinct (folder page, file path) pairs with `target_kind = 'file'` on the same DB, per repo; a file row opens `github.com/…/blob/79971d7…/<path>` in a new tab; agentWhatsAppInterface shows 10 pages with no joined rows | Playwright + `sqlite3` on the scratch DB |
| tasks/02 | marks | A6 | Setting one page to `stale` and one link to `stale` in the scratch DB shows "Out of date" on that page row and that file row | Playwright, scratch DB edit |
| tasks/03 | the docs say what is true | A7 | Help says "seven tabs" with a Repo docs bullet; `render_help_docs.py --check` 0; `map/01` F23 and `map/05` name the tab; VD13 carries a dated note; `spec_status_rollup.py --check` 0 | the commands |
| tasks/03 | the scenario | A8 | The owner walks request 13's Walk on app.vyomgrid.com after a deploy the owner asks for | owner demo |

## Out of scope

- Showing source code text in the app (option 3, #3): no stored text, ADR 0149.
- Telling whether `main` moved past the docs' commit: needs a new read; a candidate unit if wanted.
- A clickable cross-repo chip (#8 picked the label).
- Live refresh of the tree while it is open: not asked; the tab re-reads on open.
