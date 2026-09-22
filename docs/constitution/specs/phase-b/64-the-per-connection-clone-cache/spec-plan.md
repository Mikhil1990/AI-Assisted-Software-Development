# Spec Plan: the per-connection clone cache — one shared, TTL-bound, fetch-refreshed checkout per repo connection

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **R22** — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Governing ADR:** [0193](../../../../decisions/0193-the-per-connection-clone-cache-git-objects-may-rest-for-24-hours-an-adr-0015-amendment.md) (the ADR 0015 amendment — the unit's seam; read it in full first).
**Builds on:** [ADR 0149](../../../../decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) §1 (all repo reading on our servers — unchanged; the cache does not touch its per-run-checkout rule), [ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) (as amended by 0193), [ADR 0070](../../../../decisions/0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md) §1–§3 (one git path, GIT_ASKPASS injection, no credential at rest), [ADR 0079](../../../../decisions/0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md) (the credential seam — untouched), [ADR 0067](../../../../decisions/0067-each-team-is-its-own-org-there-are-no-sub-orgs.md) (tenancy: `org_id ≡ tenant_id`), [ADR 0068](../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md) (no pollers — extended to the worker's cache hygiene by ADR 0193), [ADR 0033](../../../../decisions/0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md) (a marker, not a brake — see Review Note 3), [ADR 0176](../../../../decisions/0176-the-request-form-picks-no-repo-the-dossier-opens-product-scoped-and-pr-evidence-attaches-to-the-prs-own-connection.md) §4 (the dossier's no-PR opening pass clones nothing and stays that way).

**Status:** `built` · 2026-09-26 · unit R22 · tasks/01 + tasks/02 built in one sitting (continued across an interrupted session) — all fifteen Evaluation Criteria verified with real printed output ([ADR 0193](../../../../decisions/0193-the-per-connection-clone-cache-git-objects-may-rest-for-24-hours-an-adr-0015-amendment.md), VD1–VD7; no migration, no new tests) · not verified: a live hosted run against a real remote (local bare-repo fixture + temp DB), a real credential end-to-end, the Postgres disconnect twin live (grep-verified), git-on-SMB latency — see `docs/status/phase-b-implementation-log.md` 2026-09-26 entry · stream `deployment`.

---

## Start here

| Session | Task files | What it does |
|---|---|---|
| **A** | `tasks/01` | The cache behind `per_run_checkout`: mirror create/fetch/refresh, TTL + LRU on-use eviction, per-entry lock, throwaway local-clone hand-off, corruption fallback, the cache event line |
| **B** | `tasks/02` | Disconnect eviction + the docs reconcile (architecture/06, architecture/07, map/03, map/05) |

**No migration.** Verified against the design: cache state is on-disk only (directory mtimes, lock
files) — no DB table, no column, no store function change. If a task turns out to want one, stop
and re-open Mode A rather than adding it silently.

**Rules both sessions carry:** run one task file to its Evaluation Criteria in full, with real
printed output, before starting the next; the fresh-clone **fallback is a criterion on every task
that touches the cache path** — a job whose cache is missing, corrupt, locked or expired still
succeeds exactly as today; no new tests unless the owner asks (K7 — criteria are verified with
scratch scripts and real output, the R19 session-D precedent).

## Problem

Every hosted repo-reading job pays a full network clone: `per_run_checkout` mkdtemps a temp dir,
`RepoOnboarder._clone` does `git clone --depth 1` over the network (credential GIT_ASKPASS-injected),
and the job's exit `rmtree`s it. Several jobs a day against the same connection pay the same clone
cost redundantly, and the B1 worker's clone latency is on every job's critical path. The owner
decided (2026-09, review) to build one shared, TTL-bound, fetch-refreshed checkout per repo
connection — the per-connection clone cache — ending at ADRs, Verified Decisions and `tasks/` files
(N17: no implementation code in Mode A).

## Existing System Fit

- `agent_core/cli/_clone.py::per_run_checkout` — the one helper every hosted repo-reading job shares
  (R19 VD11). The cache is integrated **inside it**: callers (`plan_build.py:136`, `:632`,
  `audit.py:203`, `dossier.py:99`) change not at all, and any future caller inherits the cache.
- `RepoOnboarder._clone` (`agent_core/agents/onboarding.py:540`) — the one clone implementation
  (ADR 0070 §1). The refresh operation (fetch) is added **beside it in the same module**, reusing the
  same askpass-injection mechanism and `git_credentials.resolve_git_credential` — never a second
  credential path, never a second clone implementation.
- `db.delete_repo_connection` (`agent_monitoring/db_sqlite.py:1649`) — already deletes the
  connection's `doc_mirror_files` rows on disconnect (ADR 0075's precedent); the cache entry joins it.
