# Task 01 — Delegation table, migration, enable/disable routes

**Spec:** [phase-b/17 — Persona Coverage Fallback](../spec-plan.md) · **Unit S6** · **Mode B** · **Stream:** `stakeholder-sync`
**Depends on:** nothing new (S1 / phase-b/10 and S3 / phase-b/15 are shipped). **Blocks:** task 02, task 03.

---

## ⚠️ Before you start

1. **Read** the spec plan's **§ Start here**, **§ Review Notes** (all 12), **§ Verified Decisions
   VD2, VD3, VD6, VD7**, and **§ API Contract / § Data Changes**. Read
   [ADR 0053](../../../../../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md)
   §2, §3, §6 and [ADR 0038](../../../../../decisions/0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md)
   §2 (the two binding consequences). Read the last two entries of
   [direction-wedge.md](../../../../../status/direction-wedge.md) and of
   [stakeholder-sync.md](../../../../../status/stakeholder-sync.md).
2. **Record the test baseline:** `uv sync --extra dev --extra monitoring && uv run pytest`. The
   the baseline is **147 passed** (2026-08-30, after S3). If yours differs, say so before editing —
   P5 `phase-d/09` `tasks/03` may be in flight in a parallel session, and it owns migration `0019`.
3. **This is a closed-decision task.** The delegation lives in a **new table**, not a `claims_json`
   sentinel (VD2). Auto covers **three personas only** — `business_stakeholder`, `product_manager`,
   `qa_test_owner`; `tech_lead` / `domain_expert` return `422` (VD3, Review Note 9). **No precondition**
   on enable (VD6). **No model call in this task** — that is task 02.
4. **Confirm the migration head first:** `uv run alembic -c agent_monitoring/alembic.ini heads`. It
   must be `0019_session_dossier_binding`. If P5's `tasks/03` has not landed and head is still
   `0018`, stop and coordinate — do not renumber around it.
5. **Read these symbols first** (graph → snippet; do not whole-file `api.py`):
   `agent_monitoring/api.py::_require_org_admin`, `::_require_org_membership`,
   `::api_get_dossier`, `::api_assign_dossier_persona` (the S3 route — mirror its shape),
   `::DOSSIER_PERSONAS`, `::AssignPersonaRequest`;
   `agent_monitoring/db_sqlite.py::update_dossier_claims`, `::get_org_role`;
   `agent_monitoring/db.py` re-export block; the newest Alembic revision under
   `agent_monitoring/migrations/versions/`.
6. **K7:** the step-6 tests need your go-ahead before they are written (VD7 — core case only). Ask.
7. **Scope:** backend + migration only. No `agent_core/cli.py`, no `Dossier.tsx`, no `api.ts`.

---

## Steps

### 1. Migration `0020_dossier_persona_delegations`

New Alembic revision, `down_revision = "0019_session_dossier_binding"`. Create:

```
dossier_persona_delegations
  dossier_id  TEXT NOT NULL
  persona     TEXT NOT NULL
  enabled_by  TEXT NOT NULL
  enabled_at  TEXT NOT NULL
  model_ref   TEXT
  PRIMARY KEY (dossier_id, persona)
```

`upgrade()` creates the table; `downgrade()` drops it. Mirror the column types the codebase already
uses for ISO timestamps and ids (TEXT — see `0017_baseline_sections`). Add the equivalent
`CREATE TABLE` to the SQLite schema bootstrap in `db_sqlite.py` (wherever `baseline_sections` /
`sessions` are created for a fresh DB) so a no-migration test DB has it too.

### 2. Store helpers — both backends, re-exported from `db.py`

Add to `db_sqlite.py` **and** `db_postgres.py`, paired and identical in signature:

```
def set_persona_delegation(conn, dossier_id, persona, enabled_by, enabled_at, model_ref=None):
    """Upsert the (dossier_id, persona) auto delegation. Re-enabling overwrites
    enabled_by / enabled_at / model_ref."""

def delete_persona_delegation(conn, dossier_id, persona) -> bool:
    """Delete the row. Returns True if a row was removed, False if none existed."""

def list_persona_delegations(conn, dossier_id) -> list[dict]:
    """All auto delegations for a dossier: [{persona, enabled_by, enabled_at, model_ref}, ...]."""
```

Use each backend's existing upsert idiom (SQLite `INSERT ... ON CONFLICT(dossier_id, persona) DO
UPDATE`, Postgres the same). Re-export all three names from `agent_monitoring/db.py` in the same
block that re-exports `update_dossier_claims` / `get_org_role`.

### 3. `POST /api/dossiers/{dossier_id}/auto-delegations`

```
COVERED_AUTO_PERSONAS = ("business_stakeholder", "product_manager", "qa_test_owner")

class AutoDelegationRequest(BaseModel):
    persona: str
    model_ref: str | None = None

