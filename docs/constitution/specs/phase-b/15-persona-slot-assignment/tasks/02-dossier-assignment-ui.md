# Task 02 — `Dossier.tsx` assignee select + substitute marker

**Spec:** [phase-b/15 — Persona Slot Assignment](../spec-plan.md) · **Unit S3** · **Mode B** · **Stream:** `stakeholder-sync`
**Depends on:** task 01 (the `POST .../assignments` route and the deleted claim route). **Blocks:** nothing — closes the unit.

---

## ⚠️ Before you start

1. **Read** the spec plan's **§ Start here**, **§ Review Notes 8–10**, and **§ Verified Decisions
   VD3, VD5**. Read [ADR 0050](../../../../../decisions/0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md)
   §5. Read task 01's implementation-log entry for exactly what landed.
2. **Confirm task 01 is merged and the suite is green.** Record `uv run pytest` again and the
   frontend baseline: `cd agent_monitoring/frontend && npm run build` (or the repo's typecheck
   script — check `package.json`).
3. **Closed decisions:** the SPA change is deliberately minimal (VD3) — one control swapped on one
   page, no new screen, no admin console. The substitute marker is **inferred**, not a field (VD5) —
   do not ask the backend for a new flag.
4. **Read first:** `agent_monitoring/frontend/src/pages/Dossier.tsx` (whole file, ~316 lines — small),
   `src/api.ts::claimDossierPersona` and the nearby `fetchDossier` / approvals calls, `src/types.ts`
   (`Me`, `OrgMember`, `Approval`, `Dossier`), `src/identity.tsx::useIdentity`.
5. **No backend changes.** If you find yourself wanting a new API field, stop — re-read VD5.

---

## Steps

### 1. `api.ts`

- Delete `claimDossierPersona`.
- Add `assignDossierPersona(dossierId: string, persona: string, userId: string)` → `POST
  /api/dossiers/{dossierId}/assignments` with `{ persona, user_id: userId }`, CSRF header like the
  other mutations.
- Add `fetchOrgMembers(orgId: string): Promise<OrgMember[]>` → `GET /api/orgs/{orgId}/members` if no
  such helper exists (check — `Settings.tsx` may already have one to reuse).

### 2. `Dossier.tsx` — remove the claim UI

- Delete the "Claim a persona slot" `settings-row` block (~L272–286), `handleClaim`, `claimBusy`,
  `unclaimedPersonas`, and the `claimDossierPersona` import.
- `myClaims` (a `Set<persona>`) → keep the shape but rename to `assignedToMe` for clarity: personas
  where `dossier.claims[persona] === identity.user_id`.

### 3. `Dossier.tsx` — the per-persona assignee control (in `SectionRow`)

Replace the persona line (~L144–148, currently `{claimedBy ? "claimed (...)" : "unclaimed"}`) with:

- **`identity.role === "admin"`** → a `<select>`:
  - options: one blank ("— unassigned —") plus every org member, labelled `display_name || email`,
    `value = user_id`
  - `value = dossier.claims[section.persona] ?? ""`
  - `onChange` → `assignDossierPersona(dossier.id, section.persona, e.target.value)` then `onAction()`
    (the page reload already wired). Ignore the blank option's change or guard it — there is no
    "unassign" route in S3, so simply don't fire on `""` (note this in the hand-off as a known
    limitation, acceptable per VD3's "minimal").
  - a small busy/error state like the existing gate actions
- **non-admin** → read-only text: `Assigned: {display_name || email}` or `Assigned: unassigned`.
  Fetch the member roster once at page level (`GET /api/orgs/{orgId}/members` is member-open,
  Review Note 9) and pass a `membersById` map into `SectionRow` so both branches can resolve a
  `user_id` to a name.

### 4. `Dossier.tsx` — who can act on a gate

- `SectionRow`: `const canAct = assignedToMe.has(section.persona) || identity.role === "admin";`
- Replace `iHaveClaimed` in `canActDirectly` / `canActOnGate` with `canAct`.
- Update the hint at ~L178 ("Claim the … slot above to act") → for a non-admin non-assignee:
  "Only the assigned {personaLabel} or an org admin can act on this section." Remove the
  claim-specific wording.

