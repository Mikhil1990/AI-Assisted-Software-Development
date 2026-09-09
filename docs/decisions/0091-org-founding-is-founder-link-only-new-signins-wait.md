# 0091. Org founding is founder-link-only; a new sign-in with no link waits for an admin

**Status:** Accepted — **built** (unit P8, spec phase-b/36, 2026-09-05 — founder-link-only is in the running code)
**Date:** 2026-09-05
**Unit:** P8 — founder link, org founding, waiting members ·
spec [phase-b/36](../constitution/specs/phase-b/36-founder-link-org-founding-and-waiting-members/spec-plan.md) ·
stream `frontend-ux`
**Supersedes:** the "first sign-in founds a personal org" behavior recorded in phase-d/01's spec
and `docs/help/onboarding.md`, and the callback's `_personal_org` helper
(`agent_monitoring/api/_app.py:242`) that implements it. Does not edit those documents — they stay
as an accurate record of the behavior that shipped; this ADR is the new source of truth going
forward, and phase-d/01 / onboarding.md are updated by this spec's Mode B to stop describing the
retired behavior as current.
**Bound by:** [ADR 0017](0017-platform-admin-boundary-reserved-not-built.md) — platform-level
access must never be inferred from org membership or modeled as a role/table; the mint-gate
mechanism below is deliberately *not* a platform-admin boundary (see §2). [ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
— org admin stays the only privileged tenant role; nothing here adds a second one.
[ADR 0067](0067-each-team-is-its-own-org-there-are-no-sub-orgs.md) — org founding is per-team, one
founder link per new team, no hierarchy. [ADR 0032](0032-all-surfaces-authenticate-through-the-hosted-app.md) /
[ADR 0043](0043-auth0-is-the-identity-provider-for-the-hosted-deployment.md) — sign-in stays
Auth0-only; this ADR changes what happens *after* a successful sign-in, not how sign-in works.

## Context

Every first OIDC sign-in currently founds a personal org and makes the signer its admin
(`_personal_org`, `agent_monitoring/api/_app.py:242-286`), and any signed-in user can found another
org at will via `POST /api/orgs` (`_app.py:323`, with a matching `CreateOrgControl` in
`OrgSection.tsx`). That fit a single-founder demo. It does not fit a product being sold to
customers: anyone who signs in becomes an org admin of their own org, with no step where the
product owner controls who gets to found a paying customer's team, and no path for someone the
owner adds to a team without also founding one of their own first.

The fix has two halves that must land together, in a specific order (D9 below): a way for the
product owner to found exactly the orgs he intends to, and the removal of every other path to
founding one. Landing the removal first with no founder-link path would strand every future
customer with no way to get a first org at all.

## Decision

**An org (team) is founded only by consuming a founder link that the product owner mints.** Any
other successful sign-in creates a user account with no org, in a waiting state, until an existing
org admin adds them.

1. **Founder link, mint side.** A new route, gated by comparing the caller's authenticated email
   against a static allowlist read from config/env (e.g. `AGENT_MONITORING_FOUNDER_EMAILS`) —
   **not** a new role, not a table, not inferred from org membership. This is deliberately not the
   platform-admin boundary ADR 0017 reserved: it is a single hardcoded config check on one route,
   with no `/platform/*` surface and no schema concept of "platform user." If a real platform-admin
   boundary is ever built, this allowlist check is replaced by it — it does not become part of it.
   Minting takes the customer's email, creates a single-use, 7-day-TTL, email-bound token (a
   founder-link row: token, target email lowercased, minted_at, expires_at, consumed_at nullable),
   and emails the link to that address via the existing SMTP client
   (`agent_core/integrations/email.py::email_client_from_env`, already used for approval
   notifications — no new send mechanism). The mint route returns the link too, so the owner is not
   blocked on mail delivery.
2. **Founder link, consume side.** Landing on `/auth/founder/{token}` redirects into the normal
   Auth0 flow; the callback path checks the token before falling into ordinary sign-in handling.
   Consuming requires the Auth0-verified email to case-insensitively match the token's target email
   — a bearer link would let a forwarded URL let a stranger found a paying customer's org, which is
   the exact risk an email-bound link avoids. On match: create the org (the new admin names it on
   landing — the product owner supplies only the email, not a name, at mint time), add the signer
   as admin, mark the token consumed. A second consume attempt on the same token, or one past its
   TTL, is rejected; the owner mints a fresh one rather than the flow extending an expired token.
3. **Ordinary sign-in with no token creates a user, no org.** `_personal_org` is deleted outright,
   not made conditional — there is no configuration flag that restores per-sign-in org founding.
   `Identity.org_id` becomes `Optional[str]`; a session for a user with zero org memberships is
   minted with `org_id=None`. The SPA renders a waiting screen instead of routing into
   `/app/orgs/{id}/`, polling `GET /api/me` until `orgs` is non-empty, then proceeding into the
   switcher as usual. This is unconditional: anyone can still create an Auth0 account by signing
   in; they simply wait afterward rather than founding anything.