- `agent_core/sandbox.py` — the onboarding clone/index span is sandboxed there; the job paths run as
  orchestrator subprocesses with `job_env` (`agent_core/orchestrator.py:250`). The cache read/write
  must survive both: it touches only the cache directory and `/tmp`, injects no secrets into any
  environment a sandboxed child sees, and never widens sandbox limits (K10 untouched).
- `/home` on App Service (architecture/07) — the persistent mount the SQLite DB already uses; Basic
  (B1, `infra/dashboard/main.bicep:95`) carries a 10 GB quota already paid for.

## Functional Behavior

On a job's checkout: the `(org_id, repo_connection_id)` entry exists and is within its 24 h TTL →
**hit**: a throwaway local clone (hardlinked, no network) is made from the mirror into `/tmp` and
handed to the job as today. The entry is missing or past TTL → the mirror is created or refreshed
(`git fetch --prune` against origin's default branch, credential-injected as today) — **miss** or
**refresh** — then the same hand-off. The refresh or lock fails, the mirror is corrupt, or another
job holds the lock past a short timeout → **fallback**: today's fresh `--depth 1` clone, unchanged.
The expired/beyond-budget sweep (LRU) runs in the same on-use step — never a background process.
The job's notification output carries one cache event: `cache: hit|miss|refresh|fallback`, the ref,
and the cache age. Disconnection deletes the entry.

## Decisions Required Before Implementation

*All rows closed 2026-09-26 — recorded in [ADR 0193](../../../../decisions/0193-the-per-connection-clone-cache-git-objects-may-rest-for-24-hours-an-adr-0015-amendment.md) and Verified Decisions below. No open rows.*

| # | Decision | Status |
|---|---|---|
| D1 | Cache shape | ✅ Closed — VD2 |
| D2 | The ADR 0015 amendment (at-rest terms, TTL, eviction) | ✅ Closed — [ADR 0193](../../../../decisions/0193-the-per-connection-clone-cache-git-objects-may-rest-for-24-hours-an-adr-0015-amendment.md), VD1 |
| D3 | Freshness and refs | ✅ Closed — VD3 |
| D4 | Concurrency and tenancy | ✅ Closed — VD4 |
| D5 | Location and bounds (incl. storage cost) | ✅ Closed — VD5 |
| D6 | Observability | ✅ Closed — VD6 |

## Verified Decisions

*Decisions closed from repository evidence and the owner's signed-off answers (2026-09-26). A task
file states these; it never re-opens them.*

| # | Decision |
|---|---|
| **VD1** | The at-rest amendment is [ADR 0193](../../../../decisions/0193-the-per-connection-clone-cache-git-objects-may-rest-for-24-hours-an-adr-0015-amendment.md), owner-signed-off 2026-09-26: git objects only at rest (per connection, shallow, default branch); never a working tree; never credentials; 24 h TTL; eviction on-use at job start (no background sweeper — ADR 0068's stance extended to the worker); entry deleted on disconnect; the fresh-clone fallback always intact. It does **not** amend ADR 0149 §1 (owner confirmed): every job still gets its own per-run throwaway checkout; only the objects' provenance changes. |
| **VD2** | **Cache shape: one bare/shallow object store per connection + per-job throwaway local clones.** Consumers need a work tree (map/diff/audit read files; `_generate_map` writes `codebase-map.json` into the tree) and `.git` for fetch. One working checkout re-used in place is rejected: two concurrent jobs would mutate one tree and jobs would serialize per connection. The mirror stays read-only; each job hardlink-clones locally from it (no network) into `/tmp`. |
| **VD3** | **Freshness: cache the default branch only; fetch-on-demand per extra ref.** Within TTL, refresh by `git fetch --prune` + hard reset against origin's default branch — local state is never trusted, so a force-push is handled by construction. Non-default branches and PR refs (`refs/pull/N/head`) are fetched on demand from origin into the job's throwaway copy (cache-per-ref rejected: one-shot, unbounded). A corrupted cache is deleted and the job falls back to a fresh clone. |
| **VD4** | **Tenancy and concurrency:** cache key `(org_id, repo_connection_id)` — ADR 0067's rule; never shared across orgs even for an identical `remote_url`. Creation/refresh is serialized by a per-entry file lock; a job that finds the lock held waits briefly (a bounded timeout), then falls back to a fresh clone — never blocks indefinitely, never hands out a shared mutable tree. The cache is read-only to jobs. |
| **VD5** | **Location and bounds: `/home/data/clone-cache/`** on the App Service's persistent `/home` mount (architecture/07 — only `/home` survives redeploys, and the deploy workflow fires on every push to `main`, so an ephemeral location would make the TTL moot). **No new storage service and no new cost** — Basic/B1's 10 GB quota is already paid for (`infra/dashboard/main.bicep:95`); the owner's cost question closed 2026-09-26 with alternatives rejected: standalone Azure Files (~$0.06/GB-mo + a new account/mount/keys, buys nothing `/home` doesn't), Redis and Blob (wrong shape for git objects), a cache VM (new compute + N9 territory). Budget ~1–2 GiB / ~20 connections, LRU-evicted on use; the 2026-09-16 cbm-on-`/home` failure was cbm's ownership check, which git does not have; SMB is a named risk mitigated by mirror-only-on-`/home` (work trees and askpass helpers stay in `/tmp`). |
| **VD6** | **Observability:** one cache event per job through the existing notification channel logdigest already reads — `cache: hit|miss|refresh|fallback`, the ref, and the cache age. No new surface, no metrics store, no poller. |
| **VD7** | **No migration.** Cache state is on-disk (directory mtimes, lock files); no DB table, no column, no store function is added or changed. Verified against `db_sqlite.py` — the only connection-lifecycle write the cache adds is the delete hook inside the existing `delete_repo_connection` path. |

## Review Notes

*The regressions a naive reading of the criteria would ship. Read now, not at review time.*

1. **The fallback is the product, the cache is the optimization.** A task that makes the cache
   mandatory on any path — or that lets a cache failure fail a job — has inverted this. Every task
   touching the cache path carries the fallback criterion; verify it with the cache directory made
   unreadable/deleted/corrupt, not with the happy path alone.
2. **No credential may reach the cache.** The mirror's `.git/config` holds the tokenless URL (ADR
   0070 §3's rewrite); askpass helpers live in the throwaway `/tmp` clone, never beside the mirror;
   a naive refresh that reuses `_clone`'s URL-building against the mirror path can leak the
   username-injected URL into the mirror's config — check the mirror's config in the criteria.
3. **ADR 0033 is a marker, not a brake** — the owner pulled this unit forward ahead of the
   one-external-org threshold anyway, and that is legitimate: the cost being removed is observed in
   production (every hosted job's clone latency on the B1), not speculative. A speculative
   pull-forward would still need an ADR; this one *is* the ADR (0193).
4. **The dossier's no-PR opening pass clones nothing and must stay that way** (ADR 0176 §4, VD11's
   untouched sibling). `dossier.py:99`'s clone is inside `if pr_ref:` — a task that "simplifies" the
   entry conditions and clones on every open regresses a built decision.
5. **The `onboard-clone-` path is out of scope** — the onboarding clone runs once per connection
   (ADR 0149 §1's reading work); only the `per_run_checkout` job path caches. Do not wire
   `RepoOnboarder.run`/`_run_materialize_sandboxed` into the cache "for consistency".
6. **`sre-digest`/`infra-audit`/`pipeline-audit` are not wired through `per_run_checkout`** (the R19
   session-D log left them explicitly). They inherit nothing here and no task wires them — that
   remains a separately-named session's scope, exactly as R19's log recorded.
7. **Two concurrent jobs must never share a work tree.** The hand-off is a fresh throwaway local
   clone per job, even on a hit. A shared-worktree shortcut serializes or corrupts jobs (audit
   writes `codebase-map.json` into the tree) — Review Note 1 of VD2's rationale.
8. **R21 ordering:** R21 `tasks/03` (live image deploy + the four failed jobs' re-dispatch) has no
   file collision with this unit (it touches auth/db/orchestrator; the cache touches `_clone.py`/
   `onboarding.py`), but R21's deploy should land first; this unit's build rides a later image
   deploy. Do not decide R21's work in passing.
