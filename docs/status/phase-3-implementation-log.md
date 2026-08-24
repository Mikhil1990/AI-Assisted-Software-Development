# Phase 3 implementation log

Dated entries only — append, never rewrite. Source of truth for phase-3 spec progress between
sessions.

---

## 2026-08-24 — phase-3/05 (Policy Guardrail Flow): Mode A decisions closed, Task 01 implemented

**Spec:** [05 — RCA → Policy Guardrail Flow](../constitution/specs/phase-3/05-policy-guardrail-flow/spec-plan.md)

**Mode A.** All five open decision rows closed; none rose to a new ADR. See the spec's own
**Verified Decisions** table for the answers and basis, and
[direction-wedge.md](direction-wedge.md)'s dated entry for the full narrative. Summary: D1 = PR
via a `ProductRules`-parse validation step in place of a test command; D2 = pruning unbounded in
v1, tracked as a gap; D3 = same single operator as patches (closed from `phase-b/10`'s existing
RBAC-deferral evidence, not asked); D4 = future runs only, no retroactivity; D5 = manual review
only, no eval-fixture infra. The two `tasks/` files existed from an earlier draft but both still
gated on "Decisions 1–3 answered" — rewritten in place against the resolved text.

**Mode B, Task 01 (Guardrail Payload and Approval Creator) — Steps 1–4, all done.**

- **Step 1** — `PolicyGuardrailCandidate` (Pydantic, `category: Literal["always_do", "ask_first",
  "never_do"]`) added to `agent_core/context/context_bus.py`.
- **Step 2** — `create_guardrail_approval(conn, run_id, guardrail_json)` added to
  `agent_monitoring/db_sqlite.py` and `db_postgres.py`, mirroring `create_patch_approval`'s
  shape exactly (`type='policy_guardrail'`); registered in both `agent_monitoring/db.py` backend
  branches (alphabetical import lists).
- **Step 3 — corrected mechanism, recorded in the spec's Review Notes and Task 01's own note.**
  The spec named `agent_core/agents/incident_learning.py` ("after the RCA concludes") as the
  derivation point. Verified against the code and against `phase-3/01`'s own spec: that agent is
  explicitly deterministic (no LLM call, a *preserved* property per phase-3/01's Planned Scope),
  and the RCA narrative is "the calling session's job, not a separate report artifact" — same
  native-skill pattern as change-impact/code-correction/feature-build. Raised to the user before
  implementing (AskUserQuestion); resolved as: a new `agent-cli propose-guardrail` command
  (`agent_core/cli.py::cmd_propose_guardrail`), mirroring `cmd_apply_patch`'s existing pattern of
  persisting something "produced elsewhere (e.g. natively by a Claude Code skill session)". The
  calling session reasons about the RCA and authors category/rule_text/source_incident/
  implicated_files/rationale as CLI args; the command builds the model, starts a run record,
  creates the approval, and calls `notify_approval_created`. Added `policy_guardrail` to
  `agent_monitoring/notifications.py::_LABELS`.
- **Step 4** — `notify_approval_created("policy_guardrail", ...)` called inside
  `cmd_propose_guardrail` with `conn`/`org_id`/`approval_id` so email notification fires, not
  just Slack.

**Evaluation criteria — all met and verified:**

- An RCA run produces exactly one pending `policy_guardrail` approval — verified by running
  `agent-cli propose-guardrail` end-to-end against a scratch SQLite DB
  (`AGENT_MONITORING_DB_PATH` pointed at a session-scratch file, deleted after) and reading the
  `approvals` row back: `type='policy_guardrail'`, `status='pending'`, payload intact.
- Payload carries category/rule_text/source_incident/implicated_files — same run, confirmed in
  the stored `patch_data` JSON.
- `category` outside the three-value vocabulary is rejected at model construction — verified:
  `PolicyGuardrailCandidate(category="bogus", ...)` raises `pydantic.ValidationError`.
- The approval survives a process restart with no in-memory state — SQLite row, same durability
  as every other approval type.
- An RCA yielding no clear rule produces no approval — by construction: nothing calls
  `propose-guardrail` unless the session has concluded a rule; no code path creates an approval
  without one.

**Docs updated in the same session:** `claude_plugin/skills/incident-learning/SKILL.md` (new
"Proposing a constitution guardrail from an incident" section); `docs/constitution/product/map/01-feature-map.md`
(new F2b row + three reverse-index rows: `context_bus.py`, `cli.py`, `db.py`); spec-plan.md's
Start-here table, Verified Decisions, Status line, and Review Notes;
[direction-wedge.md](direction-wedge.md).

**Test count:** 122 passed before and after (`uv run pytest`) — no tests added (K7; none
requested).

**Files touched:** `agent_core/context/context_bus.py`, `agent_core/cli.py`,
`agent_monitoring/db_sqlite.py`, `agent_monitoring/db_postgres.py`, `agent_monitoring/db.py`,
`agent_monitoring/notifications.py`, `claude_plugin/skills/incident-learning/SKILL.md`,
`docs/constitution/product/map/01-feature-map.md`,
`docs/constitution/specs/phase-3/05-policy-guardrail-flow/spec-plan.md`,
`docs/constitution/specs/phase-3/05-policy-guardrail-flow/tasks/01-guardrail-payload-and-creator.md`,
`docs/status/direction-wedge.md`.

**Nothing left unverified for Task 01.**

**Next session starts:** Task 02 — [Approve Handler and the Guarded Write Path](../constitution/specs/phase-3/05-policy-guardrail-flow/tasks/02-approve-handler-and-write-path.md).
Its Before-you-start block names what's already settled (PR mechanism, no retroactivity, manual
review only). Nothing further to settle before starting; implement `_approve_guardrail_approval`
in `agent_monitoring/api.py`, the `product-rules.md` write function guarded by a resolved
approval, and the `ProductRules`-parse validation step.

