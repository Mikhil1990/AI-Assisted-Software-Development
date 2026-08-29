# Task 02: Enforce the admin role on org-configuration routes

**Spec:** [Governance, RBAC & Escalation Routing](../spec-plan.md) — Implementation Plan steps 5–8
**Depends on:** task 01 (the `role` column, `db.get_org_role`, `api._require_org_admin`).
**Stream:** `stakeholder-sync`
**Decisions:** all closed — VD3 (config mutations only; reads + approval actions stay member-open),
VD6 (admin manages roles; last admin protected). [ADR 0045](../../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md).

---

## ⚠️ Before you start — address these first

1. **Confirm task 01 is merged and green.** Re-run `uv run pytest` and record the number — it is
   this task's baseline.
2. **Confirm the new tests with the user (K7).** Step 4 adds boundary + role-management tests.
3. **Only the six config-mutation routes gain the check (Review Note 4).** `POST invites`,
   `PUT /api/orgs/{id}`, and the four repo-connection routes (`create`, `delete`, `onboard`,
   `reindex`). **Do not** add `_require_org_admin` to any `GET` or to
   `POST /api/approvals/{id}/approve` / `/reject` — that is S3's decision and would regress the
   working single-operator inbox.
4. **Last-admin protection is on demotion *and* removal (Review Note 5).** Any path that would take
   an org's admin count to zero returns `409`.
5. **An admin may demote themselves** (Review Note 6) — only the *last* admin is blocked, not "the
   caller".
6. **Both backends** for `set_org_role` and `count_org_admins`.

---

## Steps

1. **Swap the dependency on the six routes** in `agent_monitoring/api.py`: replace
   `_require_org_membership(conn, identity, org_id)` with `_require_org_admin(conn, identity, org_id)`
   in:
   - `api_create_invite` (`POST /api/orgs/{org_id}/invites`)
   - `api_update_org` (`PUT /api/orgs/{org_id}`)
   - `api_create_repo` (`POST /api/orgs/{org_id}/repos`)
   - `api_delete_repo` (`DELETE /api/orgs/{org_id}/repos/{repo_id}`)
   - `api_onboard_repo` (`POST /api/orgs/{org_id}/repos/{repo_id}/onboard`)
   - `api_reindex_repo` (`POST /api/orgs/{org_id}/repos/{repo_id}/reindex`)
   Leave `api_list_members`, `api_list_repos`, `api_get_onboarding`, and every run/job/approval route
   on `_require_org_membership` (or their current dependency) untouched.

2. **`db.set_org_role(conn, org_id, user_id, role)`** and
   **`db.count_org_admins(conn, org_id) -> int`** in `db_sqlite.py`, `db_postgres.py`, and the
   `db.py` facade. `set_org_role` updates the row; returns `False` if no row matched (target not a
   member).

3. **New route `PUT /api/orgs/{org_id}/members/{user_id}`** (near `api_create_invite`):
   ```python
   @app.put("/api/orgs/{org_id}/members/{user_id}")
   def api_set_member_role(org_id, user_id, body: MemberRoleUpdateRequest,
                           identity: Identity = Depends(require_csrf_header)):
       with _conn() as conn:
           _require_org_admin(conn, identity, org_id)
           if body.role not in ("admin", "member"):
               raise HTTPException(422, "role must be 'admin' or 'member'")
           if db.get_org_role(conn, org_id, user_id) is None:
               raise HTTPException(404, "Not a member of this org")
           if body.role == "member" and db.get_org_role(conn, org_id, user_id) == "admin" \
              and db.count_org_admins(conn, org_id) <= 1:
               raise HTTPException(409, "Cannot remove the last admin")
           db.set_org_role(conn, org_id, user_id, body.role)
           return {"user_id": user_id, "role": body.role}
   ```
   `MemberRoleUpdateRequest`: `{ role: str }`. Uses `require_csrf_header` like the other mutations
   (a bearer PAT is CSRF-exempt already).

4. **If a member-removal route exists** (`DELETE /api/orgs/{org_id}/members/{user_id}`), add the same
   `count_org_admins <= 1` guard when the target is an admin. If none exists, do not add one — out of
   scope.

5. **`list_org_members` returns `role`:** add `m.role` to the `SELECT` in both backends; add `role`
   to the `OrgMember` interface in `agent_monitoring/frontend/src/types.ts` and to the
   `/api/orgs/{id}/members` response shape (it flows through unchanged if the dict carries it).

6. **Tests** (K7-confirmed), `test_auth_boundary.py` style with real PATs where the boundary is
   under test:
   - mint an admin PAT and a member PAT in the **same** org; `POST /api/orgs/{id}/invites` → `200`
     for admin, `403` for member. Same for `PUT /api/orgs/{id}` and one repo route.
   - a non-member's PAT still gets `403` (unchanged).
   - `GET /api/orgs/{id}/members` and `POST /api/approvals/{id}/approve` → `200` for the member PAT
     (VD3 not regressed).
   - `PUT /api/orgs/{id}/members/{uid}` `{role:"admin"}` by admin → `200`, `get_org_role` now
     `admin`; by member → `403`.
   - demote the sole admin → `409`; add a second admin, then demote the first → `200`.
   - `{role:"owner"}` → `422`; target who is not a member → `404`.

7. **Map.** `map/05-surface-map.md`: add `PUT /api/orgs/{org_id}/members/{user_id}` (admin-only) and
   mark the six routes admin-gated. `map/04-data-contracts.md`: `role` on the member-list response
   and the new request body.

---

## Evaluation Criteria

- [ ] `curl`/TestClient: admin PAT `POST /api/orgs/{id}/invites` → `200`; member PAT → `403`
- [ ] Member PAT: `GET /api/orgs/{id}/members` → `200`, `POST /api/approvals/{id}/approve` → `200`
      (not regressed)
- [ ] `PUT /api/orgs/{id}/members/{uid}` — admin promotes a member → `200` and `get_org_role`
      reflects it; member attempting it → `403`
- [ ] Demoting the only admin → `409`; demoting one of two admins → `200`
- [ ] `{role:"owner"}` → `422`; non-member target → `404`
- [ ] `grep -n "_require_org_admin" agent_monitoring/api.py` shows exactly the six config routes
      plus `api_set_member_role` — and **no** `GET` or approval route
- [ ] `list_org_members` returns `role`; `OrgMember` TS type has `role`
- [ ] `map/05-surface-map.md` + `map/04-data-contracts.md` updated
- [ ] `uv run pytest` passes at ≥ task-01 baseline + new tests

---

## Close the loop

- Append a dated entry to `docs/status/phase-b-implementation-log.md`: steps by number, criteria +
  signal, test count before/after, files touched, where task 03 starts (`/me` role field + SPA
  gating).
- Reconcile every doc section the `docs_sync` hook names.
