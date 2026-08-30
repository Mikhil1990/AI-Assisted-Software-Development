# Task 01 — Admin-assignment route, substitute auth, delete the claim path

**Spec:** [phase-b/15 — Persona Slot Assignment](../spec-plan.md) · **Unit S3** · **Mode B** · **Stream:** `stakeholder-sync`
**Depends on:** nothing (S1 / phase-b/10 and S2 / phase-b/14 are shipped). **Blocks:** task 02.

---

## ⚠️ Before you start

1. **Read** the spec plan's **§ Start here**, **§ Review Notes** (all 10 — several defeat a naive
   reading), and **§ Verified Decisions VD1–VD5**. Read
   [ADR 0050](../../../../../decisions/0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md)
   §1–2 and [ADR 0045](../../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
   §5. Read the last two entries of [direction-wedge.md](../../../../../status/direction-wedge.md).
2. **Record the test baseline:** `uv sync --extra dev --extra monitoring && uv run pytest`. The
   runbook says **144 passed** (2026-08-29). If yours differs, say so before editing — phase-d/09
   `tasks/03` is in flight in a parallel session.
3. **This is a closed-decision task.** Storage stays `claims_json` (VD1) — do **not** add a table or
   a migration. The claim route is **deleted**, not deprecated (VD2). The substitute check is
   **unenforced** (VD4) — no staleness or "slot unassigned" precondition.
4. **Read these symbols first** (graph, then snippet — do not whole-file `api.py`, it is ~7.5k
   tokens): `agent_monitoring/api.py::_require_persona_claim`, `::_approve_dossier_gate`,
   `::_reject_dossier_gate`, `::reject_approval` (the `DOSSIER_GATE_TYPES` branch),
   `::api_ratify_dossier_section`, `::api_claim_dossier_persona`, `::_require_org_admin`,
   `::_require_org_membership`, `::_maybe_open_closing_gate`, `::DossierClaimRequest`;
   `agent_monitoring/db_sqlite.py::set_pending_approvals_assignee`, `::get_org_role`,
   `::list_org_members`, `::update_dossier_claims`.
5. **K7:** the step-6 tests need your go-ahead before they are written. Ask.
6. **Scope of this task:** backend only. No `Dossier.tsx`, no `api.ts` — task 02. (Exception: you
   *must* delete `claimDossierPersona` from `api.ts` and its import in `Dossier.tsx` if leaving them
   breaks the backend test run — it does not, so leave them for task 02, but note it.)

---

## Steps

### 1. `_require_assigned_or_substitute`

Replace `_require_persona_claim(dossier, persona, actor_user_id)` with:

```
def _require_assigned_or_substitute(conn, dossier: dict, persona: str, identity: Identity) -> None:
    """S3 / ADR 0050 §2: a dossier gate may be resolved by the person assigned to its
    persona slot (dossiers.claims_json), OR by any org admin acting as substitute
    decider (ADR 0045 §5, tier 1b) — unenforced, the admin self-certifies. Confined to
    the dossier flow's gate types; no other route checks persona."""
    claims = json.loads(dossier["claims_json"] or "{}")
    if identity.user_id and claims.get(persona) == identity.user_id:
        return
    if identity.user_id and db.get_org_role(conn, identity.org_id, identity.user_id) == "admin":
        return
    raise DossierGateForbidden(
        f"Persona '{persona}' on dossier {dossier['id']} is not assigned to you, "
        f"and you are not an org admin"
    )
```

The signature changes from `(dossier, persona, actor_user_id)` to `(conn, dossier, persona,
identity)` — it now needs `conn` for the role lookup and `identity` for both `user_id` and `org_id`.

### 2. Swap the three call sites; delete `_require_persona_claim`

| Call site | Today | Change |
|---|---|---|
| `_approve_dossier_gate` (~L579) | `_require_persona_claim(dossier, approval["persona"], actor_user_id)` | `_require_assigned_or_substitute(conn, dossier, approval["persona"], identity)` — thread `conn` and `identity` in (the function already has `conn`; check whether it has `identity` or only `actor_user_id` — pass `identity` down from `approve_approval`) |
| `reject_approval` dossier branch (~L655) | same | same |
| `api_ratify_dossier_section` (~L2242) | `_require_persona_claim(dossier, DOSSIER_SECTION_PERSONA[section], identity.user_id)` | `_require_assigned_or_substitute(conn, dossier, DOSSIER_SECTION_PERSONA[section], identity)` |

`approve_approval` / `reject_approval` currently take `actor_user_id: Optional[str]`. Widen the
plumbing to pass the full `Identity` (or pass `actor_user_id` **and** the org role — but passing
`Identity` is cleaner and matches the ratify site). Trace every caller of `approve_approval` /
`reject_approval` (`search_graph` / `trace_path`) and update them — the API route handlers
(`api_approve_approval` / `api_reject_approval`) already have `identity`.

`api_ratify_dossier_section` already wraps the call in `try/except DossierGateForbidden → 403`. Make
sure the approve/reject API handlers map `DossierGateForbidden` to `403` too (check whether they
already do via a shared handler; if not, add it).

Delete `_require_persona_claim` once no caller remains.

### 3. `POST /api/dossiers/{dossier_id}/assignments`

Add next to the (soon-deleted) claim route:

```
class AssignPersonaRequest(BaseModel):
    persona: str
    user_id: str

DOSSIER_PERSONAS = ("business_stakeholder", "product_manager", "domain_expert",
                    "tech_lead", "qa_test_owner")

@app.post("/api/dossiers/{dossier_id}/assignments")
def api_assign_dossier_persona(
    dossier_id: str, body: AssignPersonaRequest,
    identity: Identity = Depends(require_csrf_header),
):
    """ADR 0037 / ADR 0050 §1: an admin assigns a person to a persona slot on a dossier
    from the org's members — per feature, not a standing role. Overwrites an existing
    assignment (reassignment is an admin act, not a conflict). Writes claims_json and
    backfills approvals.assigned_to via phase-b/14's helper."""
    conn = db.get_connection(app.state.db_path)
    try:
        _require_org_admin(conn, identity, identity.org_id)
        if body.persona not in DOSSIER_PERSONAS:
            raise HTTPException(status_code=422, detail=f"Unknown persona '{body.persona}'")
        dossier = db.get_dossier(conn, identity.org_id, dossier_id)
        if not dossier:
            raise HTTPException(status_code=404, detail="Dossier not found")
        members = {m["user_id"] for m in db.list_org_members(conn, identity.org_id)}
        if body.user_id not in members:
            raise HTTPException(status_code=422, detail="user_id is not a member of this org")
        claims = json.loads(dossier["claims_json"] or "{}")
        claims[body.persona] = body.user_id
        db.update_dossier_claims(conn, identity.org_id, dossier_id, claims)
        if dossier["primary_run_id"]:
            db.set_pending_approvals_assignee(
                conn, identity.org_id, dossier["primary_run_id"], body.persona, body.user_id
            )
        return {"dossier_id": dossier_id, "persona": body.persona, "assigned_to": body.user_id}
    finally:
        conn.close()
```

Note `_require_org_admin`'s arg order — match the existing helper (`(conn, identity, org_id)` per
phase-b/10). Use `identity.org_id` for the org (the dossier is always in the caller's effective org;
`get_dossier(conn, identity.org_id, ...)` returning `None` covers the cross-org case as `404`).

