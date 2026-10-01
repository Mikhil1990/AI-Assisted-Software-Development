# Statements — request 09

Every statement the owner makes about this request, prompted or not, in their exact words, the
same session. Capture is not filtering: the owner strikes noise at read-back. **No other table may
live in this file**: the gate reads every row that starts with a number.

**Row format (parsed by `scripts/hooks/request_gate.py`):**

- `#`: a sequential integer. Never renumber rows.
- `verbatim`, in one of three forms:
  - exact words: `"<exact words>"`
  - a picked option: `"<label>" — pick to "<question>"; option text: "<option text>"`
  - rebuilt from memory or a paraphrase: `reconstructed — confirm: <words> (<path:line>)`
- `outcome`: `landed <file#section>` · `deferred <why>` · `rejected <why>` · `struck` (the owner
  called it noise) · empty until dispositioned.
- `read-back`: `✓ YYYY-MM-DD` once the owner has confirmed the row. Empty until then.

A spec under this request may not be `decisions-closed` or `built` while any row lacks an outcome
or a ✓.

## Read-back message (one per request, before any spec flips)

For each row: the verbatim text, where it landed (`file#section`), and the sentence as recorded
there. The owner confirms or corrects every row in one reply.

| # | date | verbatim | outcome | read-back |
|---|---|---|---|---|
| 1 | 2026-10-01 | "create request collect evidence for below use point 12 to get request based on objective\nB4 Level 1 follows the brief's repo list\t#12\t—\tfolded into B1's Mode A\t1" | landed request.md#objective | ✓ 2026-10-01 |
| 2 | 2026-10-01 | "decide request 9 nased on bullet point 12 which is our objhective" | landed contract.md#scenario | ✓ 2026-10-01 |
| 3 | 2026-10-01 | "Carry the list over (Recommended)" — pick to "When someone re-opens the level-1 decision after it was approved (the 'Re-open the level-1 decision' button), a fresh card opens but the intake job doesn't run again, so it would have no brief repo list. What should that card tick? (Contract C3 doesn't cover this.)"; option text: "The re-opened card gets the brief's repo list from the dossier's stored brief, matched the same way — so it ticks the same as the first card did." | landed ../../specs/phase-b/90-level-1-follows-the-briefs-repo-list/spec-plan.md#verified-decisions (VD10) | ✓ 2026-10-01 |
| 4 | 2026-10-01 | "owner/name (Recommended)" — pick to "Repos have no name field, only a URL. Which name should the intake model be shown and matched against? (Contract C4 says 'repo names' but not which.)"; option text: "e.g. 'acme/personalAgent' — what the Product page already shows; unique across owners; drops any credential in the URL." | landed ../../specs/phase-b/90-level-1-follows-the-briefs-repo-list/spec-plan.md#verified-decisions (VD4, VD11) | ✓ 2026-10-01 |
| 5 | 2026-10-01 | "Tick everything (Recommended)" — pick to "The brief names only repo C, which is a real connected repo but wasn't proposed by the keyword match (A and B were). Contract C1 says 'ticked iff proposed AND in the brief; if the brief gives no usable repo, tick everything'. What should the card tick?"; option text: "None of the brief's repos are on the card, so treat it as 'the brief named no usable repo': A and B ticked, C shown as a note." | landed ../../../decisions/0241-the-brief-pre-ticks-level-1s-repo-checkboxes-the-keyword-join-stays-the-ceiling.md#decision and spec-plan.md#verified-decisions (VD12) | ✓ 2026-10-01 |
| 6 | 2026-10-01 | "dont run any test also any new things checks if breaks any existing adr" | landed ../../../status/agent-context.md (2026-10-01 request 09 entry: no tests run; ADR check recorded) | ✓ 2026-10-01 |
| 7 | 2026-10-01 | "create prompt for it we will do it in new session lets do both sessions a and b toegether in single prompt add all details review own work and make sure other workflows dont break and all adrs are respected" | landed chat only — the A+B session prompt was given in chat, not filed (#8) | ✓ 2026-10-01 |
| 8 | 2026-10-01 | "add prompt ion chat itself not into any file" | landed chat (no file holds the session prompt) | ✓ 2026-10-01 |
| 9 | 2026-10-01 | "Confirm all rows" — reply to the read-back of #1–#8 and the proposed Scenario / Shown on / Walk | landed read-back confirmation of #1–#8 and the Scenario / Shown on / Walk | ✓ 2026-10-01 |
| 10 | 2026-10-01 | "Also accept request 09" — pick to "You wrote \"Tick to all\". Which do you mean?"; option text: "Mark the request accepted. I'd normally leave that to you after seeing the demo on app.vyomgrid.com." | landed request.md#state (accepted on the owner's instruction, before the deployed Walk 1–7 demo; the demo is still owed) | ✓ 2026-10-01 |
| 11 | 2026-10-01 | "Send only if changed (Recommended)" — if the PM left the ticks as proposed, send nothing (the full keyword match is kept); only a real edit narrows it — pick to "The level-1 card always sends the ticked repo list, which can drop predicted touches. What should happen?" | narrowed by #13–#14; landed spec phase-b/90 VD6 amendment 2026-10-01 | ✓ 2026-10-01 |
| 12 | 2026-10-01 | "Show owner/name (Recommended)" — pick to "Level-1 card shows repos by internal id. Fix now?" | landed spec phase-b/90 VD6 amendment 2026-10-01 (repos read as `owner/name`) | ✓ 2026-10-01 |
| 13 | 2026-10-01 | "All matched repos (Recommended)" — pick to "On the level-1 card, the brief often pre-ticks only some of the matched repos. If the PM approves without touching the ticks, which repos go ahead?" | superseded by #14 the same session (the question missed that it breaks this request's scenario) | ✓ 2026-10-01 |
| 14 | 2026-10-01 | "Omit only if all ticked (Recommended)" — pick to "I need to correct my earlier question. The level-1 bug in the review only happens when the PM approves with every repo ticked … Which should the card do?"; option text: "With every proposed repo ticked, nothing is sent and the full match is kept, which fixes the bug. Any narrower set is sent, including the brief's untouched pre-ticks, so request 09's scenario still holds." | landed spec phase-b/90 VD6 amendment + Review Note 8 note 2026-10-01 | ✓ 2026-10-01 |
