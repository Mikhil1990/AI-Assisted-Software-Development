# 0139. Settings → repos is declare, connect and read; the admin states how many repos make the product

**Status:** Accepted — Amended by [0165](0165-repository-connection-and-onboarding-live-on-the-product-page-settings-keeps-team-cloud-notifications-and-advanced.md) — repo-connection/onboarding placement superseded; semantics unchanged. **Changed 2026-10-18 (owner review):** [ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) removed per-repo execution modes. Any text here about a `local` connection, a local-mode command or onboarding that "runs local-first" no longer holds: servers read, Claude Code writes.
**Date:** 2026-09-15
**Narrows:** [ADR 0129](0129-product-is-a-shell-location-what-the-platform-knows-about-the-product-lives-there-not-in-settings.md) §4
(what Settings → Connected repos keeps)
**Builds on:** [ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
(admin gates configuration), [ADR 0067](0067-each-team-is-its-own-org-there-are-no-sub-orgs.md)
(one org = one product), the 2026-09-15 `scan_root` decision (the whole repo is always read —
`scan-root-ui-review.md` §6).
**Companion ADRs:** [0140](0140-product-understanding-is-ai-led-a-short-hidden-list-of-must-know-facts-plus-clarifying-questions-with-options.md),
[0141](0141-product-shows-a-parts-tree-understanding-re-runs-on-a-click-or-a-new-repo-never-on-a-push.md).

## Context

A user reviewing the Product page on 2026-09-15 found it asks, as typed questions, for things the
repo connect flow already knows: every repository URL (`repo_urls`), a per-repo list (`repositories`),
the access model, the installation id. Settings and Product both talk about repositories, and neither
says how many repositories the product is made of. So nothing can tell "setup is finished" from
"setup is finished for the one repo connected so far". Reading a product is also the costly step, so
the user wants the admin to say up front how many repos there are and see each one reached and read
before any questions are asked.

## Decision

1. **Settings → Connected repos has exactly two sections.**
   - **"Your repositories"** — the admin states **how many repositories make up this product** (a
     whole number ≥ 1, editable by an admin at any time) and connects them. Progress reads
     "*N* of *M* connected".
   - **"Reached and read"** — one row per connected repo, answering only two questions: *can we
     reach it?* and *have we read its code?* (status, last read, re-read, remove). The per-repo extras
     ADR 0129 §4 keeps (local-mode command, project notes, finish installing) stay on that row, behind
     a disclosure. Nothing about what the product *is* appears in Settings.
2. **There is no cap on the number.** An org connects as many repos as its product has. Each repo is
   read by **its own run**, as today (`onboard-repo` per connection).
3. **A connected repo is not edited.** To change one, the admin removes it and connects it again.
   Before a remove, the UI warns in plain words that **everything learned from that repo is cleared**
   (its read, its parts in the tree, its answers and questions). The warning is also shown once when a
   repo is added.
4. **Product questions wait until every declared repo is read.** When connected = declared and every
   one has a successful read, Settings shows one next step: **"Go to Product to answer questions"**.
   Before that, Product says how many repos are still to connect or read and asks nothing.
5. **The declared count is org configuration**, stored on `org_runtime_config` (admin-only, like its
   other columns), not a profile answer.

## Rejected

- *A per-org maximum repo count as a cost control.* The user wants no cap; cost is controlled by
  when understanding runs (ADR 0141), not by how much is connected.
- *Start questions as soon as any repo is read.* Questions about how repos connect would be asked
  against half the product, then asked again.
- *Store the count as a profile answer.* It gates Settings' own flow and is admin configuration;
  putting it in the questionnaire mixes the two again, which is the defect this ADR removes.
- *Edit a connected repo in place.* Changing the remote of a read repo leaves its learned parts
  pointing at code that is no longer there.

## Consequences

- One migration: a nullable `expected_repo_count` column on `org_runtime_config`. An org with no value
  set is shown the question first, before the connect form.
- Removing a repo cascades to what was learned from it — `block_realizations` rows for that
  connection, its `parts` entries (ADR 0140) and its open questions — in addition to today's
  doc-mirror cascade.
- The connect form keeps its current fields minus `scan_root` (already decided).
