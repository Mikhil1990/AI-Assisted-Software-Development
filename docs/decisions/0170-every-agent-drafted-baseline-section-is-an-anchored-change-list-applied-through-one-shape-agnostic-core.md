# 0170. Every agent-drafted baseline section is an anchored change list applied through one shape-agnostic core

**Status:** Accepted — extended by [ADR 0236](0236-a-brain-claim-is-checked-by-code-for-names-and-by-ai-citing-repo-docs-lines-for-where-and-how-flagged-signatures-return-on-the-next-understanding-run.md) §4 (2026-09-30: a signer's keep-as-a-plan or remove on a flagged claim is the one human edit of section text, applied through the change-list applier)
**Date:** 2026-09-19
**Stream:** `agent-context`
**Extends:** [ADR 0169](0169-baseline-section-12-is-drafted-as-an-anchored-change-list-applied-by-code.md)
— from arc42 **§12 only** to **every section an agent drafts**: §01, §03, §05, §11 and §12. Every
invariant of ADR 0169 holds unchanged for each of them.
**Keeps:** [ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
(the input gate and digest), [ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
§2 (content-hash version bump), [ADR 0034](0034-the-baseline-is-derived-current-state-not-an-ideal-reference.md)
(every change evidenced by the input document), [ADR 0136](0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md)
(§10 has no agent producer; a truthful absence beats drafted filler), [ADR 0076](0076-vision-sections-are-baseline-sections-rows-authored-not-derived.md) §1.

## Context

ADR 0169 anchored §12 and it held on prod: on 2026-09-19 §12 returned 38 kept / 0 dropped / 2 added,
where the whole-regeneration run before it had kept 18 of 32 terms. On the same trigger §01 and §03,
still drafted from scratch, rewrote themselves wholesale (+22/−20 lines in §01)
(`proddb-review-2026-09-19-report.md`). Nothing in the pipeline could tell "this paragraph is no
longer true" apart from "the model phrased it differently this time", and each rewrite staled the
section's signature.

ADR 0169 left §01's conversion until §12 had proven the pattern in prod. It has.

## Decision

**1. Every agent-drafted section is planned as a change list against its stored text, and code
applies the list.** §01, §03, §05 and §11 join §12. The planner prompt carries the stored section as
`{{PRIOR_SECTION}}` (or `(none — first draft)`) and returns `{"ops": [...], "realized_by": [...]}`.
Each section's existing rules carry over verbatim; only the output contract changes.

**2. One shape-agnostic core; each section declares a shape adapter.** The machinery ADR 0169 built
for §12 — structural validation of the list, the one grounded repair call, the rejection rules, the
"no effective op returns the stored text byte for byte" invariant, and the telemetry receipts — lives
in one core (`agent_core/baseline_ops.py`) with **no section-specific branch**. A section supplies only
an adapter: which op fields name the unit and its content, how its stored text is split into
addressable units, how two contents compare, how the changed units are written back, and which repair
prompt reshapes a malformed list. Two adapters exist:

- **Glossary** (§12) — ADR 0169's term-keyed table, unchanged: `term`/`definition`, repair prompt
  `baseline/12-repair`. §12's prompt and `prompt_version` do not change.
- **Prose** (§01, §03, §05, §11) — units are the section's `## ` (level-2) subsections, keyed by
  heading (trimmed, case ignored). Ops are `heading`/`body` and replace **a whole subsection body**;
  there is no partial-paragraph splicing. Untouched subsections are copied from the stored text byte
  for byte. Each section declares its **fixed heading set** (the headings its prompt already
  mandates): an `add` of any other heading and a `drop` of a required heading are rejected, so "these
  headings and nothing else" stays true. §05 is prose over its three roster headings — the cheapest
  shape that keeps application deterministic; a per-block unit would need a new stored layout.
  Repair prompt `baseline/prose-repair`.

The rejection rules are ADR 0169 §2's for every shape: a `drop` with no evidence, an `amend`/`drop` of
a unit the stored text does not have, and an `add`/`amend` carrying a backticked span that does not
appear exactly in the input document are each rejected, and the stored unit stays.

**3. The repair tier reuses `baseline_ops_repair`.** No new class-C key, no config change. Pass kinds
stay `baseline_draft:<section>` and `baseline_ops_repair:<section>`; every drafted section, including
§05, now writes its receipts to `model_pass_telemetry`.

**4. An unusable list writes nothing, for every section** (ADR 0169 §4): not the text, not the digest,
not the version. The next run retries. §05's roster derivation gains that rule too.

**5. The raw-prose fallback is deleted.** `_parse_derived` — which turned a malformed reply into the
section text — has no producer left and is removed. `BaselineDeriver.derive` **raises for a section
with no shape adapter**.

**6. This is the mandatory shape for any future section producer.** The sections with no producer
today (§02, §04, §06, §08, §09) stay empty — no draft, no row — until a drafting agent is built for
them. When one is, it declares an adapter (reusing the prose adapter with its heading set is the
default) and inherits the whole pipeline; it may not add a whole-section path. **§10 is excluded**: it
is authored only (`POST /api/baseline/sections`, stamped `authored:<email>`) and must not gain an
agent producer.

**7. The digest does not change.** Each section's `input_digest` is still computed from its input
document and `prompt_version` alone; the stored text feeds the applier, never the digest.

## Consequences

- `prompt_version` moves §01 6→7, §03 6→7, §05 2→3, §11 4→5. Each product's digest for those
  sections flips once, so the next understanding run makes one planner call per section. Because the
  planner is anchored, a product whose inputs did not change should get an empty or keep-only list:
  no version bump, no staled signature.
- A stored section with no `## ` heading (for example the legacy `{"prose": ...}` blob, unwrapped
  first) is planned as a first draft once.
- A single malformed backticked identifier now rejects a whole-subsection amend. That is deliberate —
  the verbatim-identifier rule outranks one run's edit; the stored subsection stays and the next run
  retries.
- Not verified at decision time: a live Nemotron repair of a prose list, and a prod re-run.
