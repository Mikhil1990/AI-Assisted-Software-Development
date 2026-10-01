# Spec Plan: The parts tree is a real tree

**Status:** `built` · 2026-09-16 · unit U4 · tests 669 · sessions A ([tasks/01](tasks/01-folder-report-and-part-item.md)), B ([tasks/02](tasks/02-the-tree.md)) and C ([tasks/03](tasks/03-the-run-button-reports-its-job.md)) all built and verified; `npx vitest run` and `uv run pytest` owed by the user (K7).
**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** U4 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) · **Streams:** `agent-context` (session A), `frontend-ux` (sessions B–C)
**Depends on:** U3 ([phase-b/41](../41-repos-in-settings-ai-led-understanding-on-product/spec-plan.md), built 2026-09-16) — every
part of it must keep working; this spec corrects the tree it shipped, it does not rebuild it.
**Governing ADR:** [0142](../../../../decisions/0142-the-parts-tree-is-a-real-tree-breadth-first-folders-to-depth-3-per-node-confirmation-and-an-honest-empty-state.md)
(read in full before any task). Also binding and **unamended**:
[0139](../../../../decisions/0139-settings-repos-is-declare-connect-and-read-the-admin-states-how-many-repos-make-the-product.md) §1/§2/§3/§5,
[0140](../../../../decisions/0140-product-understanding-is-ai-led-a-short-hidden-list-of-must-know-facts-plus-clarifying-questions-with-options.md),
[0141](../../../../decisions/0141-product-shows-a-parts-tree-understanding-re-runs-on-a-click-or-a-new-repo-never-on-a-push.md) §2/§3,
[0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) (only a person confirms),
[0034](../../../../decisions/0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md)/[0048](../../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
(derived text stays unverified by design — §7 of ADR 0142).

---

## Why this spec exists

U3 shipped the parts tree on 2026-09-16. The user opened it the same day against org
`mikhil.shetty@vyomgrid.com`, repo `Mikhil1990/personalAgent`, and saw **only the repository root row
and a "no label" dropdown — no folders**. Evidence gathered 2026-09-16:

| Claim | Signal |
|---|---|
| The empty tree is missing data, not a render bug | `git log -S'build_folder_report' -- agent_core/agents/onboarding.py` → `4c83154 2026-09-16` — the folder report landed today; any connection read before it has no `folders` key |
| Absent folders render as silent blank space | [`Product.tsx:426`](../../../../../agent_monitoring/frontend/src/pages/Product.tsx#L426) `?? []`, then `read` is true via `checklist.status === "succeeded"` → an empty `<ul>` with no message |
| A cheap fix already exists and is not offered | ADR 0141 §3 + spec phase-b/41 VD12: a Settings **Re-read** runs the read and `onboarding_state` write only — no interview, no derivation, no model cost |
| Depth is capped at two | `FOLDER_REPORT_MAX_DEPTH = 2` (`agent_core/agents/onboarding.py`); [`Product.tsx:424,452-454`](../../../../../agent_monitoring/frontend/src/pages/Product.tsx#L424) only ever reads `depth === 1` and its `depth === 2` children |
| The walk is depth-first under a shared budget | `build_folder_report`'s `_walk` recurses into each child before the next sibling, `out` capped at 200 — one deep branch can starve its siblings |
| One `produced_by` for the whole tree | `Product.tsx` `const suggested = partsAnswer?.produced_by === "auto"`; "Confirm suggested labels" calls `onSave(items)` for the whole list |
| The tree is gated on the declared count | `Product.tsx` `if (!allRead) return …"appears once every repository is read"`; `all_read` needs `expected_repo_count` (`agent_monitoring/api/_helpers.py::repos_readiness`) |
| No tree dependency exists in the SPA | `agent_monitoring/frontend/package.json` dependencies: `lucide-react`, `react`, `react-dom`, `react-markdown`, `react-router-dom`, `remark-gfm` |
| Re-run understanding has a job id nobody polls | `api.ts:515` `startUnderstanding(): Promise<{id, status}>`; `Product.tsx::handleRerunUnderstanding` discards it and refetches once. `GET /api/jobs/{job_id}` exists (`_app.py:3511`); `api.ts` has **no** job-fetch helper (only pause/resume/cancel) |
| Latest migration | `0056` (U3 `tasks/03`). **This spec adds none** — re-check the head anyway at session start |

## Verified Decisions

| # | Decision |
|---|---|
| **VD1** | `build_folder_report` walks **breadth-first**: it completes level *n* entirely before any level *n+1* folder is listed. `FOLDER_REPORT_MAX_DEPTH = 3`, `FOLDER_REPORT_MAX_ENTRIES = 800`. Skip list unchanged (names starting with `.`, plus `node_modules`, `vendor`, `dist`, `build`, `target`, `__pycache__`, `.venv`). Deterministic, no LLM, still never a step failure. Sort order within a level stays `sorted()` on the path. |
| **VD2** | Truncation is reported, not silent: `map_built.folders_truncated` (bool) and `map_built.folders_total` (int, the number of folders the walk *would* have listed within depth 3 had the budget allowed) sit alongside `folders` in the step detail. The tree renders "showing the first 800 of *N* folders" only when `folders_truncated`. |
| **VD3** | `product_ontology.v3.json` `parts.item_fields` gains **`produced_by`** — `type: "enum"`, `enum_values: ["auto", "human"]`, `required: false`. An item with the field absent reads as `"auto"`. No migration and no backfill: existing stored items were AI proposals. The `parts` field itself, its `consumed_by`, and every other v3 field are untouched. `CURRENT_ONTOLOGY_VERSION` stays 3. |
| **VD4** | `onboarding_interview.py` writes `produced_by: "auto"` into every `parts` item it proposes. The answer row's own `produced_by` semantics are **unchanged** — `loader.py`'s `auto` skip and ADR 0071 VD7's completeness count are not touched. The AI still confirms nothing (ADR 0035, Review Note 1). |
| **VD5** | Per-node confirm: a node whose item is `produced_by: "auto"` renders as a suggestion and carries its own **Confirm** control. Confirming writes that one item as `"human"` and leaves every other item's `produced_by` as it was. Setting a label by hand writes that item `"human"` directly. The whole-tree "Confirm suggested labels" button is **removed**. Saving still posts the entire `parts` value through the existing profile-answer call — one answer row, one POST (Review Note 2). |
| **VD6** | Three distinct empty states, told apart by what is stored, with no backend change: `folders` key **absent** → "We haven't captured this repository's folders yet." + a link **Re-read this repository** to Settings' *Reached and read* row; `folders: []` → "This repository has no sub-folders to label — label the whole repository above."; non-empty → the tree. A connection with no successful read keeps its existing "not read yet" leaf, which is a fourth and separate state. |
| **VD7** | `repos_readiness`'s `all_read` **stops gating the parts tree**. The tree renders for whatever connections are read; unread connections show "not read yet". `all_read` keeps gating the questions queue and the cross-repo understanding pass (ADR 0139 §4, ADR 0141 §3) — unchanged. `repos_readiness` itself, `expected_repo_count`, migration `0054` and Settings are **not edited by this spec**. |
| **VD8** | The tree is rendered with **`react-arborist`** (pinned exact version in `package.json` dependencies), with a custom row renderer so the role `<select>` sits inline on the node row. It must keep what U3's `tasks/05` Evaluation Criterion 9 proved: the whole tree is operable by keyboard alone (expand a repository, reach a node, change its label). `react-arborist`'s own arrow-key tree navigation satisfies the movement half; the `<select>` stays an ordinary focusable form control. |
| **VD9** | The tree's chrome: **Expand all** / **Collapse all**, a **filter box** matching on folder path (filtering hides non-matching nodes and keeps matching nodes' ancestors), and a header line "*N* folders · *D* levels" per repository. Product root → repository nodes (`owner/name`) → folders, unchanged in shape from U3. |
| **VD10** | Copy. The section hint becomes: **"Labels tell us which part of your product each folder is — they scope how your architecture description and product understanding are written. They never change what we read: the whole repository is always read."** The second sentence is ADR 0141 §1 and must survive verbatim in meaning (Review Note 3). |
| **VD10 note 2026-10-02** | [ADR 0244](../../../../decisions/0244-understanding-reads-every-ticked-folder-in-full-writes-routes-as-seams-and-folds-nested-parts.md) §1 amends ADR 0141 §1: labels now decide which folders are read in full, so the second sentence becomes **"Labels also decide which folders are read in full; the rest of the repository is still read."** (spec [phase-b/91](../91-understanding-reads-every-ticked-folder/spec-plan.md) `tasks/06`). |
| **VD11** | `api.ts` gains `fetchJob(jobId)` → `GET /api/jobs/{job_id}` (it does not exist today; pause/resume/cancel do). `handleRerunUnderstanding` keeps the returned `{id}`, stores it, and polls `fetchJob` on the same interval shape `Product.tsx` already uses for onboarding checklists, while status is `queued` or `running`. The button is disabled and labelled **Queued… / Running…** meanwhile; on terminal status it shows **Done** (then refetches the journey once) or **Failed** with the job's error, and polling stops. No new route, no backend change. |
| **VD12** | **No backend checkpointing in this spec.** `_run_loop` (`agent_core/onboarding_interview.py`) and `derive_product_sections_from_inputs` (`agent_core/agents/product_import.py`) are not edited. Per-turn / per-section progress and concurrent section drafting are a separate unit (ADR 0142 §6) — a diff that touches either function is out of scope and must stop and say so. |
| **VD13** | **No verification pass over derived text** (ADR 0142 §7). ADRs 0034/0048 stand. Recorded as an open question in `docs/status/not-built.md`; no code. |

## Start here

| Session | Task file | Stream | Migration |
|---|---|---|---|
| **A — the folder report and the part item** | `tasks/01` | `agent-context` | none |
| **B — the tree** | `tasks/02` | `frontend-ux` | none |
| **C — the run button reports its job** | `tasks/03` | `frontend-ux` | none |

Order is **A → B → C**. A is backend-only and independent; B needs A's folder shape; C touches only
the button and may in principle run before B, but B is the user's actual complaint — do it first.

Each session is deliberately small: one file each for A and C, one component for B. **Test baseline:**
`669 passed` (§8). Test runs are owed by the user. No new tests unless the user asks (K7). No commit
unless asked (K8), never a branch (N18).

**Session prompts:** one per session, in [unit-catalog.md § U4](../../../../roadmap/unit-catalog.md) — that is the only copy.

---

## Review Notes

1. **The AI still confirms nothing.** Adding `produced_by` *to an item* must not change what
   completeness counts. A diff where a freshly-proposed `parts` answer reads as answered — or where
   `loader.py`'s `auto` skip stops firing — is the regression to look for (ADR 0035, ADR 0071 VD7).
2. **Per-node confirm is still one answer row and one POST.** A diff that posts once per node, or
   that introduces a `product_parts` table, has taken the branch ADR 0142 §2 rejected.
3. **Labels never filter reading** (ADR 0141 §1, still binding). Any diff that passes tree labels,
   the filter box, or the depth cap into indexing, `scan_root` or `build_map` is wrong. The folder
   report is a display aid; `build_map` still reads the whole checkout.
4. **Breadth-first is the point, not the depth number.** A diff that raises `MAX_DEPTH` to 3 while
   leaving the recursive `_walk` in place has fixed the smaller half. Verify with a fixture whose
   first top-level folder alone exceeds the budget: every top-level folder must still be listed.
5. **Absent ≠ empty.** `folders` missing and `folders: []` must reach different copy. A diff that
   normalises both to `[]` early (a `?? []` at the top of the component) has erased the distinction
   the spec exists to make — the same defect ADR 0136 §11 named.
6. **Un-gating the tree must not un-gate the questions.** `all_read` still gates the questions queue
   and the cross-repo pass. A diff that removes the `all_read` check globally from Product is wrong.
7. **`repos_readiness` and Settings are untouched.** If a session finds itself editing
   `_helpers.py::repos_readiness`, `expected_repo_count` or `ReposSection.tsx`, it has left scope.
8. **The new dependency is named.** `react-arborist` is the SPA's first new runtime dependency since
   it was built — it belongs in the log entry and in `map/`, pinned to an exact version, not a range.
9. **Nothing in U3 regresses.** The questions queue, the stage strip, the code-changed banner, the
   single vision link and the removal of the profile panel all keep working exactly as `tasks/05`
   left them.
