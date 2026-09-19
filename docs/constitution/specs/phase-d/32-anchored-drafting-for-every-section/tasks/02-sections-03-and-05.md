# Task 02 — §03 and §05

**Spec:** [phase-d/32](../spec-plan.md) · **ADR:** [0170](../../../../../decisions/0170-every-agent-drafted-baseline-section-is-an-anchored-change-list-applied-through-one-shape-agnostic-core.md)
**Session:** A, second of three. **Migration:** none.

## ⚠️ Before you start

- Task 01's Evaluation Criteria are met.
- Read `agent_core/agents/product_import.py::derive_section_05_from_roster` and `_derive_one`.
  The §05 edit is allowed by VD3 and is the only edit in this file besides the telemetry helper.

## Steps

1. §03 prompt → `prompt_version: 7`. §05 prompt → `prompt_version: 3`. The same contract change
   as §01, with each section's rules kept verbatim.
2. `product_import.py`: extract the telemetry loop into `_record_pass_telemetry` and use it from
   `_derive_one`. `derive_section_05_from_roster` passes `prior_text` and
   `repair_client=_baseline_ops_repair_client()`, records telemetry, and returns
   `reason="draft_unusable"` without writing when `text is None`.

## Evaluation Criteria

1. Scratch repro §03/§05: `ops: []` → identical bytes.
2. Scratch repro against a temp SQLite database: `derive_section_05_from_roster` with an unusable
   list → the row's text, digest and version are unchanged, and a `baseline_draft:05` telemetry row
   is written. With a keep-only list → no version bump.
3. `git diff --stat -- agent_monitoring` → empty.
