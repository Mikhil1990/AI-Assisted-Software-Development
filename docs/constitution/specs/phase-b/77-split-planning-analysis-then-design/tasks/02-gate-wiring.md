# Task 02 — §12 ratify signs-and-enqueues Design, and the Analysis readiness check reads real content

**Spec:** [../spec-plan.md](../spec-plan.md) — VD5, VD6.
**Depends on:** `tasks/01` (the `--phase design` invocation this enqueues must already exist and
work end-to-end before this task wires an automatic caller of it).

## ⚠️ Before you start

- Read `api_ratify_dossier_section` (`agent_monitoring/api/_app.py:5459-5520`) in full — this task
  adds to the end of that function, after the existing `sections[section] = "ratified"` /
  `db.update_dossier_sections` / signature-recording block, not a new route.
- Read `_approve_level_1_decision`'s `repo_handoff` cut-and-sign block and `api_sign_packet`
  (`_app.py:5126-5163`) for the precedent this task follows for signing a packet from server code.
- Read `_enqueue_auto_persona_decision` for the `db.create_job` in-process call shape this task
  reuses.
- Confirm the pytest baseline again if this session runs as a second sitting after `tasks/01`.

## Steps

1. **`agent_monitoring/api/_helpers.py`**: correct `section_artifact_ready`'s `"analysis"` branch
   (currently `return _dossier_feature_spec_packet(conn, org_id, dossier) is not None`) to also
   check the packet's own `acceptance_criteria` payload key is non-empty (VD6). Keep the existing
   comment's shape but update it to say what changed and why (the field is now genuinely required,
   not assumed populated).
2. **`agent_monitoring/api/_app.py`**, inside `api_ratify_dossier_section`, only on the `section ==
   "12"` branch, after the existing ratify/signature block succeeds:
   - Resolve the dossier's current `feature_spec` packet via `_helpers._dossier_feature_spec_packet`.
   - If found and not already `status == "signed"`, call `db.sign_packet(conn, identity.org_id,
     packet["id"], signed_by=identity.email or identity.user_id, signed_against=None)`.
   - Then `db.create_job(conn, identity.org_id, action="plan", argv=["--phase", "design",
     "--analysis-packet-id", packet["id"], "--dossier-id", dossier_id], priority=0,
     timeout_seconds=1800)` (match `_enqueue_auto_persona_decision`'s existing `create_job` call
     shape for the remaining keyword arguments).
   - Wrap both calls in the same best-effort `try/except: logger.exception(...)` shape
     `api_sign_packet` already uses around its QA-check enqueue (VD5) — a failure here must not turn
     the ratify response into an error; the signer's 200 stands regardless.
3. Confirm `"plan"` is already in `ALLOWED_HTTP_JOB_ACTIONS` (it is — no change needed there) and
   that the job queue's own worker dispatch resolves `agent-cli plan --phase design ...` the same
   way it resolves any other queued `plan` action (no new dispatch code expected; this step is a
   read-and-confirm, not an edit, per the spec's "no migration" scope).
4. **Docs**: update `docs/constitution/product/map/01-feature-map.md` and `map/05-surface-map.md`
   for the new `--phase`/`--analysis-packet-id` CLI surface and the §12-ratify side effect, per the
   `docs_sync` hook's named reconcile set.

## Evaluation Criteria

- On a dossier whose Analysis-phase `feature_spec` packet has a non-empty `acceptance_criteria`,
  ratifying §12 (as Domain Expert) returns 200, the packet's `status` is now `"signed"`, and a new
  job row exists with `action="plan"` and `argv` containing `--phase design` and the packet's id.
- On a dossier whose Analysis-phase packet has an empty or missing `acceptance_criteria`, ratifying
  §12 is refused 409 with `SECTION_ARTIFACT_MISSING_REASON["12"]` — unchanged from `tasks/01`'s
  packet-writing behaviour, this is `section_artifact_ready`'s corrected read taking effect.
- Ratifying §12 twice (idempotency: a repeat call after the section is already `"ratified"`) does not
  create a second job — confirm the existing `current_status != "pending_review"` 409 guard earlier
  in the route already prevents a second flip from reaching this new code.
- `uv run pytest` — record before/after counts; no new tests added (K7).
- The contract's own proof for S4 — "Job log order on a new request" — is demoed locally: open a new
  request, run Analysis, ratify §12, and show the `plan --phase design` job's `created_at` is after
  §12's ratify timestamp and after the Analysis run's own completion, never before.
