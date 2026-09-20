# tasks/02 — SPA: the merge-gate ledger on the go/no-go card and on the dossier while close waits; docs reconcile; the end-of-Mode-B test run

**Spec:** [phase-b/51](../spec-plan.md) · **Governing ADR:** [0179](../../../../../decisions/0179-the-closing-gate-waits-for-every-live-hand-offs-merge-gate-decision.md) · **Session:** B (SPA + docs, closes the spec)

## ⚠️ Before you start

- Read ADR 0179 §4–§5 and the spec's §*Verified Decisions* (VD6, VD7, VD8) and §*Review Notes*
  (Notes 2 and 6 are this task's traps).
- tasks/01's Evaluation Criteria must already be met and verified — the SPA renders exactly the
  payload tasks/01 emits; do not re-derive the ledger client-side.
- Read the current go/no-go card rendering (`agent_monitoring/frontend/src/pages/Dossier.tsx` or
  the approval-card component it delegates to) before editing.
- **K7: write no tests.** **K8: no commit/push unless asked.** The **full suite runs once here,
  at the end of this task, after all tasks are over** — the owner's instruction for Mode B close-out.
- This task touches the SPA, the four docs reconcile targets below, and the implementation log.
  No backend behaviour changes here; no migration.

## Steps

1. **The go/no-go card ledger (VD7).** The closing `feature_scope` card renders the VD6 ledger:
   per repo — name, remote url, built-or-not, merge-gate state; and for `decision_recorded` rows
   the verb, resolver, timestamp and reason (reject/kill). The states are rendered distinctly
   (`no build yet` ≠ `feature_build_pr pending` — Review Note 2). An aggregate line
   *N repos, M merge-gate decisions recorded* sits with the evidence the signer signs over
   (ADR 0113).
2. **The waiting surface (VD7).** While close is held — no closing `feature_scope` approval exists
   and the dossier is otherwise close-ready — the dossier surface shows the same ledger as the
   reason close has not opened. No timer, no ageing colour band, no reminder affordance (ADR 0039).
   A dossier not yet close-ready for *other* reasons (sections, persona gates) renders exactly as
   today.
3. **Docs reconcile (VD8).** Update, in place and truthfully to the built code:
   - `docs/architecture/workflows/02-persona-work-cycle.md` **row 16** — the close step's condition
     now includes the repo dimension, and the card carries the ledger;
   - `docs/product/approval-model.md` — the close-gate description gains the hold and its
     no-waiver rule;
   - `docs/constitution/product/map/03` — the close-gate runtime row;
   - `docs/constitution/product/map/05` — the dossier payload row (`GET /api/dossiers/{id}`
     carries the ledger).
   Ledger entries (`docs/status/*`) get dated appends, never rewrites (N12).
4. **The end-of-Mode-B test run (the owner's instruction).** After every task of this spec is over:
   `uv sync --extra dev --extra monitoring && uv run pytest` — record the real count and exit code
   in the log entry. This is the spec's single suite run; nothing may land after it in this spec.
5. **Flip the spec's Status line** to `built` with the date, the real test count, and the named
   not-verified items (per the phase-b/50 pattern — e.g. "no real-browser pass over a live
   multi-repo org" if only mocked `/api` was shown).

## Evaluation Criteria — exact observable conditions

1. **The held dossier names its reason.** On the tasks/01 scratch two-repo dossier (one
   never-built repo): the dossier surface shows that repo with state `no build yet` as why close
   has not opened; no closing gate exists; nothing on the page ticks, ages or escalates.
2. **The signer sees the ledger.** After the last merge-gate decision is recorded and the closing
   gate opens: the go/no-go card shows both repos' rows — `decision_recorded` (verb, who, when)
   and the previously never-built repo's state — plus the aggregate line. If only mocked `/api`
   was available, that is named in the log and the Status line.
3. **States render distinctly.** The card shows at least three distinct renderings across the
   scratch dossiers (e.g. `decision_recorded` with a reason, `no build yet`, `feature_build_pr
   pending`) — a "blocked" collapsed rendering is the Review Note 2 regression.
4. **Reconcile set done.** Workflow 02 row 16, `approval-model.md`, `map/03` and `map/05` each
   describe the built behaviour; `git diff` shows no status-ledger entry rewritten, only appended.
5. **The full suite, once, at the end:** `uv sync --extra dev --extra monitoring && uv run pytest`
   — exit 0, real count recorded in the log and on the spec's Status line. No task of this spec
   lands work after this run.
6. **Status line flipped** to `built` with date, count and named not-verified items; the rollup
   regenerates on Stop (`uv run python scripts/spec_status_rollup.py --write && --check` clean).

## Close-out for the spec

Dated `docs/status/phase-b-implementation-log.md` entry (final for this spec): Steps done by
number, every criterion with its verifying signal or its named not-verified reason, test count
before/after, files touched, and where the next session starts.
