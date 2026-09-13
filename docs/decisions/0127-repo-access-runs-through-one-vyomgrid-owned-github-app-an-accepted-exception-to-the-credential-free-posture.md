# 0127. Repo access runs through one VyomGrid-owned GitHub App — an accepted exception to the credential-free posture

**Status:** Accepted
**Date:** 2026-09-13
**Unit:** X1 — first external org connected and running · spec
[phase-b/38](../constitution/specs/phase-b/38-connect-repo-ux-and-docs-reconcile/spec-plan.md) ·
stream `stakeholder-sync`
**Builds on / qualifies:** [ADR 0070](0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md)
(one provider-agnostic git path, local-first; §4's "explicit opt-in" is what this makes reachable),
[ADR 0082](0082-the-connect-flow-is-a-durable-delegable-server-side-record.md) (the connect flow's
shape, established for cloud by unit R14), [ADR 0032](0032-all-surfaces-authenticate-through-the-hosted-app.md)
(the hosted app is the sole issuer), [ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
(admin gates configuration mutation).
**Stands against:** [ADR 0078](0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
— the credential-free, federated posture this decision deliberately does **not** extend to code
access. §3 is the whole of why.
**K1 record for:** a new inbound surface (`GET /auth/github/install/callback`), a new
long-lived platform-held secret pair, and a widened trust boundary.

## Context

A real onboarding attempt — the X1 case, a customer who is not the author — stalled at
**Settings → Connected repos**, and walking the code for this decision session showed the stall
had three independent causes that had never been looked at together.

**1. The product's own help advertises a control the product does not render.** Both
[`docs/help/onboarding.md`](../help/onboarding.md) §Step 2 Option A and the short
[`docs/help/connect-your-repo-and-cloud.md`](../help/connect-your-repo-and-cloud.md) say *"Click
**Install GitHub App**"*. `ReposSection.tsx`'s connect form is a provider dropdown, a URL box and a
Connect button — no mode choice, no install control, no redirect. Both pages are compiled into
`agent_monitoring/frontend/src/helpContent.generated.ts` and served **inside the product** at
`/app/help`, so this is not a docs-repo defect; the shipped application instructs a customer to
click a button it does not have.

**2. Hosted mode was built everywhere except where a customer could reach it.**
`POST /api/orgs/{org_id}/repos` already accepts and validates `execution_mode`
(`api/_app.py::_validate_execution_mode`, migration `0027`), `_onboarding_prerequisites` already
renders a hosted branch, and `agent_core/git_credentials.py::_github_adapter` already mints an
installation token through `GIT_ASKPASS` and is wired into the one clone path. The single missing
link is that the SPA never sends `execution_mode`, and nothing ever produces an
`installation_id` — the field exists only as a bare numeric text box in `RuntimeConfigSection.tsx`
that assumes the admin already knows the number. ADR 0070 §4's *"the hosted clone remains
available as an explicit opt-in"* has, in practice, had no opt-in.

**3. There is no GitHub App to install.** The exhaustive Key Vault table in
[07-deployment-view.md](../architecture/07-deployment-view.md) — which records even local-dev-only
secrets — holds no `github-app-id`/`github-app-private-key`, and the non-secret identifier table
records every Entra app, Auth0 client and managed identity but no GitHub App.
[`connectors.md`](../status/connectors.md) shows why: `GITHUB_APP_ID`/`GITHUB_APP_PRIVATE_KEY`
resolve from **the customer's own** secret store via `TenantEnvironment`. The code as built assumes
each customer registers their own App and tells us its id. The docs promise the opposite.

So the two halves of the product disagree about what kind of thing a repo connection is, and the
disagreement has never been decided. This ADR decides it.

## Decision

**One VyomGrid-owned public GitHub App is the default path to a customer's code, installed in one
click from the hosted app, and we accept holding its private key.**

### 1. We register and own the App

A single GitHub App is registered to VyomGrid and listed publicly. Its `app-id` and
`private-key` are **platform secrets** in `vyomgriddashboardkv`, alongside `session-secret` — not
per-tenant values, and not resolved from any customer's secret store. `SecretResolver`'s existing
env-var-then-managed-store precedence is unchanged; what changes is that the platform now has its
own answer where previously only a tenant could supply one.

The customer clicks **Install GitHub App**, is sent to GitHub's own installation screen, chooses
which repositories to grant, and is redirected back. We store the returned `installation_id` and
nothing else. **No customer credential is stored at any point** — ADR 0070 §2's "a credential is
never stored on `repo_connections`" is untouched, and the token `_github_adapter` mints stays
short-lived, repository-scoped and injected via `GIT_ASKPASS`.

### 2. The installation id is scoped to the connection, not the org

A GitHub App installation belongs to a GitHub account or organization. A VyomGrid org may connect
repositories from more than one. `org_runtime_config.github_installation_id` (migration `0026`)
holds exactly one, which was harmless while the field was hand-typed and is not harmless behind a
button: a second install would overwrite the first and the first account's repositories would stop
cloning with no signal anywhere.

`repo_connections` therefore carries its own nullable `github_installation_id`.
`_github_adapter` prefers the per-connection value and falls back to the org-level one, so every
existing row keeps resolving exactly as it does today.

### 3. Why this is an accepted exception, and not a drift

[ADR 0078](0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
established that customer **cloud** access is federated and credential-free: we hold nothing, and
a customer can revoke us from their own console. This decision does not extend that posture to
**code**, and the asymmetry is deliberate:

- **GitHub offers no federated equivalent.** There is no workload-identity exchange for repository
  contents. The mechanisms available are an App installation token, an OAuth token, or a PAT, and
  every one of them requires a held secret somewhere. Federation is not a path we are declining
  here; it is not on offer.
- **Blast radius is bounded by GitHub, not by us.** The customer chooses which repositories the
  installation covers, sees the installation in their own settings, and revokes it there in one
  click without contacting us. That is the same revocation property ADR 0078 valued, obtained from
  the provider rather than from the token shape.
- **The alternative moves cost to the customer without removing the secret.** A customer-registered
  App still means a private key exists; it just lives in their secret store and they maintain the
  registration. For the X1 persona — a non-technical org admin (ADR 0045) — that converts a
  one-click step into a multi-step setup, which is the precise failure this spec exists to fix.

**What this costs us, stated plainly:** we hold one private key that can mint repository-scoped
tokens for every customer that installs the App. It is a platform secret with a real blast radius,
it needs a rotation story, and it is the highest-value secret in `vyomgriddashboardkv`. We are
taking that on knowingly in exchange for the customer taking on nothing.

### 4. The callback is a hosted-app surface, bound to an org by a signed state

`GET /auth/github/install/callback` receives GitHub's `installation_id` and `setup_action`. The org
it belongs to is carried in a **signed, single-purpose, expiring `state` token** minted when the
admin starts the install — the same primitive `auth.py` already uses for
`create_cloud_template_token` and `create_cloud_delegation_token` (HS256 over `session_secret`, a
`purpose` claim, short `exp`). The callback is not a second issuer and grants no session: it
validates the state, requires the caller to be an admin of that org, writes the id, and redirects
back into Settings. ADR 0032 is unqualified by this — the hosted app remains the sole issuer.

### 5. "Provider-agnostic" is about the clone path, not about the connect UI

ADR 0070 §1 confines provider-specific behaviour to credential resolution, and that stays true —
this adds no second clone implementation and no per-provider onboarding agent. But GitLab, Azure
DevOps and Bitbucket have no installation concept of this shape, and **this spec builds a
one-click flow for GitHub only.**

The other three keep the PAT-via-secret-store path they have. What changes for them is that the
connect form stops presenting four providers as interchangeable when they are not: each provider
states what it actually needs before the admin commits. An asymmetry named in the interface is
honest; an asymmetry hidden behind a uniform dropdown is the defect this ADR opens with.

## Alternatives rejected

- **The customer registers their own GitHub App.** Matches the code as built, keeps us holding
  nothing, and is consistent with ADR 0078. Rejected because it makes *"you install nothing"* —
  the promise both help pages lead with, and the whole value of hosted mode for a non-technical
  admin — permanently false. It also does not remove the private key from the world; it relocates
  it to the party less equipped to protect it. Available on request remains possible later: §1 does
  not delete the tenant resolution path, it adds a platform answer ahead of it.
- **Our App by default with customer-owned App as an escape hatch.** Honest to both audiences and
  a plausible end state. Rejected **for this spec only**, on scope: it doubles the
  credential-resolution branches, the copy and the verification matrix, inside a spec whose entire
  premise is that one flow drifted from its documentation. Adding a second flow to fix a drifted
  one is how the next drift starts. §1's fallback-to-tenant ordering leaves the door open.
- **Cut hosted repo cloning entirely and ship local-first only.** The smallest UI, and defensible
  under ADR 0070 §4. Rejected because it strands a working backend path — route validation,
  prerequisite rendering and a wired credential adapter — and orphans the
  `RuntimeConfigSection.tsx` installation-id field rather than either using or removing it.
- **Keep one installation id per org and refuse a second install.** No migration, correct by
  refusal. Rejected because the limit is invisible until a customer hits it, and they hit it at
  connect time, in the flow we are building to stop failing at connect time.
- **Keep one per org, last write wins.** The current behaviour. Rejected explicitly: it is the
  silent-breakage case, and it fails in the way hardest to diagnose from the UI.

## Consequences

- **Real-world work gates verification.** Registering a public GitHub App and populating two Key
  Vault secrets happens outside this repository, and no task that depends on the callback can be
  verified until it is done. The spec's `tasks/01` owns it and states the check explicitly rather
  than letting a later task discover it.
- **A new platform secret with a rotation story we now owe.** `github-app-private-key` joins
  `vyomgriddashboardkv` as its highest-value entry. `07-deployment-view.md`'s secret table and its
  rotation note are reconcile targets, not optional.
- **One migration.** `repo_connections.github_installation_id` (`0051`). Under CLAUDE.md §2 that
  makes it the only migration in its session.
- **The other three providers get worse-looking, more truthful.** A GitLab admin will see that
  their path needs a token where GitHub's does not. That is the intended outcome of §5 and should
  not be read as an omission to fix later without an ADR saying so.
- **Local mode is unchanged as the privacy-preserving default, and is repaired in the same spec.**
  `local_onboard_command` omitting `AGENT_PLATFORM_PAT` while `cli/onboard.py`'s
  `report_over_http = bool(api_url and pat)` spools silently is a separate shipped defect found in
  the same walk — a local onboard appears to succeed while the dashboard stays empty, and
  `connect-your-repo-and-cloud.md`'s troubleshooting table misattributes it to the wrong
  repository. It is fixed here because it is the same customer at the same moment, not because it
  belongs to this decision.
- **Ruled out.** No second clone implementation, no per-provider onboarding agent, no polling of
  any kind, and no change to what `repo_connections` stores of a customer's credentials — which
  remains nothing.
