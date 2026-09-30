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
