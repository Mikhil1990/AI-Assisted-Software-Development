# Task 04 — the repo-ADR page per merged repo, and keeping it through a full rewrite

**Spec:** [phase-b/86](../spec-plan.md) · ADR 0231 §4, ADR 0235 §3 · VD8 · session B · no migration

## ⚠️ Before you start

- `tasks/03` is verified and logged.
- Repo ADRs are **rendered by code** from the signed `feature_spec` packet. No model call. The AI
  never reconstructs a decision (ADR 0231 §4).
- The page is written only for a connection whose re-read in `tasks/03` succeeded and that has a
  merged PR.
- A full write (first read, new repo) must carry `decisions/request-*` pages through unchanged
  (Review Note 5). Do not change `replace_repo_docs_pages`: carry the pages in the caller.
- No test (K7). No commit or push (K8).

## Steps

1. In `agent_core/cli/close_update.py`, after a connection's re-read succeeds, render the page VD8
   describes from the dossier's latest signed `feature_spec` (`db.list_packets(...)`, `status ==
   "signed"`). The `Changes:` line lists that connection's `pages_rewritten` from the re-read's
   `repo_docs` step detail, each as a link to its page. Run `assert_storable(body, {})`, then
   `replace_repo_docs_pages(conn, org_id, connection_id, [page, decisions_index], links,
   only_page_keys=[page_key, "decisions"])` with `origin = "close"`.
2. In `agent_core/repo_docs.py::build_code_pages` (`:410-421`), list our `decisions/request-*` pages
   on the `decisions` index after the customer's records, each as a page link. Create the index when
   either source exists.
3. In `write_repo_docs_pages` (`:718-735`), when `only_pages` is `None`, read the stored
   `decisions/request-*` pages and their links and append them unchanged to the pages passed to
   `replace_repo_docs_pages`.
4. Add the page count to the job's JSON line (`repo_adr_pages`).

## Evaluation Criteria

The DB after `tasks/03` criterion 4, with a signed `feature_spec` whose payload has 2
`decisions_verified` rows and 1 `alternatives_considered` entry.

1. `decisions/request-<id8>` exists on the merged connection with `origin = close`, `status =
   current`, exactly **2** `## ` headings, each with `Decided:`, `Decided by:`, `Alternatives
   considered:` and `Changes:` lines. The first line links to the request page. Paste the body.
   *Corrected 2026-10-01 (VD8 note, owner #56):* each decision has `Decided:`, `Decided by:` and
   `Changes:` only; alternatives are the one section named in criterion 8.
2. Every link on it resolves to a stored page key; `repo_docs_links` rows for the page are `verified`.
3. `GET /api/orgs/{org}/repos/{repo}/repo-docs/pages/decisions` lists the page after the customer's
   records.
4. **It survives a full write.** Run `agent-cli onboard-repo --trigger first_read` for the connection.
   The page's `content_hash`, `version` and `updated_at` are unchanged; every other page behaves as
   before (per-page table pasted).
   *Corrected 2026-10-01:* `updated_at` is stamped on every page by any write (store behaviour, out
   of scope). The criterion is `content_hash` and `version` unchanged.
5. A dossier with no signed `feature_spec`, or none with `decisions_verified`, writes no page and the
   job prints `repo_adr_pages: 0`.
6. A body containing a line copied from a read file (inject one for the check) is refused by
   `assert_storable`: no page is written and the job exits 1 naming it.
   *Corrected 2026-10-01 (VD8 note):* inject a secret-shaped assignment and, separately, a fenced
   code line. Each is refused, writes no page, and makes the job exit 1 naming it.
7. Running `close-update` a second time on the same dossier changes no `repo_docs_pages` row (hashes
   pasted).
   *Added 2026-10-01 (owner #55, VD6 note):* this includes the added files' folder pages. Paste the
   `compare_commits` status that made each one skip on the second run.
8. *Added 2026-10-01 (owner #56, VD8 note):* the page has exactly **1** `## Alternatives considered
   for this request` section and no per-decision `Alternatives considered:` line (`grep -c` pasted).

## Blast radius

| Touched | Path:line | Who else reads it | Proof it is unaffected |
|---|---|---|---|
| `build_code_pages` decisions index | `agent_core/repo_docs.py:410-421` | every repo-docs write | Criterion 4; a repo with no our-page yields the same index as before |
| `write_repo_docs_pages` | `repo_docs.py:718-735` | first read, new repo, the click, the close | Criterion 4 |
| `replace_repo_docs_pages` | `agent_monitoring/db_sqlite.py:3794`, `db_postgres.py:2728` | all repo-docs writes | Called with a key list, not edited |
| `assert_storable` | `repo_docs.py:56-73` | every page write | Called, not edited |
| U42 / §09 readers of pages | `agent_core/brain_claims.py`, `derive_section_09` | claim checks; §09 | `decisions/request-*` lines hold no `[path#Name]` code links, so claim checks gain no new `name` match; §09 lists the page (`tasks/01` criterion 3) |

**Failure:** criterion 6; a failed page leaves the connection's other pages as `tasks/03` wrote them.
**What the user sees:** a Decisions page for the request under the repo's docs. **Backends:** no store
function added. **Docs to reconcile:** the `docs_sync` sections for `repo_docs.py`; `map/` in
`tasks/07`.

## Close the loop

One dated entry in `docs/status/phase-b-implementation-log.md`, naming session B done.
