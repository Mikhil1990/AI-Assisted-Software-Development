# Running the SPA / monitoring API locally after the anonymous path is gone

Task 01 (phase-b/12) removed `AGENT_MONITORING_AUTH_MODE=local`. Every `/api/*` request now
authenticates through the hosted OIDC boundary ([ADR 0032](../../../../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md)),
and `agent_monitoring/api.py::create_app` **refuses to boot** without a complete OIDC + session-secret
configuration. A human exercising the SPA locally signs in against an Auth0 **dev** application
([ADR 0043](../../../../decisions/0043-auth0-is-the-identity-provider-for-the-hosted-deployment.md)).
(The test suite does not need any of this — `tests/agent_monitoring/conftest.py` injects a synthetic
`Identity` via `app.dependency_overrides`.)

## One-time setup

The Auth0 tenant `vyomgrid` (EU region, issuer `https://vyomgrid.eu.auth0.com/`) has two
Regular Web Applications:

| Application | Callback | Logout | Used by |
|---|---|---|---|
| `vyomgrid-prod` | `https://app.vyomgrid.com/auth/callback` | `https://app.vyomgrid.com/` | task 03 live cutover; `infra/dashboard/main.bicep` defaults |
| `vyomgrid-local` | `http://localhost:8000/auth/callback` | `http://localhost:8000/` | local development |

`config/local.json` (gitignored) carries the non-secret half for the **local** application:

```json
"auth": {
  "oidc": {
    "issuer": "https://vyomgrid.eu.auth0.com/",
    "client_id": "<vyomgrid-local client id>"
  }
}
```

The client **secret** and a session-signing secret are never read from a config file — set them as
environment variables (resolved through `agent_core/secrets.py::SecretResolver`, which also accepts
Vault / AWS / GCP / Azure Key Vault as fallbacks):

```bash
export AGENT_MONITORING_OIDC_CLIENT_SECRET='<vyomgrid-local client secret from the Auth0 dashboard>'
export AGENT_MONITORING_SESSION_SECRET="$(openssl rand -base64 32)"   # >= 32 bytes, enforced by load_auth_config
```

`AGENT_MONITORING_OIDC_ISSUER` / `AGENT_MONITORING_OIDC_CLIENT_ID` env vars override the
`config/local.json` values if you prefer to keep everything in the environment.

## Running it

```bash
export AGENT_MONITORING_DB_PATH="$PWD/local_monitoring.db"
uv run uvicorn agent_monitoring.api:create_app --factory --host 127.0.0.1 --port 8000
```

Then visit **`http://localhost:8000/auth/login`** (use `localhost`, not `127.0.0.1` — Auth0 matches
the callback host exactly and the app is registered with `localhost`). It redirects to Auth0 for an
authorization-code + PKCE (S256) round trip; on return, `/auth/callback` sets an
`HttpOnly; Secure; SameSite=Lax` session cookie and redirects to `/app`. `GET /api/me` then answers
with `{user_id, org_id, orgs}` (no `auth_mode` — task 01 removed it). First sign-in auto-creates a
personal org.

For the Vite dev server (`npm run dev` in `agent_monitoring/frontend/`, port 5173), sign in via the
`:8000` origin first — the SPA calls `/api/*` with `credentials: "include"` and CORS already allows
`localhost:5173`.
