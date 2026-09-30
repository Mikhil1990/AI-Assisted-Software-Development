# Task 06 — the reader on each repo card, its two routes, the help wording, the map rows

**Spec:** [phase-b/84](../spec-plan.md) · ADR 0232 §4 · VD13, VD15, VD17 · session C · no migration

## ⚠️ Before you start

- `tasks/05`'s criteria are verified.
- Two **GET** routes only; no write route. The Profile is edited through its existing editor and routes
  (VD17). Every org member may read; nothing here is admin-gated.
- Honest states only: never show an empty page list as "no docs" when the repo has not been read.
- No new tests (K7); no commit or push (K8). A push deploys.

## Steps

1. **Routes** in `agent_monitoring/api/_app.py`, beside the repo-profile routes (`:2192-2268`), with
   `_require_org_membership`: `GET /api/orgs/{org_id}/repos/{repo_id}/repo-docs` → pages (VD13 fields)
   + the Profile entry (from `get_repo_connection_repo_profile`) + the `repo_docs` step state + the
   connection's `remote_url` and provider; `GET …/repo-docs/pages/{page_key:path}` → body + links.
   `404` for another org's connection or an unknown page.
2. **SPA.** `api.ts` + `types.ts` gain the two reads. New `pages/product/RepoDocs.tsx`: page list
   (Overview, Profile, Entry points, Contracts, Folders, Workflows, Decisions — kinds with no page not
   listed) and the selected page rendered as markdown; each line's links as chips —
   `<remote_url>/blob/<commit_sha>/<path>` for GitHub, plain text otherwise; `stale` and `unverified`
   tags; the Profile opens the existing `RepoProfileEditor`. `Repositories.tsx`: a **Repo docs** link on
   each card. `onboarding.tsx`: the checklist labels the `repo_docs` step. States per VD13.
3. **Help (VD15).** `docs/help/onboarding.md` §1 and the FAQ at `:256` gain VD15's sentence; re-render
   with `scripts/render_help_docs.py`.
4. **Map.** `map/01` feature row (repo docs), `map/03` R22 (the `repo_docs` step on every read; the
   click's re-read), `map/04` (`repo_docs_pages`, `repo_docs_links`, delete cascade), `map/05` (two
   routes).

## Evaluation Criteria

1. `curl` (or `TestClient`) as a member of org A: the list route returns ≥ 1 page for personalAgent with `status`, `version`, `commit_sha`; the page route returns a body and links; as a member of org B both return `404`.
2. `grep -n "@app.post\|@app.put\|@app.delete" agent_monitoring/api/_app.py | grep -c repo-docs` prints `0`.
3. `cd agent_monitoring/frontend && npx tsc --noEmit` exits 0, and `npm run build` exits 0.
4. Browser walk on a local server with the scratch DB (screenshots in the log): Product → Repositories → personalAgent → Repo docs shows the page list; a folder page shows its "what it does" line and file chips; a chip opens the GitHub file at the stored commit; a stale page shows its tag; a not-yet-read repo shows "Repo docs appear after this repository is read".
5. `grep -c "read-only mirror of your repository's docs and our own documentation of its code" docs/help/onboarding.md` prints ≥ `1`, and the rendered help output contains it.
6. `grep -n "repo_docs" docs/constitution/product/map/0{1,3,4,5}-*.md` shows a row in each of the four files.

## Close the loop

One dated entry in `docs/status/phase-b-implementation-log.md`. Flip this spec's Status line to
`built` (with the date and test count) and run `uv run python scripts/spec_status_rollup.py --write`.
Then the request's demo: on app.vyomgrid.com after the owner asks to deploy, walk as admin to
personalAgent's repo docs, and add a Checks-and-corrections row to request 05. The request stays open
for U42 and U43.
