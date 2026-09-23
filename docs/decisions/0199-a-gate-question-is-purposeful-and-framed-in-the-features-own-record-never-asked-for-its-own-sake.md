# 0199. A gate question is purposeful and framed in the feature's own record — the accumulated digest is the producer's framing context, and nothing is asked that the record settles or the producer can infer

**Status:** Accepted
**Date:** 2026-09-23
**Unit:** **U16** ([unit-catalog.md](../roadmap/unit-catalog.md) § U16) · stream `agent-context`
**Scopes:** spec [phase-b/66](../constitution/specs/phase-b/66-the-gate-question-generalised/spec-plan.md)
**Builds on:** [ADR 0197](0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md)
(the routing table — the *who*; this is the *why and from what*), [ADR 0198](0198-a-gate-question-answer-replays-when-the-producer-can-re-run-and-appends-to-the-brief-when-it-cannot-and-auto-coverage-never-answers-a-question.md)
§2 (the answer of record lands in the brief), [ADR 0196](0196-the-feature-brief-is-rendered-versioned-and-pinned-never-signed-never-blocking.md)
§3 (the brief + composed log ride the runtime bundle), [ADR 0177](0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md)
§3 (every replay pre-seeded with the dossier's prior answers), [ADR 0189](0189-the-dossier-learns-one-append-only-dossier-learnings-ledger-feeds-the-later-cards-planning-reruns-and-the-build.md)
(the learning ledger), [ADR 0108](0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md)
§4 (a question fires only when the agent actually asks), [ADR 0114](0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
§2 (options only where the agent is genuinely asking or choosing), [ADR 0114](0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
§1 (no second model call to judge what the artifact's own call already knows).

## Context

The owner's clarification, closing unit U16's routing decision (2026-09-23): *all stakeholders are
personas* — business, tech, product, QE and the rest of the roster — confirming ADR 0197 §2's
reading (every persona askable at a live stage, each only for their own kinds). And the rule that
was missing from the closed set: *"based on the feature request, and till we reach that persona
gate, whatever we learned in digest for that feature becomes context to frame questions — we are
not asking questions for the sake of it; everything needs to have purpose."*

Two requirements fall out, neither yet a closed decision:

- **Framing:** a question is framed in what the feature has already learned. By the time work
  reaches any persona's gate, the dossier has accumulated a record — the clarifying answers of
  prior rounds, the `dossier_learnings` ledger ([ADR 0189](0189-the-dossier-learns-one-append-only-dossier-learnings-ledger-feeds-the-later-cards-planning-reruns-and-the-build.md)),
  the Feature Brief and its composed "what happened so far" log ([ADR 0195](0195-the-feature-brief-accumulates-by-same-call-appends-and-read-time-composition-it-joins-the-u12-and-u13-ledgers-never-duplicates-them.md)
  §1) — and since [ADR 0196](0196-the-feature-brief-is-rendered-versioned-and-pinned-never-signed-never-blocking.md)
  §3 that record rides the runtime bundle every dossier-bound producer reads. The producer's
  questions must be framed against it, not in a vacuum.
- **Purpose:** a question exists to get an answer the producing agent needs and cannot otherwise
  have — one that changes what it produces. A question the record already settles, or the
  producer's own context answers, is asking for the sake of it: it spends a human stop, an
  approval card and a round number on nothing.

Planning's prompt already carries half of this ("progressive clarification… do not ask about
things you can reasonably infer from the Product Understanding context" — ADR 0108 §4's
condition on when the gate fires at all). What was never decided is the rule for **every**
producer the mechanism now reaches.

## Decision

### 1. The framing context is the feature's own accumulated record — and every producer already has it

A producer framing gate questions reads the feature's record from the runtime context it already
receives ([ADR 0152](0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md)
§1, as amended by [ADR 0196](0196-the-feature-brief-is-rendered-versioned-and-pinned-never-signed-never-blocking.md)
§3): the request and its kind, prior clarifying answers, the `dossier_learnings` ledger, the
Feature Brief, and the composed log of every resolved gate before this one. **No new context
mechanism is built and none is needed** — the record's delivery was U15's decision; this one
binds the producer to frame *from* it. A question must be answerable *from where the feature
actually stands*: it may build on a recorded answer, sharpen one, or challenge one — it may not
ignore one.

### 2. The purpose rule: a question is asked only when the answer changes what the producer produces

Before a producer emits a question, the test is the one the owner stated: **does the answer
change what this gate produces?** A question passes only if the producer cannot settle it from
its framing context (§1) or from the artifact inputs it already holds. Concretely, the prompt
rules every producing agent renders carry three tests, in the same rendered block as the tag
format ([ADR 0106](0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md)):

- **Settled?** If the feature's record (a prior answer, a learning, a resolved gate's decision)
  already answers it — do not ask; use the record, and cite it the way U13's `decisions_verified`
  rows do.
- **Inferable?** If the framing context or the artifact inputs answer it — do not ask; proceed
  and state the assumption where the artifact already records assumptions.
- **Purposeful?** Say what the answer changes. A question the producer cannot spend — one whose
  answer would not alter this gate's artifact — is not asked.

This is **prompt discipline backed by the structure already built**, deliberately: the structural
guards each catch one way of asking for the sake of it without any new machinery — the dedup
never re-asks an identical open question ([ADR 0197](0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md)
§4), every replay is pre-seeded with the answers of record ([ADR 0177](0177-the-level-1-gate-ratifies-the-repo-set-sibling-level-2-runs-share-one-dossier-scoped-answer-set-and-a-dropped-hand-off-is-withdrawn.md)
§3), every resolution lands in the brief the next producer reads ([ADR 0198](0198-a-gate-question-answer-replays-when-the-producer-can-re-run-and-appends-to-the-brief-when-it-cannot-and-auto-coverage-never-answers-a-question.md)
§2), and the gate fires only when the agent actually asks ([ADR 0108](0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md)
§4 — a producing run that needs nothing opens nothing).

### 3. No purpose classifier, no purpose field — the producer knows why it is asking

Whether a question passes §2's tests is judged **in the producing call itself** — the same call
that knows why it is asking, exactly as ADR 0108 rejected a second pass to route questions and
[ADR 0114](0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
§1 rejects a pass to summarize them. A structured "purpose" field on the question payload, or a
model-judged purpose filter at open time, would add a field to maintain or a model call to a
path that has none, to enforce a rule the producer is best placed to apply and the human is best
placed to reject: **a purposeless question that reaches a card is still caught — by the persona
who can see it changes nothing, and whose reject reason becomes the answer of record.**

## Rejected alternatives

- **A structured `purpose`/`blocks` field on every question**, validated at open. Rejected:
  it duplicates what the question text itself should carry (the human reading the card needs the
  question to say what it changes — prose does that), and a second field invites the two
  drifting; U13's `decisions_required` rows already show the "`— blocks: <why>`" pattern living
  in the line, not beside it.
- **A model-judged purpose filter at open time** (a cheap pass scoring each question before the
  gate opens). Rejected: a new model call on the open path — the exact second call ADR 0114 §1
  forbids — and a classifier's no is not accountability; the producer's own discipline plus the
  persona's reject is both.
- **Blocking question-open on the brief being present** (no brief → no questions). Rejected: a
  brief failure degrades to `brief_error` and must never gate the flow (ADR 0194 §2's fail-open
  rule); the framing context is the bundle's whole dossier half, of which the brief is one part.
- **Restating the rule as only a planning-prompt change.** Rejected: the mechanism now reaches
  every producing stage; a rule that lives only in `feature_planning.py` would need re-deriving
  at every future producer — it belongs to the mechanism, rendered into each producer's rules
  (ADR 0106).

## Consequences

- **The rendered prompt rules gain the three tests** (settled? inferable? purposeful?) and the
  framing instruction — rendered from the routing module's rules text, never hand-copied
  ([ADR 0106](0106-agent-behavioural-rules-are-authored-once-and-rendered-into-every-execution-path.md));
  `tasks/01` of spec phase-b/66 lands it.
- **Spec phase-b/66's Decisions Required gains row 10** (closed by this ADR) and a Verified
  Decision restating the enforcement split (prompt discipline + structural guards, no new
  machinery).
- **No code beyond the prompt text** — the structural guards this rule leans on are all built
  (dedup, pre-seeding, the brief appends, the bundle half).
- **Future producer specs inherit the rule for free** — a producer's question rules are the
  rendered block, so Session 3's QA agent gets the purpose tests without this ADR being re-read.
