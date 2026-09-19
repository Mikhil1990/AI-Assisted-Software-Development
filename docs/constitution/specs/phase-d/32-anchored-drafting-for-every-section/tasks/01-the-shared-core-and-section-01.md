# Task 01 — The shared core, the two adapters, and §01

**Spec:** [phase-d/32](../spec-plan.md) · **ADR:** [0170](../../../../../decisions/0170-every-agent-drafted-baseline-section-is-an-anchored-change-list-applied-through-one-shape-agnostic-core.md)
**Session:** A, first of three. **Migration:** none.

## ⚠️ Before you start

- Read ADR 0169, ADR 0170, and this spec's Review Notes.
- Read the `agent_core/baseline_deriver.py` §12 code (`_derive_anchored`, `_validate_ops`,
  `_ops_grounded_in`, `_apply_ops`, `_parse_glossary`). It moves; it is not rewritten.

## Steps

1. New `agent_core/baseline_ops.py`: `SectionShape`, `validate_ops`, `ops_grounded_in` and
   `apply_ops` (no section branch); the `GLOSSARY` adapter (the §12 code, moved); the
   `ProseShape` adapter (`##`-keyed whole-block ops with a fixed heading set); and `SECTION_SHAPES`.
2. `baseline_deriver.py`: `derive` goes through `SECTION_SHAPES`, and the repair step loads
   `shape.repair_prompt`. `load_section_prompt` accepts the repair prompts.
3. New `agent_core/prompts/baseline/prose-repair/{system,user}.md` (`prompt_version: 1`).
4. §01 prompt → `prompt_version: 7`. The content rules stay verbatim, the output contract becomes
   heading ops, and `user.md` gains `{{PRIOR_SECTION}}`.

## Evaluation Criteria

1. `python -c`: `SECTION_SHAPES` keys == `{"01","03","05","11","12"}` (all five are registered
   now; 03/05/11 get their prompts in tasks 02–03).
2. Scratch repro with a fake LLM: §12's existing case replies give the same output as before the
   move (empty list → identical bytes; the amend/drop/add case → the same 5 lines).
3. Scratch repro §01: `ops: []` and a keep-only list → `text == prior`. Amending one heading →
   only that block's lines differ. An add of an unknown heading, and a drop of a required heading
   → text unchanged.
4. `grep -nE '"(01|03|05|11|12)"' agent_core/baseline_ops.py` → matches only inside `SECTION_SHAPES`.
