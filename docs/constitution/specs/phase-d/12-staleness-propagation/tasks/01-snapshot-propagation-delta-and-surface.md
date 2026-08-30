# Task 01: snapshot the signed text, propagate staleness, render the delta, surface it

**Spec:** [Staleness Propagation](../spec-plan.md) — the whole Implementation Plan (steps 1–8).
**Governing:** no new ADR. [ADR 0039](../../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
(read in full — the spine), [ADR 0035](../../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md).
**Depends on:** unit D1 (`phase-d/10`, built) **and** unit D2 (`phase-d/11`) — **D2 must be built and
verified before this task starts.** This task assumes `section_correspondence_edges` +
`db.get_section_artifacts` exist and that `api_ingest_baseline_section` already has a "did the row
change" signal from D2.

## ⚠️ Before you start — address these first

**1. Record the baseline.** `uv run pytest` → the number D2's implementation-log entry recorded at
close-out. `uv run alembic heads` → this migration chains off D2's revision. Any failure after your
first edit is yours.

**2. Confirm D2 landed.** `uv run alembic history | grep correspondence` and
`grep -n get_section_artifacts agent_monitoring/db.py`. If either is missing, **stop** — D3 is
blocked on D2 (spec *Depends on*).

**3. There are no forks — VD1–VD8 in the spec plan are closed:**
- Trigger is the deterministic **`version` delta**, nothing else (VD1, VD8).
- Delta = **prose diff + current artifacts** (VD2).
- Signed text is **snapshotted onto the `approvals` row** (VD3) — not a history table.
- A stale ratification **flags the resolved row + opens a fresh gate** (VD4) — never reopens the
  original, never clears `stale`.
- **Minimal SPA marker** (VD5) — badge + delta link, no new screen.
- **No new ADR** (VD6). Deterministic, **no agent, no LLM** (VD7).
- **Nothing expires/escalates/self-clears; no cap** (VD8). If the task seems to want any of these,
  re-read ADR 0039 — the answer is no.

**4. Traps:**
- **`stale` monotonic.** The only write of `stale` is `0 → 1` in `recompute_section_staleness`.
  There is no code path that sets it back. A re-ratification is a *new* approval row; the old one
  stays `stale = 1` forever as the record.
- **Idempotent recompute.** It runs on every version-bumping ingest. Before opening a fresh gate,
  check there isn't already an open `section_ratification` gate for that `(baseline_section_id,
  persona, target_version)`. The "ingest twice" criterion catches a miss.
- **Only on a real bump.** Gate the recompute on D2's "row changed" signal **and** `new_version >
  old_version`. A no-op ingest (digest match) or a first insert must not trigger it.
- **Best-effort.** Wrap `recompute_section_staleness` — an exception must not 500 the baseline
  ingest. The section still stores; staleness recomputes next ingest.
- **`assigned_to` can be null** on the staled ratification → the fresh gate's `assigned_to` is null
  too. Don't crash; it surfaces in the unfiltered queue.
- **Both backends mirrored** (ADR 0007).
- **No enforcement branch.** Do not add a "stale → 409" anywhere. Grep your own diff for `stale` and
  confirm every hit is a read, a flag-write, or a render.

## Steps

Follow the spec plan's Implementation Plan table (steps 1–8). Specifics:

### 1 — Migration
`agent_monitoring/migrations/versions/00NN_approval_staleness.py`, `down_revision` = D2's revision.
`op.add_column` × 4 on `approvals`: `section_text_snapshot` (Text, nullable), `section_snapshot_version`
(Integer, nullable), `stale` (Integer, nullable=False, server_default="0"), `stale_against_version`
(Integer, nullable). `downgrade`: `batch_alter_table` drop of all four. Verify up/down/up on SQLite.

### 2 — Store fns
- `set_ratification_snapshot(conn, approval_id, *, text, version)` — `UPDATE approvals SET
  section_text_snapshot=?, section_snapshot_version=? WHERE id=?`.
- `mark_ratification_stale(conn, approval_id, *, against_version)` — `UPDATE approvals SET stale=1,
  stale_against_version=? WHERE id=? AND stale=0` (the `AND stale=0` keeps it idempotent).
- `list_resolved_section_ratifications(conn, org_id, baseline_section_id)` — approved
  `section_ratification` rows for a section, newest first (the recompute's input).
- `list_approvals` gains `stale: Optional[bool] = None` → adds `AND stale = ?` when set.
- Both backends + `db.py` re-export.

### 3 — Snapshot on ratify
In `_approve_section_ratification`, right after `db.ratify_baseline_section(...)`:
`db.set_ratification_snapshot(conn, approval["id"], text=section["text"], version=section["version"])`.
(The `section` dict is already loaded there.) Do **not** touch the existing version-match refuse.

### 4 — `recompute_section_staleness` + fresh-gate opener
New `agent_monitoring/staleness.py` (or a private fn in `api.py` — module preferred for testability):

```python
def recompute_section_staleness(conn, org_id, *, repo_connection_id, arc42_section, current_version):
    section = db.get_baseline_section(conn, org_id, repo_connection_id, arc42_section)
    if not section:
        return
    for appr in db.list_resolved_section_ratifications(conn, org_id, section["id"]):
        snap_v = appr.get("section_snapshot_version") or appr.get("... target version fallback")
        if snap_v is None or snap_v >= current_version or appr.get("stale"):
            continue
        db.mark_ratification_stale(conn, appr["id"], against_version=current_version)
        if not _open_gate_exists(conn, org_id, section["id"], appr["persona"], current_version):
            _open_section_ratification_gate(
                conn, org_id, section_id=section["id"], persona=appr["persona"],
                assigned_to=appr.get("assigned_to"), target_version=current_version,
                supersedes=appr["id"],
            )
