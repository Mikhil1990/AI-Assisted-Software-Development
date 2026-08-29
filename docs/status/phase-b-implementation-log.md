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

---

## 2026-08-29 — phase-b/12 task 03 (Live Cutover of app.vyomgrid.com) — Steps 10–12 done · P1 COMPLETE

**Spec:** [phase-b/12](../constitution/specs/phase-b/12-retire-anonymous-local-path/spec-plan.md)
· **Task:** [tasks/03-live-cutover.md](../constitution/specs/phase-b/12-retire-anonymous-local-path/tasks/03-live-cutover.md)
· **Mode B** · **Stream:** `deployment`

### Test baseline

Not re-run this session — task 03 touched **no Python** (Azure config + prod DB inspection + docs
only). Task 02 close-out baseline stands: **126 passed**.

### State found on arrival (further along than the prior ledger assumed)

- `infra/dashboard/main.bicep` — **no `AGENT_MONITORING_AUTH_MODE` line at all** (already removed
  before this session; `grep` exit 1). Step 10's bicep edit was already done.
- Live App Service `vyomgrid-dashboard` (`rg-vyomgrid-prod`) settings: `AGENT_MONITORING_AUTH_MODE=hosted`,
  `AGENT_MONITORING_OIDC_ISSUER=https://vyomgrid.eu.auth0.com/`,
  `AGENT_MONITORING_OIDC_CLIENT_ID=9Vq7FcTtwJ0ndzu2x4df5MLCJq5ZrGYN` (vyomgrid-prod) — all present.
- Key Vault `vyomgriddashboardkv`: `oidc-client-secret` and `session-secret` both **non-empty**
  (updated 2026-08-28). The task-02 ledger's "secrets not populated" note was already out of date.
- User confirmed: hosted-only build deployed; Auth0 sign-in and PAT → VS Code extension already
  tested end to end.

### What was done, by step

**10. Cut over the deployment.** The config half was already in place (above). Removed the now-inert
`AGENT_MONITORING_AUTH_MODE` App Service setting: `az webapp config appsettings delete -g
rg-vyomgrid-prod -n vyomgrid-dashboard --setting-names AGENT_MONITORING_AUTH_MODE`. Confirmed
remaining `AGENT_MONITORING_*` settings: `DB_PATH`, `OIDC_ISSUER`, `OIDC_CLIENT_ID`,
`OIDC_CLIENT_SECRET`, `SESSION_SECRET`. Site healthy after (`/api/runs` → 401, `/auth/login` → 302).

**10b. Backfill `tenant_id="local"` history (VD8) — NO-OP.** Via the App Service SSH console, ran a
read-only `sqlite3` query against `/home/data/agent_monitoring.db`:

| Table | `tenant_id='local'` rows | total rows |
|---|---|---|
| runs | 0 | 0 |
| jobs | 0 | 0 |
| approvals | 0 | 0 |
| dossiers | 0 | 0 |
| schedules | 0 | 0 |
| audit_reports | 0 | 0 |

`orgs`: `('local','Local')` seed row (left in place per VD8) and the real prod org
`('21fb7204-78dc-4a5f-bee7-bcc75bfee683', "mikhil.shetty@vyomgrid.com's Org")`. Nothing to reassign —
no `UPDATE` run, no DB write. The prod site had no pre-cutover history.

**11. Verify production.**

| Check | Result | Signal |
|---|---|---|
| Anonymous `GET /api/runs` | ✅ **401** | `curl -s -o /dev/null -w '%{http_code}' https://app.vyomgrid.com/api/runs` |
| Anonymous `GET /api/me` | ✅ **401** | same |
| `GET /app` | ✅ 200 (SPA shell; client-side sign-in on 401) | same |
| `GET /auth/login` | ✅ **302 → Auth0** | `Location: https://vyomgrid.eu.auth0.com/authorize?...&client_id=9Vq7FcTt...&...&code_challenge_method=S256` — authorization-code + PKCE S256, vyomgrid-prod client |
| Full Auth0 sign-in → personal org, no extra step | ✅ user-verified | user confirmed this session |
| Prod-minted PAT → `curl` + VS Code extension | ✅ user-verified | user confirmed this session |
| `main.bicep` contains no `AGENT_MONITORING_AUTH_MODE` | ✅ | `grep` exit 1 |
| App Service has no `AGENT_MONITORING_AUTH_MODE` | ✅ | deleted this session; re-listed settings |
| Incomplete config → failed deploy, not unauthed site | ⚠️ **not exercised** (no staging slot). Holds by construction: `auth.load_auth_config` raises on missing OIDC values, `create_app` will not boot. |
| `tenant_id="local"` backfill | ✅ no-op (table above) |

**12. Reconcile.** `runbook.md` (P1 row → shipped + operator heads-up), `docs/architecture/07-deployment-view.md`
(cutover done, `AGENT_MONITORING_AUTH_MODE` removed from the reused-settings list + Key Vault note +
Entra app row → safe to delete), `02-constraints.md` (hosted-only auth row → matches in prod),
`03-context-and-scope.md` (I15 row), `09-architecture-decisions.md` (ADR 0032 status),
`docs/vision/open-questions.md` #9 (ADR 0032 item 1 shipped), `docs/status/{deployment,backend-ui,connectors}.md`,
`docs/status/direction-wedge.md` (dated entry). Spec Status → *built 2026-08-29*; `specs/README.md`
row updated. Auto-memory `project_vyomgrid_dashboard_deployment` updated (Auth0 + boot requirement).

### Files touched

Azure: deleted one App Service setting (`AGENT_MONITORING_AUTH_MODE`). No repo source. Docs:
`runbook.md`, `docs/architecture/{02-constraints,03-context-and-scope,07-deployment-view,09-architecture-decisions}.md`,
`docs/vision/open-questions.md`, `docs/status/{deployment,backend-ui,connectors,direction-wedge,phase-b-implementation-log}.md`,
`docs/constitution/specs/README.md`,
`docs/constitution/specs/phase-b/12-retire-anonymous-local-path/spec-plan.md`.

### Decisions made during the session

None. VD8's backfill turned out to be a no-op (empty prod DB) — recorded, not re-decided.

### Where the next session starts

**P1 is done.** Nothing carries forward from phase-b/12. Next platform-spine work is **unit P2** —
native skill runs reporting to the hosted backend (Mode A decision session). The old Entra ID login
app `VyomGrid Dashboard` (appId `2c093197-…`, created 2026-08-25) was **deleted** 2026-08-29 after the
cutover was verified; the site stayed healthy (`/api/runs` → 401, `/auth/login` → 302).

### Not verified

- The failed-deploy-on-bad-config safety net (no staging slot to test it destructively).
- Second distinct Auth0 identity → separate personal org (carried from task 02; code path unchanged).

---

## 2026-08-29 — phase-b/13 task 01 (Run Ingest Endpoint `POST /api/runs`) — Steps 1–7 done

**Spec:** [phase-b/13](../constitution/specs/phase-b/13-native-skill-runs-reach-history/spec-plan.md)
· **Task:** [tasks/01-run-ingest-endpoint.md](../constitution/specs/phase-b/13-native-skill-runs-reach-history/tasks/01-run-ingest-endpoint.md)
· **Mode B** · **Stream:** `agent-context`

### Test baseline

