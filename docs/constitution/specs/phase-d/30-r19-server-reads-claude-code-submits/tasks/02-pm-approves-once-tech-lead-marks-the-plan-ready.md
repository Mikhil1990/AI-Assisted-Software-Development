# Task 02 — The PM approves the feature once; the Tech Lead marks the plan ready to build

**Spec:** [phase-d/30](../spec-plan.md) · **ADRs:** [0151](../../../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) §1, [0152](../../../../../decisions/0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md) §4, [0149](../../../../../decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) §2
**Session:** A (second; only after `tasks/01` is verified in full).
**Migration:** none. **New tests:** none unless asked.

---

## ⚠️ Before you start

- `tasks/01`'s criteria are all recorded as verified in the implementation log. If not, stop.
- Read VD5, VD6, VD7. Read `_approve_level_1_decision` (`_helpers.py:3485`), `_open_ratified_persona_gates`
  (`:3417`), `_maybe_open_closing_gate` (`:2972`), `_approve_feature_spec_build_approval` (`:1038`),
  and `plan_build.py:412–495` where the `feature_spec_build` approval is created.
- **Marking ready queues nothing.** There is no branch where approval "still enqueues build for hosted
  orgs" — ADR 0149 §2 removed hosted code generation for everyone.
- Existing pending `feature_spec` gates are **not** withdrawn or migrated (VD5) — they drain.

## Steps

1. **§03 at level-1:** on approve, `_approve_level_1_decision` sets dossier section `03` to `ratified`
   (via `db.update_dossier_sections`), whatever the ratified set.
2. **Stop opening the PM gate:** remove `product_manager` from `RATIFIED_PERSONA_APPROVAL_GATE` and
   `COVERED_AUTO_PERSONAS`; keep `"feature_spec"` in `DOSSIER_GATE_TYPES`; add `"feature_spec"`
   explicitly to `_maybe_open_closing_gate`'s pending check with an ADR 0151 comment. Remove §03 from
   `CONDITIONAL_SECTION_PERSONA` if present, so level-1 never marks it `not_required`.
3. **Closing fallback:** the closing `feature_scope` signer falls back to `product_manager` (VD6).
4. **Plan approval owner:** where `create_feature_spec_build_approval` is called, pass
   `persona="tech_lead"` and `assigned_to` resolved dossier Tech Lead claim → org `tech_lead` slot →
   earliest admin (substitute flag as `_resolve_org_persona_assignee` returns it). Extend the db
   function on **both** backends if it lacks those parameters.
5. **Mark ready:** `_approve_feature_spec_build_approval` keeps the packet-signing block (lines
   1058–1065) and resolves the approval `approved`; delete the task-file write to
   `data.repo_root/feature-plans/approved` and the `enqueue_job("build", …)` call and its
   `enqueue_failed` branch. Rename nothing else.
6. **SPA:** wherever the approval card for `feature_spec_build` labels the action (grep
   `feature_spec_build` in `agent_monitoring/frontend/src`), the approve button reads "Mark ready to
   build" and the explainer says the build happens in the developer's Claude Code. The Dossier screen
   no longer shows a PM `feature_spec` step for new dossiers.
7. **Docs:** `architecture/06` Scenario B steps for plan approval and §03; `map/03` runtime flow row
   for plan approval; `blocks/feature-planning.md` gate table if it names the PM.

## Evaluation Criteria

1. Scratch script: open a dossier, approve level-1 as the PM with `ratified_personas` that **excludes**
   `product_manager` → dossier §03 is `ratified`; no approval of type `feature_spec` was created
   (print the approval types for the run).
2. The same with `product_manager` **included** → still no `feature_spec` approval; §03 `ratified`.
3. A dossier seeded with a **pending legacy** `feature_spec` gate: the closing `feature_scope` does not
   open until the PM resolves it; after resolution it opens (print both states).
4. With no Business Stakeholder ratified, the closing gate's `persona` is `product_manager`.
5. A `feature_spec_build` approval created by planning has `persona == "tech_lead"` and the expected
   `assigned_to` for each of the three fallback cases (print all three).
6. Approving it as the Tech Lead: the `feature_spec` packet is `signed` with `signed_by` = the Tech
   Lead; `jobs` count unchanged; no file under any `feature-plans/approved` directory created
   (`find / -path '*feature-plans/approved*' -newer <marker>` on the temp root → empty).
7. `grep -rn 'enqueue_job("build"' agent_monitoring` → empty.
8. Browser: the card shows "Mark ready to build" (screenshot path in the log).
9. `uv run pytest` count recorded; updated tests named.
