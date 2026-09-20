# Spec Plan: User profile — a person's own first/last name and job title, shown everywhere a person is shown

**Status:** `built` · 2026-09-20 · unit U9 · tasks 01 + 02 built in one session, one migration (0061); pytest not run this session (owner's instruction) — see the implementation log entry — governing ADR [0181](../../../../decisions/0181-the-profile-is-per-user-first-last-and-job-title-derive-the-display-name-and-email-stays-the-stored-record.md)
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **U9** — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) · **Stream:** `frontend-ux`
**Depends on:** phase-b/12 (Auth0 sign-in, built — the seeder and userinfo claims exist at `agent_monitoring/api/_app.py:286`) and phase-d/01 (identity tables, built — `users`, `org_members`).
**Governing ADR:** [0181](../../../../decisions/0181-the-profile-is-per-user-first-last-and-job-title-derive-the-display-name-and-email-stays-the-stored-record.md)
(read in full before any task). Also binding: [0032](../../../../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md),
[0043](../../../../decisions/0043-auth0-is-the-identity-provider-for-the-hosted-deployment.md),
[0045](../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md) (admin gates org config, not a person's own name),
[0067](../../../../decisions/0067-each-team-is-its-own-org-there-are-no-sub-orgs.md) (no per-org profile).

---

## Why this spec exists

Emails do a person's job across the product: the nav's bottom-left account row shows `"Signed in"`
for Auth0 users (its `user_id.includes("@")` branch is dead — `user_id` is a UUID, and `/api/me`
returns no email), a dossier's "Raised by" renders the raw stored email, approvals and member lists
surface addresses where a name reads better. `users.display_name` exists but nothing lets a user set
it — its only writer is the sign-in seeder copying Auth0's `name` claim once. A user must be able to
set their own name, and every surface that shows a person must prefer it.

## Start here

Two sessions, in order — **one migration, in session A only**; tasks/01's Evaluation Criteria are
verified in full before tasks/02 starts.

| Session | Task | What it does |
|---|---|---|
| A | [tasks/01](tasks/01-migration-seeder-and-profile-api.md) | **Migration + seeder + API.** Migration 0061 (add `first_name`/`last_name`/`job_title`, drop `users.display_name`, no backfill); the sign-in seeder moves to the `given_name`/`family_name` claims with only-when-null semantics; `_me_payload` gains `email` + profile fields with a computed `display_name`; new `PUT /api/me/profile`; members list contract unchanged. Suite green at **691 passed**; scratch-DB walkthrough recorded. |
| B | [tasks/02](tasks/02-spa-profile-and-person-surfaces.md) | **SPA + person surfaces.** Account row shows "First Last" else email (the `"Signed in"` branch dies); account dropdown "Profile" link; Settings Profile section (`PUT` + read-only email); "Raised by" and approval surfaces resolve the stored email to the derived name via the one ladder; map + docs reconcile. |

## Decisions Required Before Implementation

| # | Decision | Status |
|---|---|---|
| D1 | Where the profile is edited; per-user vs per-org | ✅ Closed — Settings Profile section + bottom-left dropdown "Profile" link; **per-user, global** (ADR 0181 §1) |
| D2 | Does Auth0 seed the name? | ✅ Closed — `given_name`/`family_name` seed **once** when columns are null; user edits win; `job_title` never seeded (ADR 0181 §3) |
| D3 | Where name shows instead of email, and the fallback | ✅ Closed — Nav account row, member lists, dossier "Raised by", approvals; one ladder `display_name → email → user_id` (ADR 0181 §4) |
| D4 | Does `requested_by` keep the stored email? | ✅ Closed — yes; attribution columns are immutable records, display resolves at render time only (ADR 0181 §5) |
| D5 | Migration needs | ✅ Closed — migration 0061: add `first_name`/`last_name`/`job_title`, **drop `display_name`**, no backfill; members API contract unchanged (ADR 0181 §6) |

## Verified Decisions

- **One person-rendering ladder, everywhere**: `display_name → email → user_id`, derived
  `display_name = trim(first_name + " " + last_name)` — never stored (ADR 0181 §2/§4).
- **`/api/me` gains `email`, `first_name`, `last_name`, `job_title`, `display_name`** (computed) so
  the SPA's account row can render name-else-email without a second request.
- **New route `PUT /api/me/profile`** — self-service, caller's own row only, no admin gate
  (ADR 0045 governs org config, not a person's own name).
- **Email is read-only** — the identity anchor, managed by Auth0 (ADR 0043).
- **Out of scope** (recorded in ADR 0181): timezone, photo/avatar, bio, phone, pronouns, social
  links, display-name override, per-org names.

## Functional Behavior

- A user opens Settings → Profile, sets first name / last name / job title, saves. Immediately the
  bottom-left account row shows "First Last"; a member of the same org sees the name in the members
  list and on "Raised by" lines of requests the person raised.
- A user who has never set a name shows their email everywhere — including the account row
  (today it shows `"Signed in"`).
- A user whose Auth0 profile carries `given_name`/`family_name` gets those seeded at first sign-in;
  editing any field afterwards stops seeding for good.

## API Contract

- `GET /api/me` → adds `email`, `first_name`, `last_name`, `job_title`, `display_name` (all but
  `email` nullable; `display_name` computed server-side, absent → null).
- `PUT /api/me/profile` → body `{ first_name?, last_name?, job_title? }` (nullable strings, trimmed);
  writes the **caller's** `users` row only; returns the same shape as `/api/me`. No new auth rule:
  any authenticated identity may update only itself.
- `GET /api/orgs/{org_id}/members` → **contract unchanged** (`display_name` still in the response,
  now computed from first/last at read time).

## Data Changes

Migration **0061** (`users` only, both backends, backend-neutral ops): add nullable text columns
`first_name`, `last_name`, `job_title`; **drop `users.display_name`** (never user-editable; keeping
it would be a second source of truth next to the derived value). No backfill — the next sign-in
re-seeds from Auth0 claims. SQLite and Postgres migrations stay in one revision
(ADR 0019's one-revision rule).

## Risks

- Dropping `display_name` touches every read that returns it (members list, `_me_payload` future
  consumers); the members response shape must stay byte-compatible with today's SPA types
  (`types.ts:214`).
- The sign-in seeder change (`_app.py:286`) sits inside the auth callback — regressions there break
  sign-in itself, so its criteria include the existing auth suite passing unchanged, plus the
  seed-only-when-null behavior asserted by walkthrough.
- Build `build/lib/` copies of changed modules are stale artifacts — out of scope, never edited.
