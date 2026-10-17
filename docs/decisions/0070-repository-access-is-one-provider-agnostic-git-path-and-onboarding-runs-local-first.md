# 0070. Repository access is one provider-agnostic git path, and onboarding runs local-first

**Status:** Accepted — **built** (unit X3, spec phase-b/29, 2026-09-01 — X1 unblocked; a live private-repo clone remains the one unverified step) **Changed 2026-10-18 (owner review):** [ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) removed per-repo execution modes. Any text here about a `local` connection, a local-mode command or onboarding that "runs local-first" no longer holds: servers read, Claude Code writes.
**Superseded in part by:** [ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) (2026-09-17) — §4 only: onboarding always runs on our servers against a per-run clone; there is no `local` execution mode.
**Date:** 2026-09-01

## Context

Unit **X3** was opened on 2026-08-31 as "private-repo onboarding has no clone auth". Walking the
code for this decision session showed the gap is wider than that title, and that three separate
problems share one root — `agent_core/agents/onboarding.py::RepoOnboarder._clone`:

```python
subprocess.run(["git", "clone", "--depth", "1", repo_url, str(clone_dir)], ...)
```

1. **No credential injection of any kind.** Onboarding works only against public repositories.
   `integrations/github_app.py::get_installation_token` mints a GitHub App installation token and is
   used by `pipeline.py` for PR comments, but is never wired into the clone. ADO, GitLab, Bitbucket
   and plain HTTPS remotes have nothing at all. This hard-blocks **X1** (first external org
   connected and running).

2. **The only available workaround leaks a credential into four places.** With no injection path, a
   private-repo customer's sole option is to put a PAT in the URL. `repo_connections.remote_url` then
   holds it in plaintext, `GET /api/orgs/{id}/repos` returns it, `_enqueue_reindex_job` copies it into
   `jobs.args_json`, and on a clone failure `RepoOnboarder.run`'s `notify("repo_reachable", "error",
   {"error": str(exc)})` writes raw git stderr — including the URL — into
   `repo_connections.onboarding_state`, which the checklist endpoint renders to the UI.

3. **`remote_url` is never validated and the clone runs unsandboxed on hosted compute.**
   `POST /api/orgs/{org_id}/repos` (`api.py`) stores whatever an admin submits and
   `_enqueue_reindex_job` passes it to `git clone` on the hosted job worker. No scheme allowlist means
   `ext::sh -c …` is remote code execution on our worker, `file://` reads our disk, an internal
   address is SSRF, and a value beginning with `-` is git argument injection. The subprocess inherits
   the worker's full environment (`ANTHROPIC_*`, `GITHUB_APP_*`, `DATABASE_URL`), and the indexer and
   docs-bridge then parse untrusted customer files in that same process.
   `agent_core/sandbox.py` already strips exactly those variables and applies rlimits, a timeout and a
   default `--network none`, but only Code Correction and Feature Build use it (`N7`); onboarding does
   not.

Four providers are in scope — GitHub, GitLab, Azure DevOps, Bitbucket. **All four are git.** They
differ in how a credential is obtained and in their ticket/PR APIs, not in how a repository is cloned.
Building four clone paths would be `N10`.

Separately, [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md) already names the
**customer-hosted cache as the default posture** and our-hosted as an explicit opt-in, and
[ADR 0030](0030-hosted-web-app-is-the-product-plugin-is-a-support-surface.md) /
[ADR 0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md) make the
execution runtime the thing that touches code. The built onboarding path inverted that: it is the
hosted worker that clones. Correcting the inversion resolves (1) and (3) together, because a runtime
on the customer's own machine or CI already has git credentials and already holds the code.

## Decision

**One provider-agnostic git path, credentials injected per provider and never persisted, executed
local-first.**

### 1. One clone path for every provider

`RepoOnboarder._clone` stays the single clone implementation for GitHub, GitLab, Azure DevOps,
Bitbucket and plain HTTPS/SSH remotes. Provider-specific behaviour is confined to **credential
resolution**, built to the frozen-dispatch adapter pattern
[ADR 0068](0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md) sets for
connector families: a frozen dispatch mapping `provider → adapter`, thin per-provider adapters, no
provider branching anywhere else in the call path. There is no second clone implementation and no
per-provider onboarding agent.

### 2. Credential source per provider

