# Statements — request 07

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
| 1 | 2026-10-01 | "Owner's goal: a real "trust your recommendation" for questions." | landed request.md#objective | ✓ 2026-10-01 |
| 2 | 2026-10-01 | "Item #13 of docs/status/product-brain-and-repo-docs-correction.md (section B): "Trust your recommendation" means nothing. Questions carry no options, so there is no recommendation to pick. The answer is stored as free text and not recorded as a delegation." | landed request.md#objective | ✓ 2026-10-01 |
| 3 | 2026-10-01 | "Write 'owner to state'" — pick to "Request 07's done-scenario was left as the placeholder. What should it say, in your words ("I open X and see Y")?"; option text: "Open request 07 with no scenario. The evidence and decider steps go ahead, and the decider proposes a scenario for you to tick at read-back." | landed request.md#scenario (`owner to state`; Shown on / Walk `decider proposes`) | ✓ 2026-10-01 |
| 4 | 2026-10-01 | "It must answer: - Where do questions get created and worded (ADR 0203, 0204, 0206), and which fields exist? Is there an options field or a recommended-option field today? - How is an answer stored and shown (free text)? Is there any delegation record, and does ADR 0035 / ADR 0045 (admin as substitute approver) or the S6 auto-persona-decision (ADR 0053) already cover "delegate to the recommendation"? - What did the incident's questions actually look like, from the audit entry (2026-09-30)? - Which questions have an obvious recommendation, and which are open-ended with none? - How does #13 interact with #8 / ADR 0218 (question locks the stage) and #11 / ADR 0206 (U19, not built)? Do not re-ask what those ADRs closed. Cite file:line or ADR. Flag anything unverified. No recommendations." | landed evidence.md (all five questions answered: KNOWN § question fields, § answer storage, § delegation records, § incident questions, § which questions, § interaction) | ✓ 2026-10-01 |
| 5 | 2026-10-01 | "Decisions needed, each with your recommended option and why, in plain words: - Does every question carry options and one marked recommendation, or only some? - What does "trust your recommendation" record: a delegation row (who, what, when), or just the chosen option? - Who may delegate, and which question kinds never allow it (e.g. sign-offs, per ADR 0035: only human decisions ratify)? - What does the person see afterwards that shows it was a delegation? - Which decisions are ADR-weight (product shape, a seam) and which go in a spec's Verified Decisions?" | landed contract.md#decisions C1 (options), C2 (record), C3 (who / never), C4 (what you see), weight column (ADR vs VD) | ✓ 2026-10-01 |
| 6 | 2026-10-01 | "Then stop. Do the read-back (one message: each statement verbatim \| where it landed \| the recorded sentence) and wait for my confirmation. Do not write the ADR, spec or tasks until the writer step (writer.md). Do not commit, push or branch. Close the loop: one dated entry in docs/status/agent-context.md, and the stream's handover." | landed docs/status/agent-context.md#2026-10-01 request 07 entry (session stopped before writer; nothing committed) | ✓ 2026-10-01 |
| 7 | 2026-10-01 | "confirm all" — reply to the read-back of #1–#6 and the proposed Scenario / Shown on / Walk | landed statements.md read-back ✓ on #1–#6; request.md#scenario, Shown on, Walk ticked; contract.md#scenario ticked | ✓ 2026-10-01 |
| 8 | 2026-10-01 | "Its own tag (Recommended)" — pick to "When someone answers a question by clicking an option that isn't the recommended one, what should the answered card and the brief say?"; option text: "The card says \"Picked an option — name, date\" and the brief says \"A (option picked by name)\". Each of the three sources reads differently, so the next run knows it was a choice from the list." | landed contract.md#decisions C4, C5 (amended 2026-10-01); spec phase-b/88 VD4, VD5 | ✓ 2026-10-01 |
| 9 | 2026-10-01 | "Yes confirm" — reply to the read-back of #8 | landed statements.md read-back ✓ on #8; spec phase-b/88 Status → decisions-closed | ✓ 2026-10-01 |
