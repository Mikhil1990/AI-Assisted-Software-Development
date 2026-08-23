# Spec Plan: RCA → Constitution Policy Guardrail Flow

**Phase:** 3 — Production Diagnostics & Remediation
**Case:** 3 — the "recommended constitution policy guardrail" output
**Depends on:** [01-incident-learning-agent](../01-incident-learning-agent/spec-plan.md), Phase 0 Spec 03 (product constitution)
**Status:** ❌ Not built — the loop's missing feedback edge

---

## Problem

Case 3's output is two things: a root-cause report *and* a recommended policy guardrail. Only
the first half is reachable today. That second half is what would make the system actually
learn — an incident should change the rules the agents apply to the next change, not just
explain itself once.

Concretely: an incident caused by renaming a field consumed by three services should end with
a new "Ask First" rule in `product-rules.md`, approved by a human.

---

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | Derive a candidate guardrail from an RCA | ❌ Not built | The reasoning input (incident ↔ files ↔ graph) exists; the output artifact does not |
| 2 | Express it in the existing Always Do / Ask First / Never Do vocabulary | ❌ Not built | Phase 0 Spec 03 already defines those categories |
| 3 | Propose it as an approval, never write it silently | ❌ Not built | Would be a new approval type on the existing inbox |
| 4 | On approval, patch `constitution/product/product-rules.md` | ❌ Not built | A rules edit is a code-shaped change — should go through the same apply/PR path, not a direct write |
| 5 | Feed the new rule into subsequent runs | — | Free once written: Product Understanding already reads `product-rules.md` every run |
| 6 | Track which guardrails came from which incident | ❌ Not built | Provenance matters — an unexplained rule gets deleted by the next person |

---

## Existing System Fit

The approval machinery this extends is fully built. The `code_correction_patch` type is the
precedent to copy **exactly**; a second resume path is the regression this spec must avoid.

| Concern | Existing module | What you call |
|---|---|---|
| Create an approval carrying a payload | `agent_monitoring/db_sqlite.py:210` | `create_patch_approval(conn, run_id, patch_data_json)` — copy this shape for a new typed creator |
| Create a plain approval | `agent_monitoring/db_sqlite.py:197` | `create_approval(conn, run_id, type_, pr_url)` — `type_` is free text, so a new type is additive |
| Approve dispatch | `agent_monitoring/api.py:115` | `approve_approval(conn, approval_id)` — branches on `approval["type"]`; add a branch, do not add a route |
| Type-specific resume | `agent_monitoring/api.py:82` | `_approve_patch_approval(conn, approval)` — the template: parse `patch_data`, act, resolve, chain |
| Reject with reason | `agent_monitoring/api.py:133` | `reject_approval(conn, approval_id, reason)` — already generic across all types |
| Resolve | `agent_monitoring/db_sqlite.py:243` | `resolve_approval(conn, approval_id, status, reason=None)` |
| Notify | `agent_monitoring/notifications.py:21` | `notify_approval_created(type, run_id, pr_url=...)` |
| Rules source | `agent_core/context/codebase_map.py:154` | `ProductRules(rules_path)`; `extract_rules_for_files(files)` |

**The resume pattern, from `_approve_patch_approval`:** the approval row carries everything
needed to finish the work in `patch_data` (a JSON blob). On approve, the handler deserializes
it, performs the action, then either `resolve_approval(status="approved")` **and chains the
next approval**, or `resolve_approval(status="<failure>")` with a reason. No live `ContextBus`
is required — this is what makes approvals survive a process restart. Preserve that property.

**Schema note:** `approvals` has columns `id, run_id, type, status, pr_url, reason,
patch_data, created_at, resolved_at` — and **no `tenant_id`**. Any per-tenant behaviour here
needs that column added to both backends first (see the correction noted in
[phase-1/08](../../phase-1/08-multi-tenant-registry/spec-plan.md)).

---

## Functional Behavior (proposed)

```
RCA concludes
  → candidate guardrail { category, rule text, source incident, implicated files }
  → approval item (type: "policy_guardrail")
  → human approves/edits/rejects
  → approved → PR against product-rules.md (not a silent write)
  → merged  → every subsequent Product Understanding run applies it
```

The loop closes at the last line: the constitution is already read on every run, so an
approved rule takes effect with no further wiring. That is the argument for building this
edge — it is the cheapest remaining path from "the system observed something" to "the system
behaves differently."

---

## API Contract

**No new approval routes.** The existing generic endpoints already serve this type:

| Method | Path | Change |
|---|---|---|
| `GET` | `/api/approvals?status=pending` | None — returns the new type once rows exist |
| `POST` | `/api/approvals/{id}/approve` | Add a `type` branch inside `approve_approval`, not a route |
| `POST` | `/api/approvals/{id}/reject` | None — already generic |

One genuinely new route, needed only if edit-before-approve is in scope:

| `PATCH` | `/api/approvals/{id}/payload` | `{payload: {...}}` → `200` | Replaces the stored payload on a **pending** approval only; `409` otherwise |

---

## Data Changes

**No schema change.** `approvals.type` is free text and `patch_data` is an untyped JSON TEXT
column — exactly how `code_correction_patch` was added without a migration. This spec adds a
new `type` value and a new payload shape inside `patch_data`, nothing more.

