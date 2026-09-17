# Spec Plan: Graph-assisted incident correlation

**Unit:** A9 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) (widen incident

**Status:** `built` · 2026-09-13 · pytest 669 passed, 12 skipped · unit A9 · stream `agent-context`.

---

## Start here

The IncidentLearningAgent now also matches a postmortem file to a candidate file when they are one graph‑hop apart, recording the match reason (`exact_path`, `basename`, or `graph_neighbor`) in the IncidentRecord. This widens correlation to catch renamed or moved files without altering existing exact‑path or basename matching, and without changing the refusal gate or blast‑radius logic.

---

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

## Success Criteria



## Governing ADRs

- [0041-phases-are-replaced-by-a-flat-catalog-of-independent-units](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md)
- [0125-incident-correlation-widens-to-one-hop-graph-adjacency-with-a-per-file-match-basis](../../../../decisions/0125-incident-correlation-widens-to-one-hop-graph-adjacency-with-a-per-file-match-basis.md)
- [0121-the-prompt-payload-is-the-one-hop-neighbourhood-the-blast-radius-score-stays-two-hop](../../../../decisions/0121-the-prompt-payload-is-the-one-hop-neighbourhood-the-blast-radius-score-stays-two-hop.md)
- [0006-deterministic-scoring-split-from-llm-narrative](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md)
- [0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
