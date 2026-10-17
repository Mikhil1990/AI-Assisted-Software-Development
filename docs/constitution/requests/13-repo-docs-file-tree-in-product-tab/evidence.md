# Evidence — request 13

Written by the evidence worker ([brief](../evidence-worker.md)). Facts only, never decisions.
Every item carries a `path:line` reference. Quotes of the owner go to statements.md, not here.
The request's own folder is never evidence.

**Gathered:** 2026-10-17 · **By:** Claude Code (VS Code) · Sonnet 5.5 · stream `frontend-ux`
**Marks:** VERIFIED = I saw it · INFERRED = from what is named · UNKNOWN = what is needed.
**Production data:** read-only `scripts/proddb.py` snapshot taken 2026-10-17 (deleted at the end of the session). Page times in the snapshot are 2026-10-04.

## Headline (read this first)

A repo docs reader **already exists**. It sits inside Product → Repositories, under each repo card, behind a "Repo docs" button. It has a page list on the left and the page on the right. It has **no repo dropdown** and **no folder tree**: the left side is a flat list grouped by kind. So the owner's ask is a new place and a new shape for something that exists, not a new feature. (A1, A2)

## Background

- The trigger: a review of a personalAgent architecture-review packet (dossier 2c7f3de8, 2026-10-14) failed. The owner wants to see the repo docs the Design step reads, to judge their quality. This is from the owner's brief to the worker, not from a repo file.
- Re-check of the brief's numbers against the snapshot:
  - personalAgent: **31** pages, 137,183 chars. agentWhatsAppInterface: **10** pages, 40,689 chars. Together **41** pages, 177,872 chars. The brief says "35 pages (178K chars)". The chars match the two repos together; the page count does not (see CONFLICTING). Query: `select repo_connection_id,count(*),sum(length(body_md)) from repo_docs_pages group by 1` → 2 rows.
  - Page commit: personalAgent pages are all at `79971d7`; agentWhatsAppInterface pages all at `5044fee`. VERIFIED (same query, `group_concat(distinct substr(commit_sha,1,7))`).
  - `last_push_seen_at` is empty for both connections. VERIFIED (`select … from repo_connections` → both `None`). `last_reindexed_at`: personalAgent `2026-10-04T19:04:08`, agentWhatsAppInterface `2026-10-04T18:57:27`.
  - "main moved to a9c5880 (PR #4)": UNKNOWN. I did not read GitHub. The SPA and the API do not hold the repo's current head (C13).
  - "Page writer reads only direct files of a folder, max 12 files, 8000 chars each": VERIFIED — `agent_core/repo_docs.py:31-32` (`MAX_FILES_PER_PAGE = 12`, `MAX_CHARS_PER_FILE = 8000`), `:196-198` (`_is_direct`), `:679` and `:689` (the caps are applied). Note `:689`: a file of a ticked folder that was read whole is still cut at 8000 here. Out of scope for this request.

## SCENARIO TODAY

The request has no Scenario yet (see the draft below). These rows follow the owner's statement #1.

| Scenario step | What happens today | `path:line` |
|---|---|---|
| Open Product | Product opens on the Overview tab. Six tabs: Overview, Setup, Repositories, Full write-up, Features, Connections. | `agent_monitoring/frontend/src/pages/Product.tsx:81-88`, `:99` |
| Find the repo docs | There is no tab for them. The reader is behind the "Repo docs" button on each repo card in the Repositories tab. | `pages/product/Repositories.tsx:132-140` |
| Pick a repo | No dropdown. Each repo has its own card and its own button. | `pages/product/Repositories.tsx:132-140` |
| See the structure on the left | A flat list: Profile, then Overview, Entry points, Contracts, Folders, Workflows, Decisions as headed groups. Folder pages are a flat list of titles, not nested. | `pages/product/RepoDocs.tsx:17-24`, `:221-250` |
| See the selected file on the right | The selected page (Markdown, per-line source chips, "Written from commit xxxxxxx"). | `pages/product/RepoDocs.tsx:148-180` |
| Repo never read | One sentence instead of the grid. | `pages/product/RepoDocs.tsx:210-219` |

## A. What exists today

**1. Where RepoDocs is mounted — VERIFIED**
- Only one place mounts it: `Repositories.tsx:140` (`{docsOpen && <RepoDocs orgId={orgId} repoId={r.id} />}`), inside `RepoCard`, behind a toggle button ("Repo docs" / "Hide repo docs", `:132-138`). `grep -rn "<RepoDocs"` over `src/` returns this one hit.
- `Repositories` is rendered by Product's `repos` tab: `Product.tsx:909-911` (`<TabsContent value="repos"><Repositories orgId={orgId} onChanged={refreshRepos} /></TabsContent>`).
- Tabs (`Product.tsx:81-88`, type `ProductTab` at `pages/product/Overview.tsx:20`):

| key | label | content |
|---|---|---|
| `overview` | Overview | `pages/product/Overview.tsx` |
| `setup` | Setup | `Stepper` + step bodies (`steps.tsx`, `questions.tsx`, `PartsTree.tsx`, `sections.tsx`) |
| `repos` | Repositories | `pages/product/Repositories.tsx` (cards; `RepoDocs` inside) |
| `writeup` | Full write-up | `pages/product/WriteUp.tsx` |
| `features` | Features | `pages/product/BenchmarkPanel.tsx` |
| `connections` | Connections | `pages/product/connections.tsx` + `LogsPanel.tsx` |

