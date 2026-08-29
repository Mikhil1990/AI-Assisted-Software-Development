# 0034. The Product Architecture Baseline is derived current state, not an ideal reference

**Status:** Accepted (vision-layer clarification; nothing built by it)
**Date:** 2026-08-27
**Clarifies:** [vision/spec-ontology.md](../vision/spec-ontology.md) § *Structures*.

## Context

The 2026-08-27 vision review reported that the Feature Dossier built by
[phase-d/06](../constitution/specs/phase-d/06-onboarding-and-first-run/spec-plan.md) "amends a baseline
that is not itself an object," and named a stored baseline as the largest missing piece of the vision's
MVP. That framing invited a wrong reading — that someone would have to sit down and *author* a correct
arc42 set before a dossier could mean anything, which no team will do and which would make the product
unadoptable.

The user corrected the framing: **a baseline is not an ideal reference. It is a statement of what
currently exists.** [spec-ontology.md](../vision/spec-ontology.md) already said this — *"the full arc42
set (01–12) describing the system as it is today ... the 'live set' — never finished, only
re-baselined"* — but the implication for how a baseline comes into existence was never written down, and
the review's phrasing obscured it.

## Decision

**The baseline is derived from what already exists, maintained by agents, and dynamic. It is never
authored as a target state, and its absence is never a precondition for using the product.**

Two entry modes, both producing the same object:

| The customer has… | Where the baseline comes from |
|---|---|
| **An existing product** (the common case) | Agents derive it from what is there — the code, the codebase graph, whatever documentation exists. The baseline *is* the current system described in arc42 shape. A new feature then arrives as a dossier amending it |
| **Nothing yet** (greenfield) | The baseline starts from the documentation that accompanies the intent, and grows as the product does. It is thin at first and that is correct — a thin true baseline beats a rich aspirational one |

Consequences of that framing, stated so they are not re-litigated:

- **Drafting is per-section and agent-owned.** The section→drafting-agent mapping in
  [spec-ontology.md § Section ownership](../vision/spec-ontology.md) is how a baseline is produced and
  kept current — not a single "generate the docs" step. Four sections (02, 04, 08, 09) have **no**
  drafting agent in today's catalog and are marked *(gap)*; a baseline is therefore partial by
  construction until those exist, and partial is a valid state.
- **A baseline is never "done."** It is re-derived and re-baselined continuously as the product changes.
  Treating it as a document to complete is the failure mode this decision rules out.
- **No ideal-state reference exists anywhere in the model.** Nothing in the system holds "what the
  architecture ought to be." Gaps between intent and reality live in a *dossier* (a proposed change) or
  in section 11 (risks and debt) — never as a second, competing baseline.

## Rejected alternatives

- **Baseline as an authored target architecture, signed once.** Rejected: it makes adoption require a
  documentation project before any value appears, and it creates a permanent gap between the document
  and the system, which is precisely the drift the platform exists to detect.
- **No baseline object at all — a dossier is self-contained.** Rejected: without a shared thing that
  dossiers amend, two features touching the same area are two unrelated documents rather than a
  detectable collision, and staleness has nothing to propagate through. This is the assumption already
  settled by #14 and built by phase-d/06.

## Deliberately not decided — and one of these is load-bearing

> **Closed 2026-08-29 by [ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)**
> (unit D1 / spec [phase-d/10](../constitution/specs/phase-d/10-baseline-object-and-section-entity/spec-plan.md)):
> (1) ratification is **section-by-section, on demand**, never forced by derivation — building on
> [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md); (2) "material
> change" is **a normalized-text content-hash delta** — no semantic threshold, no agent judgement;
> (3) the baseline **is** stored hosted-side, per section, as derived arc42 prose written only via a
> runtime→backend ingest call, with a review-note guard against pasted source.

1. **When, and by whom, is a derived baseline ratified?** This is the sharp one.
   [spec-ontology.md](../vision/spec-ontology.md) defines **stale** as *"still ratified, but against a
   version that no longer holds"* — staleness only has meaning relative to something a human signed. If
   the baseline is continuously re-derived by agents and never ratified, nothing downstream can go stale,
   and [product-vision.md §6.1](../vision/product-vision.md)'s core capability has no anchor. Candidate
   shapes, none chosen: sections are ratified individually on first derivation and again on material
   change; or a baseline is ratified only when a dossier merges into it; or agent-derived sections carry
   a distinct *observed* status that is explicitly not a ratification. **This needs an answer before any
   staleness work is specified.**
2. **What "material change" means** for re-deriving a section — every push, or a threshold.
3. **Whether the baseline is stored hosted-side, and in what form.** Constrained by
   [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md): the platform may hold derived
   descriptions, but never a durable at-rest copy of customer source code. An arc42 baseline is a
   description, not source — but a section quoting large code excerpts would blur that line, and the
   line is worth keeping sharp.

## Consequences

- The vision review's "no stored baseline" finding stands as a **build** gap, not a conceptual one: the
  object needs to exist, be versioned, and be maintained. What it does *not* need is for anyone to write
  it by hand first.
- [spec-ontology.md](../vision/spec-ontology.md) § *Structures* gains the two entry modes and the
  no-ideal-reference statement.
- Gated behind [ADR 0033](0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md) like
  the rest of the document-layer work. Nothing here is scheduled.
