# Task 01 — urgency columns, age_days, urgency route, SPA bands

**Spec:** [phase-b/27](../spec-plan.md) · **Unit:** S5 · **Stream:** `stakeholder-sync` · **Mode B**
**State:** ✅ built 2026-08-30 (`pytest 182`, frontend build clean)

---

## ⚠️ Before you start

- Read the spec plan's **§Start here** and **§Review Notes** in full — the eight notes each
  pass a naive reading of the criteria.
- The product decision is **already closed** by [ADR 0035](../../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)'s
  2026-08-27 amendment. Do not re-open "days vs hours", "can I flag my own item", or "table
  vs columns" — days, no, columns (the S2 `assigned_to` precedent).
- Record the baseline first: `uv sync --extra dev --extra monitoring && uv run pytest` →
  expect **177 passed**. Say so if it differs.
- **Do not couple to S2.** Read `approval["assigned_to"]` for the `403` guard only; never
  require it, write it, or change `list_approvals(assigned_to=…)`.
- **`400` for a missing reason** (not `422`) — the done-condition names it. `403` for the
  assignee raising their own item.
- No new timestamp column for age. `age_days` is derived on read.
- K7: the test module is **approved** (VD6) — write it, don't ask again.

---

## Steps

1. **Migration** `agent_monitoring/migrations/versions/0022_approvals_urgency.py` —
   `revision = "0022_approvals_urgency"`, `down_revision = "0021_recommendations"`.
   `upgrade`: three `op.add_column("approvals", sa.Column("urgency_raised_by", sa.Text(), nullable=True))`
   and likewise `urgency_reason`, `urgency_raised_at`. `downgrade`: `with op.batch_alter_table("approvals") as b:` drop all three.
   Verify a SQLite `alembic upgrade head` → `downgrade 0021_recommendations` → `upgrade head` round-trip
   and `PRAGMA table_info(approvals)` shows the three columns.

2. **Store helper** — in `db_sqlite.py` and `db_postgres.py`:
   `set_approval_urgency(conn, approval_id, raised_by, reason) -> None` —
   `UPDATE approvals SET urgency_raised_by = ?, urgency_reason = ?, urgency_raised_at = ? WHERE id = ?`
   with `_now()` for the timestamp; `conn.commit()`. Postgres uses `%s` and `with conn.cursor()`.
   Add `set_approval_urgency` to **both** import blocks in `db.py` (alphabetical — immediately
   before `set_dossier_primary_run_id`).

3. **`api.py` — `_age_days`** (module level, near the other small helpers):
   ```python
   def _age_days(created_at: str) -> int:
       try:
           delta = datetime.now(timezone.utc) - datetime.fromisoformat(created_at)
       except (ValueError, TypeError):
           return 0
       return max(0, delta.days)
   ```
   Confirm `datetime` / `timezone` are already imported in `api.py` (they are — used elsewhere).

4. **`api.py` — `api_list_approvals`**: return
   `[{**row, "age_days": _age_days(row["created_at"])} for row in db.list_approvals(conn, identity.org_id, status=status, assigned_to=me)]`.
   Nothing else about the route changes.

5. **`api.py` — model** `class UrgencyRaiseRequest(BaseModel): reason: str` (next to
   `RecommendationCreateRequest`).

6. **`api.py` — `POST /api/approvals/{approval_id}/urgency`** (`Depends(require_csrf_header)`):
   - `text = body.reason.strip()` → `HTTPException(400, "A reason is required to raise urgency")` if empty
   - `approval = db.get_approval(conn, identity.org_id, approval_id)` → `404` if `None`
   - `approval["status"] != "pending"` → `409` (message mirrors the recommendations route)
   - `identity.user_id and identity.user_id == approval.get("assigned_to")` →
     `HTTPException(403, "Urgency is raised by another stakeholder, not the item's assignee")`
   - `db.set_approval_urgency(conn, approval_id, identity.user_id or "unknown", text)`
   - return `{"approval_id": approval_id, "urgency_raised_by": identity.user_id or "unknown", "urgency_reason": text}`

7. **`frontend/src/types.ts`** — on `Approval`: `age_days?: number;`
   `urgency_raised_by?: string | null; urgency_reason?: string | null; urgency_raised_at?: string | null;`

8. **`frontend/src/api.ts`** — `raiseUrgency(approvalId: string, reason: string)` →
   `request(\`/approvals/${approvalId}/urgency\`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ reason }) })`.