### 5. `Dossier.tsx` — the substitute marker

Wherever a resolved gate/section shows its resolver (add a line if none exists today — the
`Approval` type carries `resolved_by` and `assigned_to`):

```
function resolverLabel(a: Approval, membersById: Map<string, OrgMember>): string {
  if (!a.resolved_by) return "";
  const who = membersById.get(a.resolved_by);
  const name = who ? (who.display_name || who.email) : a.resolved_by;
  const isSubstitute = who?.role === "admin" && a.resolved_by !== a.assigned_to;
  return `Resolved by ${name}${isSubstitute ? " (substitute)" : ""}`;
}
```

- `a.resolved_by !== a.assigned_to` must treat `assigned_to == null` as "different" (it is — Review
  Note 2). `null !== "<id>"` is already true in JS, so no special-casing.
- Only an **admin** resolver gets the marker (Review Note 3 — an admin who *is* the assignee has
  `resolved_by === assigned_to`, so no marker; correct).
- Confirm `Approval` in `types.ts` has `resolved_by` and `assigned_to` — add them if the type is
  missing fields the API already returns.

### 6. Verify in the running app (S10)

`/run` the app (or the documented dev-server flow). With two accounts in one org — one admin, one
member:

- admin opens a dossier, assigns the member to `product_manager` via the `<select>` → the member,
  reloading, sees "Assigned: ‹their name›" and can approve the `feature_spec` gate
- admin approves the (unassigned) `feature_scope` gate → it shows "Resolved by ‹admin› (substitute)"
- member (non-assignee) sees the disabled controls and the "Only the assigned … or an org admin"
  hint

Screenshot the three states for the log if the harness supports it.

### 7. Docs + close-out

- `map/05-surface-map.md`: note the `Dossier.tsx` assignee control + substitute rendering (the route
  rows landed in task 01).
- `map/04-data-contracts.md`: `dossiers.claims_json` source note — "written by admin assignment
  (`POST .../assignments`), not self-claim" — no schema change.
- [approval-model.md](../../../../../product/approval-model.md): the `persona` / `assigned_to` rows and
  the "self-service" language — assignment is admin-set; an org admin may substitute (inferred from
  `resolved_by`). [personas.md](../../../../../product/personas.md): drop "persona↔human assignment is
  self-service (any org member claims an open slot)". [hitl-decision-model.md](../../../../../product/hitl-decision-model.md):
  check for and fix any "claim" language.
- `docs/status/phase-b-implementation-log.md`: dated entry (§ 2.3.1) — criteria met + signals, test
  count, frontend build result, files touched, the in-app verification result.
- `docs/status/stakeholder-sync.md`: dated entry.
- **Flip the spec Status line** to `built <date>` and update its § Start here table.
- `specs/README.md` row 15; `unit-catalog.md` S3 entry → Built; `runbook.md` §1/§2/§3;
  `CLAUDE.md` §8 state-of-the-world if the S3 line needs it.

---

## Evaluation Criteria

| # | Criterion | Signal |
|---|---|---|
| 1 | Baselines recorded | `uv run pytest` + frontend build output in the log before first edit |
| 2 | Claim UI gone | `grep -rn "claimDossierPersona\|handleClaim\|Claim a persona" agent_monitoring/frontend/src` → no hits |
| 3 | Admin sees a `<select>` per persona from the real roster; non-admin sees read-only text | in-app screenshots / description in the log (step 6) |
| 4 | Admin assignment round-trips | in-app: admin assigns → member (reload) sees the assignment and can act; described with the observed result |
| 5 | `canAct` = assignee OR admin | in-app: assignee acts `200`; admin non-assignee acts `200`; non-admin non-assignee controls disabled + hint shown |
| 6 | Substitute marker | in-app: a gate resolved by an admin non-assignee shows "(substitute)"; one resolved by its assignee does not |
| 7 | Build green | frontend typecheck/build passes; `uv run pytest` at or above baseline (no backend change, so unchanged) |
| 8 | Docs reconciled | `approval-model.md` / `personas.md` diffs show "self-service" removed; spec Status flipped; `specs/README.md`, `unit-catalog.md`, `runbook.md` updated; implementation-log entry present |