- Tab state: `?tab=`; an unknown value falls back to `overview` (`Product.tsx:97-99`). Switching tabs replaces all params: `setSearchParams(next === "overview" ? {} : { tab: next })` (`:163-165`). `?step=` is used only by Setup (`:100-104`, `:167-169`). `?section=` also read (`openArc42Section`).

**2. What RepoDocs.tsx shows — VERIFIED** (`pages/product/RepoDocs.tsx`, 276 lines)
- Left `<nav aria-label="Repo docs pages">` (`:222`), grid `md:grid-cols-[15rem_minmax(0,1fr)]` (`:221`).
- First entry "Profile" if `index.profile` (`:223-227`). It opens `RepoProfileEditor` — an editable document, not a repo-docs page (`:158-165`).
- Then groups in a fixed order (`:17-24`): Overview, Entry points, Contracts, Folders, Workflows, Decisions. A group heading shows only for folder, workflow, or when the group has more than one page (`:233`). Folder and workflow rows show `p.title` with backticks removed; other rows show the group name (`:240`).
- The right side is `PageView` (`:148-180`): badges for `stale` ("Out of date — the code changed since this was written") and `failed`; the line "Written from commit `abc1234`"; then `PageBody`.
- Source links: each stored link becomes a chip below its line; the `[path#Name]` marker in the text is removed with `MARKER` (`:26`). A chip links to `<remote_url>/blob/<commit_sha>/<path>` for GitHub only (`:29-33`); else it shows the path as text. A link starting `repo-docs:` is a cross-repo chip with the fixed label "another repository's docs" and no href (`:16`, `:36-38`, `:71`). Chips carry "Out of date" (link `stale`) or "Not linked to a file" (link `unverified`) (`:59-60`). The header comment says a `name` link means "found in the linked file's text", never "verified" (`:3-4`).
- States: failed step banner (`:204-209`); empty states (`:210-219`): "being read — repo docs appear when it finishes" / "Repo docs appear after this repository is read" / "The previous docs, if any, are kept — re-read to try again." / "This repository was read before repo docs existed — re-read it to write them."
- Default selection: the `overview` page, else Profile, else the first page (`:191`). The selection is component state only, not in the URL (`:185`).

**3. How a repo is picked today — VERIFIED**
- RepoDocs has **no selector**; it takes `orgId` and `repoId` as props (`RepoDocs.tsx:182`).
- Product loads the list once: `const [repos, setRepos] = useState<RepoConnection[]>([])` (`Product.tsx:106`), from `fetchRepoConnections(orgId)` → `GET /api/orgs/{org_id}/repos` (`api.ts:279-281`; handler `_app.py:1908`). Order from the store: `ORDER BY created_at DESC` (`db_sqlite.py:1765-1769`).
- Label: `repoLabel(remote_url)` = the last two path segments, e.g. `Mikhil1990/personalAgent` (`pages/product/repos.tsx:13-17`).
- The Write-up tab uses `repos[0].id` — "one write-up for the product, reached through any connected repo" (`Product.tsx:913-927`, ADR 0138). No picker there either.
- A shared repo-picker component: none found. `grep` for `<select` / a picker in `pages/product/` shows none; `Repositories.tsx` renders one card per repo. `components/ui/` holds avatar, badge, brand-mark, button, dialog, disclosure, dropdown-menu, skeleton, switch, tabs, tooltip — no `select` file (VERIFIED by `ls`); a Radix `dropdown-menu` is installed.

**4. API — VERIFIED**
- `GET /api/orgs/{org_id}/repos/{repo_id}/repo-docs` (`agent_monitoring/api/_app.py:2340-2374`). Fields: `repo_id`, `remote_url` (redacted), `provider`, `read` (bool: `last_reindexed_at` set), `status` (onboarding status, default `not_started`), `step` (the `repo_docs` step without `calls`, or null), `pages` (list, no bodies), `profile` (`{version}` or null).
- Page summary fields (`types.ts:439-449`; SQL `db_sqlite.py:4018-4025`, ordered by `page_key`): `page_key`, `kind`, `title`, `folder_path`, `summary`, `version`, `commit_sha`, `status` (`current|stale|failed`), `error`. The snapshot table also has `origin` (`ai|code|close`) and `updated_at`, but the list column set `_REPO_DOCS_PAGE_LIST_COLUMNS` is the one that decides what the route returns — UNKNOWN from this read whether `origin`/`updated_at` are in it (not opened). The TS type has neither.
- `GET …/repo-docs/pages/{page_key:path}` (`_app.py:2376-2392`): returns the whole row (`SELECT *`, `db_sqlite.py:4028-4047`) plus `links` ordered by `line_no`. Link fields (`types.ts:451-457`): `line_no`, `target_kind` (`file|route|class|name`), `target_path`, `target_name`, `status` (`verified|unverified|stale`). The table also has `blob_sha`, `checked_at`.
- Who may call: `_require_org_membership(conn, identity, org_id)` — any member, not admin-only; 404 for another org's repo or a missing page (`_app.py:2336-2338`, `:2352`, `:2382-2388`).
- SPA client: `getRepoDocs`, `getRepoDocsPage` (`api.ts:891-897`), page key path-encoded segment by segment.
- Related routes (also member-scoped), `GET …/docs-mirror` (list, no text) and `GET …/docs-mirror/{file_path:path}` (one file with `text`) at `_app.py:3388-3437`. No SPA client for them: `grep -n "docs-mirror\|docMirror" api.ts` → no hits.

