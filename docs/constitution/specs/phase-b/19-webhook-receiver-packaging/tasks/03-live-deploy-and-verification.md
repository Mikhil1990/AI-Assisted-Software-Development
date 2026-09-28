# tasks/03 — Live deploy + verification (SEPARATE SESSION, real cloud credentials)

**Mode B. Stream `deployment`.** **Not this session.** Needs real Azure / GCP / AWS accounts and
credentials, and resolves the Model B queue/worker topology open question. Schedule only when a
signed org needs a self-hosted receiver ([ADR 0033](../../../../../decisions/0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md)
as amended) — or as a deliberate pull-forward with its own note.

## ⚠️ Before you start

- `tasks/01` + `tasks/02` done; `agent-cli package-webhook` emits all three bundles with exit 0.
- The queue/worker topology is **settled**: [ADR 0060](../../../../../decisions/0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md)
  — only the catcher deploys to the customer cloud; the queue + worker stay hosted; the catcher
  enqueues over HTTPS with a scoped PAT (`tasks/02` step 0 wires this). This session mints that PAT,
  points the catcher at the hosted `AGENT_PLATFORM_API_URL`, and verifies the round trip. No
  per-customer queue/worker infra to stand up.
- The `agent_platform_ref` `<TAG>` placeholder in `webhook-bundle.json` is filled with the current
  locked-pair release tag (ADR 0052 §3); if a bump is needed, that is a locked-pair release (K8).

## Steps (outline — the session refines)

1. Fill `webhook-bundle.json` `agent_platform_ref` with the release tag; commit (K8 gated).
2. For each cloud: `agent-cli package-webhook --cloud <c> --out ./out/<c>`, provision the function
   (provider CLI from `DEPLOY.md`), set the VD1 env schema (real secrets, the org-scoped git
   credential for the build), deploy.
3. Register the `TenantRegistry` entry / `repo_connections` row for a test repo.
4. Send a signed test webhook to each `/github-webhook` (PR + push payloads). (The `/ado-webhook` route was retired 2026-09-28, [ADR 0226](../../../../../decisions/0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md).)
5. Confirm each returns `200`/`202`, and a `queued` `jobs` row appears **on the hosted platform**
   (via `GET /api/jobs`), then the hosted worker runs it to a `runs` record.

## Evaluation Criteria

1. Each of the three deployed `/github-webhook` endpoints returns `2xx` to a correctly-signed test
   PR-opened payload and `401` to a bad signature.
2. ~~Each `/ado-webhook` returns `2xx` …~~ — retired 2026-09-28 with the route ([ADR 0226](../../../../../decisions/0226-work-is-taken-only-through-the-web-app-and-claude-code-the-ado-ticket-chain-and-the-ci-review-action-are-retired.md)).
3. A `jobs` row with the expected `action` (`impact-pr` / `reindex-push` → `onboard-repo`) is created for
   each, in the resolved queue store.
4. No Azure/GCP/AWS credential and no database credential is present in any function's
   configuration — only the VD1 schema (inbound-verification + `TENANT_REGISTRY_PATH` +
   `AGENT_PLATFORM_API_URL`/`_PAT`).
5. The `queued` row and the resulting `runs` record are on the **hosted** platform, reached by the
   catcher's single outbound `POST /api/jobs` (ADR 0060).
6. `docs/architecture/07-deployment-view.md` updated with the Model B receiver deployment;
   `phase-1/07` and phase-b/19 Status lines flipped to `built`.
