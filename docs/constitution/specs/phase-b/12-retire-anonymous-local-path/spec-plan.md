# Spec Plan — Retire the Anonymous Local Auth Path

**Unit:** [P1](../../../../roadmap/unit-catalog.md#p1--retire-the-anonymous-local-path) · **Track P — Platform spine** · **Stream:** `deployment`
**Status:** `built` · 2026-08-29 · unit P1 · task 01 deleted `local` mode; task 02 provisioned Auth0 (tenant `vyomgrid`); task 03 cut `app.vyomgrid.com` over — hosted-only build deployed, prod Key Vault secrets populated, `AGENT_MONITORING_AUTH_MODE` removed from `main.bicep` + App Service, anonymous `/api/*` → `401`, `/auth/login` → Auth0

---

## Start here

**What this spec does.** Deletes the `local` value of `AGENT_MONITORING_AUTH_MODE` — the no-login
path where every `/api/*` request silently resolves a synthetic identity in a pre-existing default
org — so that the hosted authentication boundary ([ADR 0020](../../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md))
is the only path. Then stands up Auth0 as the identity provider
([ADR 0043](../../../../decisions/0043-auth0-is-the-identity-provider-for-the-hosted-deployment.md))
and cuts `app.vyomgrid.com` over to real sign-in.

**Why it exists.** [ADR 0032](../../../../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md)
retired the anonymous path as a decision on 2026-08-27. The code never matched it — `local` is still
the shipped default. This is a defect against a decision, not an accepted gap.

**The decisions are all closed** (§ Verified Decisions). Do not re-open them; in particular do not
reintroduce a no-auth runtime mode under a different name — that was considered and rejected (VD1).

| Task | Session ends with | Stream |
|---|---|---|
| [01 — Delete the `local` auth mode](tasks/01-delete-local-auth-mode.md) | `curl /api/runs` with no credential → `401`; with a valid PAT → `200`. Tests green at or above the 122 baseline via a dependency-override fixture. No `local` branch anywhere in `agent_monitoring/`. | `deployment` |
| [02 — Auth0 tenant & OIDC wiring](tasks/02-auth0-tenant-and-oidc-wiring.md) | A real authorization-code + PKCE round trip against an Auth0 dev application lands a session cookie locally; `GET /api/me` answers. Issuer/client-id in config, secret via `SecretResolver`. | `deployment` |
| [03 — Live cutover](tasks/03-live-cutover.md) | `app.vyomgrid.com` returns the sign-in screen to an anonymous visitor; a full production sign-in works end to end; first sign-in auto-creates a personal org; a minted PAT still connects the VS Code extension. `infra/dashboard/main.bicep` no longer sets `AGENT_MONITORING_AUTH_MODE=local`. | `deployment` |

**Do task 01 first and verify it in isolation** — it is the piece the unit's done-condition names,
and it is abandonable on its own (a half-done 02/03 just leaves the old build deployed). 02 depends
on 01; 03 depends on both.

---

## Review Notes

Read these now, not at review time — each passes a naive reading of the success criteria.

1. **A renamed no-auth mode is the regression to reject.** VD1 deletes the no-login path; it does not
   rename it to `insecure-dev` / `dev` / `no-auth`. If the diff adds any `AGENT_MONITORING_AUTH_MODE`
   value that serves `/api/*` without a credential, it has re-created exactly what ADR 0032 retired.
2. **The test dependency-override must target the real dependency object.** VD2 lets the suite inject
   a synthetic `Identity` via `app.dependency_overrides`. If `get_identity` is overridden by a
   *different* callable than the one the routes actually depend on, the override silently does
   nothing and the tests run unauthenticated against… nothing, because there is no unauthenticated
   path any more. The auth-boundary tests (§ VD2) must *not* use the override and must mint a real
   credential.
3. **Fail-closed on unverifiable state.** Per [ADR 0042](../../../../decisions/0042-credential-verification-is-local-degraded-mode-fails-closed.md),
   if the DB read for PAT revocation/expiry throws, the request gets `503`/`401` — never a resolved
   identity. A `try/except` that falls through to "assume valid" is the specific bug.
4. **No IdP call on the request path.** ADR 0042 decision 1. Verifying a cookie is a local HMAC
   check; verifying a PAT is a local hashed-DB lookup. JWKS is fetched and cached at
   `/auth/callback` only. A per-request introspection or userinfo call is a regression.
5. **The VS Code extension is already conformant** (VD4). `vscode_extension/src/apiClient.ts` sends a
   bearer PAT from `SecretStorage` (phase-d/07). This spec changes nothing there; task 03 only
   *verifies* it still connects after the cutover.

---

## Problem

`agent_monitoring/auth.py::load_auth_config` defaults `AGENT_MONITORING_AUTH_MODE` to `local`
([auth.py:102](../../../../../agent_monitoring/auth.py)). In `local` mode
(`agent_monitoring/api.py::get_identity`, the `if auth_config.mode == "local"` branch):

- every `/api/*` request resolves `Identity(org_id="local", user_id="local", auth_source="local")`
  with no credential;
- `ensure_local_identity` lazily creates a synthetic user in the `orgs.id="local"` row that
  migration `0003` unconditionally seeds;
- `_me_payload` reports `auth_mode: "local"` and a hard-coded `[{"id": "local", "name": "Local"}]`
  org list; the SPA's `Settings.tsx` reads `identity.auth_mode === "local"` to render org rename
  read-only.

`hosted` mode is fully built and enforcing — OIDC session cookie or bearer PAT required on every
route, `org_id` from the credential only, boot refused without OIDC config
([phase-d/01 task 02](../../phase-d/01-accounts-orgs-and-repo-connections/tasks/02-auth-boundary-and-default-deny-scoping.md)).
The only defect is that `local` is the default and still exists.

`app.vyomgrid.com` runs `local` (`infra/dashboard/main.bicep`, `runbook.md`), so the live product
has no authentication at all.

---

## Planned Scope

| Requirement | Status | Note |
|---|---|---|
| `AGENT_MONITORING_AUTH_MODE=local` removed as a runtime mode | ✅ Built 2026-08-29 (task 01) | env var no longer read |
| `hosted` behaviour becomes unconditional (mode branch collapsed) | ✅ Built 2026-08-29 (task 01) | |
| `ensure_local_identity`, `LOCAL_ORG_ID`, `LOCAL_USER_ID` deleted | ✅ Built 2026-08-29 (task 01) | |
| `_me_payload` drops `auth_mode` and the `"local"` org branch | ✅ Built 2026-08-29 (task 01) | |
| SPA drops `identity.auth_mode` reads (`Settings.tsx`, `types.ts`, `App.tsx`, `Nav.tsx`) | ✅ Built 2026-08-29 (task 01) | `Nav.tsx` also had a read |
| Test suite runs green with no `local` mode (dependency-override fixture) | ✅ Built 2026-08-29 (task 01) | `tests/agent_monitoring/conftest.py` |
| Auth-boundary tests: 401 without credential, 200 with PAT, cross-org denial, 503 fail-closed | ✅ Built 2026-08-29 (task 01) | `tests/agent_monitoring/test_auth_boundary.py`; K7 approved |
| Auth0 tenant + production application + dev application provisioned | ✅ Built 2026-08-29 (task 02) | Tenant `vyomgrid` (EU); apps `vyomgrid-prod` / `vyomgrid-local` |
| OIDC issuer/client-id in Bicep/config; client secret + session secret via Key Vault / `SecretResolver` | ✅ Built 2026-08-29 (task 02) | Bicep defaults + `config/*.json`; prod KV secret *values* set at task 03 deploy. Interactive round trip verified against `vyomgrid-local` |
| `app.vyomgrid.com` cut over to Auth0 sign-in; `local` removed from Bicep | ❌ Not built | Task 03 |
| Offline/degraded posture (local verification, fail-closed, no offline cache) | ✅ Decided | [ADR 0042](../../../../decisions/0042-credential-verification-is-local-degraded-mode-fails-closed.md) — already true in code, task 01 adds the fail-closed guard if the PAT lookup can throw |

**Out of scope** (VD3): the `agent-cli` → `history_engine` direct-DB run-write path. The CLI never
touches `/api/*`; making its run reporting carry identity is unit **P2** (native-run reporting) plus,
possibly, a separate "CLI posts to the API instead of writing the DB directly" unit. This spec does
not change how `agent-cli` records runs.

---

## Existing System Fit

| Reuse | Where | For |
|---|---|---|
| `hosted` auth path — cookie + PAT extractors, one dependency | `agent_monitoring/api.py::get_identity` (~L811–867) | Becomes the only path; delete the `local` branch above it |
| `load_auth_config` / `AuthConfig` | `agent_monitoring/auth.py:95` | `mode` field and the `"local"` value removed; OIDC config becomes unconditionally required |
| `decode_session_token`, `hash_api_token`, `get_api_token_by_hash` | `agent_monitoring/auth.py`, `agent_monitoring/db.py` | Unchanged — already local-only verification (ADR 0042) |
| OIDC client construction (`authlib`, discovery URL, PKCE) | `agent_monitoring/api.py` (~L779–800, currently `if mode == "hosted"`) | De-indent to unconditional; point at Auth0 in config |
| `SecretResolver` (`default_resolver()`) | `agent_core/secrets.py` | Auth0 client secret + session secret resolution — no new mechanism |
| Personal-org-on-first-sign-in | `agent_monitoring/api.py` (phase-d/01 D3) | Task 03 relies on it for the first production sign-in |
| PAT mint/list/revoke screens | SPA Settings (phase-d/01 task 03) | Task 03 uses them to issue the extension's token |
| Containerized OIDC verification pattern | phase-d/01 task 02 (Keycloak/Dex container) | Task 02 may use a container for CI; the Auth0 dev application is the primary path |
| `AGENT_MONITORING_AUTH_MODE=local` in infra | `infra/dashboard/main.bicep` (~L130) | Task 03 deletes it and adds the OIDC params |

---

## Risks & Open Questions

- **Every deployment that set `AGENT_MONITORING_AUTH_MODE=local` breaks on upgrade** until OIDC is
  configured. This is intended and fails safe — `hosted` (now the only behaviour) refuses to boot
  without issuer/client-id/secret. Task 03 sequences the live deployment so config lands with the
  build. Any other operator running this stack needs the same heads-up — task 03 adds it to
  `runbook.md`.
- **`orgs.id="local"` seed row** (migration `0003`) is left in place. Removing it is a destructive
  migration against existing databases for no benefit — nothing resolves to it once the `local`
  branch is gone. A follow-up cleanup migration is possible but not required; note in the task, do
  not do it here.
- **A developer running the full app locally now needs an IdP.** Task 02 provisions an Auth0 dev
  application and documents the `config/local.json` block for it. The dependency-override fixture
  covers the *test* suite; a human exercising the SPA locally signs in against the dev application.
- **Auth0 is a new vendor + cost line** — accepted in [ADR 0043](../../../../decisions/0043-auth0-is-the-identity-provider-for-the-hosted-deployment.md).
- **New tests (K7).** The auth-boundary tests in task 01 are new. VD2 ratified them; still confirm
  with the user at the start of that session per guardrail K7.

---

## Implementation Plan

| # | Step | Task file |
|---|---|---|
| 1 | Delete the `local` branch in `get_identity`; collapse `if auth_config.mode == "hosted"` blocks to unconditional; remove `mode` from `AuthConfig` and the `"local"` value from `load_auth_config`; delete `ensure_local_identity`, `LOCAL_ORG_ID`, `LOCAL_USER_ID`, and the `auth_source="local"` union member | 01 |
| 2 | `_me_payload`: drop `auth_mode`; always compute the org list from `db.list_orgs_for_user`. Remove the `identity.auth_source == "local"` branches at api.py ~L880, ~L973, ~L1248 | 01 |
| 3 | Add the fail-closed guard (ADR 0042 decision 2): if the PAT revocation/expiry lookup raises, return `503`, never a resolved identity | 01 |
| 4 | SPA: delete `identity.auth_mode` from `types.ts`, the `readOnly` gate in `Settings.tsx:194`, and the `local`-mode comments/branch in `App.tsx` | 01 |
| 5 | Test fixture: run the app with `app.dependency_overrides[get_identity]` injecting a synthetic `Identity`; make `get_identity` reachable for the override (hoist it, or expose on `app.state`). Migrate existing `tests/agent_monitoring/` app-spin-up tests onto it | 01 |
| 6 | New auth-boundary tests (no override): 401 with no credential, 200 with a minted PAT row, cross-org request returns nothing | 01 |
| 7 | Provision Auth0: tenant, a regular-web-application for production, a second for local dev; callback/logout URLs for `app.vyomgrid.com` and `localhost` | 02 |
| 8 | Wire config: issuer + client id as Bicep params / `config` keys; client secret + session secret as Key Vault references resolved through `SecretResolver`. Document the `config/local.json` `auth` block for the dev application | 02 |
| 9 | Verify locally: full authorization-code + PKCE round trip against the Auth0 dev application lands a cookie; `GET /api/me` answers; a returning user matches on `sub` | 02 |
| 10 | Set the OIDC env on the Azure App Service; deploy the new build; remove `AGENT_MONITORING_AUTH_MODE=local` from `infra/dashboard/main.bicep` | 03 |
| 11 | Verify production: anonymous visit to `app.vyomgrid.com` → sign-in screen; sign in via Auth0 → personal org created; mint a PAT → VS Code extension connects; `curl /api/runs` unauthenticated → 401 | 03 |
| 12 | Update `runbook.md`, `docs/architecture/07-deployment-view.md`, `docs/status/connectors.md`, auto-memory `project_vyomgrid_dashboard_deployment` | 03 |

---

## Decisions Required Before Implementation

**All decisions this spec owned are answered** (2026-08-29 decision session). The table is kept for
the record; every row is struck. See § Verified Decisions.

| # | Decision | Resolution |
|---|---|---|
| 1 | ~~Delete the no-auth path, or retain it renamed and non-default?~~ | **RESOLVED** — delete outright (VD1) |
| 2 | ~~What does the test suite authenticate as once the default flips?~~ | **RESOLVED** — FastAPI dependency override; boundary tests mint a real credential (VD2) |
| 3 | ~~Is the `agent-cli` direct-DB run-write path in scope?~~ | **RESOLVED** — out of scope; P2 owns it (VD3) |
| 4 | ~~Does the VS Code extension need work?~~ | **RESOLVED** — no; already PAT-authenticated (VD4) |
| 5 | ~~Offline/degraded behaviour at the auth boundary?~~ | **RESOLVED** — [ADR 0042](../../../../decisions/0042-credential-verification-is-local-degraded-mode-fails-closed.md) (VD5) |
| 6 | ~~How far does the live cutover go — config only, or full IdP stand-up?~~ | **RESOLVED** — full cutover, P1 owns it (VD6) |
| 7 | ~~Which IdP for `app.vyomgrid.com`?~~ | **RESOLVED** — Auth0, [ADR 0043](../../../../decisions/0043-auth0-is-the-identity-provider-for-the-hosted-deployment.md) (VD7) |

---

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|-------------|------|
| VD1 | **Delete the `local` auth mode outright.** `AGENT_MONITORING_AUTH_MODE` loses the `local` value; `hosted` behaviour becomes unconditional and the `mode` concept is removed from `AuthConfig`. No runtime configuration serves `/api/*` without a credential. A renamed no-auth mode was explicitly rejected. Implements [ADR 0032](../../../../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md). | User | 2026-08-29 |
| VD2 | **Tests bypass auth with a FastAPI dependency override** injecting a synthetic `Identity` — test scaffolding, not a runtime mode, cannot be enabled in production. Tests that exercise the auth boundary itself (401 without credential, 200 with a valid PAT, cross-org denial) do **not** use the override and mint a real credential against the throwaway DB. | User | 2026-08-29 |
| VD3 | **The `agent-cli` → `history_engine` direct-DB run-write path is out of scope.** It never touches `/api/*`. Carrying identity on that path is unit P2 plus a possible separate unit. | User | 2026-08-29 |
| VD4 | **The VS Code extension needs no work.** `vscode_extension/src/apiClient.ts` already sends a bearer PAT from `SecretStorage` (phase-d/07) and already works against `hosted` mode. Task 03 only verifies it post-cutover. | User | 2026-08-29 |
| VD5 | **Offline/degraded posture at the auth boundary is [ADR 0042](../../../../decisions/0042-credential-verification-is-local-degraded-mode-fails-closed.md):** credential verification is local (no IdP call on the request path); on inability to verify, fail closed; no offline credential cache or action queue in any surface. | User | 2026-08-29 |
| VD6 | **P1 owns the full live cutover of `app.vyomgrid.com`**, not just the code default — including selecting and standing up the IdP and migrating the live deployment. P1 is therefore a multi-session spec. | User | 2026-08-29 |
| VD7 | **Auth0 is the identity provider for `app.vyomgrid.com`** ([ADR 0043](../../../../decisions/0043-auth0-is-the-identity-provider-for-the-hosted-deployment.md)). No code names Auth0; it is the configured OIDC value. A customer self-hosting still brings their own issuer (ADR 0020 D1). | User | 2026-08-29 |
| VD8 | **Existing `tenant_id="local"` history is backfilled to the `vyomgrid-prod` org** during the cutover — a one-off assignment of the `orgs.id="local"` runs / jobs / approvals rows to the real production org id, so pre-cutover history stays visible in the connected-org view. Not left orphaned, not deleted. Task 03 owns the backfill. | User | 2026-08-29 |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Anti-bloat** | Deletes a code path and a config mode; adds no new mechanism. Auth0 plugs into the existing OIDC/`SecretResolver` seams. |
| **Local-first** | [ADR 0016](../../../../decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md) is fully superseded by ADR 0032 — the "tolerate an anonymous local run" requirement is retired. `agent-cli`'s own execution path is untouched (VD3). |
| **Storage seam** | No schema change. The `orgs.id="local"` seed row is left harmless. |
| **HITL model** | Makes every operator of the hosted product a named, authenticated identity — the precondition for per-person routing (unit S1). |
| **Verification** | Done-conditions are `curl` exit codes, `pytest` counts, and a real OIDC round trip — external signal only. |

---

## Success Criteria

- [x] `grep -rn 'local' agent_monitoring/auth.py agent_monitoring/api.py` shows no auth-mode `local` branch _(task 01, 2026-08-29)_
- [x] `AGENT_MONITORING_AUTH_MODE` accepts no value that serves `/api/*` unauthenticated _(task 01 — env var not read)_
- [x] `curl … /api/runs` → `401` with no credential _(task 01 — `test_auth_boundary.py`)_
- [x] Same with `Authorization: Bearer <valid PAT>` → `200` _(task 01 — `test_auth_boundary.py`)_
- [x] A request whose PAT names another org gets that org's data: never _(task 01 — 403, `test_auth_boundary.py`)_
- [x] `uv run pytest` passes at or above the 122 baseline _(task 01 — 126 passed)_
- [x] A full authorization-code + PKCE round trip against Auth0 lands a session cookie; `GET /api/me` answers _(task 02, 2026-08-29 — verified in a browser against `vyomgrid-local`: cookie set, `/api/me` returns `{user_id, org_id, orgs}` with no `auth_mode`, personal org auto-created, returning user matched on `sub`)_
- [ ] Anonymous visit to `app.vyomgrid.com` renders the sign-in screen
- [ ] First production sign-in lands in a personal org with no org-creation step
- [ ] A PAT minted in the production SPA authenticates the VS Code extension
- [ ] `infra/dashboard/main.bicep` contains no `AGENT_MONITORING_AUTH_MODE=local`
