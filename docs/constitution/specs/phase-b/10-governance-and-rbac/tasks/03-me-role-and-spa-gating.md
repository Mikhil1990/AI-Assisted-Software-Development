# Task 03: `/me` role field and minimal SPA gating

**Spec:** [Governance, RBAC & Escalation Routing](../spec-plan.md) — Implementation Plan steps 9–10
**Depends on:** task 02 (the admin role is enforced server-side; this only hides controls that would
`403` anyway).
**Stream:** `stakeholder-sync`
**Decisions:** all closed — VD5 (minimal SPA gating, no admin console). [ADR 0045](../../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md).

---

## ⚠️ Before you start — address these first

1. **`role` is the caller's role in the *current* org (Review Note 7)** — not a global attribute.
   Add it in `_me_payload`, which is the single identity representation shared by `GET /api/me` and
   `POST /api/session/switch-org`; the `org_id` override path there must produce the *new* org's
   role.
2. **This is gating, not an admin console (VD5).** Hide the controls a non-admin cannot use. Do not
   build a member-management screen — that overlaps S3.
3. **Server-side enforcement already exists (task 02).** If this task is skipped the app is still
   correct — a non-admin just sees buttons that `403`. So keep the change small.
4. **No new tests unless the user asks (K7).** A frontend typecheck/build pass is the signal here.

---

## Steps

1. **`_me_payload`** (`agent_monitoring/api.py`, ~L907): add `role` to the returned dict — the
   caller's role in the effective org (`org_id` param override respected):
   ```python
   effective_org = org_id or identity.org_id
   role = db.get_org_role(conn, effective_org, identity.user_id)
   ...
   "role": role,
   "orgs": [ {"id": o["id"], "name": o["name"],
              "role": db.get_org_role(conn, o["id"], identity.user_id)} for o in ... ],
   ```

2. **Frontend types** (`agent_monitoring/frontend/src/types.ts`): add `role: "admin" | "member"` to
   the `MeResponse` type and `role` to each entry of its `orgs` array.

3. **Gate the controls** — wherever the SPA renders them, wrap in `me.role === "admin"`:
   - the "Invite member" button / form (Settings → Members or wherever `inviteMember` is called);
   - repo-connection add / remove / onboard / reindex actions;
   - the org-rename field.
   A non-admin sees the lists (members, repos) read-only. Prefer hiding the control over disabling
   it, matching the SPA's existing pattern.

4. **A short note** near the gated controls in the code (comment) pointing at ADR 0045 / this spec,
   so the next person knows the gate is intentional and server-enforced.

5. **Map.** `map/05-surface-map.md`: note `GET /api/me` now returns `role`. `map/01-feature-map.md`:
   if there is a "governance / roles" feature row, add it pointing at this spec; otherwise leave it.

---

## Evaluation Criteria

- [ ] `GET /api/me` (admin identity) → `role: "admin"`; (member identity) → `role: "member"`
- [ ] After `POST /api/session/switch-org` to an org where the caller is a plain member, the
      response `role` is `"member"`
- [ ] Each `orgs[]` entry carries the caller's role in that org
- [ ] In the running SPA, a member account does not see the invite button, repo-admin controls, or
      the rename field; an admin account does
- [ ] `npm run build` / `tsc --noEmit` (whatever the frontend uses) passes
- [ ] `uv run pytest` passes at ≥ task-02 baseline (a `_me_payload` test may be updated to assert
      `role`, no new suite required)
- [ ] `map/05-surface-map.md` reflects the `/me` change

---

## Close the loop

- Append a dated entry to `docs/status/phase-b-implementation-log.md`: steps by number, criteria +
  signal, test count, files touched.
- **Flip the spec Status line** to `built <date>` (all three tasks done) and update its § Start here
  table.
- Dated entry in `docs/status/stakeholder-sync.md`.
- Update `docs/constitution/specs/README.md` row 10 and `docs/roadmap/unit-catalog.md` S1
  (`✅ Built`), and `CLAUDE.md` §8's "Not built" list (RBAC / per-person inboxes line — S1 is done,
  S2 `assigned_to` still open).
- Reconcile every doc section the `docs_sync` hook names.
