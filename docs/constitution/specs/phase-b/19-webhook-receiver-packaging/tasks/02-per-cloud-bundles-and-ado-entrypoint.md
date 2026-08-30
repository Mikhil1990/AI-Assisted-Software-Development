# tasks/02 — The `package-webhook` bundler + the per-cloud ADO entry point

**Mode B. Stream `deployment`.** Executable code: one new `agent-cli` subcommand + one new
per-cloud entry point. No agent logic.

## ⚠️ Before you start

- `tasks/01` must be done — `cloud_deployment/webhook-bundle.json` and the contract table exist.
- Read ADR 0058 (one function per cloud, `routes[]` additive), VD1–VD3 in the spec plan.
- Read all four adapter files again. Note: `azure_functions.py::main` (`@app.route`),
  `gcp_functions.py::main`, `aws_lambda.py::handler` all wire **only** `GitHubWebhookHandler`.
  There is **no** ADO entry point — you are adding one per cloud, as a second route.
- Read `agent_core/cli.py` for the `add_parser` / `set_defaults(func=…)` / `cmd_*` pattern and the
  `doctor` subcommand (`tasks/03` of phase-b/16) as the closest precedent — a deterministic,
  no-LLM, no-network subcommand.
- `claude plugin validate --strict` and `uv run pytest` baseline first (**152**).
- K7: do not add tests unless asked. K3: the new subcommand is ask-first — it is pre-authorised by
  the spec's VD3, but surface the `--help` text before finalising.

## Steps

0. **Route `enqueue_webhook_job` through the hosted API ([ADR 0060](../../../../../decisions/0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md)).**
   `cloud_deployment/agent_serverless/adapters/_webhook_queue.py::enqueue_webhook_job` currently
   calls `agent_core.orchestrator.enqueue_job` (a direct monitoring-DB write). Change it to POST
   the job to the hosted API (`POST /api/jobs`, bearer PAT via `agent_core.hosted_client`, reading
   `AGENT_PLATFORM_API_URL` / `AGENT_PLATFORM_PAT`) so the catcher runs standalone in a customer's
   cloud with no DB. Keep a local-enqueue fallback when those env vars are unset (catcher +
   platform co-located on our own infra) — the seam decides. `POST /api/jobs` already exists
   (`map/05` §2); confirm its body accepts `{action, args_json:{argv}, org_id}` and add a
   `hosted_client` helper if none fits. Update `WEBHOOK_FANOUT_ORG` handling accordingly.

1. **Add the ADO route per cloud.** In each of `azure_functions.py`, `gcp_functions.py`,
   `aws_lambda.py`, add a second entry point wiring `AdoBoardsWebhookHandler`
   (`azure`: a second `@app.route(route="ado-webhook")`; `gcp`: a second function / a path branch;
   `aws`: dispatch on `event["rawPath"]`). Each is a thin shim: unwrap `(body_bytes,
   authorization_header)`, call `handle_request`, map the result dict to an HTTP response with the
   existing `_status_code_for` helper. **No forked logic** — same shape as the GitHub shim.
   Construct the handler from env (`ADO_WEBHOOK_AUTH_HEADER`).
2. **Update the local runners.** `azure_local_runner.py` / `gcp_local_runner.py` /
   `aws_local_runner.py` gain an ADO-path simulation (mirror `local_runner.py::simulate_ado_webhook`).
3. **Build `agent_core/cli.py::cmd_package_webhook`** + `add_parser("package-webhook")` with
   `--cloud {azure,gcp,aws}` (required), `--out <dir>` (required), `--ref <tag>` (optional; else
   read `agent_platform_ref` from the manifest). Deterministic, no LLM, no network. It:
   a. Loads `cloud_deployment/webhook-bundle.json` (locate via the installed package or `--manifest`).
   b. Emits into `<out>`:
      - `azure`: a Function App folder layout — `host.json`, a function dir per route pointing at
        the manifest `entrypoint`, `requirements.txt` (`azure-functions` + the VD2 pinned ref with
        `[azure]`), `.funcignore`.
      - `gcp`: a source dir — `main.py` re-exporting the manifest `entrypoint`(s),
        `requirements.txt` (`functions-framework` + pinned ref).
      - `aws`: a `bundle/` dir + a `build.sh` that `pip install`s the pinned ref into it and zips;
        `.env.example`.
      - all: `.env.example` listing the manifest `env[]` names grouped by `group`, and a short
        `DEPLOY.md` with the provider deploy command (from `cloud_deployment/README.md`).
   c. Exits 0 on success; non-zero with a one-line named error on a malformed/missing manifest or
      an unknown `--cloud`.
4. **Register in `map/05`** — a `package-webhook` row in the CLI table (deterministic contract:
   no LLM / no network, like `context`/`doctor`).
5. **README** — replace the three "Packaging (resolved …)" prose blocks with
   `agent-cli package-webhook --cloud <c> --out ./out/<c>` + the provider deploy command.
6. `claude plugin validate --strict` → exit 0. `uv run pytest` → **152** (or, if the graph/CLI
   help tests count subcommands, the new expected count — state it).
7. Ledger entries.

## Evaluation Criteria

1. `agent-cli package-webhook --cloud azure --out /tmp/wh-azure` exits 0 and `/tmp/wh-azure`
   contains `host.json`, `requirements.txt` (with the `git+…@` ref and `[azure]`), `.env.example`,
   `DEPLOY.md`. Same for `--cloud gcp` and `--cloud aws` (aws: a `build.sh` + `.env.example`).
2. `agent-cli package-webhook --cloud openstack --out /tmp/x` exits non-zero with a named error.
3. Every emitted `.env.example` contains `GITHUB_WEBHOOK_SECRET` and **no** `AZURE_`/`GOOGLE_`/
   `AWS_`/`ARM_` name (`grep` assertion).
4. Each cloud adapter module exposes an ADO entry point reachable by its local runner — running
   `python agent_serverless/azure_local_runner.py ado` (and gcp/aws) drives
   `AdoBoardsWebhookHandler` and prints a `success`/`ignored`/`error` result dict.
5. `grep -rn "GitHubWebhookHandler\|AdoBoardsWebhookHandler" cloud_deployment/agent_serverless/adapters/{gcp_functions,aws_lambda}.py` shows the ADO handler wired with **no** agent-logic import
   added (still only `enqueue_job` lazily, per `map/02` §Layers).
6. `claude plugin validate --strict` exit 0; `uv run pytest` green at the stated count.
7. `map/05` has a `package-webhook` row; `cloud_deployment/README.md` points at the verb.
