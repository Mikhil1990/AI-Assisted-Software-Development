# 0233. Repo docs are written by AI and verified by code through a link index; part descriptions come from them

**Status:** Accepted — owner rulings 2026-09-30 (discovery session, docs lane, stream `agent-context`); nothing built — unit U41; §1–§2 amended by [ADR 0244](0244-understanding-reads-every-ticked-folder-in-full-writes-routes-as-seams-and-folds-nested-parts.md) (2026-10-02: ticked folders read in full with a skip check, no per-repo cap; non-code file links checked against the clone)
**Date:** 2026-09-30
**Request:** [05](../constitution/requests/05-product-brain-and-repo-docs-from-code/request.md)
**Amends:** [ADR 0141](0141-product-shows-a-parts-tree-understanding-re-runs-on-a-click-or-a-new-repo-never-on-a-push.md)
§3 (the "Re-run understanding" click re-reads the repos whose repo docs are stale, §4 below).
**Extends:** [ADR 0159](0159-a-block-is-a-ticked-part-at-folder-grain-and-understand-product-writes-the-roster.md)
§1 (a part block's `purpose` comes from the repo docs, §3 below);
[ADR 0006](0006-deterministic-scoring-split-from-llm-narrative.md) (AI narrates, code checks).

## Context

Section 05's part descriptions are a template ("Realizes the {role} part at `{path}` of the
repository at {url}", `product_import.py::propose_part_block`), which is what let level-1 keyword
matching pull agentWhatsAppInterface into request `422e003c`. The owner's ruling: "we do need AI to
read but use code base to verify things from code". This repo already runs the pattern for its own
docs — the docs↔code bridge that maps each doc section to the code files it describes.

## Decision

### 1. AI reads and writes; code verifies every statement through a link index

The repo docs are written by an AI pass over the per-run clone and its codebase map. Every statement
links to the files and symbols it came from. A **link index** (doc section ↔ file / symbol) is stored
with the repo docs. Code — not the model — checks each link against the codebase map; a statement
whose link does not resolve is dropped or marked *unverified* before it is stored. What the codebase
map already knows without a model (structure, entry points, routes) is filled by code, not narrated.

### 2. Bounded

The AI pass is capped per repository (parts, files read per part, tokens), within the non-code
workload classes of ADR 0116 and the budget rules of ADR 0122. The caps and the class are the spec's.

### 3. Part descriptions come from the repo docs

Each ticked part's `purpose` in the roster (§05) is the repo docs' "what this part does" for that
path, replacing the template sentence. Level-1 matching improves with no change to level 1 itself.

### 4. When it is written and when it goes stale

- **Written by AI** on the moments ADR 0141 already allows: a repo's first read, a new repo, and the
  admin's "Re-run understanding" click. Never on a push.
- **Links checked by code on every read**, including a push-triggered re-read — no AI. A changed or
  deleted file marks exactly the repo-docs sections that link to it as **stale**. That mark is the
  staleness signal; it is surfaced, never enforced (ADR 0039).
- **The click re-reads stale repos first.** "Re-run understanding" re-reads each repo whose repo docs
  have stale sections before rewriting those sections, so nothing is rewritten from an old copy of the
  code. This changes ADR 0141 §3's "without re-reading any repo".
- A fourth moment, a shipped feature's close, is [ADR 0235](0235-a-shipped-feature-updates-only-what-it-changed-in-the-repo-docs-and-the-product-brain.md).

## Rejected

- *No AI, code map only*: part descriptions stay as thin as today.
- *AI only, no link check*: the model can invent — the failure this request exists to fix.
- *Keep ADR 0141 §3 as is*: the click would rewrite stale sections from the last stored read.

## Consequences

- Build and test commands are read from build files, never run (ADR 0153 §5 unchanged).
- The mirror's own freshness still depends on the push path being deployed (unit R1 `tasks/03`).
