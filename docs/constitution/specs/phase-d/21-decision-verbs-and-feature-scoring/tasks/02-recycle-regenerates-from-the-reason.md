# Task 02 — recycle re-runs the producing agent with the reason, and supersedes

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D12 · **Governing ADR:** [0102](../../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md) §2 · **Migration:** none

## ⚠️ Before you start

- **`tasks/01` must be done first** — it is the first half of this same session (**B1**) — with every
  one of its criteria verified before you start here. **Unit D10's `tasks/01` must also be built** —
  `packets.supersedes` is what this task writes.
- Read ADR 0102 §2, including its explicit rejection of cascading. Read the spec's **Review Notes 4 and
  5**.
- Read, in the source: `agent_monitoring/jobs`' job-enqueue pattern, D10's `create_packet` /
  `supersede_packet`, and the packet type registry's producer mapping — **that mapping is what tells you
  which agent to re-run; do not infer it.**
- **The reason is the input, not a log line.** If the re-run does not actually receive the reviewer's
  reason, this task has not been done.
- **VD10/VD11 (closed 2026-09-06, mid-session B1) narrow which types actually regenerate.** Reading
  `packet_types.PACKET_TYPES` before writing anything surfaces that the six types do not have uniform
  producers — two are not independently re-invokable, and guessing at them instead of asking was the
  reason this got closed as its own decision rather than folded into VD3/VD4:
  - **Recyclable, with real regeneration** (an on-demand agent producer exists): `feature_spec`
    (`agent_core.cli.plan_build._run_feature_planning`), `test_plan`
    (`agent_core.cli.plan_build.cmd_build`), `deployment_view`
    (`agent_core.cli.infra._cmd_infra_audit_inventory`).
  - **`ux_intent` has no agent producer at all** — its `producer_call_site` is the generic
    `agent_monitoring.db.create_packet` write path (human-authored only). It is handled by Step 4
    below (`customer_upload`), not by the job-enqueue path.
  - **`repo_handoff` is NOT recyclable (VD10).** Its producer is `_approve_level_1_decision` — a
    byproduct of approving the level-1 gate, not a standalone callable. `decision="recycle"` on a
    `repo_handoff`-backed approval is a `400`; the fix is revisiting level-1, not recycling.
  - **`feature_intent` is NOT recyclable (VD11).** Its producer, `_create_ticket_feature_intent`, is
    triggered by an inbound ADO webhook, not invoked on demand under normal circumstances.
    `decision="recycle"` on a `feature_intent`-backed approval is a `400`.
- Record `uv run pytest` before your first edit.

## Steps

1. **On `recycle`, enqueue one regeneration job** for the packet's producing agent, carrying the packet
   id, the type and the reviewer's reason.
2. **The producing agent runs again with the reason in its input** — as explicit context, in the prompt
   or the deterministic input, whichever that agent uses. Which agent is looked up from the type
   registry's producer field.
3. **It writes a new packet** with `version` incremented and `supersedes` pointing at the recycled one.
   The old packet's `status` becomes `superseded` and **it stays readable** — the trail of what was asked
   for and what came back is the value here.
4. **A recycled `customer_upload` packet does not re-run an agent** — there is no producing agent. It
   notifies the uploader with the reason and asks for a new upload, which supersedes the old on arrival.
5. **A recycled `absent` packet re-asks for the packet.** It does not manufacture one.
6. **No cascade.** Packets derived from the recycled one are untouched: not regenerated, not marked, not
   enqueued. D2/D3's staleness machinery surfaces the consequence, exactly as it does today.
7. **`repo_handoff` and `feature_intent` refuse recycle outright (VD10/VD11).** `decision="recycle"`
   against an approval backed by either type is a `400` naming why (no independently re-invokable
   producer) — never a silent no-op and never a job enqueued for either.
8. **Recycle is deliberate in the UI** — a distinct action with its own confirmation naming the agent
   that will re-run, never the default for a reviewer who meant "reject". It is never automatically
   retried on failure.
9. **Docs.** `docs/product/approval-model.md` — the ⬜ *no regeneration from reason* and ⬜ *no consumer
   of the reason* markers become ✅ (scoped to the three recyclable-with-regeneration types), and
   `supersedes` moves out of "what the schema does not have". `map/03-runtime-flows.md` gains the
   recycle flow, including the two refusal cases.

## Evaluation Criteria

- Recycling an `agent`-produced packet with reason R enqueues exactly one job for the correct producing
  agent, and the agent's received input **contains R verbatim**. Show the captured input.
- The regenerated packet has `version` = old + 1 and `supersedes` = the old id; the old packet is
  `superseded` and still fetchable with its original payload. Show both rows.
- **No cascade:** seed packet A, a derived packet B, recycle A, and assert B's id, version and payload are
  unchanged and that **zero** jobs were enqueued for B's producer. Show the job table.
- Recycling a `customer_upload` packet enqueues **no** agent job and produces a notification carrying the
  reason. Show both.
- Recycling an `absent` packet produces a request for the packet and creates no packet row.
- A recycle whose regeneration job fails leaves the old packet `superseded` and the failure visible, and
  **does not retry automatically**. Show the state and assert no retry.
- **`repo_handoff` and `feature_intent` refuse recycle:** `decision="recycle"` against an approval
  backed by either type returns `400`, no job is enqueued, and no packet row changes. Show both.
- `uv run pytest` at or above the recorded baseline.

## Out of scope

RICE (`tasks/03`–`04`). Cascading to downstream packets — decided against. Changing D2/D3's staleness
computation. Units **D10** and **D11**.

## Close the loop

Part of session **B1** with `tasks/01` — **one** dated entry in
`docs/status/phase-d-implementation-log.md` covering both task files, their Steps and both sets of
criteria with real signals, pytest before/after, files touched, `approval-model.md`, `map/03` and
`map/04` reconciled, and where session **B2** starts.
