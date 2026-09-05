# Spec Plan: Founder link, org founding, and waiting members

**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** P8 — founder-link org founding — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)
**Stream:** `frontend-ux`
**Depends on:** [phase-d/01](../../phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md) —
the accounts/orgs schema and the auto-founding callback behavior this spec supersedes ·
[ADR 0017](../../../../decisions/0017-platform-admin-boundary-reserved-not-built.md) — the boundary
this spec deliberately does not cross · [ADR 0045](../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) —
the admin/member role model this spec keeps unchanged · [ADR 0067](../../../../decisions/0067-each-team-is-its-own-org-there-are-no-sub-orgs.md) —
org founding stays per-team, no hierarchy.
**Enables:** the product can be sold to more than one customer without every visitor founding
their own org; a real "who gets to create a paying customer's team" control.
**Governing ADR:** [ADR 0091](../../../../decisions/0091-org-founding-is-founder-link-only-new-signins-wait.md)
(**read in full before this spec** — it carries the Rejected Alternatives that close every
decision below).
**Status:** `built` · 2026-09-05 · unit P8 · all three tasks complete (see
[docs/status/phase-b-implementation-log.md](../../../../status/phase-b-implementation-log.md)
for the three dated session entries and what each verified)

---

## Start here

**What this unit is.** Today, every first OIDC sign-in founds a personal org and makes the signer
its admin (`_personal_org`, `agent_monitoring/api/_app.py:242`), and any signed-in user can found
another org via `POST /api/orgs`. This unit replaces that with: only the product owner can found an
org, via a founder link he mints and sends to one customer email; anyone else who signs in gets a
user account with no org and waits until an existing admin adds them to a team.

**What to read first:** [ADR 0091](../../../../decisions/0091-org-founding-is-founder-link-only-new-signins-wait.md)
in full — every decision below is Verified Decision only because that ADR closed it; this
spec-plan does not re-argue any of it.

## Existing System Fit

| Concern | Current code | What this spec does to it |
|---|---|---|
| First-login org founding | `_personal_org` (`agent_monitoring/api/_app.py:242-246`), called from `_auth_callback_impl` at three sites (`:272`, `:280`, `:282`) | Deleted outright; replaced by founder-link consume (new user/org path) or "no org" (ordinary path) |
| In-app org creation | `POST /api/orgs` (`_app.py:323-332`), `CreateOrgControl` in `agent_monitoring/frontend/src/pages/Settings/OrgSection.tsx` | Route 403s/removed for both roles; control deleted from the UI |
| Team-add | `POST /api/orgs/{org_id}/invites` (`_app.py:433-452`) — admin-only, add-by-email of an existing `users` row, 404 if never signed in, defaults to `member` | Kept as-is; gains an email on successful add (reuses the SMTP client) |
| Role change | `PUT /api/orgs/{org_id}/members/{user_id}` (`_app.py:454-478`) — exists, no UI | Wired into a new Members role control in Settings |
| Session identity | `Identity` (`agent_monitoring/auth.py:57-66`), `org_id: str` required | `org_id: Optional[str]`; a waiting user's session carries `org_id=None` |
| Session mint on sign-in | `_auth_callback_impl` → `auth.create_session_token(auth_config, user_id, org_id, csrf_value)` (`_app.py:293`) | Same call, `org_id` may be `None` |
| Email/notification channel | `agent_core/integrations/email.py::email_client_from_env`, used today only by `agent_monitoring/notifications.py` for approval notices | Reused, unchanged, for founder-link delivery and added-to-team notice — no new send mechanism |
| Docs describing old behavior | `docs/help/onboarding.md`, phase-d/01 spec-plan text | Corrected in this spec's Mode B, not here — left as an accurate historical record until then |

## Verified Decisions

All of the following are closed by [ADR 0091](../../../../decisions/0091-org-founding-is-founder-link-only-new-signins-wait.md);
none are re-askable in Mode B.

- **VD1 (mint gate).** A new mint route is gated by comparing the caller's authenticated email
  against a static config/env allowlist (e.g. `AGENT_MONITORING_FOUNDER_EMAILS`). Not a role, not a
  table, not the ADR 0017 platform-admin boundary — a single hardcoded config check on one route.
- **VD2 (link binding).** The founder link is email-bound: consuming it requires the Auth0-verified
  email to case-insensitively match the token's target email. Not a bearer token.
