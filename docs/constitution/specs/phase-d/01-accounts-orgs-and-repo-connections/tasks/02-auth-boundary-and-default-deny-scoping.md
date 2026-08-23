# Task 02: Auth Mode, OIDC Login, Bearer Tokens & Org-Scoped Routes

**Spec:** [Accounts, Organizations & Repo Connections](../spec-plan.md) — Implementation Plan steps 5–8
**Depends on:** Task 01 (the tables and the required-positional-`org_id` accessors must exist first). All decisions answered — D1/D9/[ADR 0020](../../../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md) (OIDC + cookie + PAT), D5/[ADR 0016](../../../../../decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md) (local stays login-free), D6 (no roles), D11 (explicit auth mode)

---

## ⚠️ Before you start — address these first

**1. Decide how you will verify OIDC, before you write step 2.** This is the one step in the whole
spec whose acceptance criterion cannot be checked on a bare local machine: a real authorization-code
+ PKCE round trip needs an identity provider. Pick one *now* and say which you picked:

- **Stand up a container** (Keycloak or Dex) and verify the full round trip end to end — preferred.
- **Explicitly defer the verification**, implement against the OIDC spec, and record in the status
  entry that step 2 is *unverified*.

What is not acceptable is reporting step 2 done because the code looks correct. If you deferred,
say so in those words.

**2. The single highest-value line in this task is a deletion, not an addition.**
`api_list_runs` ([api.py:214](../../../../../../agent_monitoring/api.py)) and `api_list_jobs`
([api.py:275](../../../../../../agent_monitoring/api.py)) currently accept **`tenant_id` as a query
parameter from the caller** — the client names its own tenant today. Step 7 deletes it. You can
complete every other step, pass every other criterion, and still ship an auth boundary that any
caller walks around with `?tenant_id=<other-org>`. Do this one first so it cannot be forgotten
last.

**3. Build step 1 (the auth-mode switch) before the auth dependency**, not after. Every later step
branches on it, and retrofitting the mode into a dependency that already assumes hosted is how the
local path silently starts requiring a login — which
[ADR 0016](../../../../../decisions/0016-local-first-path-stays-independent-of-hosted-accounts.md)
forbids.

**4. Confirm Task 01 actually landed.** If any route in this task can be written *without* passing
an `org_id`, Task 01's step 6 is incomplete. Fix it there and re-verify, rather than adding a filter
in the route handler — per-route filtering is the regression the spec's § Review Notes rejects.

**5. Re-check the baseline.** `uv run pytest` → 81 passed pre-change (2026-08-23), plus whatever
Task 01 added. Do not add tests unless asked.

---

## Steps

1. **The auth-mode switch (D11) — build this before the auth dependency.**
   `AGENT_MONITORING_AUTH_MODE` = `local` (default) | `hosted`, resolved through the existing
   layered config (`config/local.json` → env var, the `agent_core/cli_config.py` pattern), read
   **once at startup** into one module-level setting the auth dependency consults.
   - `local`: no OIDC config required, `/api/*` never 401s, every request resolves the default org.
   - `hosted`: OIDC issuer / client id / client secret are **required at startup — the app refuses
     to boot without them.** It must not fall back to `local`.
   - Do **not** infer the mode from whether OIDC settings are present. That fails open the moment a
     config load silently returns nothing.
2. **OIDC login (D1) with `authlib`'s Starlette integration**, authorization code + **PKCE**.
   Issuer and client id from layered config; the client secret through the existing
   `agent_core/secrets.py::SecretResolver` (`default_resolver()`) — no new secret mechanism. Add `authlib` to the **`monitoring`**
   extra. Routes: `GET /auth/login`, `GET /auth/callback`, `POST /auth/logout`.
   A returning user is matched on the IdP `sub` claim (`users.oidc_subject`), not on email.
3. **Session cookie (D9).** On successful callback set `HttpOnly; Secure; SameSite=Lax` carrying a
   session reference signed with the already-present `PyJWT[crypto]`, short-lived and refreshed on
   activity. The SPA never sees or stores a token. Keep the SPA same-origin at `/app` — a
   cross-origin SPA is out of scope for v1 ([ADR 0020](../../../../../decisions/0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md)).
   Add CSRF protection for state-changing routes.
4. **Bearer PATs (D9).** `GET/POST/DELETE /api/tokens` over the `api_tokens` table: plaintext
   returned **once** at mint and stored hashed; list shows prefix + created/last-used only; revoke
   takes effect immediately; tokens carry an expiry. No scopes — there are no roles in v1 (D6).
5. **One auth dependency, two extractors.** It reads the session cookie **or**
   `Authorization: Bearer`, and resolves both to the same `(user, org)`. Nothing downstream of the
   dependency knows which surface the caller came from.
6. **Auto-create a personal org on first sign-in (D3).** A `sub` with no `users` row gets a user, an
   org, and an `org_members` row in one transaction, then lands signed in. No org-creation screen.
7. **Thread the resolved org through all 20 routes** (`api.py:213-458`) — `/api/runs`,
   `/api/runs/{id}`, `/api/runs/{id}/context`, `/api/stats`, `/api/jobs*`, `/api/approvals*`, the
   server-rendered `/`, `/runs/{id}`, `/approvals` pages, and the `/ui/approvals/*` form posts.
   Scoping is *not* re-implemented here: these routes pass the resolved `org_id` into Task 01's
   required-positional accessors. If a route can be written without an `org_id`, Task 01 is
   incomplete — fix it there, not here.
   **Delete the caller-supplied `tenant_id` query parameters.** `api_list_runs` (`api.py:214`) and
   `api_list_jobs` (`api.py:275`) currently accept `tenant_id` **from the client**, so today a
   caller names its own tenant. Delete the parameter — do not default it, do not validate it
   against the session. The org comes from the credential and from nowhere else. Leaving it in
   place produces an auth boundary any caller walks around with `?tenant_id=<other-org>`.
8. **Return permission-denied distinguishably from not-found**, so
   [04](../../04-workspace-shell-and-navigation/spec-plan.md) can render the right state.
9. **Add the org, member, invite and repo-connection routes** from the spec's API Contract.
   `POST /api/orgs/{id}/repos` writes `provider`, `remote_url`, `default_branch`, `cache_mode`
   (`customer_vpc` default, `our_pods` opt-in) and a secret-resolver reference in `cache_config` —
   never a plaintext credential ([ADR 0015](../../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)).
10. **Confirm `agent-cli` still runs end-to-end with no login, no server, and no OIDC configuration.**

---

## Evaluation Criteria

- [ ] Starting in `hosted` mode with no OIDC config **fails at boot**, rather than serving unauthenticated
- [ ] Every `/api/*` route rejects an unauthenticated caller in `hosted` mode with 401
- [ ] In `local` mode no route 401s and every request resolves the default org
- [ ] A caller in org A requesting org B's run **by id** gets nothing — not a redacted row
- [ ] No `/api/*` route accepts `tenant_id` or `org_id` from the client; `?tenant_id=<other-org>` changes nothing about what comes back
- [ ] The 81-test baseline still passes
- [ ] Permission-denied and not-found are distinguishable to the client
- [ ] A full OIDC round trip against a real (or containerized) IdP lands a cookie; `GET /api/me` answers
- [ ] First sign-in creates a personal org with no extra step (D3)
- [ ] A minted PAT authenticates a `curl`; revoking it takes effect on the next request
- [ ] The PAT plaintext appears exactly once, at mint, and is not recoverable from `GET /api/tokens`
- [ ] `agent-cli impact` on a local checkout works with no login
- [ ] `uv run pytest` passes
