# 0191. The hosted worker admits packets with a platform-minted internal credential — one per org, never a person's PAT

**Status:** Accepted
**Date:** 2026-09-22
**Stream:** `deployment`
**Builds on:** [ADR 0101](0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md)
(the admission boundary and its fail-closed rule — **amends only the credential model**, §2's
boundary stands for every caller), [ADR 0103](0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md)
§5 (one level-2 job per repo, cut at level-1 approval), [ADR 0153](0153-our-servers-never-change-or-run-a-customers-code-the-github-app-reads-and-comments-only.md)
§4 (the `AGENT_PLATFORM_HOSTED_WORKER=1` marker and the orchestrator's `job_env`), [ADR 0152](0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md)
§3 (`identity=None` for an automatic trigger — the worker's writes already need no credential),
[ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md)
(a token never decides), [ADR 0020](0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md)
(the external PAT's shape — unchanged), [ADR 0060](0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md)
(the catcher's scoped outbound PAT — a different population, untouched).

## Context

Checked against the code on 2026-09-22, not against a summary — all six anchors verified:

Every level-2 planning job the platform dispatched in production failed at packet admission before
any repo work. Four failed jobs across two requests — `aafb6edd`, `51706d31` (2026-09-21 12:24 UTC)
and `ee11e3cc`, `3ddde520` (2026-09-22 01:44 UTC), read from the production `jobs` table — all with
the identical refusal: *"REFUSED: this agent needs a signed 'repo_handoff' packet and could not
admit one. reason: unreachable — AGENT_PLATFORM_PAT is not set…"* (`agent_core/packet_admission.py`,
the `REFUSAL_UNREACHABLE` branch, verbatim).

The chain: PM approves scope (level-1) → `_approve_level_1_decision` cuts signed `repo_handoff`
packets and enqueues one level-2 job per repo (`agent_monitoring/api/_helpers.py:4443-4459`, ADR
0103 §5) → the hosted worker subprocess (`agent-cli level-2`, `AGENT_PLATFORM_HOSTED_WORKER=1` per
`agent_core/orchestrator.py:248-251`) calls `require_admitted_packet` (`agent_core/packet_admission.py:92-129`)
→ that function requires `AGENT_PLATFORM_PAT` in the environment and fails closed when absent. The
live App Service (`vyomgrid-dashboard`, `rg-vyomgrid-prod`) carries no `AGENT_PLATFORM_PAT` (verified
via `az webapp config appsettings list`; no `AGENT_PLATFORM_API_URL` either — that one is optional by
design, `agent_core/hosted_client.py:22-28`). Net effect: every scope approval in production dies at
level-2 dispatch; no `feature_spec` is ever drafted; the request→work cycle is blocked end-to-end.

**The read/write asymmetry, named honestly.** [ADR 0152](0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md)
§3 already lets the worker's *writes* through with `identity=None` — "an automatic trigger" runs on
our servers and skips the drafting-persona check (`agent_monitoring/plan_submissions.py:169`). So a
hosted job could write its plan without any credential, but could not *read* the signed packet it
was about to act on, because the read demanded a human's PAT. Reads demanded a person; writes needed
nothing. That asymmetry is the defect this ADR fixes: **reads now demand a platform credential, not
a human one.** The write-side decision is not reopened — `identity=None` stands.

**Token machinery today.** `agent_monitoring/auth.py:327-338` mints external PATs: per-user,
org-scoped, `sha256` hash-stored, shown once at mint time, never recoverable (`api_tokens` table;
`get_identity` in `agent_monitoring/api/_helpers.py:5515` resolves a bearer to `(user, org)` through
`get_api_token_by_hash` → `get_user`). A token the *platform itself* must present later cannot live
in that table as-is: there is no user to own it, and hash-only storage makes it unpresentable.

**Multi-org math.** A PAT is org-scoped; one token cannot admit another org's packet. Today there
is one customer org so one token would work; the moment a second org exists, the worker needs the
right credential per job. The job row already carries `org_id` (`enqueue_job(action, argv, org_id)`,
`agent_core/orchestrator.py:403`; the level-2 enqueue passes the real org) — **the job's `tenant_id`
is the lookup key**, and `org_id ≡ tenant_id` is the whole of tenancy (ADR 0067).

**Decided by the product owner before this session (not re-argued):** DB-direct admission is
rejected — the worker keeps going through the hosted API over HTTP for packet admission (ADR 0101
§2's boundary stays intact for every caller); a human's PAT must never serve the platform (the
set-one-person's-token stopgap was considered and rejected); the fix is an **internal, per-org PAT**
— minted automatically when an org is created, owned by the platform (not a person), managed
internally including expiry and rotation. Externally created (human) PATs remain exclusively for
local development ↔ web app exchange.

## Decision

### 1. The internal credential is a new token class — a platform-owned service credential, not a user

One internal credential per org, stored in its **own table** (`internal_service_credentials` or the
name the Code lane picks), keyed by `org_id`. It is never a row in `api_tokens`, never a synthetic
`users` row, and never minted through `POST /api/tokens`: it must not appear in Settings →
Advanced → API tokens, must not be revocable by a member, and must not distort attribution — a
person-shaped principal that isn't a person is exactly the noise [ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md)
exists to prevent.

A **synthetic service-principal user row** was rejected: it pollutes the user table and every member
list, and its "membership" is a fiction the persona checks would have to special-case anyway. A
`kind` column on `api_tokens` was rejected for the same reason plus one more: it welds the external
lifecycle (shown once, user-revoked, listed in Settings) to the internal one (never shown,
auto-rotated, never human-managed) in one table.

Identity resolution gains a third extractor branch in `get_identity`: a bearer token whose hash
matches an internal credential row resolves to `Identity(org_id=<row's org>, user_id=None,
auth_source="internal")`. Its authority is **read-only, org-scoped, and non-deciding by
construction**: it satisfies the packet-read routes the runtime calls over HTTP (the admission fetch
first; the allowlist is enumerated in `map/05` §6.1 when the code lands), and it fails every persona,
membership-slot, and gate-resolution check — [ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md)'s
"token never decides" is enforced by the credential's shape, not by convention.

**Amendment, 2026-09-28** — the initial `_INTERNAL_CREDENTIAL_ALLOWED_PATH` allowlist enumerated
only `GET /api/packets/{packet_id}`, the single-packet admission fetch this section names. It missed
the *whole-ratified-set* admission fetch (`GET /api/dossiers/{dossier_id}/required-packets`,
`_admit_ratified_set`, unit D13/ADR 0103 §1) — a second reader the hosted worker's own
`agent-cli plan --phase design --dossier-id ...` and `cmd_build`'s Step-0 admission both call. That
gap first surfaced live on 2026-09-27/28 (spec phase-b/62's tasks/03 hosted verification, still
open), stranding two production dossiers with a fail-closed `403` before any LLM call. The allowlist
now enumerates both routes; no other extractor behavior in this section changed — both routes share
the same `require_org_identity` dependency and neither branches on `identity.user_id`, so the
read-only/org-scoped/non-deciding posture above holds unchanged for the added route.

### 2. Storage — encrypted at rest with a server-side key; the risk is named and accepted

The platform must present the plaintext per job, so hash-only storage (the external token's posture)
cannot serve. The internal credential row stores **both** a `token_hash` (verification — the existing
bearer lookup, unchanged) and the **plaintext encrypted at rest** with a server-side key delivered
through the app's existing secret configuration channel (an App Service app setting sourced from
Key Vault, the same channel that already carries `github-app-private-key` and the SMTP password —
no new key-infrastructure decision is needed; the Code lane names the setting).

**The accepted risk, named:** this is a new security posture for this codebase. Anyone holding both
the production database and the app's key configuration can present as any org's worker for
admission *reads*. That is weaker than a human token's hash-only posture, and it is accepted because
the credential is org-scoped, read-only, non-deciding (§1), automatically rotated (§3), and useless
for signing, approving, or writing — every one of which stays behind a human or `identity=None`
system path. A **deterministically derived token** (`HMAC(master_key, org_id + epoch)`, recomputed
at injection so no plaintext is ever stored) was rejected: the API still needs a hash row to
discover *which org* presented a bearer, so the row and its epoch machinery exist anyway, and the
derivation adds a second minting shape to keep correct for no reduction in the real exposure (the
master key).

### 3. Expiry and rotation — 90-day lifetime, minted ahead at dispatch, immediate cutover

Lifetime is **90 days, calendar-based**. Rotation is **proactive and lazy at dispatch**: when the
orchestrator resolves an org's credential to inject it (§4), a credential that is missing, expired,
or within 7 days of expiry is re-minted first, then injected. Rotation cuts over **immediately** —
the old hash is revoked when the new row lands; there is no grace window (a second live credential
per org is exactly the parallel-implementation shape [N10] refuses). The exposure window is one job
in flight at the rotation instant; such a job fails closed once, with the diagnosis named in §6, and
is re-dispatched — the packets are signed and waiting, and "cut once" applies to hand-off packets,
never to jobs.

**Queued jobs are safe by construction:** injection happens at dispatch, not enqueue (§4), so a job
queued before a rotation is injected with the *current* credential when it actually starts. Rotation
invalidates no queued job.

### 4. Injection point — the orchestrator's `job_env`, per job, at dispatch

The orchestrator resolves the job's org's internal credential and adds `AGENT_PLATFORM_PAT` to
`job_env` (`agent_core/orchestrator.py:248-251`) — the same seam that already carries
`AGENT_PLATFORM_HOSTED_WORKER=1` ([ADR 0153](0153-our-servers-never-change-or-run-a-customers-code-the-github-app-reads-and-comments-only.md)
§4), one change in the one place that already builds the subprocess environment. Every hosted job
gets its org's credential — no allowlist of "gated actions" to maintain (the completeness invariant
of [ADR 0103](0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md)
§7 exists precisely because gate call sites grow; an allowlist here would drift the same way).

`require_admitted_packet` **does not change** — it keeps reading `AGENT_PLATFORM_PAT` from the
environment. That is the point of choosing the orchestrator: the developer's local `agent-cli`
path (external PAT, [ADR 0020](0020-web-session-is-a-cookie-ide-uses-a-revocable-pat.md)) gains no
new branch, and packet admission never behaves differently based on the hosted-worker marker —
two lookup paths selected by an env var is the shape [ADR 0101](0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md)
§1 refuses.

**Worker-resolved-at-admission was rejected:** it would put credential retrieval inside the runtime,
make `packet_admission` marker-sensitive, and spread the credential machinery from the orchestrator
(the platform component that owns dispatch) into `agent_core` (which today holds no platform
credentials at all).

If resolution fails at dispatch, the orchestrator records the failure on the job row, starts the job
without the variable, and lets the admission check refuse it (§6) — one code path, and
non-gated jobs are never killed by a credential problem they don't have.

### 5. Backfill — first-use lazy mint; no migration

Orgs created before this change get their internal credential the **first time the orchestrator
dispatches one of their jobs** (the §3 lazy-mint path *is* the backfill — same code, no separate
mechanism, nothing to run by hand). Orgs created after get theirs at org creation, per the product
owner's decision. The lazy path stays as a permanent safety net: a deleted or expired credential
self-heals at the next dispatch.

### 6. Failure posture — the refusal names the platform route, never "sign it" and never "set a personal PAT"

A job whose org's internal credential is missing, expired, or unverifiable fails closed with the
diagnosis quality [ADR 0101](0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md)
§4 demands: which packet type was required, that the packet is **signed and waiting** (with its id),
and — because "sign it" is no longer the fix — **which credential failed and who owns it**: the
platform's internal admission credential for this org. The route through is platform-side — the
credential is minted automatically by the platform; once it resolves, the job is re-dispatched with
a fresh `POST /api/jobs` carrying the original argv (hand-offs are cut once,
`_approve_level_1_decision` never re-dispatches on re-approval). When the hosted-worker marker is
set, the refusal must never suggest minting a personal token — that advice stays on the
developer-machine path, where it remains correct.

### 7. `agent-cli doctor` gains a hosted-worker credential check

With `AGENT_PLATFORM_HOSTED_WORKER=1` set, `doctor` (agent_core/cli/jobs.py:269) checks that the
internal credential store resolves: it reports, per org, whether a live (unexpired, unrevoked)
credential exists, and probes the hosted app with one resolved credential. A developer-machine
`doctor` is unchanged — the personal-PAT check stays exactly as it is, because that is still the
credential a local run presents.

### Relation to the catcher population (ADR 0060)

A customer's webhook catcher holds its own org-scoped, human-minted PAT ([ADR 0060](0060-the-webhook-catcher-runs-standalone-in-the-customer-cloud-the-queue-and-worker-stay-hosted.md)):
created by a signed-in person, per-user, shown once, revocable in Settings. Those are **external
tokens and stay external** — the internal credential does not ride `POST /api/tokens`, does not
appear beside them, and is not minted by any human action. The two populations share only the
verification surface (a bearer hash lookup resolving to an org-scoped identity), which is what
`get_identity`'s third branch provides.

## Rejected alternatives

- **DB-direct admission by the worker.** Rejected by the product owner before this session — ADR
  0101 §2's boundary stays intact for every caller; this ADR does not reopen it.
- **A human's PAT on the App Service.** Rejected by the product owner: a platform function must not
  depend on a person's credential that the person can revoke, that expires with their engagement,
  and that attributes platform traffic to a human.
- **One shared internal token across orgs.** Rejected by the multi-org math: a PAT is org-scoped;
  the second customer org breaks it, and "works today with one org" is not a design.
- **Synthetic service-principal user row / `kind` column on `api_tokens`.** Rejected — §1.
- **Hash-only storage with the plaintext re-derived per job.** Rejected — §2; the row machinery
  exists either way, and two minting shapes is the worse trade.
- **Rotation with a grace window.** Rejected — §3; one live credential per org, always.
- **Worker-resolves-at-admission.** Rejected — §4.
- **A migration to mint credentials for existing orgs.** Rejected — §5; first-use lazy mint needs no
  migration and self-heals.
- **An offline override or `--no-packet-check` for the worker.** Rejected — [ADR 0101](0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md)
  §2's own words: the answer to an untenable fail-closed cost is a superseding ADR, not a flag. This
  ADR supersedes only the credential model, and the cost is now carried by the platform instead of
  by a human's token.

## Consequences

- **The four failed jobs become re-dispatchable** once the implementation lands and a production
  image is deployed: re-approving scope will *not* retry them (hand-offs are cut once,
  `_helpers.py:4443-4459`); each needs a fresh `POST /api/jobs` with its original argv. Only then
  does the SMS-collector feature request resume at its live business-stakeholder step.
- **Implementation lands in a Code lane session** (not this one): the credential table + mint-at-
  org-creation + lazy mint, the orchestrator `job_env` injection, `get_identity`'s internal branch,
  the §6 refusal wording, the §7 doctor check, and tests per K7's rules — followed by a production
  image deploy, then the re-dispatch.
- **Public-surface and map reconciliations owed at implementation:** a `map/05` row for the internal
  credential's route allowlist and store, a `map/06` note for the §7 doctor behavior, and the env-var
  row for whatever setting name carries the encryption key. No route family is added — the token is
  presented on existing routes.
- **The read/write asymmetry closes from the read side only.** Writes keep `identity=None`
  ([ADR 0152](0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md)
  §3); the internal credential exists so *reads* stop demanding a person.
- **`AGENT_PLATFORM_PAT` becomes two credentials with one name** — an external, human-minted PAT on
  a developer's machine; an internal, platform-minted credential in a hosted worker's environment.
  The variable is the injection point, not the identity; which one it is follows from who set it.
  Help pages and `architecture/07` are in the implementation reconcile set.
