# Spec Plan: Correspondence Edges — the stored section↔artifact realization link

**Unit:** D2 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md#d2--correspondence-edges). **Middle link of the D1 + D2 → D3 chain.**

**Status:** `built` · 2026-08-30 · unit D2 · tests `267` · Mode A + Mode B (`tasks/01`, Steps 1–8) both closed. Migration `0024`; `section_correspondence_edges` written in the runtime as a byproduct of baseline derivation, ingested on `POST /api/baseline/sections`, queryable both directions (forward + the reverse doc→code query phase-c/02 never built). Postgres + live-model onboarding unverified in-room. **D3 (`phase-d/12`) is now unblocked.** · **superseded** 2026-09-05 by unit D8 ([phase-d/17](../17-product-brain-and-block-roster/spec-plan.md) `tasks/03`, [ADR 0093](../../../../decisions/0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md)): the authored section↔section link this table's forward/reverse queries served is cut, and `section_correspondence_edges` itself is dropped (migration `0041`) — `block_realizations` carries the same realization edge at product scope, generalized across repos

---

## Start here

This spec adds a `section_correspondence_edges` table that stores, for each agent‑derived baseline section, the list of code artifacts that realize it. The edges are produced during baseline derivation (the same runtime step that creates the section text) and are persisted in the backend. Storing the edges bidirectionally enables fast forward and reverse queries without recomputing the bridge index on every push, supporting staleness checks and downstream features.

---

## Review Notes

- **No prose-scanning.** If a task wires `docs_bridge.resolve_file_mentions` over `derived.text`,
  that is VD1 rejected — the edge source is the input document.
- **The `llm` layer must filter to candidate files.** If `realized_by` entries are stored without
  checking them against the input document's file set, the model can inject arbitrary paths — reject
  it. The structural set is the spine; `llm` only ever *narrows or annotates* within the candidates.
- **No edge on a digest no-op.** If the ingest handler writes edges even when
  `upsert_baseline_section` returned an unchanged row (input-digest match), every re-index rewrites
  the table for nothing — and worse, if D3 later watches this table for change events it will see
  false ones. Edges are written only when the section itself was (re)written.
- **This spec must not touch `approvals` or ratification.** Any stale-marking, delta, or queue code
  is unit D3 leaking in — reject it (ADR 0039).
- **Best-effort, never fatal.** If an edge-computation exception can fail `cmd_onboard_repo` or
  `cmd_open_dossier`, that breaks the phase-c/02 contract — wrap it the way
  `_derive_dossier_baseline_section` already wraps derivation.
- **File-level only.** No `symbol` / `entity_qualified_name` column sneaking in (VD2).
- **`structural` vs `llm` must stay distinguishable in every read** — do not collapse `source` in the
  endpoint responses (D3 needs it).

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| VD1 | **The edge is derived from the section's input document, not by scanning the drafted prose.** `assemble_input_document` (ADR 0048 §2) already selects the codebase-map artifacts each section draws on; those file paths are the `structural` edge set. The phase-c substring resolver over LLM prose was rejected — narrative text rarely names files verbatim, and common basenames are noisy. | User | 2026-08-30 |
| VD2 | **File-level granularity.** The artifact end of an edge is a repo-relative file path. Symbol/entity-level edges were rejected as a refinement no unit needs yet and a complication for every consumer. | User | 2026-08-30 |
| VD3 | **Edge computation folds into baseline derivation.** The same `derive_and_report_baseline_section` call that produces `baseline_sections.text` produces the edges, from the same input document, in the same report body. A separate `agent-cli` subcommand + endpoint was rejected as inviting drift between "what was derived" and "what edges say was derived". | User | 2026-08-30 |
| VD4 | **API + store only. No SPA.** Two read endpoints; frontend gets type definitions only. The document-layer UI work lands in unit D3. Mirrors how unit S2 was scoped. | User | 2026-08-30 |
| VD6 | **Edges are not versioned in v1.** The table holds the current edge set only; replaced wholesale per non-no-op re-derivation. D3's "which artifacts changed since the signed version" therefore degrades to "prose diff + the section's *current* artifacts as context". Edge versioning is a named later refinement. | User | 2026-08-30 |
| VD7 | **Both read endpoints are session-cookie + org-membership auth, not PAT.** The ingest path stays PAT (runtime → backend, ADR 0044 style); the queries are for the hosted UI / a human. | User | 2026-08-30 |

## Success Criteria

- [ ] `uv run alembic upgrade head` creates `section_correspondence_edges`; `downgrade -1` drops it cleanly (SQLite verified in-room; Postgres dialect-neutral / stub).
- [ ] After `agent-cli onboard-repo` (with a model) for a repo with an org/connection: `GET …/baseline/03/artifacts` returns a **non-empty** list, every row `source` in `{structural, llm}`, at least one `structural`.
- [ ] The **reverse** query `GET …/correspondence?artifact_path=<a file the input doc for 03 referenced>` returns a list containing `{arc42_section: "03", …}` — **from the stored edge**, asserted by querying the table directly and confirming the endpoint returns the same rows with no `codebase-map.json` read in the request path.
- [ ] Re-running onboarding with **no repo change**: `GET …/baseline/03/artifacts` returns the **same** edge set, and the derivation makes **no LLM call** (digest match) and issues **no** correspondence write (assert via a spy `LLMClient` + a store-call counter).
- [ ] Editing a source file so section 03's input document changes, then re-onboarding: section 03's edge set is **replaced** (stale edges for removed files are gone), `source='structural'` reflects the new input document.
- [ ] `BaselineDeriver.derive` with a stubbed client returning malformed JSON → `DerivedSection(text=<raw>, realized_by=[])`, no exception; the section still ingests with `structural` edges only.
- [ ] An `llm` `realized_by` entry naming a path **not** in the input document's file set is **dropped** (not stored).
- [ ] `uv run pytest` — baseline count + new tests, no regressions. Report the real number.
- [ ] `map/04-data-contracts.md` has the `section_correspondence_edges` contract; `map/05-surface-map.md` has both new routes; `map/02-module-graph.md` has the `baseline_deriver → section_correspondence_edges` (via cli/api) edge; the implementation log has a dated entry.

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
