# tasks/01 — Backend: the close condition reads live hand-offs' merge-gate decisions, and one ledger helper serves it

**Spec:** [phase-b/51](../spec-plan.md) · **Governing ADR:** [0179](../../../../../decisions/0179-the-closing-gate-waits-for-every-live-hand-offs-merge-gate-decision.md) · **Session:** A (backend, one sitting)

## ⚠️ Before you start

- Read ADR 0179 **in full**, and the spec's §*Verified Decisions* and §*Review Notes*. A struck
  *Decisions Required* row is closed — never take a rejected branch (a waiver, a `not_required`
  hand-off resolution, a staleness-instead-of-hold, a second built-ness definition).
- Read `docs/status/phase-b-implementation-log.md` through its **Entry index** first — the true
  test baseline is the newest entry's after-count, not the spec's.
- Record the test baseline **before your first edit**: `uv sync --extra dev --extra monitoring &&
  uv run pytest` (count and exit code). Report it if it differs from the log's last count.
- Read the current bodies of `_maybe_open_closing_gate` (`agent_monitoring/api/_helpers.py:3287+`)
  and `ready_work`'s `built_packet_ids` block (`agent_monitoring/plan_submissions.py:334–340`)
  before touching anything.
- **K7 holds: write no tests.** **K8: no commit/push unless asked.** **N17: nothing outside the
  scope below** — the SPA is tasks/02, not this task.
- This task touches `agent_monitoring/api/_helpers.py` only (plus, if the ledger helper's natural
  home is a sibling module, extend an existing module — A5 — and say so in the log). **No
  migration, no new route, no new approval type, no new packet status.**

## Steps

1. **The ledger helper (VD6, VD4).** Write one deterministic, LLM-free helper that, given
   `conn, org_id, dossier_id`, computes for **every live** (`status != 'withdrawn'`)
   `repo_handoff` packet on the dossier:
   - `repo` — the connection's name and `remote_url`;
   - `built` — whether a succeeded `feature-build` run exists keyed on the dossier's `feature_spec`
     packet for that repo — computed from **one pass over `runs`** collected once per call (the
     `built_packet_ids` shape), not a per-hand-off scan;
   - `merge_gate_state` — exactly one of `no_build_yet` / `build_failed` / `ui_review_pending` /
     `feature_build_pr_pending` / `decision_recorded`;
   - when `decision_recorded`: the `decision` verb, `resolved_by`, `resolved_at`, and the `reason`
     when the verb was `reject` or `kill`;
   - `totals` — `{"repos": N, "merge_gate_decisions_recorded": M}`.
   Malformed `patch_data` renders as the state, never raises (Review Note 4).
2. **The close condition (VD1, VD3, VD5).** In `_maybe_open_closing_gate`, alongside the existing
   section and persona-gate checks (Review Note 5: before the `existing_scope`/`len >= 2` guards),
   return early while any live hand-off is non-terminal per VD3: no `feature_build_pr` approval
   with `status in ('approved', 'rejected')` — verb any of `approve`, `approve_with_conditions`,
   `reject`, `kill`. `hold` (status `pending`) does not resolve it. The condition answers from the
   step-1 helper's computation — gate and display cannot disagree.
3. **Zero-live-hand-offs passes.** Verify by reading the condition's shape: a dossier with no live
   `repo_handoff` (empty ratified repo set, ADR 0177 §1) takes the existing path unchanged.
4. **Run the existing suite**: `uv run pytest` — no new tests (K7); the count is recorded in the
   log, and any failure caused by this change is fixed before tasks/02 starts.

## Evaluation Criteria — exact observable conditions

Each is demonstrated on a scratch org through the API/DB (real signals — route responses, `sqlite3`
/`psql` row reads), never by self-report. With one cut hand-off on an otherwise close-ready dossier:

1. **No `feature_build_pr` approval exists (repo never built) → NO closing gate.** `_maybe_open_closing_gate`
   (exercised through whichever gate resolution normally triggers it) leaves the approvals list with
   exactly one `feature_scope` row (the opening one) — no second, no closing gate.
2. **`feature_build_pr` pending (and after a `hold` verb, still pending) → NO closing gate.** Same
   observable: zero new `feature_scope` rows, before and after `hold`.
3. **`feature_build_pr` approved (`approve`, then `approve_with_conditions` on a second scratch
   dossier) → the closing gate OPENS.** Exactly one new `feature_scope` approval exists, assigned
   per the existing signer pick.
4. **`feature_build_pr` rejected with verb `reject`, and on a second dossier with verb `kill` →
   the closing gate OPENS**, and the ledger row for that repo reads `decision_recorded` with the
   verb, resolver, timestamp and the mandatory reason.
5. **Withdrawn hand-off stops holding immediately.** Drop the repo via a level-1 re-cut (ADR 0177
   §1): the packet's status is `withdrawn` with a reason naming the decision, and the closing gate
   now opens with no merge-gate decision ever recorded for that repo.
6. **Ledger payload exactness.** `GET /api/dossiers/{id}`'s ledger shows, for a two-repo scratch
   dossier with one built+approved repo and one never-built repo: repo names + remote urls,
   `built: true`/`false` respectively, states `decision_recorded` and `no_build_yet`, and totals
   `{"repos": 2, "merge_gate_decisions_recorded": 1}`.
7. **Suite green:** `uv run pytest` passes with the same count as the recorded baseline (no new
   tests, none broken), exit code 0.

## Close-out for this task

Dated entry appended to `docs/status/phase-b-implementation-log.md` (Steps done by number, criteria
met/not with signals, test counts before/after, files touched) — per CLAUDE.md §2.3.1. tasks/02
does not start until every criterion above is verified.
