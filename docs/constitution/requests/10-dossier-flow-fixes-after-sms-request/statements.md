# Statements — request 10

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

Rows 1–16 were said in the review of commit 9ad08cf and captured on 2026-10-03, the day this file was opened.
Rows 17–22 sit under the heading below and continue the same numbering.

| # | date | verbatim | outcome | read-back |
|---|---|---|---|---|
| 1 | 2026-10-03 | "when i say lets AI decide that means AI looks at the question and feature request and decides what should be the answer" | landed docs/decisions/0248-the-ais-pick-and-a-typed-delegation-are-kept-nothing-past-a-cap-is-dropped-and-claude-code-planning-gets-the-design-runs-inputs.md#decision §1 — the AI still decides; its pick is kept on the stored spec | |
| 2 | 2026-10-03 | "This is designed but earlier even as admin i saw tech lead part but approve button was not avbailable instead it had said wiaiting for question to be answered even thought there wasnt any question" | landed docs/decisions/0245-signing-the-design-also-marks-the-plan-ready-to-build-a-pending-build-gate-is-the-requests-next-action.md — fixed by 9ad08cf; ready-work "waiting on Tech Lead" shown only to the Tech Lead / admin is by design | |
| 3 | 2026-10-03 | "if two answers for questions for now just pick any one" | deferred owner: the fuzzy duplicate matching in ADR 0246 §3 stays as it is | |
| 4 | 2026-10-03 | "ignore for now no strict matching" | deferred owner: the fuzzy duplicate matching in ADR 0246 §3 stays as it is | |
| 5 | 2026-10-03 | "do the fix" | landed docs/decisions/0248-the-ais-pick-and-a-typed-delegation-are-kept-nothing-past-a-cap-is-dropped-and-claude-code-planning-gets-the-design-runs-inputs.md#decision §1 — keep the AI's pick (Fix 1) | |
| 6 | 2026-10-03 | "fix it" | landed docs/decisions/0248-the-ais-pick-and-a-typed-delegation-are-kept-nothing-past-a-cap-is-dropped-and-claude-code-planning-gets-the-design-runs-inputs.md#decision §2 — a typed delegation keeps the person's words (Fix 2) | |
| 7 | 2026-10-03 | "please dont cut it keep it" | landed docs/decisions/0248-the-ais-pick-and-a-typed-delegation-are-kept-nothing-past-a-cap-is-dropped-and-claude-code-planning-gets-the-design-runs-inputs.md#decision §3 — nothing past a cap is dropped (Fix 3) | |
| 8 | 2026-10-03 | "in Ui display you can collapse and but while saving save all" | landed docs/decisions/0248-the-ais-pick-and-a-typed-delegation-are-kept-nothing-past-a-cap-is-dropped-and-claude-code-planning-gets-the-design-runs-inputs.md#decision §3 — the UI may collapse; what is saved and read is whole (Fix 3) | |
| 9 | 2026-10-03 | "for now ignore" | deferred owner: a brief folder yields every tracked file — no change | |
| 10 | 2026-10-03 | "A. ignore its okay for now" | deferred owner: planning runs' own questions are not reused — no change | |
| 11 | 2026-10-03 | "b. ignore" | deferred owner: two answers at once can start the Design run twice — no change | |
| 12 | 2026-10-03 | "c.dont chnage let it be" | deferred owner: Analysis waits for Triage when an Analysis question is queued — no change | |
| 13 | 2026-10-03 | "d. agree" | landed docs/decisions/0248-the-ais-pick-and-a-typed-delegation-are-kept-nothing-past-a-cap-is-dropped-and-claude-code-planning-gets-the-design-runs-inputs.md#decision §4 — Claude Code planning gets the same inputs (Fix 4) | |
| 14 | 2026-10-03 | "e.admin can always answer anything" | deferred owner: product questions with no product manager go to the admin — no change | |
| 15 | 2026-10-03 | "f.do teh fix" | landed docs/constitution/requests/10-dossier-flow-fixes-after-sms-request/statements.md — this file (Fix 5) | |
| 16 | 2026-10-03 | "g, do that" | landed claude_plugin/skills/feature-planning/SKILL.md#output — the ready-work `waiting_on_tech_lead` line (Fix 6) | |

