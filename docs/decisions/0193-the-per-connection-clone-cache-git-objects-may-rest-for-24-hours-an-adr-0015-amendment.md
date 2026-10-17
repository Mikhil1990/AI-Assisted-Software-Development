# 0193. The per-connection clone cache: git objects may rest for 24 hours — an ADR 0015 amendment

**Status:** Accepted (code built, unit R22). Owner ruling 2026-10-18: we store what the job needs, so the cache stays. [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md) now lists it as a stored item.
**Date:** 2026-09-26
**Amends:** [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md) — the at-rest rule. The owner signed off the terms in a Mode A session for unit **R22** (2026-09-26).
**Does not amend:** [ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) §1 — its rule is *where* reading runs (our servers, never the worker's own working directory) and every job still receives its own per-run throwaway checkout; only where the checkout's git objects come from changes, which is ADR 0015's territory. ADR 0149's "our servers now hold a per-run clone for every connected repo" consequence stays descriptive-true as written. [ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md)'s consent frame (consented to at repo connection) carries over unchanged — the cache holds only what the connection already consented to read.
**Unit:** R22 — spec [phase-b/64](../constitution/specs/phase-b/64-the-per-connection-clone-cache/spec-plan.md) · stream `deployment`.

## Context

Since R19 (`phase-d/30` `tasks/05`), every hosted repo-reading job clones `--depth 1` into a fresh
temp directory and deletes it on exit
(`agent_core/cli/_clone.py::per_run_checkout`: mkdtemp → `RepoOnboarder()._clone` → `shutil.rmtree`
in `finally`). Freshness is free, but every job pays the full clone over the network, every time,
per job — and several jobs a day against the same connection pay it redundantly. The product owner
decided (2026-09, review) to build a **shared per-connection clone cache**: one checkout per repo
connection, TTL-bound and fetch-refreshed, instead of a fresh clone per job.

That is precisely the lifetime ADR 0015 governs. ADR 0015's decision paragraph says the hosted app
"never holds a long-lived at-rest copy of customer source" and its cache model is "populated for the
duration of a run … and evicted after — not a persistent clone". ADR 0075 already narrowed the
"never holds a copy" clause for documentation files; this ADR narrows the cache-lifetime clause for
**git objects**. Everything else in ADR 0015 — no server-side execution against a durable clone, the
consent frame, the trust posture — is unchanged.

## Decision

**The hosted worker may keep, at rest, one git object store per repo connection — the objects only,
never a working tree, never a credential — for at most 24 hours since its last refresh, evicted on
use, with a fresh per-run clone always intact as the fallback.**

Precisely:

1. **What may live at rest:** the git **object store** (a bare/shallow mirror of the connection's
   default branch) under `/home/data/clone-cache/` on the hosted worker — the App Service's
   persistent `/home` mount the SQLite DB already uses (architecture/07); no new storage resource,
   no new cost (Basic/B1's 10 GB quota is already paid for; the cache is LRU-bounded well inside it).
   **Never a working tree at rest** — a job's work tree is a per-run throwaway local clone from the
   mirror, in `/tmp`, deleted on exit including on exception, exactly as today (R19's VD11 shape).
   **Never credentials** — nothing resolved through `git_credentials` (ADR 0070 §3's rules are
   inherited, not relaxed): no token, no askpass residue, no credential in the mirror's `.git/config`.
2. **How long:** a **24-hour TTL** from the entry's last refresh. After it, the cached checkout is
   evicted (or refreshed), never trusted.
2b. **Refreshed at close, too (owner, 2026-10-18).** When a shipped request's `close-update` job runs, it refreshes the
   mirror of each connection with a merged PR at once (`_clone.refresh_cache`), so the next planning or audit job
   clones the merged code and not a copy up to 24 h old. Best-effort: a failed refresh leaves the entry to the 24 h rule.
3. **How it is evicted — on use, never a poller:** eviction runs **at job start, inside the checkout
   path** — an expired or over-budget entry is deleted or refreshed when a job needs it, and LRU
   beyond the budget is evicted by the same on-use sweep. **No background sweeper.** This extends
   [ADR 0068](0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)'s
   no-periodic-poller stance to the hosted worker itself: the worker acts only when a job runs, and
   cache hygiene is part of the job's own checkout step, not a standing process. A connection that is
   disconnected has its entry deleted at disconnect time (the `doc_mirror_files` delete-on-disconnect
   precedent, ADR 0075).
4. **What never rests, and what never goes away:** credentials, tokens, anything from
   `git_credentials` — never. The **fresh per-run clone path is never removed**: any cache
   miss, lock timeout, corruption, or fetch failure falls back to today's exact behaviour (fresh
   `--depth 1` clone into a temp dir, deleted on exit). The cache can only ever be an optimization
   in front of that path; a job whose cache vanishes mid-run still succeeds.
5. **Tenancy:** the cache key is `(org_id, repo_connection_id)` — one entry per connection, never
   shared across orgs even for an identical `remote_url` ([ADR 0067](0067-each-team-is-its-own-org-there-are-no-sub-orgs.md)'s
   rule; the monorepo-indexed-twice cost is accepted there, and its cache twin is accepted here).

## Consequences

- **Every hosted repo-reading job gets cheaper**, not different: `per_run_checkout`'s signature,
  its callers (`plan`, `level-2`, `audit`, `open-dossier`'s PR path), and every job's observable
  behaviour (a real work tree, deleted after) are unchanged. The clone cost moves from "every job,
  over the network" to "first job after a TTL gap, over the network; the rest, a local hardlink clone".
- **Our servers now hold customer git objects at rest for up to 24 h** — the first true at-rest copy
  of source-derived data on our infrastructure, and the security-review surface grows by one
  directory tree. Named and accepted; it is the same trust bar ADR 0015 §Rejected-alternatives
  feared, arrived at deliberately, with the owner's sign-off, bounded by the TTL.
- **The B1's 10 GB quota is shared** (DB, logs, cache). The cache budget stays small and LRU-bounded;
  a full or degraded `/home` degrades to the fresh-clone fallback, never to job failure.
- **git-on-SMB is a named risk** (the `/home` mount is Azure Files; the 2026-09-16 cbm failure was
  cbm's ownership check, which git does not have). Mitigated by shape: the mirror alone rests on
  `/home`; work trees, askpass helpers and anything needing `chmod` stay in `/tmp`. If git-on-SMB
  proves too slow in practice, a custom Azure Files mount is a configuration change, not a code change.
- **No migration** — cache state is on-disk (directory mtimes, lock files), never in the DB.

## Rejected alternatives

- **A standalone Azure Files share / Redis / Blob / a cache VM.** New resources and new cost for
  what the already-paid `/home` mount provides; Redis and Blob are the wrong shape for git object
  stores; a cache VM is a new service to run (N9 territory) for one tenant's worth of clones.
- **One working checkout per connection, re-used in place.** Two concurrent jobs would mutate one
  tree (audit writes `codebase-map.json` into it; `_clone` writes the askpass helper beside it) —
  it would serialize jobs per connection and put a working tree at rest.
- **A background sweeper for expiry.** A standing poller on the worker (ADR 0068's stance says no);
  on-use eviction bounds staleness to the TTL and cost to job starts.
- **Cache-per-ref (every branch/PR ref kept).** PR refs are one-shot and unbounded; fetch-on-demand
  per extra ref keeps the store small. Rejected.
- **Extend the at-rest window or make it indefinite to save more network.** The 24 h TTL is the
  owner's bound; past it the cost saved is smaller than the custody risk added. Rejected.
