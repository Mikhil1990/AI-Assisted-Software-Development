# 0142. The parts tree is a real tree: breadth-first folders to depth 3, per-node confirmation, and an honest empty state

**Status:** Accepted — §5's copy amended by [ADR 0244](0244-understanding-reads-every-ticked-folder-in-full-writes-routes-as-seams-and-folds-nested-parts.md) (2026-10-02: labels decide which folders are read in full)
**Date:** 2026-09-16
**Amends:** [ADR 0141](0141-product-shows-a-parts-tree-understanding-re-runs-on-a-click-or-a-new-repo-never-on-a-push.md) §1
(the folder report's shape, and what the tree renders against), [ADR 0139](0139-settings-repos-is-declare-connect-and-read-the-admin-states-how-many-repos-make-the-product.md) §4
(what the declared count gates), [ADR 0140](0140-product-understanding-is-ai-led-a-short-hidden-list-of-must-know-facts-plus-clarifying-questions-with-options.md) §1
(the `parts` item shape)
**Upholds:** [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
(only a person confirms), the 2026-09-15 `scan_root` decision (labels never filter reading),
[ADR 0034](0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md) /
[0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
(derived text is drafted, then ratified by a person — unchanged here)
**Builds on:** [ADR 0136](0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md) §11
(a skipped step says *why* it was skipped; absent and empty are different facts)

## Context

Unit U3 shipped the parts tree on 2026-09-16 (spec [phase-b/41](../constitution/specs/phase-b/41-repos-in-settings-ai-led-understanding-on-product/spec-plan.md)
`tasks/05`). The user opened it the same day against a real org and saw **only the repository's root
row with a "no label" dropdown — no folders at all**.

That is not a rendering bug. `build_folder_report`, which writes `onboarding_state.steps.map_built.folders`,
landed in commit `4c83154` — the same day. The connection had been read *before* that commit, so the
key is absent. [`Product.tsx:426`](../../agent_monitoring/frontend/src/pages/Product.tsx#L426) reads
`?? []`, `read` is still true because the checklist status is `succeeded`, and an empty `<ul>` renders
with no explanation. A Settings **Re-read** (ADR 0141's cheap trigger) would fix that one repo today
at no model cost, and nothing in the UI says so.

Reviewing the tree against a real repository surfaced four further product-shape problems that the
built spec settled differently, or did not settle at all:

- **Depth is hard-capped at two levels.** `apps/web/src`, `apps/api/src`, `packages/shared/lib` —
  a perfectly ordinary monorepo — is invisible and untaggable. The user's case is exactly this: *"a
  repo can have frontend and backend both in the same repo"*, and the folders that distinguish them
  sit below depth 2.
- **The report walks depth-first with a 200-entry budget.** One deep, wide branch can exhaust the
  budget before its siblings are ever listed, so which folders you can label depends on alphabetical
  luck.
- **`parts` is one answer row with one `produced_by`.** Confirming any AI suggestion in the tree
  confirms every suggestion in it, in one click ("Confirm suggested labels").
- **The tree is a nested `<details>` list.** No hierarchy lines, no expand/collapse-all, no filter,
  no sense of how deep or wide the repo is before you start clicking. The user's words: it should be
  *a real tree diagram of the repo — folders and subfolders only*.
- **The tree is gated behind the declared repo count.** It renders only once `all_read` is true
  (ADR 0139 §4), which depends on an admin having filled a single easy-to-miss field in Settings. A
  user can connect and successfully read every repository they have and still see nothing.

Separately, and in the same feature area: **`POST /api/products/{id}/understand` gives no feedback.**
It enqueues a job and returns in ~200ms; `handleRerunUnderstanding` refetches immediately — before the
job can possibly have started — and never looks again.

## Decision

### 1. The folder report is breadth-first, three levels deep, 800 folders

`build_folder_report` walks **level by level, completing each level before descending**: every level-1
folder, then every level-2 folder, then every level-3 folder. It stops at **800 entries** or at
**depth 3**, whichever comes first.

Breadth-first is the substance of this section, not an implementation detail. Under the current
depth-first walk, hitting the budget means some top-level folders are never listed at all; under
breadth-first, hitting the budget means only the *deepest* level is partial, and every shallower level
is complete. The shallow levels are the ones people actually label.

Depth 3 reaches `apps/web/src`. Anything below it is out of reach and untaggable — a deliberate line,
not an oversight. The skip list (hidden names, `node_modules`, `vendor`, `dist`, `build`, `target`,
`__pycache__`, `.venv`) is unchanged.

When the budget truncates the walk, the report records that it did, and the tree says so in words
("showing the first 800 of *N* folders"). A silent truncation is the same defect as a silent absence.

### 2. Every part carries its own `produced_by`; confirming is per node

`parts` stays **one `product_profile_answers` row** — no new table, no migration. What changes is the
item shape: each item in the list gains **`produced_by: "auto" | "human"`**.

A node whose item is `auto` shows as a suggestion and offers its own Confirm. Confirming one node
writes that item as `human` and leaves every other item's `produced_by` alone. The answer row's own
`produced_by` becomes `human` as soon as any item is, which is what completeness already counts
(ADR 0071 VD7 and `loader.py`'s `auto` skip are untouched — the AI still never confirms anything,
ADR 0035).

A queryable `product_parts` table was considered and rejected: nothing today needs to query "which
folders are the backend", and the JSON value already holds everything a per-node confirm needs.

### 3. "Not captured yet" and "no sub-folders" are different facts, and the UI says which

Three states, distinguished by what is actually stored — no backend change is needed to tell them
apart, because absent and `[]` are already different:

| Stored | The card says | It offers |
|---|---|---|
| no `folders` key | "We haven't captured this repository's folders yet." | a **Re-read this repository** link into Settings |
| `folders: []` | "This repository has no sub-folders to label — label the whole repository above." | nothing |
| `folders: [...]` | the tree | labels |

The first state is a real and expected condition — every connection read before `4c83154` is in it —
and the cheap re-read that clears it costs no model call (ADR 0141 §3: a re-read refreshes the read
only). Conflating it with "nothing to tag" is the defect this section removes, on the same principle
as ADR 0136 §11.

### 4. The declared repo count no longer gates the tree

`expected_repo_count` stays, and keeps the two jobs that are actually its own (ADR 0139 §1, §4): it
marks when setup is finished, and it gates the **costly** cross-repo understanding pass and the
questions queue. It **stops gating the parts tree**, which now renders for whatever repositories are
already read.

Labelling a folder of a repository we have read is free, needs no completeness gate, and is the one
thing a user can usefully do while the remaining repositories are still connecting. A repository that
is connected but not yet read keeps its "not read yet" leaf.

### 5. The tree is drawn with `react-arborist`

The nested-`<details>` rendering is replaced. The SPA gains one dependency, **`react-arborist`**: a
virtualized React tree with built-in filtering and keyboard navigation, and a custom row renderer so
the role dropdown sits inline on each node.

This is a deliberate exception to the "prefer what is already installed" default. At 800 nodes the
hand-rolled alternative is a virtualized list, a filter, `role="tree"` ARIA and arrow-key handling —
all of which this library already has, tested. The SPA's existing dependencies (`lucide-react`,
`react-markdown`, `react-router-dom`, `remark-gfm`) contain nothing tree-shaped.

Beyond hierarchy, the tree shows **Expand all / Collapse all**, a **filter box**, and a header line
giving the folder count and depth, so the shape of the repository is legible before anything is opened.

The explanatory copy is rewritten to say what labels **do**, not only what they don't: today's
*"Labels never change what we read — the whole repository is always read"* keeps its second clause but
gains the first — labels tell us which part of the product each folder is, and scope how the
architecture description and the product-understanding sections are written.

### 6. Re-run understanding polls its own job; backend checkpoints are a later unit

`POST /api/products/{id}/understand` already returns `{id, status}`. The SPA keeps that id and polls
`GET /api/jobs/{id}` while the status is `queued` or `running`, showing **Queued / Running / Done /
Failed** and disabling the button meanwhile. This is the pattern `OnboardingPanel.tsx` already uses
and `Product.tsx` already uses for onboarding checklists; it is reused, not reinvented.

**Per-turn and per-section backend checkpoints are not built here.** `_run_loop` can make up to 40
sequential blocking LLM calls and `derive_product_sections_from_inputs` up to 4 more, persisting
nothing until each loop finishes, so nothing finer than job status exists to poll. Making it
checkpoint — and running the four independent sections concurrently — is real work with its own
failure modes, and becomes its own unit rather than riding along with a tree.

### 7. Derived text keeps no automated verification

ADRs 0034 and 0048 stand: drafted sections and profile facts are raw model output, and **only human
ratification catches a wrong draft**. No structural guard and no critic pass is added here. This is
recorded as a known open question, to be revisited from `model_pass_telemetry` once there is data on
how often re-runs actually happen — not guessed now.

## Rejected

- *Full recursive depth with no cap*: `onboarding_state` is a JSON blob on a row that every Product
  page load carries; a deep repository would make every load pay for folders nobody will label.
- *Keeping the depth-first walk and only raising the budget*: the budget would still be spent on one
  branch's lineage before its siblings are seen. Which folders you can label would still depend on
  alphabetical luck.
- *A `product_parts` table*: a migration, a store function in both backends, and a rewiring of the
  `parts` fact, bought for a query nothing makes.
- *Building the tree by hand with the existing dependencies*: at 800 nodes this is virtualization,
  filtering and full ARIA tree keyboard support, written and maintained here.
- *Deriving readiness from connections and dropping `expected_repo_count`*: it would supersede ADR
  0139 §1/§4/§5 and cost a migration, to remove a field that does a real job. Un-gating the tree is
  the smaller change that fixes the reported problem.
- *Auto-triggering the re-read when folders are absent*: the page would start a job on its own. The
  link is offered; the person clicks it.
- *Backend checkpoints in this unit*: a rewrite of the interview loop and the derivation, bundled
  into a UI change. It is separable, so it is separate.
- *An LLM critic pass over drafts*: doubles the cost of the step the user asked to make cheaper, and
  still is not ratification (ADR 0035).

## Consequences

- **No migration.** Folders stay in `onboarding_state`; `parts` stays one profile answer whose item
  shape gains `produced_by`. `product_ontology.v3.json`'s `parts.item_fields` gains that field, and
  existing stored items without it are read as `auto` (they were AI proposals or pre-date the field).
- `agent_core/agents/onboarding.py`'s `build_folder_report` is rewritten breadth-first;
  `FOLDER_REPORT_MAX_DEPTH` 2 → 3 and `FOLDER_REPORT_MAX_ENTRIES` 200 → 800, plus a truncation flag.
  Existing connections do not backfill — they clear on their next read, or on a Settings Re-read.
- `onboarding_interview.py` writes `produced_by: "auto"` into each proposed `parts` item.
- The SPA gains `react-arborist` in `package.json` — the first new runtime dependency since the SPA
  was built, so it is named in `map/` and in the unit's log entry.
- `map/04` (the folder-report shape and the `parts` item shape), `map/05` (the Product surface) and
  `docs/status/backend-ui.md`'s Product section get rows.
- ADR 0141 §1's "top two levels, at most 200 entries" and ADR 0139 §4's gating of the tree are
  superseded by §1 and §4 here; both ADRs otherwise stand in full.