9. **`frontend/src/pages/Approvals.tsx`**:
   - `ageBand(days: number)` → `{ label: "fresh"|"aging"|"stalled", className: string }`:
     `days >= 7` → stalled; `days >= 3` → aging; else fresh.
   - In `ApprovalCard`, render an age chip in/next to `.approval-card-meta` using
     `approval.age_days ?? 0` and the band class.
   - When `approval.urgency_raised_by`, render a `.urgency-banner`: the reason (prominent),
     "raised by {name}" (resolve via a members lookup if one is already in scope, else the
     raw id), and `formatDateTime(approval.urgency_raised_at)`.
   - When `!approval.resolved_at`, add a "Raise urgency" reason `<input>` + button next to the
     reject control; on click call `raiseUrgency(approval.id, urgencyReason)` then `onResolved()`;
     surface the server error string (the `400` / `403` message) in the existing `error` banner.
   - `index.css`: `.age-band-fresh|aging|stalled` (small pill, muted / amber / red using the
     existing `--yellow` / `--red` tokens) and `.urgency-banner` (red-soft background, matches
     `.error-banner` weight but not an error).

10. **Tests** — `tests/agent_monitoring/test_queue_urgency.py`, reusing the `_mint_pat` /
    `_seed_dossier_with_scope_gate` pattern from `test_recommendations.py`:
    - non-assignee member `POST /urgency` `{reason: "  blocking release  "}` → `200`;
      `db.get_approval(...)["urgency_reason"] == "blocking release"` and `urgency_raised_by` set;
    - empty reason `{reason: "   "}` → `400`;
    - assign the gate to a user (`db.set_pending_approvals_assignee` or seed `assigned_to`),
      that user raising urgency → `403`;
    - `nonexistent` id → `404`; other-org PAT → `404`;
    - approve the gate as admin, then `POST /urgency` → `409`;
    - seed an approval with `created_at` 10 days ago; `GET /api/approvals` → that row's
      `age_days >= 10`, a freshly created row's `age_days == 0`.

11. **Docs** — `map/04` (three `approvals` columns, after the `assigned_to` note), `map/05`
    (the `POST /api/approvals/{id}/urgency` row + `age_days` on the `GET /api/approvals` row).
    Implementation-log + stakeholder-sync entries. Flip the spec Status line to `built`.

---

## Evaluation Criteria (measured)

| # | Criterion | Signal |
|---|---|---|
| 1 | Baseline recorded | `uv run pytest` → `177 passed` before first edit |
| 2 | Migration round-trips | `alembic upgrade head` → `downgrade 0021_recommendations` → `upgrade head` all exit 0; `PRAGMA table_info(approvals)` lists `urgency_raised_by`, `urgency_reason`, `urgency_raised_at` |
| 3 | `age_days` derived | `GET /api/approvals` row for a gate created 10 days ago has `age_days >= 10`; a just-created row has `age_days == 0`; no `age_days` column in `PRAGMA table_info(approvals)` |
| 4 | Non-assignee raises urgency | `POST /api/approvals/{gate}/urgency` `{reason: " x "}` with a non-assignee `role="member"` PAT → `200`; `db.get_approval(...)["urgency_reason"] == "x"`, `urgency_raised_by` == that user |
| 5 | Reason required | empty / whitespace reason → `400` |
| 6 | Guards | assignee raising own item → `403`; unknown id → `404`; other-org PAT → `404`; approved gate → `409` |
| 7 | No self-priority | no `priority` column or request field anywhere in the diff; urgency write always carries a non-empty reason + a raiser id |
| 8 | SPA | `tsc -b && vite build` clean; `ApprovalCard` renders an `.age-band-*` pill and, when set, a `.urgency-banner` with the reason |
| 9 | Suite | `uv run pytest` → `182 passed` |

---

## Result (2026-08-30)

All nine criteria met. `pytest 177 → 182` (`tests/agent_monitoring/test_queue_urgency.py`,
5 test functions). Frontend `tsc -b && vite build` clean. Migration `0022` round-trip verified
on SQLite (`command.downgrade` → `command.upgrade` both exit 0; `PRAGMA table_info(approvals)`
confirms the three `urgency_*` columns present after re-upgrade, absent after downgrade; no
`age_days` column anywhere). `map/04` + `map/05` reconciled. **No ADR** — storage mirrors S2's
`assigned_to` column-add (revision `0015`).

**Unverified:** the in-app multi-account walkthrough — needs a live OIDC deployment with two
accounts, the same gap noted for S3/S4/S6; Postgres against a live DB (code mirrored, not run).
The route behaviour (`400` no reason, `403` own item, `age_days` derived) is covered end-to-end
through the real API by the pytest module. See the phase-b implementation log 2026-08-30 entry
for the signal-by-signal record.
