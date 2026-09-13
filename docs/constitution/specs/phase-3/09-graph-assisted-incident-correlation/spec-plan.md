# Spec Plan: Graph-assisted incident correlation

**Phase:** 3 — Production Diagnostics & Remediation (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** A9 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) (widen incident
correlation past exact-path-or-basename)
**Depends on:** [phase-3/01](../01-incident-learning-agent/spec-plan.md) (`IncidentLearningAgent`,
`IncidentRecord`) · `agent_core/context/codebase_map.py::CodebaseMap` (built, unit-agnostic, no
change of its own needed)
**Does not depend on:** [phase-3/08](../08-postmortem-observability-enrichment/spec-plan.md)
(unit A8 — enrichment is orthogonal to correlation width; both touch `IncidentLearningAgent` but
at different points in `execute`)
**Governing ADRs:** [ADR 0125](../../../../decisions/0125-incident-correlation-widens-to-one-hop-graph-adjacency-with-a-per-file-match-basis.md)
(read in full before this spec — the width, the match-basis shape, why `correct`'s gate does not
change, and the fixture-verification decision are all made there, not here) ·
[ADR 0121](../../../../decisions/0121-the-prompt-payload-is-the-one-hop-neighbourhood-the-blast-radius-score-stays-two-hop.md)
(one-hop precedent, `CodebaseMap` methods this spec reuses) ·
[ADR 0006](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md)
(deterministic scoring, confidence notes are part of the contract) ·
[ADR 0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
(surfaced, never enforced — the pattern this spec's `match_basis` follows for `correct`'s gate).
**Status:** `built` · 2026-09-13 · pytest 669 passed, 12 skipped · unit A9 · stream `agent-context`.

---

## Start here

- **What this delivers, in one sentence:** `IncidentLearningAgent` additionally matches a
  postmortem's file against a candidate file when they are one graph hop apart, records *how*
  each match happened on the resulting `IncidentRecord`, and changes nothing else — not
  `correct`'s refusal gate, not `blast_radius`, not the basename fallback.
- **Read before writing anything:** [ADR 0125](../../../../decisions/0125-incident-correlation-widens-to-one-hop-graph-adjacency-with-a-per-file-match-basis.md)
  in full (this spec's own Mode A record); this spec's **Review Notes** below;
  `agent_core/agents/incident_learning.py` in full; `agent_core/context/codebase_map.py::CodebaseMap.trace_dependencies`
  and `::get_relevant_edges`; `agent_core/agents/product_understanding.py:310-335` (the existing
  precedent for how an agent loads its own `CodebaseMap(map_file)` instance and degrades when the
  map file is missing or edge-less — as of 2026-09-12, when this spec was written, Incident Learning
  had no `CodebaseMap` dependency at all and this spec is what introduces one);
  `agent_core/context/context_bus.py::IncidentRecord`;
  `agent_core/cli/correct.py:51-59` (the refusal gate this spec does **not** touch) and
  `agent_core/agents/code_correction.py:193-206` (`past_incidents_json` — confirm before writing
  any code that `record.model_dump_json()` already serializes a new pydantic field with no prompt
  template change needed).
- **Test baseline:** record `uv run pytest` before the first edit.
- **Task split — two tasks, dependency order:** `tasks/01` — the one-hop matcher, the
  `match_basis` field, and the `CodebaseMap` load/degrade path inside `IncidentLearningAgent`.
  `tasks/02` — the fixture corpus (postmortem `.md` files + a fixture `codebase-map.json` slice)
  proving the matcher end to end, confirming `match_basis` reaches the correction prompt with no
  template change, and the docs/map/status close-out.
- **Out of scope (named so a task does not drift into it):** any change to `correct.py`'s refusal
  gate (ADR 0125 §4 — explicitly rejected); any change to `blast_radius`,
  `--require-patch-approval-if-blast-radius-exceeds`, or RICE (untouched, per ADR 0125
  Consequences); two-hop matching (ADR 0125 §1 — explicitly rejected); the observability
  enrichment field from A8/ADR 0124 (`enrichment` — orthogonal, do not conflate with
  `match_basis`); wiring a live `incidents/` directory or any inbound alert route (units A2/A11 —
  untouched); verifying against a real production postmortem corpus (named as this spec's own
  unverified follow-up, not required to close it — ADR 0125 §5).

---

## Problem

`IncidentLearningAgent.execute` correlates a postmortem's `files` frontmatter against
`candidate_files` (the diff's modified files, plus Change Impact's `modified_files`/
`related_files` when available) with exactly:

```python
matched = sorted(
    f for f in files
    if f in candidate_files or Path(f).name in candidate_basenames
)
```

(`incident_learning.py:118-121`). A postmortem naming a file that was later renamed to a different
basename stops matching, silently — no blind-spot note, no log line, nothing. `CodebaseMap`, the
same dependency graph `ProductUnderstandingAgent` already loads every run, is never consulted
here even though `IncidentLearningAgent` runs inside every workflow that already has
`codebase-map.json` on disk.

`agent-cli correct`'s only safety brake before it runs Code Correction is "no past incident
matched → do nothing" (`correct.py:57-59`). Widening the match is a deliberate change to *when
that brake fires*, which is why this was deferred out of ADR 0122's session and given its own
Mode A rather than being folded in as a bug fix.

## Verified Decisions

| # | Decision | Where |
|---|---|---|
| VD1 | Width is **one hop only** — `CodebaseMap.trace_dependencies([incident_file], max_depth=1)`, reusing the existing method rather than adding a new traversal | ADR 0125 §1 |
| VD2 | **No** `nearest`/`limit` cap on the match check — it is a bounded per-file boolean test, not a prompt payload | ADR 0125 §1 |
| VD3 | The basename fallback (`Path(f).name in candidate_basenames`) stays exactly as it is today | ADR 0125 §2 |
| VD4 | `IncidentRecord` gains `match_basis: Dict[str, str] = {}`, keyed by each entry in `matched_files`, valued `"exact_path"` \| `"basename"` \| `"graph_neighbor"` | ADR 0125 §3 |
| VD5 | `correct.py`'s `if not context.past_incidents: return 0` gate is **not** modified — no second, stricter threshold is added | ADR 0125 §4 |
| VD6 | `match_basis` reaches the correction prompt via `IncidentRecord.model_dump_json()`, already called in `code_correction.py` — **no prompt template edit is a decision this spec makes**; `tasks/02` confirms this by test, it does not add a template change | ADR 0125 §4 |
| VD7 | Verification is against a **fixture corpus** built in `tasks/01`/`02`, explicitly labelled as fixtures in this spec's Review Notes and every Evaluation Criterion — never reported as verification against real postmortems | ADR 0125 §5 |
| VD8 | `IncidentLearningAgent` loads its own `CodebaseMap(repo_root / "codebase-map.json")` instance, mirroring `ProductUnderstandingAgent`'s existing load/degrade pattern (missing file or zero edges → graph-adjacency matching contributes nothing, no exception, existing exact/basename matching is unaffected) | ADR 0125 (Context), precedent in `product_understanding.py:316-330` |

A task file that phrases any of VD1–VD8 as a fork is a defect in the task file — offering a coding
model the cheap branch of a closed decision guarantees the cheap branch.

## Review Notes

*(what a reviewer should check against this spec's success criteria — read before approving any
task's completion)*

1. **`match_basis` must be keyed per matched file, never collapsed to one label per record** — a
   record with one `exact_path` hit and one `graph_neighbor` hit must show both, not the weaker or
   the stronger of the two (VD4). Check this by constructing a fixture with a mixed-confidence
   match and asserting the dict has two distinct values, not by asserting the dict is merely
   non-empty.
2. **`correct.py` must be untouched by `git diff --stat`** for this spec's task files — VD5 is a
   negative requirement (nothing added), and the easiest way to violate it quietly is to "just
   also" tighten the refusal while touching the surrounding agent files. Check the diff, not the
   test suite, since a stricter gate could still pass every existing test.
3. **The graph-adjacency path must degrade, not raise, when `codebase-map.json` is absent or has
   no edges** — same shape as `ProductUnderstandingAgent`'s existing confidence-note pattern
   (ADR 0006). A repo with no map at all must behave exactly as it does today: exact-path and
   basename matching only, `match_basis` values of `"exact_path"`/`"basename"` only, never an
   exception surfacing to `correct`/`impact`/`native`.
4. **Every Evaluation Criterion in both tasks that claims "verified" must name the fixture it ran
   against.** Neither task file, nor the implementation-log entry closing this spec, may say
   "verified" without qualifying it as fixture-based — VD7 is a documentation discipline as much
   as a code decision, and the failure mode ADR 0122 already flagged once (an earlier session
   almost reported fixture coverage as general coverage) must not repeat here.
5. **`enrichment` (A8/ADR 0124) and `match_basis` (this spec) are independent fields on the same
   model** — a task must not read or set one while documenting the other, and the fixture corpus
   built here should not silently reuse A8's fixture postmortems in a way that conflates the two.

## Decisions Required Before Implementation

**None.** All four open decisions (width, basename survival, match-basis shape, `correct`'s gate)
plus the fixture-verification question are closed by [ADR 0125](../../../../decisions/0125-incident-correlation-widens-to-one-hop-graph-adjacency-with-a-per-file-match-basis.md),
recorded as VD1–VD8 above.

## Constitutional alignment

- **N17 / Mode A discipline:** this spec was written in a decision-only session; no production
  code was touched to produce it.
- **ADR 0006:** graph-adjacency matching is deterministic (`trace_dependencies` is pure graph
  traversal, no LLM call); `match_basis` is the confidence-note-equivalent this unit's audit
  finding explicitly asked for.
- **ADR 0039 pattern reuse:** `match_basis` surfaces a confidence signal without adding a new
  enforced threshold — the same shape as staleness being shown, not budgeted.
- **K1:** no new seam is crossed — `IncidentLearningAgent` gains a dependency on the same
  `CodebaseMap` class `ProductUnderstandingAgent` already depends on; no new ADR is owed beyond
  0125 itself, which already names this as a K1-shaped record (see its header).
