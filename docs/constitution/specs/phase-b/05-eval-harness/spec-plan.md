# Spec Plan: Eval / Regression Harness

**Status:** `built` · 2026-09-13 · unit A4 · tests 656 · drift detection (v1, 2026-08-10) + a
live-model, path-filtered, blocking CI gate (2026-09-13) — see §Start here

**Phase:** B — Agent Monitoring + Human Platform
**Version:** v1 — ✅ built 2026-08-10 (sized down from the reviewed scope)
**Origin:** Gap 3 of the 2026-08-10 review — Braintrust-style eval-gated CI
**Depends on:** Phase 1 Spec 02 (Change Impact), [phase-1/05](../../phase-1/05-deterministic-blast-radius-score/spec-plan.md)

---

## Start here (unit A4 — automatic eval gate, `agent-context`)

One task file, one session: [tasks/01-wire-eval-gate-into-ci.md](tasks/01-wire-eval-gate-into-ci.md).
No migration, no new agent, no new ADR — this is CI wiring around an already-built harness, not a
new seam.

## Verified Decisions (CI gate, closed 2026-09-13)

1. **Trigger scope: prompt/harness/fixture paths only, not every PR.** Closed from evidence, not
   asked — `.github/workflows/change-impact.yml` already shows the path-filtered-trigger pattern
   this repo uses, and running a live-model gate on every PR regardless of content contradicts the
   spec's own "smallest thing that catches the real failure" framing.
2. **Credentials: reuse the existing `FIREWORKS_API_KEY` secret**, already injected into
   `change-impact.yml`. Not a new secret-handling question.
3. **The gate makes a real (live) model call and is a hard, blocking gate — confirmed with the
   user.** `agent-cli eval`'s exact-diff comparison against live LLM output is inherently noisy
   (temperature defaults to 0.6; even at 0 most providers don't guarantee identical output —
   [ADR 0006](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md)), so
   this is a real cost/flakiness tradeoff, not a detail. The user chose: catch real prompt drift
   over avoiding occasional noise; a red re-runs before it's merged, same as any other required
   check.
4. **Split into two, not one.** The harness's own mechanics (discovery, marker-stripping, diffing)
   stay in `uv run pytest` via the existing `StubLLMClient` pattern
   (`tests/agent_core/test_eval_harness.py`) — deterministic, unconditional, free. The live
   prompt-drift check is a **separate** CI step/workflow, gated on path filters, because it is the
   one piece that is allowed to be flaky and costs a real API call — folding it into the general
   test suite would make every unrelated PR pay for it.
5. **"Regressed prompt" fixture, concretely.** No new permanently-broken fixture is added to the
   repo (a fixture that always fails isn't an eval case, it's dead weight). "Named failing fixture"
   in the done-condition is demonstrated by temporarily editing a real prompt file, running the
   gate, observing `payment-retry` fail with a non-zero exit, then reverting — this is the task
   file's verification step, not a permanent addition.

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
| 8 | CI gate | ✅ Built | `.github/workflows/eval-gate.yml` — live-call, path-filtered, `pull_request`-triggered; [tasks/01](tasks/01-wire-eval-gate-into-ci.md). Not blocking on this repo's own workflow — N18 forbids branches so no `pull_request` event fires here; accepted PR-only 2026-09-13 (eod-review finding #3) for the external-contributor case |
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

- ~~**Nothing runs it automatically.**~~ Closed 2026-09-13 — see §Verified Decisions and
  [tasks/01](tasks/01-wire-eval-gate-into-ci.md).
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
- [x] Runs automatically before a prompt change ships via a PR — `.github/workflows/eval-gate.yml`,
      unverified against a live GitHub Actions run in this session (see tasks/01 log entry). On this
      repo's own `main`-only workflow (N18) it never triggers; accepted as PR-only 2026-09-13 for the
      external-contributor case rather than adding a `push` trigger

---

## Review Notes

Verify the section-stripping still matches the exact heading Change Impact emits. This
coupling is invisible, untested, and silently degrades the harness if broken.
