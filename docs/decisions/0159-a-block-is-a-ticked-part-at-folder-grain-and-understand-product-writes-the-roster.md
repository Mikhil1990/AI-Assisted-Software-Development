# 0159. A block is a ticked part at folder grain, and `understand-product` writes the roster

**Status:** Accepted — §1 extended by [ADR 0233](0233-repo-docs-are-written-by-ai-and-verified-by-code-through-a-link-index-and-part-descriptions-come-from-them.md) §3 (a part's `purpose` comes from its repo-docs folder page); §4's person-edit rule covers `purpose` per spec phase-b/84 VD14; §3 superseded and §1/§4 narrowed by [ADR 0244](0244-understanding-reads-every-ticked-folder-in-full-writes-routes-as-seams-and-folds-nested-parts.md) (2026-10-02: understanding writes routes as seams with an `unknown` caller; a nested label folds into its outer part; Start fresh may discard roster edits)
**Date:** 2026-09-18
**Unit:** gap G1 (catalogued in [unit-catalog.md](../roadmap/unit-catalog.md) § *Cross-cutting gaps still open*) · stream `agent-context`
**Supersedes:** [ADR 0093](0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md)
§2's "one block per repository" grain **for the `understand-product` path only**. ADR 0093's §1 (a
seam is one provider and N consumers), §4 (`block_realizations` carries the realization edge at
product scope) and §5 (consumers are `unknown`, never zero rows) are untouched, and the ordered
`import-product` run keeps `propose_block`'s per-repository grain.
**Builds on:** [ADR 0142](0142-the-parts-tree-is-a-real-tree-breadth-first-folders-to-depth-3-per-node-confirmation-and-an-honest-empty-state.md)
(the parts tree and its per-part `path`), [ADR 0140](0140-product-understanding-is-ai-led-a-short-hidden-list-of-must-know-facts-plus-clarifying-questions-with-options.md)
§1 (`parts` replaced `repositories` in ontology v3), [ADR 0135](0135-the-product-description-is-derived-from-product-scoped-stored-inputs-not-from-one-repositorys-clone.md)
§2 (the DB-side, post-onboard position this runs in), [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md)
(no codebase map is stored hosted-side — the constraint that keeps seams out).

## Context

Onboarding a repository through the Product tab produces **no machine-readable model of the product
at all.** For the 2026-09-17 `personalAgent` onboarding, production held:

| Table | Rows |
|---|---|
| `product_profile_answers.parts` | 3 confirmed entries — `backend` (whole repo), `android`, one more |
| `onboarding_state.folders` | 11 folders — `android`, `backend`, `deploy`, `docs`, `android/app`, `backend/app`, … |
| `product_blocks` / `product_seams` / `block_realizations` / `seam_consumers` | **0 / 0 / 0 / 0** |

The owner's parts selection reached §03 as the phrase *"two identified parts"* and reached nothing
else. Everything downstream that reads the roster — §05's derivation, seam-change approvals, the
blocks and seams the interview is shown as evidence — saw an empty product.

**The cause is which command writes the roster.** The only writer is `import_repo_proposal`, called
from `run_product_import` behind `agent-cli import-product` — which **re-onboards every repository
from scratch** (`onboard(url, role)` → a full `RepoOnboarder.run`, clone and index). It is surfaced
as a separate admin button, "Import your product". The path a customer actually takes — connect a
repository in Settings, then `understand-product` — derives sections 01/03/12 and never writes a
roster row.

**The grain is the second half.** `propose_block` is one block per repository, and
`_repositories_answer` explicitly dropped each part's `path` ("this module's per-repo grain has no
sub-path concept yet, ADR 0093 §2"). So even the import that does run would have collapsed
`personalAgent`'s `android` and `backend` into a single block named after the repository — while the
Product tree shows the owner two parts, and `parts` stores a `path` for each.

## Decision

### 1. A block is a part, not a repository

Where a part carries a `path`, its block is that part: `block_key` is the repository slug plus the
path slug, `name` is the folder, `kind` comes from the existing `_ROLE_TO_KIND`. A part covering a
whole repository keeps `propose_block`'s existing repository-grained proposal unchanged, so a
single-part product is exactly what it was.

This is the grain the owner already works in and already sees. `android` and `backend` inside one
repository are two parts of the product in the tree, in the `parts` answer, and in every conversation
about it; collapsing them at the storage layer made the stored model disagree with the screen.

`_repositories_answer` now carries `path` through. `run_product_import` and `resolve_seeded_commands`
ignore it and stay repository-keyed, so the ordered import is unaffected.

### 2. `understand-product` writes the roster, before it drafts the description

`sync_roster_from_parts(conn, org_id, product_id)` runs inside `run_understanding` for the
`cross_repo` and `new_repo` moments, immediately before `derive_product_sections_from_inputs`. Both
§05 and 01/03/12 therefore read the roster in the same run that produced it, not the next one.

It is **DB-side and model-free**: the parts answer names each part's repository and path, and
`repo_connections` gives the connection to realize it against. Nothing clones, indexes or drafts. It
reuses `upsert_product_block` and `upsert_block_realization` unchanged, so there is **no migration**.

A part naming a repository nobody has connected is skipped rather than written as a block with no
realization — a block with nothing realizing it reads as a part the platform has inspected.

### 3. No seams, stated rather than discovered later

A seam is one HTTP endpoint from that repository's codebase map (`propose_seams`), and no codebase
map is stored hosted-side (ADR 0015; migration `0026`'s own docstring). A DB-side derivation cannot
see one, so `sync_roster_from_parts` writes **no seams and no consumers**, and the ordered
`import-product` run remains the only thing that does.

Inventing seams from folder names would be worse than having none: §03's prompt treats the seam list
as *the* evidence for external and internal interfaces, and ADR 0093 §5 exists precisely to stop a
derivation stating an interface fact it cannot support.

### 4. A human's edit wins; a conflict never halts

A stored block whose identity (`kind`/`name`/`owner_persona`) differs from the proposal is left
exactly as it is. Unlike `import_repo_proposal`, which raises `ImportConflict` and returns resolution
options, this runs unattended inside an onboard where there is nobody to resolve a halt — and the
divergence almost always means a human curated the roster through its own read/write routes.
Idempotent by construction: an unchanged parts tree writes nothing.

## Consequences

- Connecting a repository and running `understand-product` now produces a real product model.
  `personalAgent` goes from 0 blocks to one per ticked part, each with its realization.
- §05 has a roster to derive from on the Product-tab path, where it previously derived from an empty
  one.
- Two block grains now coexist: `import-product` writes per-repository blocks, `understand-product`
  writes per-part blocks. For a product whose parts are all whole repositories they produce the same
  keys. For one with sub-paths they do not, and a product that has run both will hold both — surfaced
  as a roster a human can edit, not silently merged. Converging the two paths is follow-on work; the
  alternative was leaving the customer-facing path writing nothing at all.
- Seams stay empty on this path until the endpoint gap closes (§3). The roster is honest about what
  it knows rather than complete.
- Nothing about `import_repo_proposal`, the "Import your product" button, or the conflict-resolution
  flow changes.

## Alternatives rejected

- **Keep one block per repository and only fix the missing write.** Smaller, and it still leaves the
  tree the owner filled in shaping nothing. The stored model would keep disagreeing with the screen.
- **Derive blocks from `onboarding_state.folders` instead of the parts answer.** The folder report is
  a raw breadth-first walk (11 folders for `personalAgent`, including `docs` and `deploy`); the parts
  answer is what a human confirmed. Using the walk would manufacture blocks nobody claimed.
- **Have `understand-product` call `import_repo_proposal`.** It re-onboards every repository — a
  clone and a full index per repo — inside a path that has just finished doing exactly that.
- **Write `unknown` seams so the roster is "complete".** Rejected on ADR 0093 §5's own logic: the
  sentinel exists to mark consumers we cannot see for a seam we *can*, not to invent the seam.
