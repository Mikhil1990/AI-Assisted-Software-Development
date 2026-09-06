# 0099. The typed packet is the unit of agent-to-agent exchange; provenance is first-class and "yellow" is derived, never enforced

**Status:** Accepted
**Date:** 2026-09-06
**Builds on:** [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
§3 (the per-repo hand-off is a stored, version-stamped document — **generalized here, and its table
folded in**), [ADR 0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)
(the org connection is the commercial unit), [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
(only humans ratify), [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
(surfaced, never enforced), [ADR 0069](0069-agent-llm-routing-is-per-workload-class-fireworks-serves-everything-but-code-generation.md) (workload
classes), [ADR 0083](0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md)
(the bounded hosted LLM pass as a shape).
**Scopes:** unit **D10**; spec [phase-d/19](../constitution/specs/phase-d/19-typed-handoff-packets/spec-plan.md).

## Context

The six-agent loop runs, but the agents hand each other **untyped artifacts** — markdown on disk plus
an in-memory `ContextBus` (`agent_core/context/context_bus.py`). No object says *what kind of document
this is, who signed it, against which version of what, and for which repo*. Four things follow, all
verified in the source on 2026-09-06:

- **The modular boundary cannot be expressed.** We sell the org connection
  ([ADR 0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md)), and a customer
  who declines to run one step themselves has nowhere for us to publish *"here is the input we need
  from you"* and no way to hand their own document back.
- **There is no provenance.** Nothing records whether an artifact came from our agent, from the
  customer's own process, or is simply absent.
- **Multi-repo hand-off is impossible for anything but D8's one document** — a second repo cannot
  consume a file that exists only in the first repo's working tree.
- **One packet already exists and is not called one.** Unit D8 built `dossier_handoffs` (migration
  `0042`): a per-repo document, written once at level-1 approval, stamped with the `baseline_sections`
  version of §05 it was cut from, and refusing overwrite (`put_dossier_handoff` raises `ValueError`).
  That is a typed packet in everything but name and generality — a fact this ADR takes as the design,
  not as a thing to work around.

## Decision

### 1. One `packets` table with a `type` discriminator, in the hosted database

Not per-type tables, and not files in a working tree or a customer's git. `approvals`,
`dossier_handoffs`, `baseline_sections` and `product_roster` all already carry typed payloads as JSON
behind a discriminator; a fifth pattern would be a fifth thing to keep correct.

The minimum common envelope is fixed here and every type honours it:

| Field | Meaning |
|---|---|
| `type` | the packet kind (§3) |
| `version` | monotonic per `(subject, type)`; a superseding packet increments it |
| `producer` | **`agent` \| `customer_upload` \| `absent`** — the provenance triple (§4) |
| `produced_by` | the agent key, or the uploading user id; `NULL` when `producer='absent'` |
| `signed_by` / `signed_at` | who ratified it, and when — `NULL` until a human signs |
| `signed_against` | the content version the signature was made against |
| `org_id` | tenancy; `org_id ≡ tenant_id` ([ADR 0067](0067-each-team-is-its-own-org-there-are-no-sub-orgs.md)) |
| `subject_type` / `subject_id` | what the packet is *about* — a dossier, a repo connection, a run |
| `repo_connection_ids` | the connections this packet is addressed to; may be several |
| `payload_json` | the typed body |
| `supersedes` | the packet id this one replaces ([ADR 0102](0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md) §2) |
| `status` | `draft` \| `signed` \| `superseded` \| `withdrawn` |

### 2. A packet is **not** an approval row; it sits beside one

[approval-model.md](../product/approval-model.md)'s core claim is that an approval is *"a pause with a
resume"* — a control-plane row whose approval **causes execution**. A packet is a durable document
that outlives the decision about it. Conflating them would make every document carry a resume payload
and every gate carry a document body.

`dossier_handoffs` already demonstrates the correct split — the document is its own table, the gate is
an `approvals` row — and this ADR simply names it. An approval references its packet by id in
`patch_data.packet_id`; nothing else changes about `approvals`.

### 3. `dossier_handoffs` folds into `packets` as type `repo_handoff`

The table is migrated and dropped. Two near-identical document tables with different envelopes is
exactly the drift this decision exists to prevent, and every later spec would pay for the split.
D8's write-once rule, its `section_05_version` stamp and its route contract all survive verbatim —
the stamp becomes `signed_against`, the write-once rule becomes a property of `repo_handoff`.

The packet types, their producer and their consumer:

| Type | Produced by | Consumed by |
|---|---|---|
| `feature_intent` | Business Stakeholder (human) or customer upload | Feature Planning |
| `feature_spec` | Feature Planning | Feature Build |
| `ux_intent` | UX persona (human) or customer upload | Feature Build, QA |
| `test_plan` | QA persona, or Feature Build's self-check | Feature Build's merge gate |
| `repo_handoff` | the level-1 dispatch (**D8, folded in**) | each repo's level-2 session |
| `deployment_view` | Infrastructure / DevOps / SRE | the `cloud_change` gate |

**No `security` packet, no go-live/ORR packet, and no marketing/CS packet.** They were cut
deliberately on 2026-09-06 and a later unit that wants one is changing this decision.

### 4. Provenance is a three-valued fact, and "yellow" is **derived** from it

`producer` is `agent`, `customer_upload`, or `absent`. **Absent is a first-class value, not a missing
row** — "the customer declined this step and produced nothing" is information, and a NULL cannot carry
it.

**Yellow is computed, never stored.** A feature is yellow when any packet in its required set is
`absent`, unsigned, or `customer_upload` with a shape review that returned *thin* or *missing-fields*.
It is a label that travels with the feature and its downstream artifacts, and:

- **It never blocks a merge, a build, or a deploy.** Nothing may branch on it to refuse work.
  [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md) applies
  unchanged, and a computed flag that starts governing behaviour is the governor that ADR rejected.
- **It propagates by derivation, not by writing.** A yellow input makes a downstream artifact read as
  yellow because the computation walks the input set — no row is stamped, so nothing has to be
  un-stamped.
- **It clears when the condition clears** — the packet arrives, or is signed, or its shape review
  passes. There is no "clear yellow" action, because there is nothing stored to clear.

This is the same shape as `agent_monitoring/benchmark.py`: derived from real signals, never authored,
no stored score.

### 5. A customer-supplied packet arrives by upload and is shape-reviewed, never shape-signed

When a customer declines to run a step, we publish the packet's required shape, they produce the
document themselves, and they upload it. A **bounded hosted LLM pass** — the shape of
[ADR 0083](0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md),
not a new agent — checks the document against that type's declared shape and returns exactly one of
**`usable` / `thin` / `missing_fields`** plus the field list.

It is **workload class C** under [ADR 0069](0069-agent-llm-routing-is-per-workload-class-fireworks-serves-everything-but-code-generation.md) —
structured output on a fail-closed path, temperature 0.0–0.2, grammar mode — because a caller parses
and branches on its verdict.

**The review informs; it never signs.** Its verdict feeds §4's yellow computation and is shown to the
human signer. Only a human signature moves a packet to `signed`
([ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)).

## Rejected alternatives

- **Per-type packet tables.** Rejected: six tables with six near-identical envelopes, and the seventh
  type is a seventh migration. The discriminator pattern is already established four times over.
- **Extending the `approvals` row to be the packet.** Rejected: it collapses "the document" into "the
  decision about the document," so a document with two decisions, or no decision yet, has nowhere to
  live — and `approvals.status` is already load-bearing across ~14 dispatch branches in two backends
  plus the SPA.
- **Leaving `dossier_handoffs` in place beside `packets`.** Rejected: it was the cheap branch, and it
  buys one avoided migration at the cost of two document concepts forever.
- **Committing packets into the customer's repository.** Rejected: it re-opens the question
  [ADR 0096](0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md)
  closed for the repo profile, and a second repo cannot read the first repo's tree anyway.
- **Storing the yellow flag as a column.** Rejected: a stored flag must be maintained on every event
  that could change it, and the first missed event makes it lie. Deriving it costs a join and cannot
  go stale.
- **Letting the shape review sign, or auto-sign when `usable`.** Rejected outright — it is
  [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) with extra steps,
  and a model deciding that a customer's document is good enough to count as ratified is the exact
  substitution that ADR forbids.
- **Yellow blocks a merge when a required packet is absent.** Rejected: it converts the label into a
  gate, contradicts §3 of the 2026-09-06 decision set, and re-fights
  [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md).

## Consequences

- **One new table, `packets`, and one dropped table, `dossier_handoffs`** — a migration that moves
  D8's rows in with `section_05_version` becoming `signed_against`. D8 shipped on 2026-09-06, so this
  touches code that is one day old; that is the correct time to do it, not later.
- **`ContextBus` stops being the hand-off medium** for anything that crosses an agent boundary. It
  remains an in-process carrier within one run.
- **The modular boundary becomes expressible.** "Here is the input we need from you" is a packet type
  with a declared shape and an upload route; "we don't have it" is `producer='absent'`.
- **Yellow is a query, not a state machine.** Any surface that shows it recomputes it; no backfill, no
  reconciliation job, and nothing to poll ([ADR 0068](0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)'s
  prohibition applies here too).
- **The shape reviewer adds one class-C agent key** to [ADR 0069](0069-agent-llm-routing-is-per-workload-class-fireworks-serves-everything-but-code-generation.md)'s
  table. It is a hosted pass and never runs in a customer's execution runtime.
- **`docs/product/approval-model.md`'s `payload`/`thread` gap closes** for documents — a spec, a UX
  intent or a test plan now has somewhere to live that is not `patch_data`.
