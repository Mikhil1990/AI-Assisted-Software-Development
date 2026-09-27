# Task 01 — the open-dossier pass suggests a stage path and, independently, a kind

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** U33 · **Request:** 04, step S3

## ⚠️ Before you start

- Read the spec plan's **Start here**, **Verified Decisions VD1–VD4**, and **Review Notes** in full,
  and ADR 0217's Review section (§1/§2/§4 closed for this spec).
- Read `ProductUnderstandingAgent.compute_required_personas` end to end
  (`agent_core/agents/product_understanding.py:481-725`) — especially the `terms`/`constraints`/
  `ux_intent` blocks (each: read a JSON key, validate its shape, drop to an empty/`None` value with
  a named `*_error` on any failure, never raise). This task adds two more blocks of the exact same
  shape; it does not restructure the method.
- Read `_compute_and_store_required_personas` end to end (`agent_core/cli/dossier.py:288-481`) —
  the storage layer that calls the method above and merges each field independently via
  `merge_dossier_meta`. This is where VD2's "fail open to the full path, not an empty one" is
  enforced — at storage, not inside the agent method.
- Read `REQUEST_STAGES` (`agent_monitoring/api/_helpers.py:1437-1488`) for the closed seven-key
  vocabulary, and `DossierOpenRequest`/`WORK_KINDS` (`_helpers.py:234-251` and the route's validation
  in `_app.py::api_open_dossier`) for the kind vocabulary `suggested_kind` reuses.
- Confirm the test baseline: `uv sync --extra dev --extra monitoring && uv run pytest`, record the
  count.

## Steps

1. In `agent_core/agents/product_understanding.py`, extend `_REQUIRED_PERSONAS_SYSTEM_PROMPT` (or
   the user template, whichever the existing five fields' instructions already live in) to also ask
   for `stage_path` (an ordered list drawn only from `REQUEST_STAGES`'s seven keys — name them in the
   prompt) and, only when it disagrees with the given `work_kind`, `suggested_kind` +
   `suggested_kind_reason` (drawn only from `WORK_KINDS`).
2. Extend `compute_required_personas`'s return dict and `empty_result` with `stage_path: List[str]`,
   `stage_path_error: Optional[str]`, `suggested_kind: Optional[str]`,
   `suggested_kind_reason: Optional[str]`, `kind_suggestion_error: Optional[str]`. Parse each the
   same way `terms`/`constraints` already are: a missing/non-list `stage_path` sets
   `stage_path_error` and leaves the list empty at this method's level (VD2's full-path default is
   enforced one layer up, in storage — not here); each entry checked against `REQUEST_STAGES` and
   dropped (logged) if outside it. `suggested_kind` is validated against `WORK_KINDS` and set to
   `None` (no error) if it equals the seed `work_kind` — VD3's dedup, never surfaced as a
   "suggestion" when it agrees.
3. In `agent_core/cli/dossier.py::_compute_and_store_required_personas`, add local variables for the
   four new return values (mirroring `terms`/`terms_error`'s existing pattern) and populate them from
   `result` inside the existing `try`; on the outer `except Exception` (the whole call failed), set
   `stage_path_error`/`kind_suggestion_error` to the same caught error, exactly as `terms_error` etc.
   already are.
4. After the existing `store_dossier_proposed_personas`/`merge_dossier_meta` calls, add:
   - `stage_path.proposed` = `stage_path` from the result **if it is non-empty and passed the
     vocabulary check**, else `list(REQUEST_STAGES)` (VD2 — import `REQUEST_STAGES` from
     `agent_monitoring.api._helpers`, the same module `_compute_and_store_signoff_order` already
     imports from). Store via `merge_dossier_meta(conn, org_id, dossier_id, {"stage_path": {
     "proposed": ..., "suggestion_error": stage_path_error}})`.
   - `kind_suggestion` = `{"suggested": suggested_kind, "reason": suggested_kind_reason, "error":
     kind_suggestion_error}`, stored the same way, independent of the `stage_path` write above (a
     failure in one must never block or blank the other — VD4).

## Evaluation Criteria

1. A dossier opened with `work_kind="bug"` and a stubbed model reply naming
   `stage_path=["intake","triage","analysis","implementation","verification","release_readiness"]`
   (no `"design"`) stores exactly that list as `stage_path.proposed` on the dossier's meta — local
   script/`TestClient` check.
2. A stubbed unparseable or empty `stage_path` in the model's reply results in
   `stage_path.proposed` holding all seven `REQUEST_STAGES` keys and `stage_path.suggestion_error`
   naming why — never an empty or absent list (VD2).
3. A stubbed reply with `suggested_kind` equal to the request's own `work_kind` stores no
   `kind_suggestion.suggested` (`None`); a reply naming a different, valid kind stores it with its
   reason (VD3).
4. `kind_suggestion` is stored correctly even when `stage_path` in the same reply fails to parse,
   and vice versa (VD4) — exercised with a reply that is well-formed on one half and malformed on
   the other.
5. `required_personas`, `terms`, `constraints`, and `ux_intent` behave exactly as before this task
   on a fixture dossier/model reply that predates `stage_path`/`suggested_kind` (no regression from
   the prompt or parsing change).
6. `uv run pytest` passes at the recorded baseline count; name any pre-existing failure rather than
   absorbing it.
