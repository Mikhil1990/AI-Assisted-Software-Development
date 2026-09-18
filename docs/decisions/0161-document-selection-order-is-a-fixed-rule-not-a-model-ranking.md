# 0161. Document selection order is a fixed rule, not a model ranking

**Status:** Accepted
**Date:** 2026-09-18
**Stream:** `agent-context`
**Amends:** [ADR 0158](0158-the-product-description-reads-the-whole-mirrored-corpus-under-a-budget-not-the-readme-alone.md)
§2 ("the order is model-ranked but cached" → the order is a fixed, deterministic rule with no model
call and no cache). Everything else in ADR 0158 stands: whole files only, skip-and-continue, the two
budget constants, ticked parts sort first, `scan_root` stays out of the document, identifiers are
copied verbatim.

## Context

A 2026-09-18 review checked ADR 0158's implementation against a scratch SQLite database loaded with
the real mirrors of `Mikhil1990/personalAgent` and this repository. The widening itself works — whole
files only, every kept file byte-identical to its mirror row, `scan_root` gone from the document,
empty connections still named, two assemblies from the same state give the same digest. Five defects
did not:

| # | Defect | Reproduced result |
|---|---|---|
| 1 | `incidents/**` rows leak into the 01/03/12 corpus | adding an incident file moved the §01 digest (must not) and the file appeared in `doc_files` |
| 2 | The digest moves with the stored state unchanged | (a) ranker unavailable on run 1, available on run 2 → §01 digest moved; (b) delete + re-add the same repo (same `remote_url`/`scan_root`, new connection id) → cache row cascade-deleted → re-ranked → §01 digest moved, reopening the ADR 0143 redraft loop |
| 3 | Tier order is wrong | every root-level file sorted as tier 1, alphabetically — produced `AGENTS, CHANGELOG, CLAUDE, CONTRIBUTING, README` with zero `docs/` files ahead of loose root briefs; first `docs/` file at position 18 |
| 4 | The interview and the deriver see different corpora over budget | the clone-side `_repo_evidence` used the fixed fallback order with no ticked parts; the DB-side deriver used the model ranking plus parts plus the product cap. ADR 0158's own Consequences section claims they "can never look at different corpora" — untrue whenever a corpus exceeded the per-repo budget |
| 5 | Ticked parts are ignored once a ranking is cached | the cache key (`tree_hash`) covers only the mirrored document tree, not the ticked parts. After ticking a part, a cached ranking from before the tick kept 0 of that part's documents instead of the documents a fresh order would put first |

Defects 2, 4 and 5 all trace to one thing: the ranking pass (`doc_ranker`) and its cache
(`doc_selection_orders`, migration `0058`). ADR 0158 §2 had already rejected an uncached LLM triage
pass on the grounds that it "costs a call every run" and "its non-determinism is the redraft loop
arriving by a third route" — but kept a *cached* ranking instead of removing ranking altogether. The
owner reviewed this on 2026-09-18 and decided the cache was solving the wrong problem: a cache keyed
on the document tree cannot also key on ticked parts (defect 5) without becoming a second full
selection function running alongside the first, and a cache row's lifecycle is inherently tied to one
connection's identity, which is exactly what ADR 0143 already had to decouple from digest stability
once (defect 2b). The ranking is removed, not repaired.

## Decision

### 1. No model ranking, anywhere in document selection

`doc_corpus.rank_with_model`, `build_rank_request`, `_RANK_SYSTEM`, the `RANK_SNIPPET_CHARS` /
`RANK_MAX_CANDIDATES` / `RANK_MAX_RETURNED` constants, `compute_tree_hash`,
`product_import._doc_ranking_llm_client`, `product_import._ranked_doc_order`, the
`doc_selection_orders` table (migration `0058`) and its two store functions
(`get_doc_selection_order` / `upsert_doc_selection_order`, both backends) are all deleted. The
`doc_ranker` agent key is removed from `config/config.example.json`. Selection is a pure function of
the stored mirror rows and the ticked parts — no LLM call anywhere in document selection.

### 2. The fixed order

`doc_corpus._tier` (renamed `doc_corpus.selection_order` in full — see §3) is replaced by, applied to
every candidate:

- **Excluded entirely:** any path starting `incidents/` — that is §11's corpus (`_connection_incident_files`,
  ADR 0158 §7), never 01/03/12's. The exclusion is applied once, inside `selection_order` itself, so
  neither the clone-side evidence builder nor the DB-side one has to remember to filter separately.
