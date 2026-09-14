# 0134. The Product location shows four understanding stages, each with one next action, and every missing human review gets an entry point there

**Status:** Accepted
**Date:** 2026-09-15
**Unit:** U2 — the understanding journey · spec
[phase-b/40](../constitution/specs/phase-b/40-the-understanding-journey/spec-plan.md) · stream `frontend-ux`
**Builds on:** [ADR 0129](0129-product-is-a-shell-location-what-the-platform-knows-about-the-product-lives-there-not-in-settings.md)
(Product is the location). Bound by [0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md),
[0034](0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md),
[0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md),
[0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md),
[0075](0075-the-documentation-mirror-holds-a-durable-verbatim-copy-of-customer-docs-a-named-exception-to-adr-0015.md),
[0077](0077-one-product-profile-per-org-auto-provisioned-org-is-the-product-boundary.md),
[0092](0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md),
[0095](0095-the-onboarding-interview-learns-repository-roles-and-per-repo-build-and-test.md).

## Context

U1 (phase-b/39) moved what the platform knows about the product onto Product, and deliberately built
no journey: no stages, no answer or sign-off controls. Its evidence map, and the 2026-09-14 production
diagnostic (`docs/status/frontend-ux.md`), found four things a person cannot do or see today:

- **answer or confirm a profile question** — `POST /api/profile/answers` exists; the interview's guesses
  are stored as `produced_by = "auto"` and deliberately uncounted; no screen shows or confirms them;
- **ask for sign-off on a derived architecture section** — `POST /api/baseline/sections/{id}/ratification`
  exists and any member can call it, but only Vision Sections and the staleness re-gate do; sections 01/03
  (product manager) and 12 (domain expert) have no org-wide owner, so an opened gate has no assignee;
- **resolve a product-import conflict** — `POST /api/products/{id}/import` stops on conflict and resumes
  with `resolutions`; CLI/API only;
- **see a queued, or failed-before-first-step, onboarding job** — nothing writes `onboarding_state` until
  the first step, so a failed job leaves the page unchanged.

Separately: v1 profiles (the author's org) cannot import their product, because the import reads the
`repositories` answer, which only questionnaire v2 has. No upgrade path exists.

## Decision

1. **Four stages, product-wide, shown on Product:** **Connected** → **Scanned** → **Drafted** →
   **Confirmed by your team**. "The platform understands my product" means Confirmed.
   - *Connected* — a repo connection exists and its install is finished.
   - *Scanned* — an onboarding has succeeded. A queued, running or failed onboarding is shown in this
     stage, never hidden.
   - *Drafted* — the architecture description has its derived sections; the interview's proposals
     are visible. Nothing is reviewed yet.
   - *Confirmed by your team* — every required profile question has a human answer, every profile
     category's sign-off is approved, and every drafted architecture section is signed.
   A signature that goes stale is a **"needs re-signing" badge**; it never moves the product back a
   stage and never blocks anything (0039).
2. **One next action per stage.** Finish installing → Set up (hosted) or the local command (local) →
   Re-scan when failed → in Drafted: *Review profile answers*, then *Sign the profile*, then *Ask for
   sign-off* on the architecture description → nothing in Confirmed except the stale badge. Profile
   answers come first because the product import reads them. Members without the right to act see who
   can.
3. **Who reviews what:**
   - Any member answers or confirms a profile question. A question whose answer writes through into
     org or repo configuration is **admin-only, enforced on the server** (0045) — today it is not.
     Confirming a guess is answering it with the same value as a person.
   - An architecture sign-off with no org-wide persona slot is **assigned to the earliest org admin,
     as substitute** (0045). Org-wide product-manager and domain-expert slots are a later unit, not this
     one. Only the person signing ratifies (0035); opening the request signs nothing.
   - The product import is **started and its conflicts resolved from Product, by an admin only**.
4. **Every v1 product profile moves to questionnaire v2**, once, by migration. Answers are kept (every v1
   key exists in v2); signed categories stay signed (they record per-answer versions).
5. **Product shows blocks and seams read-only once an import has written them**, and does not show the
   documentation mirror (nothing reads it, 0075) or wiki pages (a separate topic). What is not built is
   said in **one plain sentence** — "Other sections are not drafted automatically yet." — never as an
   empty card.

## Consequences

- A queued or failed onboarding is written into the connection's checklist at the source, so every
  surface that reads it — not only Product — stops showing "not started" for a job that exists.
- One server-side permission tightens: a member can no longer write configuration through a profile
  answer, and a member can no longer start an import. Both routes accept any org member today.
- Architecture sign-offs land in an admin's queue marked substitute. In a small org that is the right
  person; a larger org needs the later org-wide slots.
- The author's org changes questions once: three build/test questions become optional and
  "repositories" becomes required.

## Rejected alternatives

- **Three stages** (drafts folded into Scanned) — hides that drafting fails separately from scanning.
  **Five stages** (profile and architecture split) — two stages whose owners act in parallel read as a
  sequence.
- **The page matching jobs by command line**, or **a `latest_job` API field** — fixes one screen, leaves
  the checklist saying "not started".
- **Answers alone make Confirmed** — ignores the category sign-offs the server already opens.
- **Unassigned sign-offs** — nobody owns them. **Org-wide PM / domain-expert slots now** — touches
  ADRs 0050 and 0063 and is not needed to make the journey work.
- **Upgrade on an admin's click** — leaves orgs on v1 until someone notices. **Stay on v1** — the import
  stays unreachable.
- **Showing the mirror and wiki** — displays things nothing uses; an unused list reads as progress.
