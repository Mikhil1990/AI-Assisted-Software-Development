# Evidence — spec phase-b/96 (ADR 0261: a planning run reads the repo-docs pages that fit the request)

**Written:** 2026-10-11, Mode A Phase 1 (evidence only — no spec text, no owner question yet).
**Sources:** the code at `HEAD` `2920ff4` plus the uncommitted tree; a read-only prod snapshot taken
2026-10-11 with `uv run python scripts/proddb.py --keep-db <scratch>` (opened `?mode=ro`, nothing written back).
**Legend:** ✔ = verified in code or in the snapshot; ✗ = not verified (reason given).

---

## 1A. Where repo docs are read today (the change surface)

### The planning agent — `agent_core/agents/feature_planning.py`
- ✔ `READING_PASS_CHUNK_CHARS = 20_000` (line 212). `READING_PASS_LABELS["repo_docs"] = "repo docs pages not in the prompt"` (218).
- ✔ `READING_PASS_SYSTEM_PROMPT` (222–230) asks for "notes, not a summary: keep every concrete detail …". It sets **no output size**. This is why a call writes 18–22k characters for 20k read (ADR 0261 Problem).
- ✔ The user template (`DEFAULT_USER_TEMPLATE`, 303–353) has `{{REPO_DOCS}}` in the static half (after product rules) and `{{READING_NOTES}}` under "## Notes from a full read of what did not fit above (may be empty)" (345–346), after the session digests.
- ✔ `execute()` (903–986): `reading_notes = self._read_overflow(context, slots)` (956) runs **before** the plan call, and `{{READING_NOTES}}` gets the notes with no cap (975). One plan call: `self.llm_client.call(system_prompt, user_content)` (984).
- ✔ `_read_overflow()` (988–1016): groups `slots["OVERFLOW"]` by key, cuts each key's text into 20,000-character parts, one `self.llm_client.call` per part — the **same client** as the plan (feature_planning key, `reasoning_effort` high, `max_tokens` 32000). A failed call raises; the run fails (ADR 0238 VD8). It sets `pass_chars` on the matching manifest row (1015).
- ✔ The plan reply is parsed by `_parse_plan_output(text, phase)` (747) into Format A (`## Clarifying Questions`) or Format B (`## Spec Plan` / `## Task File`, regexes `CLARIFY_RE` / `SPEC_RE` at 355–356). **There is no field today for "pages I still need".** A new heading would be parsed here.
- ✔ No on-disk prompt override exists: `agent_core/prompts/feature_planning/` is absent, so the in-code prompts are the ones used.

### The loader — `agent_core/cli/run_inputs.py` (the one place the caps live)
- ✔ `CAPS["repo_docs"] = 24_000` (line 21), counted on page **bodies** only.
- ✔ `render_run_inputs()` repo-docs part (329–352): every bundle page becomes `### {title} (\`{page_key}\`, v{version})\n\n{body_md}` in `page_key` order; `_cap_items` keeps whole pages while they fit, **cuts** the page that crosses the cap (`CUT_MARK`), leaves the rest out; `_remainders` sends the cut tail and every later page to `OVERFLOW`; the slot text ends with "Other pages (not in the text above; read in a separate pass, notes follow in the prompt):" and a list. `slots["REPO_DOCS_PAGES"]` = the kept keys. The manifest row is `_row("repo_docs", "repo docs", count, chars_kept, chars_total)`.
- ✔ So today a page **is** cut mid-body at the cap. ADR 0261 §1 forbids that for repo-docs pages.