- **Tier 0** — files under a ticked part's `path` (ADR 0158 §4). Depth ascending, then path ascending.
- **Tier 1** — **only** root-level files (no `/` in the path) whose lower-cased name starts with one
  of, in this exact priority: `readme`, `agents`, `claude`, `contributing`, `changelog`. Inside the
  tier: that priority index first, then path ascending. README always sorts first.
- **Tier 2** — `docs/**`: depth ascending (shallowest first), then path ascending.
- **Tier 3** — everything else, including every other root-level file (loose briefs, reports, notes
  that don't match a tier-1 prefix). Path ascending.

The `self_describing` tie-break that previously applied at any tier is retired; it survives only as
the tier-1 priority index, since a nested `docs/AGENTS.md` is not more authoritative than its
neighbors the way a root `AGENTS.md` is.

### 3. One ordering function, not "ranked vs. fallback"

`doc_corpus.fallback_order` is renamed `doc_corpus.selection_order` — it is the only order there is
now, not a fallback for when ranking is unavailable. `product_import.select_doc_corpus` drops its
`order_for` callback parameter entirely and always calls `doc_corpus.selection_order`.

### 4. Budgets, whole-file and skip-and-continue rules are unchanged

`DOC_CORPUS_MAX_CHARS_PER_REPO = 120_000`, `DOC_CORPUS_MAX_CHARS_PRODUCT = 200_000`, the product cap
filled round-robin by order position, whole files only, a file that does not fit is skipped and the
next is tried — all ADR 0158 §1/§2 as decided. Under budget, every document is included, as today.

### 5. Both evidence builders share the rule, with one accepted asymmetry

The clone-side `onboard._repo_evidence` now takes the connection's ticked `part_paths` (looked up via
`product_import._part_paths_by_url`) and calls the same `select_doc_corpus`, so tier 0 and the
incidents exclusion apply identically on both paths — closing defect 4. The one remaining, accepted
difference: `_repo_evidence` evaluates one repository in isolation, so it applies the per-repo cap
only; it has no product-wide view to apply `DOC_CORPUS_MAX_CHARS_PRODUCT` against, and does not try
to. Only `product_import._load_product_inputs` (DB-side, product-scoped) applies the product cap.
This is a real, permanent asymmetry, not a bug — `04-data-contracts.md`'s corpus paragraph is
corrected to state it rather than claim the two builders "can never see different corpora"
unconditionally.

### 6. The cache table is dropped, not left dormant

Migration `0059` drops `doc_selection_orders` and its index. A cache with nothing to cache is dead
weight that the next reader has to work out is unused — dropping it is cheaper than a comment saying
so.

## Consequences

- Every product redraws 01/03/12 once more after this change — the tier rule changed for every
  candidate, not just the incidents/tier-1 cases, so even a product whose repositories always stayed
  under the per-repo budget can see its document order shift (the round-robin product cap depends on
  order position, and a nested `AGENTS.md`/`CLAUDE.md` that previously got a tie-break bump at its own
  tier now sorts plainly by path within tier 2/3). This is the same one-time cost ADR 0158 already
  paid for its own renames and prompt-version bumps; it is not paid twice, and it is not a regression.
- No agent key, no cached row and no reasoning-effort tuning is needed for document ordering ever
  again. `doc_ranker`'s entry is removed from the workload-class config; nothing replaces it.
- The ADR 0143 guarantee — deleting and re-adding the same connection does not redraft an unrelated
  digest — is restored for document ordering specifically, closing the last route by which it could
  still be violated.
- `incidents/**` files are now structurally excluded from 01/03/12 at the one place both consumers
  read from, rather than relying on each consumer to apply its own filter correctly.

## Alternatives rejected

- **Key the cache on the document tree *and* the ticked parts.** Fixes defect 5 without fixing defects
  2 or 4; the cache row's cascade-delete lifecycle is still coupled to one connection's id, and the
  clone-side evidence builder still has no cache to consult during onboarding, before any connection
  row exists. The redraft-on-re-add loop and the corpus mismatch would both remain.
- **Give the clone-side evidence builder its own read-through cache.** Doubles the amount of
  cache-invalidation logic instead of removing it, and still leaves two selection code paths that can
  drift from each other — exactly the shape defect 4 came from in the first place.
- **Keep ranking as an optional refinement on top of the fixed order, applied only when a corpus is
  far over budget.** Reintroduces non-determinism exactly where the budget already makes it matter
  most (the round-robin product cap, which decides what survives at all), for a benefit ADR 0158's own
  rejected-alternatives section already priced as not worth a second stored artifact and its own gate.