**5. Other tree / viewer components — VERIFIED**
- `pages/product/PartsTree.tsx` uses `react-arborist` (`import { Tree, … } from "react-arborist"`, line 4). Fed by `buildFolderNodes(repoUrl, folders: ProductFolder[]): PartsTreeNode[]` (`:163`). Rows are a fixed height; the row must stay on one line and the name truncates (`PartsTree.tsx:11-13`). It is the parts tree of ADR 0142, with labels; it is not a document viewer.
- `package.json` (frontend): `react-arborist 3.16.0`, `react-markdown 10.1.0`, `remark-gfm 4.0.1`, Radix tabs/dropdown-menu/dialog/tooltip, `lucide-react`. No syntax-highlight library. No other tree library.
- Markdown: `components/Markdown.tsx` — `react-markdown` + `remark-gfm`, `skipHtml`, images shown as links, links open in a new tab (`:7-22`). Heading ids are opt-in (`:48-60`).
- A file viewer for source text: none in the SPA. `UnifiedDiff.tsx` shows diffs only.

**6. Docs that describe this screen — a change would reconcile these (VERIFIED they exist; whether each must change depends on the decision)**
- `docs/constitution/product/map/01-feature-map.md:403` — F23 row "The reader: Product → Repositories → each repo card's **Repo docs** · `RepoDocs.tsx` → …".
- `docs/constitution/product/map/05-surface-map.md:202-203` — the two GET routes; `:290` — SPA route list line for Product/Settings. ADR 0164 says its Product paragraph is updated when the redesign lands (`docs/decisions/0164-…md`, Consequences).
- `docs/help/connect-your-repo-and-cloud.md:105-115` — "across **six tabs**" and a bullet per tab. A new tab makes this wrong. The help copy is rendered into `agent_monitoring/frontend/src/helpContent.generated.ts` by `scripts/render_help_docs.py` (hand-edit forbidden; `render_help_docs.py --check` is used in recent sessions, `frontend-ux.md:4368`).
- `docs/help/onboarding.md:27` — the "Repo docs" row.
- `docs/architecture/workflows/01-repo-and-product-brain.md` — no row names the reader (grep for `RepoDocs|repo docs|Repo docs` hit only rows 2.11, 4.5, 4.9, which are about writing, not reading).
- `docs/constitution/specs/phase-b/84-repo-docs-from-the-code/spec-plan.md:189` — VD13 (see D17).
- Visual test list `frontend/src/test/visual/ui.pw.ts:15-17` names Product tabs by key (overview, setup, repos); it does not list all six.

## B. What the "file structure" could be made of

**7. Two candidate trees — data, no choice**

(a) **The repo-docs PAGE tree.** Table `repo_docs_pages` (`migrations/versions/0068_repo_docs.py:22-41`): `page_key`, `kind`, `title`, `folder_path`, `summary`, `prior_summary`, `body_md`, `origin`, `content_hash`, `version`, `commit_sha`, `status`, `error`, `created_at`, `updated_at`; one row per `(repo_connection_id, page_key)`. Key shapes seen in the snapshot: `overview`, `entry-points`, `contracts`, `decisions`, `decisions/request-<id8>`, `folders/<path>`, `workflows/<slug>`. `folder_path` is set only on folder pages. It holds **text we wrote**, with per-line links to source files.

(b) **The real repo file tree.** What holds what (snapshot, all tables whose name contains `file`, `source`, `map`, `mirror` → only `doc_mirror_files`, `product_profiles`, `product_profile_answers`):

| Store | Holds paths | Holds file text | Seen in snapshot |
|---|---|---|---|
| `doc_mirror_files` (`0028_doc_mirror_files.py`) | yes | **yes**, verbatim | 7 files for personalAgent, 8 for agentWhatsAppInterface; documentation files only (`CLAUDE.md`, `docs/*.md`, `README.md`, a build brief) |
| `repo_docs_links` | yes (`target_path`, per page and line) | no | 1,654 rows (1,256 + 398). `target_kind=file`: 955 verified + 1 unverified; also class 157, name 536, route 5. Distinct file paths: personalAgent 59, agentWhatsAppInterface 23 |
| `onboarding_state.steps.map_built` | counts + folder names only | no | `files` 52 / 19 (a count); `folders` is a list of folder paths: 11 for personalAgent, 4 for the other |
| `codebase-map.json` | — | — | per-run local file; not stored server-side. INFERRED (no table found); not confirmed in the code |

`discover_doc_mirror_files` scope: the doc roots plus every top-level file with a documentation extension; skips files over a byte limit or not UTF-8 (`agent_core/agents/onboarding.py:80-98`). So the server keeps **no source-code text** in any table I found. The existing 2 mirror routes serve the doc files with text.

**8. Page keys for the two repos (snapshot)** — indented as a document-management tree would show them. `[ai|code|close]` = `origin`. All pages `status=current`.

