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
