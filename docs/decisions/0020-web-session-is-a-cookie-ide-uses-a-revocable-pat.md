# 0020. The web session is an HttpOnly cookie; the IDE and other non-browser surfaces use a revocable bearer token

**Status:** Accepted — **built** (phase-b/12; live on Auth0 2026-08-29). The "local, no-login path is untouched" consequence below was retired by [0032](0032-all-surfaces-authenticate-through-the-hosted-app.md) — see the amendment at the end.
**Date:** 2026-08-23

## Context

Root decision R4 chose **generic OIDC** as the identity provider
([phase-d/01](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md) D1).
A provider choice is not an implementation contract: it says who vouches for the user, not what the
API accepts on the next request. Three specs were left waiting on that second half, and two of them
were waiting on each other:

- [01](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md) Implementation
  Plan step 7 deferred the extension session token's form to [07](../constitution/specs/phase-d/07-vscode-surface-parity/spec-plan.md) D1.
- [07](../constitution/specs/phase-d/07-vscode-surface-parity/spec-plan.md) D1 said the IDE flow is
  constrained by 01's identity choice and left the exact form to 01's scheduling.
- [08](../constitution/specs/phase-d/08-notification-and-async-approval/spec-plan.md) D3 (per-channel
  identity linking) needs to know whether there is a credential a non-browser client can hold at all.

Neither 01 nor 07 could move first. This ADR breaks that circle by deciding the credential model
once, at the layer that issues it.

## Decision

**Two credential kinds, one identity model.**

1. **OIDC login flow: authorization code with PKCE.** No implicit flow, no password grant. The
   provider is configured, not hard-coded: issuer URL, client id, and client secret resolve through
   the existing config seam (`agent_core/cli_config.py`-style layered config plus environment
   variables) and, for the secret, the existing `agent_core/secrets.py::SecretResolver` — not a new
   mechanism.
2. **Browsers get an HttpOnly session cookie.** On successful OIDC callback the API sets an
   `HttpOnly; Secure; SameSite=Lax` session cookie. The SPA never sees, stores, or attaches a token;
   it just makes same-origin requests. The cookie's payload is a signed session reference (the repo
   already carries `PyJWT[crypto]`), with a **short lifetime refreshed on activity** — an idle
   session expires rather than lasting forever.
3. **Non-browser surfaces get a bearer Personal Access Token.** The VS Code extension — and any other
   non-browser client, including a future CLI `login` — authenticates with
   `Authorization: Bearer <token>`. The token is **minted from the web Settings screen** by an already
   signed-in user, displayed once, stored hashed server-side, listed and revocable individually, and
   carries an expiry. The extension keeps it in VS Code `SecretStorage`, never in settings JSON.
4. **One verification point, two extractors.** The API's auth dependency reads the cookie *or* the
   bearer header and resolves both to the same `(user, org)` identity. Nothing downstream of that
   dependency knows which surface the caller came from.
5. **This closes [07](../constitution/specs/phase-d/07-vscode-surface-parity/spec-plan.md) D1's
   "pasted token in settings" option in a specific way:** a pasted token *is* the mechanism, but it
   is a first-class server-issued, revocable credential pasted into `SecretStorage` — not a raw OIDC
   access token, and not a value in a settings file. VS Code's built-in auth provider API and a
   device-code flow both remain valid *ergonomic* upgrades layered on top later, because they would
   produce the same bearer credential.

### Rejected alternatives

- **Bearer JWT everywhere, including the SPA.** One code path, no cookie/CSRF handling. Rejected
  because it forces the SPA to hold a credential in JavaScript, turning any XSS into token theft,
  and adds refresh-token plumbing to the browser for no benefit — the browser is the one client that
  gets cookie storage for free.
- **Cookies everywhere; the extension performs its own OIDC dance and holds the cookie.** Avoids a
  second credential type. Rejected because it makes the IDE flow far heavier (browser round trip,
  cookie jar management in an extension host), and leaves the user with no way to see or revoke a
  device's access — the thing a PAT list gives for free.
- **Raw OIDC access/ID tokens forwarded to our API.** Ties token lifetime and revocation to the
  IdP's, makes local development against a stub provider awkward, and leaks provider choice into
  every client. Rejected: R4 chose a provider for *login*, deliberately not for *session*.
- **Long-lived non-expiring PATs.** Simpler, and what many tools ship. Rejected because
  [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md) already sets a
  minimize-custody posture for this product; a never-expiring credential on a developer laptop
  contradicts it.

## Consequences

- [01](../constitution/specs/phase-d/01-accounts-orgs-and-repo-connections/spec-plan.md) step 7 is no
  longer a deferral: it builds the cookie session, the PAT table, and the mint/list/revoke routes.
  The PAT table is part of that spec's Data Changes.
- [07](../constitution/specs/phase-d/07-vscode-surface-parity/spec-plan.md) D1 is resolved to
  "consume a bearer PAT from `SecretStorage`." What remains open in 07 is only the *acquisition*
  ergonomics (paste vs. device code vs. VS Code auth provider), which no longer blocks 01.
- [08](../constitution/specs/phase-d/08-notification-and-async-approval/spec-plan.md) D3 gains its
  precondition: a channel that needs to act as a user can be linked to a server-issued credential
  rather than inventing per-channel auth. Which channels and which flow stays open in 08.
- Cookie auth means CSRF is now a real concern for state-changing routes. `SameSite=Lax` covers the
  common case; any cross-origin SPA deployment (SPA served from a different origin than the API)
  requires revisiting this, and is therefore ruled out for v1 — the SPA stays same-origin at `/app`,
  as it is today.
- The local, no-login path is untouched. Neither credential exists in local mode
  ([ADR 0016](0016-local-first-path-stays-independent-of-hosted-accounts.md)); the auth dependency
  resolves the default org without consulting either.
- Does not decide the OIDC library, the specific IdP a customer runs, PAT scopes (there are none in
  v1 — no roles, per R3), or the notification channels in 08.

## Amendment (2026-09-08) — the local-path consequence is retired by ADR 0032

[ADR 0032](0032-all-surfaces-authenticate-through-the-hosted-app.md) retired the anonymous local path:
there is no "local, no-login mode", and the cookie/PAT pair decided here is the credential mechanism for
**every** surface. [ADR 0043](0043-auth0-is-the-identity-provider-for-the-hosted-deployment.md) names
Auth0 as the hosted deployment's IdP. The credential design itself (HttpOnly cookie for browsers,
revocable PAT for non-browser surfaces) is unchanged and live.