---

## 2026-08-24 — phase-3/05 (Policy Guardrail Flow): Task 02 implemented — spec complete

**Spec:** [05 — RCA → Policy Guardrail Flow](../constitution/specs/phase-3/05-policy-guardrail-flow/spec-plan.md)

**Mode B, Task 02 (Approve Handler and the Guarded Write Path) — Steps 1–6, all done.**

- **Step 1** — `_approve_guardrail_approval(conn, approval, org_id, resolved_by)` added to
  `agent_monitoring/api.py`, modelled on `_approve_patch_approval`.
- **Step 2** — Registered as a `type == "policy_guardrail"` branch inside `approve_approval`
  (no new route). `reject_approval` gained `policy_guardrail` alongside
  `code_correction_patch`/`feature_spec_build` in its no-branch-yet-exists tuple (none of the
  three have a `pr_url` to comment on at reject time).
- **Step 3 — the write, split into three functions rather than one, each independently readable:**
  - `_write_guardrail_rule(conn, org_id, approval_id)` — **the guard.** Re-fetches the approval by
    id and verifies `type == "policy_guardrail"` and `status == "pending"` before doing anything,
    independently of `approve_approval`'s own pending check (spec's non-negotiable: "no code path
    may write `product-rules.md` without a resolved approval," enforced in code twice, not once).
  - `_write_guardrail_rule_locked(repo_root, rules_path, data, branch_prefix)` — RepoLock-serialized
    (same reason as `apply_and_propose_patch`: an approval-resume racing a concurrent CLI
    invocation against the same checkout). `git checkout -b` a new branch, `_append_guardrail_entry`
    inserts a bullet — rule text, source incident, implicated files, rationale — directly under the
    matching `## Always Do`/`## Ask First`/`## Never Do` heading (or appends a new heading if the
    target repo's `product-rules.md` doesn't have one yet, since a bullet list rather than a table
    row works regardless of whether the target repo formats guardrails as a table the way this
    repo's own §6 does), then `ProductRules(rules_path)` runs as the correctness check in place of
    a test command.
  - On `ProductRules` raising or parsing empty: `git checkout -- <rules_path>` reverts the edit,
    no commit, no PR — the abort-before-commit Decision 1 called for. On success: commit, push,
    `gh pr create`, mirroring `_apply_and_propose_patch_locked`'s sequence.
  - `GuardrailWriteResult` (new, `agent_core/context/context_bus.py`, beside
    `PolicyGuardrailCandidate`) carries the result — `status: write_failed | proposed`, `branch`,
    `pr_url`, `detail` — mirroring `CodeCorrectionResult`'s shape.
- **Step 4** — On success: `resolve_approval(status="approved")`; chains a
  `type="policy_guardrail_pr"` approval (`persona="tech_lead"`, matching `code_correction_pr`)
  carrying the PR URL; `record_run_complete(status="succeeded")`; `notify_approval_created`. Added
  `"policy_guardrail_pr"` to `agent_monitoring/notifications.py::_LABELS`.
- **Step 5** — On failure (parse check, apply, push, or PR creation): `resolve_approval(status=
  "write_failed", reason=result.detail)`; `record_run_complete(status="failed", error=...)`. Never
  `approved` when nothing was written.
- **Step 6** — Answered by Step 3's `_write_guardrail_rule`: it takes an approval id, not a raw
  payload, and re-verifies pending status against the DB itself — a prompt instruction never
  enters the enforcement path.

**Evaluation criteria — all met and verified against a scratch git repo + scratch SQLite DB**
(remote bare repo so push succeeds; `gh` mocked via `monkeypatch`-equivalent module-attribute
swap on `api._run_gh`, matching how `tests/agent_monitoring/test_api.py` already mocks it for
`code_correction_patch`):

- No code path writes `product-rules.md` without a resolved approval — verified by reading every
  caller (see Step 3's guard chain above), not by testing the happy path alone.
- Rejecting captures a reason and writes nothing — verified: rejected a pending `policy_guardrail`
  approval, confirmed `status="rejected"`, `reason="not needed right now"`, and
  `product-rules.md`'s content byte-for-byte unchanged (`before == after`).
- A `ProductRules` parse failure aborts before commit — verified: monkeypatched
  `agent_core.context.codebase_map.ProductRules` to raise, called `_write_guardrail_rule` directly,
  confirmed `status="write_failed"` with the parse error in `detail`, `git show HEAD:<rules_path>`
  matched the pre-edit content exactly, and `git log` showed no guardrail commit.
- A failed write resolves with a distinct status, never `approved` — `write_failed`, confirmed in
  both the parse-failure case above and by code inspection of `_approve_guardrail_approval`'s
  branch.
- The appended rule carries provenance — verified: end-to-end run through `agent-cli
  propose-guardrail` → `approve_approval` (real dispatch, not called directly) produced a merged
  `product-rules.md` containing the rule text, `Source incident: incidents/2026-07-14-checkout-
  500s.md`, and the implicated file; the chained `policy_guardrail_pr` approval carried the mocked
  PR URL and `status="pending"`; the run resolved `status="succeeded"`.
- The next Product Understanding run picks up the new rule with no further wiring — by
  construction: `agent_core/agents/product_understanding.py:183` already reads
  `product-rules.md` fresh every run; this task never touches that read path.

**Test count:** 122 passed before and after (`uv run pytest`) — no tests added (K7; none
requested). Verification was a standalone scratch script (deleted after — not a committed test
file), same convention as Task 01's own verification.

**Docs updated in the same session:** `docs/constitution/product/map/01-feature-map.md` (F2b
flipped ✅, reverse-index rows for `agent_monitoring/api.py`); `docs/constitution/product/map/04-data-contracts.md`
(`GuardrailWriteResult.status` row, `approvals.status`'s `write_failed`, the `persona` note now
covers `policy_guardrail_pr`); `docs/architecture/08-crosscutting-concepts.md` (`RepoLock`'s second
caller); spec-plan.md's Start-here table, Status line, Success Criteria, Review Notes; Task 02's
own Steps/Evaluation Criteria.

**Nothing left unverified for Task 02.** Spec 05 (RCA → Policy Guardrail Flow) is now complete —
both tasks done, all Success Criteria met and verified.

**Next session:** no open task remains in phase-3/05. The next phase-3 spec work (if any) starts
fresh — check `docs/constitution/specs/phase-3/` for what's scheduled next.
