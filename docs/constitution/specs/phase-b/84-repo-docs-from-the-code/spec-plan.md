# Spec Plan: repo docs from the code — a hosted per-repo document set, written by AI, every line checked by code

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **U41** — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Governing ADRs:** [0231](../../../../decisions/0231-repo-docs-are-a-hosted-per-repo-document-set-about-the-code-separate-from-the-product-brain.md) (the object, its boundary with the brain, its sources; **§6 answered by its 2026-09-30 amendment — the page structure**) ·
[0232](../../../../decisions/0232-repo-docs-are-a-named-exception-to-adr-0015-described-to-customers-as-a-read-only-mirror.md) (storage exception, what may be stored, delete with the connection, customer wording) ·
[0233](../../../../decisions/0233-repo-docs-are-written-by-ai-and-verified-by-code-through-a-link-index-and-part-descriptions-come-from-them.md) (AI writes, code checks through a link index; part descriptions; when it is written and goes stale).
Leaves room for [0234](../../../../decisions/0234-a-brain-claim-about-the-code-is-checked-against-the-repo-docs-before-sign-off-and-signed-sections-are-re-checked-once.md) (U42) and [0235](../../../../decisions/0235-a-shipped-feature-updates-only-what-it-changed-in-the-repo-docs-and-the-product-brain.md) (U43).
**Status:** `built` · 2026-09-30 · unit U41 · sessions A, B and C built, uncommitted, not deployed · no new tests beyond `tests/test_repo_docs_storable.py`; `uv run pytest` not run at the owner's instruction (test count unknown, CLAUDE.md §8 baseline 691) · Postgres run of `0068` and prod repo sizes not verified (VD21)
**Request:** [05-product-brain-and-repo-docs-from-code](../../../requests/05-product-brain-and-repo-docs-from-code/request.md)

Moves the scenario's first sentence: *"I connect a repo and open its repo docs and see what each part
of the code does, each line linked to the file it came from."*

---

## Start here

| Session | Task files | Migration | What it leaves working |
|---|---|---|---|
| A | `tasks/01` → `tasks/02` | **`0068_repo_docs`** (in `tasks/01`) | the two tables on both backends, the delete cascade, the storable-text guard and its one test; the code-only pages (Overview, Entry-point rows, folder skeletons, Decisions index) and the link check on **every** read |
| B | `tasks/03` → `tasks/04` | none | the AI pass on a first read and a new repo (folder pages, entry-point lines, contracts, workflows), loud failure, and part descriptions taken from folder pages |
| C | `tasks/05` → `tasks/06` | none | "Re-run understanding" re-reads out-of-date repos first; the read routes, the reader on each repo card, the help wording, the `map/` rows |

