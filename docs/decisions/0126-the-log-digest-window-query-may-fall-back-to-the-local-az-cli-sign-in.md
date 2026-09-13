# 0126. The log-digest window query may fall back to the local `az` CLI sign-in

**Status:** Accepted
**Date:** 2026-09-13
**Unit:** A12 follow-up — `agent-cli logdigest` · spec
[phase-3/10](../constitution/specs/phase-3/10-live-log-digest-for-agent-sessions/spec-plan.md) ·
stream `deployment`
**Narrows:** [ADR 0079](0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md) §2
(federated first, `SecretResolver` second) — for one function only.

## Context

`agent-cli logdigest` exists so a developer or a Claude Code session can read the hosted web
app's App Insights window after doing something in the app. It is run on a developer laptop. The
A6 adapter's two credential tiers are both absent there: no federated grant exists for a `local`
org, and no one keeps `AGENT_AZURE_CLIENT_SECRET` on a laptop. Verified 2026-09-13: the command
could only reach the workspace when a test swapped in `AzureCliCredential` by hand; as shipped it
silently degraded to a file-only digest, and the hosted app has no local log file — so the digest
was empty exactly where it is meant to be used.

The repo already accepts ambient local sign-in elsewhere: `agent_core/secrets.py` reads Key Vault
with `DefaultAzureCredential`, and the GCP adapters keep ambient ADC working (ADR 0079 §2's GCP row).

## Decision

**`observability/azure_monitor.py::query_azure_monitor_window` — and only it — adds a third tier:
when there is no federated credential and the `SecretResolver` service-principal secrets are
missing, it uses `azure.identity.AzureCliCredential` (the developer's own `az login`).**

- `AzureCliCredential`, not `DefaultAzureCredential`: it names exactly one source, so a hosted
  worker can never pick up a managed identity or environment credential through this path by
  surprise.
- `query_azure_monitor` (A6/A8's per-alert query, which runs in the hosted worker) is unchanged —
  it still raises on missing credentials. The fallback is an opt-in argument of the shared
  `_logs_client` helper that only the window query passes.
- It reads with the signed-in person's own Azure RBAC, so it can see nothing that person cannot
  already see in the portal. Still read-only: one `query_workspace` call.
- If `az` is not signed in, the credential fails at query time and `logdigest` degrades to a
  file-only digest with a warning, exit 0 (spec VD4, unchanged).

Rejected: **`DefaultAzureCredential`** — too many implicit sources for a module that also runs in
the hosted worker. Rejected: **adding the fallback to `_logs_client` for both queries** — it would
change the hosted A8 path's failure from a named missing-credential error into an opaque
CLI-not-found error, for no user.

## Consequences

- `agent-cli logdigest --provider azure` works on any laptop with `az login` and Log Analytics
  Reader on the workspace; no secret needs to live on the machine.
- ADR 0079's two-tier rule still holds for every other adapter and for every hosted path.