@app.post("/api/dossiers/{dossier_id}/auto-delegations")
def api_enable_auto_delegation(
    dossier_id: str, body: AutoDelegationRequest,
    identity: Identity = Depends(require_csrf_header),
):
    """ADR 0038 tier 3 / ADR 0053 §2: an org admin turns a persona slot to auto for this
    feature. A standing delegation — recorded, revocable, attributed to the admin. No
    precondition (ADR 0053 §6). Covers the three approvals-backed gates only; tech_lead /
    domain_expert are 422 (ADR 0053 §3)."""
    conn = db.get_connection(app.state.db_path)
    try:
        _require_org_admin(conn, identity, identity.org_id)
        if body.persona not in COVERED_AUTO_PERSONAS:
            raise HTTPException(status_code=422,
                detail=f"Auto is not available for persona '{body.persona}' in this unit")
        dossier = db.get_dossier(conn, identity.org_id, dossier_id)
        if not dossier:
            raise HTTPException(status_code=404, detail="Dossier not found")
        now = _now_iso()
        db.set_persona_delegation(conn, dossier_id, body.persona,
                                  enabled_by=identity.user_id, enabled_at=now,
                                  model_ref=body.model_ref)
        # task 02 adds: enqueue an auto-persona-decision job for each pending covered gate
        return {"dossier_id": dossier_id, "persona": body.persona,
                "enabled_by": identity.user_id, "enabled_at": now,
                "model_ref": body.model_ref}
    finally:
        conn.close()
```

Match `_require_org_admin`'s real arg order (phase-b/10: `(conn, identity, org_id)`). Use whatever
"now ISO" helper `api.py` already has (`_now_iso` in `api_open_dossier`).

Leave a `# task 02:` comment where the enqueue-for-pending-gates trigger goes — do **not** implement
it here (no job exists yet).

### 4. `DELETE /api/dossiers/{dossier_id}/auto-delegations/{persona}`

```
@app.delete("/api/dossiers/{dossier_id}/auto-delegations/{persona}")
def api_disable_auto_delegation(
    dossier_id: str, persona: str, identity: Identity = Depends(require_csrf_header),
):
    conn = db.get_connection(app.state.db_path)
    try:
        _require_org_admin(conn, identity, identity.org_id)
        dossier = db.get_dossier(conn, identity.org_id, dossier_id)
        if not dossier:
            raise HTTPException(status_code=404, detail="Dossier not found")
        if not db.delete_persona_delegation(conn, dossier_id, persona):
            raise HTTPException(status_code=404, detail="No auto delegation for that persona")
        return {"dossier_id": dossier_id, "persona": persona, "disabled": True}
    finally:
        conn.close()
```

It removes the standing delegation only. It must **not** touch any resolved approval (Review Note 7)
— there is nothing to do there; just do not add anything.

### 5. `api_get_dossier` — return `auto_delegations`

In the existing `api_get_dossier` return dict, add:

```
"auto_delegations": {
    d["persona"]: {"enabled_by": d["enabled_by"], "enabled_at": d["enabled_at"],
                   "model_ref": d["model_ref"]}
    for d in db.list_persona_delegations(conn, dossier_id)
},
```

Member-open, same as `claims` (Review Note 10). No new auth.

### 6. Tests (K7 — get the user's go-ahead first; VD7 core case only)

Extend the existing dossier/admin-enforcement test module (`tests/agent_monitoring/test_org_admin_enforcement.py`
or the phase-d/06 dossier module — do not create a new file):

- admin `POST .../auto-delegations {persona: "product_manager"}` → `200`, `enabled_by` == caller,
  `enabled_at` set; `list_persona_delegations` shows the row
- non-admin member → `403`; caller not in the org → `404`; `persona: "tech_lead"` → `422`;
  unknown persona → `422`
- `GET /api/dossiers/{id}` → `auto_delegations` contains `product_manager`
- `DELETE .../auto-delegations/product_manager` → `200`; a second `DELETE` → `404`; `GET` no longer
  lists it
- a pre-resolved approval for that persona is untouched by the `DELETE` (assert its row is identical
  before/after)

### 7. Map + hand-off

- `map/05-surface-map.md`: add both routes (admin-only); note `GET /api/dossiers/{id}` gains
  `auto_delegations`.
- `map/04-data-contracts.md`: add `dossier_persona_delegations`; add the `auto_delegations` response
  field.
- `docs/status/phase-b-implementation-log.md`: dated entry per § 2.3.1 — steps by number, the command
  output proving each criterion, test count before/after, files touched, exactly where task 02 starts.
- Do **not** flip the spec Status line (task 03 does).

---

## Evaluation Criteria

| # | Criterion | Signal |
|---|---|---|
| 1 | Baseline recorded | `uv run pytest` output pasted in the log, before first edit |
| 2 | Migration round-trips both backends | `alembic upgrade head` then `alembic downgrade -1` clean on SQLite and Postgres; head was `0019` before |
| 3 | Store helpers paired | `grep -n "set_persona_delegation\|delete_persona_delegation\|list_persona_delegations" agent_monitoring/db_sqlite.py agent_monitoring/db_postgres.py agent_monitoring/db.py` → def in both backends + re-export in `db.py` |
| 4 | Enable route: happy path + matrix | tests: admin `200` with `enabled_by`; non-admin `403`; `tech_lead` `422`; unknown persona `422`; cross-org `404` — all green |
| 5 | `GET` returns `auto_delegations` | test asserts the persona appears with `enabled_by` / `enabled_at` |
| 6 | Disable route | tests: `DELETE` `200`, second `DELETE` `404`, resolved approval byte-identical before/after |
| 7 | No `claims_json` sentinel written | `grep -n "auto:" agent_monitoring/api.py` → no hit; the delegation is only in `dossier_persona_delegations` |
| 8 | Suite green | `uv run pytest` at or above the recorded baseline |
| 9 | Map + log updated | `map/05-surface-map.md` + `map/04-data-contracts.md` diffs; implementation-log entry with real output |