personalAgent (`e5f6cc06-24e2-4c6e-8d6b-10de05d89f8d`) — 31 pages: contracts 1 · decisions 2 · entry_points 1 · folder 19 · overview 1 · workflow 7. Largest key depth 8 segments.
```
overview [code]
entry-points [ai]
contracts [ai]
decisions [close]
  decisions/request-8940eade [close]
workflows/                                  (no folder page; 7 siblings)
  android-ask-gemini · android-build-config · android-event-poll
  android-google-oauth · android-sync-upload · backend-api-tests · backend-contract-check
folders/
  android
    app
      (src            ← no page; map_built lists android/app/src)
      src/main
        (java/com   ← no page)
        java/com/personalagent
          auth · collect · store · sync · ui
        res/xml
      src/test/java/com/personalagent/collect
    gradle
      wrapper [code]
  backend
    app · scripts · tests
  deploy
  docs
```
agentWhatsAppInterface (`8e67a085-c10a-4612-b476-f54c471001e5`) — 10 pages: contracts 1 · entry_points 1 · folder 4 · overview 1 · workflow 3. Max folder depth 1.
```
overview [code]
entry-points [ai]
contracts [ai]
workflows/
  send-test-message-flow · task-worker-flow · whatsapp-webhook-flow
folders/
  app · deploy · docs · tests
```
Keys with no natural place in a folder tree: `overview`, `entry-points`, `contracts`, `decisions`, `decisions/request-*`, all `workflows/*` (they have no `folder_path`; they are cross-cutting). 12 of 31 for personalAgent (overview, entry-points, contracts, decisions, decisions/request-*, 7 workflows); 6 of 10 for the other (3 + 3 workflows). (`select page_key,kind,… order by page_key`, per repo.)

**9. How folder pages nest — VERIFIED (snapshot)**
- Folder pages do not stop at depth 2. The writer makes "a page for every folder under a ticked path that holds a file, at any depth" (`agent_core/repo_docs.py:428`, spec 91 VD4.1); the constant `FOLDER_PAGE_MAX_DEPTH = 2` (`:27`) is the default for unticked folders.
- Gaps: yes. In personalAgent, a folder page exists whose parent folder has no page: `android/app/src/main` (no `android/app/src`), `android/app/src/main/java/com/personalagent` (no `…/java`, `…/java/com`), `android/app/src/main/res/xml` (no `…/res`), `android/app/src/test/java/com/personalagent/collect` (no `…/src/test` chain). 4 pages have a missing direct parent (query: keys whose `rsplit('/',1)[0]` is not a key). agentWhatsAppInterface: none.
- A tree built from keys alone must invent the missing in-between folders, or show the long path as one row. Not decided here.

**10. What a "file" means — both readings, with evidence**
- Reading 1, a repo-docs **page**: a Markdown body, 442–9,592 chars (C12), reached by `page_key`. This is what the existing reader shows.
- Reading 2, a **source file**: only its path and line anchors are known. A page line links to `target_path` (e.g. `folders/android/app` line 3 → `android/app/build.gradle.kts`, verified; `repo_docs_links` row sample). Server-side text of source files: none, except documentation files in `doc_mirror_files`. ADR 0149 says the server reads a per-run clone and the developer's Claude Code writes code (CLAUDE.md §8 "What is settled"); I did not find a table that keeps a clone's text. The current "file link" is an external GitHub link at the page's commit: `RepoDocs.tsx:29-33`, opened in a new tab (`:48`). Non-GitHub providers show the path as plain text (`:54-57`).
- Reading 3, the mirrored **documentation file**: has text and a route today, and is not shown in the SPA (see A4).

## C. Data and states the viewer must cope with

**11. Repo states and how RepoDocs renders each — VERIFIED**
- Not read: `index.read=false`, `pages=[]` → "Repo docs appear after this repository is read" (`RepoDocs.tsx:212-215`; `read` = `last_reindexed_at` set, `_app.py:2362`).
- Read in progress: `status` `queued|running` → "This repository is being read — repo docs appear when it finishes." (`:200`, `:213-214`). The text shows only when there are no pages and no profile (`:201`).
- Failed: `step.status === "error"` → warning line "Repo docs couldn't be written: <error>" above everything (`:199`, `:204-209`). With no pages: "The previous docs, if any, are kept — re-read to try again." (`:216-217`).
- Read before repo docs existed: `read=true`, no pages → "re-read it to write them" (`:218`).
- Partly read: UNKNOWN as a state. `onboarding_state.steps` has per-step statuses (snapshot: `repo_reachable, map_built, repo_profile, docs_bridge, mirror_docs, repo_docs` all `done` for both repos). No "partial" value was seen.
- Stale pages: page `status` `stale` → row badge "Out of date" (`:241`, `:272`) and a page badge (`:171`). Set by the link check: a link whose blob differs becomes `stale`; "Nothing is rewritten and no model runs" (`agent_core/repo_docs.py:135-136`, `:151`, `:159-163`). Snapshot: 0 stale pages (all `current`).
- `origin=close`: personalAgent `decisions` and `decisions/request-8940eade`. The reader gives them no mark; they sit in the Decisions group (`:23`). The TS type has no `origin` field.
- Profile: always the first entry when present; the page is the editor (`:158-165`, `:223-227`).

