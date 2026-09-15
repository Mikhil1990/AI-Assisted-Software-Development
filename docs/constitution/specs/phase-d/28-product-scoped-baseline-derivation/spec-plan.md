# Spec Plan: The product description is derived from the product, not from one clone

**Phase:** D — Product Surfaces (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** gap **G4** — [roadmap/onboarding-gaps.md](../../../../roadmap/onboarding-gaps.md) § G4; catalogued in [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) § *Cross-cutting gaps still open*
**Depends on:** nothing unbuilt. It reuses D8's roster ([ADR 0092](../../../../decisions/0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md)/[0093](../../../../decisions/0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md), spec [phase-d/17](../17-product-brain-and-block-roster/spec-plan.md), built 2026-09-05), D7's documentation mirror ([ADR 0075](../../../../decisions/0075-the-documentation-mirror-holds-a-durable-verbatim-copy-of-customer-docs-a-named-exception-to-adr-0015.md), spec [phase-d/15](../15-documentation-mirror/spec-plan.md), built 2026-09-01), D6's product profile answers ([ADR 0077](../../../../decisions/0077-one-product-profile-per-org-auto-provisioned-org-is-the-product-boundary.md), built 2026-09-01) and D3's staleness recompute (built 2026-08-30). **No migration anywhere in this spec.**
**Governing ADR:** [0135](../../../../decisions/0135-the-product-description-is-derived-from-product-scoped-stored-inputs-not-from-one-repositorys-clone.md). **Read it in full first — §2 (one path, always), §4 (what is deliberately lost), §5 (why sections 11/10 are deliberately out — gap G4b) and §6 (§05 is not folded in) are the four places a task will look like it may take a cheaper branch and may not.**
**Status:** `built` · 2026-09-15 · both task files built 2026-09-15 · stream `agent-context` · [ADR 0135](../../../../decisions/0135-the-product-description-is-derived-from-product-scoped-stored-inputs-not-from-one-repositorys-clone.md), VD1–VD8 · no migration · **`tasks/01`** the product-scoped input document (`_load_product_inputs` + `_product_input_document`, `prompt_version 2→3` on 01/03/12); **`tasks/02`** the trigger move — `product_import.derive_product_sections_from_inputs` derives 01/03/12 DB-direct from stored inputs at the end of the ordered import and at the end of `cmd_onboard_repo`'s DB-direct branch (one function, covering a lone onboard and a re-index), `cli/onboard.py::_derive_onboarding_baseline_sections` and the `derive_baseline` callback deleted, the D11 credential hard-fail moved with it, §05 and sections 11/10 untouched. Gate verified against two-connection **and** single-connection fixtures: a second derivation with no input change returns `skipped: True` with `version` unchanged. `uv run pytest` owed to the user (no new tests, K7). Sections 11/10 remain gap **G4b** (ADR 0135 §5), un-owned.

---

## Start here

- **What this delivers, in one sentence:** arc42 sections 01, 03 and 12 stop being drafted from
  whichever repository onboarded last and are drafted once, from what the platform already stores
  about the **product** across every one of its repositories.
- **The session unit is one task file.** No grouping. `tasks/01` (the input document) must be verified
  in full before `tasks/02` (the trigger move) starts — `02` deletes the old path and is unrecoverable
  in review if `01`'s output was never checked against a two-connection fixture.
- **Test baseline at close-out of the last session before this spec:** `669 passed`. Record your own
  `uv run pytest` count before the first edit; if it differs, say so rather than absorbing it.
- **What is genuinely wrong today, verified 2026-09-15:**
  1. **The gate and the input disagree about scope.** The stored `input_digest` the gate compares
     against is product-scoped (`get_baseline_section_input_digest`,
     `agent_monitoring/api/_helpers.py:2344–2349`, resolving `_resolve_org_product_id`); the input
     document it is computed from is one clone's (`_derive_onboarding_baseline_sections`,
     `agent_core/cli/onboard.py:857–901`). With two repositories the gate can never match, so every
     onboard or re-index of any repository redrafts all three sections with real model calls,
     overwrites, bumps `version` (ADR 0047 §2) and stales every signature through D3. Two
     repositories alternating re-indexes never converge.
  2. **`import-product` makes it the normal case, not an edge case.** `run_product_import`
     (`agent_core/agents/product_import.py`) calls `RepoOnboarder.run` once per repository, so a
     multi-repo import ends with the last repository's description in the product row.
- **What is emphatically NOT absent, and must not be rebuilt:**
  - **The correct shape already exists for §05.** `derive_section_05_from_roster`
    (`agent_core/agents/product_import.py:400–473`) assembles a product-scoped input document,
    runs the **unmodified** ADR 0048 gate, upserts product-scoped and recomputes staleness DB-side.
    `assemble_input_document` already takes a `roster` kwarg and branches on `"05"`
    (`agent_core/baseline_deriver.py:159–177`). **Copy this shape; do not invent a second one, and do
    not change §05** (ADR 0135 §6).
  - **The roster is built and product-scoped** — `product_blocks`, `product_seams`, `seam_consumers`,
    `block_realizations` (migration `0041_product_roster`), loaded by `_load_roster`.
  - **Every repository's README is already stored hosted-side** — `doc_mirror_files`, written by
    `discover_doc_mirror_files` on every onboard, read through D7's GET routes.
  - **The product profile answers are already product-scoped** — `get_profile_answers`.
  - **The input gate, the version rule and the staleness recompute are built and unchanged**
    (ADR 0135 §3). Nothing in this spec touches `upsert_baseline_section` or
    `recompute_section_staleness`.
