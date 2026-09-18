# 0158. The product description reads the whole mirrored corpus under a budget, not the README alone

**Status:** Accepted
**Date:** 2026-09-18
**Unit:** gap G4 follow-up (catalogued in [unit-catalog.md](../roadmap/unit-catalog.md) § *Cross-cutting gaps still open*) · stream `agent-context`
**Amends:** [ADR 0135](0135-the-product-description-is-derived-from-product-scoped-stored-inputs-not-from-one-repositorys-clone.md)
§1's third bullet — "each connection's `README`-class files" becomes "each connection's mirrored
documentation, under a character budget". Everything else in ADR 0135 stands: the derivation is
product-scoped (§1), runs DB-side off the clone (§2), and the `input_digest` gate, the content-hash
version bump and D3's staleness recompute are unchanged (§3).
**Builds on:** [ADR 0075](0075-the-documentation-mirror-holds-a-durable-verbatim-copy-of-customer-docs-a-named-exception-to-adr-0015.md)
(the mirror this reads), [ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
§2 (the input-digest gate this must not break), [ADR 0143](0143-baseline-input-documents-identify-a-repository-by-remote-url-and-scan-root-never-by-connection-id.md)
(repository identity), [ADR 0142](0142-the-parts-tree-is-a-real-tree-breadth-first-folders-to-depth-3-per-node-confirmation-and-an-honest-empty-state.md)
(the parts tree whose ticks order the corpus), [ADR 0122](0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md)
(why an unbounded input is not an option).

## Context

On 2026-09-17 `Mikhil1990/personalAgent` was onboarded into production (org PocketGrid) and
`understand-product` was run eight times. The production database held, for that connection:

| | |
|---|---|
| `doc_mirror_files` | **6 rows, 54,803 characters** — `CLAUDE.md` and five files under `docs/`, including a 7,736-character product brief |
| `baseline_sections` | 01, 03, 12 — all `v6`, all **`ratified`** |

Derived §01 says, verbatim:

> *"The repository has no README, so the description above reflects the owner's stated profile of the
> product; no additional documentation was available at the time this baseline was drafted."*

That sentence is false, and it was ratified. The interview then asked the owner three questions its
own mirror already answered — what the product does and who it is for, what the main programming
language is (for a repository with 20 `.kt` and 13 `.py` files), and which cloud hosts it (for a
repository containing `deploy/f14-cloud-run.sh`) — each citing "no evidence was captured" as its
reason. The owner answered the language question **None → `__unknown__`**, so the ratified product
description names no stack at all.

**One filter caused all of it.** `product_import._connection_readme_files` kept a mirrored row only
when its path had no `/` **and** started with `readme`. `CLAUDE.md` was dropped (top level, wrong
name); every `docs/*.md` was dropped (contains a `/`). That filtered list was the entire documentary
input to sections 01/03/12, and — through `cli/onboard.py::_product_evidence`, which reshapes the
same loader — to the interview as well.

The asymmetry was already visible in the code. `onboarding.discover_doc_mirror_files` collects
broadly and deliberately: `docs_bridge.DEFAULT_DOC_ROOTS` recursively, minus `archive/`, plus
top-level `README*`/`CONTRIBUTING*`/`CHANGELOG*`/`AGENTS*`/`CLAUDE*`. The mirror stored all of it.
One consumer read all of it — `repo_profile_deriver`'s drafting-by-subtraction pass, whose output
cites `docs/seed-session-prompt.md` and `CLAUDE.md` by name with real content. The baseline deriver
and the question generator read one slice.

**Why this cannot simply be widened.** Two real scales bound any fix:

- `personalAgent`: 6 documents, 54,803 characters — everything fits.
- This repository: **744 tracked `.md` files, 9.9 MB**; 644 of them qualify for the mirror, totalling
  9,204,254 characters. Roughly 2.3 million tokens — past even the model's 1,040k-token window,
  and far past what is worth re-sending for three sections on every redraft.

So the corpus has to be bounded, and *which* documents survive the bound has to be decided.

## Decision

### 1. The input document carries the repository's documentation, whole files only

`repositories[].readme_files` becomes `repositories[].doc_files`, filled from **every**
`doc_mirror_files` row for that connection rather than a prefix-filtered subset.

**Whole files, never a truncated one.** A document cut mid-sentence reads to the model as a complete
one, and a confidently wrong section is worse than a thin one. A file that does not fit is skipped
and the next is tried, so the budget fills rather than stopping at the first oversized document.

**Skipping is never silent.** Each repository entry carries `omitted_doc_paths`, and the 01/03/12
prompts are told what it means: where it is non-empty the model has seen *some* of this repository's
documentation and must not write that documentation was unavailable. The failure this ADR exists to
fix was a model asserting an absence it had no way to know about; replacing it with a quieter version
of the same assertion would fix nothing.

**An empty entry still exists.** ADR 0135's Review Note 3 rule is unchanged and now applies to
`doc_files`: a connection that mirrored nothing is a named entry with an empty list, never an omitted
one.

### 2. The budget is two constants, and the order is model-ranked but cached

```
DOC_CORPUS_MAX_CHARS_PER_REPO = 120_000    # ~30k tokens
DOC_CORPUS_MAX_CHARS_PRODUCT  = 200_000    # ~50k tokens
```

**These are not a context-window limit.** GLM-5.3-flash takes a 1,040k-token context (Fireworks
model page); 200,000 characters is roughly 50k tokens, about 5% of it. *An earlier draft of this
ADR, written the same day, said "about 40% of a 128k window". The window figure was wrong — it was
never checked against the provider — and is corrected here before the ADR was committed.* The caps
are a choice about focus, latency and per-run cost: the corpus is re-sent for each of 01/03/12 on
every redraft, and a description drawn from a product's best 50k tokens of documentation reads
better than one drawn from all of it. They may be raised on evidence that the cut drops documents
that matter; nothing structural prevents it.

**Two numbers rather than one, because they answer different questions.** The per-repo cap is
fairness: without it a single 9.9 MB documentation tree takes the whole allowance and a small sibling
repository's README is never read. The product cap is safety: a per-repo cap alone has no ceiling,
and grows without limit as repositories are added. The product cap is filled **round-robin by rank
position** — every repository's first-ranked document, then every repository's second — so one
repository's forty-third design note can never displace another repository's README.

**When the corpus fits, nothing else happens.** `personalAgent` is under the per-repo cap, so every
document comes through whole with no ranking call and no cache lookup. That is the common case.

**Over budget, a model chooses the order — and the choice is stored.** The ranking pass is shown each
document's path and its opening 300 characters and returns a ranked path list. A model asked to rank
the same list twice does not answer identically, and sections 01/03/12 are gated on an `input_digest`
that must be byte-identical for an unchanged product (ADR 0048 §2) — a non-deterministic selection
would redraft the description, bump `version` and re-stale every human signature on every run, which
is the loop ADR 0135 and ADR 0143 each had to fix once already. So the ranking is cached in
`doc_selection_orders`, keyed by a `tree_hash` over each mirrored file's path and `content_hash`
(migration `0058`). Same tree → same stored order → same document → same digest → no call and no
redraft. A changed tree is exactly when a re-rank is warranted.

The ranking is **advisory, never a dependency**: no credential, a failed call, a malformed reply or
an unwritable cache all fall back to `doc_corpus.fallback_order`, which is a complete deterministic
order on its own. `_load_product_inputs` is read by `_product_evidence` on paths that never draft and
may legitimately have no LLM credential; raising there would turn a missing key into a failure on a
path that needs no model.

**Rejected: an LLM triage pass with no cache.** It costs a call every run, it can truncate (ADR 0122),
and its non-determinism is the redraft loop arriving by a third route.

### 3. The mirror takes every top-level document, not five names

`DOC_MIRROR_TOPLEVEL_PREFIXES` is retired as a filter. Every root-level file with a documentation
extension is mirrored. `personalAgent`'s root holds a 26,014-character
`personal_context_graph_coding_build_brief.md` that the name allowlist made invisible to the product
brain no matter how good it was.

`DOC_MIRROR_EXTENSIONS` and the 1 MiB per-file ceiling are unchanged — the extension allowlist is
what still keeps arbitrary non-documentation text out of the mirror, and ADR 0075's custody boundary
is unmoved. `agents`/`claude` survive as `DOC_MIRROR_AGENT_FILE_PREFIXES`, a **statistic** rather than
a filter: unit D9 needs the count, not the exclusion.

### 4. A ticked part's documents are read first

Where the owner has ticked parts in the Product tree (ADR 0142), documents under a ticked part's
`path` sort ahead of everything else, and the ranking pass sees them first. Their own statement of
what the product is made of is the best ordering signal the platform holds, and it costs nothing. A
part covering a whole repository contributes no path — it prefers nothing over anything, which is
correct.

### 5. `scan_root` leaves the input document

`scan_root` filters nothing. Indexing always covers the whole checkout —
`agents/onboarding.py` says so outright — and it defaults to `"src"` for every connection. Naming it
in the document made §03 report "(note the scan root `src`)" about a repository with no `src/`
directory: a meaningless value presented to a human as a fact, inside text they then ratified.

It is **not** removed from the schema and **not** removed from `_repo_identity`, where it does real
work: `remote_url` alone is not unique and the same remote under two scan roots is a legitimate
monorepo split (ADR 0143). The loader entries are sorted on the identity that still carries it, then
projected without it.

Whether the column should exist at all is a larger question — the parts tree's per-part `path` is the
same idea, wired to the UI and actually meaningful — and is deliberately **not** decided here.

### 6. Identifiers are copied, never retyped

§03 of the production baseline contains `https://github.com/Mikhel1990/personalAgent` — *Mikhel*, not
*Mikhil*. §01 has it right. The URL is a stored fact passed verbatim into the input document; the
model retyped it. All three prompts now carry a rule that every identifier — repository URLs, file
paths, block and seam keys, endpoint paths, product and component names — is copied
character-for-character from the input document and never reconstructed.

A **hard post-check**, rejecting generated text whose identifiers do not match the input, is not
decided here. Nothing today validates derived prose against the facts it was given (the only filtered
output is `realized_by`, and only on the repository-scoped reporting path), so that would be a new
guarantee with its own failure modes, and it needs its own ADR.

### 7. §11's loader is untouched

`_connection_incident_files` keeps its `incidents/` prefix, its whole-corpus read, and its own
digest. The two must move independently: a changed document must not redraft §11, and a new
postmortem must not redraft 01/03/12 (ADR 0136 §1). §11 is uncapped and unranked on purpose — a
postmortem set is bounded by nature in a way a documentation tree is not.

## Consequences

- A product is described from its owner's actual documentation. `personalAgent` goes from 0 to 7
  documents and 89,620 characters of real input (6/54,803 as production held it on 2026-09-17; the
  seventh file is §3's widening).
- The interview stops asking for facts the mirror already holds. Both evidence builders — the
  clone-side `_repo_evidence` and the DB-side `_product_evidence` — now feed from the same selection,
  so they can never look at different corpora. That asymmetry was half the bug.
- **Every product redraws 01/03/12 exactly once.** Renaming `readme_files` → `doc_files`, dropping
  `scan_root` and bumping `prompt_version` (01→5, 03→5, 12→4) each move the `input_digest`. Human
  signatures against those sections go stale once, as ADR 0047 §2 and D3 intend. This is the price of
  the fix, paid once, not a regression.
- One new table and one migration (`0058_doc_selection_orders`), cascade-deleted with its connection.
  It is a cache: a missing or stale row costs one ranking call, never correctness.
- A repository over the per-repo cap costs one extra small model call the first time its documents
  change, and none thereafter.
- `repo_profile_deriver` still passes its **whole** mirror set with no budget at all
  (`assemble_input_document(codebase_map=…, mirror_files=…)`). On a 9.2 MB documentation tree that is
  a real exposure. It is out of scope here — it is a different pass with a different contract (the
  mirror is its *exclusion* list, not its source) — and is recorded rather than quietly fixed.

## Alternatives rejected

- **Keep the README filter and widen only the name test.** Fixes `CLAUDE.md`, still drops every
  `docs/**` file — which is where the product brief lived in the one piece of real evidence we have.
- **One budget, not two.** Either unbounded across repositories, or a single cap that a monorepo's
  documentation tree consumes entirely before any sibling repository is read.
- **Summarize each repository first, then describe the product from the summaries.** The right shape
  at scale, and the owner's own suggestion. Rejected *for now*, not on merit: the per-repository
  summary is model output, so feeding it to the product pass reintroduces the redraft loop unless the
  summary is itself stored and gated by its own per-repository digest. That is a second stored
  artifact, a second gate and a second migration — its own unit, on the evidence that the budget is
  actually binding for a real customer.
- **Truncate a document to fit.** A half-read document is indistinguishable from a whole one to the
  model, and produces confident statements about content it never saw.
- **Merge the two mirror loaders into one parameterized helper.** Explicitly refused by the
  `_connection_incident_files` docstring and by ADR 0136 §1: the digests must move independently.

## Amendment (2026-09-18) — §2's model ranking and cache are retired; the order is a fixed rule

[ADR 0161](0161-document-selection-order-is-a-fixed-rule-not-a-model-ranking.md) replaces this
section's "the order is model-ranked but cached" with a fixed, deterministic tiering rule and drops
`doc_selection_orders` (migration `0059`). A 2026-09-18 review found the cache did not actually close
the redraft loop this ADR built it to close — a delete-and-re-add of the same connection still
cascade-deleted the cache row and re-ranked, and the cache key covered the document tree but not
ticked parts, so ticking a part after a ranking was cached had no effect. It also found `incidents/**`
rows leaking into the 01/03/12 corpus and the wrong tier-1 (root-file) ordering, both fixed by ADR
0161's rule rather than by this section's mechanism. Everything else here — whole files only,
skip-and-continue, the two budget constants, ticked parts first, `scan_root` out of the document,
verbatim identifiers, §11's independent loader — stands unchanged.
