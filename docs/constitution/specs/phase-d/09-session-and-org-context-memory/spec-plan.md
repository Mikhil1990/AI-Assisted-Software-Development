# Spec Plan: Session & Organizational Context Memory

**Phase:** D — Product Surfaces
**Sequence:** D3
**Depends on:** [03-actor-chain-and-attribution](../03-actor-chain-and-attribution/spec-plan.md), [04-workspace-shell-and-navigation](../04-workspace-shell-and-navigation/spec-plan.md), [phase-c/01](../../phase-c/01-docs-bridge-index/spec-plan.md)
**Reference pattern:** Spotify Xirp — sessions that carry organizational context (who owns the upstream service, what depends on it, why it was built this way), auto-generate documentation that stays current, and hand that context to the next person or agent
**Status:** `built` · 2026-08-30 · unit P5 · `tasks/01`+`tasks/02` built 2026-08-24 (D1–D6); `tasks/03` — the dossier-binding trigger (D7/D8) + two-stage digest (D9) + `AGENT_REPO_ROOT` seam (D10) — built and verified 2026-08-30 ([ADR 0049](../../../../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md)): `sessions.dossier_id`/`input_digest` (migration `0019`), `api_open_dossier` opens the bound session, the closing go/no-go gate closes it + writes the Stage-1 deterministic digest inline, and enqueues the input-gated `write-session-digest` Stage-2 job (fail-open). Greenfield / multi-dossier / ad-hoc sessions remain deferred (ADR 0049 §1).

---

## Start here

- **2026-08-29 update (unit P5 Mode A):** `tasks/01`/`tasks/02` built the whole retrieval/digest/UI
  machinery but left it unreachable — no route, UI action, or command ever calls `open_session`.
  [ADR 0049](../../../../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md)
  closes that: **a session is bound 1:1 to a Feature Dossier** (opens with the dossier, closes with
  its Business-Stakeholder go/no-go gate), and the **digest is written in two stages** — the
  deterministic `render_digest` synchronously at close (never blocks), then an **input-gated LLM
  draft** as an async `write-session-digest` job (fail-open to the deterministic digest). D1 is
  narrowed by ADR 0049; D3/D5/D6 unchanged. `tasks/03` (Verified Decisions D7–D10) is the only work
  left — **Mode B**.
- All six original decisions were closed (Verified Decisions D1–D6 below), 2026-08-24.
- **v1 scope, in one sentence:** explicit user-opened/closed sessions; a digest is written to
  platform-side storage and projected into a local doc root so `build_index()` indexes it with no
  second retrieval path; unreviewed digests are retrievable but marked as such rather than gated;
  only Product Understanding retrieves digests; digests expire after N months; ownership/dependency
  context (scope item 7) is dropped for v1 — no CODEOWNERS/service-catalog source exists in this
  codebase to back it.
