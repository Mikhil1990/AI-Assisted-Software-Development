# Spec Plan: RCA → Constitution Policy Guardrail Flow



**Status:** `built` · 2026-08-24 · `agent-cli propose-guardrail` + the guarded write path — the loop's feedback edge from RCA back into policy

---

## Start here

- Adds a feedback loop from RCA to the constitution by proposing a policy guardrail.
- The RCA creates a `policy_guardrail` approval containing category, rule text, provenance, etc.
- A human must approve the guardrail, which then generates a PR that updates `product-rules.md`.
- The updated rules are read on every subsequent Product Understanding run, changing future behavior.
- No direct writes to the constitution are allowed; all changes go through the approval‑PR process.

---

## Review Notes

**Task 01's derivation point was wrong as originally drafted, corrected 2026-08-24.** The
Implementation Plan and Task 01's Step 3 both said the candidate guardrail is derived "in
`agent_core/agents/incident_learning.py`, after the RCA concludes." That file has no RCA
conclusion point — it's explicitly deterministic (phase-3/01: "Deterministic — no model call" is
a *preserved* property, not a gap), and phase-3/01's own Planned Scope row 8 already states the
RCA narrative is "the calling session's job, not a separate report artifact." A naive reading of
this spec's Success Criteria ("An RCA produces a categorized candidate rule with provenance")
would pass by bolting an LLM call onto `incident_learning.py`, which would both contradict that
agent's own spec and duplicate reasoning the calling session already does for every other native
skill (change-impact, code-correction, feature-build). Built instead as `agent-cli
propose-guardrail`, mirroring `cmd_apply_patch`'s existing "produced elsewhere" pattern — see
Task 01's own note and its Before-you-start block.

The invariant to encode from day one: no unapproved write to the constitution, enforced in code
rather than by prompt instruction. **Built 2026-08-24 (Task 02):** `agent_monitoring/api.py`'s
`_write_guardrail_rule` re-fetches and re-verifies the approval is a pending `policy_guardrail`
row before writing, independently of `approve_approval`'s own pending check — the write can never
be reached with anything but a resolved-pending approval, verified by reading every caller (see
Success Criteria) and by a scratch-repo run exercising the reject path (writes nothing), a forced
`ProductRules` parse failure (aborts before commit, reverts the edit, no PR), and the happy path
(chains `policy_guardrail_pr`, PR carries the rule with provenance).

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| 1 | PR or direct commit on approval? | **PR**, via the same branch/commit/push/PR sequence `apply_and_propose_patch` uses for code, with `ProductRules(rules_path)` parsing the edited file substituted for the test-command step | Reuses existing infra exactly; a prose file has no test suite but does have a real parser (`agent_core/context/codebase_map.py::ProductRules`) that already consumes it every run — that's the correctness check |
| 2 | Guardrail pruning | **Unbounded in v1**, tracked as a known gap, not built | No usage data yet to size an expiry/review mechanism against, and no scheduled-job runner exists outside phase-4/03 (not built) to run periodic review on |
| 3 | Who may approve a rule change? | **Same single operator as patches** — no distinct role | [phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md): RBAC is explicitly deferred to v2+, trigger ("a second real approver exists") not met; today's inbox is single-operator by design |
| 4 | Does an approved rule apply retroactively? | **No — future runs only** | Matches how `product-rules.md` already works (read fresh every run); avoids invalidating approvals already sitting in the inbox with no re-evaluation UI to explain why |
| 5 | How is a bad rule detected? | **Manual review only**, no automated check in v1 | Same trust level as reviewing any other diff before merge; an eval-fixture-per-rule story is real new infra this spec doesn't otherwise need |

## Success Criteria

- [x] An RCA produces a categorized candidate rule with provenance — `agent-cli propose-guardrail`,
      verified end-to-end against a scratch DB/repo (task 01, confirmed again in task 02's own
      verification)
- [x] No path exists that writes `product-rules.md` without approval — verified by reading every
      caller: `_append_guardrail_entry` is only reachable through `_write_guardrail_rule`'s own
      pending-status re-check, itself only called from `_approve_guardrail_approval`, itself only
      dispatched from `approve_approval`'s `status != "pending"` guard — two independent checks, not
      one
- [x] An approved rule demonstrably changes the next run's context — by construction: Product
      Understanding already re-reads `product-rules.md` on every run (Verified Decision 4, no
      retroactivity — future runs only), and the guarded write path is the only thing that ever
      appends to it

---

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
