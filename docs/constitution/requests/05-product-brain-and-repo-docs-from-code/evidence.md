# Evidence — request 05

Facts only, never decisions. Established in the 2026-09-30 review of request `422e003c`
(read-only production snapshot, the code, personalAgent's git history), re-checked in the code during
the 2026-09-30 discovery session, and extended for unit U41's structure session (the code sweep below).

**Gathered:** 2026-09-30 · **By:** Claude Code · claude-sonnet-5-5 (U41 sweep appended to the earlier claude-opus-5-5 rows; U41-as-built + D19/U43 blast-radius sweep appended last)

## SCENARIO TODAY

| Scenario step | What happens today | `path:line` |
|---|---|---|
| Open a repo's repo docs | No such document; the only per-repo document is the repo profile (5 sections, drafted from mirrored docs; build/test "not known" for personalAgent). Read/edit routes exist: `GET/PUT/POST /api/orgs/{org}/repos/{repo}/repo-profile` | `agent_monitoring/api/_app.py:2192-2268`; ADR 0096 §2 |
| See what each part of the code does | Part `purpose` is a template sentence | `agent_core/agents/product_import.py:132` |
| Brain drafted; code-unbacked claims flagged | 01/03/12 drafted from mirrored docs + interview answers; nothing reads a code map hosted-side; nothing flags a claim | `agent_core/agents/product_import.py:680-692` (`_load_product_inputs`); ADR 0135 §4 |
| A feature closes; the docs update | Nothing updates at close; ADR 0154 §2's close pass is decided, not built (unit D19) | ADR 0154 §2 |

## KNOWN

Earlier rows (unchanged):

- §12 glossary (ratified 2026-09-19) states "EventSink — the single interface into which all collectors emit… pause, exclusions and persistence live in one place", copied from personalAgent's `docs/00-product-brief.md` and roadmap; false in the code — [findings A2–A3](../../../status/product-brain-and-repo-docs-correction.md)
- Level-1 keyword matching attached agentWhatsAppInterface via boilerplate part text — findings A5
- The whole-repo audit (ADR 0171) is built and has never run for org `21fb7204-…` — findings A6
- The doc mirror was last refreshed 2026-09-15; `reindex-push` has never run in production (webhook receiver not deployed, phase-b/19 `tasks/03`) — findings A7
- The repo-profile drafting input carries a thin map summary (entity names, endpoints, file count) — `agent_core/repo_profile_deriver.py:109` (`_cmap_summary`)

**U41 sweep — what the code map actually contains (what code can fill without a model):**

- The map has four collections: `files`, `edges`, `endpoints`, `entities` — `agent_core/context/codebase_map_project.py:326-330`
- A file entry is `{path, kind ("code"|"file"), exports: [], imports: []}`; `exports`/`imports` are written empty and never filled — `agent_core/context/codebase_map_project.py:266-270`, `:294`
- `entities` are class declarations only (name, file, type "class", `fields: []`); the map's own limitations list says ORM/schema fields are not extracted and DI/reflective dependencies are not edges — `agent_core/context/codebase_map_project.py:310-315`, `:322-325`
- `endpoints` carry route, method, handler file and symbol — `agent_core/context/codebase_map.py:18-26`
- `edges` are symbol-level CALLS/IMPORTS/USAGE projected onto file→file pairs, so no symbol-level edge survives — `agent_core/context/codebase_map_project.py:21`, `:277-292`
- No function-level symbol list is in the map model (`CodebaseMapData` has only root, edges, endpoints, entities) — `agent_core/context/codebase_map.py:43-49`
- Tables/migrations are not a map collection; the audit's table check reads a `CheckoutIndex` of the checkout instead — `agent_core/audit.py:109`, `:160`

**Where the clone and map exist, and where they do not:**

- A hosted onboard clones and builds the map inside the sandbox, with no LLM credentials in its env; the work dir is deleted on every exit path — `agent_core/cli/onboard.py:87-99`, `:191`, `:195`, `:200`
- After the sandbox, `_finish` runs the interview, the doc-mirror report, the repo-profile draft and the profile check, each best-effort, with the clone dir and `map_data` in hand — `agent_core/agents/onboarding.py:465-528`
- The repo-profile draft loads LLM config for agent key `repo_profile_deriver` and skips (not fails) with no credentials — `agent_core/cli/onboard.py:1049-1051`; config block `config/local.json:138`
- "Re-run understanding" enqueues `agent-cli understand-product`, which calls `run_understanding(..., "cross_repo")` with no `clone_dir` or `map_data` — `agent_core/cli/onboard.py:942-955`, `:738-745`; route `agent_monitoring/api/_app.py:3181`
- `_load_product_inputs` states "Nothing here reads a clone, and nothing here reads a codebase map — the map is deliberately not stored hosted-side" — `agent_core/agents/product_import.py:687-692`
- Section 11's loader reads only mirrored `incidents/**` files — `agent_core/agents/product_import.py:640-655`
- ADR 0141 §3 currently says the click re-runs "without re-reading any repo" — `docs/decisions/0141-product-shows-a-parts-tree-understanding-re-runs-on-a-click-or-a-new-repo-never-on-a-push.md:52-53`
- A push runs `reindex-push`, which stamps `last_push_seen_at` and enqueues the same per-connection `onboard-repo` reindex job — `agent_core/cli/jobs.py:50-85`

**Doc mirror (what exists to reuse):**

- Table `doc_mirror_files` (migration `0028`), verbatim copy, reconciled to the exact reported list, unchanged files are no-ops — `agent_monitoring/migrations/versions/0028_doc_mirror_files.py`; `agent_monitoring/db_sqlite.py:3700-3738`
- Scope: `constitution/`, `incidents/`, `docs/` recursively (minus `archive`) plus every top-level file with `.md/.mdx/.txt/.rst`; skips files over 1 MiB or not UTF-8; never walks `.sdlc-agent*` — `agent_core/agents/onboarding.py:80-160`
- No code in the mirror path recognises an ADR by name or folder; ADRs reach the mirror only as ordinary `docs/**` files — `agent_core/agents/onboarding.py:80-160` (no ADR handling), `agent_core/doc_corpus.py` (no ADR handling)
- Deleted with the connection in the same function — `agent_monitoring/db_sqlite.py:1668-1680`; Postgres twin `agent_monitoring/db_postgres.py:1631`
- Read path for the brain: whole files under a per-repo budget, part-ticked paths ranked first — `agent_core/agents/product_import.py:552-575`, `:416-419`

**Repo profile (the file that becomes one file of the set):**

- Stored on `repo_connections` as `repo_profile` + `repo_profile_version` (migration `0043`) with sqlite/postgres getters and setters — `agent_monitoring/migrations/versions/0043_repo_profile.py:1-13`, `:34`; `agent_monitoring/db_sqlite.py:1728-1766`; `agent_monitoring/db_postgres.py:1690-1726`
- Materialized to `.sdlc-agent*/AGENTS.md` in the working tree per run — `agent_core/agents/onboarding.py:395-406` (`materialize`, profile dir + `AGENTS.md` write)
- Read by feature planning and product understanding from that file — `agent_core/agents/feature_planning.py:796`, `agent_core/agents/product_understanding.py:459`
- Files that mention `repo_profile` (the touch set if its storage moves): `agent_core/repo_profile_deriver.py`, `skill_materializer.py`, `cli/onboard.py`, `cli/dossier.py`, `cli/native.py`, `agents/onboarding.py`, `agents/feature_planning.py`, `agents/product_understanding.py`, `agents/code_correction.py`, `agent_monitoring/runtime_context.py`, `db.py`, `db_sqlite.py`, `db_postgres.py`, `api/_helpers.py`, `api/_app.py`, migrations 0043, 0044 (grep `repo_profile`, `*.py`)

**Part descriptions and where `purpose` is consumed:**

- `propose_part_block` writes `purpose = "Realizes the {role} part at {path} of the repository at {url}."`, block key `{repo_slug}--{path_slug}`, `describing_section "05"` — `agent_core/agents/product_import.py:112-136`
- `sync_roster_from_parts` writes blocks and realizations from the confirmed parts tree — `agent_core/agents/product_import.py:139`

**Existing code-vs-doc checker (what U42 reuses, what U41's link check can borrow):**

- `agent_core/audit.py` holds `Promise`, `Verdict`, `parse_promises`, `CheckoutIndex`, route/table/literal checks and `run_deterministic_pass` — `agent_core/audit.py:36-198`
- The docs↔code bridge exists as a local SQLite index (heading-delimited doc sections → code files by file mention + frontmatter), single-tenant, not the hosted store — `agent_core/context/docs_bridge.py:1-35`, `:55`, `:122`, `:198`
- Bridge file-mention resolution takes `known_files` from the codebase map — `agent_core/context/docs_bridge.py:143`

**Storage / migration position:**

- Latest migration is `0067_dossier_notes` — `agent_monitoring/migrations/versions/0067_dossier_notes.py`
- ADR 0232 §2 allows storing paths, symbol, route and table names; never source, config values or secrets — `docs/decisions/0232-repo-docs-are-a-named-exception-to-adr-0015-described-to-customers-as-a-read-only-mirror.md:24-26`
- `docs/help/onboarding.md` has no "read-only mirror of the repository's docs and our own documentation" wording today (only IAM/token "read-only" lines) — `docs/help/onboarding.md:70`, `:130`

## UNKNOWN

- How large personalAgent's map is (files, entities, endpoints) — no count in `docs/status/`; the production snapshot is not in the repo. Looked: `docs/status/agent-context.md`, `docs/status/backend-ui.md` (only the doc-mirror size, 7 files / 89,620 chars, `docs/status/agent-context.md:6331`)
- Whether the hosted worker's LLM credentials are present in the `understand-product` job's environment for a longer AI pass than today's — `run_understanding` hard-fails without them (`agent_core/cli/onboard.py:766-770`) but no doc states the per-job token ceiling for an unbounded per-repo pass. Looked: ADR 0116, ADR 0122 headers, `config/local.json`
- Whether the map builder can be made to emit symbol-level (function/method) rows without changing the cbm query — `build_map` issues only File, edge, Route and Class queries (`agent_core/context/codebase_map_project.py:260-330`); whether the cbm graph holds Function nodes for the hosted index was not checked against a live index
- Which customer repos in prod hold decision records, and in which folders — no code identifies them (see KNOWN); no snapshot in the repo
- The workload class a per-repo AI documentation pass falls in — ADR 0116 names classes A–D; none is stated for a code-reading pass. Looked: `docs/decisions/0116*.md`, `0119*.md`, `config/local.json:119-138`

## CONFLICTING

- ADR 0141 §3 ("without re-reading any repo") vs ADR 0233 §4 ("The click re-reads stale repos first") — both accepted; 0233 records that it amends 0141 §3. `docs/decisions/0141-…md:52-53` · `docs/decisions/0233-…md:47-50`
- ADR 0135 §4 / `_load_product_inputs` ("the map is deliberately not stored hosted-side", `agent_core/agents/product_import.py:687-692`) vs ADR 0232 §1 (link index and identifiers stored durably) — 0232 records that it answers 0135 §4; the code still states the old rule
- ADR 0096 §2 (no folder layout / "what the code does" in the profile) vs ADR 0231 §1 (the set's focus is code structure) — 0231 keeps them apart by making the profile one file; both stand

## NEED MORE EVIDENCE

- none

---

## U42 sweep — the brain checked against the code (appended 2026-09-30, Claude Code · claude-sonnet-5-5, read-only)

Facts only. Nothing was run or changed; personalAgent read at HEAD `5b9fd8a` (the same commit the U41 session verified against).

### KNOWN

**The acceptance case does not behave as ADR 0234 §3 / the catalog's done-condition assume.**

- `EventSink` **exists** in personalAgent's code: `fun interface EventSink` + `RoomEventSink`, with the doc comment "The one place every collector emits into" — `android/app/src/main/java/com/personalagent/collect/EventSink.kt:9-17`; wired once in `PersonalAgentApp.kt:18`.
- At HEAD **both** collectors emit into it: `NotificationCollector.kt:17` (`app.eventSink.emit(event)`) and `SmsReceiver.kt:25` (`…let(app.eventSink…)`). Commit `5b9fd8a` "F01: SMS collector" says "via the existing event sink".
- What is **not** "in one place": the pause check is repeated per collector (`NotificationCollector.kt:14`, `SmsReceiver.kt:16`, both `app.settings.paused`), and exclusions live in `Exclusions.kt` and are applied in `SmsMapper.kt:26` / the notification mapper, not in the sink. The brain's §12 wording — "pause, exclusions and persistence live in one place" — is the part the code does not back.
- So a **name-or-literal** check (the audit's `guard`/`env_var` checker is `target in file text`, `agent_core/audit.py:161-165`) marks `EventSink` **found**. Only a claim-grain check ("pause and exclusions live in one place") can flag it. ADR 0234 §3 and unit U42's done-condition ("returns as needs re-signing with the EventSink claim flagged 'from your docs, not found in code'") therefore need the owner to say which claim is the acceptance case, or accept that at HEAD the flag is on the second half only.
- The earlier finding A2 (`docs/status/product-brain-and-repo-docs-correction.md:17`) was written against the state before `5b9fd8a`; the roadmap it quotes (`docs/02-feature-roadmap.md:92`) says "Extract one `Collector` interface and one `EventSink`" — a plan.

**The existing checker cannot be reused as-is hosted-side.**

- Promise types are `route`, `table`, `guard`, `env_var` only — `agent_core/audit.py:28`. A route is checked against the code map's endpoints; a table against migration files; guard/env var by literal text in the checkout — `audit.py:117-165`. There is no "class/interface/name exists" type and no "behaviour lives in one place" type.
- `parse_promises` requires each claim to name a document in the set it was shown and one of those four types, else drops it — `audit.py:73-100`.
- `CheckoutIndex` reads a clone; the checkers take `(Promise, CodebaseMap, CheckoutIndex)` — `audit.py:104-165`. `derive_product_sections_from_inputs` has **no clone and no map** (it is DB-direct; `product_import.py:693-700` says so) — the repo docs (ADR 0233) are what U42 has hosted-side.
- The audit's extraction call is cached by document-set hash in `wiki_pages` (`agent_core/cli/audit.py:108-127`); it extracts from stored brain sections (`baseline/<section>` paths, `cli/audit.py:100-106`). The manual *Run audit* path is `cmd_audit` (`cli/audit.py:191`), unchanged by ADR 0234 §4.

**Ordering on a first read** (from line order; not run):

- `RepoOnboarder._finish` runs `run_interview` (`agent_core/agents/onboarding.py:493`) **before** `write_repo_docs` (`:534-541`). `run_interview` → `run_understanding` calls `derive_product_sections_from_inputs` in its `cross_repo` and `new_repo` moments (`agent_core/cli/onboard.py:922`, `:954`). So on a first read or a new repo, 01/03/12 are drafted **before** that repo's repo docs exist; the docs a claim would be checked against are one run behind.
- "Re-run understanding" is different: `cmd_understand_product` calls `_reread_stale_repos` first (`onboard.py:961`, `:1008`), then derives — docs are current when the brain is redrafted.

**Where drafts land and where signatures go stale (the seam U42 sits next to):**

- One draft path for 01/03/12/11: `derive_product_sections_from_inputs` → `_derive_one` → `upsert_baseline_section` → `recompute_section_staleness` only if `version` rose — `product_import.py:1035-1090`; the digest-match skip returns before any write — `:1041-1049`. A draft that changes no text changes no version and touches no signature (ADR 0169 §2).
- `recompute_section_staleness` marks resolved ratifications older than the current version stale (monotonic 0→1) and opens one fresh gate per persona, copying `assigned_to`, the substitute flag and (§11 only) the reliability digest — `agent_monitoring/staleness.py:66-118`. Its only callers: `product_import.py:888`, `:1075`, and `api/_helpers.py:3644` (the ingest helper).
- `create_section_ratification_approval(..., extra_patch_data=…)` already merges extra keys into the gate's `patch_data` — `db_sqlite.py:519-561`. §11's digest rides there; the card reads it in `Approvals.tsx:500-515` and renders it at `:930-933`. No migration was needed for that.
- A stale gate's "what changed" view is `GET …/delta` (`api/_app.py:4435-4500`); it 404s when no signed snapshot exists.
- **Nothing today marks a signature stale without a version change.** No trigger exists for "re-check every signed section once" — no job, no migration hook.

**Dossier-side readers of section rows and signatures (what must not move):**

- `_merge_baseline_fields` reads `text`, `version`, `last_signed` and a `prose_diff` from `list_resolved_section_ratifications` for the request page's §01/§12/§11 artifacts — `api/_helpers.py:2590-2612`. It reads no `stale` flag and no `patch_data` key.
- `api_open_section_ratification` (hand "Re-sign") — `api/_app.py:2780-2845`; `_section_has_stale_ratification` feeds `has_stale_ratification` on the section list — `_app.py:2857`, `:2880`, `:3277`.
- `benchmark.py:96-104` finds "whoever signed the section" for who-to-ask routing (ADR 0094 §6).
- `_require_section_ratification_approver` gates the resolve path — `api/_helpers.py:4905`; the resolve path refuses if the section version moved since the gate opened (`db_sqlite.py` docstring `:527-531`).
- The SPA card branch is `isSectionRatification` in `Approvals.tsx`; nothing in `Dossier.tsx` renders a section-flag field.

**Repo docs as they exist for the check to read (built U41):**

- `repo_docs_pages` holds page body, `summary`, `origin`, `status`, `commit_sha`; `repo_docs_links` holds `page_key`, `line_no`, `target_kind` (file/name/route…), `target_path`, `target_name`, `blob_sha`, `status` — `agent_monitoring/migrations/versions/0068_repo_docs.py:22-58`. Reads: `list_repo_docs_pages`, `get_repo_docs_page`, `list_repo_docs_links` — `db_sqlite.py:3877-3915`. Latest migration is `0068`.
- The repo-docs entry-point, contracts and workflow pages are model-written, with each `[path#Name]` marker turned into a checked link — `agent_core/repo_docs.py:211-283`. A workflow line can carry "(second copy in <path>)" when a named owner appears in a second file the pass read — `repo_docs.py:270-273` (`flag_copies`). That is the only place today that records "this name lives in more than one place".

### UNKNOWN

- Whether the repo docs for personalAgent state, at claim grain, that pause/exclusions are per collector. The U41 harness produced 19 pages against this HEAD, but the page text is in a scratch DB, not in the repo. Looked: `docs/status/phase-b-implementation-log.md` (session B/C entries record counts, not page text).
- Whether the claim extractor should produce a new claim type (name exists / lives in one place) or map onto the four existing types. `agent_core/prompts/` promise-extraction prompt not read in this sweep.
- How many signed sections and which orgs the one-time re-check would touch in production. Looked: the repo has no prod snapshot; `agent-cli proddb` was not run.
- Whether the extraction pass over 01/03/12 (3 sections, 68 KB corpus class of input, ADR 0169 context) fits an existing workload class (ADR 0116/0156) — no class is stated for claim extraction on drafts; the audit's key is `audit_promises` (`cli/audit.py:126`).
- Where the per-claim marks are stored (ADR 0234 Consequences leaves it to the spec). Facts: `patch_data` on the gate needs no migration and is what §11 uses; a marks table would be migration `0069`; the stored section row must stay byte-identical (ADR 0169 §2, digest skip).

### CONFLICTING

- ADR 0234 §3 and the catalog's U42 done-condition say the acceptance case is the EventSink claim being "not found in code"; the code at HEAD `5b9fd8a` defines and uses `EventSink` from both collectors (above). Only the "one place" half is unbacked.
- ADR 0234 §1 says the check runs "when sections 01, 03 and 12 are drafted"; on a first read/new repo the drafts precede that repo's repo docs (line order above), while ADR 0233 §4 has the click re-read stale repos first. Both stand; the first-read gap is unaddressed by either.
- ADR 0171 §9 ("Nothing is automated") — 0234 supersedes it in part; the `cli/audit.py` docstring at `:196-197` still says "no trigger, no schedule".

### NEED MORE EVIDENCE

- The personalAgent repo-docs page text for the collectors (run the U41 harness or read the scratch DB) — to see what a claim check would actually find.
- The claim-extraction prompt and its output on the brain's current §12 (one dry read, `--dry-run` cache permitting) — to see which claims it would extract and their types.

Both items were answered by the next block.

### U42 Mode A — the two evidence gaps closed (appended 2026-09-30, Claude Code · claude-opus-5-5, read-only)

**(a) The extraction prompt.**

- `agent_core/prompts/audit_promises/system.md` (`prompt_version: 1`) allows only
  `"promise_type": one of "route", "table", "guard", "env_var"`, each with a literal `target`, and says
  "Only include a promise when it names one of those four literal targets. If a rule has no literal a
  text search could find, leave it out."
- The cached output is a JSON list of `Promise{id, document, claim, promise_type, target}` in
  `wiki_pages` (scope `audit`, key `critical_promises`, `input_digest` = hash of the documents plus the
  prompt version) — `agent_core/cli/audit.py:117-141`.
- On §12 that prompt would emit `EventSink` as a `guard`, found by `_check_literal`
  (`agent_core/audit.py:174-178`). It would **not** emit "pause, exclusions and persistence live in one
  place", which has no literal.

**(b) personalAgent's repo docs at `5b9fd8a`.** Read from the U41 session-C scratch DB (19 pages, all
`current`, `commit_sha 5b9fd8a`; the harness DB lives in that session's scratchpad, never committed):

- `entry-points:13` — "listener `SmsReceiver` — … turns each received SMS … into an event, unless collection is paused or the sender is excluded." → `…/collect/SmsReceiver.kt#SmsReceiver`
- `folders/android/app:15` — "Notification listener service that, when collection is not paused, converts each posted notification into an event and emits it to the event sink." → `…/collect/NotificationCollector.kt`
- `folders/android/app:14` and `:32` — the notification mapper skips "excluded packages"; "Exclusions.DEFAULT … enforced by the notification mapper." → `…/collect/NotificationMapper.kt`
- `contracts:35-36` — "## EventSink (collector interface) / Single emit method every collector calls; RoomEventSink writes events into the Room database" → `…/collect/EventSink.kt#EventSink`, `#RoomEventSink`
- `contracts:40` — "paused — when true, collectors store nothing" → `…/store/AppSettings.kt#AppSettings`

So the repo docs state, at line grain and with verified file links, that pause is checked per
collector and exclusions in the mapper, and that EventSink exists and persists. The workflow note
"(second copy in <path>)" appears on nearly every line of `workflows/background-sync`
(`PersonalAgentApp.kt` named as a second copy of most steps), so it is not a usable
"lives in one place" signal.

**Further code facts found in the same session:**

- Sign-off gates are opened in two places only: `recompute_section_staleness`
  (`agent_monitoring/staleness.py:66-118`, called inside drafting at `product_import.py:1075`) and the
  hand Re-sign route `api_open_section_ratification` (`agent_monitoring/api/_app.py:2779-2845`). Marks
  kept on the gate's `patch_data` would be missing from the first unless `staleness.py` changed.
- No route lets a person change a section's text. The writers are drafting
  (`product_import.py:876`, `:1063`) and ingest (`api/_helpers.py:3619`). All drafted sections go
  through one change-list applier, `agent_core/baseline_ops.py:150` `apply_ops`, with
  `SECTION_SHAPES` — `GlossaryShape` for §12, `ProseShape` for 01/03 (`:235`, `:290`, `:364`,
  ADR 0170).
- `upsert_baseline_section` on a content change bumps the version and withdraws pending gates below it
  in the same write (ADR 0168, `db_sqlite.py:2991`, `:3009-3041`). No code deletes `baseline_sections`
  rows.
- The sign-off card already loads `GET /api/products/{id}/baseline/{arc42}` (`_app.py:2887-2902`,
  `Approvals.tsx:524`). The Product sections page reads the same route (`pages/product/sections.tsx:87`).
- `benchmark._section_signer` reads `resolved_by` of approved ratifications with no stale filter
  (`benchmark.py:94-104`). `_merge_baseline_fields` reads no stale flag (`api/_helpers.py:2591-2612`).
- `GET /api/wiki/pages` without `scope` returns every page of the tenant
  (`agent_monitoring/api/_wiki.py:42-62`, `db_sqlite.py:4547`).
- `cli/audit.py::_select_documents` drops any ADR whose Status line contains "supersed"
  (`agent_core/cli/audit.py:66-70`).

**Still unknown:**

- The live §12 text in production. `agent-cli proddb` was not run; it needs the owner's `az login`.
- How many signed sections the first Re-run would return.


---

## U41 as built + D19/U43 blast-radius sweep (appended 2026-09-30, Claude Code · claude-sonnet-5-5, read-only)

Scope: what U41 left in the code (what U43 writes into and what must not move), and every place D19/U43's
close-time pass would touch. Facts only; no decision.

### A. U41 as built — the touch set

- Spec `phase-b/84` Status is `built`, sessions A–C, `uv run pytest` not run, Postgres run of `0068` and prod repo sizes not verified — `docs/constitution/specs/phase-b/84-repo-docs-from-the-code/spec-plan.md:11`
- Migration `0068_repo_docs` adds two tables only, no existing table altered: `repo_docs_pages` (unique `repo_connection_id + page_key`, `content_hash`, `version`, `prior_summary`, `status`, `commit_sha`) and `repo_docs_links` (`page_key`, `line_no`, `target_kind/path/name`, `blob_sha`, `status`) — `agent_monitoring/migrations/versions/0068_repo_docs.py:24-62`
- `0069_section_claim_checks` (U42) is the latest migration — `agent_monitoring/migrations/versions/0069_section_claim_checks.py`
- Store functions on `db.py`: `get_repo_docs_page`, `list_repo_docs_links`, `list_repo_docs_pages`, `replace_repo_docs_pages`, `set_repo_docs_link_statuses`, `set_repo_docs_step_error` — `agent_monitoring/db.py:206-215`, `:468-477`; bodies `agent_monitoring/db_sqlite.py:3794` (`replace_repo_docs_pages`), Postgres twin in `agent_monitoring/db_postgres.py`
- `replace_repo_docs_pages` writes one transaction or none; per page: insert, update only when `content_hash` differs (`version + 1`, `prior_summary` = old summary), untouched when equal; `only_page_keys=None` also deletes pages absent from the pass, a list touches only those keys — `agent_monitoring/db_sqlite.py:3803-3810`
- `write_repo_docs_pages(..., only_pages=[...])` already exists, its docstring names "U43's close pass, the click"; the Overview is always refreshed; any failure raises with nothing written — `agent_core/repo_docs.py:718-735`
- `write_repo_docs_pages` needs a `clone_dir` and `map_data` in hand (builds a `_LinkContext(clone_dir, map_data, ...)`) — `agent_core/repo_docs.py:724-726`
- `run_repo_docs_step` is the only caller shape: write on `first_read`/`new_repo`; link check on every read; `rewrite_stale` rewrites only `pages_stale` — `agent_core/repo_docs.py:754-785`
- The link check marks a page `stale` when a stored link's blob moved or the file is gone — `agent_core/repo_docs.py:114`, `docs/constitution/product/map/03-runtime-flows.md:1559-1563`
- Decision-record rule for the Decisions index (VD16): mirrored paths with an `adr`/`adrs`/`decisions`/`decision-records` segment, or `NNN(N)-*.md` directly named under top-level `docs/` — `agent_core/repo_docs.py:188-199`
- Part summaries come from folder pages (`part_summary`: folder page, else nearest parent with a summary; whole-repo part returns None) — `agent_core/repo_docs.py:738-751`; consumed by `propose_part_block(..., summary)` — `agent_core/agents/product_import.py:113`
- Model key `repo_docs` and `brain_claims` exist in config, class B — `config/local.json:38`, `:57`, `:63`
- Delete-with-the-connection cascade and the storable guard (`assert_storable`, `UnstorableText`) — `agent_core/repo_docs.py:52-74`; the single U41 test is `tests/test_repo_docs_storable.py`
- Routes: `GET /api/orgs/{org_id}/repos/{repo_id}/repo-docs` and `.../repo-docs/pages/{page_key:path}` — `agent_monitoring/api/_app.py:2277`, `:2313`; SPA reader `agent_monitoring/frontend/src/pages/product/onboarding.tsx`
- The click (`cmd_understand_product`) re-reads every repo with a stale page one at a time via `cmd_onboard_repo(trigger="reread", reindex=True, rewrite_stale_repo_docs=True)`, then the cross-repo pass — `agent_core/cli/onboard.py:986-1014`; map row `docs/constitution/product/map/03-runtime-flows.md:1559-1570`
- Map rows U41 owns: F23 `01-feature-map.md:392-401`; flows `03-runtime-flows.md:1559`; tables `04-data-contracts.md:1596-1604`; routes `05-surface-map.md:200-201`

### B. U42 as built — the other thing the close pass sits beside

- `check_brain_claims` runs after `run_understanding` on `first_read`/`new_repo` and in `cmd_understand_product`; `reread` and `webhook` never call it — `agent_core/cli/onboard.py:503-514`, `:1042-1046`; `docs/constitution/product/map/03-runtime-flows.md:1575-1579`
- Sections checked are 01/03/12 (`SECTIONS` in `agent_core/brain_claims.py`); a claim result is keyed by section version and repo-docs fingerprint — `agent_core/brain_claims.py:105` (`docs_fingerprint`), `:493` (`check_brain_claims`)
- `return_flagged_signatures` returns an earlier signature only if the flags were not already on the card it saw — `agent_core/brain_claims.py:369`
- `POST …/claim-actions` applies keep/remove through `plan_claim_actions` → `baseline_ops.apply_ops` in one new version — `agent_monitoring/api/_app.py:2929-2931`, `agent_core/brain_claims.py:418`
- Card renders `claim_checks` — `agent_monitoring/frontend/src/pages/Approvals.tsx:918`
- No test for D19/U43 paths; tests naming these areas: `tests/test_repo_docs_storable.py`, `tests/test_brain_claims_leave_sections_alone.py`, `tests/agent_monitoring/test_baseline_sections.py`, `tests/agent_monitoring/test_staleness_propagation.py`, `tests/agent_core/test_onboard_repo_local_reporting.py`

### C. The close path D19/U43 hooks into — every place a dossier ends

| Ending | Where | Experience entry `event` | What else fires |
|---|---|---|---|
| Closing go/no-go approved (the only "shipped" close) | `_approve_dossier_gate` → `db.close_dossier` — `agent_monitoring/api/_helpers.py:4879` | `closed` (`:4895`) | benchmark `write_actual_touches` + `open_drift_checks` (`:4883-4891`), then `compile-skills` job (`:4847-4853`) |
| Gate rejected with decision `kill` on a dossier | `reject_approval` tail — `agent_monitoring/api/_helpers.py:7063-7081` | `killed` (`:7077`) | `compile-skills` job |
| Admin "close for good" (hand-close) | `api_close_dossier` — `agent_monitoring/api/_app.py:5339-5385` | `killed` (`:5376`) with `reason` (and `owed_evidence` extras) | rejects every pending gate with decision `kill` (`:5369-5372`), then `_close_bound_session_for_dossier` (`:5389`) |
| Recycle | `reject_approval` — `agent_monitoring/api/_helpers.py:7085-7110` | `recycled` | nothing enqueued; entry written before `_regenerate_recycled_packet` (`:7085-7088`, `:7110`) |

- `_record_experience_entry` is wrapped in a bare try/except: a failure never fails a close, kill or recycle — `agent_monitoring/api/_helpers.py:4805-4857`
- `compile-skills` is enqueued only for `closed`/`killed` events, never `recycled` — `agent_monitoring/api/_helpers.py:4845-4853`
- The entry payload is built from rows only: `work_kind`, `request_text`, ratified sections, gates with verbs, runs, drift checks — no LLM — `agent_monitoring/api/_helpers.py:4749-4802`
- The session digest: Stage 1 is deterministic and written inline, `_assemble_decision_record` adds the decision record (ADR 0188) — `agent_monitoring/api/_helpers.py:7510-7537`; `_close_bound_session_for_dossier` closes the session, writes Stage 1, materialises, then enqueues `write-session-digest` (`:7540-7590`). On the approve route it is called from `api_approve` **after** `approve_approval` returns (so after `_record_experience_entry`), only when the dossier is `closed`, and never fails the approval — `agent_monitoring/api/_app.py:4662-4668`; on the hand-close route after the `killed` entry — `_app.py:5376-5389`.
- `write-session-digest` and `compile-skills` are job actions dispatched through `agent-cli` — `agent_core/cli/_main.py:1053`, `:1127`; `compile-skills` failure handling is per-scope "previous page stands" — `agent_core/cli/skills.py:107`, `:142`, `:169`
- A hosted job runs as `agent-cli`, never the hosted API process (ADR 0015) — `agent_monitoring/api/_helpers.py:4839-4841` (comment)

### D. The brain side D19 writes into

- `BASELINE_SECTIONS = ("01","03","12","11","10","05")`; `PRODUCED_BY` has no entry for 02/04/06/08/09 — `agent_core/baseline_deriver.py:49-63`
- `SECTION_SHAPES` (the change-list applier's shapes) cover `01,03,05,11,12` only — `agent_core/baseline_ops.py:364-370`; `repair_prompt` set derived from it (`:372`)
- `SECTION_ACCOUNTABLE_PERSONA` already maps 02/04/05/06/08/09 to `architect` — `agent_monitoring/api/_helpers.py:2466-2475`
- Assignee for an org-scoped persona gate: `_resolve_org_persona_assignee` = the org's slot, else the earliest admin as substitute, else `(None, False)` — `agent_monitoring/api/_helpers.py:4599-4612`. `ALLOWED_ORG_PERSONAS` includes `architect` — `:2545`. R19 `tasks/01` (the org-scoped Architect slot) built 2026-09-17 — `docs/status/phase-d-implementation-log.md:7497`; spec phase-d/30 Status `built`.
- SPA already lists 02/04/06/08/09 under Architect — `agent_monitoring/frontend/src/pages/product/sectionOwnership.ts:10-17`; titles `agent_monitoring/frontend/src/copy.ts:76-83`
- Opening a sign-off card is done in three places: `recompute_section_staleness` (`agent_monitoring/staleness.py:66-118`), `api_open_section_ratification` (`agent_monitoring/api/_app.py:2779-2845`), and the claim-actions route (`_app.py:2986-2987`), all through `db.create_section_ratification_approval` — `agent_monitoring/db_sqlite.py:519`
- `upsert_baseline_section` bumps the version on a content change and withdraws pending gates below it in the same write — `agent_monitoring/db_sqlite.py:2991`, `:3009-3041`; only `_approve_section_ratification` flips a row to `ratified` — `agent_monitoring/api/_helpers.py:4960-4990`, `db_sqlite.py:2947-2952`
- `_approve_section_ratification` refuses when the section's version moved since the gate opened — `agent_monitoring/api/_helpers.py:4973-4979`
- `_require_section_ratification_approver` restricts only `sre_ops`; every other persona is self-service — `agent_monitoring/api/_helpers.py:4919-4931`
- Doc-mirror scope for ADRs: mirrored if under `docs/**` (minus `archive`) or `constitution/`/`incidents/`, plus top-level `.md/.mdx/.txt/.rst`; a top-level `adr/` folder is a directory, so not mirrored — `agent_core/agents/onboarding.py:80-160` (as recorded earlier in KNOWN); U41's decision index reads the same mirror paths — `agent_core/repo_docs.py:188-199`

### E. UNKNOWN (new)

- Whether the repo clone exists at close time anywhere: `write_repo_docs_pages` requires `clone_dir`/`map_data` (`agent_core/repo_docs.py:724`); no close-time code path clones a repo. Looked: `_helpers.py` close paths, `agent_core/cli/skills.py`.
- What marks a close as "shipped" versus not for ADR 0235 §1: the only close writing `event="closed"` is the closing go/no-go; hand-close writes `event="killed"`. No field named shipped/merged was found in `_experience_snapshot`. Looked: `_helpers.py:4749-4802`.
- Whether "what was merged" (ADR 0235 §2) is stored anywhere hosted-side. Looked: `_experience_snapshot` (no PR/merge field).
- The workload class for a close-time pass: ADR 0116 names classes A, A′, B, C, D, E; `config/local.json:38` says class B covers `repo_docs` and `brain_claims`; none is named for a pass that proposes brain text. Looked: `docs/decisions/0116-*.md`, `config/local.json:38-68`.
- Real sizes: personalAgent page count / how many brain sections would be affected by one close — no snapshot in the repo.

### F. CONFLICTING (new)

- Unit U41's status: catalog line 123 lists phase-b/84 "✅ Built" and the spec Status says `built`, vs catalog line 155 "Decisions closed 2026-09-30; Mode B next (session A)" and request.md's Steps table "decisions closed 2026-09-30 (VD1–VD21); ready to schedule, session A first" — `docs/roadmap/unit-catalog.md:123` vs `:155`; `docs/constitution/specs/phase-b/84-repo-docs-from-the-code/spec-plan.md:11` vs `docs/constitution/requests/05-product-brain-and-repo-docs-from-code/request.md:41`
- U41 spec Status says "built, uncommitted" vs `git log` showing `84ca93e U41 implmentation and code chnages` and a clean tree at session start — `spec-plan.md:11` vs `git log -- agent_core/repo_docs.py`
- ADR 0154 §2 says the close pass runs "the same moment ADR 0112 writes its experience entry" (terminal close), ADR 0235 §1 says "only a request closed as shipped updates anything; killed changes nothing". The code writes `closed` only for the closing go/no-go and `killed` for kill and hand-close (table C) — `docs/decisions/0154-…md` §2, `docs/decisions/0235-…md` §1 vs `agent_monitoring/api/_helpers.py:4895`, `_app.py:5376`
- ADR 0154 §2 "proposes an amendment to 02/04/06/08" vs ADR 0235 §4 "a change to any affected section" (widened); unit-catalog D19 done-condition (2) is written for the narrower §02/04/06/08 case — `docs/roadmap/unit-catalog.md:154`
- ADR 0235 Consequences "Depends on U42 (the claim check runs on the proposed brain text too)" vs U42's contract out-of-scope line "Checking a close-time update — U43 with D19 decides whether its close pass calls the check" and `check_brain_claims` covering only 01/03/12 — `docs/decisions/0235-…md` vs `contract.md` U42 Out of scope; `agent_core/brain_claims.py` `SECTIONS`

### G. Breakage watch-list for targeted change (where an edit reaches other workflows)

Facts about shared code D19/U43 would have to go through; each row = what else reads it.

| If D19/U43 touches… | Also read/run by | `path:line` |
|---|---|---|
| `_record_experience_entry` / the close branch | skill compile, benchmark drift check, every kill/recycle | `_helpers.py:4805`, `:4879-4895`, `:7077`, `:7093` |
| `baseline_ops.SECTION_SHAPES` / `REPAIR_PROMPTS` | every drafted section's applier, the claim-actions route | `baseline_ops.py:364-372`, `_app.py:2929` |
| `upsert_baseline_section` (new 02/04/06/08/09 rows) | staleness, sign-off card, Product sections page, benchmark signer read | `db_sqlite.py:2914-3041`, `staleness.py:66`, `benchmark.py:94-104`, `_helpers.py:2591-2612` |
| `BASELINE_SECTIONS` / `PRODUCED_BY` | `product_import` drafting loop, `reporting.py` | `baseline_deriver.py:49`, `product_import.py:1023-1070`, `reporting.py:409-471` |
| `write_repo_docs_pages(only_pages=…)` / `replace_repo_docs_pages` | first read, new repo, the click's re-read, part descriptions | `repo_docs.py:718`, `db_sqlite.py:3794`, `onboard.py:986-1014` |
| `check_brain_claims` | end of setup, Re-run understanding, sign-off card flags, signature return | `onboard.py:503-514`, `:1042`, `brain_claims.py:369` |
| Doc-mirror scope (top-level `adr/`) | doc corpus for §01/03/12/11, doc ranker, U41 Decisions index, audit | `onboarding.py:80-160`, `product_import.py:552-575`, `repo_docs.py:188` |
| Sign-off card rendering (proposal diff) | every `section_ratification` card, `/approvals/{id}/delta` | `Approvals.tsx:524`, `:918`, `_app.py:4563` |
| Approver rules | every persona's gates; only `sre_ops` restricted today | `_helpers.py:4919`, `:4599` |
| `GET /api/wiki/pages` (if wiki cache used for marks) | returns every page of the tenant when no `scope` | `_wiki.py:42-62` |
