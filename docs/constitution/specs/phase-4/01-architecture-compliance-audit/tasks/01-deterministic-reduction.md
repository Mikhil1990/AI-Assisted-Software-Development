# Task 01: Deterministic Reduction Pass

**Spec:** [Compliance & Architecture Audit](../spec-plan.md) — Implementation Plan steps 1–3
**Depends on:** All decisions closed 2026-08-25, see the spec's *Verified Decisions*

---

## ⚠️ Before you start

Per Verified Decision 5, **v1 checks exactly one category: keystone/layering-breach detection**
— not the full guardrail set. This task's job is purely to surface **candidates**: files whose
structural degree (`compute_degrees()`) crosses the `get_keystones()` threshold. Whether a given
keystone is an expected seam or an actual problem is a judgment call — that belongs to Task 02's
LLM narration pass over the reduced candidate set, not to this deterministic pass. Do not attempt
to classify a keystone as "intentional" here (that would require semantic matching against ADR
text, which is prose judgment, not graph structure, and out of scope per Verified Decision 2).
Do not scan for other Never Do / Ask First rules in this task either — out of scope per Decision 5.

Per Verified Decision 1, this pass is **graph-structural only** — it reads `codebase-map.json`
through the existing `CodebaseMap` primitives and computes nothing that isn't already derivable
from graph degree and edges. Do not add dependency-manifest parsing or any repository file
reads beyond the map.

Per Verified Decision 4, the candidate-set cap chosen here (Step 5) **is** the cost ceiling —
there is no separate budget mechanism to build. Pick a concrete number and document why.

---

## Steps

1. Create the audit module under `agent_core/`. This pass makes **no LLM call whatsoever**.
2. Load `codebase-map.json` via `CodebaseMap` (`agent_core/context/codebase_map.py:53`).
   `ProductRules` (line 154) is not used in this task — the v1 check needs no rule text, only
   graph structure (Verified Decisions 2, 5).
3. Compute keystone/layering findings using the existing primitives — `compute_degrees()`
   (line 127) and `get_keystones(min_degree, limit)` (line 141) — passed the full file set
   from `CodebaseMapData`, not a diff subset. Do not add new `CodebaseMap` methods; these two
   are the complete reduction primitives this task needs.
4. A candidate finding is: a file crossing the keystone degree threshold. Rank findings by
   degree, descending. Break ties on qualified file path (stable, never dict/set iteration
   order).
5. Reduce to a bounded candidate set: cap it at a fixed constant (e.g. `MAX_CANDIDATES = 20`)
   applied *after* ranking, so the cap always keeps the highest-degree findings. This constant
   is the cost ceiling for Task 02's single LLM call (Verified Decision 4) — document it as such
   in the module docstring, not just as a display limit.
6. Emit findings as structured data (a dataclass or TypedDict) with a `fingerprint` field: a
   stable hash (e.g. `sha256`) over the ranked, capped findings — file paths and degrees only,
   nothing time-dependent.

---

## Evaluation Criteria

- [ ] The same repo state produces byte-identical findings and fingerprint across runs
- [ ] No LLM client is imported in this module
- [ ] Output size is bounded by `MAX_CANDIDATES` and the constant is documented as the run's
      cost ceiling, not just a display limit
- [ ] Ordering is stable across Python runs (verify with `PYTHONHASHSEED` varied)
- [ ] Findings carry file references that resolve to real paths in this repo
- [ ] `ProductRules` is not imported or called by this module
