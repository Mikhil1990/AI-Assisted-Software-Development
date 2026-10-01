# Spec Plan: Understanding reads every ticked folder — full read with a skip check, docs folders, routes as seams, nested parts fold, Start fresh, code-backed name claims

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **U48** — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Governing ADRs:** [0244](../../../../decisions/0244-understanding-reads-every-ticked-folder-in-full-writes-routes-as-seams-and-folds-nested-parts.md)
(supersedes ADR 0159 §3; amends 0141 §1, 0142 §5, the 0231 folder-grain amendment, 0233 §1–§2, 0236 §2) ·
builds on [0231](../../../../decisions/0231-repo-docs-are-a-hosted-per-repo-document-set-about-the-code-separate-from-the-product-brain.md)–[0236](../../../../decisions/0236-a-brain-claim-is-checked-by-code-for-names-and-by-ai-citing-repo-docs-lines-for-where-and-how-flagged-signatures-return-on-the-next-understanding-run.md),
[0093](../../../../decisions/0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md) §1/§5,
[0159](../../../../decisions/0159-a-block-is-a-ticked-part-at-folder-grain-and-understand-product-writes-the-roster.md), [0122](../../../../decisions/0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md).
**Status:** `partial` · 2026-10-02 · unit U48 · decisions closed 2026-10-02 (read-back of request 05 #70–#88 ✓, #89); ready to schedule · four sessions A–D, session A first (`tasks/01` → `tasks/02`) · no migration, no new test · **session A built 2026-10-02, uncommitted** (`tasks/01` + `tasks/02`; scratch-verified on personalAgent/agentWhatsAppInterface checkouts). **Not verified:** VD13 (the hosted `map_built.endpoints`, waits for the owner's deploy of this code), the full `uv run pytest` (owner runs it, baseline 691), a real model's marks, Postgres. **Sessions B + C built 2026-10-02, uncommitted** (`tasks/03`, `tasks/04`, `tasks/05`, one widened run, statements #96–#98; scratch-verified with a stub model on a `git archive` copy of personalAgent; **no test of any kind was run**, owner's instruction). **Not verified (B + C):** VD13 (the deployed code has not yet re-indexed personalAgent: `endpoints` 0 in a snapshot from before the deploy — needs a Settings Re-read), the hosted run time against the 1800 s job limit (about 24 calls per full read of personalAgent), a real model's skip marks and descriptions, `tests/test_repo_docs_storable.py`, the two `tasks/05` tests, the full pytest, Postgres, the owner's A12 demo. Note: 19 folders sit under personalAgent's labelled paths (the task file's 22 includes 3 unticked). **Session D built 2026-10-02, uncommitted** (`tasks/06` — fold hint, Add caller, Start fresh; `tasks/07` — map rows 01/03/04/05, workflow rows 2.11/4.5, help copy, VD10 note; no migration, no new test, **no test of any kind run**, statement #100). `tasks/06` criteria 1–6 verified on a local stack (Playwright, real `uvicorn`, hash dump before/after `--fresh`, `npm run build` exit 0). **All seven task files are now built; the spec stays `partial` — not verified:** VD13 (a Settings Re-read of personalAgent on the deployed code, then `agent-cli proddb` → `map_built.endpoints` ≥ 4), the owner's A12 demo on app.vyomgrid.com (waits for a deploy the owner asks for), the full `uv run pytest` (owner, baseline 691) and the targeted tests, a real model's skip marks/descriptions, Postgres (`clear_product_roster` and `replace_unknown` written for both backends, no live run), the hosted run time against the 1800 s job limit, a Start fresh that reads a real repo. Flips to `built` when the demo and the full run are recorded
**Request:** [05-product-brain-and-repo-docs-from-code](../../../requests/05-product-brain-and-repo-docs-from-code/request.md)

This spec moves request 05's scenario where the 2026-10-01 personalAgent run showed it falling short:
*"I connect a repo and open its repo docs and see what each part of the code does, each line linked to the file it
came from. When the brain is drafted, anything the code doesn't back is flagged before I sign."* — today most of a
ticked folder is never read, a docs folder says "not described yet", and ~11 of 16 "not found" flags were false
and sent unchanged signatures back.

The contract is request 05's [contract.md](../../../requests/05-product-brain-and-repo-docs-from-code/contract.md)
§ U48. Nothing here re-decides ADR 0244.

---

## Start here

| Session | Task files | Migration | What it leaves working |
|---|---|---|---|
| **A** | [`tasks/01`](tasks/01-route-fixes-and-the-model-setting.md) → [`tasks/02`](tasks/02-name-claims-searched-in-code.md) | none | routes carry their handler file; the route matcher reads only route links; `repo_docs`/`brain_claims` on high effort; an unlinked name is searched for in code; B3's evidence recorded |
| **B** | [`tasks/03`](tasks/03-docs-folders-are-read.md) → [`tasks/04`](tasks/04-ticked-folders-read-in-full.md) | none | docs folders described and linked; ticked folders read in full after the skip check, every skip shown, marks stable |
| **C** | [`tasks/05`](tasks/05-nested-parts-fold-and-routes-become-seams.md) | none | a nested label folds; every route is a seam with an `unknown` consumer row |
| **D** | [`tasks/06`](tasks/06-the-product-page-controls.md) → [`tasks/07`](tasks/07-docs-map-and-the-owner-demo.md) | none | parts-tree hint, "folded into" marker, confirm-caller dropdown, Start fresh; map/help/workflow docs; the owner's demo |

**2026-10-02 owner rulings (request 05 statements #96–#97):** the next run takes B and C together — tasks/03 → 04 → 05 — and the run after takes tasks/06 → 07 (session D). Order stays strict; each task's criteria are verified in full, and its log entry written, before the next starts; a run stops at the last fully verified task boundary. This widens the grouping below for the 03–05 run only.

Order is strict: A → B → C → D. B's full read produces the deep pages and route links C's seams read; D's
controls need C's seams and fold rule.

**Test baseline:** 691 (CLAUDE.md §8). No new test (K7 — none approved for this unit). The owner has said tests
run only at the end (memory "tests only at end"); each session runs only the targeted existing tests its task
names, and the full `uv run pytest` is run once by the owner. Record who ran what.
**Deploy:** never without the owner's ask (K8). **Postgres:** every store change lands on both backends; a live
Postgres run is the owner's own harness (as spec 84 VD21).
**Lands after** phase-b/84, /85, /86 (all code present, uncommitted or committed on `main`).

---

## Problem

From the 2026-10-01 investigation (request 05 statement #70; findings F1–F8 in the
[agent-context ledger](../../../../status/agent-context.md) entry of 2026-10-02):

1. **F1 duplicate android part.** Labels `android` (frontend) and `android/app` (other) each become a block;
   `sync_roster_from_parts` (`agent_core/agents/product_import.py:143`) has no nesting rule.
2. **F2 empty docs pages.** The pass reads only `READ_SUFFIXES` + build files (`agent_core/repo_docs.py:37`); a
   folder with none is skipped (`:752-761`), so `folders/docs` = "not described yet" and the block purpose is
   the template (`product_import.py:137`).
3. **F3 false not-found.** Routes: the projector reads only the Route node's own empty `file_path`
   (`agent_core/context/codebase_map_project.py:296-307`), so route links are `unverified`; the matcher's
   entry-points fallback credits a caller's line (`agent_core/brain_claims.py:226-238`). Config values and doc
   paths have no link at all.
4. **F4 re-sign-off of identical text** — the one-time re-check (spec 85 VD9) returned signatures on the false
   flags.
5. **F6 no seams** — ADR 0159 §3.
6. **F8 skipped reading** — 12 files/page, 8,000 chars/file, depth-2 pages, 40 folders, 150k chars/repo
   (spec 84 VD9); `.md`/`.xml`/`.yml`/`.toml` never opened.

---

## Decisions Required Before Implementation

All closed 2026-10-02. Each row names where it landed.

| # | Decision | Closed by |
|---|---|---|
| ~~1~~ | ~~What happens to a folder of written docs~~ | ~~#73 → ADR 0244 §2 → VD3~~ |
| ~~2~~ | ~~Does understanding write seams~~ | ~~#74 → ADR 0244 §3 → VD6~~ |
| ~~3~~ | ~~How much of a ticked folder is read~~ | ~~#75–#77 → ADR 0244 §1 → VD4~~ |
| ~~4~~ | ~~Nested labels~~ | ~~#75 (D4) → ADR 0244 §4 → VD5~~ |
| ~~5~~ | ~~A name the repo docs never link~~ | ~~#79 → ADR 0244 §6 → VD8~~ |
| ~~6~~ | ~~Where the build lands~~ | ~~#80 → this spec, unit U48~~ |
| ~~7~~ | ~~Kind for role "other"~~ | ~~#82 → VD11~~ |
| ~~8~~ | ~~How a person confirms a caller~~ | ~~#83 → ADR 0244 §3 → VD7~~ |
| ~~9~~ | ~~What happens to a part that is now folded~~ | ~~#84–#85 → ADR 0244 §5 → VD9, VD10~~ |
| ~~10~~ | ~~Model for the skip check; model effort~~ | ~~#86–#88 → ADR 0244 §7 → VD12~~ |
| ~~11~~ | ~~B1/B2 route bugs, B3 evidence~~ | ~~agreed as bug fixes (brief §2, #71) → VD1, VD2, VD13~~ |

---

## Verified Decisions

**VD1 — a route's handler file (B1).** `codebase_map_project.py`'s route projection: when a `Route` node's
`file_path` is empty, take the `file_path` of a `Function`/`Method` node with any edge into that Route (cbm
0.10.8 writes `CALLS`), excluding test paths (the projector's existing mappable/test rule); several candidates →
the non-test one with the shortest path, then alphabetical. A Route with no such node keeps `handler_file: ""`
and its link stays `unverified` (unchanged). One extra Cypher query, no change to the map's shape.

**VD2 — the route matcher (B2).** `brain_claims._route_links` accepts **only** verified `route` links; the
entry-points-line fallback is removed. Links of a connection whose repo name (the last segment of `remote_url`)
or one of whose part `block_key`s appears in the claim's `quote` or `unit_key` are tried first; if that
connection has none, any connection's verified route link backs the claim, and the mark's reason names the repo
it was found in. A route link's `target_name` is written as `"<METHOD> <path>"` (VD6 needs the method);
`_route_links` compares `_route_key` of the path part, so a legacy link without a method still matches.

**VD3 — docs folders (D1).** In the folder pass, a folder (at the depths VD4 defines) whose direct files include
no `READ_SUFFIXES`/build file but some `.md .mdx .txt .rst` file is no longer skipped: those files are read (from
the clone; same text as the mirror) and the page gets its "what it does" line and one line per file, each with a
`file` link. A name claim whose target contains `/` or ends in a file extension is found by a verified `file`
link with `target_path` equal to it. `file` links to non-code files are resolved and link-checked against the
clone's blob list (`ctx.blobs`), not the code map. The page's `## Files` list includes them. `part_summary`
(spec 84 VD14) then gives the docs part a real purpose. `assert_storable` runs on every body as today.

**VD4 — ticked folders read in full, after the skip check (D3).**
1. *Which folders.* The ticked set = every labelled path of this connection in the parts answer (after VD5's
   fold the outer path covers the inner). Every folder under a ticked path that directly holds a non-never-open
   file gets a `folders/<path>` page, at any depth. Folders outside the ticked set keep spec 84 VD9 exactly
   (depth ≤ 2, ≤ 40 calls, 12 files, 8,000 chars, 150k budget — the budget counts only unticked reads).
2. *The listing.* All files under ticked paths, minus the VD4 never-open list (spec 84) and files over 1 MiB,
   each with its byte size. A file over 1 MiB is listed on its page as "not read: over 1 MiB" (never silent).
3. *The skip check.* One call per repo on key `repo_docs` (VD12), prompt `agent_core/prompts/repo_docs/skip_check.md`
   (new): input = each offered file's path, size and first 20 lines; output JSON
   `{"skip": [{"path", "reason"}]}`, instructed to list only clearly useless files (lockfiles, generated output,
   vendored copies, binary-like data, minified bundles). More offered files than fit one call's input → several
   calls of ≤ 400 files each. Code accepts a skip only for a path it offered with a non-empty reason; anything
   else is read. `LLMEmptyContentError`, an empty reply, unparseable JSON or a raised call → **no skips for the
   offered files** (all read) and the job output says "skip check failed for <repo>: <reason> — every file read".
4. *Stable marks.* Each skipped file is stored as a `file` link (with its `blob_sha`) on a page line
   `- Skipped: <path> — <reason>`. Next run, a file whose blob equals the stored skip link's `blob_sha` stays
   skipped, and a file whose blob equals a stored read link's `blob_sha` stays read; only new or changed files
   are offered. A full write (first read, Start fresh) offers every file.
5. *Full read, split, never cut.* Every non-skipped file is read whole. A folder's files are packed in path
   order into calls of ≤ 60,000 characters; a single file over 60,000 characters is sent in consecutive
   "part i of n" slices across calls. A folder needing more than one call gets one more call that writes the
   folder's "what it does" line from the per-call summaries (our text only). Each call's `max_tokens` is the
   key's ceiling (VD12); a cut-off reply raises (ADR 0122) and fails the repo's write (spec 84 VD11, one
   transaction — no half-written set).
   - **Amended 2026-10-02 (follow-up session brief, stream agent-context).** A ticked folder page that has
     ticked subfolders writes its "What it does" line for the **whole subtree**: one summary call
     (`folder_summary`) given the folder's own summary (or its per-call notes) plus each direct subfolder
     page's summary. Folder pages are therefore read **deepest-first**. "What each file owns", `## Files` and
     the skip lines stay about the folder's own direct files; a folder with no subfolders, and unticked folders
     (spec 84 VD9), are unchanged. Reason: `android/` directly holds only Gradle files, so the part's purpose
     (`part_summary`, spec 84 VD14) read as build config. **Accepted staleness:** a partial rewrite
     (`only_pages`, spec 86 / ADR 0235) or an unchanged-folder keep never rewrites ancestors because a child
     changed; they are re-summarised on the next full write of that folder. The summary is our own text
     (`assert_storable`, ADR 0232); the call input is summaries only; a cut-off reply raises (ADR 0122).
6. *Page size.* A ticked folder page has no ~120-line target (ADR 0231 amendment, amended by 0244 §1); it lists
   every file.
7. *Ordering with spec 86.* `only_pages` and stale rewrites use the same rules for a page under a ticked path;
   stored skip marks for pages not being rewritten are passed through unchanged.
8. *When the click rewrites.* `onboarding_state.steps.repo_docs.read_rules` is set to `2` on every full write,
   with `ticked_paths` (sorted). `_reread_repos_needing_docs` also full-writes a connection whose `read_rules`
   is absent or < 2, or whose stored `ticked_paths` differ from the current ones — as spec 84 VD12's zero-page
   rule does. No column, no migration.

**VD5 — nested labels fold (D4).** In `sync_roster_from_parts`, within one connection, a part whose path has a
labelled proper ancestor (segment-wise; the repo root `""`/`.` is an ancestor of everything) writes no block and
no realization; it is reported in the result as `folded: [{path, into}]`. The outermost labelled ancestor's block
is written as today (its kind from its own role, its purpose by spec 84 VD14). The parts answer is not edited.

**VD6 — routes become seams (D2).** After blocks, `sync_roster_from_parts` reads each connection's verified
`route` links (VD2's `"<METHOD> <path>"`; a legacy link without a method is skipped and counted in
`seams_skipped`). Provider = the block of the (outermost) ticked part whose path is the longest segment-wise
prefix of the link's `target_path`; none → no seam, named in `seams_skipped` and the job output. Seam:
`seam_key = f"{provider_block_key}:{METHOD}:{path}"`, `contract_kind "http"`, `identifier "<METHOD> <path>"`,
`describing_section` as `import-product` writes it. If absent, one consumer row
`consumer_block_key = "unknown"`, `evidence "unknown"` (`UNKNOWN_CONSUMER_KEY`, `product_import.py:52`) — but
never added when the seam already has a `declared`/`derived` consumer. Existing seams are upserted only when
changed; a seam whose stored provider differs is left and reported (ADR 0159 §4 posture). Nothing is deleted on
the normal button.

**VD7 — confirm a caller (D2).** Product → Connections (`agent_monitoring/frontend/src/pages/product/connections.tsx`):
for an admin, each seam showing "unknown consumers — human check" gets a dropdown of the product's other blocks
and an "Add caller" button calling the existing `POST /api/products/{id}/seams/{seam_key}/consumers` with
`evidence: "declared"`. On success the `unknown` row is removed for that seam through the existing
`delete_seam_consumer` store function — the route is extended to do so when `evidence` is `declared` and an
`unknown` row exists, in the same transaction (the "never zero rows" rule holds: the declared row replaces it).
Non-admins see no control. No new route.

**VD8 — unlinked names searched in code (Q1 → A).** In `check_brain_claims`, after the existing marks: for each
`name` claim marked `not_found` (not the "named in your repo docs, not linked" `not_checked` of spec 85 VD3's
note), each of the product's connections is cloned once per run with `per_run_checkout`
(`agent_core/cli/_clone.py:327`, default-branch HEAD, 24h cache ADR 0193) and searched for
`\b<re.escape(name)>\b` (case-sensitive) in every file except: the VD4 never-open list, files over 1 MiB, files
with a NUL byte in their first 8 KiB, `.git/`, and `.md .mdx .txt .rst`. First hit (sorted by path) → `found`
with reason `text match in <repo>/<path>:<line>` and no link row (the reason carries the location). No hit in any
connection → stays `not_found`. A clone failure → the claim becomes `not_checked` with reason
`code search failed for <repo>: <error>` (never found, never silently not_found) and the job exits 1 as spec 85
does for a failed check. Clones are only made when at least one claim needs the search.
  - **Amended 2026-10-02 (follow-up, owner #102).** The search also runs for a `name` claim marked
    `not_checked` "named in your repo docs, not linked to code" (spec 85 VD3's note): a hit → `found`
    (`text match in <repo>/<path>:<line>`); no hit in any connection → `not_found` ("no verified link in the
    repo docs and not found in code"); a clone failure → stays `not_checked` with the `code search failed`
    reason and the job exits 1. The exclusions above are unchanged — markdown never counts as code — which is
    what keeps a plan-only name such as `GoogleWorkspaceProvider` `not_found` now that docs folders are read (VD3).

**VD9 — two buttons.** Product keeps **Re-run understanding** (unchanged). A second admin-only **Start fresh**
button calls `POST /api/products/{id}/understand` with body `{"fresh": true}`. Without `"confirm": true` the route
enqueues nothing and returns `200 {"needs_confirm": true, "edited_descriptions": n, "declared_callers": m,
"parts": k}`; the SPA shows a confirm box naming those counts; confirming re-posts with `"confirm": true`, which
enqueues `agent-cli understand-product --org-id … --product-id … --fresh`. `edited_descriptions` counts blocks
whose `purpose` is not in VD14's three "ours" values; `declared_callers` counts `seam_consumers` rows with
`evidence = 'declared'`.

**VD10 — what Start fresh does.** `cmd_understand_product --fresh`: (1) one store call
`clear_product_roster(product_id)` on both backends, one transaction, tenant-scoped, deleting the product's
`seam_consumers`, `product_seams`, `block_realizations`, `product_blocks`; (2) full-writes every connection's repo
docs (`cmd_onboard_repo(trigger="reread", reindex=True, write_all_repo_docs=True)`, skip marks re-offered); (3)
the normal `run_understanding(..., "cross_repo")` and `check_brain_claims`. It never touches `baseline_sections`,
their versions, `approvals`, `section_claim_checks`, the parts answer, `doc_mirror_files`, or `decisions/request-*`
pages (the spec 86 VD8 pass-through). A failed repo read after step 1 leaves the roster empty for that repo's
parts until the next run — the job exits 1 naming it (loud, ADR 0039).
*Note 2026-10-02 (built, `tasks/06`):* the normal understanding step that follows rebuilds the blocks from the parts answer even when a repo could not be read, so the roster is not left empty — only that repo's route seams (and the page descriptions) wait for its next successful read. The job still exits 1 naming the repo.

**VD11 — role "other" stays `service`.** `_ROLE_TO_KIND` (`product_import.py:38-47`) and `PRODUCT_BLOCK_KINDS`
(`agent_monitoring/api/_helpers.py:787`) are unchanged.

**VD12 — model setting.** The skip check uses agent key `repo_docs`. In `config/local.json` and
`config/config.example.json` together, `repo_docs` and `brain_claims` become `reasoning_effort "high"`,
`max_tokens 32000` (the `baseline_deriver` row); the model `glm-5p3-flash` is unchanged, so both stay class B in
the ADR 0116 table (K6 approved, #88). The hosted App Service config is updated by the owner's deploy (K8).

**VD13 — B3, why the hosted index found 0 routes.** An evidence step, not a code change: after session A's code is
deployed (owner's ask), record the hosted `codebase-memory-mcp --version`, then a Settings Re-read of
personalAgent and `onboarding_state.steps.map_built.endpoints` (via `agent-cli proddb`). Expected ≥ 4. If still 0,
stop and report to the owner with the version and the Route-node count — do not patch around it.

**VD14 — no migration, no new test, no new route.** New state rides on `onboarding_state` JSON (VD4.8) and
`repo_docs_links` rows (VD4.4); `clear_product_roster` is a store function, not a schema change.

---

## Existing System Fit

- **Reused:**
  - `write_repo_docs_pages` / `run_repo_docs_step` / `select_files` (`agent_core/repo_docs.py:829`, `:885`, `:619`)
  - `assert_storable`
  - `part_summary`
  - `_reread_repos_needing_docs` (`agent_core/cli/onboard.py:987`)
  - `sync_roster_from_parts` / `propose_seams` (`product_import.py:143`, `:92`)
  - `UNKNOWN_CONSUMER_KEY`
  - `per_run_checkout`
  - the consumers route (`agent_monitoring/api/_app.py:3184-3212`)
  - `delete_seam_consumer` / `delete_product_*` (`agent_monitoring/db_sqlite.py:4244`, `:4168`, `:4094`)
  - `api_understand_product` (`_app.py:3429`)
  - `PartsTree.hasLabelledDescendant` (`PartsTree.tsx:207`)
- **New:**
  - the skip-check prompt
  - `clear_product_roster` (both backends)
  - the `--fresh` flag
  - the Start fresh button and confirm box
  - the confirm-caller dropdown
  - the "folded into" marker and the parts-tree hint

---

## Blast radius — other workflows (checked 2026-10-02)

| Workflow | Changes? | How it keeps working |
|---|---|---|
| a. Connect a repo / first read | yes: VD1, VD3, VD4 on the first read | same one-transaction write; more calls |
| b. Re-run understanding | yes: may full-write repos with `read_rules` < 2 (VD4.8); the claim check clones for VD8 | order unchanged: re-read → cross_repo → claim check |
| c. Push / Settings Re-read | no | link check only (spec 84 VD10); skip links are checked like any `file` link |
| d. Shipped close (`only_pages`, spec 86) | rules only | VD4.7 passes stored skip marks through; `decisions/request-*` untouched |
| e. `import-product` | no | its repo-grain seam keys differ from VD6's part-grain keys |
| f. Section drafting / digests | yes, **once** | new purposes, seams and the folded block change §01/§03/§05/§12 inputs → one redraft and one return of their signatures through the stale path (ADR 0039; spec 84 Review Note 1 precedent). Told to the owner in the demo and help |
| g. `return_flagged_signatures` | no code change | the next row has fewer flags; a signature returns only for a newly flagged claim (spec 85 VD9 note) |
| h. Parts tree | yes: VD5 hint, copy | labels still stored as typed |
| i. Delete a repo connection | no | pages/links (incl. skip links) cascade; blocks/seams left as today (existing gap; Start fresh clears) |
| j. plan-context / design reading repo docs (phase-b/87) | no code change | more and deeper pages to read |
| k. Budgets (ADR 0122) | yes | every call ≤ 60,000 chars input, 32000-token ceiling, cut-off raises; skip-check failure reads everything |
| l. Cost | more calls, accepted (#87) | personalAgent ticked parts: ~22 folders with files (android 13, backend 7, docs 1, deploy 1), ~68 files → ~10 page calls more than today + 1 skip check + splits; agentWhatsAppInterface ~6 pages + 1 skip check. Estimates from the local checkouts, not measured |

---

## Review Notes — regressions that pass a naive reading of the criteria

1. **"Every folder has a page" while skips are silent.** A page set can be complete and still hide skipped
   files. Check: every skipped and every over-1-MiB file appears on its page with a reason.
2. **Seams written with zero consumer rows.** A seam with no consumer reads as "no consumers" (ADR 0093 §5).
   Check: every VD6 seam has ≥ 1 consumer row.
3. **A failed skip check that skips.** A stub returning garbage, empty or cut-off must produce zero skips and
   every file read. Check it with a stub, not only the happy path.
4. **A re-run flipping marks.** Two runs with no file change must produce identical skip lists and page hashes
   for ticked folders (the model is non-deterministic; VD4.4 makes it irrelevant for unchanged files).
5. **A markdown hit making a plan-only name found.** `GoogleWorkspaceProvider` appears in personalAgent's
   markdown plans only; it must stay `not_found`.
6. **Removing the entry-points fallback hides a real route.** After B1 the backend's routes have verified route
   links; `/v1/ask` must be found through a route link, not a line.
7. **The redraft is once, not every run.** The first run after deploy returns §01/§03/§05/§12 signatures once;
   a second run with no change must open no new card.
8. **Start fresh deleting what it must not.** `baseline_sections`, `approvals`, `section_claim_checks` and
   `decisions/request-*` pages must be byte-identical before/after.
9. **The normal button deleting anything.** Re-run understanding must leave the folded `android-app` block in
   place on an existing product.
10. **"Read in full" by raising caps.** A build that sets `MAX_FILES_PER_PAGE = 1000` and `MAX_CHARS_PER_FILE`
    huge passes "no file cut" while sending one giant call that truncates. Check: no call exceeds 60,000 input
    characters.
11. **A cut file reported as read.** A file over 60,000 characters must be sent as all its slices.
12. **The stored body storing source.** Reading more must not store more: `assert_storable` still runs on every
    body; a folder page lists files and our lines, never file content.

---

## Boundaries and deferrals (recorded, not decided here)

- Deleting a repo connection still leaves its blocks and seams (existing gap).
- Consumers are never inferred, from any repo.
- A Route with no handler function in the graph stays unverified.
- Hosted cbm version drift is VD13's evidence, not a fix.

---

## Contract coverage

Request 05 contract § U48 rows C1–C12 and acceptance rows A1–A12 map to: A1–A3 `tasks/01`, A4 `tasks/02`,
A5 `tasks/03`, A6–A7 `tasks/04`, A8–A9 `tasks/05`, A10–A11 `tasks/06`, A12 `tasks/07` (demo).

---

## Constitutional Alignment — contradiction check (2026-10-02)

| Decision | ADR / VD touched | Supersedes / narrows / extends | How |
|---|---|---|---|
| D1 (VD3) | ADR 0233 §1; spec 84 VD2, VD9 suffix list | extends | `.md` links checked against the clone blob list; ADR 0232 §2 storage unchanged; ADR 0231 §2 respected (no brain facts restated) |
| D3 (VD4) | ADR 0141 §1, 0142 §5 / spec 42 VD10 copy; 0233 §2; 0231 folder-grain amendment; spec 84 VD9 | amends | labels set read depth, never whether the repo is read; caps replaced by per-call splitting (ADR 0122 kept); skips shown (0158 §1); not 0158 §2/0161 brain selection — reasons in ADR 0244 §1 |
| D2 (VD6, VD7) | ADR 0159 §3 + Rejected item | supersedes | premise gone (0232/0233); ADR 0093 §1 one provider, §5 `unknown` row kept; part-grain keys don't collide with `import-product` |
| D4 (VD5) | ADR 0159 §1; `PartsTree.tsx:203` | narrows | one block per outermost ticked part; spec 84 VD14 untouched |
| Start fresh (VD9, VD10) | ADR 0159 §4; spec 84 VD14; ADR 0047/0035; spec 86 VD8 | narrows (this button only) | discards roster edits only on an explicit confirmed click; sections, signatures, approvals and close pages kept |
| Q1-A (VD8) | ADR 0236 §2, 0234 §1, spec 85 VD3; ADR 0015/0149/0193 | amends | second evidence source after links; code decides; per-run clone; nothing stored but the reason |
| B1 (VD1), B2 (VD2) | ADR 0233 §1, 0236 §2; spec 85 VD3 route rule | narrows | fallback removed; named repo first |
| VD12 | spec 84 VD9 config row, Review Note 9; ADR 0116 | config only (K6 approved) | model unchanged → class B unchanged |

Guardrails: K1 (seam → ADR 0244), K6 (config, #88), K7 (no test), K8 (no deploy/commit), N2 (no CLI re-index),
N17 (this session wrote no code).
