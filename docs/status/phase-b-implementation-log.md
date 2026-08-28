# Phase B — Implementation Log

Append-only. One dated entry per completed step. Written for a reader with no prior context.

Phases B/C specs were review baselines until **phase-b/12 — Retire the Anonymous Local Auth
Path** (unit **P1**) was written as a build spec on 2026-08-29. This log starts there.

---

## 2026-08-29 — phase-b/12 task 01 (Delete the `local` Auth Mode) — Steps 1–6 done

**Spec:** [phase-b/12](../constitution/specs/phase-b/12-retire-anonymous-local-path/spec-plan.md)
· **Task:** [tasks/01-delete-local-auth-mode.md](../constitution/specs/phase-b/12-retire-anonymous-local-path/tasks/01-delete-local-auth-mode.md)
· **Mode B** · **Stream:** `deployment`

### What was done, by step

1. **`agent_monitoring/auth.py`** — removed `LOCAL_ORG_ID`, `LOCAL_USER_ID`,
   `ensure_local_identity()`. `AuthConfig` lost its `mode` field; its four OIDC/session fields
   are now non-optional. `load_auth_config()` no longer reads `AGENT_MONITORING_AUTH_MODE`; the
   OIDC-completeness + ≥32-byte-session-secret validation runs **unconditionally** and the
   placeholder-session-secret `else` branch is deleted. `Identity.auth_source` is now
   `"cookie" | "bearer"`. `reset_auth_config_cache` kept.
