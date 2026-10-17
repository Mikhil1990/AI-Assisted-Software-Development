# 0270. Repo docs are read in their own Product tab, as a tree of pages under their code folders

**Status:** Accepted — decisions closed 2026-10-18 (request 13, read-back ✓ 2026-10-18)
**Date:** 2026-10-18
**Stream:** `frontend-ux`
**Request:** [13-repo-docs-file-tree-in-product-tab](../constitution/requests/13-repo-docs-file-tree-in-product-tab/request.md) — statements #1, #3, #4, #5
**Changes:** spec phase-b/84 **VD13** (where people read the repo docs) — the placement only. Its routes, its "every member reads" rule and its states hold.
**Builds on:** [ADR 0232](0232-repo-docs-are-a-named-exception-to-adr-0015-described-to-customers-as-a-read-only-mirror.md) §4, [ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) (reading is not configuration), [ADR 0164](0164-the-product-pages-layout-is-no-longer-pinned-to-a-vertical-step-list.md) (Product's views live in `?tab=`), [ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) (the server keeps no clone).
**Spec:** [phase-b/100](../constitution/specs/phase-b/100-repo-docs-tab-with-a-file-tree/spec-plan.md) · **Unit:** U59

## Problem

The owner wants to judge the quality of the repo docs that the Design step reads. Today the reader
sits inside each repo card on Product → Repositories, behind a **Repo docs** button. Its left side is
a flat list grouped by page kind. There is no repo dropdown and no tree. The owner expected a
Confluence-like page tree. The stored pages have no parent or order column; the only structure is
the page key and the folder path of folder pages.

## Decision

1. **Product gains a Repo docs tab**, after Repositories. It holds a repo dropdown, a tree on the left
   and the selected page on the right. It is a view inside the Product location, not a new location
   (ADR 0018/0163 unchanged).
2. **One reader.** The **Repo docs** button on each repo card stays and opens the tab with that repo
   picked. The reader inside the card is removed.
3. **The tree is pages under their code folders.** Each folder page sits under the nearest folder
   page above it. Under each folder page, the source files that page links to show as links to the
   repo's host at the page's commit. Pages that describe no single folder (Overview, Entry points,
   Contracts, Workflows, Decisions) stay at the top.
4. **No new data.** The tree is derived in the web app from the two existing read routes. No source
   text is stored, no server field or route is added, no migration.
5. **Every org member reads it** (ADR 0045, unchanged from VD13). Only the Profile is editable.

Layout, order, labels, marks and the address format are the spec's Verified Decisions.

## Rejected

- **Keep the reader in the card as well.** Two readers drift apart (statement #5).
- **A pages-only tree from the keys** (option 1). It shows no source files under folders (statement #3).
- **A real file tree with the file text** (option 3). The server keeps no source text (ADR 0149); it
  needs new storage.

## Consequences

- VD13 in spec phase-b/84 gains a dated note pointing here.
- Help (`connect-your-repo-and-cloud.md`, "six tabs"), `map/01` F23 and `map/05` change when
  phase-b/100 is built.
- A file in a folder that has no page shows only under the pages that link to it.
