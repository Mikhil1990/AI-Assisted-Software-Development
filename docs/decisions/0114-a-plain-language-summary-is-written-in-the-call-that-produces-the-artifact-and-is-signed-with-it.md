# 0114. A plain-language summary is written in the call that produces the artifact and is signed with it; agent-proposed options exist only where the agent is asking, or was choosing

**Status:** Accepted — decided 2026-09-12 (Mode A, unit **A7**). Spec
[phase-3/07](../constitution/specs/phase-3/07-plain-language-layer-and-agent-proposed-options/spec-plan.md) (built
2026-09-12; its own Status line is the home for build state).
**Date:** 2026-09-12
**Builds on:** [ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
(§4 one card for every viewer, §7 which named this unit and fixed its two constraints),
[ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md) (the hosted app never
executes), [ADR 0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md) (one shell,
the same content and defaults for every member), [ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
§1/§3 (the frozen envelope and the six frozen types), [ADR 0102](0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
§2 (recycle re-runs the producer from the reason; only `feature_spec` / `test_plan` /
`deployment_view` regenerate), [ADR 0108](0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md)
§3 (the answers payload, and the 422 when it is missing),
[ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md) §2
(the input gate on baseline drafting), [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
(only humans ratify).
**Scopes:** unit **A7**.

## Context

[ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
made every sign control show its artifact, and named two things it deliberately did not decide: a
plain-language layer on what personas read, and agent-proposed options alongside it. It fixed two
constraints for whoever decided them — no rendering path or default may vary by the viewer's persona
(§4), and anything shown must be produced runtime-side by the producing agent in the same call that
produces the artifact, because the hosted app never executes (§7,
[ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md)).

The unit catalog recommended starting with the three recyclable packet types, on the reasoning that
they already have a human signer and a regeneration path. **Read against the code on 2026-09-12, that
set does not survive the second constraint**, because the three types are not produced the same way:

| Packet | What writes the payload | An LLM call to extend? |
|---|---|---|
| `feature_spec` | Feature Planning, one class-A call. Only `spec_markdown` is model-written — `summary` is the first line of the request (`agent_core/cli/plan_build.py:116`) and `acceptance_criteria` is always `[]` (`plan_build.py:420`) | **Yes** |
| `test_plan` | `_derive_test_cases_from_patch` — a regex over the added lines of the diff (`plan_build.py:75`) | **None.** No model call touches it |
| `deployment_view` | The deterministic read-only inventory (`agent_core/cli/infra.py:143`). A class-B narration call already runs in the same command (`infra.py:96`) and its prose is stored on `audit_reports.narrative`, never on the packet | **Yes, already made** |

So the constraint decides the scope: one type gains a field from a call it already makes, one gains a
field from prose that is already written and merely discarded, and one cannot have the field at all
without adding the separate summarization pass ADR 0113 §7 forbids.

The same reading applies to options. A producing agent recommending approval of its own artifact
carries no information for the reviewer. Two things it emits do: a question it is genuinely asking,
and the alternatives it actually rejected while choosing.

## Decision

### 1. The plain-language summary is a payload field, written in the same call, and it is signed

The summary is an **optional field in `payload_json`**, not a wrapper and not a new column: the
[ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
§1 envelope is frozen, and `spec_markdown` is already precedent for a payload key beyond the declared
`required_fields`/`optional_fields`.

Because a signature attaches to the packet row, a field in the payload **is signed by construction**,
and that is the intended reading, not an accident of storage: **a signer attests that the
plain-language text faithfully represents the detail beneath it.** The alternative — an unsigned
paraphrase sitting above signed detail — would need a column outside `payload_json`, which is the
envelope change this decision refuses, and it would put the sentence a busy reader actually reads
outside the thing they signed.

**ADR 0113 §2 is unchanged.** Nothing is re-derived, summarised or reformatted between the artifact
and the reader. The summary is part of the artifact when it is stored, or it does not exist.

### 2. The first artifacts are `feature_spec` and `deployment_view`; `test_plan` carries none

- **`feature_spec`** gains the summary from Feature Planning's own call, as a new output heading.
- **`deployment_view`** gains it from the Infrastructure narration that already runs in the same
  command — the prose exists and is thrown away as far as the packet is concerned. **No new call, and
  no prompt change to that agent.**
- **`test_plan` gains nothing.** There is no call to extend, and adding one is the separate pass §7 of
  [ADR 0113](0113-every-approval-card-shows-the-artifact-it-asks-a-person-to-sign-rendering-never-changes-what-is-signed.md)
  rejects. This is a consequence of the constraint, not an oversight, and a later unit that wants it
  is changing this decision — most likely by having Feature Build's own class-E call emit it.

**The narration is fail-open** (no credentials, or a failed call, leaves it absent), so the field is
optional on `deployment_view` and its absence is **said plainly on the card, never hidden** —
[ADR 0110](0110-the-ui-review-gate-shows-the-change-not-the-file-paths-capture-is-runtime-side-attached-and-best-effort.md)
§3's asymmetry as ADR 0113 §1 applies it: whether a gate opens is fail-closed, what a card shows is
fail-open and visible.

### 3. One layout for every viewer, and no per-viewer control

The summary leads, the full detail renders beneath it **uncollapsed**, and the raw payload stays
behind the disclosure S7 already built. There is **no toggle, no preference and no remembered
layout** — not per persona (ADR 0113 §4 already forbids that) and not per individual, which §4 left
open to this unit.

Two reasons, and the first is the binding one:

- **A toggle cannot do anything worth having.** ADR 0113 §1 says a sign control never renders without
  the artifact it signs, so a control may not collapse the detail away. What remains is reordering,
  which is not worth a stored preference.
- **What the signer saw stays reconstructable from the packet alone.** A per-viewer layout kept in a
  browser makes "what was in front of them when they signed" unanswerable, which is the opposite of
  what a signature record is for.

### 4. Options exist in exactly two places, and neither is "the agent recommends its own artifact"

**(a) Answer options on a `planning_question`.** Feature Planning may offer a small set of likely
answers with a question it is already asking, in the same call
([ADR 0108](0108-a-clarifying-question-is-a-routed-approval-and-the-answer-re-invokes-planning.md)
§1's Format A). It may mark **one** as its recommendation, and **may never preselect it**: the answer
box starts empty and ADR 0108 §3's 422 on approving with no answers stays exactly as strict, so a
human still answers. A marked option is the waiter saying the fish is good; a preselected one is the
fish arriving unordered.

**(b) The alternatives a producer rejected while choosing, offered as one-click recycle reasons.**
Feature Planning emits what it seriously considered and did not choose, with why not, in the same
call. On the card each is a control that **fills the reason box and never submits it** —
[ADR 0102](0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)'s
consequence that a recycle costs a model call and must stay a deliberate verb is unchanged.

This applies to **`feature_spec` only**. A `deployment_view` is an inventory of what exists — it chose
nothing, so it has no alternatives — and `test_plan` has no call. Neither the broad reading (every
artifact carries the agent's recommended option) nor the narrow one (options only on recycle) is
adopted literally.

### 5. Baseline sections get no summary layer

[ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)'s
`BaselineDeriver` is **not** the home for section summaries, and no other pass is either. Section text
is already the prose a persona signs. Adding a summary — even in the same call — is a prompt change,
which bumps `prompt_version`, which moves every section's `input_digest`, which re-drafts every
section in every org; run-to-run variation then bumps `version`, and D3 marks every ratified signature
stale at once. That is precisely the churn
[ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
§2 and ADR 0048 §2's input gate exist to prevent. Storing the summary outside the hashed `text` to
dodge it would leave it unsigned, against §1.

### 6. What this does not decide, named so it is not read as decided

- **The per-resource cloud plan and anything about `ChangeProposal`'s shape** — unit **R18**, where
  ADR 0113 §7 put it. The `cloud_change` proposal is class-C structured output on a fail-closed path;
  giving it a prose layer is R18's decision, made with its shape.
- **The native execution path.** The native `feature-planning` skill writes `spec.md`/`task.md` and
  creates no packet — `feature_spec` packets come only from headless `plan` / `level-2`. Nothing here
  reaches it, and nothing here is reachable *only* through one vendor's plugin either
  ([ADR 0031](0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md) is not
  engaged).
- **A seventh packet type**, or any change to the six
  ([ADR 0099](0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
  §3). `verify_packet_wiring()` is untouched; only two `optional_fields` tuples change.
- **Whether a summary is ever auto-checked against its detail.** Nothing verifies the faithfulness
  §1 makes the signer responsible for. A model grading another model's summary on a signing path is
  [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) with extra steps.

## Rejected alternatives

- **All three recyclable packet types, per the catalog's recommendation.** Rejected on evidence:
  `test_plan` has no LLM call behind it, so including it means adding one — ADR 0113 §7's forbidden
  separate pass wearing the producing agent's name.
- **An unsigned summary beside a signed payload.** Rejected — §1. It needs the frozen envelope to
  change, and it puts the sentence people actually read outside the signature.
- **A wrapper object around the payload.** Rejected: ADR 0099 §1 froze the envelope, and every
  consumer of `payload_json` would need to learn the wrapper.
- **A per-viewer "summary / detail" toggle.** Rejected — §3. It may not hide the detail (ADR 0113 §1),
  so it buys reordering, and it costs the ability to say what the signer saw.
- **Persona-keyed layouts.** Already rejected by ADR 0113 §4 / ADR 0037; not re-opened here.
- **Every artifact carries the producing agent's recommended option** (the broad reading). Rejected:
  a producer recommending approval of its own output tells the reviewer nothing and dresses a
  self-assessment as advice.
- **Options only on recycle** (the narrow reading). Rejected as too narrow: it misses the one place
  the agent is genuinely asking a human to choose, which is the question it already asks.
- **Preselecting the agent's recommended answer.** Rejected: it turns ADR 0108 §3's 422 into a
  formality — a reviewer could resolve a question gate without ever composing an answer, which is the
  "lost run" that 422 exists to prevent.
- **Summaries on baseline sections via the `BaselineDeriver`.** Rejected — §5.
- **A hosted summarization pass over stored artifacts.** Rejected: ADR 0015 and ADR 0113 §7, and it
  would produce exactly the unsigned paraphrase §1 refuses.

## Consequences

- **No migration, no new route, no new packet type, no new agent, and no new LLM call anywhere.**
  A task in this unit that reaches for any of them has found a gap in this ADR's premise and stops.
- **Two prompts change, both K9 and both Feature Planning's**: its Format B output gains a
  plain-language heading and an alternatives heading, and its Format A output gains optional answer
  options. `effective_prompt_hash` moves; the parser's existing `spec_plan`/`task_file` extraction
  must stay byte-identical for a response that carries none of the new headings.
  **Infrastructure's prompt is not edited** — its narration already exists and is only attached.
- **`PACKET_TYPES` gains `optional_fields` entries** on `feature_spec` and `deployment_view`. That is
  also what is published to a customer producing the document themselves, and what
  `packet_shape_review` reviews an upload against — optional, so an upload without them is unaffected.
- **`planning_question` `patch_data.questions[]` gains an optional `options` key.** ADR 0108's payload
  and its 422 are otherwise unchanged, and `recycle` stays refused on that gate.
- **S7's `PacketContents` is where the layout lands** (`FIELD_MAP` ordering), and `DecisionActions`
  gains a way to fill its reason box from a suggestion. Both the Inbox `feature_spec_build` card and
  the dossier section-03 gate show a `feature_spec`, so both get the alternatives.
- **`docs/product/approval-model.md`'s `planning_question` row and `map/04-data-contracts.md`'s packet
  payload and `planning_question` sections change**, and the unit catalog's A7 entry stops being five
  open decisions.
