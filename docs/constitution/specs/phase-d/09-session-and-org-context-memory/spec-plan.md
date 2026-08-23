# Spec Plan: Session & Organizational Context Memory

**Phase:** D — Product Surfaces
**Sequence:** D3
**Depends on:** [03-actor-chain-and-attribution](../03-actor-chain-and-attribution/spec-plan.md), [04-workspace-shell-and-navigation](../04-workspace-shell-and-navigation/spec-plan.md), [phase-c/01](../../phase-c/01-docs-bridge-index/spec-plan.md)
**Reference pattern:** Spotify Xirp — sessions that carry organizational context (who owns the upstream service, what depends on it, why it was built this way), auto-generate documentation that stays current, and hand that context to the next person or agent
**Status:** ❌ Not built — forward spec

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
| 1 | A **session** as a first-class entity, spanning related runs | ❌ Not built | Reserved in [04](../04-workspace-shell-and-navigation/spec-plan.md) Decision 3 |
| 2 | A durable digest written when a session ends | ❌ Not built | What was investigated, what was decided, what is still open |
| 3 | The digest is attributed | ❌ Not built | Humans and agents both, per [03](../03-actor-chain-and-attribution/spec-plan.md) |
| 4 | The next run on the same code sees prior digests | ❌ Not built | The compounding claim; extends `docs_relevant_to_files()`'s filtering |
| 5 | Digests are indexed into the docs bridge like any other doc | ❌ Not built | Reuses `build_index()`; **no second store** |
| 6 | A human can read the session history for a file or area | ❌ Not built | "Why is this shaped this way?" answered from past sessions |
| 7 | Ownership / dependency context surfaced in-session | 🟡 Partial | The codebase map has dependencies; *ownership* is not modelled anywhere |
| 8 | Editing or correcting a digest | ❌ Not built | An unreviewed agent-authored digest that feeds later runs compounds errors too |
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

---

## Data Changes

- `sessions` — `(id, org_id, repo, title, opened_by, opened_at, closed_at, digest_path)`
- `session_runs` — `(session_id, run_id)`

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
| 0 | Resolve the decisions below | — | Answers recorded here |
| 1 | `sessions` / `session_runs` in both backends | `agent_monitoring/db_sqlite.py`, `db_postgres.py` | Runs can be grouped |
| 2 | Open/close lifecycle + run association | `agent_monitoring/api.py`, `agent_core/` | Every run belongs to at most one session |
| 3 | Digest writer, modelled on `_parse_postmortem`'s artifact | `agent_core/agents/` | Markdown + `files:` frontmatter, attributed |
| 4 | Index digests via the existing bridge | `agent_core/context/docs_bridge.py` (doc roots), `scripts/hooks/docs_bridge_refresh.py` | A new digest is retrievable with no new store |
| 5 | Retrieval into Product Understanding | `agent_core/agents/product_understanding.py` | Prior digests appear alongside synced docs; unindexed degrades cleanly |
| 6 | Session views + file context view | `frontend/src/pages/` | Session history readable per file |
| 7 | *(conditional)* review/correct a digest | `api.py`, UI | A reviewed digest is marked as reviewed |

### The invariant to encode in code, not prompt

Digest retrieval reuses `docs_relevant_to_files()`. A parallel retrieval path — a second index,
a separate embedding store, a bespoke query — is the regression, and it is the exact mistake
[ADR 0010](../../../../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md)
was written about.

---

## Decisions Required Before Implementation

**STOP.** Ask; do not default.

| # | Decision | Options | Why it can't be defaulted |
|---|---|---|---|
| 1 | **What defines a session's boundary?** | Explicit open/close by the user; per-PR/branch; inactivity timeout; per-run (no grouping) | Determines whether digests are useful or noise, and whether users must manage a concept at all |
| 2 | **Where does a digest live?** | In the customer's repo doc tree (indexable, intrusive); platform-side with a second doc root; both | Writing into a customer repo is a product decision with a consent question attached |
| 3 | **Is human review required before a digest feeds later runs?** | Required; optional with an unreviewed marker; not required | The compounding-error risk. Requiring review adds a gate to a loop that already has one ([phase-2/04](../../phase-2/04-spec-approval-ui/spec-plan.md)'s approval-fatigue concern) |
| 4 | **Where does ownership context come from?** | CODEOWNERS; an external service catalog; org-declared; drop scope item 7 | The reference pattern's most-cited value has no data source here. Claiming it without one produces a plausible, wrong answer |
| 5 | **Which agents consume digests?** | Product Understanding only (one seam, matches Phase C); all agents | Product Understanding is the established context loader; widening it multiplies prompt size and cost |
| 6 | **Retention** | Keep all; expire after N months; supersede on conflict | Old digests describing code that has since changed are actively misleading — and there is no mechanism to notice |

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **One engine, not two** | [ADR 0010](../../../../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md) — digests ride the existing bridge |
| **Anti-bloat** | Reuses `parse_sections`/`build_index`/`docs_relevant_to_files` and the postmortem-artifact precedent |
| **Docs layering** | A digest is an observation of what happened, not a decision — it never replaces an ADR ([ADR 0004](../../../../decisions/0004-docs-layered-by-volatility-and-audience.md)) |

---

## Success Criteria

- [ ] A finished session leaves a digest a human can read and act on
- [ ] A later run on the same files surfaces that digest
- [ ] Digests are retrieved through the existing bridge, with no second index
- [ ] A missing or unbuilt index degrades quality without breaking a run
- [ ] Every digest names its author — human, agent, or both — and whether it was reviewed

---

## Review Notes

When picked up: check that exactly one retrieval path exists. If a second index, store, or
query path appeared for digests, the spec failed regardless of how well the feature works —
that is the divergence [ADR 0010](../../../../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md)
already had to be written to undo once.
