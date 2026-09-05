# Task 03 — Remove in-app org creation; team-add email + role UI

## ⚠️ Before you start

- Requires Task 02 done and verified — VD13 forbids removing `POST /api/orgs` before the founder
  link is real. Confirm Task 02's evaluation criteria are met before starting this task; if they
  are not, stop and say so rather than proceeding.
- Read `spec-plan.md` VD8–VD10 and the Review Notes' first regression (route must reject, not just
  the button disappearing) before touching `_app.py`.

## Steps

1. Remove `POST /api/orgs` (`agent_monitoring/api/_app.py:323-332`): either delete the route
   entirely or have it return `403`/`410` unconditionally for both `admin` and `member` callers —
   pick whichever the surrounding OpenAPI/route-registration convention makes the cleaner diff, and
   state which you chose and why in the implementation log.
2. Delete `CreateOrgControl` from `agent_monitoring/frontend/src/pages/Settings/OrgSection.tsx`
   (and any import/usage of it) — remove the component, not just its render call, if nothing else
   uses it.
3. `POST /api/orgs/{org_id}/invites`: add an email send on successful add, reusing
   `email_client_from_env` the same way Task 02 used it for founder-link delivery (VD8 — the
   route's core contract, including its `404` for a never-signed-in email, is otherwise unchanged).
4. Wire the existing `PUT /api/orgs/{org_id}/members/{user_id}` into a Members role control in
   Settings (VD9): show each member's current role, let an admin promote/demote via that existing
   endpoint. Respect the endpoint's existing last-admin-cannot-be-demoted `409` in the UI (surface
   the error, don't pre-block it client-side only).
5. Apply VD11's lowercase normalization at every remaining email comparison point this task
   touches (invite lookup) if Task 02 did not already cover it repo-wide — grep for
   `get_user_by_email` call sites and confirm each one normalizes.
6. Update `docs/help/onboarding.md` and phase-d/01's spec-plan text (or add a note pointing to
   ADR 0091 if a full rewrite is out of scope for this task's room) so a reader does not learn the
   retired "first sign-in founds an org" behavior as current.

## Evaluation Criteria

- Direct `POST /api/orgs` call (not through the UI) as a `member` and as an `admin` both fail
  (not `200`) — this is the Review Notes' named regression; verify with a real request, not by
  confirming the button is gone.
- `grep -rn "CreateOrgControl" agent_monitoring/frontend/src` returns no matches.
- Adding a waiting user via the invite route triggers one email send (assert against a test double
  of the email client, matching how `notifications.py`'s existing tests assert Slack/email calls).
- Members UI shows role and supports promote/demote through the existing endpoint; attempting to
  demote the sole admin surfaces the endpoint's `409`, not a silent no-op or a client-side crash.
- `docs/help/onboarding.md` no longer states "first sign-in founds an org" as current behavior
  (either corrected or annotated with a pointer to ADR 0091).
- `uv run pytest` count reported against Task 02's ending baseline.
- Close the loop per ADR 0066: one dated entry in `docs/status/phase-b-implementation-log.md`
  (spec-lane), the spec-plan's Status line flipped to `built`, `direction-wedge.md` gets one line
  noting "first sign-in founds an org" is retired (this spec is itself a direction change), and any
  `map/` rows for the auth/org surfaces are updated.
