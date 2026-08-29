# Spec Plan: Deterministic Blast-Radius Score

**Phase:** 1 — Change Impact Analysis (2026-08-12 enhancement pass)
**Origin:** Competitive review of Spiderbrain and Macroscope, 2026-08-12
**Depends on:** [01-product-understanding-agent](../01-product-understanding-agent/spec-plan.md), [02-change-impact-agent](../02-change-impact-agent/spec-plan.md)
**Status:** `built` · 2026-08-16 · [ADR 0006](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md)

---

## Problem

An LLM narrative about blast radius cannot be trusted to be *stable*: run it twice on the
same diff and the severity wording moves. That makes it useless as a gate — you cannot
threshold on a number that drifts.

The fix is not a better prompt. It is to compute the parts that can be computed —
connectivity, severity bucket, hub involvement — straight from the graph, and let the model
narrate around them.

---

## Planned Scope

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | Degree computation per file from the map's edges | ✅ Built | `CodebaseMap.compute_degrees()` — in+out degree, whole-map, not just the diff's subset |
| 2 | Derived score object attached to PU context | ✅ Built | `BlastRadiusScore` in `agent_core/context/context_bus.py`, set by `_compute_blast_radius_score()` |
| 3 | `blast_radius` = related-file count | ✅ Built | |
| 4 | `severity_score` / `severity_label` bucketed 🔴/🟡/🟢 | ✅ Built | Bucketed off the most-connected modified file's whole-map degree |
| 5 | Keystone/hub flagging | ✅ Built | `CodebaseMap.get_keystones(min_degree=8, limit=10)`; `keystones_touched` intersects that with the diff |
| 6 | Blind-spot / confidence self-reporting | ✅ Built | `confidence_notes` flags a missing/empty map or a modified file with zero edges; Incident Learning contributes `incident_blind_spots` |
| 7 | Rendered as a fixed report section, never model-generated | ✅ Built | `format_deterministic_section()`, appended by `ChangeImpactAnalysisAgent.execute()` |
| 8 | Eval harness excludes the section from drift comparison | ✅ Built | `agent_core/eval_harness.py` splits it off before diffing |
| 9 | Threshold-gated HITL | ✅ Built | `agent-cli correct --require-patch-approval-if-blast-radius-exceeds N`, alongside the all-or-nothing flag |
| 10 | Deliberately **not** adopted from the same review | — | Macroscope's iterate-until-tests-pass fix loop and its auto-approve-without-human behavior |

---

## Functional Behavior

```
codebase-map.json edges
  → compute_degrees()            (whole map, once)
  → get_keystones(min_degree=8)  → highest-degree files
                                 ↓ intersect with this diff
BlastRadiusScore { blast_radius, severity_score, severity_label,
                   keystones_touched, confidence_notes }
  → attached to ProductUnderstandingContext
  → rendered verbatim under "## Deterministic Blast-Radius Score"
  → available as a gate threshold and in agent-cli context JSON
```

Degrees are computed against the **whole map**, not the diff's relevant subset — a file's
importance is a property of the codebase, not of the change being reviewed.

---

## Contracts

The score's independence from `codebase-memory-mcp` is deliberate: that indexes *this*
repo, whereas an onboarded target repo has only its own `codebase-map.json`. The score must
work from the map alone.

**Invariant:** identical map + identical diff ⟹ byte-identical section. Anything that
breaks that reproducibility breaks both the eval harness and the approval gate.

---

## Risks & Open Questions

- Degree is a crude proxy for importance — a widely-imported constants file scores like a
  core service.
- The `min_degree=8` keystone threshold and the severity buckets are unvalidated constants.
- Confidence notes tell the reader the number may be undercounted, but nothing downstream
  *acts* on low confidence.

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Determinism split** | [ADR 0006](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md) — this spec is that ADR's implementation |
| **Anti-bloat** | Reuses the existing map; adds no index, no service, no dependency |

---

## Success Criteria

- [x] Same diff twice ⟹ identical deterministic section
- [x] Keystone list reflects only hubs the diff actually touches
- [x] Missing map produces a confidence note rather than a silent zero
- [x] Eval harness still catches prompt drift with the section stripped

---

## Review Notes

The regressions to look for: degree computed over the filtered subset instead of the whole
map (silently shrinks every score); the section being built inside a prompt template rather
than in code; and the eval harness's stripping logic drifting from the emitted heading.