| Provider | Credential | Source |
|---|---|---|
| GitHub | App installation token | `integrations/github_app.py::get_installation_token`, using `org_runtime_config.github_installation_id` (already stored, P7) |
| Azure DevOps | PAT | the org's secret store, via `agent_core/secrets.py::SecretResolver` and the `org_runtime_config` binding |
| GitLab, Bitbucket, generic HTTPS | PAT / app password | same `SecretResolver` path |
| any provider, **local mode** | whatever git already has | ambient — the runtime asks for nothing |

**A credential is never stored on `repo_connections`.** That record holds a `remote_url` and a
`cache_config_ref` and deliberately has no `access_token` field; this decision keeps it that way.

### 3. No credential in argv, in `.git/config`, or in an error string

- Injected through a `GIT_ASKPASS` helper reading from the subprocess environment — never as part of
  the URL, never as a `-c` flag, both of which are visible in `/proc` command lines.
- The clone's remote is rewritten to the tokenless URL before anything else runs, so no credential
  reaches `.git/config` even inside the ephemeral clone.
- Git stderr is **redacted** before it is written to `onboarding_state` or returned to a caller.

### 4. Onboarding runs local-first; the hosted clone is opt-in

The **default** path is the execution runtime on the customer's own machine or CI, against a checkout
it already has or clones with the developer's own git credentials. This is ADR 0015's stated default
posture applied to onboarding, and it makes problems (1) and (3) not arise: the code never reaches our
compute and no credential is ever handed to us.

The **hosted clone remains available as an explicit opt-in** for orgs that want it, and when opted
into it is subject to §5.

### 5. The hosted clone path is sandboxed and its URL is allowlisted

- The hosted clone, index and docs-bridge steps execute inside `agent_core/sandbox.py`. This is a
  *new caller* of the existing sandbox, not a loosening of it (`K10` does not apply; `N7`'s rationale
  does).
- `remote_url` is validated **at write time** in `POST /api/orgs/{org_id}/repos`, not at clone time:
  `https://` or `ssh://`/`git@` only; reject `file://`, `ext::`, and any other transport; reject a
  value beginning with `-`; reject embedded credentials (`user:pass@`).

## Consequences

- **X3 closes and X1 unblocks.** A private-repo customer gets a first-run path, and it is the local
  one, which needs nothing from us.
- **The paste-a-PAT-in-the-URL pattern is removed**, and with it the four-place leak. Rejecting
  embedded credentials at write time makes the old workaround fail loudly instead of silently
  persisting a secret.
- **Two real credential adapters ship (GitHub, ADO)** — both already have integrations in the tree —
  so the dispatch has two callers and is not speculative (`N11`). GitLab and Bitbucket ride the
  generic `SecretResolver` PAT path and get their own adapter only when a customer needs one.
- **A new `agent-cli` flag/subcommand surface and a validated request body are `K3` changes**, and the
  credential adapters touch the secrets seam — this ADR is the `K1` record for both.
- **The hosted worker stops being a place untrusted code is parsed with our secrets in scope** — for
  the opt-in path, by sandboxing; for the default path, by not running there at all.
- **Cost:** two supported execution shapes to verify rather than one, and a non-technical admin on the
  default path needs a runtime installed somewhere. Unit **D6**
  ([ADR 0071](0071-the-product-ontology-is-an-authored-schema-the-onboarding-interview-is-llm-run.md))
  owns making that legible; this ADR does not.

## Rejected alternatives

- **Keep hosted-first and only add credential injection.** Fixes the private-repo gap but leaves
  customer source and an unsandboxed parse on our compute, and still asks every customer to hand us a
  credential. Rejected: it solves the smaller half of the problem and contradicts ADR 0015's default.
- **A clone implementation per provider.** `N10`. They are all git; only the credential differs.
- **Store the token on `repo_connections`.** Rejected by ADR 0015's existing shape (`cache_config_ref`
  is a *name*, not a value) and by `N3`/`A13`.
- **Use a git credential helper that writes to disk.** Leaves the secret in a file whose lifetime we
  then have to manage; `GIT_ASKPASS` plus a deleted clone directory has no such residue.
- **Validate `remote_url` only at clone time.** The bad value is already stored and already returned by
  the read endpoints by then; write-time is the only place it stays out.
