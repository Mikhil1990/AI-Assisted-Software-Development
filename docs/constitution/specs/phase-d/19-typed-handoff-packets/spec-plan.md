# Spec Plan: Typed hand-off packets — the envelope, provenance, the derived yellow flag, and the computed persona set

**Unit:** D10 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)

**Status:** `built` · 2026-09-06 · unit D10 · tests 627 · stream `agent-context` · **all seven task files built and verified across four sessions** (B1: `01`+`02`, B2: `03`+`04`, B3: `05`+`06`, B4: `07`), one migration (`0044`) in the whole spec. [ADRs 0099](../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)-[0102](../../../../decisions/0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md); VD1-VD14. One `packets` table with a type discriminator, **folding D8's `dossier_handoffs` in and dropping it**; the `agent｜customer_upload｜absent` provenance triple; a **derived** yellow flag that blocks nothing; the **computed, over-inclusive persona set ratified at the existing level-1 gate** (every persona gate conditional, [ADR 0094](../../../../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md) §7's two-touchpoint cap *preserved*); and (`tasks/07`) `POST /api/packets/upload` + a **bounded class-C hosted shape-review pass** (`agent_core/packet_shape_review.py`, ADR 0083 shape, not a new agent) that returns `usable｜thin｜missing_fields` and **never signs**. Test baseline 604→627 passed. See [phase-d-implementation-log.md](../../../../status/phase-d-implementation-log.md).

---

## Start here

One hosted **packets** table provides every agent‑to‑agent hand‑off with a type, version, provenance, signer and addressee. This makes the modular boundary expressible and turns missing inputs into a derived *yellow* label instead of an untyped absence. The required persona set is no longer a fixed list; it is computed per feature and ratified by humans, allowing the set of needed personas to evolve automatically.

  | Session | Task files | Migration | Why these together |
  |---|---|---|---|
  | **B1** | `01` + `02` | one (expected `0044`) | The table is useless without the type registry that says what may go in it — one thought |
  | **B2** | `03` + `04` | none | Provenance is the input to the yellow computation; splitting them ships a flag with nothing to compute from |
  | **B3** | `05` + `06` | none | `06` ratifies exactly what `05` computes; either alone is half a decision |
  | **B4** | `07` | none | The upload path and its shape-review pass, end to end |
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

## Success Criteria



---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
