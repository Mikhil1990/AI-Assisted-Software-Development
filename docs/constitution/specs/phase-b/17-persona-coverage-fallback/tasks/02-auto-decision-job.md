# Task 02 — The `auto-persona-decision` job and its enqueue triggers

**Spec:** [phase-b/17 — Persona Coverage Fallback](../spec-plan.md) · **Unit S6** · **Mode B** · **Stream:** `stakeholder-sync`
**Depends on:** task 01 (the `dossier_persona_delegations` store and the enable route). **Blocks:** task 03.

---

## ⚠️ Before you start

1. **Read** the spec plan's **§ Review Notes 1–4, 11, 12**, **§ Verified Decisions VD4, VD5**, and
   **§ Implementation Plan steps 8–13**. Read
   [ADR 0053](../../../../../decisions/0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md)
   §4, §5 and [ADR 0038](../../../../../decisions/0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md)
   §2. Read [ADR 0005](../../../../../decisions/0005-llmclient-protocol-as-model-agnostic-seam.md).
2. **Record the test baseline** (`uv run pytest`) and confirm task 01 landed clean at/above it.
3. **This is a closed-decision task.** The job resolves through `approve_approval` /
   `reject_approval` — **not** `db.resolve_approval` directly (VD4, Review Note 4). It is
   **fail-closed** — a model error leaves the gate `pending` (VD4, Review Note 3). The synthetic
   identity is the **enabling admin's** `user_id` + `org_id` (Review Note 11).
4. **Read these symbols first:**
   `agent_core/cli.py::cmd_write_session_digest` and its argparse block (the job-shape template),
   `::cmd_open_dossier`, `::_open_dossier_scope_and_spec_gates`, `::_dossier_claims`;
   `agent_core/cli_config.py::build_llm_client`, `::load_config`, `::config_has_credentials`;
   `agent_monitoring/api.py::approve_approval`, `::reject_approval`, `::_approve_dossier_gate`,
   `::_maybe_open_closing_gate`, `::Identity`;
   `agent_monitoring/db*.py::get_dossier`, `::list_approvals`, `::get_approval`,
   `::update_approval` (the `patch_data` writer — check its real name),
   `::list_persona_delegations` (task 01).
5. **K7:** the step-5 test needs your go-ahead. It is the one substantive new test in this spec
   (VD7) — a stubbed-`LLMClient` job run that resolves a real gate. Ask.
6. **Scope:** `agent_core/cli.py` (the new subcommand) + the enqueue calls in `api.py` and
   `agent_core/cli.py`'s gate-creation paths. No `Dossier.tsx`.

---

## Steps

### 1. `agent-cli auto-persona-decision` subcommand

Argparse block modelled on `write-session-digest`:

```
--dossier-id   required
--persona      required   (business_stakeholder | product_manager | qa_test_owner)
--org-id       required
--approval-id  required   (the pending approvals row to resolve)
--initiated-by            (set by the orchestrator; unused)
```

`set_defaults(func=cmd_auto_persona_decision)`.

### 2. `cmd_auto_persona_decision`

