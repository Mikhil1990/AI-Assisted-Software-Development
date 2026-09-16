# 0146. The product name is its own fact — seeded from the org name once, renamed by an admin

**Status:** Accepted
**Date:** 2026-09-17
**Unit:** U5 — the guided Product flow · spec
[phase-b/43](../constitution/specs/phase-b/43-the-guided-product-flow/spec-plan.md) · stream `frontend-ux`
**Builds on:** [ADR 0077](0077-one-product-profile-per-org-auto-provisioned-org-is-the-product-boundary.md)
(one product profile per org, auto-provisioned — unchanged), [ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
(the admin role gates configuration), [ADR 0129](0129-product-is-a-shell-location-what-the-platform-knows-about-the-product-lives-there-not-in-settings.md)
(what the platform knows about the product lives on Product).
**Raised by:** `.audit-reports/product-tab-ux/2026-09-17-product-tab-and-connect-repo.md` finding D10;
decided by the user 2026-09-17.

## Context

`_helpers.py::_resolve_org_product_id` provisions the org's product profile with
`get_or_create_org_product_profile(name=org.name)` — the org's name at first touch, copied once.
Renaming the org (Settings → Org) does not change it, and there is no route, store function or control
to rename the product. The live effect: the parts tree is headed **`mikhil.shetty@vyomgrid.com's Org`**.
Nothing decided whether product name and org name are one fact or two.

Evidence that renaming is cheap and safe: `product_profiles.name` already exists (`0029`, `NOT NULL`);
no drafting input reads it (`product_import.py`, `baseline_deriver.py`, `onboarding_interview.py` —
no reference), so a rename moves no input digest and stales no signature; the SPA reads it in one place
(`Product.tsx` → the parts tree root).

## Decision

1. **Two facts.** The product name and the org name may differ. Neither propagates to the other: renaming
   the org never renames the product, and renaming the product never renames the org.
2. **Seeded once, as today.** A new product profile still starts with the org's name at the time it is
   created. No backfill, no re-derivation on read.
3. **An admin renames it, on Product.** The product name is shown at the top of the Product page; an org
   admin can rename it there. Any member reads it. The server enforces admin-only (ADR 0045) — a member's
   rename is `403`.
4. **Nothing else moves.** A rename is not a ratifiable change, opens no approval, enqueues no job, and does
   not touch baseline sections, questions or answers.

## Consequences

- One new store function per backend and one admin-only route; no migration.
- An org whose product was named after an email address can fix it in one step.
- If a future multi-product org arrives, each product already carries its own name — this ADR does not
  decide anything about multiple products (ADR 0077 stands).

## Rejected alternatives

- **One fact — re-derive the product name from the org name on read.** Simplest, but the user decided the
  two may differ, and a person-chosen org name like an email address would stay on Product.
- **Propagate org renames to the product until the product is renamed once.** A hidden rule a person would
  have to discover; two independent names are easier to explain.
- **Rename in Settings.** ADR 0129 puts what the platform knows about the product on Product.
- **Any member may rename.** A name is configuration; ADR 0045 gates configuration to admins.
