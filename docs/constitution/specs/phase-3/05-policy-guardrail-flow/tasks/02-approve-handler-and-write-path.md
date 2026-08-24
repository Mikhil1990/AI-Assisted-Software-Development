# Task 02: Approve Handler and the Guarded Write Path

**Spec:** [RCA → Policy Guardrail Flow](../spec-plan.md) — Implementation Plan steps 4–5
**Depends on:** Task 01
**Status:** ✅ Done 2026-08-24

## ⚠️ Before you start

Decision 1 (Verified Decisions) is closed: **open a PR**, reusing the same branch/commit/push/PR
sequence as `apply_and_propose_patch` (`agent_core/agents/code_correction.py`), with
`ProductRules(rules_path)` parsing the edited file substituted for the `test_command` step — a
prose file has no test suite, but it does have the parser that already consumes it every run.
Decision 4 is closed: no retroactive re-evaluation of already-pending approvals — an approved
rule takes effect on future runs only. Decision 5 is closed: no automated bad-rule check in v1;
the human approver reads the rule text before approving, same as any other diff.

---

## Steps

1. ~~Add `_approve_guardrail_approval(conn, approval)` to `agent_monitoring/api.py`~~ ✅ Done —
   modelled on `_approve_patch_approval`, takes `(conn, approval, org_id, resolved_by)` to match
   that function's actual signature (the Before-you-start line's `(conn, approval)` was
   shorthand).
2. ~~Register it as a `type` branch inside `approve_approval`~~ ✅ Done — no new route; also added
   `policy_guardrail` to `reject_approval`'s no-branch-yet-exists tuple alongside
   `code_correction_patch`/`feature_spec_build`.
3. ~~Implement the write~~ ✅ Done, split into three functions rather than one: `_write_guardrail_rule`
   (the guard — re-fetches the approval by id, verifies `type == "policy_guardrail"` and
   `status == "pending"` before doing anything, independent of `approve_approval`'s own check) →
   `_write_guardrail_rule_locked` (RepoLock-serialized branch → `_append_guardrail_entry` inserts
   a bullet with a provenance trail — source incident, implicated files, rationale — directly
   under the category heading, or appends a new heading if the file doesn't have one yet, since a
   target repo's `product-rules.md` format isn't guaranteed to match this repo's own table
   layout) → `ProductRules(rules_path)` parse check (raises or parses empty → abort: `git
   checkout --` reverts the edit, no commit, no PR) → commit/push/`gh pr create` on success,
   mirroring `_apply_and_propose_patch_locked`.
4. ~~On success~~ ✅ Done — `resolve_approval(status="approved")`, chains `type="policy_guardrail_pr"`
   (`persona="tech_lead"`, matching `code_correction_pr`) carrying the PR URL, `record_run_complete`
   succeeded, notifies.
5. ~~On failure~~ ✅ Done — `resolve_approval(status="write_failed", reason=...)`, `record_run_complete`
   failed. Never `approved` when nothing was written.
6. ~~Guard the write function itself~~ ✅ Done — see Step 3: `_write_guardrail_rule` takes an
   approval id (not a raw payload) and independently re-verifies pending status against the DB
   before any file touch, so the write can never be reached with a non-pending or wrong-type
   approval regardless of what the caller believes.

---

## Evaluation Criteria

- [x] No code path writes `product-rules.md` without a resolved approval — verified by reading
      every caller: `_append_guardrail_entry` (the only write) ← `_write_guardrail_rule_locked` ←
      `_write_guardrail_rule` (guard) ← `_approve_guardrail_approval` ← `approve_approval`'s
      pending check. Two independent status checks, one call path.
- [x] Rejecting captures a reason and writes nothing — verified: scratch repo, rejected a pending
      `policy_guardrail` approval, confirmed `status="rejected"`/`reason` set and
      `product-rules.md`'s content byte-for-byte unchanged.
- [x] A `ProductRules` parse failure on the edited file aborts before commit; no PR opened —
      verified: monkeypatched `ProductRules` to raise, confirmed `status="write_failed"`, the
      working tree's `product-rules.md` reverted to its pre-edit content via `git show HEAD:...`,
      and no guardrail commit in `git log`.
- [x] A failed write resolves with a distinct status, never `approved` — `write_failed`, verified
      above; never conflated with `approved` in `_approve_guardrail_approval`.
- [x] The appended rule carries provenance back to the source incident — verified: the PR body and
      the file entry both name `source_incident`; end-to-end scratch run showed the merged text.
- [x] The next Product Understanding run picks up the new rule with no further wiring — by
      construction: `product_understanding.py` already reads `product-rules.md` fresh every run
      (line 183); nothing in this task changes that read path, so an approved-and-merged rule is
      live the next time it's invoked, no separate wiring needed.
