# 0200. The test plan is drafted by a seventh agent — the QE agent — never by a regex; the agents own their artifacts

**Status:** Accepted — decided 2026-09-23 (Mode A, unit **U17**, stream `agent-context`). Spec
[phase-b/67](../constitution/specs/phase-b/67-the-qe-agent-drafts-the-test-plan/spec-plan.md)
(decisions closed 2026-09-23; ready to schedule).
**Date:** 2026-09-23
**Builds on:** [ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
§3 (the frozen six-type envelope — this decision widens no type and adds none),
[ADR 0103](0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md)
§4 VD8/VD9 (`test_plan` drafts at the build self-check, admits only at the QA merge gate, human
signature only), [ADR 0102](0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
§2 (recycle re-runs the producer — the re-run target is decided here, deliberately),
[ADR 0114](0114-a-plain-language-summary-is-written-in-the-call-that-produces-the-artifact-and-is-signed-with-it.md)
§1–§2 (the summary is written in the producing call and signed with it; §2 explicitly predicted
this decision for `test_plan`), [ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
§4 (one card for every viewer), [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md)
(the call runs runtime-side in the build job/worker), [ADR 0094](0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
(no call where a deterministic one suffices — this decision adds one exactly where reasoning is
missing and nowhere else), [ADR 0118](0118-class-d-drafts-on-nemotron-lightning-a-weaker-model-is-acceptable-where-a-human-ratifies.md)
(a weaker drafting model is acceptable where a human ratifies),
[ADR 0194](0194-the-feature-brief-is-one-living-dossier-scoped-document-drafted-in-the-persona-passs-own-call-and-stored-as-one-json-column-on-dossiers.md)/[0195](0195-the-feature-brief-accumulates-by-same-call-appends-and-read-time-composition-it-joins-the-u12-and-u13-ledgers-never-duplicates-them.md)
(the Feature Brief and its same-call append — the QE run's join point),
[ADR 0197](0197-the-gate-question-is-planning_question-widened-in-place-a-per-gate-persona-routing-table-with-per-question-kind-tags-and-one-vocabulary-home.md)/[0199](0199-a-gate-question-is-purposeful-and-framed-in-the-features-own-record-never-asked-for-its-own-sake.md)
(questions the QE agent asks flow through the existing gate-question mechanism).
**Scopes:** unit **U17**.

## Context

Every persona gate is supposed to be owned by the agent that produces its artifact. One gate breaks
that claim. The `test_plan` packet declares `producer_persona_or_agent="qa_test_owner"`
(`agent_monitoring/packet_types.py:121`), but its `cases` are derived by
`_derive_test_cases_from_patch` — a regex over the added lines of the build's diff
(`agent_core/cli/plan_build.py:77`), called from Feature Build's self-check block
(`cmd_build`, :901–950). No model call touches it — ADR 0114's own producer table records exactly
that, and that row is why `test_plan` was scoped out of the plain-language-summary layer. So the
`test_coverage` gate (`DOSSIER_GATE_SECTION["test_coverage"]="10"`, carrying Feature Build's
test-run evidence via `_test_coverage_build_evidence`, `agent_monitoring/api/_helpers.py:4169`)
asks a human to sign a test plan **no agent ever reasoned about**: derived by pattern match, with
no coverage notes of substance and no plain-language summary. Worse, the `qa_test_owner` is a
covered-auto persona ([ADR 0053](0053-persona-auto-coverage-is-a-standing-admin-delegation-attributed-to-the-admin.md))
— so an auto-delegated job can approve a regex-derived plan. Nobody — agent or human — ever thought
about the tests.

The owner's requirement, stated 2026-09-23: **the agents own their artifacts.** Where a gate's
artifact needs reasoning, the agent roster — not bespoke code, not a regex — produces it. QA is the
known gap; this unit closes it.

The owner also decided the central question in the same breath, before this session opened: **it is
a new, seventh agent.** This ADR records that decision with the justification it asked for, and the
rejected alternative.

Reconciliation with the vision catalog (checked before naming anything): `docs/vision/components/`
names **no QA/testing agent** — the closest is a deferred "Test author — unit, integration, and
contract tests" bullet on `feature-build-agent.md`, which describes *writing* tests, not *reasoning
about test adequacy*, and which that page itself leaves unchecked. There is no existing name to
build toward and no competing invention in naming a new one. The name is **QE agent** (module
`agent_core/agents/qa_engineering.py`, class `QeAgent`) — matching the roster's naming style; the
**persona stays `qa_test_owner`** (the gates, routing tables, roster and stored data keep their
vocabulary; no rename migration).

## Decision

### 1. A seventh agent class joins the roster; it drafts, it never executes

`agent_core/agents/` gains `qa_engineering.py` — class `QeAgent(BaseAgent)`, on the same `LLMClient`
protocol seam as every other agent (ADR 0006's seam rule; provider and model remain config-only).
The registry discovers it automatically (`registry.py` walks the directory — no curated list
changes except its HITL row, if one is ever warranted; today none is: the QE agent opens no gate of
its own). A matching prompt directory follows the `agent_core/prompts/<agent>` convention, with its
behavioural rules authored once and rendered (ADR 0106).

Its output is **the existing `test_plan` packet type — nothing else.** The envelope is frozen at six
types (ADR 0099 §3, ADR 0103 §7); the QE agent replaces the regex as the producer of the same shape.
The packet's `cases` list is the kept shape contract; only how the content is derived changes.

It is a **drafting-only** agent (the owner's ruling, this session): it reasons about test adequacy
and drafts the plan. It never executes tests, never proposes commands that execute, and never
resolves its own gate — test-run evidence stays where it is today (the build's own self-check,
carried by `_test_coverage_build_evidence`), the hosted app never executes (ADR 0015), and the
`test_coverage` gate's owner chain is unchanged (ADR 0151 §1 — one owner per gate: the human
`qa_test_owner` or their admin substitute).

**Why a seventh agent and not an extension of an existing one** — the justification the owner asked
for, against the six-agent closed loop:

- **Feature Planning** already reads the spec, but it runs at plan time — before any diff exists,
  which is the single most informative input a test plan has. Extending it would mean a second
  planning round after every build, or a plan drafted blind of the code.
- **Product Understanding** reads the codebase map — product-scoped and feature-blind. A test plan
  is feature-scoped; the map cannot produce one.
- **Feature Build** is the producer of the code under test. Its self-check is exactly the pattern
  that produced the regex: the builder marking its own homework. ADR 0114 §2 guessed the summary
  "most likely by having Feature Build's own class-E call emit it" — that guess predates this unit's
  framing, and this decision narrows it on purpose: the artifact's owner is the agent whose sole
  job is test adequacy, not the agent whose incentive is to declare its own tests sufficient.
  Separation of the drafter from the builder is the whole point of the human gate that follows.
- A **standalone QA pass** as an eighth step between build and merge gate is rejected with the
  extension options: it seats a new producer call site, a new job boundary and a new "what runs
  when" question between two existing steps, for no reasoning gain — the reasoning needs the diff,
  and the diff is already in hand at the self-check.

The six-agent closed loop is not broken by a seventh member; it is completed by one. The loop's
claim — every gate's artifact has an owning agent — is false today for exactly one gate, and the
roster is the mechanism that makes it true. The vision catalog's ~20-agent end-state has room for
this member; nothing in it names a competitor.

### 2. What the drafting call reads, and what it writes

One **class-D** call ([ADR 0118](0118-class-d-drafts-on-nemotron-lightning-a-weaker-model-is-acceptable-where-a-human-ratifies.md)
— a weaker model is acceptable where a human ratifies, and the human always ratifies here),
running runtime-side inside the build job (ADR 0015), with these inputs:

| Input | Source | Why |
|---|---|---|
| The feature spec packet payload | the admitted `feature_spec` the build already admits at Step 0 | the cases must name the spec section each tests |
| The build's diff | `result.patch`, already in hand at the call site | what was actually built and tested |
| The Feature Brief | the dossier's stored brief + composed log (U15/ADR 0196 §3's read path) | what was decided about scope and coverage along the way |
| The repo's existing test layout | a deterministic, LLM-free listing of test files/dirs (the same shape of read `context` already does) | cases should extend the repo's own conventions, not invent a parallel style |

The token cost is named and accepted: the diff dominates; the spec payload and brief are bounded by
their existing budgets; the test layout is a listing, not file contents. One call, no per-case calls,
no summarization pass (ADR 0114 §1's economy rule — this is the call that was missing, not a new
layer).

It writes, in the same call (ADR 0114 §1's binding rule — production and summary are one act):

- **`cases`** — the kept shape; **every case names the spec section or acceptance criterion it
  tests.** A case that cannot name what it tests is not a test plan, it is the regex again.
- **`coverage_notes`** — real content for the first time: what is covered, what is deliberately not,
  and what the human signing should look at. The placeholder sentence the regex wrote
  ("Drafted by Feature Build's self-check…") dies with the regex.
- **`plain_summary`** — added to `optional_fields` per the ADR 0114 payload-key precedent (the same
  widening `spec_markdown` took). ADR 0114 §2's "test_plan gains nothing" was an explicit
  consequence of there being no call to extend; there now is, and this decision amends that row by
  name. The signer attests the summary faithfully represents the detail — the qa_test_owner finally
  gets the one-paragraph read the other two recyclable types have had since A7.

### 3. Where it runs, and the recycle consequence — decided deliberately

The QE call replaces the regex **at the same call site**: Feature Build's self-check block in
`cmd_build` (`plan_build.py:901–950`), behind the same conditions (`qa_ratified and result.patch`),
with the same skip-if-exists guard and the same stash. `producer_call_site` in the packet registry
is unchanged (`agent_core.cli.plan_build.cmd_build`) — the *call site* is where the call happens,
and the producer identity carried on the packet becomes `producer="agent"`, `produced_by="qe"`.

The recycle consequence is accepted, not discovered: ADR 0102 §2 makes `test_plan` recyclable and
makes the producer the re-run target. Today the stash replays `agent-cli build` (`_recycle_action:
"build"`, `_recycle_argv` stashed on every draft). That argv is **unchanged** — the replay re-runs
the build, and the build's self-check now re-runs the QE draft. The recycle target is therefore the
QE drafting step by construction, with zero new recycle machinery. A recycled reason reaches the QE
agent the same way a build reason reaches Feature Build: through the task-file text the replay
carries.

## Rejected alternatives

- **Extend Feature Planning** — no diff in hand at plan time; a post-build planning round is a
  second loop, not an extension.
- **Extend Product Understanding** — product-scoped, feature-blind; structurally cannot own a
  feature's test plan.
- **Keep Feature Build as producer, widen its prompt** — the builder owning the test-adequacy
  artifact is the self-check pattern that produced the regex; the human gate exists because the
  builder is not the owner of that judgment.
- **A standalone QA pass between build and merge gate** — a new producer call site, job boundary
  and step for no reasoning gain; the diff is already in hand at the self-check.
- **Keep the regex as a fallback when the model call fails** — see
  [ADR 0201](0201-a-failed-qe-derivation-fails-open-with-a-visible-marker-and-auto-coverage-never-approves-a-model-drafted-test-plan.md)
  §1, which makes this the named wrong answer: a silent regex fallback launders unreasoned output
  back in behind an agent label.
- **A seventh packet type for a "richer" QA artifact** — ADR 0099 §3's envelope is frozen; the
  existing shape carries real content once something reasons into it.

## Consequences

- `agent_core/agents/` has seven members; `registry.py` picks the module up by existing; the
  six-agent statements in CLAUDE.md §8 and `docs/architecture/blocks/` gain a row when the build
  lands (the map's reconcile set moves with the build, per this repo's Mode A convention).
- `_derive_test_cases_from_patch` is **deleted** in the build — never kept behind a flag, never a
  fallback branch in any task file.
- The `test_plan` row in ADR 0114 §2's table is amended by this ADR: the type now has a producing
  model call, a real summary, and real coverage notes.
- The gate-question routing row for the QE producer — the row phase-b/66 parked "for Session 3" —
  lands with the build (one row in `GATE_QUESTION_ROUTING`, `test_adequacy` → `qa_test_owner`,
  ADR 0197's mechanism unchanged).
- The QE run appends to the Feature Brief in the same call (ADR 0195's same-call contract) — what
  the plan decided about coverage and what it asks. Never a second ledger (ADR 0066).
- The failure contract and the auto-coverage interaction are
  [ADR 0201](0201-a-failed-qe-derivation-fails-open-with-a-visible-marker-and-auto-coverage-never-approves-a-model-drafted-test-plan.md)'s
  subject — decided in the same session, recorded separately because they amend ADRs 0053 and 0183
  by name.
