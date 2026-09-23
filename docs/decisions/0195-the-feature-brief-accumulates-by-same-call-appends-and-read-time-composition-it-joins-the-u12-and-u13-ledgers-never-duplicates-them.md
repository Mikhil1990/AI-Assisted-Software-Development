# 0195. The Feature Brief accumulates by same-call appends and read-time composition; it joins the U12 and U13 ledgers, never duplicates them

**Status:** Accepted
**Date:** 2026-09-23
**Unit:** **U15** ([unit-catalog.md](../roadmap/unit-catalog.md) § U15) · stream `agent-context`
**Scopes:** spec [phase-b/65](../constitution/specs/phase-b/65-the-feature-brief/spec-plan.md)
**Builds on:** [ADR 0194](0194-the-feature-brief-is-one-living-dossier-scoped-document-drafted-in-the-persona-passs-own-call-and-stored-as-one-json-column-on-dossiers.md)
(the brief's shape), [ADR 0189](0189-the-dossier-learns-one-append-only-dossier-learnings-ledger-feeds-the-later-cards-planning-reruns-and-the-build.md)
(the U12 gate-learning ledger — its Consequences pre-drew part of this boundary, as they did for
U13), [ADR 0190](0190-the-decision-ledger-rides-the-feature-spec-packet-rows-close-through-the-existing-answer-channels-and-the-mark-ready-signature-ratifies-them.md)
(the U13 decision ledger on the `feature_spec` payload), [ADR 0114](0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
§1 (appends are written in the call that produces the gate's artifact), [ADR 0152](0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md)
§3 (`submit_plan` is the one shared plan-landing helper both shapes call), [ADR 0185](0185-gates-open-in-sequence-one-live-step-per-request-the-order-is-llm-finalized-at-open-dossier-and-no-admin-override-exists.md)
(one live step per request — the append-serialization argument), [ADR 0066](0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md)'s
one-authored-source discipline, [ADR 0024](0024-ticketing-webhook-intake-is-the-job-queues-first-automatic-submitter.md)
(ids in data, never prose), [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
(nothing reads the brief back into any gate).

## Context

The owner's intent: every later gate's producing agent appends to the brief — what that gate
decided and learned — so the next gate opens with "what happened so far and what you
specifically need to know." Two constraints shape the answer:

- **Two ledgers of the same facts are the drift failure ADR 0066 exists to prevent.** The repo
  already carries two decision-shaped stores: U12's `dossier_learnings` (append-only gate-learning
  ledger, migration `0063`, written by `_record_gate_learning` on `rejected` /
  `approved_with_conditions` resolutions, feeding planning re-runs and the later cards —
  [ADR 0189](0189-the-dossier-learns-one-append-only-dossier-learnings-ledger-feeds-the-later-cards-planning-reruns-and-the-build.md))
  and U13's `decisions_required` / `decisions_verified` rows on the `feature_spec` payload
  ([ADR 0190](0190-the-decision-ledger-rides-the-feature-spec-packet-rows-close-through-the-existing-answer-channels-and-the-mark-ready-signature-ratifies-them.md)).
  A brief that stored its own copy of either store's facts would be a third authored source.
- **An append needs a writer.** A gate is either resolved by a human through a route (no model
  call anywhere near it) or produced by an agent call that ends in a stored artifact. The
  contract has to say which kind of gate appends, how, and what the other kind does instead.

## Decision

### 1. Two append mechanisms, matched to the two kinds of gate — and nothing copied

**Producing-agent gates append in the same call that produces the gate's artifact.** The
inventory, with the call site named for each (verified 2026-09-23):

| Gate | Producing agent call exists? | The append |
|---|---|---|
| `level_1_decision` | **No** — LLM-free by decision ([ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §1/§2); resolved hosted-side in `_approve_level_1_decision` | **Deterministic, at resolve**: ratified persona set, kind correction (if any), ratified repos, signer — written from the resolution's own data, no model call, no prose invention |
| `feature_spec` (+ its `planning_question` rounds, [ADR 0108](0108-a-clarifying-question-is-a-routed-gate-whose-answer-re-invokes-planning.md)) | **Yes** — Feature Planning's class-A call in the shared `_run_feature_planning` (`agent_core/cli/plan_build.py`), landing through `submit_plan` (both the DB-direct and developer-machine shapes call the **same** helper, [ADR 0152](0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md) §3) | **Same-call, runtime-side**: the call that drafts the packet also writes one short entry — what this plan decides, what it asks — appended by `submit_plan` when it creates the packet; each question round appends again (round number included), so the log shows the negotiation |
| Level-2 per-repo plan | **Yes** — `cmd_level_2` runs the same `_run_feature_planning` against the hand-off slice ([ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §3) | Same append, labelled with `repo_connection_id` and the `repo_handoff` packet id |
| `feature_spec_build` (mark-ready) | **No** — it is a signature, not a production ([ADR 0152](0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md) §4) | Deterministic, at resolve in `_approve_feature_spec_build_approval`: "marked ready by …" |
| `feature_scope` (closing), `test_coverage`, `ux_intent`, `security_review`, `ui_review`, §11/§12 section flips | **No agent call on the human path** | Deterministic, at resolve — the same facts `_record_gate_learning` already writes for the rejecting verbs ([ADR 0189](0189-the-dossier-learnings-one-append-only-dossier-learnings-ledger-feeds-the-later-cards-planning-reruns-and-the-build.md) §2), extended to the plain `approved` resolution for the brief's log view only |
| `test_plan` (QA) | **A regex, not an agent** (`plan_build.py:75`, `_derive_test_cases_from_patch`) | **Open row — Session 3's territory** (the QA agent producing `test_plan` with a real model call and its own plain-language summary). This spec records the dependency; it does not design the fix. Until then the QA append is deterministic like the other resolve-time appends |

The rule that falls out: **an append is either (a) prose from the same LLM call that produced
the gate's artifact, or (b) a deterministic record of a human resolution written from the
resolution's own strings.** There is no third kind — in particular, **no new summarization pass
per gate** ([ADR 0114](0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
§1 forbids exactly that: a model call between the artifact and what it signed), and no append
ever paraphrases a signed summary — where the gate's artifact carries a `plain_summary`, the
append cites it.

**"What happened so far" is composed at read time, never stored as one merged copy.** One
composition helper joins, in sequence order: the brief's stored `appends[]` (the agent-authored
entries), the `dossier_learnings` rows ([ADR 0189](0189-the-dossier-learns-one-append-only-dossier-learnings-ledger-feeds-the-later-cards-planning-reruns-and-the-build.md)),
and the resolved dossier-gate approvals' own records (decision, resolver, conditions, reason —
rows that already exist and are already listed for the page). The composition is a read join of
three stores each of which has exactly one writer; it writes nothing anywhere. One live step per
request ([ADR 0185](0185-gates-open-in-sequence-one-live-step-per-request-the-order-is-llm-finalized-at-open-dossier-and-no-admin-override-exists.md))
keeps the underlying writes serialized; the read join is ordered by timestamp and stable by
construction.

### 2. Coexisting with the U12/U13 ledgers, with a named division of labor — never absorbed, never fed from them

- **`dossier_learnings` (U12) stands unamended in shape.** The brief does not absorb it: U12's
  ledger is built, has its own consumers (planning re-runs via `_compose_dossier_learnings_file`,
  the later cards), and its Consequences already drew this exact boundary once — *"U13 must not
  write `dossier_learnings` rows, and this ledger must not grow decision-row keys."* The brief
  respects the same rule one layer out: **it writes no `dossier_learnings` row and grows no
  `dossier_learnings` key.** The one v1 change to that ledger is additive and named in §1: the
  brief's log view also reads plain `approved` resolutions, which it takes from the approvals
  rows themselves, not from new ledger writes.
- **The U13 rows stay on the `feature_spec` payload.** They are structured, close through the
  existing answer channels, and are ratified by the mark-ready signature
  ([ADR 0190](0190-the-decision-ledger-rides-the-feature-spec-packet-rows-close-through-the-existing-answer-channels-and-the-mark-ready-signature-ratifies-them.md)
  §2–§3) — a lifecycle the brief cannot host, because the brief is never signed (ADR 0196 §1).
  "Fed from the brief" is rejected symmetrically: the ledger cannot derive from prose that is
  never ratified.
- **The drift guard is authorship, not storage.** The brief authors nothing either ledger already
  authors: its `appends[]` entries are prose only a producing call writes (new facts about what a
  plan decides — facts no ledger holds); its log view is composed, never copied. Every fact in
  the composed view keeps exactly one authored source: resolutions live on the approvals rows,
  gate learnings in `dossier_learnings`, decision rows on the packet payload, and the brief says
  what they *mean* together. That is the ADR 0066 discipline, applied.

### 3. What a failed append does

An append never fails the thing it rides. A failed same-call append (storage error after the
packet landed) is logged and swallowed — the packet is the artifact of record, the brief is
context (the `_record_dossier_learning` shape, [ADR 0189](0189-the-dossier-learns-one-append-only-dossier-learnings-ledger-feeds-the-later-cards-planning-reruns-and-the-build.md)
§2's best-effort rule). A failed deterministic resolve-time append cannot lose the decision: the
resolution is committed first, the append is a follow-up write with the same best-effort
posture. **No gate waits on, retries against, or blocks on the brief** — [ADR 0039](0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)
and [ADR 0189](0189-the-dossier-learns-one-append-only-dossier-learnings-ledger-feeds-the-later-cards-planning-reruns-and-the-build.md)
§2's "nothing reads the ledger back into a gate" extend to the brief verbatim: no resolve path
reads `feature_brief_json`, ever.

## Consequences

- `submit_plan` gains one post-creation step (append the planning entry to the dossier's brief)
  shared by both submission shapes — the same one-helper discipline ADR 0152 §3 already imposed.
- `_record_gate_learning` gains a sibling deterministic brief-log write at the resolve sites (or
  the log view reads the approvals rows directly — the implementation picks **one** read shape
  and the spec's Verified Decisions records which; it must not do both).
- The composition helper lives next to the other composition helpers (`_compose_dossier_learnings_file`)
  and is the only new read surface for the log.
- **Open row, not closable here:** the `test_plan` / QA append's same-call half lands when
  Session 3's QA agent spec gives `test_plan` a real model call. Until then the QA gate's append
  is deterministic (resolve-time), and nothing in this spec waits for it.

## Rejected alternatives

- **Absorb `dossier_learnings` into the brief.** Rejected: supersedes a just-built ADR's storage,
  breaks its consumers, and moves facts the ledger already authors into a second store — the
  churn ADR 0189's boundary was written to prevent.
- **Feed the U13 ledger from the brief.** Rejected: the ledger's rows close through answer
  channels and are ratified at mark-ready ([ADR 0190](0190-the-decision-ledger-rides-the-feature-spec-packet-rows-close-through-the-existing-answer-channels-and-the-mark-ready-signature-ratifies-them.md)
  §2); deriving them from never-signed prose would break their auditability.
- **A per-gate summarization LLM call** (a small pass that "writes the brief entry" for each
  gate). Rejected: it is the separate summarization pass ADR 0114 §1 forbids, it adds a model
  call to gates that have none, and its output would paraphrase signed artifacts — post-hoc
  rewrite of what a gate already signed is named out in the owner's constraints.
- **Storing the composed log** (baking the three-store join into `feature_brief_json` on every
  write). Rejected: a stored copy of composed facts drifts from its sources the moment any of
  the three moves; composition at read time is the only shape that cannot drift.
