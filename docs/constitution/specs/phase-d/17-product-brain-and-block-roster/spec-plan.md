# Spec Plan: The product brain — product-scoped baseline, block/seam roster, and the level-1 gate

**Unit:** D8 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md#d8--the-product-brain--agent-context--mode-a-structure-already-decided)

**Status:** `built` · 2026-09-06 · unit D8 · stream `agent-context` · all nine task files across five sessions (B1–B5), pytest 555 passed. [ADRs 0092–0095](../../../../decisions/0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md); structure settled 2026-09-05 in [the-product-brain.md](../../../../vision/the-product-brain.md) § *The structure*, now a built record. See [docs/status/phase-d-implementation-log.md](../../../../status/phase-d-implementation-log.md) for the session-by-session real signals.

---

## Start here

This unit creates a product‑scoped architecture baseline (one arc42 section per product) and a product‑wide block/seam roster. It adds a level‑1 decision gate at the front of the dossier flow, requiring a human to approve feature dispatch. The gate records predicted touches and stores a per‑repo hand‑off stamped with the §05 version. After execution, a callback counter and drift check compare predicted vs actual touches, providing a benchmark of planning accuracy. All of this replaces repo‑scoped baseline data with product‑level records and removes the old section‑correspondence edges.

  | Session | Task files | Migration |
  |---|---|---|
  | **B1** | `01` + `02` | `0040` |
  | **B2** | `03` + `04` | `0041` |
  | **B3** | `05` + `06` | `0042` |
  | **B4** | `07` alone | none |
  | **B5** | `08` + `09` | none |

| Task | Change-order step | Migration |
|---|---|---|
| [`01`](tasks/01-product-scope-lift.md) — lift `baseline_sections` to product scope | 1 | `0040` |
| [`02`](tasks/02-ontology-v2-repo-roles.md) — ontology v2: repo roles + per-repo build/test | *(ADR 0095 — prerequisite for the import)* | none |
| [`03`](tasks/03-roster-tables.md) — the four roster tables; retire `section_correspondence_edges` | 2 | `0041` |
| [`04`](tasks/04-first-import.md) — the ordered first import that populates the roster | 2 (populator) | none |
| [`05`](tasks/05-section-05-derivable.md) — §05 derivable + the persona vocabulary | 3 | none |
| [`06`](tasks/06-dossier-product-scope-and-touches.md) — re-scope dossiers, add `dossier_touches` | 4 | `0042` |
| [`07`](tasks/07-level-1-gate-and-handoff.md) — the level-1 gate and the version-stamped hand-off | 5 | none |
| [`08`](tasks/08-seam-change-approval.md) — the `seam_change` approval type | 6 | none |
| [`09`](tasks/09-callback-counter.md) — the callback counter and the drift check | 7 | none |

---

## Review Notes

Regressions that pass a naive reading of the Success Criteria. **Read these before reviewing, not at
review time.**

1. **A second staleness path is the most likely regression.** Roster staleness is supposed to be
   *free*: a block moves → §05's input document moves → the hash moves → the version bumps → D3's
   existing check fires. A diff that adds staleness logic for blocks, seams, or realizations has
   rebuilt what ADR 0092 §3 says it gets for nothing.
2. **A `status` or `version` column on a roster table defeats VD4** even if nothing reads it. Blocks
   and seams are never individually signed; a column that makes it *possible* is the beginning of the
   queue-that-only-fills.
3. **"No consumers" appearing anywhere for an `unknown` list is the headline defect.** Check every
   render path — API JSON, level-1 output, the hand-off document, the SPA — not just the one the test
   covers. Empty-list-means-none is the natural code and the wrong answer.
4. **Do not auto-match a joining repo's proposed blocks against existing ones**, however obvious the
   match looks. The import renders both lists and a human picks. A similarity heuristic here is a
   silent, unrecoverable merge.
5. **A sixth mandatory dossier gate breaks ADR 0094 §7 on day one.** `architect` is an *assignable
   slot*. If a diff touches `DOSSIER_GATE_SECTION`, `_maybe_open_closing_gate`, or the five gate
   types, it has misread VD6.
6. **A computed "this is breaking" verdict on a seam change violates VD17**, even as a hint or a
   default for the tick box. We do not hold the schema. A suggested default is a computed verdict with
   a softer name.
