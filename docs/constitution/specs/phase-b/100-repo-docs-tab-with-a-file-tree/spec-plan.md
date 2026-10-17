# Spec Plan: The Repo docs tab, with a file tree

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **U59** — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Governing ADRs:** [0270](../../../../decisions/0270-repo-docs-are-read-in-their-own-product-tab-as-a-tree-of-pages-under-their-code-folders.md) (the tab, one reader, the tree shape, no new data) ·
[0045](../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) (every member reads) ·
[0164](../../../../decisions/0164-the-product-pages-layout-is-no-longer-pinned-to-a-vertical-step-list.md) (Product's views live in `?tab=`) ·
[0142](../../../../decisions/0142-the-parts-tree-is-a-real-tree-breadth-first-folders-to-depth-3-per-node-confirmation-and-an-honest-empty-state.md) (the parts tree's library, `react-arborist`) ·
[0162](../../../../decisions/0162-the-ui-explains-itself-content-first-one-primary-action-no-text-doing-the-layouts-job.md) (the UI explains itself).
**Status:** `partial` · 2026-10-18 · unit U59 · decisions closed 2026-10-18 (read-back of request 13 #1–#13 ✓ 2026-10-18) · all three task files built in session A, uncommitted, no migration, no new test; every criterion of tasks/01 and tasks/02 and A7 verified on a local stack (production snapshot copy, real `uvicorn`, Playwright). **Open:** the owner's demo (`tasks/03` criterion 3 / A8, waits for a deploy the owner asks for). **Not verified:** a non-GitHub repo in production (checked only by a temporary edit on the local copy), Postgres (no store change), the live site. Also fixed: opening a `decisions` page blanked the app (those pages are stored with no commit)
**Request:** [13-repo-docs-file-tree-in-product-tab](../../../requests/13-repo-docs-file-tree-in-product-tab/request.md)
**Stream:** `frontend-ux`.
**Evidence:** [request 13 evidence.md](../../../requests/13-repo-docs-file-tree-in-product-tab/evidence.md) · **Contract:** [contract.md](../../../requests/13-repo-docs-file-tree-in-product-tab/contract.md) C1–C15, A1–A8.

---

## Start here

| Session | Task files | Migration | What it leaves working |
|---|---|---|---|
| **A** | [`tasks/01`](tasks/01-the-repo-docs-tab-and-the-repo-dropdown.md) → [`tasks/02`](tasks/02-the-tree-of-pages-and-linked-files.md) → [`tasks/03`](tasks/03-help-map-and-the-owners-demo.md) | none | Product → Repo docs: the dropdown, the tree, the page on the right, the address; the card button jumps there; help and map say so |

Order is strict, in file order. Each task file's Evaluation Criteria are verified in full before the
next starts. SPA and docs only: no server file, no route, no migration (ADR 0270 §4).
**Test baseline:** 691 (CLAUDE.md §8). No new test (VD14). The whole `uv run pytest` is not needed —
no Python changes; run it only if the owner asks.

---

## Problem

The repo docs reader sits inside each repo card on Product → Repositories, behind a **Repo docs**
button (`pages/product/Repositories.tsx:132-140`). Its left side is a flat list grouped by page kind
(`pages/product/RepoDocs.tsx:17-24`, `:221-250`). It has no repo dropdown, no tree, and its selection
is not in the address (`:185`). The owner wants to see the repo docs the Design step reads as a file
tree, like a document management system ([evidence](../../../requests/13-repo-docs-file-tree-in-product-tab/evidence.md)).

## Goal and non-goals

**Goal.** "I open Product, pick a repo, see its repo docs as a file tree on the left, and the file I
click shows on the right."

**Non-goals.** Source code text in the app. Whether `main` moved past the docs' commit. A clickable
cross-repo chip. Live refresh while the tab is open. Any server, route or store change. Any new
dependency. A search box.

## Decisions Required Before Implementation

None open. Owner answers #1–#12 → ADR 0270 and VD1–VD15 below. Read-back of request 13 confirmed 2026-10-18 (#13).

## Verified Decisions

**VD1 — The tab (C1, #1, #4).** `TABS` in `pages/Product.tsx` gains `{ key: "repo-docs", label: "Repo docs" }`
directly after `repos`. `ProductTab` (`pages/product/Overview.tsx:20`) gains `"repo-docs"`. The tab body is
one component, `RepoDocsTab`, exported from `pages/product/RepoDocs.tsx` (extend the module, guardrail A5).
It receives `orgId` and Product's `repos` list (`Product.tsx:106`). Product shows 7 tabs.

**VD2 — One reader (C1, #5).** On each repo card the **Repo docs** button stays, same label, and becomes a
link to `/orgs/<orgId>/product?tab=repo-docs&repo=<connection id>` (the `<Link>` form `repos.tsx:47` uses).
The `docsOpen` state, the "Hide repo docs" label and the in-card `<RepoDocs …/>` are deleted. After this
spec, `grep -rn "<RepoDocs " agent_monitoring/frontend/src` finds no mount inside `Repositories.tsx`.

**VD3 — The dropdown (C3, #6).** A native `<select>` labelled "Repository". One option per connection in
Product's `repos` order (newest first, `ORDER BY created_at DESC`), text `repoLabel(remote_url)`
(`pages/product/repos.tsx:13-17`). A repo with no pages and no profile gets a suffix from its page list
read: `— reading` (`status` queued|running), `— read failed` (`step.status === "error"`), `— not read yet`
(`read` false), `— no repo docs yet` (`read` true, no pages). Picking a repo with no pages shows today's
sentence on the right (`RepoDocs.tsx:210-219`, unchanged wording) and no tree. With no repo connected the
tab shows "Connect a repository on the Repositories tab to see its repo docs." and no dropdown.

**VD4 — The address (C4, #7).** `?tab=repo-docs&repo=<connection id>&page=<page key>`. Picking a repo
writes `repo` and removes `page`; selecting a tree row writes `page`. Writes use `setSearchParams` with
`{ replace: true }` so the Back button leaves the tab, not each click. `openTab` is unchanged: a tab
switch drops `repo` and `page`. A reload shows the same repo and page. The Profile's key in the address is
`page=profile`.

**VD5 — Defaults (C5).** `repo` missing or not in the list → the first repo in the list. `page` missing or
not a page of that repo → `overview`, else `profile` when present, else the first row of the tree.

**VD6 — Loading (C12).** On tab open, `getRepoDocs` for every repo, in parallel, once per visit (states for
VD3, no bodies). On picking a repo with pages, `getRepoDocsPage` for every page whose `kind` is `folder`,
in parallel, kept in a map for the visit; the selected page reuses that map when it holds the page. Until a
folder page's read returns, its row has only its folder children. A failed folder read leaves that row
without file rows and shows nothing else; the page itself still opens and shows its error as today.

**VD7 — Tree order (C6, #9).** Top-level rows, in this order, each only when it has a page:
1. **Profile** (when `index.profile`; opens today's `RepoProfileEditor`).
2. **Overview** (`overview`), **Entry points** (`entry-points`), **Contracts** (`contracts`; any
   `contracts/<slug>` page is its child, labelled by its title).
3. **Workflows** — a group row with no page of its own; its children are the `workflow` pages, labelled by
   title (backticks removed, as today), A to Z. Selecting the group row only opens or closes it.
4. **Decisions** (`decisions`; any `decisions/<x>` page is its child, labelled by its title).
5. The code folders, A to Z by label (VD8).

Any page that matches none of these rules sits at the end under its title, so every page appears exactly
once.

**VD8 — Folders (C7, #10).** For a `folder` page with path `p` (`folder_path`, else the key after
`folders/`): its parent is the folder page with the longest path `q` such that `p` starts with `q + "/"`.
Its label is `p` without `q + "/"`. With no such page it is a top-level row labelled `p`. Children: its
folder children A to Z, then its file rows (VD9) A to Z. No row exists for a folder with no page.
Rows start closed except the path to the selected page.

**VD9 — File rows (C8, #11, #12).** Under each `folder` page only: one row per distinct `target_path` of
its links with `target_kind === "file"` and not starting `repo-docs:`. Label: the file name; title
attribute: the full path. Rows for class, name and route links: none (they stay chips in the page text).
Loose pages get no file rows.

**VD10 — Opening a file (C9, #3, #8).** On a GitHub repo a file row is a link built by today's
`fileHref(index, page.commit_sha, path)` (`RepoDocs.tsx:29-33`) with `target="_blank"` and
`rel="noopener noreferrer"`; the right pane does not change. Otherwise the row is plain text and does
nothing. The "another repository's docs" chip stays a label (`RepoDocs.tsx:36-39`, unchanged).

**VD11 — Marks and freshness (C10).** Page row: `<Badge tone="warning">Out of date</Badge>` for `stale`,
`<Badge tone="danger">Failed</Badge>` for `failed`. File row: "Out of date" for a link `stale`, "Not linked
to a file" (`tone="neutral"`) for `unverified`; when one file has several links on the page, the worst
status wins (stale over unverified over verified). The right pane is today's `PageView` unchanged
("Written from commit `abc1234`", the page badges). Above the tree, one muted line: "Read <time>" from the
repo's onboarding checklist (`last_reindexed_at` through `relativeTime`, the same source and format as the card's "Read <time>"
badge, `Repositories.tsx:52-59`); omitted when not read. No "main is now …" line.

**VD12 — Who sees it (C11).** Every org member; nothing in the tab checks `isAdmin`. The Profile editor
keeps its own rules.

**VD13 — Components (C13).** The tree uses `react-arborist`'s `Tree`, as `PartsTree.tsx` does: one-line
fixed-height rows, the name truncates with its full text as `title`, keyboard open/close. The layout is
today's grid `md:grid-cols-[15rem_minmax(0,1fr)]` widened to `md:grid-cols-[18rem_minmax(0,1fr)]`; below
`md` the tree sits above the page. No new dependency; no search box.

**VD14 — Tests (C14).** No new tests (K7). Checks: `npx tsc --noEmit` 0 and `npm run build` 0 in
`agent_monitoring/frontend`; `uv run python scripts/render_help_docs.py --check` 0;
`uv run python scripts/spec_status_rollup.py --check` 0; `npx vitest run src/pages/Help.test.tsx` (it
reads the generated help; report its result). Browser proof on a local stack (task files).

**VD15 — One session (C15).** Session A = tasks 01 → 03. No migration.

## Existing System Fit

- Reuse unchanged: `PageView`, `PageBody`, `LinkChip`, `fileHref`, `MARKER` in `RepoDocs.tsx`;
  `getRepoDocs`, `getRepoDocsPage` (`api.ts:891-897`); `repoLabel` (`repos.tsx`); `RepoProfileEditor`;
  `react-arborist` as in `PartsTree.tsx`; the onboarding checklist read the card already uses.
- The old `RepoDocs` export (one repo, flat list) is deleted once the card no longer mounts it; its flat
  `SECTIONS` list goes with it.
- Routes, types on the server, `db_sqlite.py`, `db_postgres.py`: untouched.

## Review Notes — regressions that pass a naive reading of the criteria

1. **A page dropped by the tree.** A rule that places folder pages and the five named kinds drops any other
   key (`contracts/<slug>`, a future kind). VD7's "end of list" rule and A4's "every page exactly once" catch it.
2. **Invented folder rows.** Building rows from path segments gives `src`, `java`, `com` rows with no page —
   option B of #10, which the owner rejected. A4 names the 4 joined labels.
3. **A file under the wrong page.** Placing files by their own path (option B of #11) passes "59 files
   shown" while breaking "under the page that links it". A5 counts (page, file) pairs, not files.
4. **Two readers.** Adding the tab but leaving the card's inline reader passes A1's tab check; A1 also
   requires that no reader opens inside the card.
5. **Address lost on load.** Writing `page` before the repo's index arrives, then falling back to the
   default, rewrites a shared link to Overview. A3 reloads a deep link.
6. **History spam.** Pushing a history entry per click makes Back walk through every page; VD4 says replace.
7. **Admin-only by accident.** Reusing a Repositories control gated by `isAdmin` hides the tab from members;
   A3 uses a member cookie.
8. **Credential in a label.** `repoLabel` does not strip URL userinfo (evidence C14); the label shows only
   the last two path segments, so userinfo never shows — keep `repoLabel`, do not print `remote_url`.

## Files and map rows Mode B must edit

`agent_monitoring/frontend/src/pages/Product.tsx` (tab), `pages/product/Overview.tsx` (`ProductTab`),
`pages/product/RepoDocs.tsx` (the tab, the tree), `pages/product/Repositories.tsx` (the button).
Docs: `docs/help/connect-your-repo-and-cloud.md` → regenerate `frontend/src/helpContent.generated.ts`;
`docs/constitution/product/map/01-feature-map.md` F23 reader row; `map/05-surface-map.md` (the two
repo-docs route rows name the tab); spec phase-b/84 VD13 dated note (written 2026-10-18 at Mode A);
request 13 `request.md` Steps row.

## Constitutional Alignment — contradiction check (2026-10-18)

- N17: written in a Mode A session; no code.
- K3: no route added. K2: no dependency. K7: VD14. K8/N18: no commit, no branch.
- ADR 0018/0163: a tab inside Product, not a new location. ADR 0164: the view lives in `?tab=`.
- ADR 0045: every member reads. ADR 0149: no source text stored.
