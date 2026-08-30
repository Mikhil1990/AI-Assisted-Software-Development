# Spec Plan: Victim Branch & Breaking Change Test Case

**Status:** `built` · now a demo fixture only; eval fixtures superseded its test role

**Phase:** 0 — Bootstrapping  
**Reference:** [`phase-0-bootstrapping.md`](../../../../archive/roadmap/phase-0-bootstrapping-flows.md) §3  
**Depends on:** Spec 01 (guinea pig baseline verified)  
**Blocks:** Spec 05 (`run_check.py` end-to-end test), Spec 06 (CI on PR)

---

## Implementation Status (reviewed 2026-08-23)

**✅ Delivered, and its role narrowed.** `test/breaking-change` is created by
`agent-cli deploy` as a **demo fixture** for repos with nothing to review yet — it is not
required for testing. Any existing PR works via `agent-cli review --pr-url`.

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | Branch with a deliberate breaking change | ✅ Built | Created by `scripts/bootstrap_repo.py` |
| 2 | Change exploits real cross-file dependencies | ✅ Built | |
| 3 | Downstream breakage left unfixed — the break is the signal | ✅ Built | |
| 4 | Fixtures for regression testing | ✅ Superseded | `tests/fixtures/eval_cases/<case>/` serves this purpose now — see [phase-b/05-eval-harness](../../phase-b/05-eval-harness/spec-plan.md) |
| 5 | D-10 / D-11 recorded, expected-impact appendix filled | ❌ Not done | Still `_pending_` below — the human-written expected-impact summary was never written, which is why fixture-based evals replaced it |

---

## Problem

GitHub requires a branch with commits diverging from `main` to open a Pull Request. Phase 0 needs a **deliberate, high-risk code change** so the Change Impact Agent can trace blast radius and post results to the PR thread.

---

## Existing System Fit

- Branch name prescribed in phase-0 doc: **`test/breaking-change`**
- Change must exploit real cross-file dependencies surfaced in Spec 02 map
- **eShop examples** (pick one during D-10):
  - Rename/remove a property on a catalog or order domain record used across API DTOs and gRPC contracts
  - Change a Minimal API route signature in `Catalog.API` or `Ordering.API` consumed by `WebApp` or other services
  - Modify a shared event/message type in `EventBus` integrations referenced by multiple handlers

---

## Functional Behavior

1. Branch from guinea pig default branch (`main` or documented equivalent).
2. Introduce **one cohesive breaking change** (not scattered edits):
   - Schema/model field rename or removal, **or**
   - Core helper signature change imported by ≥3 call sites
3. Change must be **intentionally breaking** (tests may fail — document expected failures).
4. Push branch to fork; open draft PR against `main` (PR can stay draft until Spec 06).
5. Record in spec:
   - Files modified
   - Expected impact summary (human-written, for later CIA validation)

### Constraints

- Do not fix downstream breakages on this branch — the break is the test signal
- Single commit preferred for clean diff in Phase 0 CI
- No changes to agent scripts on this branch (agent work on separate branch or `main` later)

---

## Open Decisions — VERIFY BEFORE IMPLEMENTATION

| ID | Question | Options | Recommended |
|----|----------|---------|-------------|
| D-10 | Specific breaking change | Stack-specific; pick from Spec 03 high-risk files | Team selects during Task 01 |
| D-11 | PR timing | Open immediately vs wait for Spec 06 | **Wait for Spec 06** (optional draft PR OK) |

---

## Risks

- Change too trivial (<2 hop dependencies) — CIA demo weakens
- Change too broad — obscures report; keep ≤5 files touched

---

## Implementation Plan

1. [`tasks/01-select-breaking-change.md`](tasks/01-select-breaking-change.md)
2. [`tasks/02-create-victim-branch.md`](tasks/02-create-victim-branch.md)

---

## Constitutional Alignment

| Constitution | Alignment |
|--------------|-----------|
| **Simplicity** | One branch, one intentional break |
| **Repo Fit** | Modify guinea pig only; no meta-repo changes |
| **Phase 0 goal** | Validates workflow, not production quality |

---

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|---------------|------|
| D-10 | _pending_ | | |
| D-11 | _pending_ | | |

---

## Success Criteria

- [ ] Branch `test/breaking-change` exists on fork
- [ ] Diff touches ≥2 files with import edge in `codebase-map.json`
- [ ] Human-written expected impact summary stored in spec plan appendix below
- [ ] Draft PR optional until Spec 06

---

## Appendix: Expected Impact Summary (fill at implementation)

| Field | Value |
|-------|-------|
| Modified files | _pending_ |
| Breaking change description | _pending_ |
| Expected downstream files (from map) | _pending_ |
| Expected API/DB impact | _pending_ |
