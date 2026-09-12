# 0125. Incident correlation widens to one-hop graph adjacency, with a per-file match basis

**Status:** Accepted
**Date:** 2026-09-13
**Unit:** A9 — graph-assisted incident correlation · spec
[phase-3/09](../constitution/specs/phase-3/09-graph-assisted-incident-correlation/spec-plan.md) ·
stream `agent-context`
**Builds on:** [ADR 0121](0121-the-prompt-payload-is-the-one-hop-neighbourhood-the-blast-radius-score-stays-two-hop.md)
(`CodebaseMap.get_relevant_edges(files, nearest=, limit=)`, and the precedent that one hop and
two hop are deliberately different things in this codebase), [ADR 0006](0006-deterministic-scoring-split-from-llm-narrative.md)
(every number/classification a human sees is deterministic, `confidence_notes` is part of the
contract, not a nicety), [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
(a signal is surfaced to a human, never silently enforced as a new gate).
**Deferred out of:** [ADR 0122](0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md)
§"Alternatives rejected" — this widens which incidents `agent-cli correct` acts on, a behaviour
change, not plumbing, and was deliberately not landed alongside that session's client fix.
**Closes:** **G3.2** from [the context-sharing audit](../status/context-sharing-audit-2026-09-12.md)
(`incident_learning.py:100-103` is exact-path-or-basename only; the dependency graph already
loaded in the same run is never consulted).

## Context

`IncidentLearningAgent.execute` correlates a postmortem's declared `files` against the current
run's `candidate_files` with exactly `f in candidate_files or Path(f).name in
candidate_basenames` (`incident_learning.py:118-121`). A postmortem whose file was renamed to a
different basename — not just moved — silently stops matching anything, and nothing reports that
it happened.

`CodebaseMap` already loads the full dependency graph in the same run
(`get_relevant_edges(files, nearest=, limit=)`, ADR 0121), so a graph-neighbourhood check needs no
new index and no new dependency.

**The audit's "survives renames" framing needs a correction, made explicit here so a later reader
doesn't take it more literally than it holds.** If a file is genuinely renamed, its old path is
gone from the current graph entirely — no adjacency query can find a node that no longer exists.
What a graph-adjacency check actually buys is broader than rename recovery: "this incident's file
is a structural neighbour of a file being changed today." That will catch some renames where
nearby code still imports similarly, but it is a general proximity heuristic, not a
rename-specific one — which is exactly why its width and its confidence labelling (§§1, 3 below)
needed a decision, not a one-line fix.

**Why this is Mode A and not a quick fix:** widening the match changes which incidents
`agent-cli correct` acts on. That command's "refuses to act when no incident matches" safety
property (audit W4, by design; `correct.py:57-59`) starts firing on different inputs — more
incidents will have a non-empty `matched_files`, so `correct` proceeds to Change Impact + Code
Correction more often than it does today, on a signal weaker than an exact path or basename hit.

## Decision

**Four decisions, closed together:**

### 1. Width: one hop, no additional cap

An incident file matches a candidate file if they are direct graph neighbours — one edge apart —
via the existing `CodebaseMap.get_relevant_edges`. Two hop (matching `blast_radius`'s depth) is
rejected: ADR 0121 already drew a line between one hop (what's close enough to matter for a
payload) and two hop (`blast_radius`'s separate, unmoved scoring depth), for a reason that applies
here with more force — this signal feeds a safety-relevant refusal, not just prompt content.

No `nearest`/`limit` cap is needed. Those parameters exist in `get_relevant_edges` to bound
*prompt payload size* across potentially thousands of edges (ADR 0121 §1); here the check is a
bounded, per-file boolean test — one incident's own (typically short) `files` list against the
candidate set — with no unbounded list ever assembled or shown to a model.

### 2. The basename fallback survives, unchanged

`Path(f).name in candidate_basenames` stays exactly as it is. It is cheap, precise (same
filename, different directory) and already the mechanism that catches a pure `git mv`. Nothing
about adding graph adjacency requires touching it.

### 3. Match basis is recorded per matched file, not per record

`IncidentRecord` gains:

```python
match_basis: Dict[str, str] = Field(default_factory=dict)
```

keyed by each entry in `matched_files`, valued `"exact_path"` | `"basename"` | `"graph_neighbor"`.
A record-level single label was rejected: a record with one exact hit and one graph-only hit would
read identically to an all-graph-only record, which is precisely the loss ADR 0006's
`confidence_notes` precedent exists to prevent — *"a deterministic score with unstated blind spots
is more dangerous than no score"* applies just as much to a match that can't say how it matched.
Default `{}` needs no migration and no change to any existing test fixture or caller that
constructs an `IncidentRecord` without it.

### 4. `correct`'s refusal gate does not change; the new signal is surfaced, never enforced

`correct.py:57-59`'s `if not context.past_incidents: ... return 0` stays byte-for-byte. It will
fire less often — that is the intended effect of widening the match, not a side effect to work
around. No second, stricter gate is added on top of it (e.g. "graph-only matches don't count").
`match_basis` rides into the incident JSON already embedded in the correction prompt
(`correct.py` builds the prompt from `context.past_incidents`), so both the human reading the
`CHANGE IMPACT REPORT` output and the LLM doing the correction can see when a match is
`graph_neighbor`-only versus `exact_path`, and judge accordingly — the same "surface, never
silently enforce a budget" pattern ADR 0039 already established for blocking-edge staleness,
applied here to match confidence instead of freshness.

### 5. Verification: a fixture corpus, named as a fixture

This repo has no `incidents/` directory, so no widened match can be verified here against real
postmortems. The spec's first task builds a small fixture corpus (fixture postmortem `.md` files
+ a fixture `codebase-map.json` slice) under `tests/`, exactly as ADR 0122 and the A8 spec
(phase-3/08) already did when this repo had the same gap. The spec's Evaluation Criteria and
Review Notes say plainly that this proves the matcher's logic against constructed graph
adjacency, not real-world precision on real incidents — "verified against fixtures" must never be
reported later, by this session or a following one, as simply "verified."

## Alternatives rejected

- **Two-hop width, matching `blast_radius`.** More recall, but on a signal that already gates a
  safety-relevant refusal — the wrong place to prefer recall over precision, and it collapses a
  distinction (one hop vs. two hop) ADR 0121 just finished drawing for the opposite reason.
- **A stricter `correct` gate that discounts graph-only matches** (only exact/basename matches
  count toward the refusal check; graph-only matches surface but don't unblock). Rejected: it
  reintroduces a second confidence threshold, hand-picked rather than derived, duplicating the
  "surfaced, not enforced" job `match_basis` already does by being visible in the prompt — and it
  is exactly the kind of budget/threshold ADR 0039 already rejected for the structurally similar
  staleness signal.
- **A single record-level `match_basis: str`.** Simpler, but hides a mixed-confidence record
  behind one label — the same information loss ADR 0006 already ruled out for
  `confidence_notes`.
- **Waiting for a repo with a real `incidents/` directory before writing any spec.** Leaves G3.2
  open indefinitely with no forcing function; the fixture-corpus precedent from ADR 0122/A8 makes
  "build it, verify against fixtures, say so plainly" the cheaper and already-proven path.

## Consequences

- `IncidentRecord.matched_files` can now include files an incident's frontmatter never literally
  named — a reviewer must read `match_basis` to know why a file is in that list.
- `agent-cli correct` will trigger its full PU → Incident Learning → CIA → Code Correction loop on
  a strictly wider set of diffs than today. This is the point of the unit, not a regression to
  guard against.
- `map/04-data-contracts.md`'s `IncidentRecord` field list gains `match_basis`, with its default
  and vocabulary documented there.
- No change to `blast_radius`, `--require-patch-approval-if-blast-radius-exceeds`, RICE, or any
  stored score — this ADR touches only incident correlation.
- **Unverified until a real `incidents/` directory exists somewhere this runs**: real-world
  precision/recall of the one-hop match. Tracked as this spec's own named follow-up, not silently
  dropped.
