# 0241. The brief pre-ticks level 1's repo checkboxes; the keyword join stays the ceiling

**Status:** Accepted
**Date:** 2026-10-01
**Unit:** **U47** ([unit-catalog.md](../roadmap/unit-catalog.md)) · stream `agent-context`
**Request:** [09-level-1-follows-the-briefs-repo-list](../constitution/requests/09-level-1-follows-the-briefs-repo-list/request.md) — contract row **C1**
**Scopes:** spec [phase-b/90](../constitution/specs/phase-b/90-level-1-follows-the-briefs-repo-list/spec-plan.md)
**Amends:** [ADR 0177](0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md)
§1 — only the sentence "seeded from `dispatch.repos`". Everything else in 0177 §1 (an empty ratified set is
legal; `predicted` touches come from the ratified set; the cut-once check ignores withdrawn packets) stands.
**Builds on:** [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
§1–§2 (the level-1 join is over-inclusive, LLM-free, and always opened for a human),
[ADR 0194](0194-the-feature-brief-is-one-living-dossier-scoped-document-drafted-in-the-persona-passs-own-call-and-stored-as-one-json-column-on-dossiers.md)
(the feature brief, with its `touches.repos`, is drafted in the `open-dossier` job),
[ADR 0182](0182-submitting-a-work-request-opens-the-level-1-gate-at-the-intake-route-not-the-job.md)
§1 (the gate opens at intake; the job refreshes it while it is pending).
**Does not re-open:** the keyword join and its output (ADR 0094 §1, ADR 0177 §2 — option (c), an LLM
matching pass, stays rejected); the no-match label (ADR 0177 §2); withdrawing a dropped hand-off
(ADR 0177 §4); the ratify-at-the-gate pattern and a re-decision superseding (ADR 0100 §3/§6); the
"being computed" guards on approval (ADR 0185 §2); the brief as one JSON column on `dossiers` (ADR 0194).

## Context

Correction-ledger finding #12 ([product-brain-and-repo-docs-correction.md](../status/product-brain-and-repo-docs-correction.md),
item B4): *"Level 1 ignores the brief's own repo list. The brief said only personalAgent is touched;
level 1 matched by keyword and cut a hand-off for both repos."*

The level-1 card seeds its repo checkboxes from `dispatch.repos`, the keyword join's output
(`agent_monitoring/level_1.py::compute_level_1_dispatch`, `Dossier.tsx` repo set). The join is
over-inclusive by design and runs before any model has read the request. The brief — drafted later by
the `open-dossier` job in the same model call that proposes the personas — names the repos the feature
likely touches, but nothing on the level-1 path reads it. So a PM who approves as shown gets a hand-off
for every repo whose blocks matched a keyword.

## Decision

**The brief informs which proposed repos are ticked; the keyword join's repo list stays the ceiling.**

- A repo is ticked **iff** it is in the join's list (`dispatch.repos`) **and** the brief names it.
- If the brief gives no usable repo, every proposed repo is ticked, as today. "No usable repo" means no
  brief repo is both matched to a connection and in `dispatch.repos` — this includes a failed or absent
  brief, and a brief that names only repos the join did not propose (owner, request 09 statement #5).
- The join is not changed and does not read the brief. The ticks are a seed; the PM still sees every
  proposed repo and can tick or untick any of them before approving (ADR 0177 §1's trim-or-restore).
- A repo the brief names that the join did not propose is never added — the card shows it as a note.

The data path, the matching rule and the card's wording are implementation decisions recorded in
spec phase-b/90's *Verified Decisions* (contract rows C2–C9 and owner statements #3–#5).

## Rejected alternatives

- **The brief replaces the join's list.** Loses the join's over-inclusion (ADR 0094 §1): a repo the model
  forgot would never reach the PM's eye.
- **The brief removes repos automatically, with no human tick.** A human sits at every level-1 gate
  (ADR 0094 §2); a silent removal skips them.

## Consequences

- ADR 0177 §1's "seeded from `dispatch.repos`" now reads "seeded from `dispatch.repos`, ticked per
  ADR 0241".
- Approving the card as shown cuts hand-offs only for the repos the brief and the join agree on, unless
  the brief gave no usable repo.
- A caller that omits `ratified_repos` still gets the join's full list — the server does not default to
  the brief (spec phase-b/90 VD7).
