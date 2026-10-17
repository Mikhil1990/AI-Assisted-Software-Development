# 0129. Product is a shell location — what the platform knows about the product lives there, not in Settings

**Status:** Accepted — Amended by [0165](0165-repository-connection-and-onboarding-live-on-the-product-page-settings-keeps-team-cloud-notifications-and-advanced.md) — repo-connection/onboarding placement superseded; semantics unchanged. **Changed 2026-10-18 (owner review):** [ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) removed per-repo execution modes. Any text here about a `local` connection, a local-mode command or onboarding that "runs local-first" no longer holds: servers read, Claude Code writes.
**Date:** 2026-09-14
**Unit:** U1 — the Product location and a minimal repo row · spec
[phase-b/39](../constitution/specs/phase-b/39-product-location-and-minimal-repo-row/spec-plan.md) ·
stream `frontend-ux`
**Amends:** [ADR 0018](0018-phase-d-four-location-nav-supersedes-dashboard-spec.md) — its location
list only. 0018's grammar stands: every user in an org sees the same shell, and in-progress work
and intake are states within Activity and the Inbox, not locations of their own.

## Context

A real hosted connection (GitHub `Mikhil1990/personalAgent`, installation 161611809, phase-b/38's
flow) worked, and then the admin had no idea what to do next. **Settings → Connected repos** renders
five things one after another ([ReposSection.tsx:112-206](../../agent_monitoring/frontend/src/pages/Settings/ReposSection.tsx)):
the org's product profile, the callback benchmark, the repo table, a per-repo onboarding block
(start button, notes editor, prerequisites) and the connect form.

Three of those are **not about a repository**:

- the product profile is one per org ([ADR 0077](0077-one-product-profile-per-org-auto-provisioned-org-is-the-product-boundary.md));
- the architecture baseline is product-scoped ([ADR 0092](0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md) §1),
  but is rendered once under every repo row;
- the callback benchmark is computed per product over closed features
  ([ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §5).

Settings is where a workspace is **configured**. What the platform has learned about the product —
and what a person still has to answer or sign — is ongoing work, not configuration. Filing it under
Settings is why nothing on that screen reads as a next step.

Separately, the shell has already drifted from 0018's list. `Nav.tsx` renders **Inbox, Activity,
Agents, Sessions, Settings** plus Help, and `map/05-surface-map.md` records "six top-level nav
locations". Sessions was added by unit P5 without an ADR. That drift should be recorded, not repeated.

## Decision

1. **Product is a location in the shell**, at `/app/orgs/:orgId/product`, rendered identically for
   every member (0018; [ADR 0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)).
   Admin-only controls stay admin-only inside it, exactly as in Settings today
   ([ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)).
   Nav order: **Inbox · Activity · Product · Agents · Sessions · Settings**, then Help outside the org
   shell.
2. **Sessions is recorded as a location** — the drift above, ratified as it stands. No behavior change.
3. **Product holds what is product-scoped:** the product profile, the architecture description (the
   baseline), the product vision for a product not built yet
   ([ADR 0076](0076-vision-sections-are-baseline-sections-rows-authored-not-derived.md)), and the rework
   tracker (the benchmark).
4. **Settings → Connected repos keeps only what one repository needs:** how it is reached, whether
   setup ran and whether it is blocked, the local-mode command, the project notes (AGENTS.md —
   per-repo by [ADR 0096](0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md)),
   connect, finish installing, and disconnect.
5. **Product never presents an artifact as built or complete when it is not.** Something built but
   not yet shown, or not yet built at all, is either absent or stated as such — never an empty
   container that reads as progress. Only a human decision ratifies
   ([ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)); the location
   surfaces staleness, it never enforces it ([ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)).

**The location is web-app only**, like Settings. The VS Code surface (phase-d/07) mirrors the Inbox and
runs, not configuration or product knowledge, and this ADR does not change that.

## Alternatives rejected

- **Keep everything in Settings and reorder it.** Cheapest, but it keeps product knowledge filed as
  configuration, and a per-repo row still has to repeat product-wide panels. That duplication is
  the defect.
- **A per-repo page holding the profile and baseline.** Contradicts ADR 0077 and ADR 0092: both
  are one per product. Two repos would show the same document twice as if each had its own.
- **Put it under Activity.** Activity is the feed of runs and work in flight (0018 D4). A document
  that is signed section by section is not a feed item.

## Consequences

- `Nav.tsx` gains one link. `map/05-surface-map.md`'s nav sentence and `map/04-data-contracts.md`'s
  "four top-level links" sentence are corrected to the list above.
- The stages from "connected" to "understood", and the review actions the map found missing —
  answering a profile question, opening a sign-off on a derived baseline section, resolving a
  product-import conflict — are **not** decided here. They are unit U2
  ([roadmap/unit-catalog.md](../roadmap/unit-catalog.md)), and they land in this location.
