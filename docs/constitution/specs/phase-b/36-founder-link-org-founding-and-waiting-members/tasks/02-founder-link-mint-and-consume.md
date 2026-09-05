# Task 02 — Founder link: mint, email, consume

## ⚠️ Before you start

- Requires Task 01 done and verified (`Identity.org_id` is `Optional[str]`, sign-in no longer
  auto-founds). Do not build the consume path against the old `_personal_org`-based callback.
- Read `spec-plan.md` VD1–VD5, VD14, and ADR 0091 §Decision items 1–2 in full before writing the
  migration — the token shape (single-use, 7-day TTL, email-bound, org named on landing, not at
  mint) is fully specified there; do not re-derive it.
- Look at `agent_core/integrations/email.py::email_client_from_env` and how
  `agent_monitoring/notifications.py` calls it before adding a second email mechanism — reuse it.
- This is a K1 seam (new auth-adjacent boundary: the mint-gate allowlist). ADR 0091 already records
  it — do not treat the allowlist mechanism as open for re-decision in this task.

## Steps

1. Migration: a `founder_links` table — `token` (primary key or unique, opaque random string, not
   guessable), `email` (lowercased at write time — VD11), `minted_by` (the owner's user_id),
   `minted_at`, `expires_at` (`minted_at` + 7 days), `consumed_at` (nullable), `consumed_by_user_id`
   (nullable, set on consume). Follow the existing migration numbering convention (check the latest
   migration number under `agent_monitoring/` before assigning the next one).
2. Mint route, e.g. `POST /api/founder-invites`, `Depends(get_identity)` (needs a real identity,
   not `require_csrf_header` alone — confirm which dependency the codebase uses for "signed in,
   plus CSRF" and match it). Gate: read `AGENT_MONITORING_FOUNDER_EMAILS` (comma-separated,
   lowercased) from config the same layered way `auth.py::load_auth_config` reads its env vars;
   403 if `identity.email` (lowercased) is not in the set. On pass: create the `founder_links` row,
   email the link (`/auth/founder/{token}`, absolute URL) via `email_client_from_env`, and return
   `{"url": ..., "email": ..., "expires_at": ...}` in the response regardless of whether the email
   send succeeded (mirror `notifications.py`'s "never raise on a channel outage" pattern — log a
   failure, don't fail the mint).
3. Consume path: a route or query param handled inside (or immediately ahead of)
   `_auth_callback_impl` that recognizes a founder-link token carried through the OIDC round trip
   (e.g. as `state` or a query param preserved to the callback — check how `authorize_redirect`
   currently threads `redirect_uri` and follow the same mechanism for carrying the token through).
   On callback: look up the token; if missing/consumed/expired, fall through to ordinary sign-in
   handling (Task 01's zero-org path) rather than erroring — a stale founder link should degrade to
   "you're now a waiting user," not a broken page. If valid, require the Auth0-verified email
   (lowercased) to match the token's email (lowercased) — mismatch also falls through to ordinary
   sign-in handling, does not consume the token, and should surface a clear message to the user
   (not a silent founder-org skip) so they know to sign in with the right address.
4. On a matching consume: create the org (name supplied by the new admin — either a first-landing
   UI step in the SPA, or a query param on the founder-link URL's post-callback redirect that
   prompts for org name before finalizing; pick whichever fits the existing callback→redirect
   shape with the smaller diff and document the choice), add the signer as `admin`
   (`db.add_org_member(..., role="admin")`), mark the token `consumed_at`/`consumed_by_user_id`.
   Second consume attempt on the same token: reject (`410`-shaped), do not re-found.
5. Confirm VD14 directly: write a test where the minter (owner) already has ≥1 org, mints a link
   for a brand-new email, and that email's consume succeeds — assert the owner's own
   `org_members` rows are unchanged (same count, same org_ids) after the consume.
6. Add a minimal mint UI surface reachable by the owner (Settings, gated the same way the backend
   gates it — hide, don't rely on hiding alone per the Review Notes regression) if the spec's
   remaining room allows; if not, state explicitly in the implementation log that the mint route is
   API-only for now and name that as unverified-by-UI, not silently skipped.

## Evaluation Criteria

- New migration file exists, applies cleanly (`uv run alembic upgrade head` or whatever this repo's
  migration runner is — check current convention), and the `founder_links` table has exactly the
  columns listed in Step 1.
- `POST /api/founder-invites` (or whatever name you land on — record it) returns `403` for a
  non-allowlisted identity and a successful mint payload for an allowlisted one, verified with a
  real test-client call, not by reading the code.
- Consuming a fresh token with the matching email results in exactly one new org, one
  `org_members` row with `role="admin"` for the consuming user, and the token's `consumed_at` set.
- Consuming the same token a second time is rejected and creates no second org.
- Consuming with a mismatched verified email does not create an org and does not consume the
  token; the ordinary zero-org sign-in path still completes for that user.
- The VD14 test in Step 5 passes: minter's own org memberships are byte-for-byte unchanged after
  minting and after the invitee's consume.
- `uv run pytest` count reported against Task 01's ending baseline.
- Implementation log states plainly whether the mint UI shipped or is API-only.
