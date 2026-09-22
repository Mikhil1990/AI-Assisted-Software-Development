# tasks/01 — server: the closing-gate rescore, the §01 baseline artifact, §11's no-PR lifecycle

**Spec:** [phase-b/63 — the RICE estimate is go/no-go advice](../spec-plan.md) · **Session:** A ·
**Stream:** `frontend-ux`
**Decides nothing** — ADR 0192 §1–§4 and the spec's Verified Decisions VD1–VD9 closed every
question below; this file implements them.

## ⚠️ Before you start

1. Read [ADR 0192](../../../../../decisions/0192-the-rice-value-estimate-is-gonogo-advice-it-renders-only-at-the-closing-gonogo-never-at-intake.md)
   in full, then the spec's §*Review Notes* — all nine name regressions a naive reading ships.
   Note especially Review Notes 2 (the §01 `not_required` path), 4 (the rescore must never fail the
   gate-open) and 3 (the §11 acceptance is §11-only).
2. **No migration, no store change** (VD8): `feature_scores` exists and is versioned (migration
   `0046_feature_scores`); this task adds one INSERT through the existing `feature_score.rescore`
   and one sections flip. `git diff` on `agent_monitoring/db.py`, `db_sqlite.py`,
   `db_postgres.py` and `agent_monitoring/migrations/` must be EMPTY at close.
3. The rescore is **deterministic and LLM-free** (`feature_score.py` constructs no model client —
   ADR 0006). Do not add any model call, threshold, comparison or warning to the scoring path
   (ADR 0102 §4's no-threshold rule; ADR 0039).
4. **Rendering never changes what is signed** (ADR 0113 §2): nothing here touches
   `close_dossier`, `_maybe_open_closing_gate`'s open conditions, the two-`feature_scope` guard,
   the merge-gate ledger check, or any sequence/verb guard — one INSERT and one status flip join
   them, nothing else moves.

## Steps

1. **The closing-gate rescore (VD2).** In `_maybe_open_closing_gate`
   (`agent_monitoring/api/_helpers.py:3725`), immediately after the closing approval is created
   (`db.create_approval(...)` → `closing_gate_id`), add:
   `feature_score.rescore(conn, org_id, dossier_id, created_by="system:closing_gate")` — imported
   the way the route already imports it (`from agent_monitoring import feature_score`), inside the
   same try/finally connection discipline the function already keeps... (the function holds the
   caller's `conn` — pass it straight through; do not open a second connection). Guard it exactly
   the way `_approve_dossier_gate` guards its benchmark bookkeeping: on exception, log with
   `logger.exception` and continue — the gate-open and the resolve path must not 500
   (Review Note 4). No other behaviour of the function changes.
2. **`section_artifacts["01"]` gains the baseline read (VD3).** In `dossier_section_artifacts`
   (`_helpers.py:1919`): keep `out = {"01": {"source": "request"}, ...}` and, after the existing
   §12/§11 loop, compose the `"01"` entry's baseline fields the same way —
   `db.get_baseline_section(conn, org_id, dossier["product_id"], "01")` when
   `dossier.get("product_id")`; on a row, add `text`, `version`, `last_signed` (from
   `list_resolved_section_ratifications`, same walk) and `prose_diff` via the shared `prose_diff`
   helper. On no row / no product_id: leave the entry as `{"source": "request"}` — fields omitted,
   never `null`-filled, never an error (VD3, the U10 VD4 pattern). Do not touch the `"03"`/`"10"`
   entries or the §12/§11 loop's behaviour.
3. **§11's no-PR lifecycle (VD4a).** In `agent_core/cli/dossier.py`'s no-PR branch
   (`dossier.py:179–199`): change `state["11"] = "waiting_for_pr"` to `state["11"] = "pending_review"`
   — §12's own open-time value (`dossier.py:116`) — and keep `state["10"] = "waiting_for_pr"`
   exactly as it is. Update the branch's run-report wording so §11 is no longer described as
   waiting for a PR (e.g. "No PR given: sections 01/03/12 are read from the product's stored,
   product-scoped rows (no repository was cloned); 11 awaits the Tech Lead's sign-off; 10 waits for
   a PR's build evidence.") — exact wording is task-level, but it must not call §11 PR-bound. The
   PR path (`dossier.py:207` post-CIA flip) is untouched.
4. **§11's in-flight acceptance (VD4b).** In `api_ratify_dossier_section` (`_app.py:5148`), the 409
   guard at `:5204` (`... .get(section) != "pending_review"`) becomes: refuse unless the section's
   status is `"pending_review"`, **or** the section is `"11"` and its status is `"waiting_for_pr"`
   — §11 only (Review Note 3). The existing `_require_assigned_or_substitute` check and the
   sequence guard (`step["state"] != "live"` → 409) keep governing *who* and *when* — nothing is
   signable early (ADR 0185).
5. **Round-trip verification script (not a test — K7).** Write a throwaway script (deleted after,
   the phase-b/30 precedent) against a real `TestClient` + temp DB that proves, with printed
   output: a no-PR dossier opens with `sections["11"] == "pending_review"` and `sections["10"] ==
   "waiting_for_pr"`; its `section_artifacts["01"]` carries `source: "request"` plus the baseline
   fields when a product §01 row exists and only `source` when one does not; resolving every gate
   and section so `_maybe_open_closing_gate` opens the closing gate produces a `feature_scores` row
   with `created_by == "system:closing_gate"` and the next `version`; the §11 ratify route accepts
   `waiting_for_pr` for §11 when its step is live and still 409s for §12 from any non-`pending_review`
   status. Run it, paste the output into the log, delete it.

## Evaluation Criteria

All verified with real signals before tasks/02 starts (**the suite is not run in this task** —
it runs once, at the end of the session, after tasks/02 is also done; owner's instruction,
spec VD9):

- `git diff --stat` on `agent_monitoring/db.py`, `agent_monitoring/db_sqlite.py`,
  `agent_monitoring/db_postgres.py`, `agent_monitoring/migrations/` is **empty** (VD8).
- Source-level checks (grep, output named in the log): `_maybe_open_closing_gate` contains the
  `rescore(..., created_by="system:closing_gate")` call after the `closing_gate_id` assignment,
  inside a `logger.exception`-guarded block; `dossier_section_artifacts` reads
  `get_baseline_section(..., "01")` and its `"01"` entry keeps `source: "request"`;
  `dossier.py`'s no-PR branch sets `state["11"] = "pending_review"` while `state["10"] =
  "waiting_for_pr"` stands; the ratify guard's `waiting_for_pr` acceptance is conditioned on
  `section == "11"`.
- The step-5 round-trip script ran with every assertion printed and passing (paste the output into
  the log entry), and the script was deleted afterwards (`git status` clean of scratch files).
- No new route, no new table, no prompt edit, no LLM call in any touched handler (grep for
  `build_llm_client` / `LLMClient` in the diff: no matches).
