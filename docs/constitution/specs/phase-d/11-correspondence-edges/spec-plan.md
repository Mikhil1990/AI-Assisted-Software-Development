# Spec Plan: Correspondence Edges — the stored section↔artifact realization link

**Phase:** D — Product Surfaces (historical grouping; phases are retired — [ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** D2 — [roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md#d2--correspondence-edges). **Middle link of the D1 + D2 → D3 chain.**
**Depends on:** [phase-d/10](../10-baseline-object-and-section-entity/spec-plan.md) (unit D1 — `baseline_sections`, the `BaselineDeriver`, `assemble_input_document`, the `POST /api/baseline/sections` ingest + fail-open spool)
**Extends:** [phase-c/01](../../phase-c/01-docs-bridge-index/spec-plan.md) (the bridge index — a stored join table, a projection, "losing it is never a data-loss event") and [phase-c/02](../../phase-c/02-relevance-filtered-context/spec-plan.md) (best-effort enrichment, never a hard dependency)
**Governing ADRs:** none new. Implementation-shape downstream of [ADR 0047](../../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md),
[ADR 0048](../../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md),
[ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md),
[ADR 0006](../../../../decisions/0006-deterministic-scoring-split-from-llm-narrative.md), and [product-vision.md §6.2](../../../../vision/product-vision.md). Recorded as Verified Decisions VD1–VD7 below.
**Status:** `built` · 2026-08-30 · unit D2 · tests `267` · Mode A + Mode B (`tasks/01`, Steps 1–8) both closed. Migration `0024`; `section_correspondence_edges` written in the runtime as a byproduct of baseline derivation, ingested on `POST /api/baseline/sections`, queryable both directions (forward + the reverse doc→code query phase-c/02 never built). Postgres + live-model onboarding unverified in-room. **D3 (`phase-d/12`) is now unblocked.** · **superseded** 2026-09-05 by unit D8 ([phase-d/17](../17-product-brain-and-block-roster/spec-plan.md) `tasks/03`, [ADR 0093](../../../../decisions/0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md)): the authored section↔section link this table's forward/reverse queries served is cut, and `section_correspondence_edges` itself is dropped (migration `0041`) — `block_realizations` carries the same realization edge at product scope, generalized across repos

---

## Start here

- **What this delivers, in one sentence:** a stored `section_correspondence_edges` table — for each
  agent-derived baseline section (01/03/12/11/10), the code artifacts that realize it — written in
  the runtime as a byproduct of baseline derivation, ingested hosted-side, and queryable in **both**
  directions from the stored edge (section → artifacts, artifact → sections) without a per-run
  recomputation.
- **Read before writing anything:** [ADR 0048](../../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
  §2 (the input document and the input-gate this piggybacks on), [phase-c/01](../../phase-c/01-docs-bridge-index/spec-plan.md)
  (the join-table-not-a-graph posture), [ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)
  (compute in the runtime, backend receives and stores), this spec's **Review Notes**, and the last
  two entries of [direction-wedge.md](../../../../status/direction-wedge.md).
- **Test baseline:** record `uv run pytest` before the first edit. Track C (R6–R10) closed at
  **212 passed** (2026-08-30, [ADR 0061](../../../../decisions/0061-cloud-operations-is-three-agents-two-solution-proposers-and-one-problem-finder.md));
  confirm the actual number and `uv run alembic heads` (`0023_org_personas` at time of writing) at
  task start. This spec's migration takes the next free revision.
- **Task split:** one file — [`tasks/01`](tasks/01-correspondence-table-derivation-and-read-surface.md).
  Table + migration → store fns both backends → extend `assemble_input_document` producers to emit a
  structural artifact list → extend `BaselineDeriver.derive` to also parse an LLM `realized_by` list
  → thread edges through `derive_and_report_baseline_section` and the two derivation call sites →
  extend the ingest payload + handler → two read endpoints → docs/map.
- **Out of scope (named so a task does not drift into them):** any stale-marking, delta rendering, or
  queue behaviour (unit D3 — this spec must not touch `approvals` or ratification); edge *versioning*
  or edge history (D3 risk item — v1 replaces edges wholesale per re-derivation); symbol-level edges
  (VD2 — file-level only); an SPA surface (VD4); correspondence for sections 02/04/05/06/07/08/09
  (no drafting agent → no section row → no edges); pointing the bridge at anything other than the
  five agent-derived baseline sections.

---

## Problem

[product-vision.md §6.2](../../../../vision/product-vision.md) — "the join to code" — is the most
near-term-shaped idea in the vision: documents that point at the code realizing them make two
otherwise-impossible questions answerable, *these files changed — which decisions are now
unverified?* and *this decision changed — what has to move?*

The mechanism exists. [phase-c/01](../../phase-c/01-docs-bridge-index/spec-plan.md) built a join
table (`.agent-docs-bridge.db`) linking Markdown doc sections to the code files they discuss, and
[phase-c/02](../../phase-c/02-relevance-filtered-context/spec-plan.md) consumes it — but it is
pointed at **this repo's own docs**, computed fresh every run, single-tenant, local-first, and its
**reverse direction (doc → code) was explicitly never built** (phase-c/02 scope item 6).
`phase-d/06`'s dossier joins evidence *per run* rather than storing an edge.

Unit D1 ([phase-d/10](../10-baseline-object-and-section-entity/spec-plan.md)) built the object the
edge should attach to: `baseline_sections`, one versioned row per agent-derived arc42 section, stored
hosted-side per repo connection. What is missing is the edge from that row to the code — **stored**,
so D3 (staleness propagation) has a cheap answer to "the code under section 11 moved; whose sign-off
is now suspect?" instead of recomputing a bridge index on every push.

This unit is Phase C re-aimed at a customer repository, with the edge **stored** and
**bidirectional**.

## Planned Scope

| # | Requirement | Notes |
|---|---|---|
| 1 | A `section_correspondence_edges` table, both DB backends, one additive Alembic revision | keyed `(repo_connection_id, arc42_section, artifact_path, source)` |
| 2 | Store fns both backends: replace-all-for-section, section→artifacts, artifact→sections | mirror the `baseline_sections` store fns; org-scoped |
| 3 | **Structural edges** — the code artifacts `assemble_input_document` already selects per section (entities, endpoints, files, dependency targets) are captured as `source='structural'` edges | deterministic, no extra LLM call; the always-present spine |
| 4 | **LLM enrichment edges** — `BaselineDeriver.derive`'s existing per-section LLM call additionally returns a `realized_by` list; captured as `source='llm'` edges | same input-gate (ADR 0048 §2); parse failure or skipped call → structural only, no error |
| 5 | Edges are computed **in the runtime**, in the same `derive_and_report_baseline_section` call that produces the section text, and ingested hosted-side | ADR 0015; reuses the fail-open spool |
| 6 | Ingest: the `POST /api/baseline/sections` payload gains an optional `correspondence` list; the handler replaces edges for that section. Digest no-op → edges untouched (same input → same edges) | one derivation, one call |
| 7 | `GET /api/orgs/{id}/repos/{repo_id}/baseline/{arc42_section}/artifacts` → `[{artifact_path, source}]` from the stored edge | forward query |
| 8 | `GET /api/orgs/{id}/repos/{repo_id}/correspondence?artifact_path=<path>` → `[{arc42_section, source}]` from the stored edge | **reverse query — the phase-c/02 gap** |
| 9 | `map/04-data-contracts.md`, `map/05-surface-map.md`, `map/02-module-graph.md` updated; dated `docs/status/` + implementation-log entries | close the loop |

## Existing System Fit

Names the exact things to reuse. A duplicate mechanism is the failure mode.

- **`agent_core/baseline_deriver.py`** — `assemble_input_document(section, …)` already builds a
  deterministic dict from the loop agents' outputs, and it already selects the codebase-map artifacts
  per section: `cmap_summary["entities"]` (`name (file)`), `cmap_summary["endpoints"]`, section 03's
  `dependencies` (edge `to` targets), section 12's entity/file list, section 11's Change Impact +
  Incident Learning inputs, section 10's Feature Build evidence. **Extract the file paths from that
  same structure** — do not re-walk `codebase-map.json`, do not build a second selector.
- **`BaselineDeriver.derive(section, doc)`** — currently returns `str` (the prose). Change it to
  return a small dataclass (`DerivedSection(text: str, realized_by: list[str])`); the prompt gains a
  structured-output instruction (a JSON object with `prose` and `realized_by`). A parse failure
  falls back to `DerivedSection(text=<raw>, realized_by=[])` — the structural spine covers it.
- **`agent_core/prompts/baseline/<section>/{system,user}.md`** — the `realized_by` instruction goes
  in `system.md`; because the input document lists the candidate files, the model is choosing a
  subset, not inventing paths. Bumping the instruction bumps `prompt_version` → deliberate
  re-derivation (ADR 0048 §2). This is the [ADR 0048](../../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
  §1 output-contract extension recorded as **VD5**.
- **`agent_core/cli.py::derive_and_report_baseline_section`** and its callers
  `_derive_onboarding_baseline_sections` (01/03/12) and `_derive_dossier_baseline_section` (11/10) —
  the two derivation call sites. Edges are assembled and attached to the same report body here.
- **`agent_core/hosted_client.py::post_baseline_section`** + `BASELINE_SPOOL_PATH`
  (`~/.agent-platform/spool/baseline.jsonl`) — the edge list rides in the same body; **do not add a
  second spool or a second endpoint** (A5/A7).
- **`agent_monitoring/api.py::api_ingest_baseline_section`** (~1935) + `db.upsert_baseline_section` —
  the handler calls a new `db.replace_section_correspondence_edges` **after** the upsert, and
  **only when the upsert was not an input-digest no-op** (a no-op means identical input → identical
  edges).
- **`agent_monitoring/db_sqlite.py` / `db_postgres.py` / `db.py`** — `get_baseline_sections` /
  `get_baseline_section` (~1382) are the mirror for the new read fns; `db.py` re-exports both backend
  blocks.
- **`agent_core/context/docs_bridge.py::resolve_file_mentions`** — the phase-c substring resolver.
  **Not reused here** (VD1 chose the input-document source, not prose-scanning). Noted so a task does
  not "helpfully" wire it in.

## Functional Behavior (proposed)

```
Onboard a repo / open a dossier  (existing D1 derivation flow):
  for each covered section:
    input_doc = assemble_input_document(section, …)        [deterministic]
    structural_edges = file paths referenced by input_doc  [deterministic — VD1]
    input_digest = sha256(canonical_json(input_doc) + prompt_version)
    GET /api/baseline/sections/digest → stored digest == input_digest?
        yes → SKIP (no LLM call, edges unchanged, nothing reported)
        no  → derived = BaselineDeriver.derive(section, input_doc)
                 → derived.text, derived.realized_by  (realized_by = [] on parse failure)
              llm_edges = [ (p, 'llm') for p in derived.realized_by if p in input_doc file set ]
              POST /api/baseline/sections {
                  …, text: derived.text, input_digest,
                  correspondence: structural_edges + llm_edges
              }
                backend:
                  row = upsert_baseline_section(…)
                  if not input_digest_noop:
                      replace_section_correspondence_edges(repo_connection_id, section, correspondence)

Query (hosted, org-scoped, from the stored edge — no recompute):
  GET …/baseline/03/artifacts            → [{artifact_path, source}]
  GET …/correspondence?artifact_path=agent_core/cli.py
                                         → [{arc42_section, source}]
```

`llm_edges` are filtered to the file set the input document offered — the model selects from
candidates, it does not introduce paths (Review Note).

## API Contract (proposed)

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/baseline/sections` | **extended** — optional `correspondence: [{artifact_path, source}]`. Replaces edges for `(repo_connection_id, arc42_section)` unless the section upsert was an `input_digest` no-op. |
| `GET` | `/api/orgs/{id}/repos/{repo_id}/baseline/{arc42_section}/artifacts` | Forward: artifacts realizing one section, each with `source`. `404` if the section has no row. |
| `GET` | `/api/orgs/{id}/repos/{repo_id}/correspondence?artifact_path=<path>` | Reverse: sections a file touches, each with `source`. `[]` (200) when the file is in no edge. |

Both `GET`s are session-cookie auth + org membership (the `GET …/baseline` pattern), **not** PAT.

## Data Changes

New table **`section_correspondence_edges`** (both backends), Alembic next-free revision:

| Column | Type | Notes |
|---|---|---|
| `id` | text PK | |
| `tenant_id` | text NOT NULL | org scope, index |
| `repo_connection_id` | text NOT NULL | index |
| `arc42_section` | text NOT NULL | `"01"`…`"12"` — only the 5 derived ones ever populated |
| `artifact_path` | text NOT NULL | repo-relative file path |
| `source` | text NOT NULL | `structural` \| `llm` |
| `created_at` / `updated_at` | text NOT NULL | |

Unique `(repo_connection_id, arc42_section, artifact_path, source)`. Additive only — **no change to
`baseline_sections`, `approvals`, `dossiers`, or any existing table.**

**No** graph, no node table, no edge weight, no symbol column, no version column (VD2, VD6).

## Contracts (proposed)

- **A projection, rebuildable from a re-derivation** — like the phase-c bridge, losing this table is
  not a data-loss event (phase-c/01 Contracts).
- **Best-effort, never blocks** — a failure to compute or ingest edges must not fail onboarding or a
  dossier open (phase-c/02 Contracts; matches `_derive_dossier_baseline_section`'s existing
  best-effort posture).
- **`structural` is the authoritative spine; `llm` is enrichment** — any consumer (D3) may weight or
  ignore `source='llm'`. The structural set is always present when a section row exists.
- **Edges are replaced wholesale per section per non-no-op derivation** — never accumulated
  (phase-c/01 idempotency). A file that stops realizing a section loses its edge on the next
  re-derivation.
- **Compute in the runtime; the backend receives and stores** (ADR 0015). The handler does no
  path resolution.

## Risks & Open Questions

- **Edges are not versioned.** D3 wants "which artifacts changed since the signed version"; v1 cannot
  answer that from this table — it holds only the current edge set. D3's delta degrades to "the prose
  diff + the section's *current* artifacts as context". Edge versioning is a later refinement, called
  out in D3's spec. Recorded as **VD6**.
- **`llm` edge quality depends on the prompt.** A weak `realized_by` instruction produces noise; the
  filter-to-candidate-files rule bounds the damage (no invented paths) but not irrelevance. The
  structural spine is why this is acceptable at v1.
- **Section 11/10 input documents are thinner on file references** than 01/03/12 (they carry Change
  Impact narrative / test evidence, not a codebase-map slice). Their structural edge sets will be
  small or empty; the `llm` layer carries more weight there. Correct, not a bug — noted in the task.
- **Migration head** — confirm `uv run alembic heads` at task start; the number in this plan
  (`0023` → next) may have moved.
- **The two `GET`s are new public surface** — `map/05-surface-map.md` must gain both rows (K1-adjacent:
  a new surface needs the map edit, which is why this is in scope).

## Implementation Plan

One task file, [`tasks/01`](tasks/01-correspondence-table-derivation-and-read-surface.md). Steps:

| Step | What | Files |
|---|---|---|
| 1 | `section_correspondence_edges` table + additive migration (both backends), up/down verified | `agent_monitoring/migrations/versions/00NN_*.py` |
| 2 | Store fns: `replace_section_correspondence_edges`, `get_section_artifacts`, `get_artifact_sections` (both backends + `db.py` re-export) | `agent_monitoring/db_sqlite.py`, `db_postgres.py`, `db.py` |
| 3 | `assemble_input_document` producers return a companion `structural_artifacts(section, …) -> list[str]` (file paths from the same structure) | `agent_core/baseline_deriver.py` |
| 4 | `BaselineDeriver.derive` → `DerivedSection(text, realized_by)`; prompt `system.md` gains the JSON-output + `realized_by` instruction; `prompt_version` bumped; parse-failure fallback | `agent_core/baseline_deriver.py`, `agent_core/prompts/baseline/*/system.md` |
| 5 | `derive_and_report_baseline_section` assembles `structural + llm` edges (llm filtered to candidate files) into the report body; both call sites unchanged in signature | `agent_core/cli.py` |
| 6 | `post_baseline_section` / spool body carries `correspondence`; ingest handler calls `replace_section_correspondence_edges` after a non-no-op upsert | `agent_core/hosted_client.py`, `agent_monitoring/api.py` |
| 7 | `GET …/baseline/{section}/artifacts` + `GET …/correspondence?artifact_path=` | `agent_monitoring/api.py`, `frontend/src/api.ts` types only (no component) |
| 8 | Close the loop: `map/02`, `map/04`, `map/05`; `docs/status/agent-context.md` + `docs/status/phase-d-implementation-log.md` dated entries | docs |

## Decisions Required Before Implementation

**None — decision-complete.** All calls resolved 2026-08-30 (user, this session) and recorded as
Verified Decisions below. No new ADR — the product-shape commitments (a stored bidirectional
doc↔code join, computed in the runtime, best-effort) are already carried by
[ADR 0047](../../../../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)/[0048](../../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)/[0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)
and [product-vision.md §6.2](../../../../vision/product-vision.md).

## Verified Decisions

| # | Decision | By | Date |
|---|---|---|---|
| VD1 | **The edge is derived from the section's input document, not by scanning the drafted prose.** `assemble_input_document` (ADR 0048 §2) already selects the codebase-map artifacts each section draws on; those file paths are the `structural` edge set. The phase-c substring resolver over LLM prose was rejected — narrative text rarely names files verbatim, and common basenames are noisy. | User | 2026-08-30 |
| VD2 | **File-level granularity.** The artifact end of an edge is a repo-relative file path. Symbol/entity-level edges were rejected as a refinement no unit needs yet and a complication for every consumer. | User | 2026-08-30 |
| VD3 | **Edge computation folds into baseline derivation.** The same `derive_and_report_baseline_section` call that produces `baseline_sections.text` produces the edges, from the same input document, in the same report body. A separate `agent-cli` subcommand + endpoint was rejected as inviting drift between "what was derived" and "what edges say was derived". | User | 2026-08-30 |
| VD4 | **API + store only. No SPA.** Two read endpoints; frontend gets type definitions only. The document-layer UI work lands in unit D3. Mirrors how unit S2 was scoped. | User | 2026-08-30 |
| VD5 | **Structural spine + LLM enrichment, tagged by `source`.** The deterministic input-document artifacts (`source='structural'`) are always present when a section row exists. The `BaselineDeriver`'s existing per-section LLM call additionally returns a `realized_by` list (`source='llm'`), **filtered to the files the input document offered** — the model selects a subset, it does not introduce paths. Same input-gate as ADR 0048 §2: skipped or failed LLM call → structural only. This **extends [ADR 0048](../../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md) §1's drafter output contract** (prose → prose + edge list); recorded here as a VD citing 0048, not as an amendment (user's call, 2026-08-30). | User | 2026-08-30 |
| VD6 | **Edges are not versioned in v1.** The table holds the current edge set only; replaced wholesale per non-no-op re-derivation. D3's "which artifacts changed since the signed version" therefore degrades to "prose diff + current artifacts as context". Edge versioning is a named later refinement. | User | 2026-08-30 |
| VD7 | **Both read endpoints are session-cookie + org-membership auth, not PAT.** The ingest path stays PAT (runtime → backend, ADR 0044 style); the queries are for the hosted UI / a human. | User | 2026-08-30 |

## Constitutional Alignment

| Rule | How this spec complies |
|---|---|
| **Extend before create (A5/A7)** | Edge computation rides `assemble_input_document` + `BaselineDeriver.derive`; the report rides `post_baseline_section` + the existing spool + `POST /api/baseline/sections`; read fns mirror `get_baseline_section(s)`. One new table, no new spool, no new CLI subcommand. |
| **Seam / ADR discipline (K1)** | No seam change. The `BaselineDeriver.derive` return-type change is an internal helper contract; the prompt output-contract extension is recorded as VD5 citing ADR 0048. Two new public routes → `map/05` edit (in scope). |
| **Hosted app never executes (ADR 0015)** | Edges are computed in `agent-cli` from the runtime clone's `codebase-map.json`; the backend receives a list and stores it, resolving nothing. |
| **Deterministic vs LLM (ADR 0006)** | The `structural` edge set is deterministic and authoritative; the `llm` set is enrichment, tagged, and never on any trust path (D3's stale trigger is the deterministic `version` delta, not an edge). |
| **`LLMClient` seam** | Unchanged — the enrichment rides the `BaselineDeriver`'s existing `load_config(repo_root, agent="baseline_deriver")` client. |
| **Map updated with the wiring** | Step 8 updates `map/02` (the new module edge), `map/04` (the table contract), `map/05` (the two routes). |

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
