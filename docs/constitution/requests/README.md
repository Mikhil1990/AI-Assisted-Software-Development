# Requests — the unit of work

[ADR 0209](../../decisions/0209-the-unit-of-work-is-the-owners-request-statements-are-captured-verbatim-and-read-back-before-decisions-close.md).
A **request** is one owner objective with a done condition in the owner's own words ("I open X and
see Y"). Specs under `../specs/` are steps under a request. A request closes only when the owner
has seen the scenario working and accepted it.

One folder per request: `requests/<NN-slug>/`, numbered sequentially. Copy `_template/`.

| File | Written by | Holds |
|---|---|---|
| `request.md` | decider, from the owner | objective, scenario, linked specs, scenario checks between slices |
| `statements.md` | whoever hears it, same session | every owner statement verbatim, then its outcome and read-back ✓ |
| `evidence.md` | evidence worker ([brief](evidence-worker.md)) | KNOWN / UNKNOWN / CONFLICTING with `path:line`; answers to *NEED MORE EVIDENCE* |
| `contract.md` | decider | one page: decisions, rejected options, per-step acceptance criteria |

**Linking a spec.** Put this line directly under the spec-plan's `**Status:**` line:

    **Request:** [NN-slug](../../../requests/NN-slug/request.md)

**The gate.** On every Stop, `scripts/hooks/request_gate.py` checks every linked spec whose Status is
`decisions-closed` or `built`. It fails if any row of its request's `statements.md` lacks an
outcome or a `✓ YYYY-MM-DD` read-back. Specs without a `**Request:**` line are not checked
(grandfathered).

**Two decision weights.** ADRs are only for architecture, product shape and seams. Wording, layout
and behaviour go in the spec's *Verified Decisions*, which may be edited in place with a dated note.
