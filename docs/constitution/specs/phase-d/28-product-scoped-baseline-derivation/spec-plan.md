# Spec Plan: The product description is derived from the product, not from one clone

**Unit:** gap **G4** — catalogued in [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) § *Cross-cutting gaps still open*

**Status:** `built` · 2026-09-15 · both task files built 2026-09-15 · stream `agent-context` · [ADR 0135](../../../../decisions/0135-the-product-description-is-derived-from-product-scoped-stored-inputs-not-from-one-repositorys-clone.md), VD1–VD8 · no migration · **`tasks/01`** the product-scoped input document (`_load_product_inputs` + `_product_input_document`, `prompt_version 2→3` on 01/03/12); **`tasks/02`** the trigger move — `product_import.derive_product_sections_from_inputs` derives 01/03/12 DB-direct from stored inputs at the end of the ordered import and at the end of `cmd_onboard_repo`'s DB-direct branch (one function, covering a lone onboard and a re-index), `cli/onboard.py::_derive_onboarding_baseline_sections` and the `derive_baseline` callback deleted, the D11 credential hard-fail moved with it, §05 and sections 11/10 untouched. Gate verified against two-connection **and** single-connection fixtures: a second derivation with no input change returns `skipped: True` with `version` unchanged. `uv run pytest` owed to the user (no new tests, K7). Sections 11/10 remain gap **G4b** (ADR 0135 §5), un-owned.

---

## Start here

Derives arc42 sections 01, 03 and 12 from product‑scoped stored inputs (roster, documentation‑mirror READMEs, and product‑profile answers) instead of a per‑repository clone. This ensures the input‑digest gate matches the stored product row, eliminating mismatched scopes that caused perpetual redrafts when multiple repositories exist. The derivation runs DB‑side after onboarding, using the same shape as the existing §05 derivation, and reuses the unchanged input‑digest gate, version bump rule, and staleness recompute. No new migrations or storage are introduced; the existing product‑scoped data is sufficient.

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
   (catalogued in [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md) § *Cross-cutting gaps
   still open*), a separate decision with a different cause and a different fix (ADR 0135 §5). Do not extend this spec to cover it, and do not
   "improve" 11/10 in passing — a partial, unrecorded fix there touches ADR 0073's sign-off.
6. **A single-repository org must be verified too**, not assumed to be the easy case — VD3 means its
   description is now produced by the new path, and "we only checked the two-repo fixture" leaves the
   common customer untested.

---

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| **VD7** | `01`/`03`/`12`'s `prompt_version` is bumped `2 → 3` as part of `tasks/01` — a deliberate one-time re-derivation, since the input shape changed. Section 05's stays at `1`. |

## Success Criteria



---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
