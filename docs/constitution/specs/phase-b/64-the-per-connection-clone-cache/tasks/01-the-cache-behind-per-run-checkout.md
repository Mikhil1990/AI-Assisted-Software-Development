# Task 01 — The cache behind `per_run_checkout`

**Spec:** [phase-b/64](../spec-plan.md) · **ADRs:** [0193](../../../../../decisions/0193-the-per-connection-clone-cache-git-objects-may-rest-for-24-hours-an-adr-0015-amendment.md) (the ADR 0015 amendment — read in full), [0149](../../../../../decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) §1, [0015](../../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md) (as amended), [0070](../../../../../decisions/0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md) §1–§3, [0067](../../../../../decisions/0067-each-team-is-its-own-org-there-are-no-sub-orgs.md), [0068](../../../../../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
**Session:** A. **Migration:** none (VD7). **New tests:** none unless asked (K7 — criteria verified with scratch scripts and real printed output).

---

## ⚠️ Before you start

- Read ADR 0193 in full, the spec's §Verified Decisions VD1–VD7, and every Review Note. The
  fallback rule (Review Note 1) and the no-credential-at-rest rule (Review Note 2) bind every step.
- Read `agent_core/cli/_clone.py` (the whole file — you are extending it), `RepoOnboarder._clone`
  (`agent_core/agents/onboarding.py:540`) and `git_credentials.resolve_git_credential` — the cache
  reuses both; there is no second clone implementation (ADR 0070 §1) and no second credential path.
- Read the four call sites — `plan_build.py:136`, `plan_build.py:632`, `audit.py:203`,
  `dossier.py:99` — and confirm none of them changes (the cache is inside `per_run_checkout`).
- **Out of scope, do not touch:** `dossier.py`'s no-PR opening pass (ADR 0176 §4 — it clones
  nothing and stays that way, Review Note 4); the `onboard-clone-` onboarding path (Review Note 5);
  `sre-digest`/`infra-audit`/`pipeline-audit` (Review Note 6); `agent_core/sandbox.py`'s limits (K10).
- The cache is keyed `(org_id, repo_connection_id)` — never a remote URL, never a bare connection id.

## Steps

1. **The mirror store** (in `agent_core/cli/_clone.py` — extend the module, no new file, A5): for
   key `(org_id, repo_connection_id)`, the entry is `/home/data/clone-cache/<org_id>/<connection_id>/`
   — a bare git store of the connection's **default branch only**, shallow (depth 1). Creation runs
   `git init --bare` + a credential-injected `git fetch --depth 1 origin <default-branch>` reusing
   `RepoOnboarder`'s askpass mechanism (added beside `_clone` in `onboarding.py` — one git path per
   operation, same credential injection, ADR 0070 §1); the store's `origin` remote is set to the
   **tokenless** URL. Record the entry's last-refresh time as an on-disk marker (the store's mtime
   or a marker file — on-disk only, never the DB, VD7).
2. **The refresh:** an entry past its 24 h TTL is refreshed, not trusted: `git fetch --prune` +
   updating the stored ref to origin's default branch (fetch, then force the local ref to
   `origin/<default>` — local state is never trusted, so a force-push is handled by construction,
   VD3). A ref that resolves locally without a fetch is still fetched within the refresh step —
   never skipped on the assumption it is current.
3. **The on-use sweep (the only eviction):** inside the checkout step, before the hand-off — delete
   entries past TTL for this key (they refresh instead), and LRU-evict the oldest entries anywhere
   under the cache root beyond the budget (~1–2 GiB / ~20 connections; name the constants at the top
   of the module). No background thread, no timer, no poller (ADR 0193 §3, ADR 0068).
4. **The lock:** a per-entry file lock (`O_CREAT | O_EXCL` lock file or `fcntl.flock` on a `.lock`
   file — pick one, say which) held only for create/refresh, never for the hand-off. A job that
   finds the lock held waits up to a short bounded timeout (name it; suggest ≤30 s), then **falls
   back to a fresh clone** — it never builds the mirror itself, never queues, never fails.
