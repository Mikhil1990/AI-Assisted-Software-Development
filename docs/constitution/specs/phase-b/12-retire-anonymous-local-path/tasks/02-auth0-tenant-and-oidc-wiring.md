# Task 02: Auth0 Tenant & OIDC Wiring

**Spec:** [Retire the Anonymous Local Auth Path](../spec-plan.md) — Implementation Plan steps 7–9
**Depends on:** Task 01 (the `local` branch must be gone; the OIDC client construction must be unconditional).
**Stream:** `deployment`
**Decisions:** VD6 (P1 owns the stand-up), VD7 / [ADR 0043](../../../../../decisions/0043-auth0-is-the-identity-provider-for-the-hosted-deployment.md) (Auth0).

---

## ⚠️ Before you start

1. **This task needs an Auth0 account.** If one does not exist for the project, that is the first
   thing to sort with the user — it is an account creation and a billing decision (free tier is fine
   to start), not something to improvise around.
2. **No code names Auth0** ([ADR 0043](../../../../../decisions/0043-auth0-is-the-identity-provider-for-the-hosted-deployment.md)).
   Everything Auth0-specific is configuration: the issuer URL (`https://<tenant>.<region>.auth0.com/`),
   client id, client secret. If you are writing `auth0` into a `.py` file, stop.
3. **Verification here is a real OIDC round trip** — it cannot be checked by reading code. Use the
   Auth0 **dev** application against `localhost`. If you must defer the round trip, say so in those
   words in the status entry and mark step 9 unverified.
4. **Two Auth0 applications, not one:** production (`app.vyomgrid.com` callback) and local dev
   (`http://localhost:8000` callback). Same tenant. Task 03 uses the production one.

---

## Steps

7. **Provision Auth0.**
   - Create the tenant (or use the existing project tenant).
   - Create a **Regular Web Application** named for production. Allowed Callback URL
     `https://app.vyomgrid.com/auth/callback`; Allowed Logout URL `https://app.vyomgrid.com/`.
     Note the domain, client id, client secret.
   - Create a second Regular Web Application for local development. Callback
     `http://localhost:8000/auth/callback`; Logout `http://localhost:8000/`.
   - Default connection: username-password plus Google social (adjust to what the team wants — this
     is a product surface, keep it minimal).
   - Confirm the OIDC discovery document resolves:
     `curl https://<tenant>/.well-known/openid-configuration`.

8. **Wire configuration.**
   - `infra/dashboard/main.bicep`: add parameters for the OIDC **issuer** and **client id**; pass
     them to the App Service as `AGENT_MONITORING_OIDC_ISSUER` / `AGENT_MONITORING_OIDC_CLIENT_ID`
     app settings. (Do **not** remove `AGENT_MONITORING_AUTH_MODE=local` here — that is task 03's
     cutover step, kept together with the deploy.)
   - Client secret and session secret: Azure Key Vault secrets, referenced from the App Service via
     Key Vault reference syntax, and resolved in-process through
     `agent_core/secrets.py::SecretResolver` (`AGENT_MONITORING_OIDC_CLIENT_SECRET`,
     `AGENT_MONITORING_SESSION_SECRET`) — the seam task 01 made unconditional. Generate the session
     secret with `openssl rand -base64 32` (≥ 32 bytes, enforced by `load_auth_config`).
   - Document the local `config/local.json` `auth` block (issuer, client id) plus the two env vars
     for the dev secret and session secret, in `agent_monitoring/README.md` or the spec's sibling
     notes — a developer needs this to run the SPA now that task 01 removed the no-login path.

9. **Verify locally against the Auth0 dev application.**
   - Start `agent-cli serve` (or the API directly) with the dev application's config.
   - `GET /auth/login` → redirects to Auth0 → authenticate → `GET /auth/callback` lands an
     `HttpOnly; Secure; SameSite=Lax` session cookie.
   - `GET /api/me` returns the identity shape (user id, org, org list) — **no `auth_mode` key**
     (task 01 removed it).
   - Sign out, sign in again as the same user → matched on the `sub` claim, same user row, not a
     duplicate.
   - A returning user with a second Auth0 identity (different `sub`) → new personal org (phase-d/01 D3).

---

## Evaluation Criteria

- [ ] `curl https://<tenant>/.well-known/openid-configuration` returns a valid OIDC discovery document
- [ ] No `.py` file contains the string `auth0` (config only — [ADR 0043](../../../../../decisions/0043-auth0-is-the-identity-provider-for-the-hosted-deployment.md))
- [ ] `infra/dashboard/main.bicep` passes issuer + client id as App Service settings; secret + session secret are Key Vault references
- [ ] A full authorization-code + PKCE round trip against the Auth0 dev application lands a session cookie
- [ ] `GET /api/me` answers after that round trip, with no `auth_mode` field
- [ ] Second sign-in as the same principal reuses the user row (matched on `sub`)
- [ ] The local-development config block is documented
- [ ] `uv run pytest` still passes at the task-01 count (this task adds no Python behaviour, only config + infra)

---

## Close the loop

- Dated entry in `docs/status/phase-b-implementation-log.md` — including whether step 9's round trip
  was verified or deferred, in those words.
- Dated entry in `docs/status/deployment.md` (this stream's ledger).
- Update `docs/architecture/07-deployment-view.md` and `docs/status/connectors.md` with Auth0 as an
  infrastructure dependency (issuer, the two applications, Key Vault secret names).
- Reconcile every section the `docs_sync` hook names.