### 4. Delete the claim path (backend)

Remove `api_claim_dossier_persona`, the `@app.post("/api/dossiers/{dossier_id}/claim")` decorator,
and `DossierClaimRequest`. Leave `claimDossierPersona` in `api.ts` and its `Dossier.tsx` import for
task 02 (they don't affect `pytest`); note it in the hand-off.

Grep the test suite for `/claim` and `claim_dossier` — existing tests that exercise the claim route
must be **migrated** to the assignment route (they set up persona↔user state that other assertions
depend on), not deleted. This is expected churn, not new coverage.

### 5. Tests (K7 — get the user's go-ahead first)

Extend the phase-d/06 / phase-b/14 dossier test module (do not create a new file):

- admin `POST .../assignments` → `200`; `claims_json[persona]` set; a pre-existing pending approval
  for that persona now has `assigned_to == user_id`
- non-admin member → `403`; caller not in the org → `404`; `user_id` not an org member → `422`;
  bad `persona` → `422`
- reassignment: second `POST` with a different `user_id` → `200`, pending approval follows, a
  **resolved** approval's `assigned_to` is unchanged
- substitute: an admin who does not hold `business_stakeholder` calls approve on the (unassigned)
  `feature_scope` gate → `200` and the dossier section flips to `ratified`
- non-admin non-assignee approve → `403`; the assigned non-admin approve → `200`
- `POST /api/dossiers/{id}/claim` → `404` (route gone)

### 6. Map + hand-off

- `map/05-surface-map.md`: add `POST /api/dossiers/{id}/assignments` (admin-only); remove
  `POST /api/dossiers/{id}/claim`; note that approve/reject/ratify-section now also admit an org
  admin as substitute.
- `docs/status/phase-b-implementation-log.md`: dated entry per § 2.3.1 — steps done by number,
  criteria met and the command output that proves each, test count before/after, files touched,
  exactly where task 02 starts.
- Do **not** flip the spec Status line (task 02 does that).

---

## Evaluation Criteria

| # | Criterion | Signal |
|---|---|---|
| 1 | Baseline recorded | `uv run pytest` output pasted in the log, before first edit |
| 2 | `_require_assigned_or_substitute` exists; `_require_persona_claim` is gone | `grep -n "_require_persona_claim" agent_monitoring/` → no hits; `grep -n "_require_assigned_or_substitute"` → the def + 3 call sites |
| 3 | Admin assignment writes both stores | new test: after `POST .../assignments`, `get_dossier(...)["claims_json"]` has the pair **and** `list_approvals` shows the persona's pending row with `assigned_to == user_id` |
| 4 | Authorization matrix | tests: non-admin `403`, non-member `user_id` `422`, bad persona `422`, cross-org `404` — all green |
| 5 | Reassignment overwrites + re-backfills, spares resolved rows | test green |
| 6 | Admin substitute works, non-admin non-assignee still blocked | tests: admin-not-assignee approve `200`; non-admin-not-assignee `403`; assigned non-admin `200` |
| 7 | Claim route deleted | `POST /api/dossiers/{id}/claim` → `404` in a test; `grep -n "api_claim_dossier_persona\|DossierClaimRequest" agent_monitoring/api.py` → no hits |
| 8 | Suite green | `uv run pytest` at or above the recorded baseline; migrated claim-route tests pass against the assignment route |
| 9 | Map + log updated | `map/05-surface-map.md` diff shows the route swap; implementation-log entry present with real command output |
