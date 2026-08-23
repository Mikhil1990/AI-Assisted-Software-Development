# Task 01: Deterministic Reduction Pass

**Spec:** [Compliance & Architecture Audit](../spec-plan.md) — Implementation Plan steps 1–3
**Depends on:** **Decision 1 (the reduction strategy) — the spec states everything else follows
from it. Do not begin without it.**

---

## Steps

1. Create the audit module under `agent_core/`. This pass makes **no LLM call whatsoever**.
2. Load `codebase-map.json` via `CodebaseMap` (`agent_core/context/codebase_map.py:53`) and
   the rules via `ProductRules` (line 154).
3. Compute structural findings using the primitives that already exist —
   `compute_degrees()`, `get_keystones(min_degree, limit)`, `get_relevant_edges(files)`. These
   are the reduction primitives; do not add new `CodebaseMap` methods for whole-repo scope,
   pass the full entity set to the existing file-scoped ones.
4. Rank deterministically. Break ties on a stable key (qualified name), never on dict order.
5. Reduce to a **bounded** candidate set — the size cap is a design parameter, decided in
   Decision 4, not an emergent property.
6. Emit findings as structured data with a `fingerprint` hash over the findings only.

---

## Evaluation Criteria

- [ ] The same repo state produces byte-identical findings and fingerprint across runs
- [ ] No LLM client is imported in this module
- [ ] Output size is bounded and the bound is documented
- [ ] Ordering is stable across Python runs (verify with `PYTHONHASHSEED` varied)
- [ ] Findings carry file references that resolve to real paths