- **VD3 (lifecycle).** Single-use, 7-day TTL. A second consume attempt, or one past TTL, is
  rejected (`410`-shaped). No renewal flow — the owner mints a fresh link.
- **VD4 (naming).** The product owner supplies only the target email at mint time. The new admin
  names their own org/team when they land on the consume flow — same UX as today's org-creation
  step, just moved to first-landing-after-consume.
- **VD5 (delivery).** The product sends the founder-link email itself via the existing
  `email_client_from_env` SMTP client. The mint response also returns the raw URL so the owner is
  not blocked on mail delivery succeeding.
- **VD6 (waiting identity).** `Identity.org_id` becomes `Optional[str]`. A user with zero org
  memberships gets a session with `org_id=None`, not a synthetic placeholder org. Every route
  gated by `_require_org_membership`/`_require_org_admin` must be checked in Mode B to confirm it
  still fails closed on `org_id=None` (it already fails closed on a membership-lookup miss; this
  is a verification step, not a new mechanism).
- **VD7 (waiting UX).** The SPA renders a waiting screen when `GET /api/me` reports zero orgs,
  polling until non-empty, then proceeding into the normal org switcher. Being added to a team also
  triggers an email via the same SMTP client, as a non-blocking supplement to the poll.
- **VD8 (team-add path unchanged).** `POST /api/orgs/{org_id}/invites` keeps its existing contract:
  add-by-email of an existing `users` row, `404` if that email has never signed in, default role
  `member`. No emailed pre-signup invite in this spec.
- **VD9 (role UI in scope).** `PUT /api/orgs/{org_id}/members/{user_id}` (already built, unused by
  the UI) is wired into a Members role control in Settings as part of this spec, since the screen
  is already being touched for the waiting-user/invite copy.
- **VD10 (create-org removed, no exception path).** `POST /api/orgs` is removed for both `admin`
  and `member`. There is no in-app path to a second team; an existing customer wanting one asks the
  product owner outside the product for another founder link. No "request a new team" button.
- **VD11 (email normalization).** Email matching is lowercase-normalized everywhere it gates
  account linking, invite lookup, or founder-link consume.
- **VD12 (no data migration).** Orgs already auto-founded under the old behavior are left as-is;
  no backfill, no manual audit.
- **VD13 (sequencing).** The founder-link mint/consume path must exist and be exercised (Task 2)
  before `POST /api/orgs` is removed (Task 1 kills auto-founding on sign-in but not the create-org
  route until Task 2 is in place — see Task ordering note below). There must never be a window
  where nobody can found a team.
- **VD14 (minter identity).** The product owner's own existing user/org is untouched by this spec.
  Being on the allowlist does not require having zero orgs, and consuming a founder link for a new
  customer email must not depend on the minter's own org count.
- **VD15 (out of scope, confirmed).** Platform view-any-org access (ADR 0017), multiple approvers
  per persona slot, and emailed invites for people who have never signed in are all out of scope
  for this spec.

## Review Notes

**The naive regression this spec must not ship:** deleting `CreateOrgControl` from the UI while
leaving `POST /api/orgs` reachable — the route still 200s for any signed-in user via a direct
request, so the "no in-app org creation" rule is cosmetic. The route itself must reject the
request server-side; hiding the button is necessary but not sufficient. Verify with a direct
`curl`/`httpx` call to `POST /api/orgs` as a non-allowlisted member and admin, not just by
confirming the button is gone.

A second regression to check for: a waiting user (`org_id=None`) hitting any route that assumes an
org (e.g. `GET /api/orgs/{org_id}/members` with no org_id to substitute) must get a clean 4xx, not
a 500 from an unhandled `None`. Every `_require_org_membership`/`_require_org_admin` call site
should be grepped, not sampled.

A third: the founder-link consume path must work end-to-end for a **new** email while the product
owner's own session/org is completely untouched — VD14 exists because "minting requires the owner
to also be org-less" is an easy accidental coupling if the allowlist check and the org-creation
logic aren't kept separate.

## Task ordering note

Per VD13, Task 2 (founder link) must ship and be verified before Task 3 removes `POST /api/orgs`.
Task 1 (kill auto-founding on sign-in) can land first since it does not remove any way to found an
org — the founder-link path doesn't exist yet, so Task 1 alone would leave *only* the owner's own
pre-existing orgs plus the still-live `POST /api/orgs` route as founding paths, which is fine as an
intermediate state for exactly as long as Task 2 takes.
