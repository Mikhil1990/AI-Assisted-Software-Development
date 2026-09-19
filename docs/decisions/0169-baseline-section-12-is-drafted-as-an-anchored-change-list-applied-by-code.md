# 0169. Baseline §12 is drafted as an anchored change list that code applies

**Status:** Accepted
**Date:** 2026-09-19
**Stream:** `agent-context`
**Narrows:** [ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
— for arc42 **§12 only**, the gated pass no longer drafts the section text itself. It plans a list
of changes against the stored text, and plain code applies that list. The input gate, the digest,
the version bump and the staleness recompute are all unchanged.
**Extends:** the workload-class table of [ADR 0116](0116-the-workload-class-table-is-repinned-onto-live-fireworks-slugs-qwen3p7-plus-does-not-exist.md)
/ [ADR 0156](0156-reasoning-effort-joins-the-workload-class-table-measured-not-assumed.md) with one
class-C key, `baseline_ops_repair`.
**Keeps:** [ADR 0034](0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md) (derived
from evidence — every add, amend and drop still has to be evidenced by the input document),
[ADR 0135](0135-the-product-description-is-derived-from-product-scoped-stored-inputs-not-from-one-repositorys-clone.md)
(one product-scoped derivation path), [ADR 0132](0132-any-reply-the-provider-marks-as-cut-off-raises-at-the-client.md)
(a cut-off reply still raises at the client).

## Context

`BaselineDeriver.derive` drafts a section from the input document alone. The prompt never sees
the section as it is stored. The digest gate stops a redraw when nothing changed, but when the
digest does change, the whole section is written again from scratch.

On the hosted app on 2026-09-19 (`agent-cli proddb`, report `proddb-review-2026-09-19-report.md`),
a second repository joined a product. §12, the glossary, came back with 18 of its 32 terms, 14
dropped and 19 new ones. The `Follow-up` concept disappeared from every section. The corpus was
not the cause: the whole ~68 KB corpus fit the 200k budget. The model simply wrote a different
glossary. Nothing in the pipeline could tell "this term is no longer true" apart from "the model
did not happen to write it this time".

The user decided in the same review to keep whole-section derivation as the mechanism, with the
digest as the cost control, and to fix churn with a planner/editor split that uses the stored text
as an anchor. §12 comes first because it is a table keyed by term, which makes the edits mechanical.

## Decision

**1. §12's pass is a planner.** The prompt gets the stored table (`{{PRIOR_SECTION}}`, or
`(none — first draft)`) and returns
`{"ops": [{"op": "keep|add|amend|drop", "term", "definition", "evidence"}], "realized_by": [...]}`.
Today's §12 rules carry over unchanged (evidenced terms only, identifiers copied exactly,
product-level definitions). **A stored term the list does not mention is kept.** A `drop` must
name the input evidence that no longer supports the term. An `amend` replaces the definition
only. The client is the one §12 already used. `prompt_version` goes from 5 to 6.

**2. Code applies the list, not a model.** `baseline_deriver._apply_ops` matches terms after
trimming, removing `**` and backticks, and ignoring case. `keep` does nothing. `amend` rewrites
the definition cell and leaves the term cell alone. `add` appends rows in list order, and an
`add` of a term that already exists is treated as an `amend`. The planner's strings are written
byte for byte, and only `|` is escaped. **An op is rejected, and the stored row stays, when:** it
is a `drop` with no evidence; it is an `amend` or `drop` of a term the table does not have; or it
is an add or amend containing a `backticked` span that does not appear exactly in the input
document's strings. That last check is the applier's version of the verbatim-identifier rule.
**If no op takes effect, the stored text is returned byte for byte.** The content-hash upsert
(ADR 0047 §2) then refreshes the digest without bumping the version, so no signature goes stale.

**3. A cheap model only repairs, and only the shape.** If the planner's reply fails the
structural check, one call is made under the new class-C key `baseline_ops_repair`
(`accounts/fireworks/models/nemotron-lightning-3p5-30b-a3b`, temperature 0.2, max_tokens 8000).
It is resolved through `cli_config.load_config` and the `LLMClient` protocol like every other
key. Its prompt only reshapes the reply and never adds an op. The result is re-validated, and
every repaired op's term, definition and evidence must also appear in the original reply
(compared with whitespace normalised). With no credentials for the key, this tier is skipped.
ADR 0119 kept Nemotron out of class D because it writes worse prose for a human to ratify. This
key writes no prose. It returns an object the code checks against the original reply.

**4. If the list is still unusable, nothing is written.** The section keeps its stored text,
digest and version. The next understanding run tries again. The run carries on to §11. A warning
is logged, and an `unusable` telemetry row is written. Today's fallback, where the raw reply
becomes the section text, is **not** used for §12.

**5. Baseline passes join `model_pass_telemetry`.** No migration is needed: `pass_kind` is free
text by design (migration `0036`). `_derive_one` writes one row per model call.
`baseline_draft:<section>` covers every section it drafts (01/03/11/12), with disposition
`drafted` for the whole-section path and `applied` / `repaired` / `unusable` for §12. For the
repair call it writes `baseline_ops_repair:12`, with `repaired` / `rejected`. A failed write is
logged and swallowed. This also makes the suspected double draft of 2026-09-19 (§01/03/12 moving
v8→v10 in one run) countable. It does not fix it.

**6. The digest does not change.** §12's `input_digest` is still computed from the same input
document. The stored text feeds the applier, not the digest. Adding a repository still flips the
gate and causes exactly one planner call.

## Consequences

- The version bump from 5 to 6 changes every product's §12 digest once, so the next understanding
  run of each product makes one planner call for §12. Because the draft is anchored, a product
  whose inputs did not change should see an empty or keep-only list and no version bump.
- A stored §12 that does not parse as a table (for example the legacy `{"prose": ...}` storage
  shape, which is unwrapped first) is treated as empty. That one redraft behaves like a first draft.
- §01, §03, §05 and §11 keep whole-section drafting. Moving §01 over (paragraph-level ops) waits
  until §12 has shown the pattern works in prod. It is not part of this decision.
- Not verified at decision time: a live Fireworks planner call, a live Nemotron repair, and a
  prod re-run that brings `Follow-up` back.
