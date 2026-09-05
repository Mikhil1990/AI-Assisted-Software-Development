# Task 05 — §05 derivable from the roster, and the persona vocabulary

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D8 · **Governing ADR:** [0092](../../../../../decisions/0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md) §4/§5 · **Migration:** none

## ⚠️ Before you start

- Read ADR 0092 **§4** (§05's prose is generated *from* the rows, through the **unmodified** ADR 0048
  input gate) and **§5** (the persona answer, in full — it says what is added *and* four things that
  are not). Read [ADR 0048](../../../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
  §1/§2 for the gate you are extending by one section.
- **Tasks 01 and 03 must be done first.** `tasks/04` should be done too — without roster rows there is
  nothing to derive from, though the deriver itself is testable against fixture rows.
- Record `uv run pytest` before your first edit. Expected **≥558 passed**.
- Read: `agent_core/baseline_deriver.py` in full — `BASELINE_SECTIONS`, `PRODUCED_BY`,
  `assemble_input_document`, `compute_input_digest`, `load_section_prompt` and the
  `<!-- prompt_version: N -->` marker; one existing prompt pair (`agent_core/prompts/baseline/01/`);
  `agent_monitoring/api/_helpers.py` — `DOSSIER_PERSONAS`, `DOSSIER_GATE_SECTION`,
  `_maybe_open_closing_gate`, `_require_section_ratification_approver`, `ALLOWED_ORG_PERSONAS`;
  `api/_app.py::api_open_section_ratification`; and
  [spec-ontology.md](../../../../../vision/spec-ontology.md) § *Section ownership* (the table
  `SECTION_ACCOUNTABLE_PERSONA` is transcribed from).
- **Four things this task must NOT do** (ADR 0092 §5): add a sixth dossier gate; add `architect` to
  `ALLOWED_ORG_PERSONAS`; add any UX persona; change who may resolve a `section_ratification` gate.
  The permission model stays exactly as D1 built it and D4 narrowed it — self-service for every
  persona except `sre_ops`.

## Steps

1. **`"05"` joins `BASELINE_SECTIONS`**, with `PRODUCED_BY["05"] = "baseline-deriver:product-roster"`.
2. **`agent_core/prompts/baseline/05/system.md` + `user.md`**, in the shape the five existing prompt
   pairs use, with a `<!-- prompt_version: 1 -->` marker on the first non-blank line of `system.md`.
   The system prompt must state that the prose describes the blocks and seams **given to it** and may
   not invent, rename or omit one, and that a seam with unknown consumers is described as having
   **unknown consumers requiring a human check**, never as having none.
3. **The input document for `"05"` is the roster.** Extend `assemble_input_document` with a `"05"`
   branch producing a canonical dict of: every `product_blocks` row (`block_key`, `name`, `purpose`,
   `kind`, `owner_persona`), every `product_seams` row with its `seam_consumers` (including each
   consumer's `evidence`), and every `block_realizations` row. Deterministically ordered by key — an
   unordered dict makes the digest unstable and defeats the gate.
4. **The gate is unmodified.** `compute_input_digest` and the runtime's stored-digest check are used
   as they are. Identical rows ⇒ identical digest ⇒ no LLM call, no version bump. Do not add a
   §05-specific gate.
5. **Re-derive §05 when the roster moves.** Whatever writes a roster row triggers the §05 derivation
   (at the end of the import, and after a `seam_change` lands in `tasks/08`). The version bump and the
   staleness that follows are D3's **unmodified** mechanism — write no staleness code here.
6. **`architect` joins `DOSSIER_PERSONAS`** — one string, in the tuple. Nothing else. Confirm by
   reading that `DOSSIER_GATE_SECTION` and `_maybe_open_closing_gate` do not enumerate
   `DOSSIER_PERSONAS`, so no gate appears as a side effect; if they do, that is the surprise to stop
   and report, not to work around.
7. **`SECTION_ACCOUNTABLE_PERSONA`,** a constant in `agent_monitoring/api/_helpers.py`, transcribed
   from spec-ontology § *Section ownership*: `01`→`product_manager`, `02`→`architect`,
   `03`→`product_manager`, `04`→`architect`, `05`→`architect`, `06`→`architect`, `07`→`sre_ops`,
   `08`→`architect`, `09`→`architect`, `10`→`qa_test_owner`, `11`→`tech_lead`,
   `12`→`domain_expert`. `api_open_section_ratification` validates `body.persona` against the entry
   for the section being ratified and returns `422` on a mismatch or an unknown persona. **This closes
   a hole — the route validates nothing today.**
8. **The resolve path is untouched.** `_require_section_ratification_approver` keeps its `sre_ops`-only
   branch and its no-op for everyone else. `architect` is self-service like `tech_lead` is.
9. **Assignment.** `architect` is assignable through the built admin-only
   `POST /api/dossiers/{id}/assignments` because it is in `DOSSIER_PERSONAS`. No new assignment route.
10. **Docs.** `map/04-data-contracts.md`'s `baseline_sections` row notes §05's derived coverage;
    `spec-ontology.md` § *Section ownership* gains a note that §05's accountable persona is now a
    built, assignable value. `docs/architecture/` sections named by the `docs_sync` hook are the
    reconcile set.

## Evaluation Criteria

- `agent_core.baseline_deriver.BASELINE_SECTIONS` contains `"05"`;
  `agent_core/prompts/baseline/05/system.md` exists and `load_section_prompt("05")` returns a
  non-empty `prompt_version`.
- Deriving §05 twice over **identical** roster rows: the second run makes **zero** LLM calls
  (assert on a stubbed `LLMClient`'s call count) and leaves `baseline_sections.version` unchanged.
- Adding one `product_blocks` row and re-deriving bumps `"05"`'s `version` by exactly 1, and
  `recompute_section_staleness` — **unmodified**, verified with `git diff --stat` — flags a
  ratification that was signed against the previous version. Reuse D3's existing test path.
- Reordering the roster rows in the database (same content) does **not** change the input digest.
- `"architect" in DOSSIER_PERSONAS` is true; `"architect" in ALLOWED_ORG_PERSONAS` is false;
  `git diff` shows `DOSSIER_GATE_SECTION` and `_maybe_open_closing_gate` unchanged;
  `grep -rn "ux_designer\|ux_" agent_monitoring/api/_helpers.py` returns nothing.
- `POST /api/baseline/sections/{id}/ratification` on a `"05"` row: `persona="architect"` → `201`;
  `persona="tech_lead"` → `422`; `persona="nonsense"` → `422`. On a `"07"` row,
  `persona="architect"` → `422` and `persona="sre_ops"` → `201` with `assigned_to` resolved exactly
  as it is today.
- An `architect` `section_ratification` gate is resolvable by any org member (self-service), matching
  `tech_lead`'s behaviour byte for byte — the permission model did not change.
- `uv run pytest` at or above the recorded baseline.

## Out of scope

Dossiers, `dossier_touches`, level 1, `seam_change`, the counter. Any org-level persona slot. Any
change to `_require_section_ratification_approver`'s permission logic. Adding a persona for UX —
spec-ontology makes UX **consulted**, never accountable, so there is nothing to add.

## Close the loop

One dated entry in `docs/status/phase-d-implementation-log.md`, stream `agent-context` named in it —
Steps, criteria and signals, pytest before/after, files touched, and where `tasks/06` starts. No
stream-ledger entry, no `direction-wedge.md` line.
