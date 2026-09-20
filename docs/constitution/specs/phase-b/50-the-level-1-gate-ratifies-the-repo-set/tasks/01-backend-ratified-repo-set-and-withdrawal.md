# tasks/01 — backend: the ratified repo set at level-1, and the drop → withdraw/cancel semantics

**Stream `agent-context`. No migration. No new tests (K7).** Touches
`agent_monitoring/api/_helpers.py` (`_approve_level_1_decision`, a new withdrawal helper beside
`_withdraw_dropped_persona_gates`), `agent_monitoring/api/_app.py` (`ApproveRequest`), and the
`db.py`/`db_sqlite.py`/`db_postgres.py` trio only if a list-filter parameter is added to an existing
packet read (prefer filtering in `_helpers.py` over widening the store seam). No SPA change
(tasks/03); no planning-question change (tasks/02).

## ⚠️ Before you start

- Read [ADR 0177](../../../../../decisions/0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md)
  in full, plus the spec's §Verified Decisions (VD1–VD5, VD9) and §Review Notes (notes 1, 2, 5).
  **Closed, not choices:** the approve payload carries `ratified_repos`, filtered through
  `dispatch.repos` — an edit may trim or restore, never invent (VD1); an empty ratified set is legal
  (VD2); `predicted` touches come from the ratified set (VD3); the cut-once check ignores withdrawn
  packets (VD4); `compute_level_1_dispatch` is **untouched** (VD5); a dropped repo's packet is
  **withdrawn** — never deleted, never superseded (VD9).
- Read `agent_monitoring/api/_helpers.py::_approve_level_1_decision` (`:3800`) in full before
  editing — you are changing which repos the touch-write and the hand-off loop consume, and adding
  the withdrawal step; the cut-once skip and the per-newly-cut-hand-off enqueue (ADR 0103 §5 VD10)
  must survive verbatim for live packets.
- Read `_withdraw_dropped_persona_gates` (`:3773`) — the withdraw-not-delete-and-say-why precedent
  the packet withdrawal mirrors. Read `db.withdraw_packet` and `db.cancel_job` in all three store
  files before calling them.
- Read `agent_core/packet_admission.py::require_admitted_packet` (`:162`) to confirm the in-flight
  failure is already correct — **write nothing there**; if it does not refuse a withdrawn packet,
  stop and raise it (that would be a seam problem, K1).
- Read `agent_core/cli/plan_build.py::cmd_level_2` (`:587`) only to confirm the refusal path — the
  job exits non-zero with `format_refusal` output; nothing in the CLI changes.

## Steps

1. **`ApproveRequest` gains `ratified_repos: Optional[List[str]] = None`** (`_app.py`), threaded
   through the `/approve` route's dispatch into `approve_approval` → `_approve_level_1_decision`
   exactly as `ratified_personas` is — absent ⇒ the computed `dispatch.repos` stands.
2. **Filter, then ratify.** In `_approve_level_1_decision`: when `ratified_repos` is present, the
   effective set is `[r for r in dict.fromkeys(ratified_repos) if r in dispatch_repos]` (order
   stable, inventions dropped). Record the ratification on the approval's `patch_data`
   (`ratified_repos` + the computed list it was filtered from) so the original dispatch stays
   attributable.
3. **Restrict the touches.** Compute `dispatch_touches` from the dispatch as today, then drop the
   realization-sourced rows whose `repo_connection_id` is not in the effective set (block/seam/
   section rows that no longer have a realizing repo in the set are dropped with them). An empty
   effective set writes zero touch rows and proceeds — no guard, no 422 (VD2).
4. **Fix the cut-once check.** The existing `list_packets(... type="repo_handoff")` skip filters to
   live packets only — a `withdrawn` packet does not count as "already cut" (VD4).
5. **Withdraw on drop.** For each live `repo_handoff` packet on this dossier whose
   `repo_connection_id` is **not** in the effective set: `db.withdraw_packet` with a reason naming
   this approval id and the drop ("repo removed from the ratified set at level-1"), and cancel that
   packet's queued, unclaimed `level-2` job (`db.cancel_job`; match on the job's argv
   `--handoff-packet-id`). A job already claimed or running is left alone — admission refuses it
   (VD9). Resolution history is never reached.
6. **Cut and enqueue for the effective set** exactly as today — one signed `repo_handoff` per live
   gap, one `level-2` job per newly-cut hand-off carrying that packet's id.
7. Run the verification below; then append the dated `phase-b-implementation-log.md` entry.

## Evaluation Criteria

- `grep -n "ratified_repos" agent_monitoring/api/_app.py` → **≥ 2 hits** (the model field and the
  route thread-through), and `grep -c "ratified_repos" agent_monitoring/api/_helpers.py` → **≥ 3**
  (filter, patch_data record, effective-set use).
- `grep -n "withdraw_packet" agent_monitoring/api/_helpers.py` → **≥ 1 hit**, inside
  `_approve_level_1_decision`'s drop path, with the reason string naming the approval id;
  `grep -n "cancel_job" agent_monitoring/api/_helpers.py` → **≥ 1 hit** in the same path.
- `grep -n "status == 'withdrawn'\|\"withdrawn\"" agent_monitoring/api/_helpers.py` shows the
  cut-once filter excluding withdrawn packets (VD4).
- `grep -n "def compute_level_1_dispatch" -A2 agent_monitoring/level_1.py` is unchanged against
  `git diff` — the join gains nothing (VD5).
- `uv sync --extra dev --extra monitoring && uv run pytest` → **all tests pass**; the count equals
  the recorded baseline (**691 passed** at spec close, 2026-09-20). Any drift is reported in the
  log, never absorbed.
- The drop path is demonstrated in the session notes with real output: approve a level-1 gate with
  `ratified_repos` missing one repo of two, and paste the two packet rows (one `signed`, one
  `withdrawn` with the reason) and the one job row from `db.list_packets`/`db.list_jobs` against a
  local DB.

## Close the loop

- One dated entry in **`docs/status/phase-b-implementation-log.md`** naming the stream, the
  before/after pytest counts, files touched, and that tasks/02 starts with the question registry.
- No `direction-wedge.md` write — the decision line lives in ADR 0177; a build event adds none.
- No map/workflow edits — that is tasks/03's reconcile set, after the SPA surface exists too.
