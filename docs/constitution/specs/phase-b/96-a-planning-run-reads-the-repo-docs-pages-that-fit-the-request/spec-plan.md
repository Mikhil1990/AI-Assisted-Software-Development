# Spec Plan: A planning run reads the repo-docs pages that fit the request, whole, chosen from a table of contents

**Phase:** B (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** **U53** — [unit-catalog.md](../../../../roadmap/unit-catalog.md).
**Governing ADRs:** [0261](../../../../decisions/0261-a-planning-run-reads-the-repo-docs-pages-that-fit-the-request-whole-chosen-from-a-table-of-contents.md) (all seven decisions) ·
[0238](../../../../decisions/0238-every-planning-run-reads-the-runtime-context-bundle-which-gains-repo-docs-session-digests-answers-and-learnings.md) VD8 (a failed read fails the run) ·
[0247](../../../../decisions/0247-design-reads-the-gate-conditions-and-the-repos-build-commands-writes-its-own-risks-and-reads-what-the-caps-leave-out.md) §4 (superseded for repo-docs pages by 0261) ·
[0248](../../../../decisions/0248-the-ais-pick-and-a-typed-delegation-are-kept-nothing-past-a-cap-is-dropped-and-claude-code-planning-gets-the-design-runs-inputs.md) §4 (`plan-context` unchanged) ·
[0122](../../../../decisions/0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md) (a small ceiling returns nothing) ·
[0077](../../../../decisions/0077-one-product-profile-per-org-auto-provisioned-org-is-the-product-boundary.md) (one product per org).
**Status:** `partial` · 2026-10-12 · unit U53 · decisions closed 2026-10-11 (read-back ✓ 2026-10-11) · all three sessions built (A + B committed in `506bf31`; C — `tasks/03`, the panel, help, block doc, workflow 02 and map rows — uncommitted) · one migration (`0073`) · no new test. **Open:** the owner's demo (`tasks/03` criterion 7, waits for a deploy the owner asks for). **Not verified:** a real model's pick, Postgres, a hosted run, the full `uv run pytest` (owner runs it; baseline 691). Flips to `built` when the owner has seen criterion 7 and the full run is recorded
**Request:** none — the ADR 0209 §1 exception (ADR 0261).
**Stream:** `agent-context`.
**Evidence:** [evidence.md](evidence.md) (code at `2920ff4`, prod snapshot 2026-10-11).

---

## Start here

| Session | Task files | Migration | What it leaves working |
|---|---|---|---|
| **A** | [`tasks/01`](tasks/01-the-choice-table-and-the-table-of-contents-in-the-bundle.md) | `0073` (one table) | the `repo_docs_choices` table on both backends; the bundle carries `repo_docs_toc` for every repo of the product; `plan-context` byte-identical |
| **B** | [`tasks/02`](tasks/02-the-run-chooses-reads-whole-and-saves-the-choice.md) | none | level-2, Design and a local `plan` choose pages by rule + one pick call, read them whole in a 100,000-character slot, fetch once more on request, save the choice, and write it to the manifest |
| **C** | [`tasks/03`](tasks/03-the-panel-the-help-and-the-map.md) | none | the "What this run read" panel lists chosen pages with reasons and skipped pages; help, block doc, workflow and map rows reconciled |

Order is strict: A → B → C. Each task file's criteria are verified in full before the next starts.
**Test baseline:** 691 (CLAUDE.md §8). No new test (K7).

---

## Problem

A planning run reads every repo-docs page. The loader keeps 24,000 characters, cuts the page that crosses the cap, and
sends the rest to a reading pass: one model call per 20,000 characters, notes with no size limit
(`agent_core/agents/feature_planning.py:988-1016`, `agent_core/cli/run_inputs.py:329-352`). On request `baa206d2`
this was 6–7 reading calls per run, three times per feature (ADR 0261 Problem).

---

## Goal and non-goals

**Goal.** Level-2, Design and a local `agent-cli plan` read only the repo-docs pages that fit the request, each page
whole, chosen by a fixed rule plus one small pick call, from a table of contents of every repo of the product. The
choice is saved once per request and repo and is shown to the owner.

**Non-goals (ADR 0261 §7).** Understanding and the close-time repo-docs update keep reading in full. Claude Code
`plan-context` and `context` do not change. The evidence step (`agent_core/evidence_page.py`) does not change. The
"split, never cut" rule for the brief, answers, learnings, digests, build-command pages and the repo profile does not
change. No replay test is a gate (owner, 2026-10-11): the next real feature cycle is the test.

---

## Decisions Required Before Implementation

All closed 2026-10-11.

| # | Decision | Closed by |
|---|---|---|
| ~~1~~ | ~~Slot size for chosen pages~~ | ~~owner Q1 "A" → VD5~~ |
| ~~2~~ | ~~Which repos the table of contents lists~~ | ~~owner Q2 "A" → VD2~~ |
| ~~3~~ | ~~Where the choice is stored~~ | ~~owner Q3 "A" → VD9~~ |
| ~~4~~ | ~~`decisions/request-*` pages and the link step~~ | ~~owner Q4 "A" → VD3~~ |
| ~~5~~ | ~~What the owner sees~~ | ~~owner Q5 "A" → VD12~~ |
| ~~6–15~~ | ~~Key form, TOC line, pick contract, fetch-one-more, fill order and surplus, no docs, re-runs, Claude Code, new ADR, sessions~~ | ~~owner "A" on the proposal table → VD1, VD4, VD6–VD8, VD10, VD11, VD13–VD15~~ |

---

## Verified Decisions

**VD1 — page key form.** Inside a planning run every page is named `<repo>:<page_key>`, where `<repo>` is
`git_credentials.repo_full_name_from_url(remote_url)` (for example `Mikhil1990/personalAgent:folders/backend`). The
table of contents, the pick reply, the `## Pages still needed` heading, the saved row and the manifest all use this
form. Stored `repo_docs_pages.page_key` does not change.

**VD2 — the table of contents covers every repo of the product.** Today there is one product per org (ADR 0077), so
the repos are `db.list_repo_connections(conn, org_id)` — every connection with at least one repo-docs page. The
table of contents is grouped by repo, the run's own repo first, then the others by repo name.

**VD3 — the rule (ADR 0261 §3, first half).** In this order, with no duplicates:
1. **Fixed pages** of the run's own repo and of every repo named in the brief's `touches.repos`: `overview`,
   `entry-points`, `contracts` and every `contracts/<slug>`, and the `decisions` index. A `decisions/request-*` page
   is **never** fixed.
2. **Block folder pages:** for each `touches.block_keys` entry, its realization paths in any repo of the product
   (`block_realizations`); a `folder` page of that repo is chosen when `folder_path == path` or
   `folder_path.startswith(path + "/")`.
3. **One link step:** for every page chosen in 1–2, its stored page links (`repo_docs_links` rows whose
   `target_path` starts with `repo-docs:`) add the target page **when it exists**. The step never starts from, and
   never adds, a `decisions/request-*` page. It does not repeat from the pages it adds.
Each chosen page carries a reason: `fixed`, `block`, or `link`.

**VD4 — the table of contents line (ADR 0261 §2).** One line per page:
`- \`<repo>:<page_key>\` — <kind> — <title> — <folder_path or "-"> — <summary or "(no summary)">`. Lines of pages
the rule chose end with ` [chosen: <reason>]`. No size limit. The manifest records the table's characters (VD12).

**VD5 — the slot for chosen pages is 100,000 characters** (owner Q1), counted on page bodies, the same way
`CAPS["repo_docs"]` counts today. It holds every chosen page, including pages fetched by VD7. The 24,000 cap stays
in `CAPS` for `plan-context` only (VD13).

**VD6 — the pick call (ADR 0261 §3, second half).**
- Runs only when the run has no saved row (VD10) and the table of contents has at least one page.
- Input: the feature request, the rendered brief, and the table of contents with the rule's marks.
- Instruction: return JSON `{"add": [keys], "remove": [keys]}`, keys only; add a page **when in doubt**; `remove`
  may name only pages chosen by `block` or `link`, never `fixed`.
- Client: built in `plan_build.py` from `load_config(repo_root, agent="feature_planning")` with
  `reasoning_effort="low"` and `max_tokens=8000` (a copy of the config; no new config key, no K6 change). Injected
  into `FeaturePlanningAgent` beside the plan client (N4 holds).
- Failure fails the run (ADR 0238 VD8), with no retry beyond the client's own: an empty reply, a reply that is not
  that JSON shape, a `remove` naming a `fixed` page, or **any key not in the table of contents**. The run's error
  text is `"Choosing repo-docs pages failed: <reason>. Nothing was drafted."` with `<reason>` naming the bad key or
  the shape fault. Keys are checked against the table of contents, which holds only this org's pages, so another
  org's key cannot pass.
- Picked pages carry the reason `picker`. A removed page is listed as skipped.

**VD7 — fetch one more (ADR 0261 §4).** The plan prompt (all three phases) tells the planner it may end its reply
with `## Pages still needed` and a list of `<repo>:<page_key>` keys from the table of contents. After the plan call:
- keys in the table of contents and not yet read are fetched; unknown keys and keys already read are ignored and
  listed in the manifest under `ignored_asks`;
- when at least one page is fetched, the plan is called **once more** with the same prompt plus those pages in the
  repo-docs slot; that second reply's `## Pages still needed` is not acted on — its keys are recorded under
  `ignored_asks` with the note `second ask`;
- the heading and its list are removed from the reply before `_parse_plan_output` sees it;
- fetched pages carry the reason `plan asked` and join the saved choice.

**VD8 — fill order and the surplus (ADR 0261 §1, §6).** Chosen pages enter the slot whole, in this order: `fixed`,
`block`, `link`, `picker`, `plan asked`; inside a reason, by `<repo>:<page_key>`. A page that does not fit whole is
**not cut**: it goes to the reading pass whole (overflow key `repo_docs`), and later pages are still tried. The
reading pass for `repo_docs` sends each 20,000-character part with the instruction to keep only facts that bear on the
request in at most 3,000 characters; the code keeps the first 3,000 characters of each part's notes. `pass_chars` is
the characters sent to the pass. Other overflow keys (brief, answers, …) keep today's pass unchanged. *Note 2026-10-12 (owner, session B, reply "A"):* "characters sent" includes each page's `### title (key, vN)` heading and the `\n\n` joins, so reading-pass calls = `ceil(pass_chars / 20000)` exactly; `tasks/02` criterion 8's "body characters" is read this way.

**VD9 — the choice is saved in a new table (migration `0073`, owner Q3).** `repo_docs_choices`: `id`, `tenant_id`,
`dossier_id`, `repo_connection_id`, `chosen_json` (list of `{key, reason, version}`), `skipped_json` (list of keys),
`created_at`, `updated_at`; unique `(tenant_id, dossier_id, repo_connection_id)`. Store functions in `db.py`,
`db_sqlite.py` and `db_postgres.py` together (A7): `get_repo_docs_choice(conn, org_id, dossier_id,
repo_connection_id)` and `save_repo_docs_choice(conn, org_id, dossier_id, repo_connection_id, chosen, skipped)` — one
atomic upsert (`INSERT … ON CONFLICT … DO UPDATE`), so two runs at once cannot lose a write. Rows are deleted with
their repo connection (the disconnect cascade beside `repo_docs_pages`). No store function deletes a dossier row
(grep `DELETE FROM dossiers`: none, 2026-10-11), so there is no dossier cascade to add. Written only on the DB-direct path (the hosted worker and a bare local run); a developer's PAT run saves
nothing and picks every time.

**VD10 — re-runs and stale choices.** A run with a dossier first reads its row. If there is one, the run starts from
its `chosen` keys and makes **no** pick call: a questions round, a level-2 restart (ADR 0258), a recycle and the
Design run all do this. A saved key whose page no longer exists is dropped and listed under `gone`; a page whose
version changed is read as it is now. The run then saves the row again (VD7's fetched pages added, gone keys removed).
The row is never deleted by a re-run. A run with no dossier (a local `plan` with no `--dossier-id`) picks every time
and saves nothing.

**VD11 — no repo docs.** When the table of contents is empty, there is no pick call, no row is written, and the
manifest row says `none: not generated yet` (today's text).

**VD12 — the manifest row and the panel (owner Q5).** The `repo_docs` row keeps `key`, `label`, `state`, `count`
(chosen pages read), `chars_kept`, `chars_total` (all pages of all repos in the table of contents) and `pass_chars`,
and gains: `chosen` (list of `{key, reason}`), `skipped` (list of keys), `gone` (list), `ignored_asks` (list),
`toc_chars` (int), `pick_calls` (0 or 1), `plan_calls` (1 or 2). The "What this run read" panel shows the existing
line plus two folded lists: "Chosen (N)" with each key and its reason in words (`fixed` → "always read", `block` →
"part the brief names", `link` → "linked from a chosen page", `picker` → "picked for this request", `plan asked` →
"the plan asked for it"), and "Not chosen (M)" with keys only. Words, not colour alone (ADR 0162). Inside the request
page's existing stage panel; no new screen (ADR 0018/0163). *Note 2026-10-12 (owner, session C, answer "Show one line (Recommended)"):* when `ignored_asks` is not empty, the panel adds one line "The plan asked for pages it did not get: <key> (<note>), …", with the notes in words — "second ask" → "asked a second time", "not in the table of contents" → "not in the repo docs", "already read" → "already read". `ignored_asks` items are `{key, note}`, not plain keys (`tasks/03` Step 1 typed them as `string[]`; the type follows the stored data).

**VD13 — Claude Code is unchanged.** `render_run_inputs` is not edited for repo docs; the planning runs apply the
choice **after** it, in a separate function (`apply_repo_docs_choice` in `run_inputs.py`) that replaces the
`REPO_DOCS` slot, drops `repo_docs` items from `OVERFLOW` before VD8 re-adds its own surplus, and rewrites the
manifest row. The bundle's existing keys and `context_version` do not change; the bundle gains one key,
`repo_docs_toc` (session A). `plan-context` output for the same inputs is byte-identical to `HEAD`.

**VD14 — no new ADR.** The table is a data contract (map/04 row), not a seam (K1). The pick client is an
`LLMClient` from existing config. `GET /api/runtime/context` gains one additive key (map/05 row). No new route, CLI
subcommand, env var or config key.

**VD15 — the bundle's `repo_docs_toc` (session A).** A list, one entry per repo of VD2:
`{repo_connection_id, repo, realizations: [{block_key, path}], pages: [{page_key, kind, title, folder_path, summary,
version, content_hash, links_to: ["<repo>:<page_key>", …], body_md}]}`. `body_md` is present only for repos **other
than** the bundle's own connection (its bodies are already in `repo_docs`). `links_to` lists stored page links whose
target page exists. Built in `runtime_context.build_runtime_context` from `list_repo_connections`,
`list_repo_docs_pages`, `get_repo_docs_page`, `list_repo_docs_links` and `list_block_realizations` — all org-scoped.
Not added to the `context_version` items.

---

## Existing System Fit

- Loader and caps: `agent_core/cli/run_inputs.py` (`CAPS` 18–26, repo docs 329–352, `_row` 204).
- Planning agent: `agent_core/agents/feature_planning.py` (`execute` 903–986, `_read_overflow` 988–1016, prompts
  212–353, parse 747).
- Run assembly: `agent_core/cli/plan_build.py` (`_load_planning_inputs` 50, `_apply_planning_inputs` 136, agent built
  496, manifest to payload 714, DB-direct helper pattern `_set_run_inputs_error` 119).
- Bundle: `agent_monitoring/runtime_context.py:49-330`.
- Store: `repo_docs_pages`/`repo_docs_links` (migration `0068`), `db_sqlite.py:3893-4080`, `db_postgres.py:2812-2990`,
  disconnect cascade `db_sqlite.py:1776-1780` / `db_postgres.py:1723-1727`.
- Panel: `agent_monitoring/frontend/src/pages/Dossier.tsx:282-374`, type `types.ts:724-736`.

---

## What stays unchanged, and how it is proven

| Unchanged | Proof |
|---|---|
| `plan-context` output | byte diff against `HEAD` on the same scratch DB (`tasks/01` criterion 5, `tasks/02` criterion 10) |
| `context_version` | same value before and after on the same scratch DB (`tasks/01` criterion 4) |
| The evidence step | `evidence_page.py` not in the diff; `READING_PASS_CHUNK_CHARS` keeps its name and value (`tasks/02` criterion 11) |
| The pass for the brief, answers, learnings, digests, build commands, profile | an over-cap brief still gets a pass part (`tasks/02` criterion 9) |
| Understanding and close-time repo-docs writes | `repo_docs.py`, `close_update.py`, `onboard.py` not in the diff |
| Org scope | every new query filters `tenant_id`; an other-org key is refused (`tasks/02` criterion 5) |

---

## Review Notes — regressions that pass a naive reading of the criteria

1. **A needed page not chosen, and the plan silently weaker.** Every criterion can pass while the picker skips the
   one page the feature needed. Only the skipped list on the panel shows it. Never hide or truncate that list.
2. **The rule matching too narrow a path.** Matching `folder_path == path` only (no `startswith(path + "/")`) drops
   every nested folder page. On the snapshot the rule must choose 17 block folder pages, not 2.
3. **The pick call returning nothing.** A reasoning model at a small ceiling spends it all on reasoning (ADR 0122).
   Keep `max_tokens` 8000 and `reasoning_effort` low; an empty reply must fail the run, never mean "no change".
4. **A saved choice pointing at a page a later close rewrote or removed.** Read the current page by key; drop and
   list `gone` keys. Never read a stored old body.
5. **The surplus pass running on every run.** If the slot is left at 24,000 the pass runs ~3 calls each run on the
   live request. The criteria demand `pass_chars` 0 on the snapshot.
6. **The table of contents growing past the prompt on a many-repo product.** There is no limit by decision; the
   manifest's `toc_chars` is the signal to watch.
7. **Cutting a page.** `_cap_items`' mid-page cut must not be reused for chosen pages; a page that does not fit goes
   to the pass whole.
8. **Following links from a request decisions page.** It links to every page; following it selects the whole repo.
9. **Editing `render_run_inputs` for repo docs.** That changes `plan-context`. Apply the choice after it.
10. **Saving the choice through dossier meta.** `merge_dossier_meta` reads then writes; two level-2 runs at once lose
    a write. Use the table's upsert.
11. **Acting on a second "pages still needed".** At most one repeat.

---

## Files and map rows Mode B must edit

- `agent_monitoring/migrations/versions/0073_repo_docs_choices.py` (new), `agent_monitoring/db.py`, `db_sqlite.py`,
  `db_postgres.py`, `agent_monitoring/runtime_context.py` (session A).
- `agent_core/cli/run_inputs.py`, `agent_core/agents/feature_planning.py`, `agent_core/cli/plan_build.py` (session B).
- `agent_monitoring/frontend/src/pages/Dossier.tsx`, `types.ts`; `docs/help/local-setup-and-integration-qa.md:151`;
  `docs/architecture/blocks/feature-planning.md`; `docs/architecture/workflows/02-persona-work-cycle.md` step 6
  (session C).
- map rows: `04-data-contracts.md` (new table; "Run inputs and the context manifest"), `05-surface-map.md:188`
  (`GET /api/runtime/context` gains `repo_docs_toc`) and `:26` (`plan-context` unchanged), `02-module-graph.md:64`,
  `03-runtime-flows.md` (level-2 and Design read), `01-feature-map.md:85`.

---

## Constitutional Alignment — contradiction check (2026-10-11)

| Decision | ADR touched | How |
|---|---|---|
| VD3, VD6–VD8 | ADR 0261 §1–§4, §6 | implements them |
| VD5 | ADR 0247 §4, ADR 0261 Rejected ("raise the caps and put every page in") | the slot holds only chosen pages, not every page |
| VD6 | ADR 0238 VD8, ADR 0122 | a failed or empty pick fails the run; 8000 ceiling |
| VD13 | ADR 0248 §4, ADR 0261 §7 | `plan-context` byte-identical |
| VD9 | ADR 0261 Consequences ("a migration is allowed") | one migration, session A |
| VD2 | ADR 0077 | one product per org, so "the product's repos" = the org's connections |

Guardrails: K7 (no test), K8 (no commit), K9 (planning prompts — this spec is the ask), N2, N4, N17, A7.
