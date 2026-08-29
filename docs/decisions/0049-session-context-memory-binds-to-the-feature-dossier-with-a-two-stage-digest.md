# 0049. Session context memory binds to the Feature Dossier, and its digest is written in two stages

**Status:** Accepted
**Date:** 2026-08-29
**Amends:** [phase-d/09](../constitution/specs/phase-d/09-session-and-org-context-memory/spec-plan.md)
Verified Decision **D1** — its "a session is a concept the user explicitly opens and closes" is
narrowed: the user's explicit act is *opening a dossier*, and the session is bound to it. D3, D5, D6
are unchanged; D2 (platform-side storage, a second doc root) is unchanged.
**Builds on:** [ADR 0040](0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md)
(the Feature Dossier is the primary work object for changing an existing product),
[ADR 0022](0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md) (the built
dossier: sections + persona gates + open/close lifecycle),
[ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md) (LLM/agent work runs in the
runtime, the backend receives and stores),
[ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md) (the
input-gated LLM drafting pattern this reuses),
[ADR 0010](0010-codebase-memory-mcp-replaces-graphify-as-map-generator.md) (one knowledge index, not
two — digests ride the existing docs bridge).
**Scopes:** unit **P5** / spec [phase-d/09](../constitution/specs/phase-d/09-session-and-org-context-memory/spec-plan.md)
— `tasks/03` (new). `tasks/01` and `tasks/02` (built and verified 2026-08-24) are unchanged; this ADR
gives their machinery the trigger it never had.

## Context

Unit P5's `tasks/01` and `tasks/02` shipped 2026-08-24: the `sessions` / `session_runs` schema, the
deterministic digest writer (`agent_core/agents/session_digest.py::render_digest`),
`docs_bridge.materialize_session_digests()`, retrieval into `ProductUnderstandingAgent`
(`_load_session_digests`), the `/api/sessions*` routes, the Sessions UI, and the optional review flow.
All verified.

**Nothing opens a session.** `open_session` exists in both DB backends and is tested, but no route, no
UI action, and no CLI or IDE command calls it. The only way a session is created today is a direct
`db.open_session` in a test. Both implementation-log entries flagged this explicitly as *"genuinely
unscoped by this spec, not deferred by choice"*. The feature is complete machinery with no input.

D1 resolved the *boundary* question to "explicit open/close by the user — no inactivity timeout, no
per-PR/branch derivation" but never named the **surface**: where the user performs that explicit act.
Three candidates were on the table — a standalone "Start session" control, auto-open on the first run
per `(org, repo)`, or binding to an existing unit of work.

Since D1 was written, [ADR 0040](0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md)
promoted the **Feature Dossier** from an onboarding fixture to *the* primary work object for changing
an existing product: a change set amending named baseline sections, with persona ratification gates, an
explicit open (`POST /api/orgs/{org}/repos/{repo}/dossiers`) and an explicit close (the Business
Stakeholder's closing go/no-go gate). It already has the exact lifecycle a session needs, and it is
already what a run, an approval queue, and a fleet view are *about*.

A second question was open: the digest writer is a deterministic template over each run's
`ContextBus`. In practice that template mis-summarises in both directions — it can report "nothing
decided" when a status field was never flipped though the work was done, or the reverse. A free-form
LLM pass reads truer, but writing fresh prose on every close walks into the churn problem
[ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md) §2
already had to solve for baselines.

## Decision

### 1. A session is bound one-to-one to a Feature Dossier

There is no standalone session concept for a user to manage. When a dossier opens, a session opens
with it; when the dossier closes, the session closes and its digest is written. `sessions` gains a
nullable, unique `dossier_id`. `api_open_dossier` opens the session in the same handler that calls
`create_dossier`; the dossier-close path (`_approve_dossier_gate` → `db.close_dossier`) closes it.

This preserves D1's intent — a session exists because a human performed an explicit, deliberate act,
never because a timer fired — while giving that act a surface that already exists. It rejects D1's
literal "standalone open/close control" reading (see *Rejected alternatives*).

`session.title` is the dossier's title/PR; `session.opened_by` is the dossier opener;
`session.repo` is the dossier's repo connection.

**Out of scope for P5:** a session spanning multiple dossiers, a session for ad-hoc runs outside any
dossier, and greenfield (no-dossier) sessions. Those need their own unit if wanted. A session is a
dossier's memory, nothing wider.

### 2. `session_runs` holds the dossier's runs — one or two in v1

The `open-dossier` sequencing job produces one run (`primary_run_id`, set by
`set_dossier_primary_run_id`). When section 10 evidence comes from a Feature Build run for the same
PR, that run is linked too. So a v1 session spans **one or two runs**. `add_run_to_session` is called
wherever `set_dossier_primary_run_id` is (and at the section-10 lookup). The digest is thin when a
dossier spans one run — it still carries value the run record does not: which sections ratified, who
ratified them, and what closing gate decided. Richer multi-run sessions are a later unit, not a v1
gap.

### 3. The digest is written in two stages: deterministic immediately, LLM draft asynchronously

**Stage 1 — synchronous, at dossier close, hosted-side, no LLM.** `render_digest` as built today: a
deterministic template over the linked runs' `ContextBus`, producing valid frontmatter (`files:`,
`session_id`, attribution, `reviewed: false`) and the four body headings. Runs inline in the close
path, `materialize_session_digests` + `build_index` follow. **A digest always exists the moment a
dossier closes** — dossier close never blocks on, and never fails because of, digest generation.

**Stage 2 — asynchronous job, in the runtime, input-gated, LLM.** Dossier close enqueues a
`write-session-digest` job (via `create_job`, executed by the orchestrator as `agent-cli`, per
ADR 0015 — the hosted backend does not make the LLM call itself). The job:

