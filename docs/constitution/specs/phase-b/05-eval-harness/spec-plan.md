# Spec Plan: Eval / Regression Harness

**Status:** `built` · drift detection only; nothing runs it automatically

**Phase:** B — Agent Monitoring + Human Platform
**Version:** v1 — ✅ built 2026-08-10 (sized down from the reviewed scope)
**Origin:** Gap 3 of the 2026-08-10 review — Braintrust-style eval-gated CI
**Depends on:** Phase 1 Spec 02 (Change Impact), [phase-1/05](../../phase-1/05-deterministic-blast-radius-score/spec-plan.md)

---

## Problem

Prompts are code with no compiler. Editing `agent_core/prompts/*/system.md` can silently
change every report the platform produces, and nothing would fail.

The full version of this — scored evals, CI gates, LLM judges — was reviewed and deliberately
sized down to the smallest thing that catches the actual failure: a prompt edit changing
behavior without anyone noticing.

---

## Planned Scope

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | Replay fixture diffs through the real pipeline | ✅ Built | `agent_core/eval_harness.py`, `agent-cli eval`; PU → Incident Learning → Change Impact |
| 2 | Fixture case format | ✅ Built | `tests/fixtures/eval_cases/<case>/` with a saved-good `expected_change_impact_report.md` |
| 3 | Diff new output against saved-good | ✅ Built | |
| 4 | Strip the deterministic section before comparing | ✅ Built | So the harness catches LLM/prompt drift only — the deterministic part is reproducible by construction |
| 5 | Standalone CLI, not an API endpoint | ✅ Built | Deliberate — it runs against fixtures, not stored runs |
| 6 | Code Correction replay | ❌ Not built | Scoped out of v1: Change Impact alone already exercises the LLM path drift shows up in |
| 7 | Scoring rubric | ❌ Not built | Drift detection only |
| 8 | CI gate | ❌ Not built | Run on demand |
| 9 | Prompt-version stamping (the real prerequisite for scoring) | ❌ Not built | See [11-cost-and-prompt-telemetry](../11-cost-and-prompt-telemetry/spec-plan.md) |
| 10 | Fireworks-vs-Claude side-by-side comparison | ❌ Not built | The harness runs whichever single engine `agent-cli eval` resolves |

---

## Functional Behavior

```
agent-cli eval
  → for each fixture case: replay the diff through PU → IL → CIA
  → strip "## Deterministic Blast-Radius Score"
  → diff remaining narrative against expected_change_impact_report.md
  → report differences
```

The stripping step is the interesting one, and it depends on
[phase-1/05](../../phase-1/05-deterministic-blast-radius-score/spec-plan.md) emitting a stable
heading. Rename that heading and the harness silently starts comparing deterministic data —
which always matches — diluting the signal.

---

## Contracts

Fixtures are checked into the repo, so a saved-good report is a reviewable artifact: changing
one is a visible diff in a PR, which is the point.

---

## Risks & Open Questions

- **Nothing runs it automatically.** A prompt edit shipped without running `agent-cli eval`
  is exactly the failure this was built to prevent.
- One fixture case (`payment-retry`) is thin coverage.
- Exact-diff comparison against LLM output is inherently noisy — non-determinism in the model
  produces failures that aren't regressions.

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Simplicity** | Smallest thing that catches the real failure; no eval framework adopted |
| **Determinism split** | [ADR 0006](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md) is what makes comparison meaningful at all |

---

## Success Criteria

- [x] Replays a fixture case end to end with a stub or real client
- [x] Deterministic section excluded from comparison
- [x] A deliberate prompt change shows up as a diff
- [ ] Runs automatically before a prompt change ships

---

## Review Notes

Verify the section-stripping still matches the exact heading Change Impact emits. This
coupling is invisible, untested, and silently degrades the harness if broken.