- `tasks/01` covers Implementation Plan steps 1–4 (session entity + lifecycle, digest writer,
  bridge indexing via the new doc root). `tasks/02` covers steps 5–7 (retrieval into Product
  Understanding, session/file-context UI, the review/correct-digest flow that D3's "optional with
  a marker" needs).
- **`tasks/01` is done and verified (2026-08-24)** — see
  [phase-d-implementation-log.md](../../../../status/phase-d-implementation-log.md)'s dated entry
  for exactly which criteria were live-verified (a real throwaway Postgres 16 container, an
  `alembic downgrade -1`/`upgrade head` round-trip, an end-to-end `agent-cli
  materialize-session-digests` run) versus test-only.
- **`tasks/02` is done and verified (2026-08-24)** — same log, next dated entry. One seam neither
  this spec's text nor `tasks/02` itself had settled: the three routes that touch
  `session-digests/*.md` at request time (`close`, digest `PATCH`, `/api/files/context`) need a
  real filesystem `repo_root`, and no per-org/per-repo path resolver exists anywhere else in this
  codebase (`repo_connections` only stores a `remote_url`). User-confirmed for this pass: a single
  `AGENT_REPO_ROOT` env var, read once at `create_app()` — local/single-repo deployments only; those
  three routes 503 cleanly when it's unset. A per-org resolver (e.g. a `repo_connections` column)
  is future scope if/when this ships to a real multi-repo hosted deployment.

---

## Problem

Every run starts cold. `context_snapshots` persists one `ContextBus` blob per run
(`db_sqlite.py:153`), and nothing reads it back except the UI showing that run's detail. A
second run on the same repo re-derives everything the first one learned, and a human picking up
where an agent left off gets a report and no thread.

The pieces to fix this are already built and pointed the other direction. Phase C's docs bridge
(`agent_core/context/docs_bridge.py`) links doc sections to the code files they discuss, and
`ProductUnderstandingAgent._load_synced_docs()` uses `docs_relevant_to_files()` to filter
*existing* docs down to the ones relevant to a diff. That is retrieval — reading the
organization's knowledge into a run. What is missing is the return path: a finished run leaving
something durable behind that the next run or the next person can read.

Xirp's claim is that this compounds — sessions accumulate institutional knowledge instead of
each starting from zero. This spec is that return path, built on the bridge rather than as a
second knowledge store.

---

## Planned Scope

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | A **session** as a first-class entity, spanning related runs | ✅ Built (tasks 01+03) | `sessions`/`session_runs` (migration `0010_sessions`; `dossier_id`/`input_digest` by `0019`); bound 1:1 to a Feature Dossier (D7/ADR 0049) — opened in `api_open_dossier`, closed by its go/no-go gate; 1–2 runs in v1 (D8, linked in `cmd_open_dossier`) |
| 2 | A durable digest written when a session ends | ✅ Built (tasks 01+03) | Two stages (D9/ADR 0049): `render_digest` deterministic synchronously at dossier close (`_close_bound_session_for_dossier`), then an input-gated LLM re-draft via the `write-session-digest` job (`cmd_write_session_digest`); fail-open to the deterministic digest |
| 3 | The digest is attributed | ✅ Built (task 01) | `sessions.opened_by`; `reviewed_by`/`reviewed_at` once task 02's review route lands |
| 4 | The next run on the same code sees prior digests | ✅ Built (task 02) | `product_understanding.py::_load_session_digests()`, mirrors `_load_synced_docs()`'s filtering |
| 5 | Digests are indexed into the docs bridge like any other doc | ✅ Built (task 01) | `docs_bridge.materialize_session_digests()` + extended `build_index()` call; **no second store** |
| 6 | A human can read the session history for a file or area | ✅ Built (task 02) | `GET /api/files/context`, `Sessions.tsx`/`SessionDetail.tsx`, `RunDetail.tsx`'s new "Session history" section |
| 7 | Ownership / dependency context surfaced in-session | — Dropped for v1 (D4) | No CODEOWNERS/service-catalog integration exists in this codebase to back it |
| 8 | Editing or correcting a digest | ✅ Built (task 02) | `PATCH /api/sessions/{id}/digest`; D3: optional, not a gate |
| 9 | Retrieval of existing docs into a run | ✅ Built | Phase C — `docs_relevant_to_files()`, wired into Product Understanding |
| 10 | A separate vector store or memory service | — | **Out of scope.** [ADR 0010](../../../../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md) settled "one engine, not two"; that reasoning applies here |
| 11 | Cross-org knowledge sharing | — | Out of scope; the org is the isolation boundary |

---

## Existing System Fit

This spec is small **if** it reuses the bridge, and large if it does not.

| Concern | Existing module | State |
|---|---|---|
| Doc section parsing | `agent_core/context/docs_bridge.py:52` `parse_sections()` | Splits Markdown into heading-delimited sections |
| File-mention resolution | `docs_bridge.py:119` `resolve_file_mentions()` | Frontmatter `files:` takes precedence, else substring match against `codebase-map.json` |
| Index build | `docs_bridge.py:195` `build_index(repo_root, doc_roots, db_path)` | Idempotent; replaces prior rows per doc |
| Relevance query | `docs_bridge.py:242` `docs_relevant_to_files(repo_root, files)` | Returns relevant sections, or `None` when unindexed → callers fall back to unfiltered |
| Bridge store | `.agent-docs-bridge.db` | `doc_sections` / `doc_section_files`, keyed on `(doc_section_qualified_name, code_file_path)` |
| Consumer | `agent_core/agents/product_understanding.py::_load_synced_docs()` | Already relevance-filters; the natural consumer of digests too |
| Per-run context | `agent_monitoring/db_sqlite.py:153,164` | `save_context_snapshot` / `get_context_snapshot` — one blob per run, write-mostly |
| Result models | `agent_core/context/context_bus.py` | `ProductUnderstandingContext`, `CodeCorrectionResult`, `FeaturePlanResult`, `FeatureBuildResult` — the raw material of a digest |
| Incident postmortems | `agent_core/agents/incident_learning.py::_parse_postmortem` | **The precedent**: an agent already writes a durable Markdown artifact with `files:` frontmatter that the bridge indexes |
| Bridge refresh hook | `scripts/hooks/docs_bridge_refresh.py` | Rebuilds the index on Stop — the mechanism a new digest would ride |

**The cheapest correct design:** a session digest is a Markdown document with `files:`
frontmatter, written where the bridge already walks, indexed by `build_index()`, and retrieved
by `docs_relevant_to_files()`. Incident Learning already does exactly this for postmortems. The
work is the writer, the session entity, and the UI — not a memory system.

---

## Functional Behavior (proposed)

```
Ana starts work on the checkout service
  → a session opens, spanning the runs she triggers
  → Product Understanding loads: relevant docs (Phase C, built)
                              + digests from prior sessions touching these files (new)
  → runs happen; artifacts and decisions accumulate on the session
  → session ends (explicitly, or after inactivity)
  → a digest is written: what was investigated, what changed, what was decided,
    what is still open — with files: frontmatter naming the code it concerns
  → indexed into the docs bridge
  → next week, Ben touches the same files
      → his run surfaces Ana's digest
      → the file's session history is readable in the UI
```

---

## API Contract (proposed)

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/sessions` | Sessions for the org, filterable by repo/file/actor |
| `GET` | `/api/sessions/{id}` | Digest, member runs, participants |
| `POST` | `/api/sessions/{id}/close` | End it and write the digest |
| `PATCH` | `/api/sessions/{id}/digest` | Correct the digest — only if scope item 8 ships |
| `GET` | `/api/files/context?path=…` | Digests and doc sections touching a path — powers item 6 |

**Since [ADR 0049](../../../../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md):**
no *new* route opens a session — `api_open_dossier` opens one, and the dossier-close path closes it
and writes the Stage-1 digest inline. Stage 2 runs as a `write-session-digest` **job** (via
`create_job`, like `open-dossier`), not a route. `POST /api/sessions/{id}/close` and
`PATCH /api/sessions/{id}/digest` (built in `tasks/02`) remain for manual re-materialisation and the
optional human review.

---

## Data Changes

- `sessions` — `(id, org_id, repo, title, opened_by, opened_at, closed_at, digest_markdown,
  digest_path, reviewed_by, reviewed_at, expires_at)` — built by `tasks/01` migration `0010`.
  **`tasks/03` adds** `dossier_id` (nullable, unique — the bound dossier, D7) and `input_digest`
  (nullable — the Stage-2 gate, D9).
- `session_runs` — `(session_id, run_id)` — a run belongs to at most one session (D8: populated from
  the dossier's runs).

The digest itself is **a file in the repo's doc tree**, not a database blob — that is what makes
it indexable by the existing bridge and readable by a human without the product. Where exactly
it is written is Decision 2.

No change to `.agent-docs-bridge.db`'s schema; digests are ordinary doc sections.

---

## Contracts (proposed)

- **One knowledge store.** Digests go through `docs_bridge.build_index()`. A second retrieval
  path is the failure this spec must avoid — the same argument as
  [ADR 0010](../../../../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md).
- **Degrade like Phase C already does.** `docs_relevant_to_files()` returns `None` when
  unindexed and callers fall back to unfiltered. Digest retrieval must fail the same way:
  missing memory degrades quality, never breaks a run.
- **Every digest is attributed and dated** ([03](../03-actor-chain-and-attribution/spec-plan.md)),
  and says whether a human reviewed it.
- **A digest is evidence, not instruction.** It informs a later run; it does not carry authority
  over the product rules or the constitution.

---

## Risks & Open Questions

- **RESOLVED 2026-08-29 (D7 / [ADR 0049](../../../../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md)) — nothing opened a session.**
  `open_session` (DB layer, `tasks/01`) existed and was tested, but no route/UI/command called it;
  the only session creation path was `db.open_session` direct from CLI/tests, so
  `SessionDetail.tsx`'s "Close session" button was reachable only for an out-of-band session. D1
  named the boundary (explicit, not a timer) but never the surface. **Fix:** a session is bound 1:1
  to a Feature Dossier — opened in `api_open_dossier`, closed on the dossier-close path. `tasks/03`.
  Found during `tasks/02`'s implementation (2026-08-24); see
  [phase-d-implementation-log.md](../../../../status/phase-d-implementation-log.md)'s dated entry for
  the full context.
- **Compounding errors.** The whole value is that digests feed later runs — which means a wrong
  digest silently degrades every future run on those files. This is the strongest argument for
  human review (scope item 8) being in v1, not deferred.
- **Doc-tree pollution.** Auto-written digests in a customer's repo is a real intrusion; keeping
  them outside the repo means the bridge cannot index them without a second doc root.
- Retrieval quality: `resolve_file_mentions()` substring-matches against known files. Fine for
  hand-written docs with explicit frontmatter; noisier for generated prose unless the writer
  always emits `files:` frontmatter — which it should.
- **Ownership is not modelled anywhere.** Xirp's "who owns the upstream service" has no source
  in this system. Either it comes from an external source (CODEOWNERS, a service catalog) or
  scope item 7 stays partial and honest.
- Session boundaries are ambiguous. Too coarse and a digest is a useless summary of everything;
  too fine and there are hundreds of thin ones.

---

## Implementation Plan

| # | Step | Files touched | Done when |
|---|---|---|---|
| 0 | Resolve the decisions below | — | ✅ Done 2026-08-24 — see Verified Decisions |
| 1 | `sessions` / `session_runs` in both backends | `agent_monitoring/db_sqlite.py`, `db_postgres.py` | ✅ Done — migration `0010_sessions`, verified against SQLite + a throwaway Postgres 16 |
| 2 | Open/close lifecycle + run association | `agent_monitoring/db_sqlite.py`/`db_postgres.py`/`db.py` (DB layer only — the API route is task 02) | ✅ Done — `open_session`/`close_session`/`add_run_to_session` (rejects a run already claimed by another session) |
| 3 | Digest writer, modelled on `_parse_postmortem`'s artifact | `agent_core/agents/session_digest.py` | ✅ Done — `render_digest`, deterministic, no LLM call |
| 4 | Index digests via the existing bridge | `agent_core/context/docs_bridge.py` (`materialize_session_digests`), `agent_core/cli.py` (`materialize-session-digests` subcommand) | ✅ Done — a materialized digest is retrievable via `docs_relevant_to_files()`; `DEFAULT_DOC_ROOTS` unchanged. **Not yet wired to `docs_bridge_refresh.py`'s Stop hook or to `close_session`'s API route** — task 02 |
| 5 | Retrieval into Product Understanding | `agent_core/agents/product_understanding.py` | ✅ Done — `_load_session_digests`, degrades to `[]` when unindexed |
| 6 | Session views + file context view | `frontend/src/pages/` | ✅ Done — `Sessions.tsx`, `SessionDetail.tsx`, `RunDetail.tsx`'s new session-history section |
| 7 | *(conditional)* review/correct a digest | `api.py`, UI | ✅ Done — `PATCH /api/sessions/{id}/digest`, `SessionDetail.tsx`'s edit-and-save |
| 8 | `sessions.dossier_id` + `sessions.input_digest` columns; open a session in `api_open_dossier`, close it on the dossier-close path, link runs where `set_dossier_primary_run_id` is called | new Alembic revision, `agent_monitoring/db_*.py`, `agent_monitoring/api.py`, `agent_core/cli.py` | ✅ Done (task 03) — migration `0019_session_dossier_binding` (both backends, SQLite + PG-16 verified, downgrade/upgrade round-trip); `open_session(dossier_id=…)` in `api_open_dossier`; `_close_bound_session_for_dossier` on the `api_approve` dossier-close path; runs linked in `cmd_open_dossier` |
| 9 | `write-session-digest` job + `agent_core` entry point: assemble input document, compute `input_digest`, no-op on match, else LLM re-draft + write back | `agent_core/cli.py`, `agent_core/agents/session_digest.py` (+ `agent_core/prompts/session_digest/`) | ✅ Done (task 03) — `cmd_write_session_digest` + `write-session-digest` subparser (the orchestrator dispatches any action string; no registry to edit); an unchanged re-run makes zero LLM calls; a changed run replaces the body via `splice_llm_body` keeping the frontmatter, `reviewed` stays false; every failure path leaves the Stage-1 digest |
| 10 | fail-open + degradation checks | — | ✅ Done (task 03) — no LLM config → dossier close still succeeds, digest is the deterministic one; job draft/ingest failure exits 0; `AGENT_REPO_ROOT` unset → gate still returns 200, materialisation skipped with a warning |

### The invariant to encode in code, not prompt

Digest retrieval reuses `docs_relevant_to_files()`. A parallel retrieval path — a second index,
a separate embedding store, a bespoke query — is the regression, and it is the exact mistake
[ADR 0010](../../../../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md)
was written about.

---

## Decisions Required Before Implementation

**No open decisions left.** D1–D6 closed 2026-08-24; **D7–D10 closed 2026-08-29** (unit P5 Mode A —
[ADR 0049](../../../../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md)),
resolving the "nothing opens a session" gap `tasks/01`/`tasks/02` surfaced. `tasks/03` is Mode B.

| # | Decision | Options | Why it can't be defaulted |
|---|---|---|---|
| 1 | ~~**What defines a session's boundary?**~~ **RESOLVED 2026-08-24 — see Verified Decisions** | Explicit open/close by the user; per-PR/branch; inactivity timeout; per-run (no grouping) | Determines whether digests are useful or noise, and whether users must manage a concept at all |
| 2 | ~~**Where does a digest live?**~~ **RESOLVED 2026-08-24 — see Verified Decisions** | In the customer's repo doc tree (indexable, intrusive); platform-side with a second doc root; both | Writing into a customer repo is a product decision with a consent question attached |
| 3 | ~~**Is human review required before a digest feeds later runs?**~~ **RESOLVED 2026-08-24 — see Verified Decisions** | Required; optional with an unreviewed marker; not required | The compounding-error risk. Requiring review adds a gate to a loop that already has one ([phase-2/04](../../phase-2/04-spec-approval-ui/spec-plan.md)'s approval-fatigue concern) |
| 4 | ~~**Where does ownership context come from?**~~ **RESOLVED 2026-08-24 — see Verified Decisions** | CODEOWNERS; an external service catalog; org-declared; drop scope item 7 | The reference pattern's most-cited value has no data source here. Claiming it without one produces a plausible, wrong answer |
| 5 | ~~**Which agents consume digests?**~~ **RESOLVED 2026-08-24 — see Verified Decisions** | Product Understanding only (one seam, matches Phase C); all agents | Product Understanding is the established context loader; widening it multiplies prompt size and cost |
| 6 | ~~**Retention**~~ **RESOLVED 2026-08-24 — see Verified Decisions** | Keep all; expire after N months; supersede on conflict | Old digests describing code that has since changed are actively misleading — and there is no mechanism to notice |

---

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|---------------|------|
| D1 | **Session boundary is explicit open/close by the user.** Matches the API Contract already sketched here (`POST /api/sessions/{id}/close`). No inactivity-timeout heuristic, no per-PR/branch derivation — a session can span multiple PRs or none | User | 2026-08-24 |
| D2 | **A digest lives platform-side, indexed via a second doc root.** Stored in the monitoring backend, materialized into a local doc-root directory (e.g. alongside `.agent-docs-bridge.db`) before `build_index()` runs — same one-engine index, no second retrieval path, just one more root directory `build_index()` walks. No commit-back-to-customer-repo workflow is built; that would need a write path this system doesn't have, and conflicts with [ADR 0015](../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)'s read-only, evicted-after-run cache in hosted mode | User | 2026-08-24 |
| D3 | **Human review is optional; unreviewed digests are retrievable but marked unreviewed.** Retrieval and the file-context UI (scope item 6) surface the marker so the compounding-error risk (Risks & Open Questions) stays visible rather than gating every session close — a second mandatory gate, on top of the existing pre-apply patch gate, is the approval-fatigue failure [phase-2/04](../../phase-2/04-spec-approval-ui/spec-plan.md) already named | User | 2026-08-24 |
| D4 | **Scope item 7 (ownership/dependency context) is dropped for v1.** No CODEOWNERS parsing, service-catalog integration, or org-declared ownership model exists anywhere in this codebase today. Per the spec's own warning, claiming ownership context with no real data source produces a plausible, wrong answer — worse than staying silent on it | User | 2026-08-24 |
| D5 | **Only Product Understanding consumes digests.** It is the established context-loader seam (`_load_synced_docs()`), matching the spec's "small if it reuses the bridge" framing. Widening to all agents is deferred — no other agent has an established doc-retrieval seam to extend, and it would multiply prompt size/cost across the loop for a v1 feature | User | 2026-08-24 |
| D6 | **Digests expire after N months.** A simple time-based cutoff at retrieval/index time — no conflict-detection mechanism exists in this codebase, and building one ("supersede on conflict") is new scope beyond the digest writer. "Keep all" was rejected because the spec's own Risks section flags stale digests as actively misleading with no mechanism to notice; expiry is the cheapest fix that addresses it | User | 2026-08-24 |
| D7 | **A session is bound 1:1 to a Feature Dossier** ([ADR 0049](../../../../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md)). It opens in `api_open_dossier` alongside `create_dossier`, and closes on the dossier-close path (`_approve_dossier_gate` → `db.close_dossier`). `sessions` gains a nullable, unique `dossier_id`. This is the **surface** D1 never named — D1's "explicit human act, never a timer" intent is preserved (opening a dossier is that act); D1's implied standalone open/close control is rejected (a new concept to manage; a forgotten-open session produces nothing). Standalone `POST /api/sessions/{id}/close` stays for manual re-materialisation. **Out of scope:** multi-dossier sessions, ad-hoc/no-dossier sessions, greenfield | User (ADR 0049) | 2026-08-29 |
| D8 | **`session_runs` holds the dossier's runs — one or two in v1.** `add_run_to_session` is called wherever `set_dossier_primary_run_id` is, plus at the section-10 Feature-Build-run lookup. A one-run session's digest is thin but still carries what the run record does not (ratified sections, who ratified, closing-gate outcome). Richer multi-run sessions are a later unit | User (ADR 0049) | 2026-08-29 |
| D9 | **The digest is written in two stages** ([ADR 0049](../../../../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md) §3). **Stage 1:** deterministic `render_digest` runs synchronously in the dossier-close path — a digest always exists the moment a dossier closes; close never blocks on or fails because of digest generation. **Stage 2:** dossier close enqueues a `write-session-digest` job (`create_job`, run as `agent-cli` by the orchestrator per ADR 0015 — not an LLM call on the hosted request path). The job assembles a deterministic input document from the linked runs' `ContextBus` + the dossier's ratified sections, computes `input_digest = sha256(canonical_json + "\n" + prompt_version)`, **no-ops if it matches the stored `sessions.input_digest`**, else drafts the four narrative sections with an `LLMClient` (config seam `load_config(repo_root, agent="session_digest")`), keeps the deterministic frontmatter, and `PATCH`es the digest back (`reviewed` stays false — a re-draft is not a review). **Fail-open:** no credentials / job failure / ingest failure → the Stage-1 digest stands. Pure-deterministic was rejected by the user (mis-summarises both ways); single-LLM-every-close was rejected (churn, per ADR 0048 §2); synchronous LLM at close was rejected (blocks close, LLM on the hosted path) | User (ADR 0049) | 2026-08-29 |
| D10 | **The `AGENT_REPO_ROOT` single-repo seam stays the v1 limit.** The three request-time routes 503 when it is unset (built 2026-08-24). A per-org/per-repo repo-root resolver (e.g. a `repo_connections` column keyed on the dossier's `repo_connection_id`) is a separate unit, scheduled if/when a multi-repo hosted deployment needs one — not P5 scope. Implementation-shape; no ADR | User | 2026-08-29 |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **One engine, not two** | [ADR 0010](../../../../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md) — digests ride the existing bridge |
| **Anti-bloat** | Reuses `parse_sections`/`build_index`/`docs_relevant_to_files` and the postmortem-artifact precedent |
| **Docs layering** | A digest is an observation of what happened, not a decision — it never replaces an ADR ([ADR 0004](../../../../decisions/0004-docs-layered-by-volatility-and-audience.md)) |

---

## Success Criteria

- [x] A finished session leaves a digest a human can read and act on
- [x] A later run on the same files surfaces that digest
- [x] Digests are retrieved through the existing bridge, with no second index
- [x] A missing or unbuilt index degrades quality without breaking a run
- [x] Every digest names its author — human, agent, or both — and whether it was reviewed
- [x] **(task 03)** Opening a Feature Dossier opens a session bound to it; closing the dossier (the
  go/no-go gate) closes the session and writes a deterministic digest **synchronously** — dossier
  close never fails on digest generation *(verified 2026-08-30 via `TestClient` — `api_open_dossier`
  creates the bound `sessions` row; approving the closing `feature_scope` gate returns 200, closes the
  session, and `digest_markdown` with the four headings + `reviewed: false` exists immediately; gate
  still returns 200 with `AGENT_REPO_ROOT` unset, digest not materialised, warning logged)*
- [x] **(task 03)** A closed dossier whose linked runs' context is unchanged from a prior close
  triggers **zero** LLM calls for the digest (the input-digest gate holds) *(verified — second
  `agent-cli write-session-digest` run with a `RaisingLLM` that asserts on call: no call, digest
  byte-unchanged; `sessions.input_digest` non-null after the first run)*
- [x] **(task 03)** With an LLM configured, a closed dossier's digest body is replaced by the LLM
  draft within one job cycle, `reviewed` stays `false`, and `docs_relevant_to_files` returns the
  redrafted text; with **no** LLM configured, the deterministic digest stands and the run still
  completes *(verified — fake `LLMClient` draft spliced into the body, Stage-1 frontmatter
  byte-identical, `reviewed_by` still null; no-creds path exits 0 leaving the Stage-1 digest)*

---

## Review Notes

When picked up: check that exactly one retrieval path exists. If a second index, store, or
query path appeared for digests, the spec failed regardless of how well the feature works —
that is the divergence [ADR 0010](../../../../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md)
already had to be written to undo once.
