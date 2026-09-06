# Task 02 — the same check at every other consuming agent, and `doctor` learns to say why

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D11 · **Governing ADR:** [0101](../../../../../decisions/0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md) §1/§2 · **Migration:** none

## ⚠️ Before you start

- **`tasks/01` must be done first**, with its criteria verified. This task adds call sites; it does not
  add a second implementation.
- Read [ADR 0099](../../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
  §3's producer/consumer table — **that table is the list of call sites, and it is complete.**
- Read the spec's **Review Note 4**: one implementation, not two that agree.
- Read `agent-cli doctor` as built by unit R2 — the reachability probe belongs there, in its existing
  shape.
- Record `uv run pytest` before your first edit.

## Steps

1. **Add the check at each remaining consumer named in ADR 0099 §3**: Feature Planning (expects
   `feature_intent`), the QA merge gate (expects `test_plan`), each repo's level-2 session (expects
   `repo_handoff`), and the `cloud_change` path (expects `deployment_view`). Feature Build's
   `ux_intent` input is required **only when `ux_designer` is in the ratified set** — a persona outside
   the set owes nothing (ADR 0100 §5).
2. **Each takes its own `--packet-id`**, expects its own type, and calls the one function from
   `tasks/01`. No consumer re-implements the validation and none adds its own failure mode.
3. **`agent-cli doctor` gains a hosted-reachability probe** reporting whether the hosted app is
   reachable and whether the configured credentials authenticate — so an operator hitting a fail-closed
   refusal can tell *that* is what happened, rather than guessing.
4. **Nothing in this task changes the failure semantics.** Same typed error, same non-zero exit, same
   diagnostic message shape.
5. **Docs.** `map/06-public-surfaces.md` gains each new `--packet-id`;
   `map/02-module-graph.md` gains the runtime→hosted edge if the check introduced one that was not
   already there.

## Evaluation Criteria

- Every consumer in ADR 0099 §3's table refuses without a valid packet — one test per consumer, each
  showing a non-zero exit. Enumerate them against the table and show the table is fully covered.
- **Exactly one function performs the validation.** `grep` for the validation logic and show a single
  definition with N call sites, N matching the consumer count. A second implementation fails this
  criterion outright (Review Note 4).
- Feature Build with `ux_designer` **not** in the ratified set runs **without** a `ux_intent` packet;
  with `ux_designer` in the set it refuses without one. Show both.
- `agent-cli doctor` against a reachable hosted app reports reachable and authenticated; against an
  unreachable one reports unreachable and exits non-zero. Show both outputs.
- `uv run pytest` at or above the recorded baseline.

## Out of scope

The plugin path (`tasks/03`). Changing what a packet is or how it is signed — unit **D10**.

## Close the loop

Part of session **B1** with `tasks/01` — **one** dated entry in
`docs/status/phase-d-implementation-log.md` covering both task files, their Steps and both sets of
criteria with real signals, pytest before/after, files touched, `map/02`/`map/03`/`map/06` updated, and
where session **B2** starts.