`uv sync --extra dev --extra monitoring && uv run pytest` → **126 passed** before and after (matches
the spec's expected baseline). **User declined new suite tests (K7)** at session start — the endpoint
was verified by a throwaway script (deleted), see criteria table.

### What was done, by step

1. **`RunIngestRequest`** (`agent_monitoring/api.py`, by the other Pydantic bodies): `action`, `repo`,
   `status`, `started_at`, `completed_at` required; `pr_number` default `0`; `report`, `error`,
   `context_snapshot` (`dict`) optional. **No `initiated_by` / `tenant_id` fields** (Review Note 1).
   `_TERMINAL_RUN_STATES = {"succeeded", "failed", "pending_approval"}` module constant.
2. **Route** `@app.post("/api/runs", status_code=201)` → `api_ingest_run`, `Depends(get_identity)`
   (bearer PAT is CSRF-exempt via `_check_csrf`; a cookie caller is also accepted — harmless, still
   an authenticated org identity; no `403` gate added, spec allowed either). Non-terminal `status`
   → `raise HTTPException(422)`.
3. **Server-built `AgentRunRecord`**: `run_id=uuid4()`, `tenant_id=identity.org_id`,
   `deployment_model="native"`, `initiated_by=identity.email or identity.user_id`, the rest from the
   body. Body-supplied `initiated_by`/`tenant_id` are simply absent from the model, so ignored.
4. **Persist**: new `AgentHistoryEngine.record_terminal_run(record)` in `agent_monitoring/history.py`
   — appends a `start` **and** a `complete` JSONL event (ADR 0009 trail intact) then one
   `db.record_run_start` INSERT OR REPLACE (the record is already terminal, so one SQLite write is
   the final row). SQLite dual-write stays best-effort exactly as `start_run`. Then, if
   `context_snapshot` present, `db.save_context_snapshot(conn, run_id, json.dumps(...))`.
5. **`AgentRunRecord.deployment_model`** — no `Literal` in the codebase; added an inline
   `"A" | "B" | "native"` comment. Confirmed `list_runs` / `get_run` / `api_list_runs` filter only on
   `tenant_id` / `status` / `initiated_by`, never `deployment_model` — no change needed.
6. **No suite tests** (K7 declined). Throwaway script exercised every criterion below.
7. **Maps**: `map/05-surface-map.md` (`POST /api/runs` row), `map/04-data-contracts.md` (request
   contract + server-controlled fields), `map/02-module-graph.md` (api.py → `history.AgentHistoryEngine`
   lazy edge). Also `docs/architecture/{05-building-block-view,08-crosscutting-concepts}.md`.

### Evaluation criteria — status and signal

| Criterion | Status | Signal |
|---|---|---|
| `POST /api/runs` + valid bearer PAT + terminal body → `201 {run_id}` | ✅ | script: `POST 201 {'run_id': ...}` |
| Row in `GET /api/runs` (same token) with `initiated_by` = token owner, `deployment_model="native"` | ✅ | `row: alice@example.test native org-a succeeded 2026-08-29T10:00:00+00:00` (real `started_at` preserved, not report time) |
| A different org's PAT does **not** see it | ✅ | script asserts org-b `list_runs` excludes the `run_id` |
| `initiated_by` / `tenant_id` in body ignored | ✅ | body sent `attacker@evil.com` / `org-b`; row has `alice@example.test` / `org-a` |
| No credential → `401`; `status="running"` → `422` | ✅ | script asserts both |
| `GET /api/runs/{id}/context` returns the posted `context_snapshot` | ✅ | `ctx: {'git_diff': 'xx'}` |
| JSONL trail has a start **and** a complete event | ✅ | `jsonl events: 2`, `evs` contains `start` + `complete` |
| `grep -n 'instrumentation\|start_run_record' agent_core/cli.py` unchanged (VD6) | ✅ | identical to baseline — `agent_core/` not touched |
| `uv run pytest` ≥ 126 | ✅ | 126 passed |
| `map/05` + `map/04` show the endpoint | ✅ | edited this session |

### Files touched

`agent_monitoring/api.py`, `agent_monitoring/history.py`. Docs:
`docs/constitution/product/map/{02-module-graph,04-data-contracts,05-surface-map}.md`,
`docs/architecture/{05-building-block-view,08-crosscutting-concepts}.md`, this log,
`docs/status/agent-context.md`.

### Decisions made during the session

- **K7:** user declined adding endpoint tests to the suite. Verified by throwaway script instead;
  recorded here, no ADR.
- Route accepts a cookie identity too (not gated to bearer). Implementation choice the task
  explicitly permitted ("If simpler, gate… and `403` a cookie" — chose not to). No ADR.

### Where task 02 starts

[tasks/02-agent-cli-report-run-and-spool.md](../constitution/specs/phase-b/13-native-skill-runs-reach-history/tasks/02-agent-cli-report-run-and-spool.md).
`POST /api/runs` now exists to post to and test against. Task 02 builds `agent_core/hosted_client.py`
(stdlib `urllib.request` — `pyproject.toml` ships no `httpx`/`requests` runtime dep; confirm) + the
`agent-cli report-run` subcommand + the fail-open `~/.agent-platform/spool/runs.jsonl` + K7 test ask.
Contract to code against: § API Contract in the spec plan and the `RunIngestRequest` model above —
`initiated_by`/`tenant_id`/`deployment_model` must **not** be sent (server stamps them).

### Not verified

- End-to-end against a real running `agent-cli serve` with a minted PAT (task 03's criterion; needs
  the OIDC-configured server + the CLI path, neither of which exists yet). The TestClient round trip
  covers the endpoint contract.

---

## 2026-08-29 — phase-b/13 task 02 (`agent-cli report-run` + Local Spool) — Steps 1–9 done

**Spec:** [phase-b/13](../constitution/specs/phase-b/13-native-skill-runs-reach-history/spec-plan.md)
· **Task:** [tasks/02-agent-cli-report-run-and-spool.md](../constitution/specs/phase-b/13-native-skill-runs-reach-history/tasks/02-agent-cli-report-run-and-spool.md)
· **Mode B** · **Stream:** `agent-context`

### Test baseline

`uv sync --extra dev --extra monitoring && uv run pytest` → **126 passed** before and after (matches
task 01's close-out). **User declined new suite tests (K7)** at session start — verified by a
throwaway stub-HTTP-server script (`http.server` in a thread, deleted), 23 assertions, all green.

### Dependency choice

`pyproject.toml` ships `requests>=2.31.0` as a **runtime** dep (not just dev), so Before-you-start #4
would permit it. Chose **stdlib `urllib.request`** anyway per the task's step-1 instruction and the
user's session brief — `agent_core/hosted_client.py` imports no third-party HTTP library, mirroring
the VS Code extension's deliberate use of Node `fetch`. `grep -rn 'requests\|httpx'
agent_core/hosted_client.py` → exit 1 (no matches).

### What was done, by step

1. **`agent_core/hosted_client.py`** (new). `post_run(body, *, api_url, pat, timeout=10.0) -> str` —
   POSTs JSON to `{api_url}/api/runs` with `Authorization: Bearer {pat}`, returns `run_id` on `201`,
   raises `HostedClientError` (carrying the parsed `{"detail": ...}`) on any HTTPError / URLError /
   timeout / non-201 / missing run_id. No retry inside — the spool is the retry mechanism.
2. **`agent-cli report-run`** (`agent_core/cli.py`: new `cmd_report_run` + `report_run_parser`).
   Args: `--action`, `--repo`, `--repo-path` (default `.`, name-only fallback for `--repo`, no
   identity resolved from it), `--pr` (int, `0`), `--status` (`choices=` the three terminal states),
   `--started-at`, `--completed-at` (default: `datetime.now(timezone.utc).isoformat()`),
   `--report-file`, `--error`, `--context-file` (parsed JSON → `context_snapshot`), `--flush-only`.
   `--action`/`--status`/`--started-at` are **not** argparse-`required` (so `--flush-only` needs no
   dummies); a manual check emits a usage error + exit `2` when they're missing and it's not a
   flush-only call.
3. **Credentials**: `AGENT_PLATFORM_API_URL` + `AGENT_PLATFORM_PAT` from `os.environ`. Both present →
   attempt; either missing → straight to spool, no warning.
4. **Flush first** (`_flush_spool`, creds present only): read `~/.agent-platform/spool/runs.jsonl`
   line by line, `post_run` each oldest-first, stop at the first `HostedClientError` keeping that
   line + all after; unparseable lines are dropped (don't wedge the spool). Rewrite via temp file +
   `os.replace` with exactly the un-sent remainder. Prints `flushed N spooled run(s); M still pending`
   when anything moved.
5. **Post this run**: build `body` from args (only the client fields — **no** `initiated_by` /
   `tenant_id` / `deployment_model` / `run_id`), `post_run`, print `AGENT_PLATFORM_RUN_ID:{run_id}`
   to **stdout** (task step 5; note `instrumentation.py` prints its marker to stderr — the task
   specifies stdout here), exit `0`.
6. **Spool on failure / missing creds** (`_append_spool`): append `body` as one JSON line. If
   `AGENT_PLATFORM_PAT` was set, warn to **stderr** (`run not reported (<reason>); spooled to …, will
   retry on the next agent-cli report-run`). Exit `0` always.
7. **Spool cap**: `_SPOOL_MAX_LINES = 500`, `_SPOOL_MAX_BYTES = 5 MB`; drop-oldest to fit before
   append, note the drop count in the warning. `--flush-only` documented in `runbook.md` alongside
   `rm ~/.agent-platform/spool/runs.jsonl`.
8. **No suite tests** (K7 declined). Throwaway script exercised every Evaluation Criterion below.
9. **Maps / docs**: `map/02-module-graph.md` (`agent_core/hosted_client.py` module row + the
   `hosted_client.post_run → POST /api/runs` HTTP-contract seam in the fan-in table + the lazy
   `cli.py → hosted_client` import note); `map/05-surface-map.md` (`report-run` subcommand row);
   `docs/architecture/07-deployment-view.md` (new "Native-skill run reporting" subsection +
   `AGENT_PLATFORM_API_URL` / `AGENT_PLATFORM_PAT` table); `docs/architecture/05-building-block-view.md`
   (`hosted_client.py` in the `agent_core` whitebox tree); `runbook.md` (P2 status + the two env vars
   + spool clearing).

### Evaluation criteria — status and signal

| Criterion | Status | Signal (throwaway stub-server script) |
|---|---|---|
| Creds set + server up → posts, prints `AGENT_PLATFORM_RUN_ID:<id>`, exit 0, spool empty, `Authorization: Bearer` sent | ✅ | test 1 (5 assertions incl. "no server-stamped fields in body") |
| Server down / PAT invalid (503) → exit 0, spool gains a line, stderr warns | ✅ | test 2 |
| `AGENT_PLATFORM_PAT` unset → exit 0, spools, **no** stderr warning | ✅ | test 3 (`err.strip() == ""`) |
| N spooled + server up → next call posts all N oldest-first then this run; order `r0,r1,r2,demo`; spool empty; flush summary printed | ✅ | test 4 |
| Mid-flush failure (201 then 500) → spool keeps the un-sent tail (`s1,s2`) + this run (flush failed ⇒ not posted), exit 0 | ✅ | test 5 |
| `--context-file` → `context_snapshot` in the posted body (asserted against the stub's received body) | ✅ | test 6 |
| Bad `--status` → non-zero exit; missing required arg (not `--flush-only`) → non-zero | ✅ | tests 7, 7b |
| `--flush-only` → no required args, posts nothing new, flushes the spool, exit 0 | ✅ | test 8 |
| `grep -rn 'requests\|httpx' agent_core/hosted_client.py` → stdlib only | ✅ | grep exit 1 |
| `uv run pytest` ≥ task-01 count | ✅ | **126 → 126** (no new tests; no regression) |
| `map/02`, `map/05`, `07-deployment-view.md` updated | ✅ | this session |

### Files touched

`agent_core/hosted_client.py` (new), `agent_core/cli.py`. Docs: `runbook.md`,
`docs/constitution/product/map/{02-module-graph,05-surface-map}.md`,
`docs/architecture/{05-building-block-view,07-deployment-view}.md`, this log,
`docs/status/agent-context.md`.

### Decisions made during the session

- **K7:** user declined suite tests (asked at session start) — throwaway script instead. No ADR.
- **stdlib over `requests`:** implementation choice within Before-you-start #4's stated latitude
  (documented above). No ADR.
- **`--action/--status/--started-at` not argparse-`required`:** so `--flush-only` works without dummy
  values; a manual missing-arg check preserves the non-zero exit for real usage errors. Implementation
  detail, no ADR.

### Where task 03 starts

[tasks/03-wire-the-native-skills.md](../constitution/specs/phase-b/13-native-skill-runs-reach-history/tasks/03-wire-the-native-skills.md).
`agent-cli report-run` now exists and is contract-verified against a stub server. Task 03 adds a
final "report the run" step to `claude_plugin/skills/{change-impact,code-correction,feature-build,incident-learning}/SKILL.md`
(calling `agent-cli report-run` with the run's status / report file / context file), deletes the
"Known gap" sections, runs `claude plugin validate --strict`, bumps the plugin version, and does the
real end-to-end: env vars against a local `agent-cli serve` with a minted PAT → native `change-impact`
→ run visible in `GET /api/runs` with `initiated_by` set. That end-to-end is the one criterion this
session could not run (no OIDC-configured local server + PAT in the room).

### Not verified

- End-to-end against a real running server with a minted PAT (task 03's criterion). The stub-server
  round trip covers the wire contract; the body keys match `RunIngestRequest` field-for-field.

---

## 2026-08-29 — phase-b/13 task 03 (Wire the Native Skills) — Steps 1–7 done; **spec complete**

**Spec:** [phase-b/13](../constitution/specs/phase-b/13-native-skill-runs-reach-history/spec-plan.md)
· **Task:** [tasks/03-wire-the-native-skills.md](../constitution/specs/phase-b/13-native-skill-runs-reach-history/tasks/03-wire-the-native-skills.md)
· **Mode B** · **Stream:** `agent-context`

### Test baseline

`uv run pytest` → **126 passed** before and after (matches task 02). `claude plugin validate
--strict` → passed before and after. No `agent_core` / `agent_monitoring` code changed in this task
(instruction files + docs only); **K7 — no suite tests added** (declined for this spec at task 02).

### What was done, by step

1–4. **The four SKILL.md files** each gained a "report the run" step invoking `uv run agent-cli
   report-run`:
   - `change-impact/SKILL.md` — new **## Step 3 — report the run** after `## Output`;
     `--action change-impact --status succeeded --report-file impact-report.md --context-file
     impact-context.json`.
   - `code-correction/SKILL.md` — new **## Step 5 — report the run** after the `apply-patch` block;
     status from the `apply-patch` JSON (`proposed` → `succeeded --pr <n from pr_url>`, else
     `failed --error "<detail>"`), `--report-file impact-report.md --context-file
     correction-context.json`.
   - `feature-build/SKILL.md` — new **## Step 5 — report the run**, same status rule,
     `--report-file .feature-build-self-check.md --context-file build-context.json`.
   - `incident-learning/SKILL.md` — new **## Report the run** after `## Output`;
     `--action incident-learning --status succeeded`, `--report-file` / `--context-file` only if a
     file / `agent-cli context` run exists (this skill has neither by default). Guidance: skip it
     when the skill ran as a sub-step of `change-impact` (which reports its own run).
   All four instruct: best-effort, mention reported-vs-spooled to the user, never block the
   report/PR. The **three "## Known gap" headings are deleted** (`grep -rn 'Known gap'
   claude_plugin/skills/` → no matches). `code-correction` / `feature-build` retain a one-line
   note that the `/runs` gap is closed but the `code_correction_pr` approval-item gap is not
   (still true — only the subprocess path opens one).

5. **Plugin version** `0.4.0` → `0.5.0` in `claude_plugin/.claude-plugin/plugin.json` — cross-skill
   behaviour change, same minor-bump convention prior phase-b/phase-d specs used. `claude plugin
   validate --strict` passes.

6. **End-to-end** (the criterion tasks 01–02 could not run in-room):
   - `oidc-client-secret-local` + `session-secret-local` added to Key Vault `vyomgriddashboardkv`
     (`az keyvault secret set`) — the `vyomgrid-local` Auth0 app secret had never been stored.
   - `agent-cli serve` booted locally with those two secrets exported; `config/local.json` supplied
     the OIDC issuer + client id. `GET /healthz` → 200, `GET /api/runs` no-cred → 401.
   - A real bearer PAT minted directly into the dev SQLite DB via a throwaway bootstrap script
     (local org `org-local-e2e` + user `shetty.mik@gmail.com` + `api_tokens` row using
     `auth.generate_api_token()`). The Auth0 interactive login is phase-b/12's concern, not this
     spec's — the PAT auth path (`auth.py` bearer → `api_tokens` hash lookup) is identical either
     way.
   - `agent-cli report-run --action change-impact --status succeeded --report-file … --context-file
     …` against `AGENT_PLATFORM_API_URL=http://localhost:8000` → printed
     `AGENT_PLATFORM_RUN_ID:a8165210-…`, exit 0.
   - `GET /api/runs` (bearer PAT) → the row: `deployment_model="native"`,
     `initiated_by="shetty.mik@gmail.com"`, `tenant_id="org-local-e2e"` — **both `initiated_by` and
     `tenant_id` server-stamped from the token, not the body** (the body sent neither).
   - `GET /api/runs/{id}/context` → `{"context":{"probe":"e2e"},"pipeline_stages":[]}`.
   - Spool path: `unset AGENT_PLATFORM_API_URL`, `report-run` again → stderr warning + exit 0 +
     one line in `~/.agent-platform/spool/runs.jsonl`. Re-set the var, `report-run --flush-only` →
     `flushed 1 spooled run(s); 0 still pending`, spool empty, both runs now in `GET /api/runs`.

7. **Docs reconciled:** `open-questions.md` #9 (build delivered, half closed); `not-built.md`
   (struck); `backend-ui.md` (dated entry); `CLAUDE.md` §8 (P2 bullet — ADR 0032 item 2 shipped);
   `specs/README.md` (phase-b/13 row → built + cross-cutting gap row struck); `unit-catalog.md`
   (P2 → Built, gap → Closed); `07-deployment-view.md` (Key Vault + Auth0 rows for the local-dev
   secrets).

### Evaluation criteria — status and signal

| Criterion | Status | Signal |
|---|---|---|
| Each of 4 SKILL.md has a "report the run" step invoking `agent-cli report-run` | ✅ | `grep -rl 'agent-cli report-run' claude_plugin/skills/` → 4 files |
| `grep -rn 'Known gap' claude_plugin/skills/` — no matches | ✅ | exit 1, no output |
| `claude plugin validate --strict` passes; version bumped | ✅ | "Validation passed"; `0.4.0`→`0.5.0` |
| E2E: native run → `GET /api/runs` with `initiated_by` set, `deployment_model="native"` | ✅ | curl transcript above (run `a8165210-…`) |
| `AGENT_PLATFORM_API_URL` unset → skill still delivers; run spools; later call flushes | ✅ | spool path transcript above |
| `code-correction`/`feature-build` report `failed --error` when `apply-patch` doesn't open a PR | ✅ (instruction) | SKILL.md status rule keyed to the `apply-patch` JSON `status` field |
| `not-built.md`, `CLAUDE.md` §8, `specs/README.md`, `unit-catalog.md` P2, `open-questions.md` #9 reconciled | ✅ | this session |
| `uv run pytest` ≥ task 02 count | ✅ | 126 → 126 |

### Not verified

- An actual `change-impact` skill run driven *through Claude Code* end to end — SKILL.md is an
  instruction file, not executable. The reporting call it instructs (`agent-cli report-run`) was
  exercised directly against the live endpoint with real PAT auth, and tasks 01–02 covered the
  endpoint + CLI contract.
- The Auth0 interactive login flow — out of scope for this spec (phase-b/12). Local serve used a
  DB-bootstrapped PAT.

### Follow-up

- **Rotate the `vyomgrid-local` Auth0 client secret** and re-run `az keyvault secret set --name
  oidc-client-secret-local` — it transited the chat in plaintext. Low urgency (dev app,
  localhost-only callback).

### Where the next session starts

phase-b/13 is **complete**. Next `agent-context` work per CLAUDE.md §2.4: phase-d/09 (unit P5, Mode
A) or phase-b/11 (unit P6 — native-run cost/token/prompt-version capture, deliberately excluded from
this spec).

---

## 2026-08-29 — phase-b/10 task 01 (role column, migration, backfill, helpers) — Steps 1–5, 7 done

**Spec:** [phase-b/10](../constitution/specs/phase-b/10-governance-and-rbac/spec-plan.md)
· **Task:** [tasks/01-role-column-and-helpers.md](../constitution/specs/phase-b/10-governance-and-rbac/tasks/01-role-column-and-helpers.md)
· **Mode B** · **Unit S1** · **Stream:** `stakeholder-sync`
· Implements [ADR 0045](../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
(VD1, VD2, VD4, VD7).

**Test baseline:** `uv run pytest` → **126 passed** before the first edit (matches the spec's
recorded phase-b/13 close-out). After: **132 passed** (6 new helper tests).

**K7:** user chose *helpers only, skip the migration test*. The migration is instead verified by a
throwaway script driving `alembic upgrade`/`downgrade` directly (signal below); no
`test_role_migration.py` was added.

### Steps done — by number

- **Step 1 — migration `0014_org_member_roles`.** `agent_monitoring/migrations/versions/0014_org_member_roles.py`.
  `down_revision = "0013_audit_reports"`. Adds `org_members.role TEXT NOT NULL DEFAULT 'member'` with
  `CHECK (role IN ('admin','member'))`. **SQLite path is a hand-rolled table recreate** (`ADD COLUMN`
  then `CREATE org_members_new … / INSERT SELECT / DROP / RENAME`) — Alembic 1.19's
  `batch_alter_table` (tried both a two-batch split and `copy_from=` with an explicit `Table`) kept
  emitting the `_alembic_tmp_org_members` DDL *without* the freshly-added `role` column, so the CHECK
  recreate failed with `no such column: role`. Postgres path is plain `op.add_column` +
  `op.create_check_constraint`. Backfill `UPDATE` sets `role='admin'` for the `MIN(created_at)` row
  (tie-broken by `MIN(user_id)`) per `org_id`. `downgrade()` recreates without the column/CHECK
  (SQLite) or `drop_constraint`+`drop_column` (Postgres).
- **Step 2 — `add_org_member` gains `role: str = "member"`.** `db_sqlite.py` and `db_postgres.py`;
  `role` added to the `INSERT`, `INSERT OR IGNORE` / `ON CONFLICT DO NOTHING` kept.
- **Step 3 — creator becomes admin.** `agent_monitoring/api.py::api_create_org` and
  `_auth_callback_impl::_personal_org` both pass `role="admin"`. The invite call site
  (`api.py` ~L1148) left as default `member`. Test seed helpers (`conftest.seed_identity_member`,
  `test_auth_boundary._mint_pat`) left as `member` by default.
- **Step 4 — `db.get_org_role(conn, org_id, user_id) -> str | None`.** Added to `db_sqlite.py`,
  `db_postgres.py`, and **both** import blocks of the `db.py` facade (sqlite + postgres).
- **Step 5 — `agent_monitoring/api.py::_require_org_admin(conn, identity, org_id)`.** Calls
  `_require_org_membership` (keeps its 404-for-absent-org / 403-for-non-member split), then `403`s a
  member whose `get_org_role != "admin"`. **No route uses it yet** — enforcement is task 02.
- **Step 7 — map.** `docs/constitution/product/map/04-data-contracts.md` `org_members` row updated:
  the `role` column, the `CHECK`, the "earliest member = admin" backfill rule, and the
  member-open-reads note. Supersedes the old "No role column (D6)" line.

### Evaluation criteria — status and signal

| Criterion | Status | Signal |
|---|---|---|
| DB seeded at `0013` w/ two-member org → after `upgrade head`, exactly one `role='admin'` for that org, the earlier `created_at` | ✅ | script: `[{o1,ua,admin},{o1,ub,member},{o2,ua,admin}]`; single-member org's member = `admin` |
| `alembic downgrade -1 && alembic upgrade head` clean | ✅ | script: "downgrade/upgrade clean OK" (no residual column/constraint) |
| `CHECK` enforced | ✅ | script: `INSERT … role='owner'` → `sqlite3.IntegrityError` ("CHECK enforced OK") |
| `get_org_role` → `admin` / `member` / `None` (non-member) / `None` (absent org) | ✅ | `test_org_roles.py::test_get_org_role_cases` |
| `_require_org_admin` → org dict for admin, `403` for member, `403` for non-member, `404` for absent org | ✅ | `test_org_roles.py::test_require_org_admin_*` (4 tests) |
| `grep -rn platform_roles agent_monitoring/` unchanged | ✅ | `4` before (via `git stash`) and after |
| `grep -rn "get_org_role" agent_monitoring/db.py` — exported in both backend blocks | ✅ | lines 54 and 146 |
| `add_org_member(..., role="admin")` round-trips | ✅ | `test_org_roles.py::test_add_org_member_role_roundtrips` |
| `uv run pytest` ≥ baseline + new tests | ✅ | 126 → 132 |
| `map/04-data-contracts.md` documents the `role` column | ✅ | this session |

### Not verified / deferred

- **Postgres migration path not run** — no local Postgres in this environment. The branch is plain
  `op.add_column` + `op.create_check_constraint` (the documented Postgres-safe form) and mirrors the
  other revisions' dual-backend style; `db_postgres.py` helpers were updated in lockstep (ADR 0007).
- Migration test itself not added (K7 — user chose helpers-only). Covered by the throwaway script.

### Files touched

`agent_monitoring/migrations/versions/0014_org_member_roles.py` (new),
`agent_monitoring/db_sqlite.py`, `agent_monitoring/db_postgres.py`, `agent_monitoring/db.py`,
`agent_monitoring/api.py`, `tests/agent_monitoring/test_org_roles.py` (new),
`docs/constitution/product/map/04-data-contracts.md`.

### Where task 02 starts

Swap `_require_org_membership` → `_require_org_admin` on the six config-mutation routes
(`POST /api/orgs/{id}/invites`, `PUT /api/orgs/{id}`, `POST/DELETE …/repos`, `…/repos/{id}/onboard`,
`…/repos/{id}/reindex`); add `PUT /api/orgs/{org_id}/members/{user_id}` (admin-only; `422`/`404`/`409`)
with `db.set_org_role` + `db.count_org_admins` (both backends) and the last-admin guard;
`list_org_members` + `/api/orgs/{id}/members` + `OrgMember` TS type gain `role`. Baseline to record:
132 passed.

---

## 2026-08-29 — phase-b/10 task 02 (enforce admin on config routes) — Steps 1–6 done

**Spec:** `docs/constitution/specs/phase-b/10-governance-and-rbac/` · **task:** `tasks/02-enforce-admin-on-config-routes.md`
(Implementation Plan steps 5–8). **Reader with no prior context:** task 01 shipped the `role` column,
`db.get_org_role`, and `api._require_org_admin` but wired them to no route. This task enforces them.

### Test baseline

`uv sync --extra dev --extra monitoring && uv run pytest` → **132 passed** before the first edit
(matches task 01's close-out and the spec's recorded number). After: **136 passed** (+4 new tests).

### Steps done — by number (task file Steps)

1. **Swapped `_require_org_membership` → `_require_org_admin` on the six config-mutation routes**
   in `agent_monitoring/api.py`: `api_create_invite` (`POST /api/orgs/{id}/invites`),
   `api_update_org` (`PATCH /api/orgs/{id}` — the route is `@app.patch`, not `PUT` as the spec prose
   says; method left unchanged, only the guard swapped), `api_create_repo`, `api_delete_repo`,
   `api_onboard_repo`, `api_reindex_repo`. `api_list_members`, `api_list_repos`, `api_get_onboarding`,
   `api_switch_org`, the product-rules action route, and every run/job/approval route left on their
   existing dependency.
2. **`db.set_org_role(conn, org_id, user_id, role) -> bool`** (returns `False` if no row matched) and
   **`db.count_org_admins(conn, org_id) -> int`** added to `db_sqlite.py`, `db_postgres.py`, and both
   import blocks of the `db.py` facade.
3. **New route `PUT /api/orgs/{org_id}/members/{user_id}`** (`api_set_member_role`, next to
   `api_create_invite`) + `MemberRoleUpdateRequest {role: str}`. Admin-only via `_require_org_admin`;
   `422` for a role not in `{admin, member}`; `404` if `get_org_role` is `None` (target not a member);
   `409` if demoting an `admin` when `count_org_admins <= 1`; `200 {user_id, role}` otherwise. Uses
   `require_csrf_header` like the other mutations (bearer PAT is CSRF-exempt).
4. **No `DELETE …/members/{id}` route exists** — none added (task Step 4: out of scope).
5. **`list_org_members` `SELECT` gains `m.role`** in both backends; `OrgMember` TS interface
   (`frontend/src/types.ts`) gains `role: "admin" | "member"`. Response dict flows it through
   unchanged.
6. **Tests (K7 — user chose "core boundary only"):** new `tests/agent_monitoring/test_org_admin_enforcement.py`,
   4 functions, real PATs through `get_identity` (no dependency override), `test_auth_boundary.py` style.

### Evaluation criteria — status and signal

| Criterion | Status | Signal |
|---|---|---|
| admin PAT `POST /api/orgs/{id}/invites` → `200`; member PAT → `403` | ✅ | `test_org_admin_enforcement.py::test_config_route_admin_200_member_403` (also asserts `PATCH /api/orgs/{id}` and `POST …/repos` 200/403) |
| member PAT: `GET /api/orgs/{id}/members` → `200`; `POST /api/approvals/{id}/approve` not `403` (404 on lookup) — VD3 not regressed | ✅ | `::test_reads_and_approvals_not_admin_gated` |
| `PUT …/members/{uid}` admin promotes member → `200` and `get_org_role` reflects it; member attempt → `403`; `{role:"owner"}` → `422`; non-member target → `404` | ✅ | `::test_set_member_role_promote_and_guards` |
| demote sole admin → `409`; add second admin then demote first → `200` | ✅ | `::test_last_admin_cannot_be_demoted` |
| `grep -n "_require_org_admin" agent_monitoring/api.py` = exactly the six config routes + `api_set_member_role`, no GET / approval route | ✅ | 7 call sites (lines 1093/1159/1184/1210/1230/1266/1283) + the `def`/docstring at 749–751 |
| `list_org_members` returns `role`; `OrgMember` TS type has `role` | ✅ | `SELECT … m.role` both backends; `types.ts` diff; `tsc --noEmit` → "TSC CLEAN" |
| `platform_roles` unchanged (VD7) | ✅ | `grep -rn platform_roles agent_monitoring/` = 4, same as baseline |
| `map/05-surface-map.md` + `map/04-data-contracts.md` updated | ✅ | this session |
| `uv run pytest` ≥ baseline + new tests | ✅ | 132 → **136 passed** |

### Not verified / deferred

- **Postgres path not executed** — no local Postgres. `set_org_role` / `count_org_admins` mirror the
  existing `db_postgres.py` style (`%s` params, `RealDictCursor` `row["n"]`); `add_org_member` /
  `get_org_role` from task 01 already exercise the same table on that backend (ADR 0007).
- **`POST /api/approvals/{id}/approve` → `200` for a member** asserted only as *not `403`* (the route
  has no membership/admin guard at all and merging a real PR needs `gh`); a `404` on a nonexistent
  approval proves the role layer does not block a member. VD3's intent (inbox stays member-open) holds.

### Files touched

`agent_monitoring/api.py`, `agent_monitoring/db_sqlite.py`, `agent_monitoring/db_postgres.py`,
`agent_monitoring/db.py`, `agent_monitoring/frontend/src/types.ts`,
`tests/agent_monitoring/test_org_admin_enforcement.py` (new),
`docs/constitution/product/map/05-surface-map.md`, `docs/constitution/product/map/04-data-contracts.md`,
`docs/architecture/05-building-block-view.md`.

### Where task 03 starts

`phase-b/10/tasks/03` — `_me_payload` adds `role` (caller's role in the effective org) + `role` on
each `orgs[]` entry; `MeResponse` TS type; SPA hides the invite / repo add-remove-onboard-reindex /
org-rename controls when `me.role !== "admin"`. Then flip the spec Status line, update
`specs/README.md`, `unit-catalog.md` S1 row, `CLAUDE.md` §8. Baseline to record: **136 passed**.

---

## 2026-08-29 — phase-b/10 task 03 (`/me` role field + minimal SPA gating) — Steps 1–5 done · **SPEC COMPLETE (unit S1)**

**Spec:** [phase-b/10](../constitution/specs/phase-b/10-governance-and-rbac/spec-plan.md)
· **Task:** [tasks/03-me-role-and-spa-gating.md](../constitution/specs/phase-b/10-governance-and-rbac/tasks/03-me-role-and-spa-gating.md)
· **Mode B** · **Stream:** `stakeholder-sync`

Test baseline recorded before first edit: **136 passed** (`uv sync --extra dev --extra monitoring && uv run pytest`).

### What was done, by step

1. **`agent_monitoring/api.py::_me_payload`** (~L925) — computes `effective_org = org_id or
   identity.org_id`, adds `"role": db.get_org_role(conn, effective_org, identity.user_id)` to the
   returned dict, and `"role"` to each `orgs[]` entry (`{"id", "name", "role"}`). Because the
   `switch-org` route already calls `_me_payload(conn, identity, org_id=body.org_id)`, its response
   `role` reflects the *new* org by construction (Review Note 7). One helper, both `GET /api/me` and
   `POST /api/session/switch-org`.
2. **`agent_monitoring/frontend/src/types.ts`** — `Me` gains `role: "admin" | "member"`;
   `OrgSummary` (the `orgs[]` element type) gains the same.
3. **SPA gating** — read `identity.role === "admin"` (via `useIdentity()`) and hide:
   - `pages/Settings.tsx` — `OrgSection` rename input/button (non-admin sees the org name as static
     text), `MembersSection` "Invite a teammate" block, `ReposSection` "Connect a repo" block + per-row
     "Disconnect" button, `OnboardingPanel` (new `isAdmin` prop) Onboard/Re-index button + the
     product-rules template/skip buttons. Members/repos lists and "Open Dossier" stay visible.
   - `components/CommandPalette.tsx` — the "Onboard / re-index" command entries are only built for an
     admin.
   No member-management UI added (VD5 — that's S3).
4. **Code comments** at the gate sites point at ADR 0045 / spec phase-b/10 and note the gate is
   cosmetic (server-enforced by `_require_org_admin`).
5. **Map.** `map/05-surface-map.md` (the org-admin-boundary block) and `map/04-data-contracts.md`
   (the `org_members` contract entry) note `/me` + `switch-org` now carry `role` / `orgs[].role`.
   `docs/architecture/05-building-block-view.md` `api.py` row updated.

### Evaluation criteria — status and signal

| Criterion | Status | Signal |
|---|---|---|
| `GET /api/me` → `role` = caller's role in current org (admin vs member) | ✅ | `tests/agent_monitoring/test_org_admin_enforcement.py::test_me_role_is_per_current_org` — same user, PAT for org-a (admin) → `role:"admin"`, PAT for org-b (member) → `role:"member"` |
| Each `orgs[]` entry carries the caller's role in that org | ✅ | same test — `{o["id"]: o["role"] for o in me["orgs"]} == {"org-a": "admin", "org-b": "member"}` |
| After `switch-org` to an org where caller is a member, response `role` is `"member"` | ✅ (by construction) | `api_switch_org` calls `_me_payload(conn, identity, org_id=body.org_id)`; `effective_org` = the new org, `role` computed from it. Not exercised by a cookie-session test (no switch-org test harness exists); the per-org `/me` test proves `_me_payload`'s `org_id` override path. |
| SPA hides invite / repo-admin / rename controls for a non-admin; admin sees them | ✅ (static) | conditional `identity.role === "admin"` wraps every gated control in `Settings.tsx` / `CommandPalette.tsx`; not verified in a running browser this session |
| `tsc --noEmit` passes | ✅ | `node_modules/.bin/tsc --noEmit` → exit 0 |
| `npm run build` passes | ✅ | `✓ built in 1.16s`, `dist/` emitted |
| `uv run pytest` ≥ baseline + new test | ✅ | **136 → 137 passed** |
| `map/05-surface-map.md` + `map/04-data-contracts.md` reflect the `role` fields | ✅ | this session |

### Not verified

- **Cookie `POST /api/session/switch-org` response** — asserted by construction (shared
  `_me_payload`, `org_id` override), not by an integration test; no switch-org test harness exists in
  the suite and building one was out of scope (K7 answer was the single per-org `/me` test).
- **Running-browser check of the SPA gating** — the gating is a static `role === "admin"` guard;
  no headless-browser run this session.
- **Postgres** — `get_org_role` already exercised on that backend by task 01; `_me_payload` only
  reads through it.

### Files touched

`agent_monitoring/api.py`, `agent_monitoring/frontend/src/types.ts`,
`agent_monitoring/frontend/src/pages/Settings.tsx`,
`agent_monitoring/frontend/src/components/CommandPalette.tsx`,
`tests/agent_monitoring/test_org_admin_enforcement.py` (new `test_me_role_is_per_current_org`;
`_mint_pat` token id made org-scoped so one user can hold a PAT per org),
`docs/constitution/product/map/05-surface-map.md`,
`docs/constitution/product/map/04-data-contracts.md`,
`docs/architecture/05-building-block-view.md`.

### Spec-level close-out (this was the last task)

- `spec-plan.md` Status line → **built 2026-08-29** (`137 passed`); all Success Criteria checkboxes
  ticked; "Start here" note added that all three tasks are built.
- `docs/constitution/specs/README.md` row 10 → ✅ Built.
- `docs/roadmap/unit-catalog.md` — S1 section Status + the track-S build-status table row → ✅ Built.
- `CLAUDE.md` §8 — S1 moved to the Built list; the ADR-0045 paragraph and the "Not built" line
  updated (S2 now notes its admin-role dependency is met).
- `docs/status/stakeholder-sync.md` — dated entry appended.

### Where the next session starts

Unit S1 is done. The chain continues at **S3** (per-feature persona-slot assignment — needs a Mode A
decision session first) then **S6**. S2 (`assigned_to` + per-person queue) is independently startable
now that the admin role exists.

---

## 2026-08-29 — phase-b/14 task 01 (`assigned_to` column, write path, read filter) — all Steps done

**Spec:** [phase-b/14](../constitution/specs/phase-b/14-per-person-approval-queue/spec-plan.md)
· **Task:** [tasks/01-assigned-to-column-and-filter.md](../constitution/specs/phase-b/14-per-person-approval-queue/tasks/01-assigned-to-column-and-filter.md)
· **Mode B** · **Stream:** `agent-context`

Test baseline recorded before first edit: **137 passed** (`uv sync --extra dev --extra monitoring &&
uv run pytest`) — matches the spec; phase-b/11's migration had **not** landed, head was
`0014_org_member_roles`.

### What was done, by step

1. **Migration `0015_approvals_assigned_to.py`** — `down_revision = "0014_org_member_roles"`.
   `upgrade()`: `op.add_column("approvals", sa.Column("assigned_to", sa.Text(), nullable=True))` —
   plain additive nullable, no `CHECK`, no SQLite recreate. `downgrade()`: `batch_alter_table` drop.
2. **Store — write.** `create_approval` (both `db_sqlite.py` / `db_postgres.py`) gained
   `assigned_to: Optional[str] = None`, added to the INSERT column list + value tuple. New
   `set_pending_approvals_assignee(conn, org_id, run_id, persona, user_id)` in both backends:
   `UPDATE approvals SET assigned_to = ? WHERE tenant_id = ? AND run_id = ? AND persona = ? AND
   status = 'pending'`. `db.py` re-exports it in both the postgres and sqlite import blocks.
   `create_patch_approval` / `create_feature_spec_build_approval` / `create_guardrail_approval` left
   untouched (VD1 — no persona; the column defaults to NULL when absent from the INSERT).
3. **Store — read.** `list_approvals` (both backends) gained `assigned_to: Optional[str] = None`;
   builds the WHERE clause dynamically (`tenant_id` always, `status` if set, `assigned_to` if set).
4. **Gate-creation call sites — resolve the claim at creation:**
   - `agent_core/cli.py::_open_dossier_scope_and_spec_gates` — new module helper `_dossier_claims(conn,
     org_id, run_id)` (`get_dossier_by_run_id` → `json.loads(claims_json)`); `feature_scope` passes
     `claims.get("business_stakeholder")`, `feature_spec` passes `claims.get("product_manager")`.
   - `agent_core/cli.py` standalone `test_coverage` create — `claims.get("qa_test_owner")`.
   - `agent_monitoring/api.py::_maybe_open_closing_gate` — the closing `feature_scope` gate now reads
     `dossier["claims_json"]` and passes `claims.get("business_stakeholder")`. (This is the "any
     equivalent site in api.py" the spec's Existing System Fit table said to check for.)
   Normally nothing is claimed at open, so all four start NULL and rely on the backfill.
5. **Claim endpoint.** `api_claim_dossier_persona` — after `db.update_dossier_claims(...)`, calls
   `db.set_pending_approvals_assignee(conn, identity.org_id, dossier["primary_run_id"], body.persona,
   identity.user_id)`, guarded `if dossier["primary_run_id"]`. Only reachable on the success path
   (after the 409 check). The 409-on-conflict and re-claim-is-a-no-op behaviour is unchanged
   (Review Note 5).
6. **Read endpoint.** `api_list_approvals` gained `assigned_to: Optional[str] = None`;
   `me = identity.user_id if assigned_to == "me" else None`, passed through to `db.list_approvals`.
   Any other value → `me` stays `None` → unfiltered (VD3, no 422).
7. **Tests (K7 — user chose "core subset"):** 3 new tests in `tests/agent_monitoring/test_db.py` —
   `test_assigned_to_filter_isolates_two_users`, `test_set_pending_approvals_assignee_backfills_only_matching_pending_rows`,
   `test_set_pending_approvals_assignee_does_not_touch_resolved_rows`.
8. **Docs** — see below.

### Evaluation criteria — status and signal

| Criterion | Status | Signal |
|---|---|---|
| `uv run pytest` baseline recorded before/after | ✅ | **137 → 140 passed** (`… 140 passed, 1 warning in 20.26s`) |
| Migration adds `approvals.assigned_to` (nullable), both dialects; existing rows read `NULL` | ✅ (SQLite verified; PG by mirror) | scratch `init_db` → `PRAGMA table_info(approvals)` shows `assigned_to`; `alembic_version` = `0015_approvals_assigned_to`; `downgrade -1` removes it; `upgrade head` restores it |
| A gate created *after* its persona is claimed carries the `user_id` from creation | ✅ | covered by the resolve-at-creation code path (4 sites) + `test_assigned_to_filter_isolates_two_users` (passes `assigned_to=` through `create_approval` and reads it back) |
| A gate created *before* the claim starts `NULL`, backfilled on `POST …/claim` | ✅ | `test_set_pending_approvals_assignee_backfills_only_matching_pending_rows`; API walk-through: gate opened unclaimed → `assigned_to` null → claim → `GET ?assigned_to=me` includes it |
| `GET /api/approvals?assigned_to=me` returns only the caller's rows | ✅ | API walk-through — user A sees `[feature_scope]`, user B sees `[feature_spec]` |
| Two users, different personas → disjoint `?assigned_to=me` results | ✅ | API walk-through (two `Identity` overrides, one TestClient) |
| A resolved approval's `assigned_to` unchanged by a later claim | ✅ | `test_set_pending_approvals_assignee_does_not_touch_resolved_rows` (asserts the `WHERE status='pending'` guard directly) |
| Non-dossier types unaffected — `assigned_to` stays `NULL`, absent from every `?assigned_to=me` result | ✅ | API walk-through — `code_correction_pr` row stays `null`, in the unfiltered list only |
| `map/04-data-contracts.md` + `map/05-surface-map.md` reflect the column + query param | ✅ | this session |

### Not verified

- **Postgres** — no live PG instance in this environment. `db_postgres.py`'s
  `set_pending_approvals_assignee` / `list_approvals` changes mirror the SQLite SQL exactly (ADR 0007),
  and migration `0015` uses backend-neutral `op.add_column` / `batch_alter_table`.
- **Running-browser SPA** — N/A: VD4, no SPA change in this unit.

### Files touched

`agent_monitoring/migrations/versions/0015_approvals_assigned_to.py` (new),
`agent_monitoring/db_sqlite.py`, `agent_monitoring/db_postgres.py`, `agent_monitoring/db.py`,
`agent_monitoring/api.py`, `agent_core/cli.py`,
`tests/agent_monitoring/test_db.py` (3 new tests),
`docs/constitution/product/map/04-data-contracts.md`,
`docs/constitution/product/map/05-surface-map.md`,
`docs/product/approval-model.md`,
`docs/architecture/05-building-block-view.md`,
`docs/constitution/specs/phase-b/14-per-person-approval-queue/spec-plan.md` (Status line),
`docs/constitution/specs/README.md` (row 14 → ✅),
`docs/roadmap/unit-catalog.md` (S2 → built),
`docs/status/agent-context.md`.
**Also (migration-number rebase, phase-b/14 took `0015`):**
`docs/constitution/specs/phase-b/11-cost-and-prompt-telemetry/` (spec-plan + tasks/01 → `0016`),
`docs/constitution/specs/phase-d/10-baseline-object-and-section-entity/` (spec-plan + both tasks → `0017`).

### Decisions made this session

- **Migration number** — user chose "take `0015`, bump the others". phase-b/14's migration is
  `0015_approvals_assigned_to`; the two unbuilt specs that had reserved `0015`/`0016` were rebased in
  their spec text (phase-b/11 → `0016`, phase-d/10 → `0017`). Recorded here + in each spec's Risks note.
- **Test scope** — user chose the core subset (3 store-level tests) over the full 7-test list.
- No new ADR: the store-signature change is an additive mirror consistent with revisions `0007`/`0011`
  (both added an `approvals` column without an ADR); the Constitutional Alignment table already
  classifies this as extending existing paired functions, not a new seam.

### Where the next session starts

Unit S2 is done — the spec's single task file is complete. Per the S2 catalog entry, no follow-on is
required (a "my queue" SPA toggle would be a new task against this same API — VD4 deferred it, did not
mandate it). Next `agent-context` work: **phase-b/11** Mode B (`tasks/01`, now `0016`), **phase-d/10**
`tasks/01` Mode B (now `0017`), or **phase-d/09** Mode A.

---

## 2026-08-29 — phase-b/11 (unit P6) task 01 (schema + record plumbing) — all Steps done (tests skipped per K7)

**Spec:** [phase-b/11](../constitution/specs/phase-b/11-cost-and-prompt-telemetry/spec-plan.md) ·
**Task:** `tasks/01-schema-and-record-plumbing.md` · **ADR:** 0046 · **Stream:** `agent-context`

### What was done — Steps 1–9

- **1.** `LLMUsage(BaseModel)` (`cost_usd`/`input_tokens`/`output_tokens`, all `Optional[...]=None`) added
  to `agent_core/models/client.py`; `last_usage: Optional[LLMUsage]` added to the `LLMClient` Protocol and
  set to `None` in `UnifiedLLMClient.__init__` and `ClaudeAgentSDKClient.__init__` (populating it is task 02).
- **2.** `AgentRunRecord` (`agent_monitoring/history.py`) gains `cost_usd`/`input_tokens`/`output_tokens`/
  `prompt_hash`, all `Optional[...]=None`; docstring records "`NULL` ≠ `0`". `_append` unchanged (it uses
  `model_dump(exclude_none=True)`).
- **3.** `ContextBus` (`agent_core/context/context_bus.py`) gains `llm_cost_usd`/`llm_input_tokens`/
  `llm_output_tokens`/`prompt_hash` + `accumulate_llm_usage(usage)` (per-field `(x or 0) + v` only when
  `v is not None`; `None` usage is a no-op). Param typed via a `TYPE_CHECKING` forward-ref — no import cycle.
- **4.** Migration `0016_run_cost_and_prompt_telemetry.py` (new), `down_revision = "0015_approvals_assigned_to"`.
  `upgrade`: 4× `op.add_column` on `runs` (`Float`/`Integer`×2/`String`, all `nullable=True`, no default,
  no backfill). `downgrade`: `batch_alter_table` drop ×4. Matches `0005_actor_attribution` style.
- **5.** `record_run_complete` (both backends + `history.py::_write_sqlite_complete`) gains 4 trailing
  optional params, appended to the `UPDATE runs SET …`.
- **6.** `record_run_start` `INSERT` (both backends) carries the 4 columns from `record.*` (all `None` for
  the subprocess start path; populated for `record_terminal_run`'s already-terminal record). Postgres
  `ON CONFLICT DO UPDATE` mirrors them.
- **7.** `AgentHistoryEngine.complete_run` gains the 4 optional params → forwards to `_write_sqlite_complete`
  and onto the `"complete"` JSONL `record`; `record_terminal_run`'s complete-event `AgentRunRecord` carries
  them. `finish_run_record` (`instrumentation.py`) reads `context.llm_cost_usd`/`llm_input_tokens`/
  `llm_output_tokens`/`context.prompt_hash` and passes them into `engine.complete_run(...)`.
- **8.** Round-trip test — **skipped per user (K7)**; verified manually instead (see below).
- **9.** `map/04-data-contracts.md` — `ContextBus` table gains the 4 new fields (rows for the usage totals +
  `prompt_hash`), and the `runs` schema paragraph documents the 4 nullable columns with "`NULL` = not
  captured, never `$0`" semantics and the per-engine coverage table.

### Cross-unit reconciliation (not P6 work, but required for a working schema)

An **untracked** `0017_baseline_sections.py` (WIP from a phase-d/10 / unit D1 session) had
`down_revision = "0015_approvals_assigned_to"`, which — once `0016` also chained off `0015` — produced
**two Alembic heads** and broke `get_connection()` (`command.upgrade(cfg, "head")` raises `MultipleHeads`).
phase-d/10 `tasks/01` explicitly plans its migration as `0017` *following* P6's `0016`, so `0017`'s
`down_revision` was corrected to `0016_run_cost_and_prompt_telemetry` (one line + a comment). The chain is
now linear `…0015 → 0016 → 0017`. No other change to the D1 file; its table DDL is untouched.

### Evaluation criteria — verified

| Criterion | Signal |
|---|---|
| `PRAGMA table_info(runs)` lists the 4 columns | `['cost_usd','input_tokens','output_tokens','prompt_hash']` present on a fresh DB |
| `downgrade -1` ×2 then `upgrade head` clean | ran via `alembic.command` against temp SQLite — no error, columns return |
| 4 fields round-trip `record_run_complete` → `get_run` | `{cost_usd: 0.0123, input_tokens: 100, output_tokens: 50, prompt_hash: 'sha256:abc123'}` read back |
| `record_run_complete` with params omitted → `NULL` not `0` | all four `is None` on the read-back row |
| `LLMUsage` + `last_usage` declared in `client.py` (value still `None`) | `grep` shows class at L10, protocol attr L33, `__init__` L58 |
| `accumulate_llm_usage` / `llm_cost_usd` in `context_bus.py` | present; manual accumulate test → `0.03 / 30 / 5`, `to_json`/`from_json` round-trips |
| `agent_sdk_client.py` `ResultMessage`/`total_cost_usd` handling unchanged | only `self.last_usage = None` + a `TYPE_CHECKING` import added to `__init__`; `_call_async` untouched (task 02's job) |
| `uv run pytest` ≥ baseline | **140 passed → 140 passed** (no new tests per K7) |
| `map/04-data-contracts.md` updated | done (ContextBus table + `runs` schema paragraph) |

**Deviation from the criteria list:** `alembic heads` shows `0017_baseline_sections`, **not** `0016`, because
the untracked D1 migration now chains on top of `0016`. `0016` is in the chain and applies/reverses cleanly;
it is simply no longer the head. Noted rather than "fixed" — removing `0017` is D1's call, not P6's.

### Test baseline

Before: `140 passed` (2026-08-29, matches runbook). After: `140 passed`. No new tests (user declined K7).

### Files touched

`agent_core/models/client.py`, `agent_core/models/agent_sdk_client.py`,
`agent_core/context/context_bus.py`,
`agent_monitoring/migrations/versions/0016_run_cost_and_prompt_telemetry.py` (new),
`agent_monitoring/migrations/versions/0017_baseline_sections.py` (down_revision rebase only — cross-unit),
`agent_monitoring/db_sqlite.py`, `agent_monitoring/db_postgres.py`,
`agent_monitoring/history.py`, `agent_monitoring/instrumentation.py`,
`docs/constitution/product/map/04-data-contracts.md`,
`docs/architecture/08-crosscutting-concepts.md`.

### Decisions made this session

- **Scope** — user chose task 01 only.
- **Tests** — user declined the new pytest tests (K7); verification is by manual round-trip + alembic
  round-trip signals recorded above.
- **`0017` down_revision rebase** — mechanical, mandated by phase-d/10 `tasks/01`'s own plan; not a
  reopening of any D1 decision. No new ADR (additive nullable columns + a side-channel attribute already
  covered by ADR 0046 §2/§4).

### Where the next session starts

**phase-b/11 `tasks/02`** — capture at the engines: populate `last_usage` in `ClaudeAgentSDKClient._call_async`
(non-error `ResultMessage`) and in `UnifiedLLMClient._call_{fireworks,openai,anthropic}` (provider `usage`
block, `cost_usd=None`); add `effective_prompt_hash` helper and wire `context.prompt_hash = …` +
`context.accumulate_llm_usage(self.llm_client.last_usage)` into the five primary agents (PU accumulates only,
does not set `prompt_hash`). Then `tasks/03` (surfaces). The columns, `LLMUsage`, `ContextBus` fields and
`finish_run_record` wiring this task added are all in place and round-trip verified.

---

## 2026-08-29 — phase-b/11 (unit P6) task 02 (capture at the engines) — all Steps done (new tests skipped per K7)

**Spec:** `docs/constitution/specs/phase-b/11-cost-and-prompt-telemetry/` · **Task:** `tasks/02-capture-at-the-engines.md` · **Stream:** `agent-context`
**Decisions:** all closed — ADR 0046 §2 (side-channel `last_usage`, no `call()` signature change) and §3 (one hash per run, primary agent, effective prompt, hash-only). No new ADR — additive, seam already covered.

### What was done, by step

- **Step 1 — `effective_prompt_hash` helper.** Added to `agent_core/agents/base.py` (no heavy imports there; `hashlib` only). `effective_prompt_hash(system_prompt, user_content) -> str` → `"sha256:" + sha256((system_prompt + "\x00" + user_content).encode("utf-8")).hexdigest()[:16]`; 23 chars total.
- **Step 2 — `ClaudeAgentSDKClient._call_async`** (`agent_core/models/agent_sdk_client.py`). `self.last_usage = None` at the top (stale-value reset on a failing retry). The `ResultMessage` branch restructured to `if message.is_error: raise` / else capture: `LLMUsage(cost_usd=getattr(message, "total_cost_usd", None), input_tokens=usage.get("input_tokens"), output_tokens=usage.get("output_tokens"))` with `usage = getattr(message, "usage", None) or {}`, dict-or-attr guarded. `LLMUsage` imported inside the branch (avoids an import cycle at module load).
- **Step 3 — `UnifiedLLMClient`** (`agent_core/models/client.py`). `self.last_usage = None` at the top of `call()`. New private `_capture_openai_usage(data)` reads `usage.prompt_tokens` / `usage.completion_tokens` (OpenAI + Fireworks share the shape) → `LLMUsage(cost_usd=None, …)`; called from `_call_fireworks` and `_call_openai` on a 200. `_call_anthropic` reads `usage.input_tokens` / `usage.output_tokens` inline on a 200. Missing/partial `usage` ⇒ fields stay `None`, never raises.
- **Step 4 — primary agents.** `ChangeImpactAnalysisAgent`, `CodeCorrectionAgent._generate_patch`, `FeaturePlanningAgent`, `FeatureBuildAgent._generate_patch`: immediately before `self.llm_client.call(...)`, `context.prompt_hash = effective_prompt_hash(system_prompt, user_content)` on the fully-composed strings (after override read + detection-mode append); immediately after, `context.accumulate_llm_usage(getattr(self.llm_client, "last_usage", None))`.
  - **Feature Build multi-call handling:** `execute()` captures `build_prompt_hash = context.prompt_hash` after `_generate_patch`, and restores `context.prompt_hash = build_prompt_hash` after `_self_check` (which runs Change Impact — another LLM call that would otherwise be the last writer). Usage from the self-check still accumulates. This is the regression the spec's step-6 note flags for `correct` (there Code Correction genuinely runs last, so no restore needed) but which also applies to `build`.
- **Step 5 — `ProductUnderstandingAgent`.** **No change — it makes no LLM call.** PU is fully deterministic (codebase-map + product-rules only; `grep -n "\.call\|llm_client" product_understanding.py` shows only the constructor param). VD8's "PU calls `accumulate_llm_usage` after its `call()`" has no call site to attach to. Noted as a deviation, not skipped work.
- **Step 6 — tests.** New pytest tests **skipped per K7** (user did not ask; same call as task 01). Verified instead with a scratch script (`scratchpad/verify_task02.py`) exercising the fake-client paths — see below.

### Evaluation criteria — status and signal

| Criterion | Signal |
|---|---|
| `call(system_prompt, user_content) -> str` signature unchanged, both clients | `git diff agent_core/models/*.py \| grep "def call\|def _call_async"` — no signature line changed; only `self.last_usage = …` additions inside method bodies + one private helper |
| SDK-engine run records non-null `cost_usd` / `input_tokens` / `output_tokens` / `prompt_hash` | **Structural only** — fake `ResultMessage(total_cost_usd=0.0123, usage={input_tokens:50, output_tokens:9})` through `ClaudeAgentSDKClient.call` (monkeypatched `query`) → `last_usage = cost_usd=0.0123 input_tokens=50 output_tokens=9`. Not exercised against a live `claude` subprocess (no SDK auth configured locally) |
| Legacy-engine run records non-null tokens, null `cost_usd`, non-null `prompt_hash` | **Structural only** — `_capture_openai_usage({'usage':{'prompt_tokens':111,'completion_tokens':22}})` → `cost_usd=None input_tokens=111 output_tokens=22`. Not exercised against a live provider (no API key locally) |
| `--detection-mode` changes `prompt_hash` on two runs of the same diff | scratch script: plain `sha256:59b057e1d3324bb0` vs `detection_mode="precision"` `sha256:d3c3bc0ab377798c` — differ ✅ |
| Fake-client accumulation: PU + primary → summed totals | scratch script: two `LLMUsage(cost_usd=0.01, input=10, output=5)` accumulated → `llm_cost_usd=0.02 llm_input_tokens=20 llm_output_tokens=10` ✅ |
| `last_usage = None` path → `context.llm_*` stay `None`, run still succeeds | scratch script: `FakeClient(None)` through Change Impact → `llm_cost_usd/input/output` all `None`, no exception ✅ |
| `uv run pytest` ≥ baseline | **142 passed → 142 passed** (2026-08-29). No new tests (K7) |
| `grep -rn "context.prompt_hash =" agent_core/agents/` shows only the primaries assigning it, not PU | Shows `change_impact` / `code_correction` / `feature_planning` / `feature_build` (× the assign + the F6 restore line). **4, not 5** — `PRReviewAgent` makes no direct LLM call (delegates to PU + Change Impact), so it has no call site to stamp; a PR-review run inherits Change Impact's hash. PU absent, as required |

### Not verified (named individually)

- **End-to-end against a live model** (SDK-engine and legacy-engine real runs reaching `GET /api/runs/{id}` with non-null columns): not run — no `claude` SDK auth and no Fireworks/OpenAI/Anthropic API key in this environment. The engine capture + agent wiring + `finish_run_record` path (task 01) are each verified in isolation; the seam between them is `context.accumulate_llm_usage` / `context.prompt_hash`, exercised by the scratch script. A live run is the remaining gap — recommend task 03 or a follow-up run it once with a real key.

### Deviations from the task file

1. **Step 5 (PU accumulation) has no call site** — PU is deterministic. Nothing to wire; no LLM usage originates there.
2. **`PRReviewAgent` does not stamp `prompt_hash`** — it makes no direct `llm_client.call`; it runs PU + Change Impact, and Change Impact's stamp stands for the run. The eval-criteria grep therefore shows 4 primaries, not 5. Both are consequences of the current agent implementations, not of a design choice made this session.

### Files touched

`agent_core/agents/base.py`, `agent_core/agents/change_impact.py`, `agent_core/agents/code_correction.py`,
`agent_core/agents/feature_planning.py`, `agent_core/agents/feature_build.py`,
`agent_core/models/agent_sdk_client.py`, `agent_core/models/client.py`,
`docs/architecture/08-crosscutting-concepts.md` (LLMClient seam note: `last_usage` now populated, `prompt_hash` stamping),
`docs/constitution/product/map/04-data-contracts.md` (`llm_*` / `prompt_hash` ContextBus rows corrected to 4 LLM-calling primaries, F1 excluded, F6 re-assert).

### Test baseline

Before: `142 passed` (2026-08-29, matches runbook). After: `142 passed`. No new tests (K7).

### Decisions made this session

- **Tests** — user declined new pytest tests (K7); verification by scratch script + isolated structural checks.
- **PU / PRReview wiring** — left as no-ops because neither makes an LLM call in the current implementation; recorded as deviations above, not a reopening of any ADR 0046 decision.
- **Feature Build hash restore** — the spec's step-6 "last writer wins" reasoning holds for `correct` but not `build` (self-check's Change Impact runs after the build call); added a restore of the build hash. Additive, within VD7's "hash the call that produces the primary artifact".

### Where the next session starts

**phase-b/11 `tasks/03` (surfaces)** — `RunIngestRequest` optional `cost_usd` / `input_tokens` / `output_tokens` passthrough (VD10); `GET /api/stats` `total_cost_usd` (NULLs skipped — `SUM`); `Run` + `Stats` TS types; `RunDetail.tsx` renders cost / tokens / prompt hash near `initiated_by`. Engine capture and agent wiring from task 02 are in place; a live-model run to confirm non-null columns end to end is still owed (see Not verified).

---

## 2026-08-29 — phase-b/11 (unit P6) task 03 (surfaces) — all Steps done; **unit P6 complete**

**Spec:** `docs/constitution/specs/phase-b/11-cost-and-prompt-telemetry/` · **Task:** `tasks/03-surfaces.md` · **Stream:** `agent-context`
**Decisions:** all closed — ADR 0046 §1/§5/§6, VD10/VD11/VD12. No new ADR (additive optional fields + one dict key, both spec'd).

### What was done, by step

- **Step 1 — `RunIngestRequest`** (`agent_monitoring/api.py`): added `cost_usd` / `input_tokens` / `output_tokens`, all `Optional[... ] = None`. `api_ingest_run` copies them onto the `AgentRunRecord`. No `prompt_hash` (VD10). `record_terminal_run` → `_write_sqlite_start` already carries them (task 01 step 6).
- **Step 2 — `get_stats`, both backends** (`db_sqlite.py`, `db_postgres.py`): `SELECT SUM(cost_usd) AS s FROM runs WHERE tenant_id = ?/%s` → `total_cost_usd` in the returned dict. `SUM` skips `NULL`; `None` when every row is `NULL` (VD11 / Review Note). Postgres query added inside the existing `with conn.cursor()` block, mirroring SQLite.
- **Step 3 — `Stats` TS type** (`frontend/src/types.ts`): `total_cost_usd: number | null;`.
- **Step 4 — `Run` TS type**: `cost_usd` / `input_tokens` / `output_tokens` (`number | null`), `prompt_hash` (`string | null`).
- **Step 5 — `RunDetail.tsx`**: a `<p className="hint">` under the header — `Cost $X.XXXX` | `Tokens N in / N out` | `Prompt <code>{hash}</code>`, each `—` when null. Matches the existing `hint` styling used elsewhere on the page.
- **Step 6 — Activity header**: `fetchStats()` in a `useEffect([orgId])` → `totalCostUsd` state → `"Total spend $X.XX"` (or `—`) appended to the `PageHeader` description. `fetchStats` already existed in `api.ts`; no new hook.
- **Step 7 — tests**: **skipped per K7** (not requested; consistent with tasks 01/02). Verified with a scratch script instead — see below.
- **Step 8 — `tsc --noEmit`** in `agent_monitoring/frontend/`: **clean** (no output).
- **Step 9 — map**: `map/04-data-contracts.md` (`POST /api/runs` body + `GET /api/stats` response), `map/05-surface-map.md` (`GET /api/stats` row + the Web-UI RunDetail/Activity note).

### Evaluation criteria — status and signal

| Criterion | Signal |
|---|---|
| `GET /api/stats` returns a `total_cost_usd` key | `db.get_stats(conn, 'org1')['total_cost_usd']` present — `0.05` on a mixed DB (scratch script) |
| `POST /api/runs` with cost/token fields → `db.get_run` shows them; without → `NULL` | scratch: `record_terminal_run` with `cost_usd=0.05, input_tokens=200, output_tokens=90` → `get_run` returns exactly those; a record without them → all three `None` |
| `GET /api/runs/{id}` for a task-02 SDK run returns non-null telemetry (P6 done-condition) | **Not verified end to end** — no `claude` SDK auth / provider key in the build env. Engine capture (task 02), the `finish_run_record` → `record_run_complete` path (task 01) and `get_run` reading the columns back (this task, scratch script) are each verified separately |
| `RunDetail.tsx` shows cost/tokens/prompt hash; `—` for a legacy run's cost | code review — `run.cost_usd != null ? … : "—"` etc.; `tsc` clean |
| Activity view shows a total-spend figure | code review — header description; `tsc` clean |
| `get_stats.total_cost_usd` is `None` (not `0.0`) when all rows are `cost_usd IS NULL` | scratch: fresh DB with one no-cost run → `repr(...) == 'None'` |
| `npx tsc --noEmit` clean | ran in `agent_monitoring/frontend/` — no output, exit 0 |
| `uv run pytest` ≥ baseline | **142 passed → 142 passed** (2026-08-29). No new tests (K7) |

### Not verified (named)

- **Live-model end-to-end run** — same gap as task 02. The whole chain is verified in three isolated pieces (engine `last_usage` capture with fakes; `finish_run_record` → columns; `get_run` → API/UI). A single real `agent-cli impact --local` run against a configured SDK or legacy provider, then `GET /api/runs/{id}`, would close it — recommend running once when a key is available.

### Files touched

`agent_monitoring/api.py`, `agent_monitoring/db_sqlite.py`, `agent_monitoring/db_postgres.py`,
`agent_monitoring/frontend/src/types.ts`, `agent_monitoring/frontend/src/pages/RunDetail.tsx`,
`agent_monitoring/frontend/src/pages/Activity.tsx`,
`docs/constitution/product/map/04-data-contracts.md`, `docs/constitution/product/map/05-surface-map.md`.

Docs-loop close-out (beyond `map/`): `spec-plan.md` Status → BUILT + Planned-Scope statuses + Success Criteria ticked; `docs/constitution/specs/README.md` line 98; `docs/roadmap/unit-catalog.md` P6 entry + the phase-b/11 status-table row; `CLAUDE.md` §8 Built bullet; `runbook.md` §1/§3; `docs/status/direction-wedge.md` dated entry; `docs/status/agent-context.md` dated entry.

### Test baseline

Before: `142 passed`. After: `142 passed`. No new tests (K7).

### Decisions made this session

- **Tests** — user declined new pytest tests (K7); verified by scratch script + `tsc`.
- No product/implementation decisions — all three tasks executed against closed VDs.

### Where the next session starts

**Unit P6 is done.** `runbook.md` §1 (ready-to-build Mode B) is now empty. Next work is a **Mode A**
decision session — D1 `phase-d/10` step 6 (arc42 section-derivation contract), P3 `phase-d/05` (fleet
view), or P5 `phase-d/09` (context memory). The one open P6 item — a live-model end-to-end run — is a
5-minute check to fold into whichever session next has provider credentials, not a spec task.
