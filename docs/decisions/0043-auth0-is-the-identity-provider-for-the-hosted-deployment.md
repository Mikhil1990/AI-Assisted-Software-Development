# 0043. Auth0 is the identity provider for the hosted deployment

**Status:** Accepted
**Date:** 2026-08-29
**Extends:** [ADR 0020](0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md) (generic OIDC, provider
configured not hard-coded) and [ADR 0032](0032-all-surfaces-authenticate-through-the-hosted-app.md)
(authentication is hosted-only). Scopes a decision for unit **P1**
([phase-b/12](../constitution/specs/phase-b/12-retire-anonymous-local-path/spec-plan.md)).

## Context

[ADR 0020](0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md) chose **generic OIDC** as the
identity model and was explicit that the provider is configuration, not code: issuer URL, client id
and client secret resolve through the existing config seam. That is the right posture for a customer
who self-hosts and brings their own IdP.

It does not answer what **our** hosted deployment — `app.vyomgrid.com`, the product surface per
[ADR 0030](0030-hosted-web-app-is-the-product-plugin-is-a-support-surface.md) — signs users in
against. That deployment runs `AGENT_MONITORING_AUTH_MODE=local` today (no login at all), and
[ADR 0032](0032-all-surfaces-authenticate-through-the-hosted-app.md) requires that to end. Unit P1
was scoped (2026-08-29 decision session) to own the full cutover, which means an IdP has to be
picked and stood up, not just parameterised.

## Decision

**`app.vyomgrid.com` authenticates users through Auth0.** A regular-web-application Auth0 tenant is
the OIDC provider our hosted deployment is configured against; its issuer URL and client id are
Bicep/App Service configuration and its client secret resolves through
`agent_core/secrets.py::SecretResolver` — exactly the seam ADR 0020 defined, with Auth0 as the
concrete value.

- **This is a deployment choice, not a code coupling.** No code names Auth0. `agent_monitoring/auth.py`
  and `api.py` speak OIDC (`authlib`, discovery document, authorization code + PKCE). Pointing a
  different deployment — or a customer — at Entra ID, Keycloak or another provider stays a config
  change.
- **A separate Auth0 application is used for local development**, so a developer running the full app
  locally has a real IdP to sign in against now that the no-login mode is deleted
  ([phase-b/12](../constitution/specs/phase-b/12-retire-anonymous-local-path/spec-plan.md)).
- **Customer self-hosting is unchanged.** [ADR 0020](0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md)
  D1 still holds: a customer deployment configures its own OIDC issuer. Auth0 is what *we* run.

## Rejected alternatives

- **Supabase Auth.** The lowest-friction option on paper — the Postgres backend already uses Supabase,
  so it is one fewer vendor. Rejected in favour of Auth0's more complete OIDC feature set, admin
  tooling, and enterprise-connection story (SAML/enterprise federation a customer-facing product will
  need sooner than later). The Postgres backend choice does not bind the auth choice.
- **Microsoft Entra ID.** A strong fit if early customers are Microsoft shops. Rejected as premature
  — it optimises for a customer profile not yet confirmed, and Auth0 can broker an Entra connection
  later without re-platforming our side.
- **Self-hosted Keycloak.** Free and vendor-neutral, but adds a container to run, patch and back up
  on a deployment kept deliberately lean (~$14–17/mo). Rejected: operational weight now outweighs the
  licensing saving.

## Consequences

- **Unit P1's spec** ([phase-b/12](../constitution/specs/phase-b/12-retire-anonymous-local-path/spec-plan.md))
  carries an Auth0-tenant-provisioning task and a live-cutover task; P1 is a multi-session spec, not
  one session.
- **A new vendor dependency and a small recurring cost.** Auth0's free tier covers early usage; the
  cost line moves once monthly active users grow, and that is a known future decision, not a
  surprise.
- **The [connectors ledger](../status/connectors.md) and [deployment view](../architecture/07-deployment-view.md)**
  gain Auth0 as an infrastructure dependency of the hosted deployment.
- **`infra/dashboard/main.bicep`** stops setting `AGENT_MONITORING_AUTH_MODE=local` and starts
  carrying the OIDC issuer/client-id parameters (secret via Key Vault reference), as part of P1's
  cutover task.
