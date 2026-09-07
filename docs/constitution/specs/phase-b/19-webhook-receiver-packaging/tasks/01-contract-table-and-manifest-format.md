# tasks/01 — The adapter/trigger contract table + the packaging manifest format

**Mode B. Stream `deployment`. No executable code** — `map/` reconciliation, a JSON manifest, and
schema docs only.

> **Executed 2026-08-30** (same session as the phase-b/19 Mode A). See the `deployment.md` /
> `phase-b-implementation-log.md` entries. Delivered: `map/05` §6.1 contract table, `map/03` R6 +
> `phase-1/07` *Functional Behavior* reconciled, `cloud_deployment/webhook-bundle.json` + its
> README schema section. **The webhook `.py` diffs in the working tree are unit R3 work
> (ADR 0059 / phase-b/20, `built` 2026-08-30), not this task.** The contract table + VD1 were
> written against R3's final code and verified against
> `tests/cloud_deployment/test_{github,ado_boards}_webhook.py`.

## ⚠️ Before you start

- Read the spec plan's *Decisions* (ADR 0058 + VD1–VD4) and *Review Notes*.
- Read [ADR 0057](../../../../../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)
  — the whole "Carry the two-role framing into the R1 / R3 sessions" checklist is what a reviewer
  grades this task against.
- Read the current `map/05-surface-map.md` §2 (row for the cloud webhooks) and §6, and `map/03`
  R6 (already partly corrected by the 2026-08-30 split session — you are finishing it).
- Read the four adapter files and `TenantRegistry` / `TenantConfig` so the contract-table cells
  are exact, not paraphrased.
- Record the pytest baseline: `uv sync --extra dev --extra monitoring && uv run pytest` → **152
  passed** (no code changes this task, so it must still be 152 at the end).
- This task **must not** create `agent_core/cli.py::cmd_package_webhook` or any `.py` under
  `cloud_deployment/`. If you find yourself writing argparse, stop — that is `tasks/02`.

## Steps

1. **Write the contract table into `map/05-surface-map.md`.** A new subsection under §2 (or §6
   "Other surfaces"), titled *Adapter / trigger contract*. One row per trigger role:

   | Column | Content |
   |---|---|
   | Trigger role | e.g. "GitHub PR opened/synchronize/reopened" |
   | Source system | GitHub / GitHub / ADO Boards |
   | Handler + method | `GitHubWebhookHandler.handle_request` / `._handle_push` / `AdoBoardsWebhookHandler.handle_request` |
   | Route | `POST /github-webhook` (shared) / `POST /ado-webhook` |
   | Auth scheme | GitHub HMAC `X-Hub-Signature-256` / same / HTTP Basic `Authorization` |
   | Filter predicate | `action ∈ {opened,synchronize,reopened}` / `action is None and "commits" in payload and ref startswith refs/heads/` / `eventType == "workitem.updated" and newState == ADO_TRIGGER_STATE` |
   | Tenant/org resolution key | repo full-name or `installation.id` → `TenantRegistry` / **none in the request path** (worker does `remote_url` → `repo_connections`, ADR 0059 §3) / `revision.fields["System.TeamProject"]` → `lookup_by_ado_project` |
   | Enqueued job `action` | `impact-pr` / `reindex-push` (fan-out) / `plan` |
   | Job argv contract | the exact `argv` list each handler builds via `enqueue_webhook_job` (copy from the source, post-ADR 0059) |

   Add a sentence: Track C (R6–R9), A1, A2 **extend this table** with new rows; they do not
   re-derive what a handler must do.

2. **Finish reconciling `map/03` R6.** Confirm the R6 table's rows match the contract table
   exactly (same filter predicates, same resolution keys, same job actions). Add a cross-link:
   "Full per-trigger contract: `map/05` §Adapter / trigger contract." Fix any cell that disagrees.
   Leave the "Still synchronous in the request path (unit R3 closes this)" note.

3. **Fix `phase-1/07` *Functional Behavior*.** The fenced block still shows the pre-ADR-0026
   inline flow (`5. run Product Understanding → Change Impact`, `7. append to run history`).
   Replace it with the enqueue model: adapter → handler → validate / filter / resolve tenant /
   `enqueue_job(...)` → return `queued`; then a line that the pipeline (token exchange, diff
   fetch, PU→CIA, sticky comment) runs **out of request** in the `agent-cli impact-pr` worker job
   (ADR 0026), and a pointer to `map/03` R6 + the new contract table. Also soften scope row 1's
   "seven-step sequence" phrasing if it now misreads. Do **not** touch the Status line.

