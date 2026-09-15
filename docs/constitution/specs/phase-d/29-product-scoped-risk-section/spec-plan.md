# Spec Plan: §11 is derived from the product's incidents; §10 stops being derived from a dossier

**Phase:** D — Product Surfaces (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** gap **G4b** — [roadmap/onboarding-gaps.md](../../../../roadmap/onboarding-gaps.md) § G4b,
[unit-catalog.md](../../../../roadmap/unit-catalog.md) § Cross-cutting gaps.
**Depends on:** [phase-d/28](../28-product-scoped-baseline-derivation/spec-plan.md) (unit G4 — this
spec extends `derive_product_sections_from_inputs`, which that spec built; it does **not** work
without it), [phase-d/15](../15-documentation-mirror/spec-plan.md) (unit D7 — `doc_mirror_files`, the
stored incident corpus §11's new input reads), [phase-d/10](../10-baseline-object-and-section-entity/spec-plan.md)
(unit D1) and [phase-d/12](../12-staleness-propagation/spec-plan.md) (unit D3 — both reused unmodified).
**Governing ADR:** [0136](../../../../decisions/0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md).
**Read it in full first — §1 (§11's input set is the incident corpus, not 01/03/12's), §2 (§10 stops
and does not get a replacement producer), §3 (the `test_coverage` rewire is in scope, deliberately)
and § Rejected alternatives (accumulate / dossier-scope-and-project — both closed) are the four
places a task will look like it may take a cheaper branch and may not.**
**Status:** `built` · 2026-09-15 · all three task files built 2026-09-15 (session A `tasks/01`+`tasks/02`, session B `tasks/03`) · gap G4b · stream `agent-context` ·
[ADR 0136](../../../../decisions/0136-section-11-is-derived-product-scoped-from-mirrored-incidents-section-10-stops-being-derived-from-a-dossier.md),
VD1–VD**10** · no migration · §11 derives product-scoped from the mirrored incident corpus; §10's
dossier derivation is deleted; the `test_coverage` gate carries its own dossier's Feature Build
evidence in `patch_data.build_evidence` (ADR 0073's shape) and its auto-persona verdict reads that,
failing closed when absent. **One criterion was superseded in-session — see VD10.** `uv run pytest`
owed to the user (no new tests, K7).

---

## Start here

- **What this delivers, in one sentence:** arc42 §11 stops being redrawn from whichever dossier was
  opened last and is drafted once from the incident postmortems the platform already stores for every
  repository in the product; §10 stops being agent-derived at all, and the build evidence it was
  written from attaches to the gate that actually needs it.
- **The session unit is a named group.** Two sessions:
  - **Session A — `tasks/01` + `tasks/02`** (the §11 move). `01` builds the input document and
    loader with no trigger change; `02` moves the trigger and deletes the dossier derivation of
    **both** §11 and §10. `01`'s Evaluation Criteria are verified **in full** before `02` starts —
    `02` deletes the old path and is unrecoverable in review if `01`'s document was never checked
    against a two-connection fixture.
  - **Session B — `tasks/03`** (the `test_coverage` rewire and the gate attachment).
  - No migration in any task, so the one-migration-per-session rule is not the binding constraint
    here; the verification order is.
- **Test baseline at close-out of the last session before this spec:** `669 passed` (owed — the
  phase-d/28 sessions did not run the suite; see its Status line). Record your own `uv run pytest`
  count before the first edit and say so if it differs rather than absorbing it.
- **What is genuinely wrong today, verified 2026-09-15 against the graph and source:**
  1. **The gate and the input disagree about scope — again, from a different cause.** The stored
     `input_digest` is product-scoped (`get_baseline_section_input_digest`,
     `agent_monitoring/api/_helpers.py:2344–2349`); §11's and §10's input documents are one
     dossier's (`agent_core/cli/dossier.py:270–317`). **Two dossiers in one repository** are enough
     for the gate never to match, so every dossier open redrafts both sections with real model calls,
     bumps `version` and stales the resolved ratification through D3.
  2. **§10's text is a live decision input, and it is the wrong dossier's.**
     `_AUTO_PERSONA_GATE_SECTIONS["test_coverage"] = ("10",)`
     (`agent_core/cli/dossier.py:418–421`) feeds the product §10 row into the auto-persona verdict
     (`:469–471`). Dossier B's automated approval is decided against dossier A's build evidence.
  3. **The staled signature is the Tech Lead's, not SRE/Ops'.** `SECTION_ACCOUNTABLE_PERSONA`
     (`agent_monitoring/api/_helpers.py:1451`) puts §11 on `tech_lead`, §10 on `qa_test_owner`;
     `sre_ops` owns §07. ADR 0073's §11 gate still reopens and re-attaches a digest on every spurious
     bump — that is the cost — but do not write "the SRE/Ops sign-off stales" into anything.
- **What is emphatically NOT absent, and must not be rebuilt:**
  - **The correct shape exists and was built yesterday.**
    `product_import.derive_product_sections_from_inputs` + `_load_product_inputs` +
    `_product_input_document` (`agent_core/agents/product_import.py:396–452, 583+`) already assemble a
    product-scoped document, run the **unmodified** ADR 0048 gate, upsert product-scoped and recompute
    staleness DB-direct. **Copy this shape; do not invent a second one** (ADR 0136 §1).
  - **The incident corpus is already stored, product-wide.** `incidents` is one of
    `docs_bridge.DEFAULT_DOC_ROOTS` (`agent_core/context/docs_bridge.py:36`), so
    `discover_doc_mirror_files` already mirrors every repository's `incidents/**` into
    `doc_mirror_files` on every onboard. **Nothing needs to be collected, walked or cloned.**
  - **The trigger already exists and needs no new call site** — `derive_product_sections_from_inputs`
    fires at the end of `run_product_import` and at the end of `cmd_onboard_repo`'s DB-direct
    `org_id`+`connection_id` branch, which covers a lone onboard *and* a re-index.
  - **§10 needs no new producer.** Any of the twelve sections can already be hand-authored through
    `POST /api/baseline/sections` under a cookie identity (ADR 0076 §1, verified at
    `agent_monitoring/api/_app.py:2397–2401`).
  - **The input gate, the version rule and the staleness recompute are built and unchanged.** Nothing
    in this spec touches `upsert_baseline_section`, `recompute_section_staleness`, or §05.
- **Read before writing anything:** ADR 0136 in full; ADR 0135 §1–§3 (the shape being extended);
  ADR 0073 in full (why the reliability digest is not folded in, and the attach pattern `tasks/03`
  copies); ADR 0075 (the mirror); ADR 0076 §1 (§10's fallback); ADR 0047 §2; this spec's **Review
  Notes**; the 2026-09-15 G4b entry in [status/agent-context.md](../../../../status/agent-context.md).

---

## Verified Decisions

Closed 2026-09-15 in the Mode A session that wrote ADR 0136. **A task file states these; it never
re-opens them.**

| # | Decision |
|---|---|
| **VD1** | §11 is derived **product-scoped**, from stored inputs, through `derive_product_sections_from_inputs`. It is not derived per dossier, per clone, or per repository. |
| **VD2** | §11's input set is **every repo connection in the product paired with its mirrored `incidents/**` files** — the whole corpus, never filtered to one PR's modified files. It is *not* 01/03/12's README-class input document, and the two loaders stay separate. |
| **VD3** | The **reliability digest is not an input to §11** (ADR 0073 stands). It attaches to the §11 ratification gate. Do not add it to the input document however product-scoped it now looks. |
| **VD4** | The trigger is the **existing** one — no new call site, no on-demand command, no scheduler. §11 redraws when an incident postmortem changes, because that is when the mirror is reconciled. |
| **VD5** | **§10 gets no replacement producer.** It stops being agent-derived and falls back to the built hand-authoring path (ADR 0076 §1). Do not write a §10 prompt, a §10 input document, or a §10 product-scoped loader. |
| **VD6** | A Feature Build's test-run evidence **attaches** to the `test_coverage` gate's `patch_data` (ADR 0073's shape), and the `test_coverage` auto-persona verdict reads **that dossier's own** attached evidence. `_AUTO_PERSONA_GATE_SECTIONS["test_coverage"]` is removed, not repointed at another section. |
| **VD7** | **`baseline/11`'s `prompt_version` is bumped**; `PRODUCED_BY["11"]` changes to a product-scoped label. `"10"` stays a valid key in `BASELINE_SECTIONS` (ingest and authoring use it) but `PRODUCED_BY["10"]` no longer names a deriver. |
| **VD8** | **No migration.** No column, table or scope change — `baseline_sections` is already product-scoped. |
| **VD9** | **Existing §11 and §10 rows are left in place**, not deleted or reset. §11's next product-scoped derivation bumps it once, legitimately; §10's row stops moving until a human authors it. |
| **VD10** | **Closed 2026-09-15 during session A, by the user, on evidence.** `tasks/01` criterion 5 and spec-level criterion 2 — *"adding a connection with no `incidents/` directory does not move §11's `input_digest`"* — **cannot both hold with Review Note 2** and are **superseded**. Review Note 2 requires an incident-less connection to appear as a *named entry with an empty list*; naming it puts its `repo_connection_id` and `remote_url` into the document, so the digest necessarily moves. The only implementation satisfying the criterion is omitting incident-less connections — the exact trap Review Note 2 and ADR 0135 Review Note 3 both name. **Review Note 2 governs; the criterion is wrong.** Verified on the shape `tasks/01` mandates copying: adding a README-less connection already moves §01's digest today (`sha256:1d746fc9…` → `sha256:9295ed3b…`), so the criterion asked §11 to behave unlike its own sibling. Connecting a new repository therefore bumps §11 once — a real, rare input change. The gap being closed (per-dossier churn) is unaffected and is fully verified. |

---

## Review Notes

The regressions that pass a naive reading of the success criteria. **Read these now, not at review
time.**

1. **A digest that never matches is the whole bug arriving by another route.** The headline criterion
   is that a *second* derivation with no input change returns `skipped: True` with `version`
   unchanged. Sort every collection by a stable key **at the loader** — `list_repo_connections`
   orders by `created_at DESC`, and `get_doc_mirror_files` has its own order — or adding any
   unrelated repository moves §11's digest and the fix is cosmetic only.
2. **A repository with no `incidents/` directory appears as a named entry with an empty file list,
   never omitted.** Omission reads to the model as "this repository does not exist" — the same trap
   ADR 0135's Review Note 3 names for READMEs. A *product* with no incidents anywhere is the separate,
   legitimate case in Review Note 3.
3. **A product with no incident files at all must not draft an empty or invented §11.** Assemble the
   document, gate it, and if the corpus is empty across every connection, **skip the derivation and
   write no row** — a truthful absence (ADR 0136 § Consequences). Do not draft "no known risks" prose,
   and do not crash.
4. **Do not filter the corpus to one PR's files, and do not reach for `IncidentLearningAgent`.** That
   agent reads the *clone's* `incidents/*.md` and matches them against modified files
   (`agent_core/agents/incident_learning.py:86–98`) — it is the dossier-scoped path being removed.
   §11's new input comes from `doc_mirror_files` through the DB, with no clone and no agent.
5. **Deleting §10's derivation without `tasks/03` leaves the auto-verdict reading an abandoned row.**
   `tasks/02` removes the write; `tasks/03` removes the read. If session B is not going to happen,
   say so before starting session A rather than shipping the window between them.
6. **`cmd_open_dossier`'s own credential hard-fail stays.** Change Impact still needs a model and
   still exits 1 without one (`agent_core/cli/dossier.py:194–200`). Removing the baseline derivation
   must not quietly relax that check — the section derivation is what leaves, not the gate on the
   agents.
7. **Do not touch §05, §07, or 01/03/12.** §07 keeps its own sibling path
   (`infra-audit --report-baseline`, findings-based digest); §11 does **not** get folded into it and
   does **not** get an on-demand trigger of its own (ADR 0136 § Consequences).
8. **The `test_coverage` gate may be opened when no build run matched.** `state["10"]` is already
   `waiting_for_build` in that case (`agent_core/cli/dossier.py:292`). The attached evidence is then
   absent, and the auto-persona path must fail closed on absent evidence exactly as
   `_parse_auto_verdict` fails closed on an unparseable verdict (ADR 0053 §4) — never "no evidence,
   therefore approve".

---

## Evaluation Criteria (spec level — each task file carries its own)

1. A second `onboard-repo`/re-index with no incident-file change returns `skipped: True` for §11 with
   `version` unchanged — verified against a **two-connection** fixture and a **single-connection**
   fixture.
2. ~~Adding or removing an unrelated repo connection that has no `incidents/` directory does **not**
   move §11's `input_digest`.~~ **Superseded 2026-09-15 — VD10.** Incompatible with Review Note 2;
   Review Note 2 governs. A new connection moves the digest once, exactly as it does for §01/03/12.
3. Opening two dossiers in one repository leaves §11's and §10's `version` untouched by the dossier
   opens.
4. A product with no incident files anywhere derives no §11 row and raises nothing.
5. `grep` finds no remaining assembly of a §11 or §10 input document in `agent_core/cli/dossier.py`.
6. A `test_coverage` auto-persona verdict cites the dossier's own attached build evidence, and fails
   closed when no evidence is attached.
7. `uv run pytest` — the count, stated against the recorded baseline, with any change explained.
