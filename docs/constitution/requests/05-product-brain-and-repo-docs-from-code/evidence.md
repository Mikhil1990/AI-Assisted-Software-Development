# Evidence — request 05

Facts only, never decisions. Established in the 2026-09-30 review of request `422e003c`
(read-only production snapshot, the code, personalAgent's git history), re-checked in the code during
the 2026-09-30 discovery session, and extended for unit U41's structure session (the code sweep below).

**Gathered:** 2026-09-30 · **By:** Claude Code · claude-sonnet-5-5 (U41 sweep appended to the earlier claude-opus-5-5 rows)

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