- **Read before writing anything:** ADR 0135 in full; ADR 0092 §1/§4; ADR 0048 §2 (the gate you are
  reusing, not modifying); ADR 0047 §2; ADR 0015 and migration `0026_org_runtime_config`'s docstring
  (why no map is stored hosted-side — the constraint behind ADR 0135 §4); this spec's **Review Notes**;
  the 2026-09-15 G4 entry in [status/agent-context.md](../../../../status/agent-context.md).

---

## Verified Decisions

Closed 2026-09-15 in the Mode A session that wrote ADR 0135. **A task file states these; it never
re-opens them.**

| # | Decision |
|---|---|
| **VD1** | The input document for 01/03/12 is assembled from **product-scoped stored inputs**: the roster, the documentation mirror's `README`-class files across every connection, and the org's product profile answers. Nothing is read from a working tree. (ADR 0135 §1) |
| **VD2** | The derivation runs **DB-side, after onboarding completes**, in the same position and shape as `_maybe_derive_section_05` — never inside `RepoOnboarder._finish`. (ADR 0135 §2) |
| **VD3** | **One path, always — including a single-repository org.** There is no "simple case" per-clone path kept alongside it. (ADR 0135 §2) |
| **VD4** | The ADR 0048 `input_digest` gate, ADR 0047 §2's content-hash version bump and D3's `recompute_section_staleness` are **reused unmodified**. (ADR 0135 §3) |
| **VD5** | The per-repository codebase-map summary (`entities`, endpoint list, `file_count`) and section 03's map-derived `dependencies` **leave the input document**. Section 03 leans on the roster's seams and the mirror instead. Storing a map summary hosted-side to recover them is **out of scope** and needs its own ADR. (ADR 0135 §4) |
| **VD6** | **Section 05 is untouched** — its own derivation, prompt, trigger and prompt_version. This spec does not fold 01/03/12 into it. (ADR 0135 §6) |
| **VD7** | `01`/`03`/`12`'s `prompt_version` is bumped `2 → 3` as part of `tasks/01` — a deliberate one-time re-derivation, since the input shape changed. Section 05's stays at `1`. |
| **VD8** | **No migration.** Every input this needs is already stored. A task that finds itself reaching for a new table has left the spec. |

*No rows remain in a Decisions Required table — there was none; this spec was written whole in the
Mode A session that closed G4.*

---

## Review Notes

The regressions that pass a naive reading of the success criteria. **Read at implementation time, not
at review time.**

1. **"The description now mentions both repos" is not sufficient.** The headline criterion is that the
   **digest gate holds**: re-running the derivation with nothing changed must skip — no model call, no
   write, `version` untouched. A build that unions the inputs but recomputes a digest that never
   matches has fixed the cosmetic half and left the thrash (§Start here point 1) in place.
2. **Input ordering must not move the digest.** The mirror returns rows per connection and the roster
   returns rows per table; both must be sorted by a stable key before they enter the document, exactly
   as `_roster_input_document` sorts by `block_key`/`seam_key`. Unsorted rows make every run a new
   digest, which *is* the bug, arriving by a different route.
3. **Do not silently drop a repository with no README.** A connection whose mirror holds no
   `README`-class file must appear in the document as a named connection with empty prose — not be
   omitted. Omission reads to the model as "this repository does not exist", which is the multi-repo
   failure this spec exists to fix.
4. **The credential hard-fail moves; it does not disappear.** `_derive_onboarding_baseline_sections`
   raises today when no LLM credential is configured, deliberately (Verified Decision D11 of
   phase-d/10 — a green onboard with a silently empty baseline is the worse state). The product-scoped
   derivation must raise the same way. Making it best-effort because it now sits outside the onboard
   is a silent weakening of a recorded decision.
5. **`cmd_open_dossier` is not in scope — and it is not in scope for a recorded reason.**
   `derive_and_report_baseline_section`'s sections 11/10 caller, the spool path and `report-baseline`
   stay exactly as they are. Only onboarding's 01/03/12 caller goes away. **Sections 11 and 10 carry
   the same structural mismatch** — `_derive_dossier_baseline_section`
   (`agent_core/cli/dossier.py:270–317`) derives them on every dossier open, from that dossier's PR
   evidence, into the same product-scoped row behind the same product-scoped gate, so two dossiers in
   **one** repository already alternate-overwrite §11. That is **gap G4b**
   ([onboarding-gaps.md](../../../../roadmap/onboarding-gaps.md) § G4b), a separate decision with a
   different cause and a different fix (ADR 0135 §5). Do not extend this spec to cover it, and do not
   "improve" 11/10 in passing — a partial, unrecorded fix there touches ADR 0073's sign-off.
6. **A single-repository org must be verified too**, not assumed to be the easy case — VD3 means its
   description is now produced by the new path, and "we only checked the two-repo fixture" leaves the
   common customer untested.

---

## Evaluation Criteria (spec level — each task file carries its own)

1. A two-connection fixture product's section 01 text contains material traceable to **both**
   connections' mirrored READMEs.
2. Running the derivation twice with no input change: the second run returns `skipped: True`, makes
   **no** model call, and leaves `version` unchanged.
3. Onboarding a second repository into that product does **not** change sections 01/03/12's `version`
   when the product's stored inputs are otherwise unchanged.
4. `grep -rn "_derive_onboarding_baseline_sections" agent_core/` returns **no** call site in
   `RepoOnboarder`'s path.
5. Section 05's derivation, prompt file and `prompt_version` are byte-identical to before
   (`git diff --stat agent_core/prompts/baseline/05/` is empty).
6. `uv run pytest` at or above the recorded baseline, with no new tests added (K7).
