# Spec Plan: Typed hand-off packets — the envelope, provenance, the derived yellow flag, and the computed persona set

**Phase:** D — Product Surfaces (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** D10 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)
**Depends on:** [phase-d/17](../17-product-brain-and-block-roster/spec-plan.md) / D8 (**`dossier_handoffs` is folded into `packets` by `tasks/01`; the `level_1_decision` gate is extended by `tasks/06`** — this spec consumes both and never re-decides their shape) · [phase-d/13](../13-product-ontology-and-onboarding-interview/spec-plan.md) / D6 (`product_profiles`) · [phase-d/15](../15-documentation-mirror/spec-plan.md) / D7 (`doc_mirror_files` — an input to the persona-set computation) · [phase-d/11](../11-correspondence-edges/spec-plan.md) + [phase-d/12](../12-staleness-propagation/spec-plan.md) / D2+D3 (downstream staleness is *surfaced* by these, never re-solved here)
**Governing ADRs:** [0099](../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md) (the packet, the envelope, the types, provenance, yellow, the shape review) · [0100](../../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md) (the computed persona set and its ratification). **Read both in full before writing anything.**
**Status:** `built` · 2026-09-06 · unit D10 · tests 627 · stream `agent-context` · **all seven task files built and verified across four sessions** (B1: `01`+`02`, B2: `03`+`04`, B3: `05`+`06`, B4: `07`), one migration (`0044`) in the whole spec. [ADRs 0099](../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)-[0102](../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md); VD1-VD14. One `packets` table with a type discriminator, **folding D8's `dossier_handoffs` in and dropping it**; the `agent｜customer_upload｜absent` provenance triple; a **derived** yellow flag that blocks nothing; the **computed, over-inclusive persona set ratified at the existing level-1 gate** (every persona gate conditional, [ADR 0094](../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §7's two-touchpoint cap *preserved*); and (`tasks/07`) `POST /api/packets/upload` + a **bounded class-C hosted shape-review pass** (`agent_core/packet_shape_review.py`, ADR 0083 shape, not a new agent) that returns `usable｜thin｜missing_fields` and **never signs**. Test baseline 604→627 passed. See [phase-d-implementation-log.md](../../../../status/phase-d-implementation-log.md).

---

## Start here

- **What this delivers, in one sentence:** one hosted `packets` table that gives every agent-to-agent
  hand-off a type, a version, a provenance, a signer and an addressee — so the modular boundary
  ("here is the input we need from you") becomes expressible, a missing input becomes a *derived*
  yellow label rather than an untyped absence, and which personas a feature needs stops being a fixed
  list and becomes a computed, human-ratified set.
