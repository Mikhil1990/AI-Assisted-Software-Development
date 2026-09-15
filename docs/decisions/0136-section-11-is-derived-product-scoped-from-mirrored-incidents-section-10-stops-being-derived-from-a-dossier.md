# 0136. §11 is derived product-scoped from mirrored incidents; §10 stops being derived from a dossier

**Status:** Accepted
**Date:** 2026-09-15
**Builds on:** [ADR 0092](0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md) §1
(the baseline is product-scoped — not re-opened here),
[ADR 0073](0073-release-evidence-attaches-to-a-ratification-gate-it-never-merges-into-the-sections-text.md)
("evidence attaches, never merges" — this decision extends its reach from the reliability digest to
per-dossier change/build evidence), [ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md) §2
(version bump on content change), [ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
(the input digest gate), [ADR 0075](0075-the-documentation-mirror-holds-a-durable-verbatim-copy-of-customer-docs-a-named-exception-to-adr-0015.md)
(the D7 documentation mirror this decision's §11 input set reads),
[ADR 0076](0076-vision-sections-are-baseline-sections-rows-authored-not-derived.md) §1
(the hand-authored section path §10 falls back to),
[ADR 0135](0135-the-product-description-is-derived-from-product-scoped-stored-inputs-not-from-one-repositorys-clone.md)
(unit G4 — the same *symptom* for 01/03/12, a different cause and a different fix; its §5 named this
gap and deliberately left it open).
**Scopes:** gap **G4b** ([unit-catalog.md](../roadmap/unit-catalog.md) § Cross-cutting gaps still open); spec
[phase-d/29](../constitution/specs/phase-d/29-product-scoped-risk-section/spec-plan.md).
**Does not re-open:** that the baseline is product-scoped (ADR 0092 §1), or G4's answer for 01/03/12
(ADR 0135).

## Context

`baseline_sections` §11 (Risks & Technical Debt) and §10 (Quality Requirements) are stored and gated
**product**-scoped — `UNIQUE(product_id, arc42_section)` — but derived from **one dossier's**
evidence, once per dossier open (`agent_core/cli/dossier.py:270–317`). §11's input document is that
PR's Change Impact report plus the incident records Incident Learning matched to that PR's modified
files; §10's is one matched Feature Build run's report.

The product row therefore holds whichever dossier was opened last. Because the gate
(`get_baseline_section_input_digest`) compares a product-scoped stored digest against a
dossier-scoped computed one, it can never match across two dossiers: **two dossiers in one
repository are enough** to redraft both sections on every open, bump `version` (ADR 0047 §2), and
stale the resolved ratification through D3. This does not need a multi-repository product the way
G4 did.

Four consumers read that text today, verified against the graph and source before this decision:

1. The **`section_ratification` gate card** fetches the section's live text for every section gate
   (`frontend/src/pages/Approvals.tsx:160`, unit S7) — §11's release-sign-off gate included.
2. The **`test_coverage` auto-persona verdict** reads §10's stored text as its mandate context
   (`agent_core/cli/dossier.py:418–421, 469–471`). This is a **decision input, not prose**: dossier
   B's automated approval is currently decided against dossier A's build evidence.
3. The **Product location** — the architecture-description rows and unit U2's stage strip
   (`frontend/src/pages/understanding.ts`) — where `has_stale_ratification` renders *"Re-sign"* and
   *"Signed — one section has changed since"*.
4. The generic read routes `GET /api/products/{id}/baseline/{section}` and its repo-scoped twin.

Two premises carried in the gap write-up are corrected here, because the fix depends on them:

- **It is the Tech Lead's signature that is staled, not SRE/Ops.** `SECTION_ACCOUNTABLE_PERSONA`
  (`agent_monitoring/api/_helpers.py:1451`) puts §11 on `tech_lead` and §10 on `qa_test_owner`;
  `sre_ops` owns §07. ADR 0073 still binds — the §11 gate is where the reliability digest attaches,
  and it reopens on every spurious bump — but phase-d/14's `sre_ops` half is §07, untouched by this
  gap.
- **The U2 stage does not regress.** `upsert_baseline_section` leaves `status` unchanged on a version
  bump, so `everySectionRatified` stays true. What fires is `has_stale_ratification` — a re-sign
  demand against text that was replaced by an unrelated feature's evidence.

The decisive constraint is that **§11 and §10 are not the same problem.** §11 (risks, technical debt)
is a standing, accumulating product-level list, and a product-scoped input for it already exists and
is already stored: `incidents` is one of `docs_bridge.DEFAULT_DOC_ROOTS`, so every connection's
`incidents/**` postmortems are already mirrored verbatim into `doc_mirror_files` by D7 for every repo
in the product. §10 (quality *requirements*) is a statement of what quality is required; it is
currently written from one build run's test *evidence*, which is the exact category error ADR 0073
already names — evidence being merged into a section's text.

## Decision

**Neither §11 nor §10 is derived from a dossier any more. §11 becomes a product-scoped derivation
from stored product-scoped inputs; §10 stops being derived at all, and the build evidence that fed it
attaches to the gate that needs it.**

### 1. §11 is derived product-scoped, from the mirrored incident corpus

§11 joins the ADR 0135 derivation shape as a fourth product-scoped section, reusing
`product_import.derive_product_sections_from_inputs`'s four steps (assemble → digest → skip-if-equal
→ draft + upsert + `recompute_section_staleness`) **unmodified**. Its input document is *not*
01/03/12's: it is every repo connection in the product paired with the `incidents/**` files D7 has
mirrored for it — the whole corpus, never filtered to one PR's modified files — sorted by a stable
key at the loader, exactly as `_load_product_inputs` sorts (ADR 0135 Review Note 2).

The trigger is the one that already exists and needs no new call site: `derive_product_sections_from_inputs`
fires at the end of `run_product_import` and at the end of `cmd_onboard_repo`'s DB-direct branch,
which covers a lone onboard **and** a re-index. That is exactly when the mirror is reconciled
(`ingest_doc_mirror_files`), so §11 redraws when an incident postmortem actually changes and the
digest gate holds otherwise. **One derivation path, always** (ADR 0135 VD3), including a
single-repository product and a product with no `incidents/` directory at all.

The reliability digest is **not** an input (ADR 0073 stands): it attaches to the §11 ratification
gate and never merges into the text.

### 2. §10 stops being derived; its evidence attaches

`cmd_open_dossier` stops writing §10 to the baseline. §10 has no agent producer. It remains a
**hand-authored** section through the existing web-app path (ADR 0076 §1 — a cookie-authenticated
`POST /api/baseline/sections` stamps `authored:<email>` and ignores any digest), which already works
for every section and needs nothing built.

A Feature Build's test-run evidence attaches to the `test_coverage` gate's `patch_data` in ADR 0073's
shape, where the QA/Test Owner sees it beside what they are signing.

### 3. `test_coverage`'s auto-persona context reads its own dossier's evidence

`_AUTO_PERSONA_GATE_SECTIONS["test_coverage"] = ("10",)` is removed. The auto-persona verdict for
`test_coverage` reads **that dossier's own** attached build evidence, never the product §10 row.
Folded into this decision's spec rather than left as a separate gap: it is the same wrong wire, and
deleting §10's dossier derivation without it would leave the auto-verdict reading a row that has
stopped being maintained — a worse failure than the one being fixed.

### 4. Sections a built agent can source

`BASELINE_SECTIONS` keeps `"10"` as a *valid* section key (the ingest and authoring paths use it),
but `PRODUCED_BY["10"]` no longer names a deriver and no code path assembles a §10 input document.
§11's `PRODUCED_BY` changes from `baseline-deriver:change-impact+incident-learning` to a
product-scoped label, and `baseline/11`'s `prompt_version` is bumped — the input shape it is written
against has changed, and an un-bumped prompt would let a stale dossier-scoped digest match a
product-scoped document.

## Rejected alternatives

- **Accumulate the dossier evidence — union every dossier's Change Impact and build reports into the
  input document.** Rejected: there is no stored, product-scoped evidence set to union. §11's
  incidents are read from the *clone's* `incidents/*.md` filtered to one PR's files
  (`incident_learning.py:86–98`) and the impact reports live in `runs`; building that store is a
  larger unit than the gap. It also re-derives on every dossier open — the churn becomes *legitimate*
  (a real input change) without becoming less frequent, so every dossier still costs the Tech Lead a
  re-signature. The chosen §11 input set gets the accumulation property for free from a corpus D7
  already stores, and it moves only when a postmortem does.
- **Scope the row to the dossier and project a product view.** Rejected: it reverses unit D8's
  product-scope lift (ADR 0092 §1), needs a migration and a seam ADR, and re-opens a decision that
  was deliberately closed. A projection also has no answer for *which* dossier's §11 the release
  sign-off ratifies.
- **Attach only — stop deriving both and build no §11 producer.** Rejected for §11 alone: §11 would
  have no row, and phase-d/14's release sign-off would have nothing to ratify on its §11 half. This
  is the accepted answer for §10 precisely because §10 *has* a human authoring path and no
  sign-off depends on an agent having drafted it.
- **Fold the reliability digest into §11's new product-scoped input document** now that §11 is
  product-scoped and the digest is too. Rejected: ADR 0073 decided this on its own merits — two
  independently-cadenced triggers must not both be able to bump one section's version, or the version
  history stops having one answer. Product scope does not change that argument.

## Consequences

- **No migration.** No column, table or scope changes; `baseline_sections` is already product-scoped.
- **A product with no `incidents/` directory in any repo gets no §11 row**, rather than a §11 row
  describing one PR. That is a truthful absence, and the Product location already renders a section
  with no row as not-yet-drafted. §11 can also be hand-authored in the meantime by the same ADR 0076
  path §10 now relies on.
- **Existing §11 and §10 rows are left in place**, carrying whichever dossier last wrote them. §11's
  next product-scoped derivation bumps it to a correct value on the next onboard or re-index (the
  digest cannot match, and this is the one legitimate bump). §10's row simply stops moving until a
  human authors it — deliberately not deleted, since a signed §10 row is a record of a real past
  ratification and ADRs do not retro-edit history.
- **Dossier open gets cheaper and stops needing a model for the baseline**: two LLM draft calls per
  open — which always missed the gate — disappear. `cmd_open_dossier`'s own credential hard-fail for
  Change Impact is unaffected and stays.
- **The `test_coverage` auto-verdict changes what it reads**, which is a behaviour change to an
  automated approval. It is a fix, not a regression: it previously read another dossier's evidence.
- **§07's precedent is unchanged.** `infra-audit --report-baseline` remains a sibling path with its
  own on-demand trigger and its own findings-based digest; this decision does not fold §11 into it,
  and does not give §11 an on-demand trigger of its own.
