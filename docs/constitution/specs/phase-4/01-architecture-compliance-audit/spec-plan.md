# Spec Plan: Compliance & Architecture Audit



**Status:** `built` · 2026-08-25 · both tasks complete, see [phase-4-implementation-log.md](../../../../status/phase-4-implementation-log.md)

---

## Start here

The Architecture Compliance Audit runs weekly to scan the entire codebase against the Product Constitution. It first performs a deterministic graph‑structural analysis, then an LLM pass narrates the bounded set of candidate violations. The resulting scorecard is persisted and surfaced in Activity as a run record. This two‑pass design ensures reproducible numbers while keeping model cost bounded. The audit helps detect architectural drift before it accumulates.

---

## Review Notes

Nothing to review yet. The first design decision is the reduction strategy — everything else
follows from it.

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| 1 | **The reduction strategy** | **Graph-structural only** — cycles, layering breaches, fan-in/keystone concentration | `get_keystones()`, `compute_degrees()`, `get_relevant_edges()` (`agent_core/context/codebase_map.py:127-151`) already do exactly this, deterministically, with zero new infra. Dependency-manifest diffing needs data the map doesn't track; sampled file review is non-deterministic and violates [ADR 0006](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md)'s split |
| 2 | **How prose rules become checkable** | **Structural rules only** — mechanically check what's expressible as graph structure; prose judgment rules are out of scope for v1 | `extract_rules_for_files()` (line 171) does keyword/section text extraction today, not assertion evaluation. Implementation Plan step 4 already has the LLM narrating reduced candidates, not independently judging the repo — having it "judge" prose rules directly would contradict that design. Adding machine-readable assertions to `product-rules.md` is a larger lift (changes a Phase 0 artifact's format) deferred past v1 |
| 4 | **Cost ceiling per run** | **Structural bound via the candidate-set cap** — bounded by construction (fixed cap + one LLM call), not a metered dollar/token budget | No cost telemetry exists ([phase-b/11](../../phase-b/11-cost-and-prompt-telemetry/spec-plan.md) is deferred), so a metered ceiling can't be enforced. Step 3's bounded candidate set + a single LLM call over it satisfies the Success Criterion ("bounded and known before the first scheduled run") without needing telemetry |
| 5 | **Scope of the first audit** | **One category, proven end to end: keystone/layering-breach detection** | Anti-bloat favors narrow; [phase-3/04](../../phase-3/04-frontend-error-digest/spec-plan.md) was just held partly for scope exceeding the wedge's current maturity. Keystone/layering detection is the one category the existing primitives already fully support |
| 6 | **Ship before the scheduler?** | **Yes — manual `agent-cli` invocation first** | [phase-4/03](../../phase-4/03-scheduled-audit-runner/spec-plan.md) is decisions-closed but only tasks 01 and 03 of 4 are done (loop + e2e validation still open); its own Verified Decision 4 already said this spec needs its own Mode A session and that its e2e validation will use a trivial no‑op, not a real audit. Matches Implementation Plan step 8, which registers this as a standalone job action |

## Success Criteria

- [ ] Deterministic violations reproduce exactly across runs
- [ ] Report shows delta since the previous audit, not just current state
- [ ] Cost per audit is bounded and known before the first scheduled run

---

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