```
def cmd_auto_persona_decision(args) -> int:
    conn = monitoring_db.get_connection()
    try:
        dossier = monitoring_db.get_dossier(conn, args.org_id, args.dossier_id)
        approval = monitoring_db.get_approval(conn, args.org_id, args.approval_id)
        if not dossier or not approval or approval["status"] != "pending":
            print(json.dumps({"skipped": "gate not pending or dossier missing"}))
            return 0                      # not an error — the gate was already acted on

        delegations = {d["persona"]: d for d in
                       monitoring_db.list_persona_delegations(conn, args.dossier_id)}
        deleg = delegations.get(args.persona)
        if not deleg:
            print(json.dumps({"skipped": "auto delegation no longer set"}))
            return 0                      # admin turned auto off before the job ran

        # --- the recommendation (fail-closed) ---
        try:
            verdict, rationale, model_id = _auto_persona_recommendation(
                dossier, approval, args.persona, deleg.get("model_ref"))
        except Exception as exc:          # noqa: BLE001 — a decision that cannot be produced stays pending
            logger.error("auto-persona-decision model call failed: %s", exc)
            print(json.dumps({"failed": str(exc)}))
            return 1                      # job row → failed; approval stays pending

        payload = {
            "auto": True,
            "enabled_by": deleg["enabled_by"],
            "model": model_id,
            "verdict": verdict,
            "rationale": rationale,
            "recommended_at": _now_iso(),
        }
        monitoring_db.update_approval_patch_data(conn, args.approval_id, json.dumps(payload))

        identity = Identity(user_id=deleg["enabled_by"], org_id=args.org_id, email=None, ...)
        from agent_monitoring.api import approve_approval, reject_approval
        if verdict == "approve":
            approve_approval(conn, args.org_id, args.approval_id,
                             resolved_by=deleg["enabled_by"], identity=identity)
        else:
            reject_approval(conn, args.org_id, args.approval_id,
                            reason=f"Auto (delegated by {deleg['enabled_by']}): {rationale}",
                            resolved_by=deleg["enabled_by"], identity=identity)
        print(json.dumps({"resolved": verdict, "approval_id": args.approval_id}))
        return 0
    finally:
        conn.close()
```

- **`Identity(...)`** — construct it however `api.py` constructs it for a cookie session (trace the
  two `Identity(` call sites at ~L792 / ~L811). It needs at least `user_id` and `org_id` so
  `_require_assigned_or_substitute`'s admin branch passes. If `Identity` is not importable / not
  constructible outside a request, add a thin `api.resolve_dossier_gate_as(conn, org_id, approval_id,
  admin_user_id, verdict, reason)` helper in `api.py` that builds the synthetic identity there and
  calls `approve_approval` / `reject_approval` — one seam, not a fork.
- **`update_approval_patch_data`** — if `db` has no single-column `patch_data` updater, add one
  (paired both backends, re-exported). Do **not** write `patch_data` via `resolve_approval` — the
  payload must land *before* the resolve so the render has it even if the resolve path errors.
- Writing `patch_data` then resolving is two writes on one `conn`; keep them in one transaction /
  commit so a crash between them cannot leave a resolved approval with no payload.

### 3. `_auto_persona_recommendation` — the model call

```
def _auto_persona_recommendation(dossier, approval, persona, model_ref):
    repo_root = ...                       # the API host's checkout, or a scratch dir — mirror cmd_write_session_digest
    config = load_config(repo_root, agent="auto_persona_decision")
    if not config_has_credentials(config):
        raise RuntimeError("no LLM credentials for auto-persona-decision (ADR 0053 §4 — fail-closed)")
    client = build_llm_client(config)
    context = _gate_context(dossier, approval, persona)   # section text for this gate + the persona's mandate
    prompt = _AUTO_PERSONA_PROMPT.format(persona=persona, gate=approval["type"], context=context)
    resp = client.complete(...)           # match the LLMClient protocol's real method
    verdict, rationale = _parse_verdict(resp)   # "approve" | "reject" + prose; raise on an unparseable response
    return verdict, rationale, config.model  # the actual model id used
```

- `_gate_context`: for `feature_scope` → section 01; `feature_spec` → sections 01 + 03;
  `test_coverage` → section 10. Pull the text from the dossier's baseline / `sections_json` the same
  way the SPA renders it. Keep it bounded (`truncate_diff` is the existing clamp helper).
- The prompt states the persona's remit (from [personas.md](../../../../../product/personas.md)) and asks
  for a clear `APPROVE` / `REJECT` plus a short rationale. An unparseable or hedged response **raises**
  — fail-closed, not "default to approve".
- Register `auto_persona_decision` as an agent key in `cli_config.py` if per-agent model overrides
  are keyed there (check how `baseline_deriver` / `change_impact` are registered).

### 4. Enqueue triggers

**Trigger 1 — on enable.** In `api_enable_auto_delegation` (task 01), after `set_persona_delegation`:

