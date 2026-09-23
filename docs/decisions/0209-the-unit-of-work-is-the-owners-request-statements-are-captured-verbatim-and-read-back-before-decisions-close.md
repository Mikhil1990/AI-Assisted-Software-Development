# 0209. The unit of work is the owner's request; statements are captured verbatim and read back before decisions close

**Status:** Accepted
**Date:** 2026-09-24

Amends how [CLAUDE.md](../../CLAUDE.md) §2 runs Mode A / Mode B (the CLAUDE.md edit is Ask-First
and is applied separately). Names the premise of [ADR 0118](0118-class-d-drafts-on-nemotron-lightning-a-weaker-model-is-acceptable-where-a-human-ratifies.md),
carried by [ADR 0119](0119-class-d-returns-to-glm-5p3-flash-the-8000-token-ceiling-stays.md) §3,
as failed for Mode A. Does not touch the core constitution (`00`–`99`, `coding-tool-prompt.md`).

## Context

One objective, making the open feature dossier work, spread into 17 specs (phase-b/55–71), about
6,000 lines of spec and task files, and 29 ADRs in four days. 19 of those ADRs amend or supersede
ADRs written in the same days. The owner's statements were lost or narrowed along the way.

The audit (`docs/status/agent-context.md`, 2026-09-24, "Mode A audit: the analysis") is settled:

1. One objective was sliced into many specs, and each slice paid the full decision and paperwork cost.
2. "Done" was defined per spec (its tests pass), never as "the objective works for the owner", so
   every gap became a new spec.
3. ADRs were used for wording and layout detail. Because ADRs are append-only, every correction
   became ADR plus spec churn.
4. Owner statements that were not answers to an asked question had no way into the record (audit
   H1/H5). The ones that were captured got narrowed, with no read-back (H2/H3). ADR 0199's "framed
   in the feature's own record" for the owner's "framed per persona" is the worked example.
5. The strong model spent most of its tokens writing paperwork instead of deciding.

## Decision

**1. The unit of work is a request.** A request is one owner objective. Its done condition is the
owner's scenario in the owner's own words ("I open X and see Y"). Specs are steps under a request.
A request closes only when its scenario has been demonstrated to the owner and the owner accepts
it. A spec's tests passing never closes a request.

A request lives at `docs/constitution/requests/<NN-slug>/` as four files: `request.md` (objective,
scenario, spec links), `statements.md`, `evidence.md`, `contract.md`. The templates are in
`requests/_template/`. A spec says which request it belongs to with a
`**Request:** [NN-slug](…/requests/NN-slug/request.md)` line under its Status line.

**2. Everything the owner says is captured, verbatim.** This covers rulings, examples, preferences
and asides, prompted or not. Each one becomes a row in the request's `statements.md` in the owner's
exact words, the same session it was said. Capture is not filtering. The owner strikes noise at
read-back.

**3. Read-back happens once per request, before any spec under it flips to `decisions-closed`.**
It is one message. For each statement it shows three things: the verbatim text, where it landed
(`file#section`), and the sentence as recorded there. The owner confirms or corrects all rows in one
reply. Each row then carries an outcome (`landed <file#section>`, `deferred <why>` or
`rejected <why>`) and `✓ <date>`. A statement added later is read back before the next spec under
the request flips.

**4. There are two decision weights.** An **ADR** is only for architecture, product shape and
seams, the things that must stay append-only. **Wording, layout and behaviour detail** live in the
spec's *Verified Decisions*. Those may be edited in place, with a dated note on the edited row. A
correction to wording is an edit, never a new ADR.

**5. Between slices, the owner sees the scenario's current result** before the next slice (spec or
task session) starts. That means a demonstration against the request's scenario, not a test count.

**6. Model roles are a handover through files, never a live conversation.**

| Role | Reads | Writes | Never |
|---|---|---|---|
| **Evidence worker** (the owner's separate harness) | `request.md`, `statements.md`, the repo, any *NEED MORE EVIDENCE* list | `evidence.md` (KNOWN / UNKNOWN / CONFLICTING, each with `file:line`); verbatim statement rows | decides, paraphrases the owner, edits specs/ADRs/code |
| **Decider** (Claude Code) | `request.md`, `statements.md`, `evidence.md` only | a one-page `contract.md` (decisions, rejected options, per-task acceptance criteria), or a *NEED MORE EVIDENCE* list inside `evidence.md` that the worker answers in place (the only loop) | writes full ADR prose, specs or task files |
| **Writer / builder** | `contract.md` | ADRs, spec plans, task files, code; tests judge | re-decides; on a contract conflict it stops and returns to the decider |

The worker's standing brief is `docs/constitution/requests/evidence-worker.md`, which is readable
on its own. **Which model fills each role is not decided here.** It is settled by a later ADR once
specs phase-b/69–71 have been run this way and give real token and rework numbers. This is the only
deferral in this ADR.

**7. ADR 0118's premise fails for Mode A.** The premise was that a weaker model is acceptable where
a human ratifies. Mode A today ratifies decisions when asked, but never ratifies the *recording*:
ADR 0199 closed with the wrong meaning, and nothing asked the owner whether it said what they had
said. The premise holds for Mode A only once §3's read-back exists and has been passed. Until a
request's read-back is ✓, no model tier may be chosen for Mode A on the grounds that "a human
ratifies". Class D (ADR 0119) is unaffected, because its drafts are ratified as drafts.

**8. A gate enforces §3.** The Stop hook `scripts/hooks/request_gate.py` checks every spec-plan
whose Status is `decisions-closed` or `built` and that carries a `**Request:**` link. If any row in
that request's `statements.md` lacks an outcome or a `✓` read-back, the hook fails (exit 2, with a
plain message naming the spec and rows). Specs with no request link are grandfathered and ignored. It blocks at most once per session, then only prints, so an owner who has not replied yet is not nagged on every turn.

**Rejected:**
- **An owner-statement ledger per spec.** It repeats the slicing that caused the problem; a
  statement governs the objective, not one slice.
- **Read-back per ADR.** It multiplies owner reviews by the ADR count. One message per request is
  the bound.
- **A live multi-model conversation.** Nothing survives a session unless it is in a file, and a
  live exchange cannot be read back.
- **Keeping ADRs as the home for wording detail.** Append-only turned each wording fix into an ADR
  plus spec churn (diagnosis 3).

## Consequences

- The first request is `requests/01-open-dossier/`. Specs phase-b/69, 70 and 71 link to it and
  are gated from today. Every earlier spec is grandfathered.
- Mode A's output shrinks to a contract. ADR count per objective should fall. If the next request
  still produces same-week amending ADRs, §4 is not being followed.
- Running requests as a product feature for customers is a follow-up, unit **U22** in the unit
  catalog. It is not specced or built here.
- The exact model per role (§6) is owed. The numbers come from running 69–71 under this ADR.
