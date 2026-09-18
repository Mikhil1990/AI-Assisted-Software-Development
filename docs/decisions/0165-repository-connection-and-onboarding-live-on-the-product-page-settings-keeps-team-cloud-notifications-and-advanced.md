# 0165. Repository connection and onboarding live on the Product page; Settings keeps Team, Cloud, Notifications and Advanced

**Status:** Accepted — supersedes the *placement* in [ADR 0139](0139-settings-repos-is-declare-connect-and-read-the-admin-states-how-many-repos-make-the-product.md) §1/§3/§4 and [ADR 0129](0129-product-is-a-shell-location-what-the-platform-knows-about-the-product-lives-there-not-in-settings.md) §4 (where the repo controls sit; what they do is unchanged)
**Date:** 2026-09-19
**Raised by:** the user, in UI redesign session 5: *"keep repo related things in the product page, remove it from settings."*

## Context

Settings → repositories and Product's steps 1–2 both showed the same repo facts and offered the same
actions (set up, re-read, finish installing). A person connecting a repository had to leave the guided
flow for Settings and come back. [ADR 0139](0139-settings-repos-is-declare-connect-and-read-the-admin-states-how-many-repos-make-the-product.md)
put connect/declare/read in Settings; [ADR 0145](0145-product-is-one-five-step-guided-flow-a-derived-section-is-changed-by-a-note-the-model-reads.md)
put step 1 inside Product. Both cannot own it.

## Decision

1. **Product owns repository connection.** Declaring how many repositories make the product,
   connecting one, reading it (set up / re-read), finishing a GitHub install, the onboarding
   checklist, the project notes, and disconnecting all move to the Product page (its *Connections*
   view). Nothing is removed: every action, its API call, its admin gate and its plain-words remove
   warning ([ADR 0139](0139-settings-repos-is-declare-connect-and-read-the-admin-states-how-many-repos-make-the-product.md) §3) move intact.
2. **Settings no longer has a repositories page.** Its pages are Team, Cloud, Notifications and
   Advanced.
3. **Old links keep working.** `/settings` opens Team. The GitHub install callback still redirects to
   `/settings?github_install=…&repo=…` (server behaviour, unchanged); Settings forwards that query to
   Product so the install banner appears where the repo now lives.
4. Everything else in ADRs 0139 and 0129 stands: the admin-stated repo count, the rule that a repo is
   never edited (remove and re-add), Product questions waiting until every declared repo is read, and
   what the platform knows about the product living in Product.

## Consequences

- Frontend-only: no route, table or response shape changes.
- One set of repo handlers exists (in Product), so the two screens can no longer drift.
- [map/05](../constitution/product/map/05-surface-map.md) Settings and Product paragraphs are reconciled.