- **Read before writing anything:** [ADR 0099](../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
  and [ADR 0100](../../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)
  in full; this spec's **Review Notes**; the task file for the step you are on; and the last two
  entries of [status/agent-context.md](../../../../status/agent-context.md).
- **This is a four-session unit. Seven task files, grouped into four sessions** ([CLAUDE.md §2](../../../../../CLAUDE.md)
  permits a spec to group its task files, and this spec does):

  | Session | Task files | Migration | Why these together |
  |---|---|---|---|
  | **B1** | `01` + `02` | one (expected `0044`) | The table is useless without the type registry that says what may go in it — one thought |
  | **B2** | `03` + `04` | none | Provenance is the input to the yellow computation; splitting them ships a flag with nothing to compute from |
  | **B3** | `05` + `06` | none | `06` ratifies exactly what `05` computes; either alone is half a decision |
  | **B4** | `07` | none | The upload path and its shape-review pass, end to end |

  **The group is the session unit — do not take more than the group.** Two conditions bind every one:
  **at most one migration per session** (only B1 has one at all), and **each task file's Evaluation
  Criteria are verified in full before the next task in the group starts** — not batched to the end.
  `06` is the largest task in the unit because it re-orders a built path; if B3 plainly exceeds one
  sitting, split it at the `05`/`06` boundary and say so — never mid-task.

  **Nothing is dropped by grouping.** Every task file's Steps and **every** Evaluation Criterion are
  executed exactly as written. A grouped session writes **one** dated implementation-log entry naming
  both task files, their Steps, and both sets of criteria with their real signals
  ([ADR 0066](../../../../decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md)).
- **Test baseline:** record `uv run pytest` before the first edit. Expected **≥558 passed**
  (2026-09-06 `CLAUDE.md` §8 baseline, inherited and not re-measured in Mode A) — say so before
  starting if yours differs.
- **Out of scope, named so a task does not drift into it:** the admission check at any consuming agent
  (that is **D11** / [phase-d/20](../20-mandatory-packet-inputs/spec-plan.md) — this spec *stores and
  signs* packets and never *requires* one); the decision verbs and RICE scoring (that is **D12** /
  [phase-d/21](../21-decision-verbs-and-feature-scoring/spec-plan.md)); a `security`, go-live/ORR or
  marketing/CS packet type (cut deliberately, [ADR 0099](../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)
  §3); committing any packet into a customer's git; a poller or scheduler of any kind; cascading
  regeneration of downstream packets; changing `agent_monitoring/staleness.py`; re-deciding D8's
  level-1 dispatch computation, its over-inclusiveness, or its architect assignment.

### Task map, in dependency order

| Task | Delivers | Migration |
|---|---|---|
| [`01`](tasks/01-the-packets-table-and-the-folded-handoff.md) — the `packets` table, the envelope, the store functions, and `dossier_handoffs` migrated in and dropped | one (expected `0044`) |
| [`02`](tasks/02-the-type-registry-and-the-read-write-routes.md) — the six packet types with declared shapes, and the hosted read/write routes | none |
| [`03`](tasks/03-provenance-and-declaring-a-packet-absent.md) — the `agent｜customer_upload｜absent` triple, and the route that declares a required packet absent | none |
| [`04`](tasks/04-the-derived-yellow-flag.md) — yellow computed from provenance and shape review, never stored, never enforced | none |
| [`05`](tasks/05-the-computed-required-persona-set.md) — Product Understanding's over-inclusive persona-set output | none |
| [`06`](tasks/06-level-1-ratification-and-conditional-persona-gates.md) — ratification at the level-1 gate, `ux_designer`, and persona gates made conditional | none |
| [`07`](tasks/07-customer-upload-and-the-shape-review-pass.md) — customer upload and the bounded class-C shape-review pass | none |

---

## Verified Decisions

All closed 2026-09-06. **A task file states these; it never re-opens one.**

| # | Decision |
|---|---|
| **VD1** | Packets live in the **hosted database**. Not in the repo working tree, not committed to a customer's git. |
| **VD2** | **One `packets` table with a `type` discriminator**, not per-type tables — matching the four existing precedents (`approvals`, `dossier_handoffs`, `baseline_sections`, `product_roster`). |
| **VD3** | A packet **is not an approval row**. It sits beside one; an approval references it by `patch_data.packet_id`. Nothing about the `approvals` schema changes in this spec. |
| **VD4** | **`dossier_handoffs` is folded into `packets`** as type `repo_handoff`, its rows migrated and the table dropped. Its write-once rule and its §05 version stamp survive verbatim (the stamp becomes `signed_against`). Leaving the two tables side by side was considered and rejected. |
| **VD5** | The envelope is fixed by [ADR 0099](../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md) §1 and every type honours it. |
| **VD6** | The packet types are exactly six: `feature_intent`, `feature_spec`, `ux_intent`, `test_plan`, `repo_handoff`, `deployment_view`. **No `security`, go-live/ORR, or marketing/CS packet** — cut deliberately. |
| **VD7** | Provenance is the three-valued `producer` field — **`agent` / `customer_upload` / `absent`**. `absent` is a first-class declarable value, never a missing row. |
| **VD8** | **Yellow is derived, never stored.** Computed from the required set's provenance and shape-review verdicts. It **never blocks** a merge, a build or a deploy ([ADR 0039](../../../../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)). It propagates by derivation; it clears when the condition clears; there is no "clear yellow" action. |
| **VD9** | A customer-supplied packet arrives **by upload**, reviewed by a **bounded hosted LLM pass** returning exactly one of `usable｜thin｜missing_fields` plus a field list. **It informs; it never signs.** Only a human signature moves a packet to `signed` ([ADR 0035](../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)). |
| **VD10** | The shape reviewer is **workload class C** under [ADR 0069](../../../../decisions/0069-agent-llm-routing-is-per-workload-class-fireworks-serves-everything-but-code-generation.md) — structured output on a fail-closed path, temperature 0.0–0.2, grammar mode. It is a hosted pass, **not a new agent**, and never runs in a customer's execution runtime. |
| **VD11** | **The required persona set is computed per feature**, by Product Understanding, from the feature description plus the product profile, mirrored docs and repo profile. It is **over-inclusive** by construction ([ADR 0094](../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §1's shape). |
| **VD12** | The set is **ratified at the existing `level_1_decision` gate**, which already always opens and never self-answers. The signer may add or remove personas. **Persona gates open only on level-1 approval, and only for the ratified set** — so `feature_scope`/`feature_spec` move from opening at dossier creation to opening then. |
| **VD13** | **PM and UX are two separate personas held by two separate people**, not one gate with two signatures. `ux_designer` joins `DOSSIER_PERSONAS` and gets a `ux_intent` packet type. It gets **no** `ALLOWED_ORG_PERSONAS` slot, exactly as `architect` did. |
| **VD14** | Because every persona gate is now conditional on the ratified set, **[ADR 0094](../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §7's cap of two mandatory human touchpoints is preserved, not raised.** The two unconditional stops remain the level-1 decision and the close-time drift check. Adding `ux_designer` adds no sixth unconditional gate. |

---

## Review Notes

**Read these now, not at review time.** Each names a regression that passes a naive reading of the
success criteria.

1. **A `NULL` producer is not `absent`.** The whole point of VD7 is that "the customer declined this
   step" is *information*. A test that only checks "there is no packet row" will pass against an
   implementation that lost the distinction. Assert the three values are distinguishable and that
   `absent` is reachable through a route a human calls.
2. **Yellow must have no column.** The cheap branch is a `is_yellow` boolean maintained on write. If
   you find yourself writing a backfill, an "update yellow" call, or a reconciliation, you have taken
   it. Assert by `grep`: no stored yellow field exists in either backend.
3. **Yellow must not be readable as a gate.** A surface that shows yellow is fine; a code path that
   branches on yellow to refuse work is the ADR 0039 violation. Assert no caller of the yellow
   computation returns non-zero or raises on the strength of it.
4. **`repo_handoff` must stay write-once after the fold.** D8's `put_dossier_handoff` raises
   `ValueError` on a second write. The generic `packets` writer must not silently make that legal.
   A test that writes a second `repo_handoff` for the same `(dossier, connection)` and expects a
   raise is mandatory.
5. **The §05 version stamp must survive the migration byte-for-byte.** `section_05_version` becomes
   `signed_against`. A hand-off fetched after the migration must report the **original** version, not
   the current one. Fetch a pre-migration row post-migration and assert the value is unchanged.
6. **The persona-set computation must be over-inclusive, and testably so.** The naive implementation
   returns a confident minimal set. Give it an ambiguous description and assert the returned set is a
   **superset** of the minimal correct answer and that it flags itself over-inclusive.
7. **The computation must never self-apply.** There is no input, no confidence value and no
   configuration under which a persona gate opens without a resolved `level_1_decision`. Assert this
   across every branch — this is [ADR 0100](../../../../decisions/0100-the-required-persona-set-is-computed-per-feature-and-ratified-at-level-1.md)
   §3's whole reason for existing.
8. **An empty ratified set is legal and must work.** A dependency bump can legitimately require no
   personas. The naive implementation crashes, or quietly falls back to the old fixed five. Assert a
   dossier with an empty ratified set opens **zero** persona gates and still reaches close.
9. **Re-ordering `_open_dossier_scope_and_spec_gates` is a behavioural change to built, shipped code.**
   Existing tests assert those gates exist right after dossier creation. Those assertions are now
   wrong and must be *changed deliberately with the reason recorded*, never deleted to make a suite
   green.
10. **The shape review must not sign.** The tempting shortcut is auto-signing on a `usable` verdict.
    Assert that a `usable` verdict leaves the packet `draft` and that only a human call moves it to
    `signed`.
11. **Adding `ux_designer` must not add an org-level slot.** `architect` is the precedent: dossier
    vocabulary only, absent from `ALLOWED_ORG_PERSONAS`. Assert the org-persona list is unchanged.
12. **No cascade.** A superseded or recycled packet must not trigger regeneration of anything derived
    from it. That is D12's decision and it was decided *against* cascading; a helpful fan-out added
    here is a regression.
