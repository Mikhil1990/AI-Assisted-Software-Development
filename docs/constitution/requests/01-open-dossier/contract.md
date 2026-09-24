# Contract — request 01 (open dossier)

Written by the decider from request.md + statements.md + evidence.md only. One page. Writers and
builders expand it into ADRs, specs and task files and never re-decide it; a conflict goes back
to the decider.

**Date:** 2026-09-24 · **Statements covered:** #1–#16 (all dispositioned in statements.md)

## Decisions

| # | Decision | Why | Rejected alternative | Weight |
|---|---|---|---|---|
| C1 | The dossier's text moves by **adding** lines from work events. No section's earlier text is ever re-drafted or rewritten, and no LLM runs to make it move. | #1, #12, #13, #14 ("13 both hold"). Evidence: every existing writer is an append or a status flip, with no drafter involved (evidence.md KNOWN, brief appends and learnings ledger) | Re-invoking a drafter to refresh a section when the work moves. It breaks #13 / ADR 0176 | ADR |
| C2 | Each event's text shows **under the card it belongs to**, and also stays in the one "what happened so far" log. It is composed when the page is read, from the records that already exist (brief appends, packets, learnings, run reports). There is no second store. | #15; ADR 0195 (composition joins the ledgers and never duplicates them) | (a) The log alone, which leaves the cards looking empty. (b) A per-card copy written at event time, which becomes a second ledger that can drift | ADR (same ADR as C1) |
| C3 | Seven moments add text: dossier opened, plan submitted, question answered, spec approved, **build started**, **build finished**, PR reported (QE test plan and risks). | #16; evidence.md NEED MORE EVIDENCE item 2 lists the five that exist today | Today's five only, which leaves the page silent for the whole build | VD |
| C4 | Build finished uses the existing run report, which already carries the dossier id (`agent-cli report-run --dossier-id`). Build started is reported **through that same run-report path**, with a started state, from the build skill's Step 0 once admission succeeds. It is best-effort and never blocks the build. | Build start reaches the server nowhere today (packet admission only reads). Reusing the one ingest path keeps one channel (ADR 0044) | A new "build events" endpoint or channel | ADR (same ADR as C1; a public-surface change, so `map/` must be updated) |
| C5 | Where each moment lands: opened → §01. Plan submitted and spec approved → §03. Question answered → **§03** (today's only gate-question source, `planning_question`, fires only at `stage in {"plan", "level-2"}`, both pre-spec — evidence.md NEED MORE EVIDENCE item 1; no per-gate lookup exists or is built here). Build started, build finished and the PR's test plan → §10. Risks from the PR → §11 (already ADR 0208). (amended 2026-09-24: narrowed "the card of the gate that asked it" to the concrete §03 the evidence shows is the only case today, matching phase-b/72 spec-plan's Verified Decision #1, which had already closed it that way without the contract being updated to match; statement #15) | #15 | Routing by agent rather than by card, which the reader cannot map to what they see. Also rejected: leaving the row worded as a dynamic per-gate lookup when no such lookup is built — that would let a build session invent one | VD |
| C6 | The page keeps its 3-second refresh while the dossier is open. There is no push channel. | Evidence: the page already re-fetches every 3 s while open (`Dossier.tsx:2100-2108`), which already satisfies "without re-running anything" | Websocket or server push, which adds a channel with no gain the owner can see | VD |

## Steps and acceptance criteria

| Step (spec/task) | Moves the scenario how | Acceptance — what must be true | Proven by (command / demo) |
|---|---|---|---|
| phase-b/72 (new; written from this contract) — each card fills in as the work moves | This is the scenario's core: each card shows the new line for its moment, with no reload and no re-run | 1. Each of the 7 moments in C3 adds exactly one line under the card named in C5, and the same line appears in the log. 2. A line appears on an already-open page within 3 s, with no reload. 3. Before/after any moment, no card's earlier text changes: the only difference is added lines. 4. None of the 7 write paths calls an LLM client. 5. Build started appears while the build is still running. 6. Existing suite passes at the baseline count. | Live walkthrough on the local app, with the page open throughout: open a dossier → submit plan → answer a question → approve spec → start build → finish build → report PR. Owner watches. `uv run pytest`. A grep showing no `LLMClient` in the new write paths |
| phase-b/69, 70, 71 (existing, decisions closed) | Questions, QA sign-off and risks feed their own cards | As their own specs state. Not re-decided here | As their own specs state |

**Order:** phase-b/71 tasks/01 goes first; it fixes the §11 empty sentence (evidence CONFLICTING #1). phase-b/72 can start independently of 69 and 70.

## Out of scope

- Notifications (email/Slack) for a waiting question. Parked by the owner as P3 (#9).
- Re-deriving §01/§11/§12's product baseline text per dossier. §11's per-dossier derivation was deleted on purpose (evidence KNOWN), and C1 forbids re-drafting.
- Any text change triggered by a timer or schedule. Every moment in C3 is a work event.