1. Assembles a **deterministic input document** for the session — a canonical-JSON dict from the
   linked runs' `ContextBus` result models (`ProductUnderstandingContext`, `CodeCorrectionResult`,
   `FeaturePlanResult`, `FeatureBuildResult`, `change_impact_report`) plus the dossier's ratified
   sections and gate resolutions.
2. Computes `input_digest = "sha256:" + sha256(canonical_json(input_document) + "\n" + prompt_version)`,
   where `prompt_version` is a marker in the digest prompt template. `sessions` gains a nullable
   `input_digest` column.
3. **If the stored `sessions.input_digest` equals the computed one, the job is a no-op** — no LLM
   call, the Stage-1 (or a prior Stage-2) digest stands, `version`/materialisation untouched. This is
   the gate: a re-run over unchanged inputs costs nothing.
4. Otherwise it drafts the four narrative sections with an `LLMClient` (model/provider via the
   existing per-agent config seam, `load_config(repo_root, agent="session_digest")`), keeps the
   deterministic frontmatter, and `PATCH`es the digest back through the existing
   `/api/sessions/{id}/digest` path (which re-materialises). `reviewed` **stays false** — a re-draft
   is not a review.

**Fail-open.** If no LLM credentials are configured, or the job fails, or the ingest `PATCH` fails,
the Stage-1 deterministic digest remains in place and retrieval keeps working. This is deliberately
*unlike* [ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
§4's hard-fail for onboarding: onboarding is a provisioning step where a silent empty result is the
worse outcome, whereas a dossier close is a user action mid-review and must not be held hostage to a
model call. D3's optional human review and the `reviewed` marker are the backstop against a poor LLM
draft.

### 4. Everything else is unchanged

Storage (D2 — platform-side, materialised into the `session-digests/` doc root), the consuming agent
(D5 — Product Understanding only), retention (D6 — `SESSION_DIGEST_RETENTION_MONTHS`), the
degrade-to-empty contract, the "one index, not two" invariant, and "a digest is evidence, not
instruction" all stand exactly as `tasks/01`/`tasks/02` built them.

The `AGENT_REPO_ROOT` single-repo seam stays the v1 limit (recorded as a Verified Decision on the
spec, not in this ADR). A per-org/per-repo repo-root resolver is a separate unit if a multi-repo
hosted deployment needs one.

## Rejected alternatives

- **A standalone "Start session" control** in the web UI / `agent-cli` / IDE (D1's literal reading).
  Rejected: it introduces a new concept every user has to learn and manage, a session opened and
  never closed silently produces nothing, and it duplicates open/close lifecycle the dossier already
  has. Binding to the dossier gives the same explicit-human-act guarantee with zero new surface.
- **Auto-open a session on the first run per `(org, repo)`**, close on inactivity or explicit action.
  Rejected: revives the inactivity-timeout heuristic D1 deliberately pushed away, and a session
  keyed only on a repo spans unrelated pieces of work, producing exactly the "useless summary of
  everything" failure the spec's own Risks section names.
- **Keep the digest purely deterministic** (no LLM). Rejected by the product owner: the template
  mis-summarises in both directions (work done but a status field not flipped; or the reverse), and
  the digest is meant to be something a human reads and trusts.
- **A single LLM pass on every dossier close, no gate.** Rejected: LLM output varies run to run, so
  every re-materialisation would rewrite the digest and re-surface it as changed — the churn
  [ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md) §2
  rejected — plus an unnecessary cost on every close.
- **Draft the digest synchronously in the API close handler.** Rejected: it makes dossier close block
  on an LLM call, puts an LLM call on the hosted request path (ADR 0015 keeps that work in the
  runtime), and gives close a new failure mode. The two-stage split removes all three.
- **Hard-fail dossier close when no model is configured** (mirroring ADR 0048 §4). Rejected: see §3
  — a close is a mid-review user action, not provisioning.

## Consequences

- **Unit P5 becomes buildable (Mode B).** `tasks/03` is written against this ADR: the
  `dossier_id`/`input_digest` columns + migration, the open/close wiring, the `write-session-digest`
  job and its handler, the input-document assembler, and the LLM prompt template. `tasks/01` and
  `tasks/02` are the machinery it drives; neither is reopened.
- **A new migration** (next free revision — verify `alembic heads` at task start; `0018` is taken by
  phase-d/10) adds `sessions.dossier_id` (nullable text, unique) and `sessions.input_digest`
  (nullable text). Additive, no backfill — existing sessions (test-only) get null and fall through to
  Stage-1 behaviour.
- **`api_open_dossier` and the dossier-close path each gain one call** (`open_session` /
  `close_session` + `add_run_to_session` + `create_job`). The standalone `POST /api/sessions/{id}/close`
  route built in `tasks/02` stays for manual re-materialisation but is no longer the primary path.
- **A new job action `write-session-digest`** and its `agent_core` entry point. The orchestrator
  already runs `open-dossier` jobs the same way; this is a sibling.
- **A new prompt template** `agent_core/prompts/session_digest/{system,user}.md` with a
  `prompt_version` marker, and an `assemble_session_input_document` +
  `compute_session_input_digest` pair (in `session_digest.py` or a sibling module).
- **The digest a user sees right after closing a dossier may be replaced** within a job cycle by the
  LLM draft. The UI shows the digest it has; no "regenerating…" state is required for v1 (the change
  is monotonic — deterministic → drafted — and `reviewed` is false throughout).
- **`spec-ontology.md` / the vision document layer are untouched** — a session digest is still an
  `observed` artifact, never a ratified one, and never replaces an ADR.
- **Greenfield and multi-dossier sessions are now explicitly deferred**, recorded in
  [status/not-built.md](../status/not-built.md).
