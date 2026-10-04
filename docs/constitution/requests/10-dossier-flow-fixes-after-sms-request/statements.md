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
| 27 | 2026-10-03 | "Stop opening them" — pick to "How should I fix it?"; option text: "Stop opening them" | landed docs/decisions/0250-the-close-asks-no-drift-question-what-the-work-did-not-meet-goes-into-the-digest-and-the-two-human-stops-are-level-1-and-go-no-go.md#decision §1 — the close opens no drift_check | ✓ 2026-10-03 |
| 28 | 2026-10-03 | "what about the existing one will that remain that way" | landed docs/decisions/0250-the-close-asks-no-drift-question-what-the-work-did-not-meet-goes-into-the-digest-and-the-two-human-stops-are-level-1-and-go-no-go.md#decision §4 — drift checks still pending are withdrawn on deploy | ✓ 2026-10-03 |
| 29 | 2026-10-03 | "option 1 means c which we ignored for now right how much is the code chnage and will that chnage any other workflow reason i ignored because i dont want to go back because pr review should take care of it and the things didnt met should become part of digest so in that sense what do you suggest" | landed docs/decisions/0250-the-close-asks-no-drift-question-what-the-work-did-not-meet-goes-into-the-digest-and-the-two-human-stops-are-level-1-and-go-no-go.md#decision §1–§2 — no question after close; what the work did not meet goes into the session digest | ✓ 2026-10-03 |
| 30 | 2026-10-03 | "okay then lets do this in separate session where i will also answer your questions create detailed prompt follow this session prompt as template and make sure all evidemce from this session is captured and the decisions and what i want it to happen about those last questions" | landed docs/decisions/0250-the-close-asks-no-drift-question-what-the-work-did-not-meet-goes-into-the-digest-and-the-two-human-stops-are-level-1-and-go-no-go.md — this session's decision (process instruction; the prompt was written) | ✓ 2026-10-03 |
| 31 | 2026-10-03 | "what does this mean explain in short workflow laymens terms" | struck — owner confirmed 2026-10-03: a clarifying question, no decision | ✓ 2026-10-03 |
| 32 | 2026-10-03 | "Session digest (Recommended)" — pick to "Q1. When a request closes, where should the things the work did not meet be written?"; option text: "Every close already writes it, and the close-update already reads it. Nothing new to store." | landed docs/decisions/0250-the-close-asks-no-drift-question-what-the-work-did-not-meet-goes-into-the-digest-and-the-two-human-stops-are-level-1-and-go-no-go.md#decision §2 — the session digest's decision record gets a "Not met at close" part | ✓ 2026-10-03 |
| 33 | 2026-10-03 | "Both (Recommended)" — pick to "Q2. What should that digest list?"; option text: "Planned-vs-actual sections plus the PR review's 'not met' items. Simple facts, no new AI call." | landed docs/decisions/0250-the-close-asks-no-drift-question-what-the-work-did-not-meet-goes-into-the-digest-and-the-two-human-stops-are-level-1-and-go-no-go.md#decision §2 — planned vs actual and the review's non-met criteria, rendered from stored rows | ✓ 2026-10-03 |
| 34 | 2026-10-03 | "first exaplin that question owner statement belong to i mean apart from that persona admin can or what you wanted to know" | struck — owner confirmed 2026-10-03: a clarifying question, no decision | ✓ 2026-10-03 |
| 35 | 2026-10-03 | "okay undesrtood goi ahead" | landed docs/constitution/requests/10-dossier-flow-fixes-after-sms-request/statements.md — confirms request 10 for rows 27–39 | ✓ 2026-10-03 |
| 36 | 2026-10-03 | "Difference, 'not classified' (Recommended)" — pick to "Q3. … With no person answering after close, what should it show for a feature whose plan and code differ?"; option text: "It lists what differed and labels it 'not classified'. It stops counting misses. It never shows 'pending' forever. No new score." | landed docs/decisions/0250-the-close-asks-no-drift-question-what-the-work-did-not-meet-goes-into-the-digest-and-the-two-human-stops-are-level-1-and-go-no-go.md#decision §3 — the benchmark reads not_classified, no misses counted, old answers unchanged | ✓ 2026-10-03 |
| 37 | 2026-10-03 | "Auto on deploy (Recommended)" — pick to "Q4. The SMS request is still in your Inbox because of 5 open drift checks. … How should they go away?"; option text: "Your next deploy marks them 'withdrawn', the status already used for old sign-offs. The request leaves the Inbox. You run nothing." | landed docs/decisions/0250-the-close-asks-no-drift-question-what-the-work-did-not-meet-goes-into-the-digest-and-the-two-human-stops-are-level-1-and-go-no-go.md#decision §4 — a data migration withdraws pending drift checks | ✓ 2026-10-03 |
| 38 | 2026-10-03 | "Keep readable (Recommended)" — pick to "Q5. We stop opening new drift checks. Should old drift checks still be readable …?"; option text: "Nothing old is deleted. Only new ones stop. The code that reads them stays." | landed docs/decisions/0250-the-close-asks-no-drift-question-what-the-work-did-not-meet-goes-into-the-digest-and-the-two-human-stops-are-level-1-and-go-no-go.md#decision §5 — old rows stay readable; only the opening stops | ✓ 2026-10-03 |
| 39 | 2026-10-03 | "Level 1 + go/no-go (Recommended)" — pick to "Q6. … With the drift check gone, the end stop becomes the go/no-go on the PR's release readiness. Is that the rule now?"; option text: "Still exactly two required stops. Any new third stop still needs a new ADR." | landed docs/decisions/0250-the-close-asks-no-drift-question-what-the-work-did-not-meet-goes-into-the-digest-and-the-two-human-stops-are-level-1-and-go-no-go.md#decision §6 — exactly two mandatory touchpoints: level 1 and the closing go/no-go | ✓ 2026-10-03 |
| 40 | 2026-10-03 | "Yes it's gone" | landed docs/status/frontend-ux.md — owner confirmed live on app.vyomgrid.com after commit 909e73c: the closed SMS request left the Inbox (ADR 0250 §4) | ✓ 2026-10-03 |
| 41 | 2026-10-04 | "problem 6 actual i didnt wanted Ai to save that as reply but the answer of it based on question and feature or any context and then decide what that answer should be I hope that is happening and problem is book keeping then we can think of doing that" | landed .audit-reports/pr1-vs-pr2-sms-brain-and-flow-review-2026-10-04.md#open-problems item 6 — verified on 8940eade: the design run did decide (its design risks name "the AI-chosen option"); only the record (`ai_choice`) was empty | |
| 42 | 2026-10-04 | "yes i would prefer to see what it picked as decision with a metadata saying decided by AI lets do that tech chnage directly here" | landed docs/status/agent-context.md#2026-10-04 — the AI's pick is matched by answer id and the close's decisions page shows "Decided: <pick>" / "Decided by: AI (delegated by <persona>)" (ADR 0246 D4 unchanged) | |
| 43 | 2026-10-04 | "not whole test only related please chnage this argument in files which force you to run all tests do that also please" | landed docs/status/agent-context.md#2026-10-04 — related tests only, whole suite only on request: CLAUDE.md §2.3/§2.3.1/§9, guardrails A10, product-rules, skills-handbook S1, tech-change skill | |
| 44 | 2026-10-04 | "this cap do you just get diff or whole file or just explain in short what data from diff you pass" | struck — a clarifying question, no decision | |
| 45 | 2026-10-04 | "agree with A" — pick to the cap question: 60,000 characters of diff per call, files left out named, never silent | landed docs/decisions/0251-the-close-reads-the-merged-code-as-a-second-source-and-the-code-wins-over-the-signed-record.md#decision §4 | |
