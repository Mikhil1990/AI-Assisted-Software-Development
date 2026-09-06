# Task 01 — the shared admission check, and `cmd_build` stops being bypassable

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D11 · **Governing ADR:** [0101](../../../../../decisions/0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md) §1/§2/§4 · **Migration:** none

## ⚠️ Before you start

- **Unit D10 ([phase-d/19](../../19-typed-handoff-packets/spec-plan.md)) must be fully built and
  verified.** There is nothing to check against otherwise.
- Read ADR 0101 **§1** (explicit `--packet-id`, and why not the alternatives), **§2** (fail closed, and
  why it is not ADR 0044's shape) and **§4** (a refusal is a diagnosis).
- Read the spec's **Review Notes 1, 2, 3, 5 and 6** — five of the seven are about this task.
- Read, in the source: `cmd_build` (`agent_core/cli/plan_build.py:241`), `cmd_plan`'s gate creation at
  `:222`, `_approve_feature_spec_build_approval` (`agent_monitoring/api/_helpers.py:2426`), and D10's
  `get_packet` / packet type registry.
- **Fail closed is settled.** There is no override flag to add, no offline mode to preserve, and no
  "warn and continue" branch. If the implementation grows one, it is a decision changing.
- Record `uv run pytest` before your first edit.

## Steps

1. **One validation function**, in the runtime, shared by every consuming agent. Given a packet id and
   an expected type, it fetches the packet from the hosted app and validates: it exists; its `status` is
   `signed`; its `type` matches; its org matches this run's org; and this repo connection is among its
   `repo_connection_ids`. It returns the packet or raises a typed `PacketAdmissionError`.
2. **Fail closed on every failure mode, including transport.** A missing packet, an unsigned packet, a
   type mismatch, an org mismatch, an addressee mismatch, **and any transport failure reaching the
   hosted app** all raise. There is no branch that proceeds.
3. **A packet with `producer='absent'` and `status='signed'` passes.** A human declared it; that is a
   valid resolution and the agent proceeds. The feature reads yellow. **This is not the same branch as
   "no packet"** — keep them visibly distinct in the code, because collapsing them removes the boundary.
4. **Never refuse on yellow.** The check reads the packet, not the yellow computation. Nothing in this
   task calls `compute_yellow`.
5. **`cmd_build` gains a required `--packet-id`**, expecting type `feature_spec`, and calls the check
   before reading the task file or constructing anything. Exit non-zero on refusal.
6. **The refusal is a diagnosis.** It prints: the required packet type; the persona who owes it; that
   persona's current assignment (or that it is unassigned); and the three routes through — sign it,
   upload it, or declare it absent with a reason. Include the exact command or URL for each.
7. **Docs.** `map/06-public-surfaces.md` records `--packet-id` as a **breaking** change to `agent-cli
   build`; `map/03-runtime-flows.md` gains the admission step;
   `docs/product/approval-model.md` gains a line that the `feature_spec_build` gate is now enforced at
   the consumer, closing the "offered, not required" gap.

## Evaluation Criteria

- `agent-cli build --task-file X` with **no** `--packet-id` exits non-zero and produces no run record.
  Show the command, the exit code and the empty run table.
- Each of the six refusal modes is exercised by a test and each exits non-zero: missing packet, unsigned
  packet, wrong type, wrong org, wrong addressee, **hosted app unreachable** (HTTP client stubbed to
  raise `ConnectionError`). Show all six exit codes. **The unreachable case is Review Note 1 and is not
  optional.**
- A packet with `producer='absent'`, `status='signed'` **passes** the check and the build proceeds. A
  packet that does not exist **refuses**. A test asserts both in one run, and asserts the two go through
  different code paths (Review Note 2).
- A feature computed as yellow does **not** cause a refusal: seed a yellow feature with a valid signed
  packet and assert the build runs. `grep` the check for any call to `compute_yellow` and find none.
- The refusal output contains, verbatim, the packet type, the persona, the assignment state and three
  named routes through. Show the actual stdout. A message without all four fails this criterion.
- `grep -rn "no_packet_check\|skip_packet\|--force" agent_core/cli/` finds **no** override flag.
- `uv run pytest` at or above the recorded baseline.

## Out of scope

Every consuming agent other than `cmd_build` (`tasks/02`). The plugin path (`tasks/03`). Creating,
signing or uploading packets — unit **D10**. Any server-side enforcement — Review Note 7.

## Close the loop

Part of session **B1** with `tasks/02` — one dated entry in
`docs/status/phase-d-implementation-log.md` covering both task files. **Verify every one of this task's
criteria before starting `tasks/02`** — the six refusal modes especially.
