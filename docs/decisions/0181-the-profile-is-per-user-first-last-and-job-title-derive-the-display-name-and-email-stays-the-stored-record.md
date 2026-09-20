# 0181. The profile is per-user: first/last name and job title derive the display name, email stays the stored record

**Status:** Accepted
**Date:** 2026-09-20
**Extends:** [ADR 0032](0032-all-surfaces-authenticate-through-the-hosted-app.md) (all auth is hosted),
[ADR 0043](0043-auth0-is-the-identity-provider-for-the-hosted-deployment.md) (Auth0 is the IdP),
[ADR 0067](0067-each-team-is-its-own-org-there-are-no-sub-orgs.md) (org is the tenant).
Scopes the user-profile spec ([phase-b/53](../constitution/specs/phase-b/53-user-profile-display-name/spec-plan.md)).

## Context

A person's email is doing a person's job across the product: the nav's bottom-left account row shows
`user_id` when it contains "@" and the literal string `"Signed in"` otherwise (`Nav.tsx:116` — a dead
branch for Auth0 users, whose `user_id` is a UUID, and `/api/me` returns no email to fall back to);
a dossier's "Raised by" line renders `requested_by`, stored as the raw email at write time; approvals
and member lists surface addresses where a name reads better.

The `users` table already has `display_name` (migration 0002) — but nothing lets a user set it. The
only writer is the sign-in seeder (`_app.py:286`), which copies Auth0's `name` claim once at account
creation. The members list returns it, and the SPA's one person-rendering ladder already prefers it
(`members.ts:10`: `display_name → email → user_id`).

Decisions already closed and not re-asked: Auth0 is the IdP (ADR 0043) — the profile never becomes a
second identity provider, and the email itself is not editable here; the org is the tenant
(ADR 0067) — nothing below may grow a per-org variant.

## Decision

**1. The profile is per-user and self-service, edited in Settings.** `users` is a global table joined
to orgs by `org_members`; a person is the same person in every org they belong to, so the profile is
global, never per-org (a per-org name would also fight ADR 0067's one-tenant simplicity). Editing
lives in a **Profile section of Settings** (alongside Members, Tokens, Notifications); the
bottom-left account dropdown gains a **"Profile"** item that routes there. Rejected: a standalone
`/profile` page — a whole route for three fields.

**2. Three nullable fields: `first_name`, `last_name`, `job_title`.** The display name is
**derived, never stored**: `display_name = trim(first_name + " " + last_name)`, else null. There is
no free-form display-name override (rejected: it adds a second render rule and a stale-copy risk).
Job title is free text with no dropdown — it feeds human-readable context lines, not permissions.
Persona slots stay admin-assigned (ADRs 0037/0050) and are untouched: a persona slot is a
responsibility, a job title is prose.

**3. Auth0 seeds the name at first sign-in; the user's edits always win.** The seeder writes
`given_name` / `family_name` from the OIDC userinfo (falling back to leaving them null — the `name`
claim's full-string form is no longer consumed) **only when the user's columns are still null**. No
re-sync on later sign-ins; the user's edit is final. `job_title` has no IdP claim and is never
seeded. Email remains read-only — it is the identity anchor and stays managed by the IdP.

**4. Every person-rendering surface shows the name, with one fallback ladder.**
`display_name → email → user_id` — the ladder `members.ts` already defines, extended to every
surface rather than re-implemented:

- **Nav bottom-left account row**: the derived display name (first + last), else the email — the
  `user_id.includes("@")` / `"Signed in"` branch is deleted. `/api/me` gains `email` and the profile
  fields so the SPA can render this.
- **Member lists** (Settings): unchanged contract — the API keeps returning `display_name`, now
  computed server-side at read time.
- **Dossier "Raised by" and approval surfaces**: the stored email resolves to a name at render time
  via the members cache; the SPA never pretends the stored value changed.

**5. Attribution columns keep storing the email.** `requested_by` (and every attribution column like
it) is an immutable record of *who acted*, written at action time as the caller's email; no backfill
of stored rows. Only the *display* resolves to a name, at render time. Rejected: rewriting
`requested_by` to user ids — that breaks nothing today and costs a migration plus a resolve-on-every-
read for zero product gain.

**6. Migration 0061: add three columns, drop one.** `users` gains `first_name`, `last_name`,
`job_title` (nullable text); **`users.display_name` is dropped** — it was only ever an uneditable
Auth0 seed, and keeping it alongside derived rendering would create two sources of truth. No data
backfill: existing values came from Auth0 and the next sign-in re-seeds the new columns. The
**members API contract is unchanged** (`display_name` stays in the response shape, computed), so
`members.ts` and the members list keep working untouched. New surface: `PUT /api/me/profile`
(self-service — writes the caller's own row only; ADR 0045's admin gate governs org configuration
mutation, not a person's own name).

**Explicitly out of scope** (no consumer today; each is an additive migration later if one appears):
timezone, photo/avatar upload (Auth0's `picture` claim), bio, phone, pronouns, social links, a
custom display-name override, and per-org display names.

**Unit:** **U9** in the [unit catalog](../roadmap/unit-catalog.md). Stream: `frontend-ux`.
One migration (0061); tasks 01 → 02 across two sessions.
