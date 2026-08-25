# Testing changes against the live container before committing

The dashboard runs on **Azure App Service (Web App for Containers)**, not Kubernetes — see
[docs/architecture/07-deployment-view.md](../architecture/07-deployment-view.md). There is no pod
and no `kubectl`; the equivalent surface is SSH into the App Service's running container via
Azure's built-in web SSH (Kudu), either from the terminal or from VS Code.

SSH access requires an `sshd` server running inside the container on port 2222 — added via
[`docker-entrypoint.sh`](../../docker-entrypoint.sh) and the [`Dockerfile`](../../Dockerfile).
This ships in the image; nothing further to enable once that change is deployed.

Two ways to validate a code change against the running container before it's committed to
GitHub. Both are **scratch testing only** — nothing done this way survives a container
restart/redeploy (except files under `/home`, which is the persistent mount — see the deployment
doc), and neither is a substitute for committing the real fix to the repo.

**Default: Option A.** Option B is set up as a fallback for cases where multi-file / iterative
in-container editing is easier than repeated file copies.

---

## Option A (default) — copy the edited file into the container via SSH

Requires the Azure CLI (`az`) logged in and access to the `vyomgrid-dashboard-plan` App Service,
and the SSH-enabled image (see above) to be the one currently deployed.

```bash
# 1. Open an SSH session into the running container
az webapp ssh --resource-group <RESOURCE_GROUP> --name <APP_SERVICE_NAME>

# 2. From your local machine, copy the edited file in (App Service SSH also exposes SFTP on the
#    same session at https://<app-name>.scm.azurewebsites.net/webssh/host, or use `az webapp deploy`
#    for single files). Simplest: paste/overwrite the file contents directly inside the SSH session
#    using the container's editor (vi/nano), since App Service doesn't support arbitrary `scp`.

# 3. Restart the process reading that file (inside the SSH session)
#    e.g. supervisorctl restart <service>, or kill the PID and let the entrypoint respawn it

# 4. Check it worked
az webapp log tail --resource-group <RESOURCE_GROUP> --name <APP_SERVICE_NAME>
```

Once it works: port the same change into the real file in this repo, commit, push, let CI build
the image (per the Dockerfile/GitHub Actions OIDC flow in the deployment doc), redeploy normally.

---

## Option B — attach VS Code directly to the App Service container

Requires one-time tooling setup. **No code changes needed** — this is purely a dev-tooling setup,
same purpose as Option A, it just gives a live file-explorer/editing session against the
container's filesystem instead of manual SSH copy/paste.

### One-time setup

1. Confirm the Azure CLI is installed and logged into the right subscription: `az account show`.
2. In VS Code, install the extension **Azure App Service**
   (`ms-azuretools.vscode-azureappservice`).
3. Also make sure **Dev Containers** (`ms-vscode-remote.remote-containers`) is installed — the
   App Service extension uses it to open the remote session.
4. Sign in to Azure inside VS Code (Command Palette → "Azure: Sign In").
5. Reload VS Code.

### Each time you want to test

1. Open the **Azure** panel in VS Code's sidebar.
2. Expand your subscription → App Services → find `vyomgrid-dashboard-plan`'s web app.
3. Right-click the app → **SSH into Web App** (or **Start Remote Debugging** / **Open in Editor**
   depending on extension version).
4. A terminal/session opens directly inside the running container's filesystem — edit files there.
5. Restart the process the same way as Option A step 3.
6. Check logs the same way (`az webapp log tail`, or **View Streaming Logs** from the same
   right-click menu).

Note: this only works while the container has the SSH sidecar enabled, which is the App Service
default for the Linux "Web App for Containers" plan we use — no extra config expected.

### Caveats (both options)

- Changes outside `/home` are lost on container restart/redeploy; `/home` persists but should
  still not be treated as a permanent home for code changes.
- No history, no code review, no test suite runs against these changes.
- Always port the confirmed-working change back into the repo and go through the normal
  commit → CI → deploy path before considering it done.