5. **The hand-off:** each job gets its own throwaway local clone from the mirror
   (`git clone <mirror-path> <fresh mkdtemp>` — local, hardlinked, no network), then the throwaway
   clone's `origin` is set to the tokenless remote URL so on-demand extra refs
   (`refs/pull/N/head`, a non-default branch) can be fetched from origin by the job's existing code
   (`fetch_pr_diff`'s repo_path use) with the normal credential path. The throwaway is `rmtree`d on
   exit — normal or exception — exactly as today. Two concurrent jobs never share a work tree (VD2).
6. **The fallback, everywhere:** a missing entry, a failed create/refresh, a lock timeout, a corrupt
   store (a `git fsck`-light integrity check or a failed fetch), or any unexpected exception in the
   cache path → log the reason (redacted) and run today's exact fresh-clone path. The cache can only
   ever be an optimization in front of this; no cache condition fails a job.
7. **The event:** one line through the existing notification pattern the job already emits —
   `cache: hit|miss|refresh|fallback`, the default branch ref, and the cache age (VD6). No new
   surface, no metrics store.
8. **Docs:** none this task — `tasks/02` carries the reconcile set (architecture/06, architecture/07,
   map/03, map/05) so the docs land with the build complete, not between sessions.

## Evaluation Criteria

*All verified with real printed output from scratch scripts against a local bare-repo fixture
registered as a connection (the R19 session-D shape: `monitoring_db`/`git_credentials`
monkeypatched); no LLM calls anywhere.*

1. **Hit:** a job's checkout on a warm cache yields a work tree containing the fixture's `README`
   (print the listing), built **without any network git invocation** (count network git subprocess
   calls = 0, print it), and the tree does not exist after the block — including when the block
   raises (print both, the R19 session-D criterion).
2. **Miss then refresh:** first checkout on a cold cache creates the mirror (print its path and the
   refresh marker) and pays exactly one network fetch; a second checkout within TTL performs no
   second fetch (print the network-call counts for both).
3. **Force-push safety:** move the fixture's default branch (a forced rewrite), refresh, and the
   next hand-off's tree matches the new tip, not the cached one (print the head commit before/after).
4. **Extra ref on demand:** a checkout handed to a `fetch_pr_diff`-shaped consumer fetches
   `refs/pull/1/head` from origin into the throwaway copy only — the mirror's refs are unchanged
   (print the mirror's `git for-each-ref` before/after).
5. **Fallback:** with the cache directory made unreadable, the mirror corrupted (truncated object),
   and the lock held (three separate runs — print each trigger), the job still succeeds via a fresh
   clone and its tree contains the fixture's `README`; each run's output carries
   `cache: fallback` and the redacted reason.
6. **No credential at rest:** after a create and a refresh, the mirror's `.git/config` contains the
   tokenless URL and no secret, and no file under the cache root contains the credential secret
   (grep the tree, print the match count = 0). The askpass helper exists only beside the throwaway
   clone in `/tmp` and is unlinked after (print its absence).
7. **Tenancy:** two orgs pointing at the same `remote_url` produce two distinct cache entries
   (print both paths); a job for org A never reads org B's entry.
8. **Eviction:** with the budget deliberately set to 2 entries, a third connection's checkout evicts
   the least-recently-used entry (print the cache root's listing before/after), and no sweeper
   process/thread exists (the sweep runs inside the checkout call — state where).
9. **Callers unchanged:** `git diff --stat agent_core/cli/plan_build.py agent_core/cli/audit.py
   agent_core/cli/dossier.py` shows no diff (print it).
10. **No migration:** `ls migrations/versions/` shows no file added by this task (print the tail);
    `uv run pytest` count recorded — no new tests added (K7), updated tests named if any.
