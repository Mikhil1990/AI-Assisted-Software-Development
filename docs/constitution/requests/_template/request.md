# Request NN — <objective in the owner's words>

**State:** `open` | `accepted <YYYY-MM-DD>` — only the owner flips this to accepted
**Opened:** YYYY-MM-DD · **Stream:** `<stream>` · **Governing ADR:** [0209](../../../decisions/0209-the-unit-of-work-is-the-owners-request-statements-are-captured-verbatim-and-read-back-before-decisions-close.md)

## Objective

<One or two sentences: what the owner wants to be true. Owner's words, not ours.>

## Scenario — the done condition

> "I open <X> and see <Y>."

Verbatim from the owner. The request closes only when this is demonstrated to the owner and
the owner accepts it. A passing test suite never closes it.

## Steps (specs under this request)

| Spec | What it moves in the scenario | Status |
|---|---|---|
| [phase-x/NN](../../specs/phase-x/NN-slug/spec-plan.md) | <one line> | see the spec's Status line |

Each linked spec-plan carries `**Request:** [NN-slug](../../../requests/NN-slug/request.md)`.

## Scenario checks between slices

| Date | After which step | What the owner saw | Owner's reaction (verbatim) |
|---|---|---|---|

## Files

- [statements.md](statements.md) — every owner statement, verbatim, with outcome and read-back
- [evidence.md](evidence.md) — facts gathered by the evidence worker; it never decides
- [contract.md](contract.md) — the decider's one-page contract; writers expand it
