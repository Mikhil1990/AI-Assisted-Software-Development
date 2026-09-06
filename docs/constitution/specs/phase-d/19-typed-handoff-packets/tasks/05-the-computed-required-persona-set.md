# Task 05 — Product Understanding computes the required persona set, over-inclusively

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D10 · **Governing ADR:** [0100](../../../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) §1/§2 · **Migration:** none

## ⚠️ Before you start

- **Session B2 (`tasks/03`+`04`) must be done first**, with its criteria verified.
- Read ADR 0100 **§1** (the inputs and the vocabulary) and **§2** (over-inclusive, and why), and
  [ADR 0094](../../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
  §1's over-inclusiveness paragraph, which this reuses rather than re-argues.
- Read the spec's **Review Notes 6 and 8**.
- Read, in the source: `agent_core/agents/product_understanding.py`, `DOSSIER_PERSONAS`
  (`agent_monitoring/api/_helpers.py:943`), the product-profile store (D6), `doc_mirror_files` (D7) and
  the repo profile (D9) — the three document inputs.
- **This task computes and returns. It applies nothing.** Ratification is `tasks/06`, and the
  separation is the point ([ADR 0100](../../../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)
  §3).
- Product Understanding stays **workload class A** under
  [ADR 0069](../../../../../decisions/0069-agent-llm-routing-is-per-workload-class-fireworks-serves-everything-but-code-generation.md).
  **No new agent key.**
- Record `uv run pytest` before your first edit.

## Steps

1. **A new output on `ProductUnderstandingContext`**: `required_personas` — a list of
   `{persona, reason, confidence_note}` — plus an `over_inclusive: bool` and a short note saying so when
   set.
2. **The inputs are documents, not code.** The feature description, the org's product profile, the
   mirrored docs and the repo profile. It reads **no** codebase map and **no** repo file path — a
   staffing call made from a diff is made far too late to staff anything (ADR 0100 rejected
   alternatives).
3. **The vocabulary is closed**: the existing `DOSSIER_PERSONAS`, plus `ux_designer`, plus the
   org-scoped `sre_ops` slot. A returned persona outside that set is dropped with a logged warning, not
   passed through.
4. **Over-inclusive when unsure.** When the evidence does not settle whether a persona is needed,
   include them, set `over_inclusive`, and say which ones were the marginal calls. An exact-but-wrong
   set is the failure mode.
5. **An empty set is a legal answer** and must be returned as one — a dependency bump may genuinely need
   nobody. It is `over_inclusive=False` and an explicit empty list, never `None`.
6. **The set is carried, not applied.** It rides in the level-1 dispatch payload that `tasks/06`
   ratifies. Nothing in this task opens, closes or changes any gate.
7. **Docs.** `docs/architecture/blocks/` — Product Understanding's block page gains the output;
   `map/04-data-contracts.md` gains the shape.

## Evaluation Criteria

- Given a fixture "bump a pinned dependency" description with a fixture product profile, the returned
  set is **empty** and `over_inclusive` is `False`. Show the actual returned object.
- Given a fixture ambiguous description (one that plausibly touches UI and billing), the returned set is
  a **superset** of the minimal correct answer for that fixture, and `over_inclusive` is `True` with the
  marginal personas named. Assert superset, not equality.
- A test stubs the code-index accessor and asserts **zero** calls during the computation — the pass
  reads documents only.
- A persona name outside the closed vocabulary, injected into the model's response, is dropped and
  logged; the returned set contains only legal values. Assert the warning is emitted.
- Nothing in this task opens a gate: `grep` for `create_approval` in the files touched returns no new
  call sites, and a test asserts the dossier's approval set is unchanged by running the computation.
- Product Understanding's agent key and workload class are unchanged — `grep` ADR 0069's config for a
  new key and find none.
- `uv run pytest` at or above the recorded baseline.

## Out of scope

Ratification, gate opening, gate re-ordering, `ux_designer` as an assignable persona — all `tasks/06`.
Any admission check — unit **D11**.

## Close the loop

Part of session **B3** with `tasks/06` — one dated entry covering both.
