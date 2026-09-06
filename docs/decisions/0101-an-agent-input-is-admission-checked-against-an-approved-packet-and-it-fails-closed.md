# 0101. An agent input is admission-checked against an approved packet, the check fails closed, and it lives where both execution paths share it

**Status:** Accepted
**Date:** 2026-09-06
**Builds on:** [ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
(the packet), [ADR 0100](0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)
(the ratified set is what "required" means), [ADR 0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)
(the org connection is the unit and nothing may be reachable through one vendor's plugin only),
[ADR 0053](0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md)
(the fail-closed precedent).
**Narrows:** [ADR 0044](0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)'s
fail-open spool — **reporting stays fail-open, admission does not** (§2).
**Scopes:** unit **D11**; spec [phase-d/20](../constitution/specs/phase-d/20-mandatory-packet-inputs/spec-plan.md).

## Context

The gate machinery is right and the boundary is not enforced. `cmd_plan` opens a real PM gate on every
successful plan (`create_feature_spec_build_approval`, `agent_core/cli/plan_build.py:222`) and
`_approve_feature_spec_build_approval` (`agent_monitoring/api/_helpers.py:2426`) resumes the build on
approval. But `cmd_build` (`agent_core/cli/plan_build.py:241`) performs **no admission check at all** —
it reads `args.task_file` off disk and runs. `agent-cli build --task-file X` bypasses the gate
completely.

A gate that is offered rather than required is not a boundary, and the modular story
([ADR 0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md) — *"here is the
input we need from you"*) is only sellable if the input is genuinely required.

## Decision

### 1. A consuming agent takes an explicit `--packet-id` and validates it

Not a lookup by convention, not a resolution from ambient dossier state. The caller names the packet;
the agent validates that it exists, is `signed`, is of the expected type, belongs to this org, and is
addressed to this repo connection.

Explicit is chosen over implicit for three reasons: it works headless and in CI where there may be no
dossier; it makes the dependency visible in the command, the way `--task-file` already does; and one
lookup path is one thing to keep correct, where "id if given, else resolve from the dossier" is two
paths and two ways to be wrong.

### 2. The check **fails closed**. No packet, no run

An agent that cannot verify its input packet — missing, unsigned, wrong type, or the hosted app is
unreachable — **exits non-zero and does nothing**. This is the whole of the decision and the expensive
half of it.

It is deliberately *not*
[ADR 0044](0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md)'s shape, and the
distinction is principled rather than inconsistent: **reporting what happened may fail open, because a
lost report costs a row in run history. Deciding whether to act may not, because a bypassed gate costs
the boundary.** That precedent is
[ADR 0053](0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md)'s
fail-closed auto-decision path, not ADR 0044's spool.

**There is no `--no-packet-check` escape hatch and no offline override.** An escape hatch on a
correctness boundary becomes the default in CI within one sprint, and a boundary with a documented
bypass is a boundary we cannot sell.

The cost is stated plainly and accepted: a hosted outage stops customer builds, and `agent-cli` cannot
run a gated agent offline. If that proves untenable in practice, the answer is a superseding ADR, not
a flag.

### 3. The check lives at the shared entry point — both execution paths, one implementation

`agent-cli` and the plugin's native skills reach the same agents through different front doors. The
admission check goes **where they converge**, so neither can bypass it and there is one implementation
to keep correct.

Specifying the check for `agent-cli` alone was rejected: the plugin path is the surface customers use
interactively, so an unguarded plugin path means the boundary is bypassable through the door people
actually walk through. "Two execution models under one agent name" is an existing problem in this
codebase and this decision must not deepen it.

### 4. A refusal is a diagnosis, not an error string

Refusing says which packet type was required, which persona owes it, that persona's assignment, and
what to do — sign it, upload it, or (if the customer declines the step) mark it `absent`, which is a
legitimate resolution that yields a **yellow** feature rather than a blocked one
([ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
§4). A fail-closed boundary is only tolerable if it always says how to get through it.

## Rejected alternatives

- **Fail open and mark the run yellow.** Rejected: it preserves offline operation by making the gate
  bypassable with a network cable, which is a restatement of the `cmd_build` bug this ADR exists to fix.
  Yellow is for a *declared* absence a human chose, never for a check that could not run.
- **Fail closed with a `--no-packet-check` override.** Rejected: honest and auditable in principle,
  and in practice the flag lands in a CI config and never leaves.
- **Resolve the packet from the dossier and repo connection.** Rejected: it forces every
  `agent-cli build` to belong to a dossier, which today none of them do, and it hides the dependency
  from the command line.
- **Both — explicit id with dossier fallback.** Rejected: two lookup paths, two failure modes, and the
  fallback is the one that will be exercised by accident.
- **Guard `agent-cli` only and record the plugin path as a named gap.** Rejected under
  [ADR 0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md): a boundary that
  holds only on the headless path is not a boundary, and recording it as a gap does not make the
  product sellable in the meantime.
- **Enforce the check in the hosted API instead of the runtime.** Rejected: the hosted app never
  executes ([ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md)), so it is not in the
  path of a locally invoked agent and cannot refuse one.

## Consequences

- **`cmd_build` gains a required `--packet-id`** and refuses without a valid one. This is a breaking
  change to a public CLI surface, and `map/06-public-surfaces.md` must record it.
- **Every consuming agent named in
  [ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
  §3's table gets the same check**, from the same helper — Feature Planning, Feature Build, the QA merge
  gate, each repo's level-2 session, and the `cloud_change` path.
- **The plugin's `SKILL.md` files must thread a packet id through**, which changes what the native
  skills ask the user for. `claude_plugin/` and `docs/status/plugin-packaging.md` are both in the
  reconcile set.
- **`agent-cli doctor` gains a hosted-reachability check**, because "the boundary refuses when the
  hosted app is down" is only operable if an operator can tell that is what happened.
- **`absent` becomes an action a human can take**, not only a state a packet can be in — there must be
  a route to declare a required packet absent, or fail-closed has no legitimate exit.