```

`_open_section_ratification_gate` reuses whatever helper `POST /api/baseline/sections/{id}/ratification`
already calls in D1's `tasks/02` (find it — likely `_open_dossier_scope_and_spec_gates`-adjacent or a
dedicated `create_section_ratification_approval`). Put `supersedes` in the approval's existing
payload/patch_data column; don't add a column for it.

Call it from `api_ingest_baseline_section` after the upsert, inside `try/except` logging at `error`:
```python
if changed and row["version"] > prior_version:
    try:
        recompute_section_staleness(conn, identity.org_id,
            repo_connection_id=body.repo_connection_id, arc42_section=body.arc42_section,
            current_version=row["version"])
    except Exception:
        log.exception("staleness recompute failed for %s/%s", body.repo_connection_id, body.arc42_section)
```
(`prior_version` — read the row's version before the upsert, or get it from D2's changed-signal.)

### 5 — `GET /api/approvals/{id}/delta`
Cookie auth + the approval's org. For a `section_ratification` row (stale resolved **or** a
superseding pending gate): load the section, build
`difflib.unified_diff(snapshot.splitlines(), current_text.splitlines(), "signed v{snap_v}",
"current v{cur_v}")` joined to a string; `current_artifacts = db.get_section_artifacts(conn, org_id,
repo_connection_id, arc42_section)`. Return `{signed_version, current_version, prose_diff,
current_artifacts}`. `404` for a non-`section_ratification` approval or one with no snapshot.

### 6 — `?stale=` on the approvals list
`api_list_approvals` gains `stale: Optional[bool] = None`, passed to `db.list_approvals`. Combines
with the existing `assigned_to=me`.

### 7 — SPA (minimal)
- `GET …/baseline` response: add `has_stale_ratification: bool` per section (a small
  `EXISTS(... stale=1 ...)` per row, or one grouped query). `BaselinePanel`: when true, render
  `⚠ stale — ratified against v{ratified_against_version}, now v{version}`.
- `Approvals.tsx`: rows with `stale` show a "Stale" pill; rows that are `section_ratification` show a
  "View delta" link → fetches `/delta`, renders `prose_diff` in a `<pre>` and `current_artifacts` as
  a list. No routing change.
- `frontend/src/api.ts`: types + fetchers. `tsc --noEmit` + `npm run build` clean.

### 8 — Close the loop
`map/04-data-contracts.md` (`approvals` 4 new columns), `map/05-surface-map.md` (`GET
/api/approvals/{id}/delta`, `?stale=` param). `docs/status/phase-d-implementation-log.md` +
`docs/status/agent-context.md` dated entries (per-criterion evidence, pytest before/after, Postgres
caveat, **"the D1+D2→D3 chain is now closed; next agent-context work is D4 or D5, both Mode A"**).
Flip the spec-plan `**Status:**` line to `built` and let the Stop hook regenerate derived views.

## Evaluation Criteria (measurable)

The spec plan's **Success Criteria** list is the acceptance set — every box. In particular, verify by
external signal:

1. Migration up/down/up clean on SQLite (`alembic` exit 0, `PRAGMA table_info(approvals)` shows/hides the 4 columns).
2. `TestClient` end-to-end: ratify section 11 @ v2 → snapshot present; ingest a text-changing v3 → `stale=1`, `stale_against_version=3`, one fresh pending gate with `supersedes` set, `persona`/`assigned_to` copied.
3. Ingest a no-op (identical `input_digest`) → `stale` unchanged, gate count unchanged.
4. Ingest the v3 derivation twice → exactly one fresh gate.
5. Two personas ratify section 11 @ v2 → v3 ingest → both `stale=1`, two fresh gates.
6. `GET /api/approvals/{gate}/delta` → non-empty `unified_diff` string, correct `signed_version`/`current_version`, `current_artifacts` is a list.
7. `GET /api/approvals?assigned_to=me&stale=true` → the flagged row; without `stale=true` and not pending → absent.
8. Re-ratify the fresh gate @ v3 → new snapshot @ v3; the old `stale=1` row byte-unchanged.
9. `grep -n "stale" $(git diff --name-only)` — every hit is read / flag-write(`0→1`) / render; **no** `stale = 0` write, **no** `409`/`403` on stale.
10. `recompute_section_staleness` and the `/delta` handler import no `LLMClient` / model module.
11. `uv run pytest` ≥ baseline, new tests green; real number in the log.
12. `tsc --noEmit` + `npm run build` clean; `map/04` + `map/05` updated; both dated ledger entries written.