**12. Size and rendering — VERIFIED**
- Body size (chars): personalAgent median 4,386, max 9,592 (`workflows/backend-api-tests`); agentWhatsAppInterface median 4,691, max 6,119 (`workflows/send-test-message-flow`). Smallest page: personalAgent `decisions` 113 chars.
- The page route has no limit or truncation (`_app.py:2376-2392`). A storable guard runs at write time (`assert_storable`, `agent_core/repo_docs.py:~417`; `tests/test_repo_docs_storable.py`).
- Renderer: `PageBody` splits the body by line. A run of `|` lines of 2+ rows becomes `TableBlock` with an added "Source" column (`RepoDocs.tsx:75-105`, `:115-126`). Every other line is passed alone to `Markdown` (`:138`). INFERRED: a multi-line fenced code block would be split per line; in the snapshot **0 of 41** pages contain a triple-backtick fence (`body_md like '%```%'`), so not exercised.
- A line that is only a file path is shown as its chip (`:129-131`). `[path#Name]` markers are stripped by `MARKER` (`:26`).
- 0 of 41 bodies contain the string `repo-docs:`; the cross-repo chip comes from stored links, not from body text. UNKNOWN how many link rows start with `repo-docs:` (not queried).

**13. Freshness — what data exists**
- Per page: `commit_sha`, `version`, `status` (in the list route and the SPA type); `updated_at` and `created_at` in the table and in the single-page response (`SELECT *`); not in the TS type `RepoDocsPage` (`types.ts:439-462`).
- Per repo: `last_reindexed_at`, `last_push_seen_at` are columns of `repo_connections` and in `OnboardingChecklist` (`types.ts:482-483`). The `RepoConnection` TS type has neither (`types.ts:291-303`) — they come from `fetchOnboarding`, which `Repositories.tsx` already reads per card (`useOnboardingChecklist`).
- The repo's current head commit: not known to the SPA or to the repo-docs routes (checked the response fields in A4 and `RepoConnection`). `default_branch` is known (`types.ts:296`). UNKNOWN where a head would come from.
- Snapshot: personalAgent pages at `79971d7`, last read 2026-10-04T19:04; `last_push_seen_at` empty.

**14. Multi-repo**
- Product knows the repos from `fetchRepoConnections` (A3). Order: newest connection first. Label: `owner/name` from `remote_url`. A stored `remote_url` may hold a credential in its userinfo; `cleanRemoteUrl` strips it (`PartsTree.tsx:46`); the repo-docs route redacts it (`redact_git_output`, `_app.py:2349`, `:2364`); `repoLabel` itself does not strip userinfo (`repos.tsx:13-17`).
- A never-read repo has `read=false` and no pages (A4, C11). The Repositories card shows its state as a badge: "Not read yet" / "Waiting to start" / "Reading…" / "Read <time>" / "Read failed" (`Repositories.tsx:52-59`).
- Cross-repo rule: a link whose `target_path` starts `repo-docs:` is shown as the chip "another repository's docs" and gets no href (`RepoDocs.tsx:16`, `:36-39`, `:71`). The key format is `repo-docs:<connection_id>/<page_key>` (`agent_monitoring/runtime_context.py:362-363`). Today the chip does not navigate. Whether a new viewer must make it navigate: ADR 0232's cross-repo form is the only rule found; the reader spec VD13 does not say (D17).

**15. URL state**
- Product keeps `?tab=` and `?step=` (+ `?section=`) (A1). Inbound deep links I found: `?tab=repos` from Home (`Home.tsx:187`), Settings redirect (`Settings/index.tsx:77`), `steps.tsx:60`, `PartsTree.tsx:260`, `questions.tsx:564`, `repos.tsx:47`; `?tab=writeup` from `VisionSections.tsx:32`; `?tab=setup&step=signoff` from `Approvals.tsx:1638`; `?tab=setup&step=review#section-<key>` from `Dossier.tsx:891`. None carries a repo or a page.
- `openTab` clears every other parameter (`Product.tsx:163-165`), so `?repo=&page=` set on one tab would be dropped on a tab switch. No existing tab keeps a selection in the URL besides Setup's `step`.
- Whether the selection in the reader survives a reload today: no (component state, `RepoDocs.tsx:185`).
- Live refresh: pages "learn of changes by push" (request 12 / spec phase-b/99, `change_log` stream). Whether `repo_docs_pages` is among the 33 triggers: UNKNOWN (not checked).

## D. Constraints that bind this change

**16. Guardrails (`docs/constitution/product/guardrails.md`)**
- **A2** read the doc slab for a file before editing it; **A3** exactly one dated diary entry (stream ledger `docs/status/frontend-ux.md`, or a spec's implementation log); **A4** the `docs_sync` hook's list is the reconcile set; **A5** extend an existing module before creating a file. Apply to any SPA change.
- **K3** "Adding a new `agent-cli` subcommand or a new `/api/*` route family" — Ask First. A viewer that reads only the existing two repo-docs routes adds none. A viewer that needs the source tree or doc-mirror text through the SPA would use the existing docs-mirror routes (already built, no SPA client) or a new route; a new route family would hit K3.
- **K2** a new dependency in `pyproject.toml` — Ask First; the frontend `package.json` is not named in K2. The brief's ponytail rule (global CLAUDE.md) says reuse what is installed.
- **K7** adding tests — Ask First (the owner's rule, `CLAUDE.md` §9). The frontend has `vitest` and a Playwright visual harness; both exist.
- **K8** commit/push/PR — only when asked. **N18** no branches. **N17** no code in a discovery/synthesis session (this session is evidence only).
- Map edits: CLAUDE.md §3.1 — "if a change needed an ask, it needs a map edit"; a surface change (new tab or moved reader) changes `map/01` F23 and `map/05` (A6).
- No guardrail row names "a new tab" or "nav item" directly. The binding rule on location is in ADRs (D17).

**17. ADRs — what each decided, and whether a tab conflicts (one line each; I do not re-open any)**
- **ADR 0018** (`0018-phase-d-four-location-nav-supersedes-dashboard-spec.md`) — the four-location shell; **ADR 0163** amends the list of locations and makes Home the landing. A new tab is inside Product, not a new location → no conflict seen.
- **ADR 0129** — Product is a shell location; what the platform knows about the product lives there, not in Settings. Reader placement under Product → no conflict.
- **ADR 0165** — repo connection and onboarding live on Product; Settings keeps Team, Cloud, Notifications, Advanced. Repositories is where the reader sits now; moving it is a placement change inside Product → no conflict seen.
- **ADR 0164** — Product's layout is views, not only a step list: Overview · Setup · Full write-up · Connections, kept in the URL (`?tab=`); Repositories and Features were added later (Product.tsx:81-88). It says "Everything … holds" for ADR 0145 §2–§3 and adds "No step field, route or migration is added on the server" for that redesign only. It fixes no tab count.
- **ADR 0162** — the UI explains itself: content first, one primary action, no text doing the layout's job. Applies to the wording of any new tab and its empty states.
- **ADR 0142** — the parts tree is a real tree (breadth-first folders to depth 3, per-node confirmation, honest empty state); react-arborist. It is the only tree decision. It governs the parts tree, not the repo docs.
- **ADR 0232 §4 + spec phase-b/84 VD13** — "where people read it": *Product → Repositories: each repo card gets a **Repo docs** link opening a reader (page list — Overview, Profile, Entry points, Contracts, Folders, Workflows, Decisions — and the selected page).* Every member reads; only the Profile is editable; two read routes (spec-plan `:189-196`). **A tab that replaces this reader changes VD13's placement.** VD13 is a Verified Decision (editable in place with a dated note, CLAUDE.md §2.2), not an ADR; whether ADR 0232 §4 also states the placement: not confirmed (the `grep` for "Product" in ADR 0232 hit only line 9, the ADR 0135 link). UNKNOWN.
- **ADR 0235 / ADR 0244** — 0235: a shipped feature updates only what it changed in the repo docs; 0244: understanding reads every ticked folder in full. Both are about writing the docs. Neither names a viewer → no conflict seen.
- **ADR 0045** — reading is not configuration; every member reads (cited by VD13). A viewer for all members matches it.

**18. Is the tab set capped or described? Tests that name tabs**
- A cap: none found in code. `TABS` is a plain array (`Product.tsx:81-88`).
- The count is written in prose in: `docs/help/connect-your-repo-and-cloud.md:105` ("across six tabs"); ADR 0164 text (four views, now outdated by two added tabs); my memory index line "Product = 4 tabs" (now six; stale note, not a repo file).
- Frontend tests that name Product tabs: `grep -rl "ProductTab\|Repositories\b"` over `*.test.*` → **none**. Tests mentioning `?tab=`/`TABS`: `Nav.test.tsx`, `DecisionActions.test.tsx`, `Approvals.test.tsx`, `Dossier.test.tsx`, `Help.test.tsx` matched a broad pattern (`tab=|TABS|"repos"|Repositories|Full write-up`); I did not open them to confirm each. `Help.test.tsx` reads the generated help text, so the help edit in A6 could touch it. INFERRED, not confirmed.
- Visual harness `src/test/visual/ui.pw.ts:15-17` lists three product views by `tab=` key; `settingsFixtures.ts:131` references `view=product&tab=repos&stage=repos`. A new tab does not break these unless `repos` is renamed.
- Backend tests naming repo docs: `tests/test_repo_docs_storable.py`, `tests/test_close_update_leaves_other_closes_alone.py`. Not affected by an SPA-only change.
- No test file for `Product.tsx` or `RepoDocs.tsx` exists (`ls pages/product/*.test.*` → none).

**19. Units and specs that already cover a viewer**
- **U41** (`phase-b/84`, ✅ built): the reader, VD13 — this is the existing screen. `unit-catalog.md:123`, `:167`.
- **U48** (`phase-b/91`): changes how many folder pages exist (every ticked folder, any depth). Source of the deep keys in B8/B9. No viewer work.
- **U53** (`phase-b/96`): a planning run reads the repo-docs pages that fit the request; the Dossier shows the choice (`Dossier.tsx:429` `RepoDocsChoice`). Not a viewer of the page set.
- **U49** (`phase-b/92`) and **U44** (`phase-b/87`): the evidence page and "What this run read" panel; they show what a run read, not a tree. I did not find a unit or spec for a repo-docs file tree or a repo dropdown. `grep -n "repo docs\|Repo docs\|repo-docs" docs/roadmap/unit-catalog.md` → rows U41–U44, U48, U49, U53 only (lines 123–179, 280–291, 1621).

**20. Frontend verification recipe used by recent sessions (quote)**
- From `docs/status/frontend-ux.md:4286-4288`: "local stack: a copy of `~/.cache/vyomgrid-spec96/c3/c2.db` in the session scratchpad, one request set `open`, real `uvicorn` + built SPA, cookie from `auth.create_session_token`, Playwright chromium; local, not the owner's watch".
- `:4347`: "Browser (Playwright, the built CSS, the exact class strings)".
- `:4366`: "Browser (Playwright, scratch SQLite, real `uvicorn`, built SPA)".
- Build/test lines: `npm run build` (script: `tsc -b && vite build`, `package.json`) exit 0 — `:4097`, `:4139`; `npx tsc --noEmit` exit 0 — `:4384`; `npx vitest run src/api.test.ts src/pages/Dossier.test.tsx` — `:4299` ("10 passed, 4 failed; the same 4 …" — 4 pre-existing failures in `Dossier.test.tsx`); `npm test -- --run` — `:3407`.
- Docs checks at close: `render_help_docs.py --check` 0 and `spec_status_rollup.py --check` 0 — `:4368`.
- A scratch DB with repo docs for this viewer: the production snapshot I made has both repos' pages and doc-mirror rows (deleted at the end of this session; run `uv run python scripts/proddb.py --keep-db <path>` again).

## KNOWN

- The reader exists and is mounted once, under each repo card — `pages/product/Repositories.tsx:132-140`
- Product has six tabs; `?tab=` selects; unknown value falls back to Overview — `pages/Product.tsx:81-88`, `:97-99`
- The left side of the reader is flat groups by kind, not a tree; selection is not in the URL — `pages/product/RepoDocs.tsx:17-24`, `:185`, `:221-250`
- The reader has no repo dropdown; one instance per repo card — `pages/product/RepoDocs.tsx:182`
- The two repo-docs routes need org membership only; 404 across orgs — `agent_monitoring/api/_app.py:2340-2392`
- Page text is stored (`body_md`), per-page links are stored (`repo_docs_links`), source file text is not (except doc files in `doc_mirror_files`) — snapshot table scan; `0068_repo_docs.py:22-58`; `0028_doc_mirror_files.py`
- Docs-mirror routes (list and one file with text) exist and have no SPA client — `_app.py:3388-3437`, `api.ts` (no hit)
- react-arborist, react-markdown and remark-gfm are installed; no syntax-highlight library — `agent_monitoring/frontend/package.json`
- personalAgent: 31 pages, 19 folder pages, key depth up to 8, 4 folder pages lack a folder-page parent; agentWhatsAppInterface: 10 pages, 4 folder pages, depth 1 — snapshot queries (B8, B9)
- Deep folder pages come from ticked folders — `agent_core/repo_docs.py:428`
- 0 of 41 page bodies have a code fence; median body 4,386 / 4,691 chars, max 9,592 — snapshot (C12)
- No head-commit field is available to the SPA — `types.ts:291-303`, `_app.py:2359-2373`
- The cross-repo chip is a label with no link today — `RepoDocs.tsx:36-39`, `:71`
- Help copy says "six tabs" — `docs/help/connect-your-repo-and-cloud.md:105`
- No unit or spec covers a repo-docs file tree or a repo dropdown — `docs/roadmap/unit-catalog.md` (grep)

## UNKNOWN

- The current head of either repo's main (the brief says `a9c5880`). Needs a GitHub read; not done here. — searched: SPA types, repo-docs routes, snapshot `repo_connections` columns.
- Whether `origin` and `updated_at` are returned by the list route. Needs `_REPO_DOCS_PAGE_LIST_COLUMNS` in `db_sqlite.py` (not opened).
- Whether `repo_docs_pages` is covered by the `change_log` triggers, i.e. whether an open viewer would refresh on its own. — searched: not searched.
- Whether ADR 0232 §4 itself states the reader's placement (VD13 does). — searched: ADR 0232 for "Product" (one hit, unrelated).
- Which frontend tests, if any, break when the help text changes (`Help.test.tsx`). — searched: file names only.
- The number of `repo-docs:` cross-repo link rows. — not queried.
- Partial-read state: whether the product shows a repo that was read for some steps only. — searched: `onboarding_state` of two repos (all `done`); no partial sample exists.

## CONFLICTING

- Owner brief: "35 repo-docs pages (178K chars) fed the Design step" · vs · snapshot: personalAgent 31 pages / 137,183 chars; together with agentWhatsAppInterface 41 pages / 177,872 chars — `repo_docs_pages` query. (The Design step may have been fed a subset of 41; not checked.)
- `FOLDER_PAGE_MAX_DEPTH = 2` — `agent_core/repo_docs.py:27` · vs · stored folder keys down to 8 segments — snapshot. Not a real conflict: ticked folders widen the depth (`:428`). Reported because a reader of the constant alone would expect depth 2.
- My memory note says "Product = 4 tabs" · vs · six tabs in code — `Product.tsx:81-88`. (Memory is stale; the code is the truth.)

## NEED MORE EVIDENCE

- [ ] (none yet — written by the decider)

## Draft for request.md (owner's words, for the decider to place)

> **Objective:** "display repo docs first … a tab in product page where we show the repo docs as file structure on left side with a drop down to select the repo … and on the right the file viewer which views the selected file" (statement #1).
> **Scenario (draft):** "I open Product, pick a repo from a drop-down, see its repo docs as a file tree on the left, like a document management system, and the file I click shows on the right." **Shown on:** local app first, then app.vyomgrid.com after deploy (decider proposes). **Walk:** an admin and a member; a repo that was never read; a repo with out-of-date pages (decider proposes).

## Update 2026-10-18 — after the owner discussion (statements #2, #3)

Why: the owner assumed repo docs had its own folder structure, like Confluence pages (#2). The owner then picked "option 2" (#3). Facts below answer #2; the rest is bookkeeping.

- Repo docs has **no stored hierarchy**. `repo_docs_pages` has no parent, order or path-tree column; its columns are `page_key, kind, title, folder_path, summary, prior_summary, body_md, origin, content_hash, version, commit_sha, status, error, created_at, updated_at` — `agent_monitoring/migrations/versions/0068_repo_docs.py:22-41`. VERIFIED.
- The only structure is the text of `page_key` (`folders/a/b`, `workflows/<slug>`) and `folder_path` on folder pages (`folder_path` is NULL on overview, entry-points, contracts, decisions, workflows — snapshot, B8). VERIFIED.
- The reader groups by `kind`, not by path — `pages/product/RepoDocs.tsx:17-24`, `:228-249`. VERIFIED.
- Any tree is therefore **derived in the SPA** from `page_key`/`folder_path`; the pages that have no folder (12 of 31 in personalAgent, 6 of 10 in the other) and the folders whose parent page is missing (4 in personalAgent) need a rule from the decider (B8, B9).
- Owner's pick (#3), in the evidence terms: open question 1 = **C** (pages placed under their folders, with each page's linked source files as links). The data it needs exists: page `folder_path`, and `repo_docs_links` rows with `target_kind=file` (956 rows; distinct file paths 59 and 23) — B7. A link carries `line_no`, `target_path`, `target_name`, `status`; GitHub URL is built at the page's commit (`RepoDocs.tsx:29-33`). Source-file text is not needed by this pick. Links of kind class/name/route (698 rows) have no file of their own in the page-to-file data except through `target_path`; how to show them under a folder is not decided.
- Facts the pick leaves open and the decider must settle with the owner: where loose pages sit (top of tree); how a missing in-between folder is shown; whether a source file linked from several pages appears under each folder page or once; what a linked file outside the page's folder does (a page's links may point to any path, e.g. `folders/android/app` → `android/app/build.gradle.kts` is inside it, but this was not checked for all 1,654 rows — UNKNOWN); whether files link to GitHub only (yes for non-GitHub the path shows as text, `RepoDocs.tsx:54-57`).
- Still unanswered by the owner: open questions 2–7 (new tab vs card, repo never read, commit age, URL state, cross-repo chip; question 3 is closed in practice by the pick, since option 2 uses GitHub links only — the decider must confirm that read-back).

## Open questions for the owner (max 7)

Each one: the step you know → the choices → what changes for you → which choice the evidence favours. I do not choose.

1. **What are the "files" in the tree?** When you open the tree you see…
   - A) the repo-docs **pages** we wrote (Overview, Contracts, folder pages, workflows). You read text we wrote. Data exists today (31 + 10 pages). Some pages have no folder (12 of 31 for personalAgent) and 4 folder pages have no parent.
   - B) the repo's **real files** and folders. Only paths are stored (no source text, except 7–8 doc files per repo). To show the file you would need GitHub links or new storage.
   - C) pages placed **under their folders**, with the page's linked source files as links below. Needs both kinds of data; links exist (1,654 rows).
   - Evidence favours A for a viewer that needs no new storage; C needs only existing data but more layout work.