If edit-before-approve ships, add `edited_at TEXT` and `edited_payload TEXT` to `approvals` in
**both** `db_sqlite.py` and `db_postgres.py` — keep the original agent-authored payload
alongside the human-edited one. Overwriting the original destroys the provenance needed to
evaluate whether the agent's output was any good.

---

## Contracts (proposed)

**Never write the constitution without approval.** Rules govern every agent's behavior; an
agent silently editing its own governing document is the single most dangerous capability
sketched anywhere in these specs. A PR is the right shape precisely because it is reviewable
and revertible.

---

## Risks & Open Questions

- Guardrail sprawl: one rule per incident, never pruned, degrades to noise the model ignores.
- A badly worded rule silently degrades every future run's reasoning, with no test to catch it.
- Overlaps with [phase-2/04](../../phase-2/04-spec-approval-ui/spec-plan.md) on edit-before-approve
  — both want a human editing an agent-authored artifact before it takes effect.

---

## Implementation Plan

| # | Step | Files touched | Done when |
|---|---|---|---|
| 0 | Resolve the open decisions with the user | — | Answers recorded in this spec |
| 1 | Define the payload shape as a Pydantic model | `agent_core/context/context_bus.py` | Model serializes to/from the `patch_data` JSON blob |
| 2 | Typed creator helper in both backends | `agent_monitoring/db_sqlite.py`, `db_postgres.py` | Mirrors `create_patch_approval`'s signature and body |
| 3 | Emit the approval at the end of the producing agent run | `agent_core/agents/` (the owning agent) | A completed run leaves exactly one pending approval |
| 4 | Add the `type` branch to `approve_approval` | `agent_monitoring/api.py` | Approving performs the action and resolves the row |
| 5 | Chain or complete on success; resolve with a failure status on error | `agent_monitoring/api.py` | Failure resolves as a distinct status, never `"approved"` |
| 6 | Render the payload in the inbox | `agent_monitoring/frontend/src/` | Reviewer can read the artifact without leaving the page |
| 7 | Notification | `agent_monitoring/notifications.py` | `notify_approval_created` called with the new type |

**File-count check:** no new module. Every step edits a file that already exists — inside
`99-execution-enforcement.md`'s limits, and the reason this capability is cheaper than it looks.

### The invariant to encode in code, not prompt

Follow `_approve_patch_approval` line for line on failure handling: when the post-approval
action fails, resolve with a **distinct** status and a reason, and mark the run failed. An
approval that reads `approved` when nothing happened is worse than an error.

---

## Payload Shape (`type = "policy_guardrail"`)

Stored as JSON in `approvals.patch_data`, mirroring how `code_correction_patch` carries its
resume state:

```json
{
  "category": "ask_first",
  "rule_text": "Renaming a field on a shared contract requires...",
  "source_incident": "incidents/2026-07-14-checkout-500s.md",
  "implicated_files": ["src/Ordering/Domain/Order.cs"],
  "rationale": "Three services consumed this field; none were updated.",
  "repo_root": "/srv/eshop",
  "rules_path": "constitution/product/product-rules.md"
}
```

`category` is constrained to the vocabulary Phase 0 Spec 03 already defines:
`always_do` | `ask_first` | `never_do`. `repo_root` and `rules_path` are carried so the
approve handler can act with no live `ContextBus`.

---

## Decisions Required Before Implementation

**STOP.** Per [`99-execution-enforcement.md`](../../../99-execution-enforcement.md) — *"For
ambiguous requests: respond with questions. Not code."* Ask the user; do not pick a default.

| # | Decision | Options | Why it can't be defaulted |
|---|---|---|---|
| 1 | **PR or direct commit on approval?** | Open a PR against `product-rules.md`; or commit directly to a branch | The spec argues for a PR ("reviewable and revertible"), but the repo has no existing write path to a *rules* file — Code Correction's `apply_and_propose_patch` writes code and runs a test command, and there is no test for a prose rule |
| 2 | **Guardrail pruning** | Expiry date per rule, periodic review, or unbounded | The spec's own Constitutional Alignment says *"rules need a pruning story before they need an authoring story"* — this is that story, and it is not written |
| 3 | **Who may approve a rule change?** | Same single operator as patches, or a distinct role | Rules govern every agent's behaviour; RBAC does not exist ([phase-b/10](../../phase-b/10-governance-and-rbac/spec-plan.md)) |
| 4 | **Does an approved rule apply retroactively?** | Only to future runs, or re-evaluate open approvals | Affects whether approving a rule can invalidate work already in the inbox |
| 5 | **How is a bad rule detected?** | Eval fixture per rule, manual review, or nothing | Risks section: *"a badly worded rule silently degrades every future run's reasoning, with no test to catch it"* — unresolved |

**Non-negotiable regardless of the answers:** no code path may write `product-rules.md`
without a resolved approval. Enforce it in the write function itself, not in a prompt.

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Execution Enforcement** | Self-modification is gated by human approval, always |
| **Anti-bloat** | Rules need a pruning story before they need an authoring story |

---

## Success Criteria

- [ ] An RCA produces a categorized candidate rule with provenance
- [ ] No path exists that writes `product-rules.md` without approval
- [ ] An approved rule demonstrably changes the next run's context

---

## Review Notes

Nothing to review yet. The invariant to encode from day one: no unapproved write to the
constitution, enforced in code rather than by prompt instruction.
