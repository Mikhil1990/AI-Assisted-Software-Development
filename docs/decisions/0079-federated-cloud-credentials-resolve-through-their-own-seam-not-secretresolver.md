# 0079. Federated cloud credentials resolve through their own seam, not `SecretResolver`

**Status:** Accepted — **built** (unit R12, spec phase-b/30, 2026-09-03 — the `cloud_credentials` seam; extended by [0087](0087-aws-multi-region-reads-are-per-grant-and-never-silently-default.md))
**Date:** 2026-09-02
**Unit:** R12 — customer-granted cloud access · spec
[phase-b/30](../constitution/specs/phase-b/30-customer-granted-cloud-access/spec-plan.md) ·
stream `deployment`
**Companion:** [ADR 0078](0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
(the trust model this one wires in)
**K1 record for:** a new module on the credential seam consumed by every cloud-reading adapter.

## Context

[ADR 0078](0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
decides that a customer grants cloud read access by federation rather than by handing us a key. That
changes what the seven built cloud-reading call sites ask for. Today every one of them asks
`agent_core/secrets.py::SecretResolver` for **named strings**:

```python
resolve(name: str, env_var: Optional[str] = None, tenant_env=None) -> Optional[str]
```

`SecretResolver` is a good fit for what it does — one named value, four backends, additive fallback,
every existing `os.environ.get` call site still working. Every one of its callers depends on that
`Optional[str]` return: `git_credentials.py`, the Auth0 client secret, the Supabase DSN, the GitHub
App key, the ADO PAT.

A federated credential is not a named string. It is a **short-lived object with an expiry and a
different concrete type per cloud** — a `boto3` session or credential set from
`sts:AssumeRoleWithWebIdentity`, an `azure.core.credentials.TokenCredential`, a
`google.auth.credentials.Credentials` from a WIF exchange. It is obtained by an *exchange* (present
a signed assertion, receive a token), not by a lookup. It must be refreshed when it expires. And
which one you get depends on a grant record in the hosted DB, not on a secret name.

Forcing that through `resolve(name) -> Optional[str]` would mean either serializing a credential
object into a string, or widening the return type for every existing caller. Both break a contract
that five built things depend on.

The repo has already solved this exact shape once. [ADR 0070](0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md)
§1 put provider-specific *credential resolution* in its own module — `agent_core/git_credentials.py`
— built to the frozen-dispatch pattern [ADR 0068](0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
froze: a module-level `provider → adapter` mapping, thin adapters, no provider branching anywhere
else, and `SecretResolver` used *underneath* it where a named secret is genuinely what is wanted.

## Decision

**Federated cloud credentials resolve through a new module, `agent_core/cloud_credentials.py`,
built to the same frozen-dispatch shape as `git_credentials.py`. `SecretResolver` is unchanged and
keeps its contract.**

### 1. The interface

```python
resolve_cloud_credential(cloud: str, org_id: str, feature: str, conn) -> CloudCredential | None
```

- `cloud ∈ {azure, aws, gcp}`, dispatched through a module-level `_ADAPTERS` dict — one entry and
  one thin function per cloud, exactly as `git_credentials._ADAPTERS` does.
- Returns a `CloudCredential` — a frozen dataclass carrying the per-cloud credential object, its
  expiry, and the grant id it came from — or **`None` meaning "no federated grant is configured for
  this org and cloud; fall back to the existing path"**. That `None` is what keeps
  `execution_mode=local` and every self-hosted deployment working unchanged: it is the same
  "ambient credentials" signal `resolve_git_credential` already returns.
- `conn` is the monitoring-DB connection, to read the grant record — the same lazy
  `agent_monitoring.db` import `git_credentials.py` already makes, sanctioned there by ADR 0070 §2.

### 2. Where it sits in the call

Each of the seven adapters tries the federated credential first and falls back to its current
`SecretResolver` path when the grant is absent:

| Adapter | Federated | Falls back to |
|---|---|---|
| `integrations/azure_resource_query.py` | `TokenCredential` from the consented multi-tenant app | `ClientSecretCredential(azure-tenant-id, …)` |
| `integrations/aws_resource_query.py` | assumed-role creds | `aws-access-key-id` / `aws-secret-access-key` |
| `integrations/pipeline_query_aws.py` | assumed-role creds | same AWS key pair |
| `integrations/gcp_resource_query.py` | WIF-impersonated SA credentials | ambient ADC |
| `integrations/observability/azure_monitor.py` | `TokenCredential` | `ClientSecretCredential` |
| `integrations/observability/cloudwatch.py` | assumed-role creds | same AWS key pair |
| `integrations/observability/gcp_errors.py` | WIF-impersonated SA credentials | ambient ADC |

The two GCP adapters construct their clients with **no credentials argument at all** today
(`AssetServiceClient()`, `ErrorStatsServiceClient()`); both must widen to accept one. Azure and AWS
already take a credential and only change what they are handed.

### 3. What does not change

- **`SecretResolver` is untouched.** Same signature, same four backends, same callers. ADR 0078 §6
  keeps it as the path for everything outside customer cloud IAM.
- **`cloud_query.py`'s frozen dispatch is untouched.** `query_live_resources(tenant_env, resolver)`
  and `query_observability(provider, alert_ref, resolver, tenant_env)` keep their signatures; the
  credential swap happens inside each adapter, not at the dispatch.
- **Read-only by construction survives intact.** `cloud_credentials.py` joins the file list in
  `tests/agent_core/test_cloud_query_readonly.py`; the only AWS call it is permitted to make is
  `sts:AssumeRoleWithWebIdentity`, which mints nothing and reads nothing.
- **No credential is persisted.** A `CloudCredential` lives for the duration of one run, in memory,
  and the grant record holds only references ([ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md),
  ADR 0070 §2).

## Rejected alternatives

- **Widen `SecretResolver` to return credential objects.** One place for all credentials, which is
  superficially tidier. Rejected: it changes the return type of a function five built callers depend
  on for `Optional[str]`, and it mixes a *lookup* (name → value) with an *exchange* (assertion →
  short-lived token with an expiry) in one contract. The two have different failure modes, different
  lifetimes and different caching rules.
- **A credential adapter per consuming module.** Each of the seven adapters does its own exchange.
  Rejected: `N10` — seven copies of one token exchange, and the read-only grep test would have to
  learn `AssumeRoleWithWebIdentity` in seven files instead of one.
- **Put the exchange in `cloud_query.py`'s dispatch.** Rejected: the observability family
  (`base.py::query_observability`) is a *separate* frozen dispatch and would need the same code,
  reintroducing the duplication. Both dispatches should call one credential module, not own it.
- **Cache resolved credentials across runs in the hosted DB.** Rejected: it turns a deliberately
  ephemeral token into stored credential material — the thing ADR 0078 exists to avoid — for a
  saving of one sub-second STS call per run.

## Consequences

- **One new module on a seam, and seven adapters changed** — but each change is small: swap what is
  handed to an already-parameterized client, or (GCP) add the parameter.
- **A per-cloud SDK dependency question.** The AWS exchange needs `boto3` (already an extra), the
  GCP exchange `google-auth` (pulled in by the existing GCP extras), the Azure path `azure-identity`
  (already an extra). Every import stays lazy and inside the adapter function, per the pattern.
  Importing `cloud_credentials.py` must require no cloud SDK.
- **The fallback chain is now two-deep** (federated → secret store → env → `None`), so the error
  message when nothing resolves must name *both* remediations — connect a cloud grant, **or**
  configure the secret store — otherwise the failure reads as the old one and sends an admin to the
  wrong screen.
- **`git_credentials.py` and `cloud_credentials.py` are now two instances of the same pattern.** A
  third would be the moment to extract it; two is not (`N11`).