2. **New tab or replace the card button?** When you click "Repo docs" on a repo card today you get the small reader.
   - A) New "Repo docs" tab; the card button stays.
   - B) New tab; the card button goes (or links to the tab).
   - C) Keep only the card reader and improve it.
   - Evidence: the reader has one mount; the help text names six tabs; VD13 placed it on the card. A new tab changes VD13 and needs a help edit.
3. **Source files: read-only text or links to GitHub?** When a line names `app/main.py`…
   - A) A link to GitHub at the page's commit (what the chips do now; GitHub only).
   - B) A viewer that shows the file text in the right pane. Needs the server to keep source text; none is kept today.
   - Evidence favours A (no stored text; ADR 0149 says the server does not keep a clone).
4. **A repo that was never read.** When you pick it in the drop-down…
   - A) It is listed, greyed, with "Not read yet"; the right pane says to read it.
   - B) It is hidden from the drop-down.
   - C) It is listed, and the pane shows the same one-line states as today (reading / failed / read before repo docs existed).
   - Evidence: the four empty-state sentences already exist (`RepoDocs.tsx:210-219`); the drop-down data (`fetchRepoConnections`) includes unread repos.
5. **"Built at commit X".** When you look at a page, do you want to see how old it is?
   - A) Yes: "written from commit 79971d7" (shown today per page) plus the read time per repo.
   - B) Yes, and "main is now a9c5880". The repo head is not known to the app; this needs a new read.
   - C) No.
   - Evidence: A uses data that exists (`commit_sha`, `last_reindexed_at`); B needs new data.
6. **Does the view stay in the URL?** When you send a colleague a link to a page…
   - A) The link holds repo and page (`?tab=repo-docs&repo=…&page=…`).
   - B) Only the tab.
   - Evidence: today nothing in Product keeps a repo or a page in the URL; tab switching clears other parameters (`Product.tsx:163-165`).
7. **The "another repository's docs" chip.** When a line points to another repo's docs…
   - A) It stays a label.
   - B) It opens that repo and page in the viewer.
   - Evidence: the cross-repo key form exists (`runtime_context.py:362-363`); the chip has no link now.

## Unverified

- No code was run. No SPA screen was opened in a browser; all SPA facts come from reading source.
- The brief's "main moved to a9c5880" and "no push signal" for GitHub: only the empty `last_push_seen_at` was checked.
- Frontend test impact (A: C18) is by file name only; no test was run.
- The snapshot file was deleted at the end of the session.