### Every caller of the planning agent (traced)
| Entry | Where | Phase passed to the loader | Bundle | Who starts it on the hosted app |
|---|---|---|---|---|
| `agent-cli plan` | `plan_build.cmd_plan` → `_load_planning_inputs(phase=planning_phase)` (326) → `_run_feature_planning` | `full` / `analysis` / `design` (`--phase`, `_main.py:581`) | one repo connection (`--repo-connection-id`) | Design only: `_create_design_run` (`api/_helpers.py:5781`) queues `plan --phase design --analysis-packet-id … --repo-connection-id …` |
| `agent-cli level-2` | `plan_build.cmd_level_2` → `_cmd_level_2_against` → `_load_planning_inputs(phase="analysis")` (918) → `_run_feature_planning(planning_phase="analysis")` | `analysis` | the hand-off's one repo connection | `_enqueue_level_2` (`api/_helpers.py:5700`), one job **per repo** after the level-1 hand-offs are signed |
- ✔ **On the hosted app, "Analysis" is the level-2 run.** The chain is per repo: signed `repo_handoff` → `level-2` (Analysis phase, one repo) → signed Analysis `feature_spec` → `queue_design_after_analysis_sign` (5862) → Design `plan --phase design` (same repo). `plan --phase analysis` exists only for a local/CLI run.
- ✔ Both entries build the agent once: `FeaturePlanningAgent(build_llm_client(load_config(repo_root, agent="feature_planning")))` (`plan_build.py:496`).
- ✔ The Design run receives the signed Analysis packet (`analysis_packet`, its `payload_json` with `context_manifest`) in hand (`plan_build.py` VD5 comments, 185–190, 498–503) and **supersedes** it on submit (701–705).

### The bundle and Claude Code
- ✔ `agent_monitoring/runtime_context.build_runtime_context(conn, org_id, repo_connection_id, dossier_id)` (49): `repo_docs` = every page of **this one connection** with `page_key, title, version, content_hash, status, body_md` (149–161). It does **not** carry `kind`, `folder_path`, `summary` or links. It does carry `blocks` with `realizations` (paths) **for this repo only** (104–147).
- ✔ `context_version` hashes every page's `(page_key, version)` (170–172).
- ✔ The same bundle reaches a developer's machine over `GET /api/runtime/context` (`hosted_client.get_runtime_context`, used by `run_inputs.load_run_inputs` and `native.py:62–72`).
- ✔ Claude Code: `native._run_inputs_output` (80–104) calls the **same** `render_run_inputs(… phase="plan-context")` and prints `repo_docs`, `repo_docs_pages`, `not_in_slots` (the overflow, whole; no reading pass), `context_version`, `context_manifest`.
- **Consequence for ADR 0261 §7:** a change inside `render_run_inputs`' repo-docs part, or to the bundle's `repo_docs` / `context_version`, changes `plan-context` output. To keep Claude Code byte-identical the choice must sit **outside** that shared render (or behind a phase switch that `plan-context` never takes), and the bundle's existing keys and `context_version` must not change. ✔ (structure verified; byte-diff not run — no code exists yet).
- ✔ `docs/help/local-setup-and-integration-qa.md:151` says plan-context gives "the same repo docs the hosted Design step reads". After ADR 0261 that sentence is false. ADR 0261 §7 keeps plan-context unchanged, so the **help sentence** must change (docs only).

### The "What this run read" panel
- ✔ Written: the manifest from `render_run_inputs` → `context.metadata["context_manifest"]` → `submission_body["context_manifest"]` (`plan_build.py:714`) → `plan_submissions.py:577` → the `feature_spec` packet's `payload_json.context_manifest` (`packet_types.py:101` allows it). The evidence step appends its own row (`plan_build.py:666–672`).
- ✔ **Only a packet carries the manifest.** A run that ends in clarifying questions (Format A) stores no packet, so nothing of its read is shown.
- ✔ Read: `Dossier.tsx` `runInputsManifest` (285–294) takes the newest `feature_spec` of the phase; `runInputsRowText` (307–348) writes the `repo_docs` row as "repo docs — N pages, C characters", and when trimmed "— kept X of Y in the prompt; the other P read in a separate pass" (343–345). Type: `types.ts:724–736` (`pass_chars?`). There is no `chosen`/`skipped` field.

