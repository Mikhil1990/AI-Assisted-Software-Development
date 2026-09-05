# Task 01 — Kill auto-founding on sign-in; add the waiting-user identity and screen

## ⚠️ Before you start

- Read [ADR 0091](../../../../../decisions/0091-org-founding-is-founder-link-only-new-signins-wait.md)
  in full, and this spec's `spec-plan.md` §Verified Decisions VD6/VD7/VD14 and §Review Notes.
- Record the pytest baseline: `uv sync --extra dev --extra monitoring && uv run pytest`. Report
  the count before your first edit.
- This task does **not** remove `POST /api/orgs` yet (VD13 — that is Task 03, after the founder
  link exists in Task 02). Do not jump ahead.
- `Identity.org_id` going from `str` to `Optional[str]` (`agent_monitoring/auth.py:57-66`) touches
  every call site that reads `identity.org_id` — grep for all of them before editing, not just the
  ones in `_app.py`'s org routes.

## Steps

1. In `agent_monitoring/auth.py`, change `Identity.org_id: str` to `Optional[str]`. Update
   `create_session_token` / whatever mints the JWT to accept `org_id: Optional[str]` and encode
   `None` as absent/null in the token claim, and the decode side to read it back as `None` when
   absent.
2. In `agent_monitoring/api/_app.py::_auth_callback_impl`:
   - Delete `_personal_org` entirely.
   - Change `_resolve_user`'s three call sites (`:272`, `:280`, `:282`) so that when
     `list_orgs_for_user` returns empty, `org_id` is `None` instead of calling `_personal_org`.
     This applies uniformly to the "existing user, new subject" adoption branch, the "brand new
     user" branch, and the "existing user by subject" branch.
3. Grep every `identity.org_id` read in `agent_monitoring/` and `agent_core/` and confirm each one
   either (a) already goes through `_require_org_membership`/`_require_org_admin` first (which
   must be confirmed to reject `org_id=None` cleanly — add the `None` check there if it is not
   already implicit in the membership lookup), or (b) is a route that must explicitly handle
   `org_id=None` (e.g. `GET /api/me`, `GET /api/orgs`). List every call site and its handling in
   the implementation log — this is the Review Notes' second regression.
4. `GET /api/me` (`_me_payload`): confirm it returns a shape the SPA can render for zero orgs
   (e.g. `{"orgs": [], ...}` with no `org_id` selected) without erroring.
5. SPA: add a waiting screen shown when `/api/me` reports `orgs.length === 0` — plain copy ("Ask
   your team's admin to add you"), no polling logic yet (Task 03 adds the added-to-team email;
   this task can add the polling loop now since it's identity-only, no dependency on Task 02/03 —
   confirm `GET /api/me` short-poll works against the now-nullable-org session). Route it ahead of
   the existing `App.tsx` boot-into-org logic so a zero-org session never hits the org-scoped
   routes.
6. Confirm the product owner's own existing session/org is unaffected: their user already has
   `orgs.length >= 1`, so they never see the waiting screen (VD14 — verify by reading, this task
   makes no owner-specific change).

## Evaluation Criteria

- `grep -n "_personal_org" agent_monitoring/api/_app.py` returns no matches.
- `grep -n "org_id: str" agent_monitoring/auth.py` for the `Identity` field returns no match;
  `Optional[str]` does.
- A fresh OIDC sign-in with a brand-new subject/email (test scaffolding, not live Auth0) results in
  exactly one `users` row and **zero** `orgs`/`org_members` rows — assert this directly against the
  test DB, not by reading application behavior.
- Every `identity.org_id` call site identified in Step 3 is listed in the implementation log with
  its handling of `None` stated explicitly (not "presumably fine").
- `GET /api/me` for a zero-org identity returns `200` with `orgs: []`, not a `500`.
- SPA: rendering the app shell with a zero-org `/api/me` response shows the waiting screen, not a
  crash or a blank org-scoped page (verify with the dev server or an RTL test using the existing
  `renderWithProviders`/`stubFetch` harness — K7 still applies, only add a test if you judge the
  existing harness can't verify this without one, and say so explicitly if you skip it).
- `uv run pytest` passes at a count you report against the recorded baseline; explain any
  intentionally-removed test (there should be none — this task removes application code, not
  tests).
- `POST /api/orgs` still exists and still 200s (unchanged) — confirms VD13 sequencing wasn't
  jumped ahead in this task.