Order is strict: A → B → C (B writes into A's tables; C re-runs B's pass and shows A+B's rows).
Each task file's Evaluation Criteria are verified in full before the next task in the group starts.

**Test baseline:** CLAUDE.md §8 records `691 passed`. The owner runs the full suite once at the end
of a session, not as a baseline before it (owner preference, recorded in memory); a session records
the count it finds and says so if it differs. **One new test is owner-approved** (statement #27,
K7): `tests/test_repo_docs_storable.py` in `tasks/01`. No other test is added.

**Deploy:** pushing to `main` deploys app.vyomgrid.com; never without the owner asking (K8). The
request's demo (Shown on app.vyomgrid.com, personalAgent, Walk: admin) is after session C.

---

## Problem

Nothing we keep describes what a repository's code is. Part descriptions in §05 are a template
("Realizes the {role} part at `{path}` …", `agent_core/agents/product_import.py:132`), which let level-1
keyword matching pull agentWhatsAppInterface into request `422e003c`. The brain was drafted from the
customer's docs only and signed a false EventSink claim. ADRs 0231–0233 decide a hosted per-repo
document set written from the code and checked by code; this spec builds it.

## Decisions Required Before Implementation

All closed 2026-09-30. Each row names where it landed.

| # | Decision | Closed by |
|---|---|---|
| ~~1~~ | ~~File and folder layout of one repo's set; what each page holds~~ | ~~ADR 0231 amendment (2026-09-30) → VD1~~ |
| ~~2~~ | ~~"List of files and subfolders": generated tree, per-part pages, or both~~ | ~~ADR 0231 amendment: tree on the Overview (code), one page per folder → VD1~~ |
| ~~3~~ | ~~Where "what each part does" lives and how it maps to a roster part~~ | ~~ADR 0231 amendment + ADR 0233 §3 → VD1, VD14~~ |
| ~~4~~ | ~~Where repo ADRs live~~ | ~~ADR 0231 §4 + amendment → VD16~~ |
| ~~5~~ | ~~How the profile sits in the set; its stored copy and version~~ | ~~ADR 0231 §3, ADR 0096 → VD17~~ |
| ~~6~~ | ~~No-duplication rule with the brain~~ | ~~ADR 0231 §2 + amendment's "One home" table → VD18~~ |
| ~~7~~ | ~~Monorepo / multiple repos / scan_root~~ | ~~ADR 0067, ADR 0096 §1, ADR 0141 §1 → VD19~~ |
| ~~8~~ | ~~What the link index is~~ | ~~ADR 0233 §1 → VD2, VD3~~ |
| ~~9~~ | ~~Which link targets the map resolves; what to do about the gap~~ | ~~owner #23–#24 carry-over (Q2 = A) + #27 (Q2b = A) → VD2~~ |
| ~~10~~ | ~~What code checks on every read; "unverified" and "stale"~~ | ~~ADR 0233 §1/§4, ADR 0039 → VD6~~ |
| ~~11~~ | ~~Filled by code vs narrated~~ | ~~ADR 0233 §1 + amendment's "Filled by" column → VD1, VD7~~ |
| ~~12~~ | ~~The stale cascade~~ | ~~ADR 0233 §4 → VD6~~ |
| ~~13~~ | ~~Where the AI pass runs~~ | ~~evidence (`_finish` holds the clone and map after the sandbox) → VD8~~ |
| ~~14~~ | ~~Caps and workload class~~ | ~~owner #27 (Q3 = A) → VD9~~ |
| ~~15~~ | ~~Truncation or failure~~ | ~~owner #27 (Q7 = A), ADR 0122 → VD11~~ |
| ~~16~~ | ~~"Re-run understanding" re-reads stale repos first; a repo that can't be re-read~~ | ~~owner #27 (Q4 = A), ADR 0233 §4 → VD12~~ |
| ~~17~~ | ~~The four moments; the hook for U43~~ | ~~ADR 0233 §4, ADR 0235 → VD10~~ |
| ~~18~~ | ~~Table shape, one migration, both backends~~ | ~~ADR 0232 §1 → VD3~~ |
| ~~19~~ | ~~What may be stored and how it is enforced~~ | ~~ADR 0232 §2 + owner #27 (the one named test) → VD4~~ |
| ~~20~~ | ~~Delete with the connection~~ | ~~ADR 0232 §3, ADR 0075 §4 → VD5~~ |
| ~~21~~ | ~~Version and hash~~ | ~~ADR 0047's pattern → VD3, VD6~~ |
| ~~22~~ | ~~Customer-facing wording~~ | ~~ADR 0232 §4 → VD15~~ |
| ~~23~~ | ~~Part descriptions replace the template; no page yet; a person's edit~~ | ~~owner #27 (Q5 = A), ADR 0159 §4 → VD14~~ |
| ~~24~~ | ~~Level 1 unchanged~~ | ~~ADR 0233 §3 → VD14~~ |
| ~~25~~ | ~~Who sees it, where; editable or not; empty/loading/error~~ | ~~owner #27 (Q6 = A) → VD13~~ |

## Verified Decisions

- **VD1 — the pages** (ADR 0231 amendment, owner #24–#26). One set per `repo_connection`. Page keys:
  `overview`, `entry-points`, `contracts` (split to `contracts/<slug>` past ~300 lines), `folders/<path>`
  (one per folder in the connection's folder report at depth ≤ 2 — the parts tree's top two levels,
  ticked or not), `workflows/<slug>` (only when a flow crosses folders), `decisions` (only when a record
  exists or a flow decision is stored). `profile` is shown in the set but **not stored in these tables**
  (VD17). What each page holds, and the output caps (overview ~40 lines, folder ~120, workflow ~40
  steps, entry points one line per row, contracts ~300 lines before splitting), are exactly the
  amendment's table. **Rules on every page:** no counts in prose, no dates, no history narration, ADRs
  linked by number. **Filled by code:** the Overview (what each page answers, the commit last read,
  the out-of-date pages, the folder tree), entry-point rows for routes, each folder page's file list,
  "depends on / used by" (from map `edges`) and "tests" (files under a `test`/`tests`/`__tests__`/`spec`
  path segment or named `test_*`/`*_test.*`/`*Test.*`). **Written by AI:** everything else.
- **VD2 — what a line may link to** (Q2 = A, #24; Q2b = A, #27). Four target kinds:
  `file` (checked against the map's `files`), `route` (against `endpoints`), `class` (against
  `entities`), and `name` — a command, job, listener, env var, function or ordering-rule owner — which
  is checked by code as **the name appears in the linked file's text** in the clone being read. A
  `name` link always carries its file. Function-level map rows, table links and a change to
  `build_map` are **not** in U41. The second-copy flag on a workflow's ordering rule is the same text
  check across files. Every line carries at least one `file` link or is shown **unverified**.
  *Amended 2026-10-02 (owner, request 05 #73; [ADR 0244](../../../../decisions/0244-understanding-reads-every-ticked-folder-in-full-writes-routes-as-seams-and-folds-nested-parts.md) §2, spec [phase-b/91](../91-understanding-reads-every-ticked-folder/spec-plan.md) VD3):* a `file` link to a non-code file (markdown in a docs folder, a skipped file) is resolved and link-checked against the clone's blob list, not the map's `files`; a doc-path name claim is found by such a link.
- **VD3 — storage: one migration, two tables** (ADR 0232 §1). Migration **`0068_repo_docs`**
  (`down_revision = "0067_dossier_notes"`), both backends:
  - `repo_docs_pages` — `id`, `tenant_id`, `repo_connection_id`, `page_key`, `kind`
    (`overview｜entry_points｜contracts｜folder｜workflow｜decisions`), `title`, `folder_path` (folder pages
    only), `summary` (the folder page's "what it does" line), `prior_summary` (the summary before the last
    rewrite — VD14), `body_md`, `origin` (`code｜ai｜flow`), `content_hash` (sha256 of `body_md`),
    `version` (starts at 1, +1 only when the hash changes), `commit_sha` (HEAD of the read that wrote
    it), `status` (`current｜stale｜failed`), `error` (nullable), `created_at`, `updated_at`.
    Unique `(repo_connection_id, page_key)`; index `(tenant_id, repo_connection_id)`.
  - `repo_docs_links` — `id`, `tenant_id`, `repo_connection_id`, `page_key`, `line_no`, `target_kind`
    (`file｜route｜class｜name`), `target_path`, `target_name` (nullable), `blob_sha` (git blob of
    `target_path` when written), `status` (`verified｜unverified｜stale`), `checked_at`. Index
    `(repo_connection_id, target_path)`.
  Every store function is added to `db.py`, `db_sqlite.py` **and** `db_postgres.py` together (A7), and
  every query filters by `tenant_id`.
- **VD4 note, 2026-10-02 (owner, request 05 #104):** a secret-shaped assignment is **masked, not refused** — `repo_docs.redact_secrets` replaces the value with `**•••**` before `assert_storable` runs; no error, the write continues. A prose false positive (`Auth token: JWT`) showing a masked word is accepted. Fenced code and verbatim-copied lines are still refused (VD11 unchanged for those). Cause: a refused line failed a whole Start fresh re-read of personalAgent (jobs `d93ed30b…`).
- **VD4 — what may be stored, enforced in code** (ADR 0232 §2; test approved #27). One function,
  `agent_core/repo_docs.py::assert_storable(text, read_files)`, runs on every page body before any
  write and raises `UnstorableText` on: a fenced code block; any line of ≥ 60 characters that appears
  verbatim in a file the pass read; an assignment whose key matches
  `(?i)(secret|token|passw|api[_-]?key|private[_-]?key|dsn|conn(ection)?[_-]?string)` followed by
  `=`/`:` and a value. The pass never opens a file matching `.env*`, `*.pem`, `*.key`, `*.p12`,
  `*.jks`, `*.keystore`, `*.properties`, `*secret*`, or any file over 1 MiB. Env var **names** are
  identifiers and may be stored; values never. The one test,
  `tests/test_repo_docs_storable.py`, asserts each of the three refusals and one clean pass.
- **VD5 — deleted with the connection** (ADR 0232 §3, ADR 0075 §4). `delete_repo_connection` deletes
  both tables' rows for the connection in the same transaction, beside `doc_mirror_files`:
  `agent_monitoring/db_sqlite.py:1668` and `agent_monitoring/db_postgres.py:1631`.
- **VD6 — the link check, on every read, code only** (ADR 0233 §1/§4, ADR 0039). Every onboard read
  — `first_read`, `new_repo`, `reread`, `webhook` — runs `check_repo_docs_links` in `_finish` while
  the clone exists: one `git ls-tree -r HEAD` gives each path's blob; a link whose `target_path` is
  gone or whose blob differs is `stale`; one whose blob matches again is `verified` again. A page is
  `stale` while any of its links is. Nothing is rewritten and no model runs. Stale is shown, never
  enforced — no step waits on it.
- **VD7 — what code writes without a model.** The Overview, route rows on Entry points, each folder
  page's skeleton (file list, depends on / used by, tests) and the Decisions index (VD16) are rebuilt by
  code on `first_read`, `new_repo` and a click re-read; an unchanged body is a no-op (same hash, same
  version).
- **VD8 — where the pass runs.** A new `_finish` callback `write_repo_docs(clone_dir, map_data, notify)`,
  after `check_repo_profile` (`agent_core/agents/onboarding.py:465`), wired in `cmd_onboard_repo`
  only when `org_id` and `connection_id` are set (the hosted path). It runs after the sandbox, where
  the clone, the map and the LLM config already exist. No new job, no new clone.
- **VD9 — model and limits** (Q3 = A, #27). New agent key **`repo_docs`** in class B: model
  `accounts/fireworks/models/glm-5p3-flash`, `reasoning_effort` `low`, `max_tokens` 8000 — the same row
  as `audit`/`audit_promises`, written into `config/local.json` and `config/config.example.json`
  together (K6, owner-approved). Calls per repo: one per folder page (≤ 40), one for entry-point lines,
  one for contracts, one to list workflows, one per workflow page (≤ 10), one for decision "Changes:"
  lines when records exist. Reading limits: ≤ 12 files per page, first 8,000 characters of each, ≤
  150,000 characters per repo in total. Folder pages past 40 are ordered top level first, then by code
  file count descending; the rest keep their code skeleton and say "what it does: not described (limit
  reached)"; the Overview lists them. The pass reads its **own** suffix list — `CODE_SUFFIXES` plus
  `.kt .kts .swift .rb .php .scala .c .h .cpp .m .sql .sh` and build files by name (`pyproject.toml`,
  `package.json`, `build.gradle*`, `settings.gradle*`, `Dockerfile`, `Makefile`, `go.mod`,
  `Cargo.toml`) — **`CODE_SUFFIXES` itself is not changed** (personalAgent is 24 `.kt` of 65 files).
  *Amended 2026-10-02 (owner, request 05 #75–#77, #86–#88; [ADR 0244](../../../../decisions/0244-understanding-reads-every-ticked-folder-in-full-writes-routes-as-seams-and-folds-nested-parts.md) §1, §7, spec [phase-b/91](../91-understanding-reads-every-ticked-folder/spec-plan.md) VD4, VD12):* these limits now apply only to folders **outside** the owner's ticked parts. Inside a ticked part every subfolder holding a file gets a page at any depth, every file not marked skip by the new one-call-per-repo skip check is read whole (calls split at 60,000 characters, never cut), and every skip is shown with its reason. Markdown/text files in a folder with no code file are read (#73). The `repo_docs` key — which the skip check shares — and `brain_claims` move to `reasoning_effort high`, `max_tokens 32000`.
- **VD10 — the four moments; the hook for U43** (ADR 0233 §4, ADR 0235). AI writes on `first_read` and
  `new_repo` (all pages) and on the click (stale pages only, VD12). `reread` and `webhook` run VD6 only.
  A push never runs the AI. The pass is one function,
  `write_repo_docs_pages(conn, org_id, connection, clone_dir, map_data, *, only_pages=None)`, which U43's
  close pass calls with the pages a feature changed. U41 builds no close pass.
- **VD11 — failure is loud, never partial** (Q7 = A, #27; ADR 0122). All pages and links of one pass
  are written in one transaction or none. On any failure (no credentials, a truncated call —
  `LLMEmptyContentError`, a `UnstorableText`, a store error) the step `repo_docs` is recorded as
  `error` with the reason in `onboarding_state`, the previous pages stay as they were, the repo read
  itself still counts as read, and `cmd_onboard_repo` exits 1 after printing its result — the same
  shape as today's `product_sections_error` (`agent_core/cli/onboard.py:486-496`). A link that does not
  resolve at write time is stored `unverified`, never dropped silently; a page whose model output has
  no `file` link at all is not stored and the step errors.
- **VD12 — the click re-reads out-of-date repos first** (Q4 = A, #27; amends ADR 0141 §3 as ADR 0233
  §4 records). `cmd_understand_product` first finds every connection with a `stale` page, and for each
  runs the existing read (`cmd_onboard_repo` with `trigger="reread"`, `reindex=True` and a new
  `rewrite_stale_repo_docs=True`) — same clone, same sandbox, same map — which runs VD6 then rewrites
  only the stale pages. A repo that cannot be read keeps its pages `stale`, its `repo_docs` step shows
  "couldn't re-read: <reason>", and the remaining repos and the cross-repo pass still run; the job then
  exits 1 naming each repo that failed. No second job, no job chaining.
  *Amended 2026-10-01 (owner, request 05 statement #62; review G1):* the click also re-reads every
  connection that has **no** repo-docs pages and has been read once (`last_reindexed_at` set) — a repo
  connected before U41 — and writes **all** its pages, as on a first read (one full sandboxed read plus
  the repo-docs AI calls). Same `cmd_onboard_repo` re-read, with `write_all_repo_docs=True` making
  `write_pages` true; `cmd_understand_product`'s helper is renamed `_reread_repos_needing_docs`. The
  diff-first rule is unchanged: a repo with pages is re-read only when one is stale and only the stale
  pages are rewritten; brain sections still skip on a matching input digest and otherwise apply a
  change list (ADR 0047/0135, 0169/0170). A zero-page repo has nothing to diff against. Push and the
  Settings Re-read stay link-check only (VD10). Failure stays VD11-loud.
  *Note 2026-10-01 (owner, request 05 statement #66; review M3):* a stale split contracts page
  (`contracts/<slug>`) is rewritten through the one contracts call, and every contracts page that call produces
  is written with it; the `workflow-list` call runs only when a `workflows/<slug>` page (or a full write) is
  wanted, so a bad list reply can no longer fail a rewrite that asked for no workflow page. VD11 unchanged. A
  partial write still never deletes a page, so a contracts section renamed by the model leaves its old page.
- **VD13 — where people read it** (Q6 = A, #27). Product → Repositories: each repo card gets a
  **Repo docs** link opening a reader (page list — Overview, Profile, Entry points, Contracts, Folders,
  Workflows, Decisions — and the selected page). Each line shows its source links; a GitHub connection's
  link opens `<remote_url>/blob/<commit_sha>/<path>`, other providers show the path as text. `stale` and
  `unverified` lines are tagged inline; a `failed` step shows its reason at the top. Every org member
  reads (reading is not configuration, ADR 0045); only the Profile is editable, through its existing
  editor and routes. Two read routes, member-scoped, `404` across orgs:
  `GET /api/orgs/{org_id}/repos/{repo_id}/repo-docs` (page list with `status`, `version`, `commit_sha`,
  step state) and `GET /api/orgs/{org_id}/repos/{repo_id}/repo-docs/pages/{page_key:path}` (body + its
  links). No write route. States: not read yet → "Repo docs appear after this repository is read";
  reading → the checklist's running state; failed → the reason; empty page kinds are not listed.
  *Note 2026-10-18 (owner, request 13 #4–#5; [ADR 0270](../../../../decisions/0270-repo-docs-are-read-in-their-own-product-tab-as-a-tree-of-pages-under-their-code-folders.md)):* the reader moves to its own
  Product → **Repo docs** tab (repo dropdown, a tree of pages under their code folders, the page on the right); the card's
  **Repo docs** button opens that tab with its repo picked. Built by spec phase-b/100; until then the card reader stands.
  Routes, "every member reads", the Profile rule and the states above are unchanged.
- **VD14 — part descriptions from folder pages** (ADR 0233 §3; Q5 = A, #27; extends ADR 0159 §4).
  `propose_part_block` takes the folder page's `summary` for the part's path, else the nearest parent
  folder page's `summary`, else the template. `sync_roster_from_parts` overwrites a stored `purpose`
  **only** when it equals the template sentence for that part, the page's `summary`, or its
  `prior_summary` — anything else is a person's edit and stays. No column is added to
  `product_blocks`. Level 1 (`agent_monitoring/level_1.py`) is not changed.
  *Note 2026-10-02 ([ADR 0244](../../../../decisions/0244-understanding-reads-every-ticked-folder-in-full-writes-routes-as-seams-and-folds-nested-parts.md) §4–§5, spec [phase-b/91](../91-understanding-reads-every-ticked-folder/spec-plan.md) VD5, VD9–VD10):* a part nested inside another labelled part of the same repo writes no block (it folds into the outer one); the comparison above still protects a person's edit on the normal button. Only the admin's confirmed **Start fresh** discards roster edits.
- **VD15 — customer wording** (ADR 0232 §4). `docs/help/onboarding.md` §1 and the FAQ "Does VyomGrid
  store copies of our source code?" gain: "We keep a read-only mirror of your repository's docs and our
  own documentation of its code — text we write, with file paths and the names of routes, classes and
  settings. We never store your source code, config values or secrets. Both are deleted when you
  remove the repository."
- **VD16 — decisions** (ADR 0231 §4 + amendment). Code finds the customer's records among
  `doc_mirror_files` paths with a segment `adr`, `adrs`, `decisions` or `decision-records`, or a file
  name `NNNN-*.md` / `NNN-*.md` under `docs/`. The Decisions page links to each mirrored file, never
  copies it, and the AI writes each entry's **Changes:** line as checked links. `origin='flow'` rows are
  the slot for our own flow's decisions — U41 writes none. The mirror's file walk is not widened (a
  top-level `adr/` folder stays D19's call, ADR 0154 §4). personalAgent and agentWhatsAppInterface have
  no records (local checkouts, 2026-09-30), so their Decisions page does not appear.
- **VD17 — the profile** (ADR 0231 §3, ADR 0096). Stays in `repo_connections.repo_profile` /
  `repo_profile_version`, its routes, drafting, checks and materialization unchanged. The page list
  includes it by reading that column; it is never copied into `repo_docs_pages`.
- **VD18 — never in the repo docs** (ADR 0231 §2 + amendment's "One home"). Goals, scope, glossary,
  personas, who approves, deployment, risks, quality, the §05 roster's names and owners, seams'
  consumers, and anything the profile holds. The pass's prompt names this list; a page links to the
  brain instead.
- **VD19 — scope of one set.** One set per `repo_connection`; the whole repo is read regardless of
  `scan_root` (ADR 0141 §1); a monorepo connected twice has two sets (ADR 0067).
- **VD20 — cross-repo contracts.** The contracts call receives the contract page keys already stored
  for the org's other connections; a consuming repo's line links to the providing repo's page by
  `repo_connection_id` + `page_key`, and that link is checked by existence of the page.

- **VD21 — what is not verified in U41, by the owner's call** (#28, 2026-09-30). The Postgres run of
  migration `0068` and the prod repo sizes are checked later with the owner's own harness; a session
  records them as not verified rather than blocking on them. Kotlin needs no special handling beyond
  VD9's suffix list: if the map has no Kotlin classes, those lines carry `file` links.

## Existing System Fit

Reused, not rebuilt: the post-sandbox `_finish` callback chain and its `notify` step states; the
per-connection read (`cmd_onboard_repo`) as the click's re-read; `LLMClient` via `load_config(agent=…)`;
`LLMEmptyContentError`; the `doc_mirror_files` rows for decision records; the folder report the parts
tree already uses; `delete_repo_connection`'s cascade; the repo card and checklist on Product →
Repositories. New: one module `agent_core/repo_docs.py` (no existing module owns per-repo code
documentation; `product_import.py` is the brain's), one prompt pack `agent_core/prompts/repo_docs/`,
one migration, two read routes, one reader component.

## Blast radius

**CHANGE** rows name who else reads the thing and how each is kept unaffected.

| Surface | Path:line | Verdict | Why, and how neighbours stay unaffected |
|---|---|---|---|
| Migration | `agent_monitoring/migrations/versions/0068_repo_docs.py` (new) | CHANGE | VD3. New tables only; no existing table altered. |
| Store router + both backends | `agent_monitoring/db.py`, `db_sqlite.py`, `db_postgres.py` | CHANGE | New functions only (A7). `delete_repo_connection` (`db_sqlite.py:1668`, `db_postgres.py:1631`) gains two `DELETE`s beside `doc_mirror_files`'; its callers (the DELETE route, ADR 0143 re-add) see the same return. |
| Repo-docs module | `agent_core/repo_docs.py` (new) | CHANGE | VD4, VD6, VD7, VD9, VD10. No existing caller. |
| Prompt pack | `agent_core/prompts/repo_docs/` (new) | CHANGE | New pack; no other agent's prompt touched (K9). |
| `_finish` | `agent_core/agents/onboarding.py:465` | CHANGE | New optional kwarg `write_repo_docs=None`. `run()`'s other callers (`import-product`, standalone CLI) pass nothing and behave as today. |
| `cmd_onboard_repo` | `agent_core/cli/onboard.py:222` (callbacks ~292-430, exit ~486) | CHANGE | Wires the callback only for hosted `org_id`+`connection_id`; the `webhook`/`reread` triggers still stop before understanding (ADR 0141 §2) and now run only VD6. New arg `rewrite_stale_repo_docs` defaults off; `reindex-push` and the Re-read route pass nothing new. |
| `cmd_understand_product` | `agent_core/cli/onboard.py:942` | CHANGE | VD12. The route `POST /api/products/{product_id}/understand` (`agent_monitoring/api/_app.py:3180`) and its job args are unchanged. |
| `propose_part_block` | `agent_core/agents/product_import.py:112` | CHANGE | VD14. Sole caller `sync_roster_from_parts`. |
| `sync_roster_from_parts` | `agent_core/agents/product_import.py:139` | CHANGE | VD14. Callers: `run_understanding` (3 sites). Readers of `purpose`: level 1 (`agent_monitoring/level_1.py:43,52`, code unchanged, better text), §05 derivation (`agent_core/baseline_deriver.py:170` — **§05's input moves once**, see Review Note 1), runtime bundle (`agent_monitoring/runtime_context.py:131` — `context_version` moves once, surfaced per ADR 0152 §2), block edit route (`_app.py:2880`, unchanged; its edits now survive). |
| Config | `config/local.json:138` block, `config/config.example.json:133` block | CHANGE | New `repo_docs` key only (VD9); no other key's model, effort or ceiling moves. |
| Read routes | `agent_monitoring/api/_app.py` (beside the repo-profile routes, `:2192-2268`) | CHANGE | Two GETs (VD13); K3 approved by #27. No existing route changes. |
| SPA | `agent_monitoring/frontend/src/pages/product/Repositories.tsx`, `onboarding.tsx` (checklist step row), `api.ts`, `types.ts`, new `RepoDocs.tsx` | CHANGE | A link and a reader; the checklist gains one step label (`repo_docs`). Other Product tabs untouched. |
| Help | `docs/help/onboarding.md` §1 + FAQ (`:256`) | CHANGE | VD15; re-render via `scripts/render_help_docs.py`. |
| `map/` | `map/01` feature row, `map/03` R22 flow (`:1446`), `map/04` two tables, `map/05` two routes | CHANGE | Required by §3.1 (a surface and contract changed). |
| Code-map projector | `agent_core/context/codebase_map_project.py:260` (`build_map`), `CODE_SUFFIXES:58` | LEAVE ALONE | VD2, VD9. Read by scoring, change impact, `ui_touching.py:18`, `onboarding_interview.py:79`, `cli/jobs.py:278`. |
| Brain drafting inputs | `agent_core/agents/product_import.py:680` (`_load_product_inputs`) and `baseline_deriver` inputs | LEAVE ALONE | U42's. Its docstring's "the map is deliberately not stored hosted-side" stays true (U41 stores links, not the map). |
| `run_understanding` | `agent_core/cli/onboard.py:738` | LEAVE ALONE | The click adds re-reads *before* it; its body is unchanged. |
| Level 1 | `agent_monitoring/level_1.py` | LEAVE ALONE | ADR 0233 §3. |
| Sign-off flow | approvals, `section_ratification`, staleness (`agent_monitoring/staleness.py`) | LEAVE ALONE | Repo docs are never signed (ADR 0231 §2). |
| Mirror | `agent_core/agents/onboarding.py:80-160` (`discover_doc_mirror_files`), `doc_mirror_files` | LEAVE ALONE | Read only (VD16); scope not widened. |
| Push path | `agent_core/cli/jobs.py:50-85` (`reindex-push`) | LEAVE ALONE | Runs VD6 through the existing read; nothing new enqueued. |
| Audit | `agent_core/audit.py`, Run audit report | LEAVE ALONE | U42 reuses it. |
| Repo profile | `repo_connections.repo_profile*`, `repo_profile_deriver.py`, `materialize` (`onboarding.py:395-406`), the 17 files naming `repo_profile` | LEAVE ALONE | VD17. |
| Runtime bundle | `GET /api/runtime/context` (`runtime_context.py`) | LEAVE ALONE | Section B decides delivery (ADR 0231 §5). |
| Docs bridge | `agent_core/context/docs_bridge.py` | LEAVE ALONE | This repo's local tool, not the hosted store. |

## Boundaries and deferrals (recorded, not decided here)

- **Section B:** how Claude Code receives the set beyond the profile, and which later steps (brief,
  questions, design) read it — statement #18, ADR 0231 §5.
- **U42:** claim flags on drafted brain sections read the link index (ADR 0234). **U43 with D19:** the
  close pass calls VD10's function (ADR 0235).
- **R1 `tasks/03`:** the webhook receiver; until it is deployed a push runs nothing and only Re-read
  and the click refresh the links (statements #20–#21).
- **Conflicts in evidence.md, not re-litigated:** ADR 0233 §4 wins over ADR 0141 §3 (note added to
  0141's Status line); ADR 0232 wins over ADR 0135 §4 (note on 0135); ADR 0231 §3 and ADR 0096 §2 both
  stand (note on 0096). ADR 0159 §4's human-edit rule is extended to `purpose` by VD14 (note on 0159).

## Review Notes — regressions that pass a naive reading of the criteria

1. **§05 redrafts once, and a signed §05 returns for re-signing.** Every part's `purpose` changes on the
   first understanding run after session B, which moves §05's input digest. That is the intended
   effect, surfaced through the existing stale-signature path — it is not a bug to suppress by skipping
   the roster write.
2. **A person's description edit was silently overwritten before this spec** (`_BLOCK_IDENTITY_FIELDS`
   excludes `purpose`). A criterion that only checks "purpose now comes from the folder page" passes
   while still overwriting a person's edit. VD14's three-value comparison is the check.
3. **Kotlin.** A pass that filters by `CODE_SUFFIXES` describes personalAgent's backend and skips its
   Android app — every criterion on "every line links to a file" still passes. VD9's own suffix list
   is the check; `tasks/03` names a `.kt` file in its criteria.
4. **"Every line is linked" is not "every line is true".** A `name` link is a text check: the name
   appears in the file. It is stronger than nothing and weaker than a map row; the reader says
   "linked" and never "verified in code" for `name` links.
5. **A partial write that looks complete.** A pass that stores folder pages then fails on contracts
   leaves a set that renders fine. VD11's single transaction is the check: after an injected failure,
   the page versions are unchanged.
6. **The click must not rewrite from an old copy.** A click that rewrites stale pages without first
   re-reading passes "pages are current" while describing old code. `tasks/05` checks `commit_sha`
   moves.
7. **Staleness must not block anything.** No step, route or gate may refuse because a page is stale
   (ADR 0039).
8. **Cost on the click.** A re-read is a full sandboxed index per out-of-date repo (tens of seconds to
   minutes each). Accepted; a repo whose pages are all `current` is not re-read.
9. **Class B quality is unmeasured for workflow and contract pages.** Class B runs at low reasoning
   effort and was defined for narrating computed findings. The session-B demo on personalAgent is the
   evidence; raising the key's effort is a config change with its own ask (K6), not a code change.
   *Note 2026-10-02:* the owner approved the effort raise for `repo_docs` and `brain_claims` (request 05 #88, [ADR 0244](../../../../decisions/0244-understanding-reads-every-ticked-folder-in-full-writes-routes-as-seams-and-folds-nested-parts.md) §7).

## Constitutional Alignment

One new module, one prompt pack, one migration, two read routes, one component — each justified above
(A5, N11). No new service, datastore, queue or framework (N9). Store functions on all three files
(A7). Deterministic checks separate from the model (A8, ADR 0006). The model is reached through the
`LLMClient` protocol with a config-only key (A6, N3, N4). No seam is changed (K1): `db.py` gains
functions, not a new contract. One test, owner-approved (K7).
