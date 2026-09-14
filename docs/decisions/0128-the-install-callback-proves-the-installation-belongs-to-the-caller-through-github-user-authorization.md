# 0128. The install callback proves the installation belongs to the caller, through GitHub user authorization

**Status:** Accepted
**Date:** 2026-09-14
**Unit:** X1 — first external org connected and running · spec
[phase-b/38](../constitution/specs/phase-b/38-connect-repo-ux-and-docs-reconcile/spec-plan.md) `tasks/03` ·
stream `stakeholder-sync`
**Qualifies:** [ADR 0127](0127-repo-access-runs-through-one-vyomgrid-owned-github-app-an-accepted-exception-to-the-credential-free-posture.md)
§4 (the callback) — adds a check §4 did not name, and narrows the spec's Review Note 4 on
`setup_action`. §1–§3 and §5 are untouched.
**K1 record for:** a second platform-held GitHub App value (the App's OAuth client secret) and a
widened callback contract.

## Context

ADR 0127 §4 binds the callback to an **org** with a signed `state`. It does not bind the
**installation** to anyone. Found at the start of `tasks/03`, before any code:

- `installation_id` arrives as a query parameter on a URL the browser controls. GitHub's own
  documentation for the setup URL warns that it can be altered.
- Our App private key mints an installation token for **any** installation of the App, for any
  customer, on request. `_github_adapter` does exactly that for whatever id the connection holds.
- Installation ids are close to sequential integers.

So an admin of org A — a legitimate admin, holding a valid state for their own org — could finish
the install flow with another customer's `installation_id` in the URL, and hosted onboarding for
org A's connection would clone that customer's private repositories with a token we minted. The
state, the admin check and the integer check all pass. This is a confused deputy with our
highest-value secret as the deputy, and ADR 0127 §3's claim that *"blast radius is bounded by
GitHub"* is only true if the id we store is one the customer actually granted us.

A second gap surfaced in the same read: Review Note 4 rejects any `setup_action` other than
`install`. When the App is already installed on a GitHub account, GitHub sends `update`. An org
connecting a second repository from the same account would have no way to give that connection
an id.

## Decision

### 1. Ownership is proved by a GitHub user token, used once and never stored

The App has **Request user authorization (OAuth) during installation** enabled. GitHub then
redirects to the App's Callback URL — `https://app.vyomgrid.com/auth/github/install/callback` —
with a one-time `code` beside `installation_id`, `setup_action` and `state`.

After the state, the admin check and the parameter shape pass, the callback exchanges `code` for a
user access token and requires `installation_id` to appear in `GET /user/installations` for that
token. Only then is the id written. The user token is discarded at the end of the request: it is
not stored, not logged, and not used for anything else. ADR 0127 §1's *"we store the returned
`installation_id` and nothing else"* still holds.

This needs the App's OAuth **client id** (not secret; App Service setting `GITHUB_APP_CLIENT_ID`)
and **client secret** (Key Vault `github-app-client-secret` → `GITHUB_APP_CLIENT_SECRET`). The
client secret joins the private key as a platform secret, not a per-tenant one.

### 2. `install` and `update` both write; nothing else does

`setup_action` must be `install` or `update`. Both are proved by §1 the same way, so accepting
`update` widens nothing: an `update` for an installation the caller cannot see is refused exactly
as an `install` would be. Any other value, or none, is refused with its own reason.

### 3. Every refusal is distinct and says nothing was saved

Refusals the callback returns, each with its own reason code: state missing · state expired ·
state for another purpose · state invalid (bad signature) · caller not an admin of the bound org ·
`setup_action` not an install or update · `installation_id` not an integer · authorization code
missing · installation not visible to the caller · connection no longer exists · GitHub could not
be reached for the check. None of them writes; each says so.

## Alternatives rejected

- **No ownership check** (ADR 0127 §4 as written). Rejected: it is the cross-tenant read above.
- **A server-side freshness check** — fetch the installation with the App key and require it to
  have been created after the state was minted and not be linked to another org. No new secret.
  Rejected: it narrows the window to minutes but does not close it, and it proves nothing about
  who is clicking. A check that can be raced is not the control for our highest-value secret.
- **Match the installation's account to the `remote_url` owner.** Rejected: an attacker simply
  creates a connection whose URL names the victim's account. It proves the two strings agree, not
  that the caller controls either.
- **Reject `update`, as Review Note 4 reads.** Rejected in §2: it strands the second repository
  from an already-installed account, and it buys no safety once §1 exists.

## Consequences

- **The App's settings change.** OAuth-during-installation on; the Callback URL becomes the
  callback above (GitHub disables the Setup URL while that option is on); a client secret is
  generated and stored. Browser work outside this repository, and `tasks/03`'s live install
  criterion cannot be verified before it is done.
- **Two new App Service settings** (`GITHUB_APP_CLIENT_ID`, `GITHUB_APP_CLIENT_SECRET`), and a third
  non-secret one this session also needs to build the install link, `GITHUB_APP_SLUG`.
  `07-deployment-view.md`'s tables and `infra/dashboard/main.bicep` carry all three.
- **The customer sees one extra GitHub screen** — *Authorize VyomGrid* — during install. That is
  the price of the check, and it is GitHub's screen, not ours.
- **Rotation story grows by one secret.** The client secret rotates like the private key: GitHub
  allows two at once, so generate, store, restart, then delete the old one.