7. **The benchmark must not gate anything.** A threshold, a warning banner, a blocked dossier, or a
   "score too low" branch anywhere is ADR 0039's rejected governor.
8. **Do not let level 1 self-answer**, including via a "confidence" shortcut or an auto-approve for
   simple features. ADR 0094 §2 overruled exactly that, deliberately.
9. **The brain must never read another repo's file paths.** If level 1's implementation reaches into a
   repo's code index, it has become level 2 and lost the property that makes it cheap and auditable.
10. **Re-adding a section↔section link — even as a nullable column "for later" — needs a superseding
    ADR.** VD10 is a permanent subtraction with a stated cost, not an omission.
11. **A migration that silently resolves a two-ratified collision defeats VD7.** Failing the upgrade
    is the intended behaviour; "be helpful and pick one" discards a human signature.
12. **Ontology v1 must keep loading.** `product_ontology.v1.json` stays on disk and v1-pinned profiles
    must behave identically. A diff that deletes it or forces existing profiles to v2 has broken every
    org onboarded before this unit.
13. **The hand-off is a stored document, not a message.** If it is generated on read, the §05 version
    stamp means nothing and the callback count it underwrites is unfalsifiable.

## Success Criteria

- `agent_monitoring/migrations/versions/` contains exactly **three** new revisions (`0040`, `0041`,
  `0042`) at the end of this unit, chained from `0039_founder_links`, creating exactly **six** new
  tables (`product_blocks`, `product_seams`, `seam_consumers`, `block_realizations`,
  `dossier_touches`, `dossier_handoffs`) and dropping exactly one (`section_correspondence_edges`).
- `grep -rn "repo_connection_id" agent_monitoring/` returns **no** hit inside `baseline_sections` or
  `dossiers` store functions; `grep -rn "section_correspondence_edges" --include=*.py .` returns no
  hit outside `docs/` and the dropping migration.
- Two repo connections in one org, both onboarded, produce **one** set of `baseline_sections` rows —
  `SELECT COUNT(*) FROM baseline_sections WHERE product_id = ? AND arc42_section = '01'` returns `1`.
- A migration run against a fixture where one org has two connections with the same section, **both
  `ratified`**, exits **non-zero** and names the org, the section and both row ids. The same fixture
  with one ratified row migrates cleanly and keeps the ratified row.
- `agent_core.baseline_deriver.BASELINE_SECTIONS == ("01", "03", "12", "11", "10", "05")` (order
  immaterial), `agent_core/prompts/baseline/05/system.md` carries a `<!-- prompt_version: -->` marker,
  and deriving §05 twice from **identical** block/seam rows makes **zero** LLM calls the second time
  and leaves `version` unchanged.
- Adding one `product_blocks` row and re-deriving §05 bumps `baseline_sections.version` for `"05"`,
  and the **unmodified** `recompute_section_staleness` flags a ratification signed against the
  previous version — verified by re-running D3's existing test path, not a new mechanism.
- `"architect" in DOSSIER_PERSONAS` and `"architect" not in ALLOWED_ORG_PERSONAS`;
  `DOSSIER_GATE_SECTION` and `_maybe_open_closing_gate` are byte-identical to their pre-unit form
  (`git diff` shows no change); no persona containing `ux` exists anywhere in
  `agent_monitoring/api/_helpers.py`.
- `POST /api/baseline/sections/{id}/ratification` with `persona="nonsense"` returns `422`; with
  `persona="architect"` on section `"05"` returns `201`; with `persona="architect"` on section `"07"`
  returns `422` (the accountable persona there is `sre_ops`).
- An ontology **v2** profile with a `repositories` answer of two items where one item's
  `test_command` is missing reports that item as incomplete via `compute_completeness`; a **v1**-pinned
  profile's completeness result is byte-identical to today's.
- A level-1 pass over a product with a seam whose `seam_consumers.evidence == "unknown"` returns text
  containing `unknown` and **never** the string `no consumers`.
- A `seam_change` approval with the breaking box ticked produces one notification per consuming
  connection **before** the approval resolves; untick produces none.
- The benchmark endpoint returns callbacks-per-feature, the unknown-consumer sub-tally, and a
  predicted-vs-actual comparison, all computed at request time — `grep` finds no stored score column
  in any migration in this unit.
- `uv run pytest` passes at or above the recorded baseline after every task.

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
