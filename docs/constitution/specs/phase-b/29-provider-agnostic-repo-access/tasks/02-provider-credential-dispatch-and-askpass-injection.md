# Task 02: The provider credential dispatch, `GIT_ASKPASS` injection, and the GitHub + ADO adapters

**Spec:** [Provider-agnostic repository access & local-first onboarding](../spec-plan.md) — Implementation Plan step 2 (Planned Scope 4–8)
**Governing ADR:** [0070](../../../../../decisions/0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md) §1–§3
**Status:** **built 2026-09-01** — all 6 Steps done; `agent_core/git_credentials.py` (frozen dispatch, GitHub + PAT adapters), `GIT_ASKPASS` injection in `_clone`, wired into `cmd_onboard_repo`'s hosted path. pytest 318 → 322. Live private-repo clones (GitHub App / ADO PAT) unverified — no provider credentials in the build environment; they are the unit done-condition and belong to a session with real accounts. See impl log 2026-09-01.
**Depends on:** `tasks/01` built and verified. **Note:** `tasks/01` Step 5 (sandbox the hosted clone) was deferred to `tasks/03` — so at this point the hosted clone path is URL-validated but not yet sandboxed. The credential is injected via `GIT_ASKPASS` (never argv/URL/config) and redacted from errors, but the hosted worker still parses untrusted files with `ANTHROPIC_*`/`DATABASE_URL` in scope until `tasks/03` Step 8. The hosted `execution_mode` opt-in should not be offered to customers until then.

## ⚠️ Before you start — address these first

**1. Record the baseline.** `uv run pytest` → the count `tasks/01` left (≥ 312). `uv run alembic heads`.

**2. There are no forks.**
- **One clone path.** `RepoOnboarder._clone` stays the only implementation. Provider differences live
  **only** in credential resolution (VD1). A per-provider clone function is `N10` and the rejected
  alternative in ADR 0070.
- **The dispatch shape is already chosen** — frozen module-level mapping + thin adapters, exactly as
  `agent_core/integrations/cloud_query.py` does it and
  [ADR 0068](../../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
  froze it. Do not invent a registry, a plugin loader, or an ABC hierarchy.
- **GitHub's token function already exists.** `integrations/github_app.py::get_installation_token` is
  used by `pipeline.py::_model_b_installation_token`. Wire it; do not write a second one.
- **`GIT_ASKPASS` is the injection mechanism** (VD3). `git -c http.extraHeader=…` is argv and is
  rejected — see Review Note 2.

**3. Traps specific to this task:**
- **`repo_connections` must gain no credential column.** ADR 0015 and ADR 0070 §2 both forbid it. If a
  step seems to need one, you have taken a wrong turn.
- **`SecretResolver` resolves a *reference*, not a value.** The binding lives on `org_runtime_config`
  (`key_vault_uri` / `secrets_manager_arn` / `secret_manager_project`, P7). Resolve at use time,
  hold in memory, never persist.
- **An installation token is short-lived** (~1 hour). Mint per clone; never cache it to disk.
- **The `GIT_ASKPASS` helper is a file you create.** Write it into the ephemeral clone's temp parent
  (deleted with it), make it executable, and have it echo a value read from **its own environment** —
  the secret must not be written into the helper's source.
- **Redaction from `tasks/01` must be passed the resolved secret** so a failure message cannot echo it.

**4. Do not add tests unless the Evaluation Criteria name them** (`K7`). They name two.

---

## Steps

1. **`agent_core/git_credentials.py`** — new, small:
   - `resolve_git_credential(provider, org_id, connection, conn) -> tuple[str, str] | None`.
     `None` = use ambient credentials (local mode, or a public repo).
   - A frozen module-level dispatch `_ADAPTERS = {"github": …, "azure_devops": …, "gitlab": …,
     "bitbucket": …, "generic": …}` and a lookup that falls back to `generic` for an unknown provider.
   - Adapters are functions, not classes, unless a second method is genuinely needed.

2. **GitHub adapter.** Reads `org_runtime_config.github_installation_id` (P7), calls
   `github_app.get_installation_token(app_id, private_key, installation_id, repos)`, returns
   `("x-access-token", token)`.

3. **Generic / ADO / GitLab / Bitbucket adapter.** Resolves a PAT through
   `agent_core/secrets.py::SecretResolver` against the org's configured binding. Returns
   `(username_for_provider, pat)` — ADO accepts any username with a PAT as the password; GitLab uses
   `oauth2`; Bitbucket uses the account name with an app password. Encode that per-provider detail in
   the adapter and **nowhere else**.

4. **`GIT_ASKPASS` injection in `RepoOnboarder._clone`.**
   - Signature gains an optional credential (default `None` → today's behaviour exactly, so the public
     and local paths are untouched).
   - Write an executable helper script into the temp parent directory; it prints the value of a
     dedicated env var. Pass that env var in the subprocess environment only.
   - Set `GIT_TERMINAL_PROMPT=0` so a missing credential fails fast instead of hanging on a prompt.
   - After a successful clone, `git remote set-url origin <tokenless url>` so `.git/config` never
     carries a credential even inside the ephemeral clone.
   - Wrap failures with `redact_git_output(..., secrets=[the resolved secret])` from `tasks/01`.

5. **Wire resolution into the hosted onboarding path only.** `cmd_onboard_repo` resolves the adapter
   when it has an `--org-id`/`--connection-id` **and** the connection's `execution_mode` is `hosted`
   (the column arrives in `tasks/03`; until then, hosted is the only path — resolve whenever org and
   connection are present). Standalone/local invocation resolves nothing.

6. **Fail with a usable message.** A private repo with no configured credential must produce a clear
   `onboarding_state` error naming *what to configure* (which binding, which installation id) — not a
   raw git `Authentication failed`.

---

## Evaluation Criteria

- [ ] `resolve_git_credential` returns `None` for an unconfigured org and for `execution_mode='local'`;
      the clone then behaves byte-identically to today's public-repo path. (test ships here)
- [ ] The dispatch is frozen: `git diff` shows a module-level mapping, and `grep -rn "if provider ==" agent_core/`
      returns nothing outside `git_credentials.py`. (test ships here — a grep test, as ADR 0068 uses)
- [ ] A **private GitHub** repository clones to completion via an App installation token, and
      `onboarding_state` shows every step `done`.
- [ ] A **private Azure DevOps** repository clones to completion via a `SecretResolver`-resolved PAT.
- [ ] During the clone, `cat /proc/<git pid>/cmdline` contains no credential substring (capture it from
      a wrapper, or assert on the `subprocess.run` argv list — state which signal you used).
- [ ] After a successful private clone, `git -C <clone> config --get remote.origin.url` contains no
      credential.
- [ ] `grep -r` over `repo_connections` rows, `jobs.args_json`, and `onboarding_state` after a private
      onboard finds no credential substring.
- [ ] A private repo with **no** configured credential fails with a message naming the missing binding,
      and does not hang (`GIT_TERMINAL_PROMPT=0`).
- [ ] `uv run pytest` ≥ baseline.
