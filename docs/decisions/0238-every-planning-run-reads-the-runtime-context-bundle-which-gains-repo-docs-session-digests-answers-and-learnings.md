# 0238. Every planning run reads the runtime-context bundle, which gains repo docs, session digests, answers and learnings

**Status:** Accepted (decision recorded; code built, owner demo pending — see the spec Status line — unit U44, spec [phase-b/87](../constitution/specs/phase-b/87-design-gets-full-context/spec-plan.md))
**Date:** 2026-10-01
**Request:** [06-design-gets-full-context](../constitution/requests/06-design-gets-full-context/request.md) — contract rows C1, C5, C10 (X4)
**Amends:** [ADR 0152](0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md) §1 (what the bundle returns).
**Fulfils:** ADR 0152 §3's "a plan from the app and a plan from Claude Code arrive in the same shape", for inputs as well as submissions; [ADR 0196](0196-the-feature-brief-is-rendered-versioned-and-pinned-never-signed-never-blocking.md) §3 ("the planning runs that consume the bundle").
**Closes:** [ADR 0231](0231-repo-docs-are-a-hosted-per-repo-document-set-about-the-code-separate-from-the-product-brain.md) §5's open question — how a developer's Claude Code receives the repo docs.
**Upholds:** [ADR 0096](0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md) (the profile is materialized, never committed), [ADR 0049](0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md) (session digests are planning context), [ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) (hosted runs read a per-run clone).

## Context

Request 06's evidence (2026-10-01) found that the hosted Design run, enqueued when section 12 is signed,
receives only the signed Analysis summary and whatever its per-run clone happens to hold:

- No planning code reads the feature brief, the repo-docs set, or the request's session digest.
- Answers and learnings arrive only when a replay adds them as argv files; the §12 enqueue adds none.
- The clone helper never writes the repo profile, so the rules slot falls back to an empty file.
- Only the developer path (`plan-context` / `context` with a PAT) reads the bundle at all.

ADR 0152 §1 lists the bundle's contents and excludes "the section digest (a gate input, not context)".
ADR 0049 retrieves **session** digests into planning as context. These are two different objects. The
bundle did not carry either the session digest or the repo-docs set (ADR 0231), which is a separate
set from the docs mirror §1 excludes.

## Decision

1. **One source.** Every planning run — the hosted Design run, the hosted `level-2` (Analysis) run, and
   the all-in-one `agent-cli plan`, wherever it runs — reads its inputs from the runtime-context bundle,
   once, at run start. A hosted worker composes it directly from the database (`build_runtime_context`).
   A developer's machine with a token reads it over `GET /api/runtime/context`. This is the same split
   the one plan-submit helper already uses (ADR 0152 §3).
2. **The bundle gains four inputs** (amends ADR 0152 §1):
   - `repo_docs`, at repo scope: the connection's repo-docs pages, with page key, title, version and body.
   - Under `dossier`:
     - `session_digests`: the request's session digest.
     - `intake_answers`: the request's answered question cards.
     - `dossier_learnings`: the request's learning ledger.

   Every existing key is unchanged. The bundle still excludes the docs mirror, compiled skills, the
   **section** digest, and the work kind. The `context_version` hash covers the new items.
3. **Claude Code receives the repo docs through the existing `plan-context` and `context` commands**,
   from the same bundle. It gets the same slice and the same caps that a hosted run puts in its prompt.
   The slice is pinned by `context_version` (surfaced, not enforced — ADR 0152 §2). There is no new
   command, and nothing is written into the repo except the materialized profile (ADR 0096).

**Rejected:** having the server write more argv files at enqueue, as the replay does today. The argv
shape and the Claude Code shape would then be two shapes for one set of inputs, and they would drift
apart — exactly the gap that request 06's evidence lists under CONFLICTING.

## Consequences

- A planning run that cannot read the bundle fails loudly instead of planning without it. Inputs that
  are absent (no brief yet, no repo docs yet) are named as absent, never dropped silently. The spec's
  Verified Decisions hold the caps, the order, and the per-run record of what was read.
- `context_version` values change once for every existing caller, because the hash now covers more
  items. A pinned version is surfaced, not enforced, so nothing breaks; the next read shows "moved".
- The argv answer and learnings files still work. When both are present, the argv file wins and the
  bundle's field is not added a second time.
