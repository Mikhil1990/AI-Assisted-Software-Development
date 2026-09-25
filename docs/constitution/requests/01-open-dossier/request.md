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
| [phase-b/72](../../specs/phase-b/72-a-dossiers-cards-fill-in-as-the-work-moves/spec-plan.md) | each card gains a line as the work moves (7 moments, append-only, no re-draft) | see its Status line |

**Gap, now specced:** none of 69–71 delivers the scenario's core, the dossier text moving on its
own (statement #1). Decided 2026-09-24 in [contract.md](contract.md) C1–C6, written into
phase-b/72 the same day ([ADR 0210](../../../decisions/0210-the-dossiers-text-moves-by-appending-work-event-lines-composed-under-each-card-at-read-time-build-start-rides-the-run-report-path.md)).

## Checks and corrections

| date | demo/correction | what was shown or reported (owner's words) | result or cause | kind → step returned to | log entry |
|---|---|---|---|---|---|
| 2026-09-24 | correction (back-filled 2026-09-24 from contract.md:24 and phase-b/72 spec-plan:92-101) | owner review of the request process: acceptance rows were not carried into the tasks | Contract acceptance 2 (within 3 s, no reload), 3 (no card's earlier text changes) and 5 (build started visible while the build runs), and the owner-watched walkthrough, are in no phase-b/72 task criterion. C5 ("the card of the gate that asked it") was closed by the writer as §03. phase-b/72 is not edited | contract acceptance dropped → writer: add a Contract coverage table to phase-b/72 before its build; C5 → decider | [agent-context 2026-09-24](../../../status/agent-context.md) |
| 2026-09-24 | decider (this session) | handover item "C5 → decider" | C5 amended in place ([contract.md](contract.md) row C5): narrowed to the concrete case the evidence shows (question-answered → §03, the only gate-question source today) instead of the open-ended "card of the gate that asked it" — matching what phase-b/72 spec-plan's Verified Decision #1 had already built. Contract and spec now agree; nothing to re-open in the spec. Other handover item ("writer: add a Contract coverage table to phase-b/72") is outside this role and stays queued to the writer | contract wrong → amended; owner re-reads row C5 | — |
| 2026-09-25 | correction | "Persona will see what they need to approve inside that feature request but NOT a separate line item in Inbox approval" (statement #17) | Inbox and Home render one card per approval, titled by section; ADR 0205 §2 kept questions as Inbox rows and ADR 0186 §1 put decision buttons on them — statement #6 recorded narrower than meant | owner meant something else → statements #17–#22, [ADR 0211](../../../decisions/0211-the-inbox-and-home-show-one-row-per-request-every-decision-but-close-for-good-happens-inside-the-request.md), `/tech-change` (SPA) | [frontend-ux 2026-09-25](../../../status/frontend-ux.md) |

## Files

- [statements.md](statements.md) · [evidence.md](evidence.md) · [contract.md](contract.md)
