# 0042. Credential verification is local to the API; degraded mode fails closed

**Status:** Accepted
**Date:** 2026-08-29
**Resolves:** [ADR 0032](0032-all-surfaces-authenticate-through-the-hosted-app.md) § *Consequences*
item 3 (the offline/degraded story), for the authentication boundary. Does **not** resolve the
execution runtime's mid-run reporting resilience — that stays with unit **P2**.

## Context

[ADR 0032](0032-all-surfaces-authenticate-through-the-hosted-app.md) retired the anonymous local
path: every surface authenticates through the hosted web app. It named three pieces of follow-up
work and explicitly left item 3 unanswered:

> Decide the offline/degraded story: what a plugin does when the hosted app is unreachable mid-run.
> **Not answered here** and it is the most likely source of a bad first experience — a developer whose
> editor stops working because a network call failed will not forgive it twice.

Unit **P1** (retire the anonymous local path) cannot write an honest done-condition without knowing
what "the hosted app is unreachable" is allowed to mean at the auth boundary. This ADR answers that
for the boundary. It deliberately does not answer it for the execution path, because P1's scope was
confirmed to exclude the `agent-cli` → history-engine direct-DB write path and native-run reporting
(both **P2**).

Two facts about the credentials [ADR 0020](0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md)
chose make most of the "offline" question already answered by construction:

- The **session cookie** is a PyJWT-signed token the API verifies with its own signing secret
  (`agent_monitoring/auth.py::decode_session_token`). Verifying it is a local HMAC check — it never
  calls the identity provider.
- The **PAT** is verified by a hashed lookup in our own database
  (`agent_monitoring/auth.py::hash_api_token`), which also carries the revocation and expiry state.

## Decision

**Credential verification on the request path is local to the API. When the API cannot complete a
verification, it denies the request. No surface caches credentials or queues actions for a later
online replay.**

1. **No identity-provider call on the request path.** A request bearing a session cookie is
   authorised by verifying the cookie's signature and expiry locally. A request bearing a PAT is
   authorised by a local hashed-DB lookup. The API performs **no** token introspection, **no**
   per-request JWKS fetch, and **no** userinfo call. The OIDC provider's JWKS is fetched and cached
   once, and is used only at `GET /auth/callback` to verify the ID token's signature at login.
   Consequence: while the IdP is down, every surface holding an already-issued credential keeps
   working until that credential expires; only new `/auth/login` round trips fail.

2. **Fail closed on any inability to verify.** If the database is unreachable, or a PAT's
   revocation/expiry state cannot be read, the API returns `503` (infrastructure) or `401`
   (credential) and serves nothing. There is no "treat as valid during an outage" branch, and none
   may be added. A revoked PAT must never be honoured because the check was skipped.

3. **No offline credential cache and no offline action queue, in any surface.** A client that cannot
   reach the hosted backend renders an explicit "backend unreachable" state. It does not cache the
   approval inbox or run list for offline actioning, and it does not record approve/reject/enqueue
   intents for replay when connectivity returns. Acting on a cached approval is acting on state that
   may already have changed.

## Rejected alternatives

- **A grace window: honour a cookie or PAT for N minutes past a failed verification.** Rejected — it
  is the fail-open branch with a timer on it, and a revoked credential would keep working for the
  window. The session cookie already gives a bounded, safe grace window *by construction* (its TTL),
  because verifying it needs no backend at all; that is the only grace this system has.
- **A read-only offline cache of the inbox and run list, clearly badged stale.** Considered and
  rejected for P1 as scope creep: it adds a cache-invalidation surface and a "stale" UI state to
  every client for a case (our Azure backend down) that also takes the SPA offline anyway. Can be
  revisited as its own unit if a customer's IDE-offline workflow demands it.
- **Per-request token introspection against the IdP** (RFC 7662). Rejected — it makes every API
  request depend on IdP availability and latency, for revocation freshness we get from our own DB
  for the PAT and don't need for the short-lived cookie.

## Consequences

- **[ADR 0032](0032-all-surfaces-authenticate-through-the-hosted-app.md) item 3 is resolved for the
  auth boundary.** The remaining half — what the *execution runtime* does when it cannot report a run
  mid-flight (buffer, retry, degrade) — is unit **P2**'s to decide, and P2 must not weaken decision 2
  or 3 here to do it.
- **Unit P1's spec** ([phase-b/12](../constitution/specs/phase-b/12-retire-anonymous-local-path/spec-plan.md))
  inherits this as a fixed constraint: it deletes the `local` auth mode and makes `hosted` behaviour
  unconditional, and its degraded-path behaviour is this ADR, not a fresh decision.
- **No code change is required to comply today** — `decode_session_token` and the PAT path are
  already local-only. This ADR makes that a rule rather than an accident, and forbids a future change
  that adds an IdP call to the hot path or a fail-open branch.
- **The "bad first experience" ADR 0032 worried about** is accepted at the auth boundary: a developer
  whose network is down and whose session has expired must sign in again, and cannot until they are
  online. The mitigation is the cookie TTL (long enough that this is rare), not a mechanism.
