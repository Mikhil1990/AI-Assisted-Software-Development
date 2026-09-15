# 0138. The Product page shows one product-vision link, not one per connected repo

**Status:** Accepted
**Date:** 2026-09-16
**Supersedes (in part):** [phase-b/39](../constitution/specs/phase-b/39-product-location-and-minimal-repo-row/spec-plan.md)
VD3's "a link to product vision for each connected repo"
**Builds on:** [ADR 0092](0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md) §1
(the baseline is product-scoped), [ADR 0129](0129-product-is-a-shell-location-what-the-platform-knows-about-the-product-lives-there-not-in-settings.md)
(Product is org-scoped).

## Context

`Product.tsx::ProductVisionLinks` renders one "Product vision" link per repo connection, each to
`repos/:repoId/vision-sections`. That route's API (`GET /api/orgs/{org_id}/repos/{repo_id}/baseline`)
only checks that the repo belongs to the org, then loads `_resolve_org_product_id(conn, org_id)`'s
sections. So every link opens the **same** product-wide page. With three repos the page shows three
identical links, next to a header comment that says Product is "not repeated per connected repo".
VD3's per-repo wording came from before the page moved to product scope and was never revisited.

## Decision

**The Product page shows a single "Product vision" link.** It uses any one connected repo's id to
reach the existing route, which is unchanged. With no connected repo it keeps today's "connect a
repo" hint. The repo URL is not shown next to it, because the page it opens does not belong to
that repo.

**Rejected:** *keep one link per repo*, which shows duplicates of one page as if they were
different; *a new product-scoped vision route*, which would be new API for no change in what the
user sees. That can come later if the repo segment is ever dropped from the route.

## Consequences

- Presentation only: one component in `Product.tsx`. No route, API or data change.
- The `repos/:repoId/vision-sections` path keeps its misleading repo segment. Removing it is a
  separate change with its own call sites and is not decided here.