4. **An org admin adds a waiting user to their team** via the existing
   `POST /api/orgs/{org_id}/invites` route, unchanged in its core contract (add-by-email of an
   existing `users` row; 404 if they've never signed in — a real emailed invite for people who
   have never signed in is out of scope, matching current behavior). The added user joins as
   `member`; the invite route gains no role parameter in this spec. Adding them fires an email via
   the same SMTP client used for founder-link delivery, in addition to the poll picking it up. This
   spec also wires the already-existing `PUT /api/orgs/{org_id}/members/{user_id}` role
   promote/demote endpoint into a Members UI in Settings, since it has no UI today and this spec is
   already touching that screen.
5. **`POST /api/orgs` and its UI are removed, not merely hidden.** The route 403s (or is deleted
   outright — the spec's task file decides which reads cleaner given the OpenAPI surface) for both
   `admin` and `member` callers; `CreateOrgControl` is deleted from `OrgSection.tsx`. There is no
   in-app path to a second team for an existing customer — a customer wanting another team asks the
   product owner outside the product, who mints another founder link for that team's first admin
   email. This keeps "founder link is the only way an org is created" a single rule with zero
   exceptions, rather than adding a request/notification flow for a rare event.
6. **Email matching is normalized to lowercase** everywhere an email is compared for account
   linking or invite/founder-link lookup (user creation, `get_user_by_email`, invite lookup,
   founder-link consume), so `Jane@Co.com` and `jane@co.com` resolve to the same account.
7. **No migration for existing rows.** Orgs already founded under the old auto-founding behavior
   (a "{email}'s Org" with its creator as sole admin) are left exactly as they are — this ADR
   changes what happens on the *next* sign-in, not historical data. Production is small enough that
   this costs nothing and a backfill would be pure ceremony.
8. **Sequencing is fixed** (D9): the founder-link mint/consume path must exist and be exercised
   before `POST /api/orgs` is removed, so there is never a window where nobody — not even the
   product owner — can found a team. A task file may not land the removal ahead of the link.

### Rejected alternatives

- **`platform_roles` write for the owner.** Genuinely starts ADR 0017's platform-admin boundary now
  — a real role table, `/platform/*`-shaped semantics — for a need this spec can satisfy with a
  single config comparison. Rejected as scope creep past what this unit needs; if a real
  platform-admin boundary is built later, it can replace the allowlist check without this spec
  having pre-committed to its shape.
- **CLI-only minting (no web route).** Zero new API surface, but contradicts "from the product" —
  the owner would be unable to mint from the hosted app itself. Rejected on that basis alone.
- **Bearer founder link (no email binding).** Simpler token model, but a leaked or forwarded link
  lets any holder claim a customer's org outright. Rejected as the wrong tradeoff for a paid
  product's first admin seat.
- **Synthetic placeholder org for a waiting user**, to avoid making `Identity.org_id` optional.
  Avoids a type change but invents a fake org row that every org-listing, admin-check, and
  member-count path has to filter out — more surface to get wrong than the nullable-field change it
  was meant to avoid.
- **In-app "request a new team" button for existing admins.** Slightly smoother than asking the
  owner out-of-band, but builds a request/notification flow for what is expected to be a rare
  event, in the same spec that is trying to reduce org-founding paths to exactly one.
- **Audit-and-manually-review existing auto-founded orgs.** More thorough than leaving them, but
  adds manual ops work with no customer-facing benefit, and this spec does not change what those
  orgs already are.

## Consequences

- `_personal_org`, its three call sites in `_auth_callback_impl`, and `POST /api/orgs` /
  `CreateOrgControl` are deleted, not deprecated behind a flag.
- `Identity.org_id: Optional[str]`; every route depending on `_require_org_membership` /
  `_require_org_admin` continues to reject `org_id=None` correctly (they already fail closed on a
  membership lookup miss), but this must be verified per route in Mode B, not assumed.
- A new `founder_links` (or similarly named) table and its migration; a new mint route gated by an
  env/config allowlist; a new consume path hung off the existing callback; two new emails
  (founder-link delivery, added-to-team notification) added to the existing SMTP client's templates.
- `docs/help/onboarding.md` and phase-d/01's spec-plan text describing "first sign-in founds an
  org" become historical once this spec's Mode B ships — corrected in that pass, not here.
- Platform-admin (ADR 0017) remains exactly as reserved-not-built as it was; this ADR does not
  narrow or widen that boundary.
- Does not add a second privileged tenant role, does not change persona-slot assignment
  cardinality (still one decider per gate — ADR 0037/0050), and does not build view-any-org access.
