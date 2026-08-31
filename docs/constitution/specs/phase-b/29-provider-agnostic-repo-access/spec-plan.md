# Spec Plan: Provider-agnostic repository access & local-first onboarding

**Phase:** B — Platform hardening (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** X3 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md#x3--provider-agnostic-repository-access--local-first-onboarding). **Hard-blocks X1.**
**Depends on:** [phase-d/06](../../phase-d/06-onboarding-and-first-run/spec-plan.md) (`RepoOnboarder`, `onboarding_state`, the checklist) · [phase-1/08](../../phase-1/08-multi-tenant-registry/spec-plan.md) / unit P7 (`org_runtime_config` holds `github_installation_id`, the secret-store binding)
**Extends:** [phase-b/13](../13-native-skill-runs-reach-history/spec-plan.md) / [ADR 0044](../../../../decisions/0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md) (the runtime reports to hosted over a scoped PAT — the channel `tasks/03` reuses)
**Governing ADR:** [ADR 0070](../../../../decisions/0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md) — read it in full before this spec.
**Status:** `built` · 2026-09-01 · unit X3 · stream `deployment` · [ADR 0070](../../../../decisions/0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md). **UNIT X3 COMPLETE — all three task files built, X1 unblocked.** `tasks/01` (URL validation + redaction) and `tasks/02` (credential dispatch + `GIT_ASKPASS`) built 2026-09-01; `tasks/03` (local-first default, the shared onboard/reindex gate, HTTP onboarding-state reporting + fail-open spool, `--repo-path`/`agent-cli onboard`, push-webhook-vs-local, and Step 8 — `RepoOnboarder` split into `materialize`/`_finish` so the hosted clone/index/docs-bridge span runs inside `agent_core/sandbox.py`, derivation after, unsandboxed) built the same day. pytest 312→341 across all three tasks. Not verified: a live private-repo clone against a real GitHub/ADO account (no provider credentials in the build environment — the unit's done-condition is verified by construction + unit tests instead), and the Postgres migration roundtrip (no PG instance available).

---

## Start here

- **What this delivers, in one sentence:** one git path that clones GitHub, GitLab, Azure DevOps and
  Bitbucket repositories — public or private — with credentials injected per provider and never
  persisted, executed by default on the customer's own runtime, with the opt-in hosted path validated
  at write time and sandboxed.
- **Read before writing anything:** [ADR 0070](../../../../decisions/0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md)
  in full, [ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)
  (why local-first is the default posture, not a preference),
  [ADR 0068](../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
  § the adapter pattern (frozen dispatch, thin adapters — copy it, do not invent a second shape),
  this spec's **Review Notes**, and the last two entries of
  [direction-wedge.md](../../../../status/direction-wedge.md).
- **Test baseline:** record `uv run pytest` before the first edit. Expected **312 passed**
  (2026-08-31, after unit P7). If yours differs, say so before starting.
- **Task split:** `tasks/01` — write-time URL validation, stderr redaction, and the hosted clone moved
  inside `agent_core/sandbox.py`. No credentials. `tasks/02` — the provider credential dispatch,
  `GIT_ASKPASS` injection, GitHub App + ADO adapters; a private repo clones. `tasks/03` — local-first
  execution: onboarding runs on the customer runtime by default, reports over the phase-b/13 PAT
  channel, hosted clone becomes explicit opt-in.
- **Out of scope (named so a task does not drift into them):** the ontology and the onboarding
  interview (unit **D6**, [phase-d/13](../../phase-d/13-product-ontology-and-onboarding-interview/spec-plan.md)
  — this spec changes *how* onboarding runs, never *what it asks*); any change to what onboarding
  derives (D1's baseline sections stay exactly as they are); GitLab/Bitbucket *API* integrations
  (tickets, PRs) — only their credential path is in scope; writing anything back into a customer
  repository; the webhook receiver (units R1/R3).

---

## Problem

`agent_core/agents/onboarding.py::RepoOnboarder._clone` is a bare
`git clone --depth 1 <repo_url>` with no credential injection, executed by the hosted job worker.
Three defects follow from that one line, and [ADR 0070](../../../../decisions/0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md)
§ Context sets them out in full:

1. **Private repositories cannot be onboarded at all.** This hard-blocks X1.
2. **The only workaround — a PAT in the URL — leaks it into four places:**
   `repo_connections.remote_url`, the repo read endpoints, `jobs.args_json`, and
   `repo_connections.onboarding_state` (via raw git stderr, which the checklist renders to the UI).
3. **`remote_url` is unvalidated and the clone is unsandboxed.** `POST /api/orgs/{org_id}/repos`
   stores any string and it reaches `git clone` on our worker: `ext::sh -c …` is RCE, `file://` reads
   our disk, an internal address is SSRF, a leading `-` is argument injection. The subprocess inherits
   `ANTHROPIC_*` / `GITHUB_APP_*` / `DATABASE_URL`, and the indexer then parses untrusted files in the
   same process. `agent_core/sandbox.py` already solves this for LLM-authored test commands (`N7`) and
   is simply not called here.

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | `remote_url` validated at **write time** in `POST /api/orgs/{org_id}/repos`: `https://` or `ssh://`/`git@` only; no `file://`, no `ext::`, no other transport; no leading `-`; no embedded `user:pass@` | ⬜ | `tasks/01` |
| 2 | Git stderr redacted before it reaches `onboarding_state`, an API response, or a log line | ⬜ | `tasks/01` |
| 3 | The hosted clone + index + docs-bridge steps execute inside `agent_core/sandbox.py` (credential-stripped env, rlimits, timeout) | ✅ | moved to `tasks/03` Step 8, built 2026-09-01 — a **new caller** (`sandbox.run_test_command` gained an `extra_env` param for the injected `GIT_ASKPASS` secret), not a loosening (`K10` does not apply). `RepoOnboarder.run` split into `materialize()` (clone/map/docs-bridge — sandboxed for `hosted`) and `_finish()` (derive_baseline, unsandboxed, now runs *after* docs-bridge) |
| 4 | A frozen `provider → credential adapter` dispatch; thin adapters; no provider branching elsewhere in the clone path | ⬜ | `tasks/02` — ADR 0068's pattern |
| 5 | GitHub adapter mints an App installation token via the existing `github_app.get_installation_token` + `org_runtime_config.github_installation_id` | ⬜ | `tasks/02` — wire the existing function, do not write a second one |
| 6 | ADO / GitLab / Bitbucket / generic adapter resolves a PAT through `agent_core/secrets.py::SecretResolver` | ⬜ | `tasks/02` |
| 7 | Credential injected via `GIT_ASKPASS`; absent from argv, from the URL, and from the clone's `.git/config` | ⬜ | `tasks/02` |
| 8 | A private repository clones successfully on at least one provider | ⬜ | `tasks/02` — the unit's done-condition |
| 9 | `agent-cli onboard` runs the whole onboarding sequence **locally** against a checkout or a local clone using ambient git credentials, and reports results to hosted over the phase-b/13 scoped-PAT channel | ✅ | `tasks/03` — built 2026-09-01 (Steps 5-6) |
| 10 | Local is the **default**; the hosted clone is an explicit per-connection opt-in, recorded on the connection and visible in the checklist | ✅ | `tasks/03` — built 2026-09-01 (Steps 1-4); the SPA checklist render is deferred, no criterion requires it |

## Existing System Fit

Names the exact things to reuse. A duplicate mechanism is the failure mode.

- **`agent_core/sandbox.py`** — `run_test_command`, `_sandboxed_env`, `_rlimit_preexec`, the Docker and
  subprocess backends, and `cli_config.py::resolve_sandbox_config`. Requirement 3 adds a caller;
  it does **not** add a second sandbox, and it does not relax a limit (`K10`).
- **`agent_core/integrations/github_app.py::get_installation_token`** — already mints the token and is
  already used by `pipeline.py::_model_b_installation_token`. Requirement 5 wires the existing
  function into the clone path.
- **`agent_core/secrets.py::SecretResolver`** — the one resolver spanning env / AWS / GCP / Azure
  (`A13`). Every non-GitHub credential resolves through it.
- **`agent_core/integrations/cloud_query.py`** — the frozen-dispatch shape Track C proved and
  [ADR 0068](../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
  froze. Copy its structure for the credential dispatch.
- **`agent_monitoring/api.py::_validate_binding_reference`** (~719) — the existing write-time validator
  that 422s a credential-shaped value. Requirement 1's validator is its sibling and lives beside it.
- **`agent_monitoring/api.py::_enqueue_reindex_job`** (~1962) — the single enqueue path shared by the
  checklist onboard, `/reindex`, and the push webhook. `tasks/03`'s opt-in branch belongs here, not in
  a fork.
- **`agent_core/cli.py::cmd_onboard_repo`** (191) and `RepoOnboarder.run`'s `on_progress` callback —
  the local mode reuses this sequence and this callback verbatim; it is not a second onboarding
  implementation.
- **`agent_core/hosted_client.py`** + the fail-open spool at `~/.agent-platform/spool/` (phase-b/13) —
  the channel `tasks/03` reports through. Do not build a second client or a second spool.

## Functional Behavior (proposed)

```
Admin connects a repo (POST /api/orgs/{id}/repos):
  → validate remote_url  [scheme allowlist, no leading '-', no embedded credentials]
      reject → 422, nothing stored

Onboard, LOCAL (default):
  → customer runs `agent-cli onboard --repo-url … | --repo-path …` in their own runtime
  → git uses whatever credentials that machine already has   [no adapter, nothing resolved]
  → clone + index + product-rules + derive-baseline + docs-bridge   [unchanged]
  → results reported to hosted over the phase-b/13 scoped PAT; fail-open spool on error
  → onboarding_state updated by the hosted ingest, not by a hosted clone

Onboard, HOSTED (explicit opt-in on the connection):
  → job worker resolves the provider adapter   [frozen dispatch]
      github    → get_installation_token(org_runtime_config.github_installation_id)
      ado/gitlab/bitbucket/generic → SecretResolver(binding)
  → credential exported to a GIT_ASKPASS helper env, never argv, never the URL
  → clone + index + docs-bridge run INSIDE agent_core/sandbox.py
  → clone remote rewritten tokenless; clone dir deleted as today
  → any git stderr redacted before it reaches onboarding_state or a response
```

## API Contract (proposed)

| Route | Change |
|---|---|
| `POST /api/orgs/{org_id}/repos` | `remote_url` validated (requirement 1) → `422` with a message naming what was rejected. New optional `execution_mode` field, `"local"` (default) or `"hosted"` |
| `GET /api/orgs/{org_id}/repos/{repo_id}/onboarding` | `steps[].error` values are redacted; a new `execution_mode` field so the checklist can render the right instructions |
| `POST /api/orgs/{org_id}/repos/{repo_id}/onboard` | On a `local` connection, returns the runtime command the admin should run rather than enqueueing a hosted job |
| `POST /api/orgs/{org_id}/repos/{repo_id}/onboarding-state` | **New** (built `tasks/03` Step 5). PAT-authenticated (`get_identity`, the `/api/runs` shape), body `{"onboarding_state": {...}}`. How the local runtime — no DB access — reports per-step progress; `identity.org_id` must match the path org. |

**Push webhook against a `local` connection (Step 7, built 2026-09-01):** `GitHubWebhookHandler._handle_push`
→ `cmd_reindex_push` still fans out per matched `repo_connections` row, but the enqueue is gated through
the same `enqueue_reindex_job` `/onboard`/`/reindex` use: a `hosted` connection gets its `onboard-repo`
job as before; a `local` connection gets **no job** — `record_repo_connection_push_seen` still stamps
`last_push_seen_at` (so `stale` still computes), and `onboarding_state.awaiting_runtime` is set so
`GET .../onboarding` can tell the admin a re-index is due from their own runtime. No queue was invented
for the local case, matching the Risk table's "accepted support burden, D6 owns the UX" framing.

## Data Changes

One additive Alembic revision — **built as `0027_repo_execution_mode`** (2026-09-01, `0026_org_runtime_config` was head).

| Table | Column | Notes |
|---|---|---|
| `repo_connections` | `execution_mode TEXT NOT NULL DEFAULT 'local'` | `'local'｜'hosted'`, enforced in the API write path (`_validate_execution_mode`), not a schema `CHECK` (the `0026` pattern). Backfill: a row with a non-null `last_reindexed_at` (already completed a hosted onboard) → `'hosted'`; every other row → `'local'` |

No table holds a credential. `repo_connections` keeps `cache_config_ref` as a *reference* and gains no
`access_token` field — ADR 0070 §2.

## Contracts (proposed)

- **Credential adapter:** `resolve_git_credential(provider, org_id, connection) -> (username, secret) | None`.
  `None` means "use ambient credentials" (local mode, or a public repo). The dispatch is frozen at
  module level; adding a provider is a new entry plus a new adapter and nothing else.
- **Redaction:** `redact_git_output(text, secrets) -> str` — a pure function, applied at every boundary
  where git output leaves the subprocess. It must redact the resolved credential *and* anything
  matching a `user:pass@` form, since a legacy stored URL may still carry one.

## Risks & Open Questions

| Risk | Handling |
|---|---|
| An existing `repo_connections` row already holds a PAT in its `remote_url` | `tasks/01` step 1 names the migration-time check: detect, redact in every read path, and surface it to the admin as an action. **Do not silently rewrite a stored URL** — the customer must rotate that token |
| `GIT_ASKPASS` behaves differently across git versions / Windows runtimes | `tasks/02` pins the minimum git version in the Evaluation Criteria and verifies the credential is absent from `/proc/<pid>/cmdline` on Linux; other platforms are noted, not claimed |
| Sandboxing the clone breaks network access git needs | `sandbox.py` defaults to `--network none`; the clone step needs egress to the git host. `tasks/01` gives the clone step its own network policy **without changing the default for test runs** (`K10`) |
| Local mode shifts a support burden onto the customer's machine | Accepted; unit **D6** owns making it legible. This spec ships the mechanism, not the onboarding UX |
| GitLab / Bitbucket have no API integration in the tree | Deliberate — only their *credential* path is in scope (requirement 6). Ticket/PR integration stays customer-driven (unit A1's shape) |

## Implementation Plan

1. Write-time URL validation + redaction + the hosted clone inside the sandbox — `tasks/01`.
2. The credential dispatch, `GIT_ASKPASS` injection, GitHub + ADO adapters — `tasks/02`.
3. Local-first execution and the `execution_mode` default flip — `tasks/03`.

## Decisions Required Before Implementation

**None.** All decisions are closed by [ADR 0070](../../../../decisions/0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md).
A task that reads like a fork is a defect in the task file — see *Verified Decisions*.

## Verified Decisions

| # | Decision | Where |
|---|---|---|
| VD1 | One clone path for all providers; only credential resolution is provider-specific | ADR 0070 §1 |
| VD2 | GitHub uses an App installation token; every other provider uses a `SecretResolver` PAT; local mode uses ambient credentials | ADR 0070 §2 |
| VD3 | No credential in argv, in the URL, in `.git/config`, or in an error string | ADR 0070 §3 |
| VD4 | Local execution is the default; hosted clone is an explicit opt-in | ADR 0070 §4 |
| VD5 | The hosted path is sandboxed and its URL allowlisted at write time | ADR 0070 §5 |
| VD6 | Two real adapters ship (GitHub, ADO); GitLab and Bitbucket ride the generic PAT path | ADR 0070 § Consequences |

## Constitutional Alignment

- `A5` — extends `RepoOnboarder`, `sandbox.py`, `api.py` and the existing dispatch pattern; adds one
  small credential-adapter module. No new service (`N9`), no second clone path (`N10`).
- `A13` / `N3` — every non-GitHub credential resolves through `SecretResolver`; nothing hardcoded.
- `N7` — extends the sandbox's reach to the clone rather than adding a second isolation mechanism.
- `K1` — the credential seam and the onboarding execution seam are both recorded in ADR 0070.
- `K3` — the `remote_url` contract change and the `agent-cli onboard` surface change are ADR-recorded.
- `K7` — tests only where the Success Criteria name them.

## Success Criteria

- A private repository on GitHub and on Azure DevOps each onboard to completion.
- No credential appears in `/proc/<pid>/cmdline` during a clone, in the clone's `.git/config`, in
  `repo_connections`, in `jobs.args_json`, or in `onboarding_state`.
- `POST /api/orgs/{id}/repos` returns `422` for each of: an `ext::` URL, a `file://` URL, a URL
  beginning with `-`, and a URL containing `user:pass@`.
- The hosted clone runs with `ANTHROPIC_*`, `GITHUB_APP_*` and `DATABASE_URL` absent from its
  environment.
- `agent-cli onboard` completes locally against a private repo with no platform-held credential, and
  the hosted `onboarding_state` reflects it.
- `uv run pytest` passes at or above the recorded baseline.

## Review Notes

Regressions that pass a naive reading of the Success Criteria — read these before reviewing.

1. **A redaction that only covers the resolved credential is incomplete.** A legacy stored URL may
   carry `user:pass@` from before validation existed. Redaction must match the *form*, not just the
   value in hand.
2. **"No credential in argv" is not satisfied by `git -c http.extraHeader=…`.** `-c` is argv.
   `GIT_ASKPASS` plus the environment is the decided mechanism (VD3).
3. **Giving the clone step network access must not widen the default sandbox policy.** If a reviewer
   sees `DEFAULT_NETWORK` changed, or `resolve_sandbox_config`'s default altered, that is the
   regression — the clone step takes its own policy (`K10`).
4. **`execution_mode` defaulting to `local` while `_enqueue_reindex_job` still fires** would leave both
   paths running. The opt-in must gate the enqueue, not merely annotate it.
5. **A second onboarding sequence in local mode is the failure this spec exists to avoid.** Local mode
   calls the same `RepoOnboarder.run` with the same `on_progress` callback; if the diff contains a
   parallel step list, reject it (`N10`).
6. **Do not let this spec touch what onboarding derives.** Baseline sections 01/03/12 and their
   LLM-credential hard-fail (D1 / ADR 0048) are unchanged. A diff that alters `BaselineDeriver`, the
   derived section set, or the checklist's *content* has drifted into unit D6.
