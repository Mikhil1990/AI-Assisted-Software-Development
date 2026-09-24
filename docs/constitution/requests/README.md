# Requests — the unit of work

[ADR 0209](../../decisions/0209-the-unit-of-work-is-the-owners-request-statements-are-captured-verbatim-and-read-back-before-decisions-close.md).
A **request** is one owner objective with a done condition in the owner's own words ("I open X and
see Y"). Specs under `../specs/` are steps under a request. A request closes only when the owner
has seen the scenario working and accepted it.

One folder per request: `requests/<NN-slug>/`, numbered sequentially. Copy `_template/`.

| File | Written by | Holds |
|---|---|---|
| `request.md` | opener ([brief](opener.md)), from the owner | objective, scenario, Shown on, Walk, linked steps, not yet covered, checks and corrections |
| `statements.md` | whoever hears it, same session | every owner statement verbatim, then its outcome and read-back ✓ |
| `evidence.md` | evidence worker ([brief](evidence-worker.md)) | KNOWN / UNKNOWN / CONFLICTING with `path:line`; answers to *NEED MORE EVIDENCE* |
| `contract.md` | decider ([brief](decider.md)) | one page: decisions, rejected options, per-step acceptance criteria |

**Linking a spec.** Put this line directly under the spec-plan's `**Status:**` line:

    **Request:** [NN-slug](../../../requests/NN-slug/request.md)

**The gate.** On every Stop, `scripts/hooks/request_gate.py` checks every linked spec whose Status is
`decisions-closed` or `built`. It fails if any row of its request's `statements.md` lacks an
outcome or a `✓ YYYY-MM-DD` read-back. Specs without a `**Request:**` line are not checked
(grandfathered).

**Two decision weights.** ADRs are only for architecture, product shape and seams. Wording, layout
and behaviour go in the spec's *Verified Decisions*, which may be edited in place with a dated note.

## How to run one request: what you type, where, with which model

The loop runs through the files in the request folder, not through long prompts. Each step's prompt
is one fixed line, because the folder carries the context.

| Step | Where · model | Type exactly this | Brief | It writes |
|---|---|---|---|---|
| 1. Open | Claude Code · Sonnet | "open a request: <goal>. Scenario: I open X and see Y. [Shown on: … Walk: …]" | [opener.md](opener.md) | `request.md`, `statements.md` |
| 2. Facts | owner's harness · GLM Flash | "evidence for request NN" | [evidence-worker.md](evidence-worker.md) | `evidence.md` |
| 3. Decide | Claude Code, new session · Opus | "decide request NN" | [decider.md](decider.md) | `contract.md`, or NEED MORE EVIDENCE questions in `evidence.md` |
| 4. Confirm | the owner | "all tick", or fixes by row number | — | outcome + `✓` in `statements.md` |
| 5. Write | Claude Code · Sonnet | "write the specs from request NN's contract" | [writer.md](writer.md) | ADRs, spec plans with a Contract coverage table, task files |
| 6. Build | Claude Code · Sonnet | "build spec NN session A" | `CLAUDE.md` §2.3 | code, then the demo on Shown on, as a Checks-and-corrections row |
| 7. Close | the owner | "request NN accepted" | — | `request.md` State → accepted |
| Correct | Claude Code · any time | "correction mode on request NN: <what I saw>" | [course-correction.md](course-correction.md) | one Checks-and-corrections row, then the step it returns to |

**Shown on** and **Walk** are optional at Open. If the owner leaves them out, the decider proposes
them and the owner ticks them at read-back (`command output` when nothing is watchable). Once
ticked, no step changes them. Every step that follows another starts by giving each item the previous one handed over an
outcome by name (done, queued with where, or accepted by the owner).

**When a step lacks something, it goes back one step instead of guessing.** Opus sends fact questions
back to Flash through `evidence.md`. Sonnet stops and goes back to Opus if the contract doesn't cover
something or contradicts itself. The Stop hook blocks a session once if the owner has not confirmed
their statements.

**The owner's only rule:** say things in plain words at any step. Every statement is copied verbatim
into `statements.md`, so nothing needs careful phrasing.

The models above are the starting split. ADR 0209 §6 settles the final choice per role once specs
phase-b/69–71 have run this way and give real token and rework numbers.

The first real run is [request 01, open dossier](01-open-dossier/request.md).

## Correct

The owner starts it; no failure log is kept during a build. It reads the request folder plus the
log entries the request links, and puts every failure in one of four kinds:

| Kind | Goes back to |
|---|---|
| **Build bug**: the contract was right, the build didn't meet it | fixed in the same spec task |
| **Contract wrong**: a row says the wrong thing | the decider amends that row in place, dated; the owner re-reads the row |
| **Missing fact**: nobody knew something the decision needed | a NEED MORE EVIDENCE item in `evidence.md` |
| **The owner meant something else** | the owner restates it; it becomes a new statement row |

**A new spec only if the contract gains a step.** A correction never opens a new ADR by default.