```
if dossier["primary_run_id"]:
    for a in db.list_approvals(conn, identity.org_id):
        if (a["run_id"] == dossier["primary_run_id"] and a["type"] in DOSSIER_GATE_TYPES
                and a["persona"] == body.persona and a["status"] == "pending"):
            db.create_job(conn, identity.org_id, action="auto-persona-decision",
                          args_json=json.dumps({"argv": [
                              "--dossier-id", dossier_id, "--persona", body.persona,
                              "--org-id", identity.org_id, "--approval-id", a["id"]]}),
                          initiated_by=identity.email or "auto-delegation")
```

**Trigger 2 — on gate creation.** After every `create_approval` for a dossier gate type, if a
delegation exists for that persona, enqueue the job. The `create_approval` call sites:

| Site | File | Persona |
|---|---|---|
| `_open_dossier_scope_and_spec_gates` | `agent_core/cli.py` | `business_stakeholder`, `product_manager` |
| `test_coverage` gate in the feature-build path | `agent_core/cli.py` ~L490 | `qa_test_owner` |
| `_maybe_open_closing_gate` (closing go/no-go) | `agent_monitoring/api.py` | `business_stakeholder` (Review Note 12) |

Factor a single helper — `_enqueue_auto_decision_if_delegated(conn, org_id, dossier, persona, approval_id)`
— and call it from all three sites. `agent_core/cli.py` already talks to `monitoring_db`; use
`monitoring_db.create_job` there.

### 5. Test (K7 — get the user's go-ahead first; VD7)

One substantive test, in the dossier test module, with a stub `LLMClient`:

- open a dossier, set `product_manager` to auto (via the route or `db.set_persona_delegation`),
  ensure a pending `feature_spec` gate exists
- run `cmd_auto_persona_decision` with a stub client returning `APPROVE / "scope is coherent"`
- assert: the approval is `approved`; `resolved_by` == the enabling admin's `user_id`;
  `json.loads(approval["patch_data"])` has `auto is True`, `enabled_by` == the admin,
  `rationale == "scope is coherent"`; `sections_json["03"] == "ratified"`
- run again with the stub raising → the approval stays `pending`, `cmd_auto_persona_decision` returns
  `1`

### 6. Map + hand-off

- `map/03-runtime-flows.md`: add the auto-resolution flow (enable → enqueue → job → recommendation →
  resolve-as-admin).
- `map/02-module-graph.md` if a new `agent_core` ↔ `agent_monitoring.api` import edge is added.
- `docs/architecture/blocks/` — a short block for the auto-decision job if the block index lists the
  other jobs.
- `docs/status/phase-b-implementation-log.md`: dated entry; note whether the model call was exercised
  against a real provider or only a stub.
- Do **not** flip the spec Status line (task 03 does).

---

## Evaluation Criteria

| # | Criterion | Signal |
|---|---|---|
| 1 | Subcommand exists | `agent-cli auto-persona-decision --help` prints the four args; `grep -n "auto-persona-decision" agent_core/cli.py` |
| 2 | Resolves through the human path | `grep -n "approve_approval\|reject_approval" agent_core/cli.py` shows the job calls them (or the `api.resolve_dossier_gate_as` seam); **no** `db.resolve_approval` call added to `cli.py` |
| 3 | Payload before resolve | test: with the stub, `patch_data.auto is True` **and** `patch_data.enabled_by` == admin **and** `resolved_by` == admin **and** section flipped |
| 4 | Fail-closed | test: stub raises → approval `status == "pending"`, job returns `1`; `grep` shows no `except:` branch that falls through to approve/reject |
| 5 | Triggers wired | test: enabling auto with a pending covered gate creates exactly one `auto-persona-decision` job (`db.list_jobs` filtered by action); a covered gate opening under an active delegation creates one |
| 6 | Model seam respected | `grep -n "anthropic\|claude\|openai" agent_core/cli.py` in the new code → no hard-coded vendor; the call goes through `build_llm_client(load_config(...))` |
| 7 | Suite green | `uv run pytest` at or above baseline |
| 8 | Maps updated | `map/03-runtime-flows.md` diff; implementation-log entry with real output |
