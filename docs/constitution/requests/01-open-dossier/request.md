# Request 01 — The open feature dossier works for the owner

**State:** `open` — only the owner flips this to accepted
**Opened:** 2026-09-24 · **Stream:** `agent-context` · **Governing ADR:** [0209](../../../decisions/0209-the-unit-of-work-is-the-owners-request-statements-are-captured-verbatim-and-read-back-before-decisions-close.md)

## Objective

Make the open feature dossier work: when a feature is being worked on, its dossier is a living
record the owner can read, not a page that stays empty until someone re-runs something.

## Scenario — the done condition

> "I open a feature's dossier and see its text update as the work moves, without re-running anything."

Chosen by the owner on 2026-09-24 (statement #12). The request closes only when this is shown to the
owner and the owner accepts it.

## Steps (specs under this request)

| Spec | What it moves in the scenario | Status |
|---|---|---|
| [phase-b/69](../../specs/phase-b/69-questions-reach-the-right-person-when-the-work-needs-them/spec-plan.md) | questions the work raises appear in the dossier, worded for whoever answers | see its Status line |
| [phase-b/70](../../specs/phase-b/70-the-qa-sign-off-check-on-the-pr/spec-plan.md) | the dossier's test plan gets QA's signature before the PR merges | see its Status line |
| [phase-b/71](../../specs/phase-b/71-a-features-risks-are-filled-in-as-its-spec-develops/spec-plan.md) | the Risks card fills in as the spec develops and after the build | see its Status line |

**Gap, recorded rather than hidden:** none of 69–71 delivers the scenario's core, the dossier text
moving on its own (statement #1). That needs its own step under this request, and it starts from
evidence.md.

## Scenario checks between slices

| Date | After which step | What the owner saw | Owner's reaction (verbatim) |
|---|---|---|---|

## Files

- [statements.md](statements.md) · [evidence.md](evidence.md) · [contract.md](contract.md)
