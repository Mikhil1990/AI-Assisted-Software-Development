# U2 · tasks/03 — Settings-writing answers and the import are admin-only; sign-offs get an owner

**Session A — last.** `tasks/02`'s criteria must be verified first.

## ⚠️ Before you start

- Read ADR 0134 §3 and the spec's VD6, VD7, VD8 and Review Notes 2, 6, 7, 10.
- **Closed, not choices:** the answer gate lives in the shared `ingest_profile_answer`, not the route alone
  (VD6); sign-off assignment reuses `_resolve_org_persona_assignee` and **does not** change who may sign
  (VD7); the import is admin-only on the server (VD8). No org-wide product-manager or domain-expert slot.
- Read `_helpers.py` `ingest_profile_answer`, `_write_through_org_runtime_config`,
  `_resolve_org_persona_assignee`, `_require_section_ratification_approver`; `_app.py`
  `api_ingest_profile_answer`, `api_open_section_ratification`, `api_import_product`; how an existing
  admin-only route checks role (`db.get_org_role`); `agent_core/cli/onboard.py` `report_answer` and its
  HTTP/spool branch.

## Steps

1. **Answer gate (VD6).** At the top of `ingest_profile_answer`, after resolving `field`: if
   `field.writes_through_to == "org_runtime_config"` and `produced_by != "auto"` and not `unknown` and
   `updated_by is not None` and `db.get_org_role(conn, org_id, updated_by) != "admin"` → raise
   `PermissionError("An admin answers this question — it changes your workspace settings")`, before any
   write. `api_ingest_profile_answer` maps `PermissionError` → 403.
2. **CLI (Review Note 6).** Confirm by reading that a 403 from `POST /api/profile/answers` is logged as not
   saved and **not spooled**; if the HTTP branch spools any non-2xx, change it to not spool 403.
3. **Sign-off assignment (VD7).** In `api_open_section_ratification`, replace the `sre_ops`-only branch with
   `assigned_to, _ = _resolve_org_persona_assignee(conn, identity.org_id, body.persona)` for every persona.
   `_require_section_ratification_approver` unchanged.
4. **Import admin-only (VD8).** `api_import_product` → 403 unless `db.get_org_role(...) == "admin"`, before
   `run_product_import`.
5. **Docs.** `map/05-surface-map.md` rows for the three routes (403 conditions, assignment);
   `docs/product/hitl-decision-model.md` if it names who opens or owns a `section_ratification`.
6. **Close session A** — implementation-log entry per `CLAUDE.md` §2.3.1.

## Evaluation Criteria

| # | Criterion | Signal |
|---|---|---|
| 1 | A member's settings-writing answer is refused with no row written | scratch DB, member PAT/session: `POST /api/profile/answers` for a v2 `org_runtime_config` field → 403; `product_profile_answers` count unchanged |
| 2 | An admin's same answer is stored and written through | admin identity → 201; `org_runtime_config` updated |
| 3 | A member's non-settings answer and any `auto` answer still store | member → 201 on a plain field; `produced_by: "auto"` on a settings field → 201 |
| 4 | The hosted in-process path is not gated | `ingest_profile_answer(..., updated_by=None, produced_by="interview")` on a settings field → returns a row |
| 5 | A section 01 sign-off gets the earliest admin | `POST /api/baseline/sections/{id}/ratification` `persona=product_manager` → response `assigned_to` == earliest admin's `user_id` |
| 6 | `sre_ops` unchanged; signing rule unchanged | section 07 still resolves the `sre_ops` slot; `git diff` of `_require_section_ratification_approver` → empty |
| 7 | Import refused for a member, allowed for an admin | member → 403; admin → 200 or a conflict body |
| 8 | A 403 answer is not spooled | local run as a member (or stubbed 403) → no new line in `profile-answers.jsonl` |
| 9 | Suite | `uv run pytest`; updated assertions (e.g. sign-off `assigned_to is None`, import open to members) each named in the log |