### Model key and effort
- ✔ `config/config.example.json` `llm.agents.feature_planning`: DeepSeek v4p1-flash, `reasoning_effort` high, `max_tokens` 32000 (class A, ADR 0156/0160).
- ✔ `LLMClient.call(system_prompt, user_content)` (`models/client.py:109`) has **no per-call effort or token override**. Effort and ceiling are on the client's config (`reasoning_effort` 121, `max_tokens` 117).
- ✔ Precedent for a call pinned in code: `packet_shape_review.py:75–93` and `skill_compiler.py:79–83` pin model and `reasoning_effort` "low" (the config note says GLM's unset default once burned a 4000 ceiling on reasoning).
- **So "same model key, low effort" (ADR 0261 §3)** needs either a second client built from the `feature_planning` config with `reasoning_effort` low and its own `max_tokens`, or a new config key (K6, Ask First). Building the second client in `plan_build.py` (not in the agent) keeps N4. ✔ (structure); no model run.

## 1B. The repo-docs page model (the table of contents source)
- ✔ Page kinds and keys (`repo_docs.py`): `overview` (kind overview), **`entry-points`** (kind `entry_points` — the key uses a hyphen), `folders/<path>` (kind `folder`, `folder_path` set, `summary` set by the AI pass), `workflows/<slug>` (kind `workflow`, no summary), `contracts` and `contracts/<slug>` (kind `contracts`), `decisions` (kind decisions, the index) and `decisions/request-<8 chars>` (kind decisions, one per shipped request, `REQUEST_DECISION_PREFIX`, 201).
- ✔ Store: `repo_docs_pages` (migration `0068`): `id, tenant_id, repo_connection_id, page_key, kind, title, folder_path, summary, prior_summary, body_md, origin, content_hash, version, commit_sha, status, error, created_at, updated_at`, unique `(repo_connection_id, page_key)`. `list_repo_docs_pages` (no body) and `get_repo_docs_page` (body + links) exist in **both** `db_sqlite.py` (3997, 4007) and `db_postgres.py` (2914, 2925), every query filters `tenant_id`. `list_repo_docs_links` exists in both (`db.py:212/475`).
- ✔ Links (`repo_docs_links`): `page_key, line_no, target_kind (file|name|class|route), target_path, target_name, blob_sha, status`. A link to another page is `target_kind="name"` with `target_path = "repo-docs:<connection_id>/<page_key>"` (`CROSS_REPO_PREFIX`, `_page_link` 208). **"One link step out" can be computed from stored rows alone** — `list_repo_docs_links` + prefix parse. No column is missing.
- ✔ **But page→page links are rare and skewed (prod):** in personalAgent, 152 of 1,256 links are page links; all but 2 come from `decisions/request-8940eade`, which links to **every** page key it knew (6 links each). Several of its targets **no longer exist** (`workflows/gemini-processing`, `workflows/manual-sync-now`, … — today's workflow keys differ). Other page links: `contracts` → the other repo's `contracts` (1 each way), `decisions` → its request page. Folder and workflow pages link to **files**, not to pages.
- ✔ Brief → repos and blocks: the brief's `touches` is `{block_keys, seam_keys, repos, note}` (prod `baa206d2`: `block_keys` = `…personalagent--backend`, `…personalagent--android`; `repos` = `["Mikhil1990/personalAgent"]`). The bundle's `blocks[].realizations[].path` gives each block's folder (`backend`, `android`) — `run_inputs._touches_files` (106–139) already joins `touches.block_keys` to realization paths. **"Folder pages whose path matches the brief's blocks" is computable**: `folder_path == path or startswith(path + "/")`. The bundle must add `folder_path` (and `kind`, `summary`) to each page — today it does not carry them.
- ✔ Prod snapshot (2026-10-11), the only two connected repos (one org):

| Repo | Pages | Characters | Biggest page | Folder pages | Folder pages, empty summary |
|---|---|---|---|---|---|
| personalAgent (`e5f6cc06`) | 31 | 137,183 | 9,592 (`workflows/backend-api-tests`) | 19 | 1 (`android/gradle/wrapper`) |
| agentWhatsAppInterface (`8e67a085`) | 10 | 40,689 | 6,119 | 4 | 0 |

  By kind, personalAgent: folder 19 / 67,657 · workflow 7 / 48,745 · decisions 2 / 8,191 · contracts 1 / 7,738 · entry_points 1 / 3,659 · overview 1 / 1,193. **No workflow page has a summary** (all 10 across both repos).
- ✔ **The rule alone, for `baa206d2`:** always-included (`overview`, `contracts`, `entry-points`, `decisions`) = 12,703 characters; folder pages under `android/` or `backend/` = **17 pages, 55,000**; total **67,703** (75,781 if `decisions/request-*` pages count as "decisions"). The slot is 24,000. ADR 0261's estimate ("about 15 of 31 pages, about 40k") is low: block realizations are **top-level** folders, so a two-block brief matches 17 of 19 folder pages before the pick call even runs.
- ✔ Table of contents size: key + title + folder path + summary for all 41 pages of both repos = about 8,000 characters raw (about 11k with markup) — small next to the slot.
- ✔ Same frame for every repo: the kinds and key forms above are written by code for every repo (`build_code_pages`). What varies: folder names and depth (ticked paths get pages at any depth, ADR 0244), workflow slugs (model-named, ≤ `MAX_WORKFLOWS` 10), `contracts/<slug>` splits, whether `decisions` exists (only when the mirror holds decision records or a shipped request page exists).

## 1C. Where the reading pass is copied by another step
- ✔ `agent_core/evidence_page.py` imports only the constant `READING_PASS_CHUNK_CHARS` (16) for its batch size. `build_sources(bundle)` (40–49) reads **every brain section and every repo-docs page from the bundle itself** — not from the plan's slots. It does not depend on the plan holding the pages. It breaks only if the constant is renamed or moved. ADR 0261 §7 leaves the step as it is.
- ✔ No other caller of `_read_overflow`. `OVERFLOW` is also read by `native.py:101` (`not_in_slots`, Claude Code, unchanged).
- ✔ `MAX_CALL_CHARS = 60_000` in `repo_docs.py` is Understanding's own limit, not the reading pass.

## 1D. What breaks if this changes (impact)
- **map/** rows to edit in Mode B: `02-module-graph.md:64` (`run_inputs.py` row), `03-runtime-flows.md` (the level-2 flow at 124 and the R5a runtime-context read at 137), `04-data-contracts.md:2324` ("Run inputs and the context manifest" — the `repo_docs` row gains chosen/skipped), `05-surface-map.md:26` (`plan-context` — unchanged, but the row must say so) and `:188` (`GET /api/runtime/context` — only if the bundle gains fields), `01-feature-map.md:85` (Feature Planning reads).
- **Docs:** `docs/architecture/blocks/feature-planning.md:22–35` (names `_read_overflow` and 20,000), `docs/architecture/workflows/02-persona-work-cycle.md:49` (step 6, planning runs), `docs/help/local-setup-and-integration-qa.md:151` ("the same repo docs the hosted Design step reads" — false after this), the panel copy in `Dossier.tsx:343–345` (no `copy.ts` entry holds it — ✔ grep). `docs/status/backend-ui.md`: no line names the pass (✔ grep).
- **ADRs and the sentence affected:** 0247 §4 ("Everything a cap leaves out … repo-docs pages … is read whole, in 20,000-character parts") and its Consequence "about 7 on the SMS repo" — superseded in part by 0261 already. 0248 §3 ("Nothing past a cap is dropped") stays true for non-repo-docs inputs; §4's plan-context keys stay. 0238 VD8 (a failed read fails the run) — the pick call follows it. 0244 §7 — stands for Understanding (0261 §7). 0252 / 0259 — evidence step unchanged. 0258 §3 — restart re-runs `level-2` for repos with no spec and Design for the current signed Analysis spec; see 1F.
- **Guardrails:** K9 (planning prompt changes — in-code prompts; this spec is the ask). K6 only if a config key is added. K3 no new route if the choice rides an existing payload. K1: no seam is crossed if the pick call uses an injected `LLMClient` and the store uses existing `db.` functions; **a new table or column (migration 0073) is a data-contract change**, map row required, not a seam. A change to the `GET /api/runtime/context` bundle is a public contract (map 05:188) — additive keys only, as ADR 0248 did.
- **Tenancy:** ✔ every `repo_docs_*` query filters `tenant_id`; the bundle is built for `org_id`; the TOC therefore holds only the org's keys. A key from the pick reply or the plan's "need more" is safe when it is checked against the TOC's key set.

## 1E. Where the per-request choice could live
| Option | Migration | Both backends | Who writes / reads | Survives a questions-only run? | Notes |
|---|---|---|---|---|---|
| **A. Dossier meta** (`claims_json` meta via `merge_dossier_meta`, like `run_inputs_error`, `plan_build.py:119–134`), keyed by repo connection | none | existing helper, both | level-2 writes; Design and a level-2 re-run read; `GET /api/dossiers/{id}` returns it | yes | DB-direct only today (`_set_run_inputs_error` skips the PAT path); the hosted runs are DB-direct |
| **B. The packet's `context_manifest`** (`repo_docs` row gains `chosen`, `skipped`) | none | JSON payload | written on submit; Design reads it off `analysis_packet` it already holds | **no** — a Format A run stores no packet | the panel already reads it; ADR 0261 Consequences names this row |
| C. A new table `repo_docs_choices` | 0073 | both + `db.py` | new store functions (A7) | yes | most code; nothing needs its query power |
| D. The run record | none | — | not read by Design today | — | not a fit |
✔ Next free migration is `0073` (last `0072_section_code_checked_at.py`).
- Stale choice: the bundle carries each page's `version`/`content_hash`. A saved key whose page is gone or changed can be found by comparing.

## 1F. Edge cases found in the code
- **Several repos.** Every planning run is **one repo** (level-2 and Design each take one connection; `queue_design_after_analysis_sign` takes `repo_connection_ids[0]`). The bundle holds only that repo's pages. ADR 0261 §2 says the TOC lists "every page of every connected repo". Today no run sees another repo's pages; cross-repo page links exist only as `repo-docs:<other_connection>/<key>` (prod: `contracts` ↔ `contracts`). Showing other repos' pages needs the bundle (or a second read) to fetch them.
- **No repo docs yet.** ✔ `render_run_inputs` writes the row "none: not generated yet" and the run plans without them (no refusal).
- **Docs change between Analysis and Design.** A close or a re-read rewrites pages (`replace_repo_docs_pages`); keys can vanish (prod shows a request page linking to workflow keys that no longer exist).
- **Restart / recycle (ADR 0258).** ✔ Analysis restart re-queues `level-2` for repos with no spec (`_restart_plan`, 5913–5925); Design restart re-queues the Design run of the signed Analysis packet. A recycle replays the same argv. With option B, a level-2 re-run has no saved choice to start from.
- **Over the slot.** ✔ For `baa206d2` the rule alone is 67.7k against a 24k slot, so with today's slot the surplus pass would run on about 44k (3 calls) **every** run. Biggest single page 9,592 (fits any slot).
- **A bad key from the planner or the picker.** Not present today (no such field). Must be checked against the TOC key set (which is org-scoped).
- **Questions rounds.** A Format A reply stores no packet; the next round re-runs the whole read (`execute` → `_read_overflow`) from nothing.

## 1G. Lists

### (a) Open — only the owner can answer
1. **The slot for chosen pages.** The rule alone is ~68k on the live request; the slot is 24k. Raise the repo-docs slot (to what), or narrow the rule, or accept the surplus pass running every run?
2. **"Every connected repo" in the TOC.** Today a run sees one repo. Should the TOC list the other repos of the product (bundle grows, cross-repo keys), or only the run's own repo for now?
3. **Where the choice lives** — dossier meta (A, survives question rounds, no migration) vs packet manifest (B) vs new table (C).
4. **`decisions/request-*` pages and the link step.** A request page links to every page, so "one link step out" from it selects the whole repo. Exclude request pages as a link source? Always include them, or let the picker choose?
5. **What the owner sees** — the chosen/skipped lists in the "What this run read" panel only, or also on the request page outside a run; reasons shown or not.

### (b) Closable from an ADR or the evidence (proposed, to confirm in Phase 2)
- Pick call fails the run on error → ADR 0238 VD8 / ADR 0261 §3.
- One repeat at most → ADR 0261 §4.
- A bad or other-org key is refused by checking it against the TOC key set (org-scoped) → 1D tenancy.
- Model: a second client from the `feature_planning` config with `reasoning_effort` low, `max_tokens` 8000 (class-C low keys use 8000; ADR 0122 warns a small ceiling returns nothing) — no new config key → ADR 0261 §3 "same model key, low effort".
- Claude Code byte-identical: keep `render_run_inputs`' plan-context path and the bundle's existing keys and `context_version` unchanged → ADR 0261 §7, ADR 0248 §4.
- No repo docs: run with "none: not generated yet", no pick call → today's behaviour, ADR 0261 adds nothing.
- Evidence step: unchanged; keep the constant's name → ADR 0261 §7.
- A page is never cut: drop `_cap_items`' mid-page cut for repo docs → ADR 0261 §1.

### (c) Not verified, and why
- Real model behaviour of a pick call (none exists yet; no model run in Mode A).
- Postgres (no live Postgres here; parity checked by reading both files).
- The ADR's "about 15 of 31 pages" estimate — the snapshot contradicts it for the rule half; the pick half cannot be measured without a model.
- `plan-context` byte-identity — nothing to diff until Mode B.
- AppTraces for `baa206d2` (ADR 0261 already quotes them; not re-read).
