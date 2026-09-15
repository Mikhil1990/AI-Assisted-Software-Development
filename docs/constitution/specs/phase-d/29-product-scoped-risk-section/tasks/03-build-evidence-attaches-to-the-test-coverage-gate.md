# Task 03 — Build evidence attaches to the `test_coverage` gate

**Spec:** [phase-d/29](../spec-plan.md) · **ADR:** [0136](../../../../../decisions/0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md) §2/§3
**Session:** B (on its own). **Migration:** none (VD8). **New tests:** none (K7).

---

## ⚠️ Before you start

- Confirm from [status/agent-context.md](../../../../../status/agent-context.md) that session A
  (`tasks/01` + `tasks/02`) is done and verified. This task closes the window session A opens: after
  `tasks/02` nothing maintains the product §10 row, and until this task lands the `test_coverage`
  auto-verdict is still reading it (Review Note 5).
- Read **ADR 0136 §2 and §3**, **ADR 0073 in full** (the attach pattern you are copying — evidence on
  the gate's `patch_data`, never merged into a section's text), and this spec's **Review Note 8**.
- **Know the distinction before you touch anything.** §10 has two unrelated meanings, and only one is
  changing:
  - **The dossier's own §10 checklist item** — `dossiers.sections_json`, flipped to `ratified` by
    `DOSSIER_GATE_SECTION` (`agent_monitoring/api/_helpers.py:1279, 2991`). This is per-dossier work
    state. **It is correct, it is not the product baseline, and it does not change.**
  - **The product `baseline_sections` §10 row** — the one that was being overwritten per dossier and
    that `tasks/02` stopped writing. Only its use as *auto-persona context* is wrong.
  Do not "tidy" `DOSSIER_GATE_SECTION`, `RATIFIED_PERSONA_APPROVAL_GATE` or
  `DOSSIER_RATIFIABLE_SECTIONS` — none of them is part of this gap.
- **Settle first and tell the user which you chose:** where the build-evidence lookup runs when the
  gate opens. The `test_coverage` gate opens server-side at level-1 approval
  (`RATIFIED_PERSONA_APPROVAL_GATE`), where the dossier carries `pr_url` but no `pr_number` — reuse
  the existing `agent_core.integrations.github_pr.parse_pr_url`, already imported in `_helpers.py:739`,
  rather than writing a second URL parser or adding a column.

## Steps

1. **Attach the evidence at gate-open.** When the `test_coverage` gate is created, look up the same
   thing `cmd_open_dossier` looks up today — the most recent succeeded `action="build"` run for this
   org and PR number — and record it in the gate's `patch_data`: run id, status, pr number, and the
   report text, under a clearly named key. ADR 0073's shape exactly: **a property of the gate, not of
   any section.** No new table and no new column.
2. **No match attaches nothing** — not an empty object that reads like evidence. The dossier already
   models this as `state["10"] = "waiting_for_build"`; the gate simply carries no evidence key.
3. **Repoint the auto-persona context.** Remove `"test_coverage"` from `_AUTO_PERSONA_GATE_SECTIONS`
   (`agent_core/cli/dossier.py:418–421`) and build the `test_coverage` mandate context from **the
   gate's own attached evidence**, never from `get_baseline_section`. `feature_scope` (§01) and
   `feature_spec` (§03) keep reading the baseline unchanged — those sections are product-scoped,
   correctly derived, and not part of this gap.
4. **Fail closed on absent evidence** (Review Note 8): a `test_coverage` auto-persona decision with no
   attached build evidence **raises**, in the same posture as `_parse_auto_verdict`'s unparseable
   reply (ADR 0053 §4). Never "no evidence, therefore approve".
5. **Render the attached evidence on the gate card.** `Approvals.tsx` already renders
   `audit_report_narrative` for a §11 `section_ratification` (unit S7) — copy that panel's shape for
   the `test_coverage` card so the QA / Test Owner sees the test-run evidence beside what they are
   signing. Do not add a route: the evidence is in `patch_data`, which the card already parses.
6. **Reconcile the docs the `docs_sync` hook names** — at minimum `map/05-surface-map.md`'s
   `test_coverage` gate row and `map/04-data-contracts.md`'s `approvals.patch_data` payload table,
   which must list the new key.

## Evaluation Criteria

Verify each with **real printed output**.

1. A `test_coverage` gate opened for a dossier **with** a matched build run carries the evidence in
   `patch_data`. Print the stored payload.
2. A `test_coverage` gate opened with **no** matched build run carries **no** evidence key — not an
   empty one. Print the stored payload.
3. `grep -n "_AUTO_PERSONA_GATE_SECTIONS" -A 5 agent_core/cli/dossier.py` shows `test_coverage`
   **gone** and `feature_scope`/`feature_spec` **unchanged**. Paste it.
4. A `test_coverage` auto-persona decision cites the **dossier's own** run id in its context. Print
   the assembled context, with the run id visible.
5. Two dossiers open against the same repository produce **different** `test_coverage` contexts,
   each citing its own build run. Print both — this is the bug being closed.
6. A `test_coverage` auto-persona decision with no attached evidence **raises** and approves nothing.
   Print the exception message.
7. `feature_scope` and `feature_spec` auto-persona contexts are **byte-identical** to before this
   task for the same fixture. Print both before and after.
8. Approving a `test_coverage` gate still flips the **dossier's** `sections_json["10"]` to `ratified`
   and still reaches `_maybe_open_closing_gate`. Print the dossier row after the approval.
9. The gate card renders the attached evidence, and a gate with none renders without an empty panel
   or a crash. Describe both, with the rendered text.
10. Every doc section the `docs_sync` hook named is reconciled; list them and what changed in each.
11. `uv run pytest` — **do not run it**; state the count as owed to the user, who will run and verify
    it at the end of the spec.
