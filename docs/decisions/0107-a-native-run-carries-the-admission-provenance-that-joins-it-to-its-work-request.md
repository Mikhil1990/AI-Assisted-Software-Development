# 0107. A native run carries the admission provenance that joins it to its work request; the in-chat confirmation stays a confirmation

**Status:** Accepted
**Date:** 2026-09-07
**Builds on:** [ADR 0044](0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)
(native runs report through an authenticated ingest endpoint, fail-open with a spool — **unchanged**),
[ADR 0104](0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
(work is a human-written request with a kind label, carried on the dossier),
[ADR 0101](0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md)
(the admission check the native path already runs at Step 0),
[ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
§7 (the cap of two mandatory touchpoints).
**Scopes:** unit **D14**; spec [phase-d/24](../constitution/specs/phase-d/24-one-authored-source-per-agent/spec-plan.md) `tasks/03`.

## Context

[ADR 0106](0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md)
makes the two execution paths *reason* the same. They still **produce** different things.

The subprocess path (`agent_core/cli/plan_build.py`) mints packets, supersedes them on recycle, opens
the `feature_spec_build` approval, and sets the dossier's `primary_run_id` — so the hosted app can ask
"what happened against this work request?" and get an answer.

The native path produces none of that. Verified 2026-09-07:

- Its human-in-the-loop step is a **conversational confirmation**, stated plainly in
  `claude_plugin/skills/feature-build/SKILL.md`: *"there's no separate DB-approval-item flow for this
  native path."*
- `agent-cli report-run` takes `--action｜--repo｜--pr｜--status｜--started-at` and **no dossier id, no
  packet id, no work kind**. The `runs` table has no column for any of them.
- So a native run lands in run history as a row that **cannot be joined to anything** — not to the
  dossier, not to the work request that caused it, not to the packet that admitted it. The existing
  join (`get_dossier_by_run_id` / `set_dossier_primary_run_id`) is written only by the subprocess path.

This is the concrete form of "the two ends' output is not synced". The dossier exists to answer what
has happened against a request; for every run started from the plugin — the surface customers actually
use — it cannot.

Note what is **not** missing: the native path already knows the ids. `admit-packet --packet-id` /
`--dossier-id` runs at Step 0 of `feature-planning` and `feature-build` and would have failed closed
without them. The information is in hand and then discarded at reporting time.

## Decision

### 1. A reported run carries the ids it already admitted against

`agent-cli report-run` gains optional `--dossier-id` and `--packet-id`; `RunIngestRequest` gains the
matching optional fields; `runs` gains two nullable columns. The four native skills pass whatever they
admitted at Step 0. `deployment_model` stays `"native"` and the server keeps stamping `tenant_id` /
`initiated_by` from the authenticated identity — this adds provenance, it does not add trust.

### 2. Both fields are optional, and reporting stays fail-open

A run reported without them is still accepted, exactly as today. This is deliberate and is **not** the
fail-open/fail-closed inconsistency [ADR 0101](0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md)
§2 rejected: the boundary that must fail closed is *deciding whether to act*, and it already did, at
Step 0, before the work happened. This is *reporting what happened*, which
[ADR 0044](0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md) settled as
fail-open with a spool. Making the join mandatory would let a reporting problem retroactively fail a
build that was properly admitted.

It also keeps the change additive: `change-impact` and `incident-learning` run against repos with no
dossier at all, and must keep working.

### 3. The in-chat confirmation stays a confirmation. It does not become an approval

The native path does **not** open the DB approval its subprocess counterpart opens. Rejected for two
reasons, one principled and one practical:

- **The touchpoint cap.** [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
  §7 fixes the mandatory human stops at two. The native confirmation is a *courtesy* stop before a
  local mutation — the same role `code-correction` Step 4 plays — not a ratification of the feature.
  Promoting it would add a third stop and turn "confirm here" into "leave the tool, approve in the web
  app, come back", which is a slower loop and a visible product change.
- **What it would and would not fix.** The recorded-decision hole it appears to close is narrower than
  it looks: what ratifies is the **packet**, and that was signed by a named human before Step 0 let the
  run start. The chat "yes" gates a local patch application, not the feature.

**This is a knowingly accepted asymmetry, and it is recorded so it is not rediscovered as a bug.** What
would change our mind: a customer needing an auditable per-patch approval on the interactive path, or a
compliance work kind whose evidence requires one. Either is a superseding ADR, not a flag.

### 4. The plugin still does not know the work kind, and must not

The work kind reaches the hosted app on the dossier (`0047_dossier_work_request`). Once a run carries
its `dossier_id`, the kind is joinable hosted-side and the plugin never needs it.

That is not merely sufficient, it is required: [ADR 0104](0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
§2 makes the kind a **seed** to `compute_required_personas` and forbids a kind→persona/gate/stage
lookup anywhere. A skill that branched on the kind would be that lookup, in the worst possible place —
outside the hosted app, unversioned, per-vendor. **No `SKILL.md` may read or branch on the work kind.**

## Rejected alternatives

- **Make the native path open the same DB approval.** Rejected under §3.
- **Make `--dossier-id` required on `report-run`.** Rejected under §2: it breaks the dossier-less
  skills and lets a reporting failure invalidate an admitted run.
- **Resolve the dossier server-side from the repo and a time window.** Rejected: a guess, ambiguous the
  moment two dossiers are open on one repo, and the same implicit-resolution shape
  [ADR 0101](0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md)
  §1 already rejected for packets. The caller names it.
- **Pass the work kind down to the skills so they can adapt their reasoning.** Rejected under §4 —
  it is the kind→behaviour lookup ADR 0104 §2 exists to forbid.
- **Store the ids in `context_snapshot` instead of columns.** Rejected: it is the join key, and a join
  key inside an opaque JSON blob is not queryable by the screens that need it.

## Consequences

- **One migration** adds two nullable columns to `runs`; both DB backends and `AgentRunRecord`
  follow. `POST /api/runs` accepts two optional fields; `GET /api/runs` returns them.
- **`agent-cli report-run` gains two optional flags** — an additive public-surface change recorded in
  `map/05-surface-map.md` / `map/06-public-surfaces.md`; the four skills' Step 5 blocks pass them, so
  `claude_plugin/` bumps and `plugin-packaging.md` gains a dated entry.
- **The dossier can finally answer "what ran against this request" for interactive work**, which is
  most of what the dossier is for. The reverse join (`set_dossier_primary_run_id`) stays the
  subprocess path's and is not touched.
- **`prompt_hash` stays `None` for native runs** ([ADR 0046](0046-cost-and-prompt-version-telemetry-what-v1-captures-and-its-deliberate-gaps.md)
  §1/VD10, reaffirmed in [ADR 0106](0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md)).
  This ADR adds provenance about *what the run was for*, not about *what prompt composed it*.