## From the 2026-10-02 diary — paraphrase, not verbatim

The S1–S4 owner answers exist only as paraphrases in the diary. They are rebuilt here; the owner confirms the words at read-back.

| # | date | verbatim | outcome | read-back |
|---|---|---|---|---|
| 17 | 2026-10-02 | reconstructed — confirm: D5 closed — the security and UX conditions reach the Design run (docs/status/product-brain-and-repo-docs-correction.md:346) | landed docs/decisions/0247-design-reads-the-gate-conditions-and-the-repos-build-commands-writes-its-own-risks-and-reads-what-the-caps-leave-out.md#decision §1 | |
| 18 | 2026-10-02 | reconstructed — confirm: P5 approved — Design writes its own risks (docs/status/product-brain-and-repo-docs-correction.md:346) | landed docs/decisions/0247-design-reads-the-gate-conditions-and-the-repos-build-commands-writes-its-own-risks-and-reads-what-the-caps-leave-out.md#decision §2 | |
| 19 | 2026-10-02 | reconstructed — confirm: P8 read named mirror pages (docs/status/product-brain-and-repo-docs-correction.md:346) | landed docs/decisions/0247-design-reads-the-gate-conditions-and-the-repos-build-commands-writes-its-own-risks-and-reads-what-the-caps-leave-out.md#decision §3 — size filter later removed by ADR 0248 §3 | |
| 20 | 2026-10-02 | reconstructed — confirm: caps split-never-cut with a reading pass ("cost is no concern") (docs/status/product-brain-and-repo-docs-correction.md:346) | landed docs/decisions/0247-design-reads-the-gate-conditions-and-the-repos-build-commands-writes-its-own-risks-and-reads-what-the-caps-leave-out.md#decision §4 | |
| 21 | 2026-10-02 | reconstructed — confirm: N5 — a question for the product manager goes to the business stakeholder when the product manager is not on the ratified set (docs/status/product-brain-and-repo-docs-correction.md:351) | landed docs/status/product-brain-and-repo-docs-correction.md — S3 addendum, `personas.QUESTION_STANDIN` | |
| 22 | 2026-10-02 | reconstructed — confirm: P9 option 1 (keep the order, link the spec read-only, nothing new blocks); about 7 extra calls per run acceptable (docs/status/product-brain-and-repo-docs-correction.md:356) | landed docs/status/product-brain-and-repo-docs-correction.md — S4 entry | |
| 23 | 2026-10-03 | Got this error just check code bug or actual fireworks api issue suggestion failed: HTTPSConnectionPool(host='api.fireworks.ai', port=443): Read timed out. (read timeout=90) — ratify by hand | landed docs/decisions/0249-the-request-opening-call-is-two-parallel-calls-and-a-long-model-call-gets-a-read-timeout-that-fits-its-output.md#decision §1–§2 | |
| 24 | 2026-10-03 | fix it | landed docs/decisions/0249-the-request-opening-call-is-two-parallel-calls-and-a-long-model-call-gets-a-read-timeout-that-fits-its-output.md#decision §1–§4 | |
| 25 | 2026-10-03 | lets reviw this do you do it in one LLM call is all context needed together for we can split it you can say no also | landed docs/decisions/0249-the-request-opening-call-is-two-parallel-calls-and-a-long-model-call-gets-a-read-timeout-that-fits-its-output.md#decision §3–§4 | |
| 26 | 2026-10-03 | split it and incerase time out i think we can do this in new session as tech chaneg create detailed prompt and also follow thissession first prompt as template for other stuff | landed docs/decisions/0249-the-request-opening-call-is-two-parallel-calls-and-a-long-model-call-gets-a-read-timeout-that-fits-its-output.md#decision §1–§4 | |
