# 0178. A withdrawn packet records why, and no longer blocks a re-cut hand-off

**Status:** Accepted
**Date:** 2026-09-20
**Unit:** gap **G8** · stream `agent-context`
**Scopes:** spec [phase-b/50](../constitution/specs/phase-b/50-the-level-1-gate-ratifies-the-repo-set/spec-plan.md) `tasks/01`
**Builds on:** [ADR 0177](0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md) §1/§4, [ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md) §1/§4, [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §3.

## Context

Building ADR 0177 §1/§4 met two limits in the packet store (`db_sqlite.py` / `db_postgres.py`, re-exported by `db.py`), both a store-seam change (K1):

- `withdraw_packet(conn, org_id, packet_id)` took no reason, so "a reason naming the level-1 decision that dropped it" (0177 §4) had nowhere to live.
- `create_packet` refused a second `repo_handoff` for the same `(dossier, connection)` whatever the first one's status, so a repo withdrawn by §4 and later re-added could never get the fresh hand-off 0177 §1 promises.

## Decision

1. `withdraw_packet` takes an optional `reason`, stored as `payload_json.withdrawn_reason`. No column, no migration; a call without a reason behaves exactly as before.
2. The `repo_handoff` write-once check in `create_packet` ignores `status='withdrawn'` packets. A live hand-off still cuts once (ADR 0094 §3, ADR 0103 §5 VD10); a withdrawn one is dead and does not count.

Both changes land in the SQLite and Postgres stores together.

## Rejected

- **A `withdrawn_reason` column.** Needs a migration for one string the packet's own JSON already carries.
- **Keeping the reason only on the level-1 approval.** The packet is what a later reader opens; the reason belongs with it (ADR 0099 §4, provenance first-class).
- **Superseding instead of withdrawing.** Already rejected in 0177 §4.

## Consequences

`map/04` (data contracts) and `approval-model.md` describe packet withdrawal; both are in phase-b/50 `tasks/03`'s reconcile set.
