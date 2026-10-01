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
| 10 | 2026-10-01 | "build spec 88 session A — Mode B, stream `agent-context`, unit U45, spec phase-b/88, request 07. Session A = tasks/01 then tasks/02. No migration. Rules: - Read first: the spec's Start here, VD1–VD8, Review Notes 1–7, both task files' ⚠️ Before you start, request 07's contract.md (C4/C5 as amended by #8), ADR 0239, the last two entries of docs/status/direction-wedge.md, and the phase-b log's last entry (through its index). - The contract and ADR 0239 are closed. If something is not covered, write "contract row C# does not cover <x>" and stop on that point. Do not guess. - No new test (K7). No commit, push or branch. No deploy. - Record every statement I make verbatim in request 07's statements.md with its outcome; no ✓. 1. Handover: give each item from the previous session's last entry an outcome by name. 2. tasks/01 steps 1–7. Verify criteria 1–5 with real output (stub LLMClient, local stack, browser screenshots) before tasks/02 starts. 3. tasks/02 steps 1–7. Verify criteria 1–7 with real output. Hold to: the server sets the source by exact match; the approve body stays {answers}; all three answer writers write answer_sources; siblings use their own questions; no line reads "by None"; sign-offs and the auto job untouched. 4. Criterion 8 (the demo) waits for my deploy; mark it "waiting for owner deploy", never passed. 5. Close the loop: run `uv run pytest` once at the end and report the real count against 691; render_agent_rules.py --check and spec_status_rollup.py --check both exit 0; reconcile every section the docs_sync hook names; one phase-b log entry per §2.3.1; Status → `partial` naming the demo as the only open item. Finish in under 10 lines. Next step: "recheck spec 69"." | landed docs/status/phase-b-implementation-log.md#2026-10-01 phase-b/88 session A entry (session run as briefed; the pytest step overridden by #11) | ✓ 2026-10-01 |
| 11 | 2026-10-01 | "please dont run any tests" | landed docs/status/phase-b-implementation-log.md#2026-10-01 phase-b/88 session A entry (no pytest run; recorded as not verified); spec phase-b/88 Status line | ✓ 2026-10-01 |
| 12 | 2026-10-01 | "stop tests do other stuff" | landed docs/status/phase-b-implementation-log.md#2026-10-01 phase-b/88 session A entry (verification runs stopped after tasks/01 criterion 1's greps and criterion 5; code and docs finished; every unrun criterion listed as not verified) | ✓ 2026-10-01 |
| 13 | 2026-10-01 | "Tick for all" — reply to the read-back of #10–#12 | landed statements.md read-back ✓ on #10–#12 | ✓ 2026-10-01 |
