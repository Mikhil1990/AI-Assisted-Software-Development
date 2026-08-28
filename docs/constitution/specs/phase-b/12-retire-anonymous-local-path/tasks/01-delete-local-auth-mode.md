# Task 01: Delete the `local` Auth Mode

**Spec:** [Retire the Anonymous Local Auth Path](../spec-plan.md) — Implementation Plan steps 1–6
**Depends on:** nothing. This is the abandonable-on-its-own core of the unit.
**Stream:** `deployment`
**Decisions:** all closed — VD1 (delete outright), VD2 (dependency-override tests), VD5 / [ADR 0042](../../../../../decisions/0042-credential-verification-is-local-degraded-mode-fails-closed.md) (fail-closed), VD3 (CLI path out of scope).

---

## ⚠️ Before you start — address these first

1. **Record the test baseline before your first edit:** `uv sync --extra dev --extra monitoring && uv run pytest`. The spec expects **122 passed** (repo state as of 2026-08-28, per `docs/status/phase-3-implementation-log.md` and `docs/status/phase-d-implementation-log.md`). If yours differs, say so before starting.
2. **Confirm the new tests with the user (K7).** Step 6 adds auth-boundary tests. VD2 ratified them, but guardrail K7 still requires you to ask before adding tests. Do it at the top of the session.
3. **This task does not touch Auth0 or any deployment.** It deletes a code path and makes the test suite pass without it. `GET /api/me` will report the hosted shape; a human running the SPA locally will not be able to sign in until task 02 provisions the dev IdP — that is expected and fine for this task, because the tests use the dependency override, not a real login.
4. **Do not rename the mode.** VD1 / Review Note 1: there must be no `AGENT_MONITORING_AUTH_MODE` value left that serves `/api/*` without a credential. If you find yourself adding `insecure`/`dev`/`no-auth`, stop — that is the rejected alternative.
5. **`get_identity` is a closure inside `create_app`.** The override in step 5 must target the exact callable the routes depend on. Either hoist `get_identity` (and `require_csrf_header`) to module scope, or attach them to `app.state` and have the routes `Depends` on the attached object. Pick one and say which.

---

## Steps

1. **`agent_monitoring/auth.py`:**
   - Remove `LOCAL_ORG_ID`, `LOCAL_USER_ID`, `ensure_local_identity()`.
   - `AuthConfig`: drop the `mode` field.
   - `load_auth_config()`: remove the `AGENT_MONITORING_AUTH_MODE` read and the `mode not in (...)` check; OIDC issuer / client id / client secret / session secret become **unconditionally required** (the current `if mode == "hosted"` validation block runs always), and the `else` branch that generated a placeholder session secret is deleted.
   - `Identity.auth_source`: the union is now `"cookie" | "bearer"` — remove `"local"`.
   - Keep `reset_auth_config_cache` (still a valid test/tooling hatch for the `lru_cache`).

2. **`agent_monitoring/api.py::get_identity`:** delete the entire `if auth_config.mode == "local":` block (the `ensure_local_identity` / `LOCAL_*` / `auth_source="local"` return). The function now starts at the cookie extractor and ends at `raise HTTPException(status_code=401, ...)`.

3. **`agent_monitoring/api.py` — collapse the mode branches:**
   - The `if auth_config.mode == "hosted":` block that registers `SessionMiddleware` and builds the `authlib` `OAuth` client (~L779–800) becomes unconditional.
   - `_me_payload` (~L880): delete the `identity.auth_source == "local"` ternary; always compute `orgs` from `db.list_orgs_for_user(conn, identity.user_id)`. **Remove the `"auth_mode"` key** from the returned dict.
   - `api.py` ~L973–974 and ~L1248–1249: delete the `identity.auth_source == "local"` branches (`LOCAL_ORG_ID` org list; `ensure_local_identity` call).
   - Any remaining `auth_config.mode` reference: remove. `grep -n 'auth_config.mode\|LOCAL_ORG_ID\|LOCAL_USER_ID\|ensure_local_identity\|"local"\|auth_source == .local' agent_monitoring/` must come back empty of auth-mode hits.

