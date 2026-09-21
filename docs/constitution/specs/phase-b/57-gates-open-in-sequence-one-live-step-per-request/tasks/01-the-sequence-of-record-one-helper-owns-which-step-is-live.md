# Task 01 — The sequence of record: one server helper owns "which step is live", the LLM order pass finalizes the order at open-dossier

**Spec:** [phase-b/57](../spec-plan.md) · **Session:** Session A (tasks 01–02, server) — this is task 01
**Governing ADR:** [0185](../../../../../../../decisions/0185-gates-open-in-sequence-one-live-step-per-request-the-order-is-llm-finalized-at-open-dossier-and-no-admin-override-exists.md) §1–§2, §7
**Depends on:** phase-b/54, /55, /56 built (all are).

## ⚠️ Before you start

- **Read ADR 0185 in full**, then this spec's §Verified Decisions and §Review Notes. The decisions
  below are **closed** — implement them, never re-open them, never take "the cheaper branch":
  one live step at a time (Q1); dynamic order finalized by an LLM pass **inside the `open-dossier`
  job**, sign-offs only, fixed build chain after, fail-open to the default order (Q1);
  **grandfathering** — a request with no stored order behaves exactly as today (Q2); `not_required`
  / not-ratified conditional steps are skipped, never a turn (Q3).
- **No migration.** The order lives in the dossier's meta claims (`DOSSIER_META_CLAIMS_KEY`) — the
  same home as `heading_error` (`_helpers.py:1525–1530`). If you find yourself writing a migration,
  stop: you have re-opened a closed decision.
- **`uv` is broken in this environment** — use `.venv/bin/python -m pytest`, never `uv run`.
  Record the test baseline before your first edit (spec §Verified Decisions 7: 691 passed at spec
  close).
- One LLM call per request is added to the open-dossier job — behind `LLMClient`/`load_config`
  (ADR 0015), fail-open, in the runtime job, never the request path.
- No new tests unless asked (K7). No commit/push (K8). Land on `main` (N18).

## Steps

1. **The one helper.** Add a single server helper (name it `request_sequence`; module:
   `agent_monitoring/api/_helpers.py`) that, given a dossier and its approvals, returns the
   request's full step list with each step's state — `resolved` / `live` / `upcoming` / `skipped`
   (`not_required` or persona not ratified) — plus the live step, if any. It reads:
   the stored order from meta claims (falling back to the default order — scope §01 → domain §12 →
   tech lead §11 → tests §10 — when absent, which is also the legacy shape), the ratified persona
   set, section states (`_DIRECT_RATIFY = {"11","12"}` resolve by `sections[k] == "ratified"`),
   and the fixed build chain (`feature_spec_build` → `ui_review` → `feature_build_pr` → closing
   go/no-go). **This helper is the only place that computes liveness.** `request_summary`
   (`_helpers.py:1408`) is refactored to read it — the paired-logic comment
   ("keep them paired", `_helpers.py:1406–1407`) becomes one source plus readers.
2. **The LLM order pass.** In the `open-dossier` job, after the persona-selection pass, add the
   order pass: prompt for an ordering of the proposed persona sign-off steps (by their gate/section
   keys), validate the response (every proposed step exactly once; no build-chain steps; unknown
   keys rejected), store it in the dossier's meta claims. On any failure — LLM error, malformed
   response, missing credentials — store nothing and record the failure note in meta claims (the
   `heading_error` shape), leaving the default order in force. Never block or fail the run.
3. **Prune at ratify, never re-order.** The stored order is written once, at open-dossier. When
   level-1 approval ratifies a narrower persona set (`_approve_level_1_decision` →
   `_open_ratified_persona_gates`, `_helpers.py:4022`), the sequence helper simply marks
   non-ratified steps `skipped` — the stored order is not rewritten in this task (task 02 owns the
   re-cut rule).
4. **Postgres parity.** Any meta-claims read/write shape added here is mirrored in
   `db_postgres.py` exactly as `db_sqlite.py` carries it. If no live Postgres exists in the
   environment, say so in the log entry — named not verified, per the phase-b/54/56 precedent.

## Evaluation Criteria

All verified with real signals before task 02 starts:

1. `.venv/bin/python -m pytest` passes; count recorded before (expected **691**) and after in the
   log entry — no regression, no new test files (K7).
2. **Structural — one source:** `grep -rn "_SECTION_ORDER" agent_monitoring/ frontend/src/` shows
   the constant referenced only inside the new helper's module (consumers read the helper); no
   third copy of the order exists in `Dossier.tsx` or `_app.py`.
3. **Behavioral (scripted, scratch DB via `AGENT_MONITORING_DB_PATH`):** create a request with a
   stored order covering four personas; with zero approvals resolved, the helper returns exactly
   one `live` step (the level-1 step) and every persona step `upcoming`; after simulating
   level-1 resolution, exactly one persona step is `live` and the rest `upcoming`.
4. **Behavioral — prune:** with a stored order of four personas and a ratified set of two, the
   helper returns the two as the only non-skipped persona steps, in stored order — the stored order
   string in meta claims is byte-identical before and after level-1 resolution.
5. **Behavioral — fail-open:** run the open-dossier job with no LLM credentials; the run ends
   `succeeded`, no order is stored, the failure note is readable from the dossier's meta claims,
   and the helper falls back to the default order (scope → domain → tech lead → tests).
6. **Behavioral — legacy shape:** a dossier with no stored order (created by today's code path)
   returns the legacy shape from the helper — every open gate visible, sequence not enforced —
   identical to pre-change behavior for the same data.
7. The map rows named in the spec's reconcile set that this task touches (`map/03` row for
   `_helpers.py`, `map/05` approval-contract note on the stored order) are updated in this task.