2. **`agent_monitoring/api.py::get_identity`** — the `if auth_config.mode == "local":` block is
   gone. `get_identity` and `require_csrf_header` were **hoisted from closures inside `create_app`
   to module scope** (Before-you-start #5 — chose hoist over `app.state` attach) so
   `app.dependency_overrides[get_identity]` targets the exact callable the routes depend on
   (Review Note 2). They read `auth_config` / `db_path` off `request.app.state`.
3. **`agent_monitoring/api.py` — mode branches collapsed.** `SessionMiddleware` + the `authlib`
   `OAuth` client registration are now unconditional. `/auth/login` + `/auth/callback` are
   registered unconditionally (the `if oauth_client is not None:` guard is gone). `_me_payload`
   dropped the `"auth_mode"` key and the `auth_source == "local"` org-list ternary — the org
   list is always `db.list_orgs_for_user`. The `auth_source == "local"` branches at the old
   `/api/orgs` (~L973) and `POST /api/tokens` (~L1248) are removed.
4. **Fail-closed guard ([ADR 0042](../decisions/0042-credential-verification-is-local-degraded-mode-fails-closed.md)
   decision 2).** Both the cookie `db.get_user` lookup and the bearer `db.get_api_token_by_hash` /
   `db.touch_api_token` / `db.get_user` lookups in `get_identity` are wrapped: on any exception the
   request gets `HTTPException(status_code=503, detail="Cannot verify credential")` — never a
   fall-through to a resolved identity, never a silent 401.
5. **SPA.** `auth_mode` removed from the `Me` type (`types.ts`); the `identity.auth_mode === "hosted"`
   guard around the signed-in-user block in `Nav.tsx` is gone (always shown); the
   `readOnly = identity.auth_mode === "local"` gate and its uses in `Settings.tsx` are gone
   (org rename always available); the `local`-mode comment in `App.tsx` is rewritten.
6. **Tests.** New `tests/agent_monitoring/conftest.py` holds the `client` fixture (moved out of
   `test_api.py`): it seeds a user + `org_members` row on the migration-created `local` org and
   registers `app.dependency_overrides` for both `get_identity` and `require_csrf_header`
   (returning a fixed `auth_source="cookie"` `Identity` carrying a known CSRF token, because
   `POST /api/approvals/{id}/reject` takes the CSRF token as a form field and calls `_check_csrf`
   directly). An autouse fixture sets dummy OIDC env so `create_app` boots. `test_api.py`'s two
   manual `create_app` sites use the same `seed_identity_member` / `override_identity` helpers;
   the two `reject` tests now pass `csrf_token` in the form body. New
   `tests/agent_monitoring/test_auth_boundary.py` (no override, K7-approved by the user at
   session start): no-credential → 401; real minted PAT → 200; PAT for org A requesting org B's
   `/members` → 403 (distinguishable from 404); `db.get_api_token_by_hash` raising → 503.

### Evaluation criteria — status and signal

| Criterion | Status | Signal |
|---|---|---|
| `grep -rn 'auth_config.mode\|LOCAL_ORG_ID\|LOCAL_USER_ID\|ensure_local_identity\|auth_source == .local.\|"auth_mode"' agent_monitoring/` — no matches | ✅ | grep exit 1 (only hits: an `auth.py` docstring sentence naming the retired env var, and `reset_auth_config_cache`, which the criterion pattern does not match) |
| App with no OIDC config fails at boot | ✅ | `env -u` all four vars → `python -c "auth.load_auth_config()"` raises `AuthConfigError` |
| `GET /api/runs` no credential → 401 | ✅ | `test_auth_boundary.py::test_no_credential_is_401` |
| `GET /api/runs` valid PAT → 200 | ✅ | `test_auth_boundary.py::test_valid_pat_is_200` |
| PAT for another org cannot read that org | ✅ | `test_auth_boundary.py::test_pat_for_other_org_cannot_read_that_org` (403) |
| Simulated DB failure in PAT lookup → 503, never a resolved identity | ✅ | `test_auth_boundary.py::test_pat_lookup_db_failure_fails_closed_503` |
| `npx tsc --noEmit` and `npm run build` pass in `agent_monitoring/frontend/` | ✅ | both run clean; build emitted `dist/` |
| `uv run pytest` ≥ 122 baseline + new boundary tests | ✅ | **122 → 126 passed** (`uv run pytest -q`) |
| No `AGENT_MONITORING_AUTH_MODE` value serves `/api/*` unauthenticated | ✅ | verified by reading `load_auth_config` — the env var is not read at all |
| `agent-cli impact` on a local checkout still records a run (VD3) | ⚠️ **not run** | the direct-DB run-write path (`agent_monitoring/instrumentation.py` / `history.py`) was **not touched** by this task — verified by inspection, not by executing a real `agent-cli impact` (needs an LLM call). No `/api/*` code is on that path. |

### Test count

- **Before:** 122 passed (`uv sync --extra dev --extra monitoring && uv run pytest`, matches the
  spec's expected baseline).
- **After:** 126 passed (+4 in `test_auth_boundary.py`; the `test_api.py` migration was
  behaviour-preserving).

### Files touched

`agent_monitoring/auth.py`, `agent_monitoring/api.py`,
`agent_monitoring/frontend/src/{types.ts,components/Nav.tsx,pages/Settings.tsx,App.tsx}`,
`tests/agent_monitoring/{conftest.py (new),test_api.py,test_auth_boundary.py (new)}`.

Docs reconciled: `docs/architecture/02-constraints.md` (rows for multi-tenancy + hosted-only
auth), `docs/architecture/05-building-block-view.md` (`auth.py` row),
`docs/architecture/07-deployment-view.md` (Today section — `agent-cli serve` no longer has a
no-login mode), `docs/architecture/11-risks-and-technical-debt.md`,
`docs/constitution/product/map/01-feature-map.md` (F16), `docs/status/backend-ui.md`,
`docs/status/deployment.md`.

### Decisions made during the session

- **K7:** user approved adding the auth-boundary tests + the `conftest.py` override fixture and
  migrating the existing monitoring tests onto it (asked at session start; VD2 had already
  ratified the shape). Recorded here; no ADR needed — VD2 covers it.
- **Before-you-start #5:** hoist `get_identity` / `require_csrf_header` to module scope (vs.
  attach to `app.state`). Implementation choice within the task's stated options; no ADR.

### Where task 02 starts

[tasks/02-auth0-tenant-and-oidc-wiring.md](../constitution/specs/phase-b/12-retire-anonymous-local-path/tasks/02-auth0-tenant-and-oidc-wiring.md).
**Blocked on the user creating an Auth0 account** (a billing decision — task 02 Before-you-start
#1). Task 02 does a real authorization-code + PKCE round trip against an Auth0 dev application
landing a session cookie locally, with issuer/client-id in config and the secret via
`SecretResolver`. It does **not** touch `infra/dashboard/main.bicep` — that is task 03.

### Not done / carried forward

- **`infra/dashboard/main.bicep` (~L130) still sets `AGENT_MONITORING_AUTH_MODE=local`** and
  `docs/architecture/07-deployment-view.md`'s "Hosted" section still claims the live app runs
  `hosted`. Both are **task 03's** to reconcile at cutover; flagged in `docs/status/deployment.md`.
  ⚠️ Deploying this code to `app.vyomgrid.com` before task 03 will break it (refuses to boot).
- **The MCP ADR digest is empty** (a graph rebuild wiped it — pre-existing, per CLAUDE.md §7).
  Re-registering the full `docs/decisions/` index is its own task, not part of this spec.

---

## 2026-08-29 — phase-b/12 task 02 (Auth0 Tenant & OIDC Wiring) — Steps 7–9 done

**Spec:** [phase-b/12](../constitution/specs/phase-b/12-retire-anonymous-local-path/spec-plan.md)
· **Task:** [tasks/02-auth0-tenant-and-oidc-wiring.md](../constitution/specs/phase-b/12-retire-anonymous-local-path/tasks/02-auth0-tenant-and-oidc-wiring.md)
· **Mode B** · **Stream:** `deployment`

### Test baseline

`uv sync --extra dev --extra monitoring && uv run pytest` → **126 passed** before and after
(matches task 01's close-out). This task is config + infra + docs only; no Python behaviour changed.

### What was done, by step

**7. Auth0 provisioned (by the user).** Tenant `vyomgrid`, EU region, issuer
`https://vyomgrid.eu.auth0.com/`. Two Regular Web Applications, same tenant:

| App | Client ID | Callback | Logout |
|---|---|---|---|
| `vyomgrid-prod` | `9Vq7FcTtwJ0ndzu2x4df5MLCJq5ZrGYN` | `https://app.vyomgrid.com/auth/callback` | `https://app.vyomgrid.com/` |
| `vyomgrid-local` | `z846Yt2RPuRWh4mem27KLekeL1cgegsP` | `http://localhost:8000/auth/callback` | `http://localhost:8000/` |

Default `Username-Password-Authentication` DB connection; Google social optional (user to confirm on
the Connections tab). Client secrets held by the user; the local one was used this session for the
verification below and is **not** committed anywhere (env var only).

**8. Config wired.**
- `infra/dashboard/main.bicep`: `oidcIssuer` default → `https://vyomgrid.eu.auth0.com/`,
  `oidcClientId` default → `9Vq7FcTtwJ0ndzu2x4df5MLCJq5ZrGYN`; `@description` strings updated to name
  Auth0 / ADR 0043. **Discovery on arrival:** the OIDC *parameters*, App Service settings, and Key
  Vault references (`oidc-client-secret`, `session-secret`) the task's step 8 says to "add" **already
  existed** — commit `e983889` (~2026-08-26) had already converted this bicep to
  `AGENT_MONITORING_AUTH_MODE=hosted` with full Entra OIDC wiring. So step 8's structural half was a
  no-op; only the two non-secret defaults changed. The spec plan and the task-01 log entry both say
  the bicep sets `AGENT_MONITORING_AUTH_MODE=local` at ~L130 — **it sets `hosted`**; corrected in
  `docs/status/deployment.md`, not by rewriting those entries. Removing the now-inert
  `AGENT_MONITORING_AUTH_MODE` line stays task 03's (task 02's step 8 explicitly says not to touch it).
- Prod Key Vault secret **values are not populated** — task 03's deploy step does that. This session
  did not touch `vyomgriddashboardkv` or the live App Service.
- Local dev: `config/local.json` `auth.oidc` block (issuer + `vyomgrid-local` client id, gitignored);
  `config/config.example.json` gets a documented `auth` block; secrets are env vars
  (`AGENT_MONITORING_OIDC_CLIENT_SECRET`, `AGENT_MONITORING_SESSION_SECRET`), the session secret from
  `openssl rand -base64 32`. How-to written to
  [`local-dev-auth.md`](../constitution/specs/phase-b/12-retire-anonymous-local-path/local-dev-auth.md)
  (no `agent_monitoring/README.md` exists; the task allowed spec sibling notes instead).

**9. Local verification.**

| Check | Result | Signal |
|---|---|---|
| `curl https://vyomgrid.eu.auth0.com/.well-known/openid-configuration` | ✅ valid OIDC discovery doc | issuer/authorize/token/jwks/userinfo all present |
| No `.py` file contains `auth0` | ✅ | `grep -rin auth0 --include='*.py'` → no matches (config/docs only) |
| App boots with the dev config | ✅ | `auth.load_auth_config()` returns all four values; `create_app(...)` returns OK |
| `GET /auth/login` → Auth0 authorize redirect | ✅ | `302` → `https://vyomgrid.eu.auth0.com/authorize?response_type=code&client_id=z846Yt2…&…&code_challenge=…&code_challenge_method=S256` (authorization-code + PKCE S256) |
| `GET /api/me` unauthenticated | ✅ | `401` |
| `infra/dashboard/main.bicep` passes issuer + client id as App Service settings; secret + session secret are Key Vault references | ✅ | read of `main.bicep` — `appSettings` entries `AGENT_MONITORING_OIDC_ISSUER`/`_CLIENT_ID` from params; `_CLIENT_SECRET`/`SESSION_SECRET` are `@Microsoft.KeyVault(...)` refs |
| `uv run pytest` at the task-01 count | ✅ | 126 passed |
| Local dev config block documented | ✅ | `local-dev-auth.md` + `config.example.json` |
| **Full authorization-code + PKCE round trip through Auth0's hosted login lands a session cookie** | ✅ **VERIFIED** (user, browser, `vyomgrid-local`) | `http://localhost:8000/auth/login` → Auth0 login → `/auth/callback` set the session cookie and redirected to `/app`; `GET /api/me` → `{"user_id":"dcefdb9a-9a6b-4698-85a3-2d8749927a40","org_id":"aa3e90f4-…","orgs":[{"id":"aa3e90f4-…","name":"mikhil.shetty@vyomgrid.com's Org"}]}` — **no `auth_mode` key**, and a personal org auto-created on first sign-in (D3). |
| **Returning user matched on `sub` (same user row, no duplicate)** | ✅ **VERIFIED** | signed out and back in as the same principal → identical `user_id` `dcefdb9a-9a6b-4698-85a3-2d8749927a40` and org, no duplicate row. |
| Second Auth0 identity (different `sub`) → new personal org | ⚠️ not exercised — needs a second distinct social/DB identity. Code path (`api.py::auth_callback` → `db.get_user_by_oidc_subject` returns `None` → `create_user`+`create_org`+`add_org_member`) unchanged from task 01; low risk. |

### Files touched

`infra/dashboard/main.bicep`, `config/local.json` (gitignored), `config/config.example.json`,
`docs/constitution/specs/phase-b/12-retire-anonymous-local-path/local-dev-auth.md` (new),
`docs/architecture/07-deployment-view.md`, `docs/status/connectors.md`, `docs/status/deployment.md`,
this log. No source under `agent_core/` / `agent_monitoring/` changed.

### Decisions made during the session

- User reaffirmed **Auth0** ([ADR 0043](../decisions/0043-auth0-is-the-identity-provider-for-the-hosted-deployment.md))
  when asked, having Azure `az` access, whether to switch the IdP to Entra ID. No ADR change; the
  closed decision stands.
- The bicep-already-`hosted` discovery is a **fact correction**, not a decision — recorded in
  `deployment.md` and above.

### Where the next session starts

**Task 03 — live cutover.** [tasks/03-live-cutover.md](../constitution/specs/phase-b/12-retire-anonymous-local-path/tasks/03-live-cutover.md).
Task 02's round trip is now **verified** (see step-9 table). Before task 03, optionally confirm the
Auth0 Connections tab (username-password on, no unwanted social). Then task 03 populates
`vyomgriddashboardkv` secrets `oidc-client-secret` (from `vyomgrid-prod`) + `session-secret`, deploys
the build, removes `AGENT_MONITORING_AUTH_MODE` from `main.bicep`, and verifies prod: anonymous →
sign-in screen, Auth0 sign-in → personal org, minted PAT → VS Code extension, `curl /api/runs` → 401.
Also open for task 03: the `tenant_id="local"` history backfill question (deployment.md 2026-08-29 entry).

### Not done / carried forward

- Second-Auth0-identity → new-org edge case not exercised (needs a distinct second identity); code
  path unchanged from task 01.
- Prod Key Vault secret values not set; `app.vyomgrid.com` untouched — **do not deploy `main` there
  before task 03** (build refuses to boot until the prod OIDC secrets exist).
- The MCP ADR digest is still empty (pre-existing, separate task).

---

## 2026-08-29 — phase-b/12 — decision only: `tenant_id="local"` history backfill (no code)

Not an implementation session. The one open question carried into task 03 — what happens to the
existing `tenant_id="local"` runs / jobs / approvals on `app.vyomgrid.com` after the cutover — was
put to the user and **decided: backfill them to the `vyomgrid-prod` org** (a one-off reassignment of
the `orgs.id="local"` rows to the real production org id), not orphan and not delete.

Recorded as **VD8** in the spec plan's Verified Decisions table. Task 03 updated: Before-you-start #4
now states the decision, new **step 10b** does the backfill (capture per-table row counts for the
status entry), and the last Evaluation Criterion reflects it. The `orgs.id="local"` seed row stays in
place (harmless once the `local` branch is gone).

Task 03 remains the next session and is otherwise unchanged: populate `vyomgriddashboardkv`
(`oidc-client-secret` from `vyomgrid-prod`, `session-secret`), deploy the build, remove the now-inert
`AGENT_MONITORING_AUTH_MODE` line from `main.bicep`, run the backfill, verify prod. Do not deploy
`main` to `app.vyomgrid.com` before then.
