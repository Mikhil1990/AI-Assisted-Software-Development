# Spec Plan: Session & Organizational Context Memory



**Status:** `built` · 2026-08-30 · unit P5 · `tasks/01`+`tasks/02` built 2026-08-24 (D1–D6); `tasks/03` — the dossier-binding trigger (D7/D8) + two-stage digest (D9) + `AGENT_REPO_ROOT` seam (D10) — built and verified 2026-08-30 ([ADR 0049](../../../../decisions/0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md)): `sessions.dossier_id`/`input_digest` (migration `0019`), `api_open_dossier` opens the bound session, the closing go/no-go gate closes it + writes the Stage-1 deterministic digest inline, and enqueues the input-gated `write-session-digest` Stage-2 job (fail-open). Greenfield / multi-dossier / ad-hoc sessions remain deferred (ADR 0049 §1).

---

## Start here

This spec adds durable session digests that persist knowledge across runs. Sessions are bound 1:1 to a Feature Dossier and close with a deterministic digest, optionally refined by an async LLM pass. Digests are written as markdown files, indexed by the existing docs bridge, and later runs retrieve them via the same bridge. Only Product Understanding consumes these digests, and they expire after a configurable number of months. The feature is limited to a single‑repo deployment using `AGENT_REPO_ROOT`.

---

## Review Notes

When picked up: check that exactly one retrieval path exists. If a second index, store, or
query path appeared for digests, the spec failed regardless of how well the feature works —
that is the divergence [ADR 0010](../../../../decisions/0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md)
already had to be written to undo once.

## Verified Decisions

| # | Decision | Where recorded |
|---|---|---|
| D10 | **The `AGENT_REPO_ROOT` single-repo seam stays the v1 limit.** The three request-time routes 503 when it is unset (built 2026-08-24). A per-org/per-repo repo-root resolver (e.g. a `repo_connections` column keyed on the dossier's `repo_connection_id`) is a separate unit, scheduled if/when a multi-repo hosted deployment needs one — not P5 scope. Implementation‑shape; no ADR | User | 2026-08-29 |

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

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