4. **Fail-closed guard ([ADR 0042](../../../../../decisions/0042-credential-verification-is-local-degraded-mode-fails-closed.md) decision 2).** In the bearer branch of `get_identity`, the `db.get_api_token_by_hash` / `db.touch_api_token` calls sit inside a `try/finally` that only closes the connection. Wrap the lookup so that if it **raises** (DB unreachable, partial outage), the request gets `HTTPException(status_code=503, detail="Cannot verify credential")` — never a fall-through to a resolved identity and never a silent `401` that hides an infra fault. Do the same for the cookie branch's `db.get_user` if a failure there would otherwise produce a partial `Identity`.

5. **SPA:**
   - `agent_monitoring/frontend/src/types.ts`: remove `auth_mode` from the `Me` type.
   - `agent_monitoring/frontend/src/pages/Settings.tsx:194`: delete `const readOnly = identity.auth_mode === "local"` and every `readOnly` use — org rename is always available to a signed-in user.
   - `agent_monitoring/frontend/src/App.tsx`: remove the `local`-mode comment and any branch that assumed a session may not exist because of local mode. `SignInScreen` stays — it renders when `fetchMe` 401s.
   - `npx tsc --noEmit` and `npm run build` in `agent_monitoring/frontend/` must pass.

6. **Tests (`tests/agent_monitoring/`):**
   - Add a fixture (module or `conftest.py`) that builds the app and registers `app.dependency_overrides[get_identity] = lambda: Identity(org_id=<seeded org>, user_id=<seeded user>, email=..., auth_source="cookie")`. Seed that org/user in the test DB.
   - Migrate every existing test in `test_api.py`, `test_smoke.py`, `test_instrumentation.py`, `test_notifications.py` (any that spins up the app and relied on `local` mode's no-auth) onto the fixture.
   - Provide the OIDC config the app now requires unconditionally — set `AGENT_MONITORING_OIDC_ISSUER` / `_CLIENT_ID` / `_CLIENT_SECRET` / `AGENT_MONITORING_SESSION_SECRET` to dummy values in the fixture env (no round trip happens in overridden tests).
   - **New auth-boundary tests, no override:** (a) request with no cookie/header → `401`; (b) insert an `api_tokens` row directly, send `Authorization: Bearer <plaintext>` → `200` and correct org; (c) a PAT for org A requesting an org B resource → not found / denied, distinguishable per phase-d/01.

---

## Evaluation Criteria

- [ ] `grep -rn 'auth_config.mode\|LOCAL_ORG_ID\|LOCAL_USER_ID\|ensure_local_identity\|auth_source == .local.\|"auth_mode"' agent_monitoring/` — no matches
- [ ] Starting the app with no OIDC config **fails at boot** (unchanged from `hosted`, now unconditional)
- [ ] `curl -s -o /dev/null -w '%{http_code}' localhost:8000/api/runs` with no credential → `401`
- [ ] Same request with `Authorization: Bearer <valid minted PAT>` → `200`
- [ ] A PAT naming another org cannot read that org's runs by id
- [ ] Simulated DB failure in the PAT lookup → `503`, never a resolved identity (unit test with a raising stub)
- [ ] `npx tsc --noEmit` and `npm run build` pass in `agent_monitoring/frontend/`
- [ ] `uv run pytest` passes at ≥ 122 (baseline) + the new boundary tests
- [ ] No `AGENT_MONITORING_AUTH_MODE` value serves `/api/*` unauthenticated — verified by reading `load_auth_config`
- [ ] `agent-cli impact` on a local checkout still records a run (VD3 — the direct-DB path is untouched)

---

## Close the loop

- Append a dated entry to `docs/status/phase-b-implementation-log.md` (create it if absent) per spec-plan §2.3.1: steps done by number, criteria met and the signal, test count before/after, files touched, exactly where task 02 starts.
- Reconcile every doc section the `docs_sync` hook names.
- `docs/architecture/02-constraints.md` rows 11 and 14 mention the `local` default — update them.
