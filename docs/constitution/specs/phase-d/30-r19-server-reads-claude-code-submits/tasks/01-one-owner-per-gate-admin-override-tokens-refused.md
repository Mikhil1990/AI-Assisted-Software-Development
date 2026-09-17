# Task 01 — One owner per gate, the admin overrides, a token never decides

**Spec:** [phase-d/30](../spec-plan.md) · **ADR:** [0151](../../../../../decisions/0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md)
**Session:** A (first of two; `tasks/02` starts only after every criterion below is verified).
**Migration:** none (VD3). **New tests:** none unless the user asks (K7); update superseded ones.

---

## ⚠️ Before you start

- Read ADR 0151 in full and the spec's **VD1–VD4**, **Review Notes 1–5**.
- Read `_require_assigned_or_substitute` (`agent_monitoring/api/_helpers.py:1509`),
  `_require_level_1_eligible_or_substitute`, `_require_not_requester`, `_resolve_org_persona_assignee`
  (`:2932`), `_require_cloud_change_approver`, and the dispatch in `approve_approval` (`:3919`),
  `reject_approval`, `resolve_approval_decision` (`:4232`). **Copy their shape; do not add a
  permission framework, a decorator registry or a policy table beyond the one dict in Step 1.**
- **This task changes who may act, not what acting does.** `feature_spec_build` still behaves as today
  apart from the check — `tasks/02` changes its effect and its owner.
- Settle before writing: for each gate type in VD1, whether a dossier is reachable from the approval
  (`get_dossier_by_run_id` / `patch_data`). Write the answer as a short list in the implementation log.

## Steps

1. **Add `GATE_OWNER_PERSONA`** in `_helpers.py`: gate type → owning persona for the fixed rows of
   VD1 (`feature_spec_build`, `feature_build_pr`, `code_correction_pr`, `code_correction_patch`,
   `policy_guardrail`, `pr_review` → `tech_lead`; `profile_ratification` → `product_manager`). The
   dynamic rows (`planning_question` → `approval["persona"]`, `section_ratification` →
   `SECTION_ACCOUNTABLE_PERSONA[section]`) are resolved in Step 2, not tabled.
2. **Add `_require_gate_owner(conn, approval, org_id, identity)`**: resolve the persona (Step 1 or the
   dynamic rule); if a dossier is reachable, call `_require_assigned_or_substitute`; otherwise allow the
   `org_personas` holder of that persona or an org admin, else raise `DossierGateForbidden`. Gates
   that already have their own check (dossier gates, level-1, `ui_review`, `cloud_change`,
   `seam_change`, `drift_check`, `sre_ops` branches) keep it — do not route them through this.
3. **Call it first** in every branch of `approve_approval` and `reject_approval` that has no check
   today (spec Start-here item 1), **before any write** (Review Note 2), and in the `hold` branch of
   `resolve_approval_decision` for every gate type (using the gate's own existing check where it has
   one).
4. **Packets:** `POST /api/packets/{id}/sign` and `POST /api/packets/absent` require the packet type's
   producer persona (`packet_types.PACKET_TYPES[type].producer_persona_or_agent`; `feature_spec` →
   `tech_lead`) via the same assigned-or-admin rule.
5. **Tokens:** add `require_cookie_decider` (a FastAPI dependency wrapping `require_org_csrf_header`,
   `403` with VD4's detail when `auth_source != "cookie"`) and use it on: `/api/approvals/{id}/approve`,
   `/reject`, `/decision`, `/api/packets/{id}/sign`, `/api/packets/absent`,
   `/api/baseline/sections/{id}/ratification`, `/api/dossiers/{id}/sections/{section}/ratify`,
   `/api/dossiers/{id}/level-1`. `/reject` uses form auth — apply the same check there.
6. **Level-1 owner:** `LEVEL_1_ELIGIBLE_PERSONAS = ("product_manager",)` (VD6). Keep the requester rule.
7. **Org slots:** `ALLOWED_ORG_PERSONAS = ("sre_ops", "tech_lead", "product_manager", "architect")`
   as an explicit tuple with an ADR 0151 §2 comment (VD3). Check `persona_packet_type_map` still
   returns the same mapping (it unions dossier and org personas).
8. **Settings panel:** in the Settings page, an admin-only "Org roles" section listing the four org
   slots with a member picker, calling the existing `GET|POST /api/orgs/{org_id}/personas`. Member view
   is read-only. Use `copy.ts` display names; no new component library.
9. **Docs:** `map/05` rows for each route in Step 5 (token refused) and the personas route (now four
   values); `docs/product/hitl-decision-model.md` — a dated line pointing to ADR 0151 for who approves
   what (decided; built by this task).

## Evaluation Criteria

Verify with a scratch script under the scratchpad using FastAPI `TestClient` against a temp SQLite
DB, printing a table: `gate_type · verb · caller → status`.

1. For each of the nine gate types in spec Start-here item 1: a member who is neither owner nor admin
   gets `403` on approve, reject, and each of `hold`/`recycle`/`kill`/`approve_with_conditions`; the
   owner gets non-`403`; an admin gets non-`403`. Print the table — **every row accounted for.**
2. After a refused call, the approval's `status`, the `jobs` row count and the `packets` row count are
   unchanged (print before/after).
3. With a PAT for an **admin**, all eight Step-5 routes return `403` with the VD4 detail; `GET
   /api/approvals` and `GET /api/packets` with the same PAT return `200`.
4. Level-1: an Architect or Tech Lead assigned on the dossier gets `403`; the PM gets through; a PM who
   is the requester gets `403`; an admin who is the requester gets `403`.
5. A dossier-less `pr_review`: the org `tech_lead` slot holder succeeds; a dossier-bound gate with a
   different dossier Tech Lead refuses the org slot holder (Review Note 5).
6. `POST /api/orgs/{org}/personas` accepts `tech_lead` and rejects `developer` with `400`.
7. In the browser (local run recipe in memory `project_u2_session_b_stage_strip`): the admin sees and
   saves the Org roles section; a member sees it read-only. Screenshot paths recorded in the log.
8. `uv run pytest` — count recorded; each updated test named with the ADR 0151 row it now reflects.
