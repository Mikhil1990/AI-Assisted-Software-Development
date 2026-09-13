# X1 · tasks/01 — Register the GitHub App, and record it where secrets are recorded

**Session A, part 1 of 2** (with `tasks/02`). This task writes very little code and is still the
one that gates every other task in the spec.

## ⚠️ The App already exists — read this first

**Registered 2026-09-13, before any code was written. Do not create a second one.** Steps 1 and 2
below are therefore a *verification* pass, not a creation pass.

| Fact | Value |
|---|---|
| App ID | **4932891** — non-secret; it identifies an App, it does not authenticate as one |
| Slug | **`vyomgrid`** (from `GET /app`, 2026-09-14) |
| Private key | `~/.vyomgrid-secrets/vyomgrid.2026-09-13.private-key.pem`, mode 600 |
| In Key Vault | **Yes** — Step 3 done 2026-09-14 |
| Wired to App Service | **Yes** — Step 4 done 2026-09-14, both references *Resolved* |
| Installed anywhere | **No, and it must stay uninstalled until `tasks/03` ships the callback route.** An install today redirects to a route that does not exist and 404s |
| Client secret | One was generated. **Do not store it.** OAuth user authorization is disabled by design, so nothing consumes a client secret or client id |
| Permission set | **Verified 2026-09-14** via `GET /app`: exactly metadata + contents:read, no events, no webhook |
| Public | **No — private on 2026-09-14** (`/apps/vyomgrid` 404s logged out). Criterion *installable by any account* is **not met** |
| Setup URL / Redirect on update | **Unconfirmed** — not exposed by the API; transcribe from the settings page |

The `.pem` initially landed in the repository root, untracked and un-ignored. It was moved to
`~/.vyomgrid-secrets/` and `*.pem` / `*.key` were added to `.gitignore`. The key was also pasted
into a chat transcript; **the user reviewed that and accepted it — do not re-raise it.**

## ⚠️ Before you start

- Read [ADR 0127](../../../../../decisions/0127-repo-access-runs-through-one-vyomgrid-owned-github-app-an-accepted-exception-to-the-credential-free-posture.md)
  **§1 and §3 in full**, and this spec's [§Review Notes](../spec-plan.md#review-notes) 1.
- Read [07-deployment-view.md](../../../../../architecture/07-deployment-view.md) § Key Vault and
  § Non-secret identifiers. You are adding to both tables, and they are the record other sessions
  trust — `tasks/03` cannot be verified from anything else.
- **VD2 is closed: we own the App.** The customer-owned-App path is rejected for this spec. Do not
  add a "bring your own App" toggle, config key, or branch anywhere. `SecretResolver`'s existing
  per-tenant resolution stays as the *fallback*, untouched — you are adding a platform answer
  ahead of it, not replacing tenant resolution.
- **Most of this task happens outside the repository.** Registering a GitHub App and writing two
  Key Vault secrets are real-world actions. If you cannot perform them in this session, say so at
  the start and stop after Step 1 — do not write the code in `tasks/02`+ against an App that does
  not exist and report it as done.
- K8: no commit or push without being asked.

## Steps

1. **Write down what the App must be, then check the live App against it.** A short block in this task's log entry:
   the App name, the permissions it requests, whether it is public, and its callback URL. The
   permission set is the load-bearing part — repository **contents: read** is what the clone needs;
   anything beyond it widens the blast radius ADR 0127 §3 already accepts reluctantly. Metadata is
   mandatory on every App. Do not request write scopes; PR comments already resolve their own
   credential through `pipeline.py` and are not in this path.

2. **Register the App** against the VyomGrid GitHub account, installable by **any account**, with
   **Request user authorization (OAuth) during installation disabled** — we do not want a second
   identity leg (ADR 0032: the hosted app is the sole issuer).

   **The redirect target is the *Setup URL*, not the *Callback URL*.** GitHub's form has both, and
   they are not interchangeable: *Callback URL* is used only by the OAuth user-login flow, which
   this App deliberately does not use, while *Setup URL* (under **Post installation**) is where an
   install redirects and is the only one that receives `installation_id` and `setup_action`. Set
   **Setup URL** to `https://app.vyomgrid.com/auth/github/install/callback`, leave *Callback URL*
   empty, and enable **Redirect on update** so a changed installation reaches the same route.
   Setting the value on the wrong field produces an App that installs successfully and never tells
   us the id — a failure that looks like a bug in `tasks/03`.

   Leave the **webhook inactive**. Push fan-out reaches us through the customer-cloud catcher
   ([ADR 0060](../../../../../decisions/0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md)),
   not through this App; activating it here would create a second, undesigned inbound path.

3. **Store the credentials as platform secrets** in `vyomgriddashboardkv`:
   `github-app-id` and `github-app-private-key` (PKCS#8 PEM). These sit alongside `session-secret`,
   not in any customer's store.

4. **Wire them as App Service settings** via `@Microsoft.KeyVault(...)` references, to the env var
   names the code already reads — `GITHUB_APP_ID` and `GITHUB_APP_PRIVATE_KEY`. No code change is
   needed for resolution: `agent_core/secrets.py::SecretResolver` already tries env vars first, and
   `git_credentials.py::_github_adapter` already asks for exactly these two names. Confirm that by
   reading, not by assuming.

5. **Record both tables in `07-deployment-view.md`** — the two secrets in the Key Vault table with
   their purpose and consuming setting, and the App's **id and slug** in the non-secret identifiers
   table (an App id identifies an App; it does not authenticate as one, the same reasoning the
   table already applies to `AGENT_AZURE_GRANT_APP_CLIENT_ID`).

6. **Write the rotation note.** `github-app-private-key` is now the highest-value secret in the
   vault. State how it is rotated (generate a new private key in the App's settings, write it to
   Key Vault, restart; GitHub permits two keys briefly so there is no outage window) in the same
   section as the existing rotation guidance. ADR 0127 § Consequences owes this.

## Evaluation Criteria

Session A's criteria are external. Review Note 1: a green suite proves nothing here.

- [ ] The App exists and is installable by any account. Signal: `https://github.com/apps/<slug>`
      loads in a browser and offers an Install button.
- [ ] **The Setup URL — not the Callback URL — carries the redirect**, and *Redirect on update* is
      enabled. Signal: the App's settings page, transcribed. A Callback URL that is set while Setup
      URL is empty fails this criterion even though the App otherwise works.
- [ ] `az keyvault secret show --vault-name vyomgriddashboardkv --name github-app-id` and
      `--name github-app-private-key` both return a value. Paste the command and its (redacted)
      real output into the log — not a description of it.
- [ ] The App Service resolves both. Signal: the two settings appear in
      `az webapp config appsettings list` as `@Microsoft.KeyVault(...)` references, and the app
      still boots after the restart (`az webapp log tail`, or a `200` from `/api/health`).
- [ ] The requested permission set is **exactly** metadata + contents:read. Signal: the App's
      permissions page, transcribed into the log. Any additional scope is a Review-Note-1 failure
      and must be removed, not explained.
- [ ] `07-deployment-view.md` has both new Key Vault rows, the identifier row, and the rotation
      note. Signal: `git diff` on that file.
- [ ] `uv run pytest` is unchanged from the session's recorded baseline. This task changes no
      Python; a moved count means something else happened and is investigated before `tasks/02`.