4. **Design and commit the packaging manifest.** Create `cloud_deployment/webhook-bundle.json`.
   Schema (document it in step 5, don't add a JSON-Schema file):

   ```json
   {
     "agent_platform_ref": "agent-platform @ git+https://github.com/Mikhil1990/AI-Assisted-Software-Development@<TAG>",
     "python_runtime": "3.12",
     "routes": [
       { "path": "/github-webhook", "handler": "agent_serverless.adapters.azure_functions:GitHubWebhookHandler", "auth": "github-hmac" },
       { "path": "/ado-webhook",    "handler": "agent_serverless.adapters.ado_boards_webhook:AdoBoardsWebhookHandler", "auth": "http-basic" }
     ],
     "env": [
       { "name": "GITHUB_WEBHOOK_SECRET", "group": "inbound-verification", "required": true },
       { "name": "ADO_WEBHOOK_AUTH_HEADER", "group": "inbound-verification", "required": false },
       { "name": "ADO_TRIGGER_STATE", "group": "inbound-verification", "required": false },
       { "name": "TENANT_REGISTRY_PATH", "group": "tenant-resolution", "required": true },
       { "name": "AGENT_PLATFORM_API_URL", "group": "hosted-enqueue", "required": true },
       { "name": "AGENT_PLATFORM_PAT", "group": "hosted-enqueue", "required": true }
     ],
     "clouds": {
       "azure": { "entrypoint": "agent_serverless.adapters.azure_functions:main", "provider_sdk": "azure-functions", "package_extra": "azure", "artifact": "function-app-dir" },
       "gcp":   { "entrypoint": "agent_serverless.adapters.gcp_functions:main",  "provider_sdk": "functions-framework", "artifact": "source-dir" },
       "aws":   { "entrypoint": "agent_serverless.adapters.aws_lambda:handler",  "provider_sdk": null, "artifact": "zip" }
     }
   }
   ```

   Hard constraints (a reviewer checks): **no** `"type"` / `"kind": "receiver"` key anywhere;
   `routes` is an array a new `{path,handler,auth}` entry can join with no schema change; **no**
   `AZURE_*` / `GOOGLE_*` / `AWS_*` / `ARM_*` name in `env`; **no** database credential
   (`AGENT_MONITORING_DB_*`, `SUPABASE_DB_URL`) — the enqueue group is `hosted-enqueue` only
   ([ADR 0060](../../../../../decisions/0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md)).
   `<TAG>` stays a literal placeholder until the `tasks/02` locked-pair release fills it.

   > **Example corrected 2026-09-07.** The `env[]` block originally drafted here carried a
   > `job-queue-persistence` group (`AGENT_MONITORING_DB_*`, `SUPABASE_DB_URL`) — written before
   > [ADR 0060](../../../../../decisions/0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md)
   > replaced direct queue writes with the hosted HTTPS enqueue the same day. The example above
   > now matches what `tasks/02` actually built (`cloud_deployment/webhook-bundle.json`); the
   > spec's Review Notes carry the same correction.

5. **Document the schema.** Add a `## Packaging manifest (`webhook-bundle.json`)` section to
   `cloud_deployment/README.md`: each top-level key, the `routes[]` / `env[]` / `clouds{}` shapes,
   the "additive route" property (cite ADR 0058), and that `agent-cli package-webhook` (`tasks/02`)
   is the only consumer. One paragraph on the Track C seam: R6–R9 add a route entry + a shim,
   same bundle.

6. **Reconcile the docs the `docs_sync` hook names** for every file you touched (`map/05`,
   `map/03`, `phase-1/07`, `cloud_deployment/README.md`) — that printed list is the reconcile set.

7. Run `uv run pytest` → still **152 passed**. Append the ledger entries (spec §9 of CLAUDE.md):
   `docs/status/deployment.md` and `docs/status/phase-b-implementation-log.md`.

## Evaluation Criteria

1. `map/05-surface-map.md` contains a table titled *Adapter / trigger contract* with **exactly
   three data rows** (the three trigger roles), each with all nine columns filled from source —
   verify: `grep -c "impact-pr\|onboard-repo\|plan" ` the section returns ≥3 and the argv cells
   match the literal `argv` lists in the three adapter files.
2. `map/03` R6 and the `map/05` contract table agree on filter predicate, resolution key and job
   `action` for all three roles (manual diff — no contradicting cell).
3. `phase-1/07` *Functional Behavior* no longer contains the string `run Product Understanding →
   Change Impact` inside the flow block; it names `enqueue_job` and points at ADR 0026 + the
   contract table. Its **Status line is unchanged**.
4. `cloud_deployment/webhook-bundle.json` exists and `python -c "import json,sys;
   d=json.load(open('cloud_deployment/webhook-bundle.json')); assert isinstance(d['routes'],list)
   and isinstance(d['env'],list) and set(d['clouds'])=={'azure','gcp','aws'};
   assert not any(k in json.dumps(d) for k in ('AZURE_','GOOGLE_','AWS_','ARM_'));
   assert 'type' not in d and 'kind' not in d; print('ok')"` prints `ok` (no cloud-credential
   name; no top-level `type`/`kind` key hard-wiring a bundle kind).
5. `cloud_deployment/README.md` has a *Packaging manifest* section documenting every top-level key
   and the additive-route property, citing ADR 0058.
6. `uv run pytest` → `152 passed`. `git status` shows only doc/manifest files changed — **no `.py`
   diff**.
7. Ledger entries appended to both `docs/status/deployment.md` and
   `docs/status/phase-b-implementation-log.md`.
