# Statements — request 02 (request process)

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

Rows 1–15 are S1–S15 from the two earlier sessions (`~/.claude/plans/stream-agent-context-lane-docs-sequential-biscuit.md:71-103`). Rows 16–26 are from the session prompt of 2026-09-24. Read-back is left for the owner.

| # | date | verbatim | outcome | read-back |
|---|---|---|---|---|
| 1 | 2026-09-24 | "so failure wont be known during implementation later when i need to debug i will mention during initial objective this is correction mode then from last implementation there are enough evidence to make sure course correction is proper" (biscuit plan:71) | landed docs/constitution/requests/course-correction.md#reads | |
| 2 | 2026-09-24 | "Short table in request.md (Recommended)" — pick to "where does correction mode write what it found" (biscuit plan:73) | landed docs/constitution/requests/_template/request.md#checks-and-corrections | |
| 3 | 2026-09-24 | "Small ADR 0211 (Recommended)" — pick to "where should the four-class / new-spec rule live" (biscuit plan:74) | rejected superseded by #6, no ADR 0211 | |
| 4 | 2026-09-24 | "i think something is wrong lets stop here" — given as the answer to "who fills in Shown on" (biscuit plan:75) | deferred the session stopped; scope corrected by #5, question answered by #7 | |
| 5 | 2026-09-24 | "Scope correction: "every future request in this app" means every piece of work WE run on this repo through Claude Code — not a feature inside the product. Running requests inside the app is unit U22, parked. Do not propose, spec or design anything for U22 or for the hosted app/SPA/API. Only docs/constitution/requests/ templates, briefs, README, and (Ask-First) CLAUDE.md are in scope." | landed docs/constitution/requests/02-request-process/contract.md#out-of-scope | |
| 6 | 2026-09-24 | "README + correction brief (Recommended)" — pick to "where should the four-class / new-spec rule live" (biscuit plan:92) | landed docs/constitution/requests/README.md#correct | |
| 7 | 2026-09-24 | "You, at Open (Recommended)" — pick to "who fills in Shown on" (biscuit plan:93) | landed docs/constitution/requests/opener.md#never | |
| 8 | 2026-09-24 | "Coverage table in the spec (Recommended)" — pick to where the writer maps contract acceptance (biscuit plan:94) | landed docs/constitution/requests/writer.md#writes | |
| 9 | 2026-09-24 | "Note it, don't touch 72 (Recommended)" — pick to what to do about spec 72's gap (biscuit plan:95) | landed docs/constitution/requests/01-open-dossier/request.md#checks-and-corrections | |
| 10 | 2026-09-24 | "New request 02 (Recommended)" — pick to where this session's statements live (biscuit plan:96) | landed docs/constitution/requests/02-request-process/statements.md | |
| 11 | 2026-09-24 | "Yes, add opener.md (Recommended)" (biscuit plan:98) | landed docs/constitution/requests/opener.md | |
| 12 | 2026-09-24 | "also i see you are replaying entire 55 to 66 sequence cant you just compare between sessions to see what was missed pahse after phase even though it was about the same topic and come to conclusion" | landed ~/.claude/plans/stream-agent-context-lane-answer-calm-whale.md (the session comparison) | |
| 13 | 2026-09-24 | "so the main reason i asked to review it when i look at open dossier request docs contract evidence and others i was not sure whether they have enough content to make sure AI has everything to make sure it follows i could be wrong I hope this session did that assessment whether anything needs to chnage in template or supporting prompts which uses template to generate actual feature docs do we have detailed supporting prompts which genarate actual md files from templates" | landed docs/constitution/requests/README.md#how-to-run-one-request-what-you-type-where-with-which-model (a brief per step) | |
| 14 | 2026-09-24 | "no lets do it in 2 new sessions one after the other dont you think session by session should be done frist so that its learnings can be used in the prompt session so provide prompt from that i will bring its summary here then the first objective we will write a new detailed prompt which we will start in new session" | landed the session sequence: calm-whale comparison, then this session | |
| 15 | 2026-09-24 | "now using what we learned in this session created detailed prompt to repeat this acivity in new session remember the goal is to imporve templates and cater it to fit to over development process for this app and only reason we are ereviwing open dossier si to evaluate if these files content are enough or we need more and do we need supporting prompts to generate any rrequest md files Noe create the detailed prompt for new session and only for our process imporvement not to add a feature in our app" | landed docs/constitution/requests/02-request-process/request.md#objective | |
| 16 | 2026-09-24 | "The finding: only the evidence step has a detailed prompt (evidence-worker.md). Open, Decide, Write and Correct run on one README line plus CLAUDE.md. Write one brief per step: opener.md, decider.md, writer.md, course-correction.md, alongside evidence-worker.md. No builder.md. CLAUDE.md §2.3 is the builder's brief; only change it by the Ask-First diff." | landed docs/constitution/requests/02-request-process/contract.md#decisions C1 | |
| 17 | 2026-09-24 | "Correction mode is started by me ("correction mode on request NN: <what I saw>"). No failure log is kept during the build. It works from the request folder plus the log entries the request links." | landed docs/constitution/requests/course-correction.md; contract.md#decisions C2 | |
| 18 | 2026-09-24 | "Correction mode writes one row per correction in a short table in request.md. No new file per request." | landed docs/constitution/requests/_template/request.md#checks-and-corrections; contract.md C3 | |
| 19 | 2026-09-24 | "The four failure kinds, and "a new spec only if the contract gains a step", are stated once in README.md and pointed to from course-correction.md. There is no ADR. - build bug → fix it in the same spec task; - contract wrong → the decider amends that row in place, dated, and I re-read the row; - missing fact → a NEED MORE EVIDENCE item; - I meant something else → I restate it, and it becomes a new statement row." | landed docs/constitution/requests/README.md#correct; contract.md C4 | |
| 20 | 2026-09-24 | ""Shown on" (where I watch the change working: local app / app.vyomgrid.com after deploy / CLI output / a job's result) and "Walk" (which personas and cases the demo covers) are written by me at Open. Later steps may raise a question about them, never change them." | landed docs/constitution/requests/_template/request.md#scenario--the-done-condition; contract.md C5 | |
| 21 | 2026-09-24 | "The writer adds a Contract coverage table to the spec plan. Each contract acceptance row maps to exactly one task criterion. The last task's criteria include the demo on "Shown on". A row with no home, or anything that would narrow a contract row, goes back to the decider." | landed docs/constitution/requests/writer.md#writes; contract.md C6 | |
| 22 | 2026-09-24 | "Spec 72's missing checks (within 3 s with no reload, earlier text unchanged, build-started visible while running, the walkthrough I watch; C5 closed by the writer) are recorded in request 01's request.md as one correction row, "back-filled <date> from <path:line>". Spec 72 itself is not touched." | landed docs/constitution/requests/01-open-dossier/request.md#checks-and-corrections; contract.md C7 | |
| 23 | 2026-09-24 | "This session's statements, and mine from the two earlier sessions (S1–S15 in the plan file), go into a new request, 02-request-process/, verbatim. Leave their read-back ✓ for me." | landed docs/constitution/requests/02-request-process/statements.md | |
| 24 | 2026-09-24 | "The handover rule, from the comparison. Before a session starts its own work, every item the previous session handed over gets an outcome by name: done, queued (say where), or accepted by me. That covers the next step, unverified checks, noted-but-not-fixed items, and contract acceptance rows. Put the rule where each step will actually see it: the opener, decider, writer and correction briefs; the Checks-and-corrections table; and the CLAUDE.md §2.3.1 diff (a log entry names its request and the part of the scenario still uncovered, and never says "nothing queued" while its request is open). A check that shows up unverified a second time gets an owner or my explicit acceptance. A noted gap becomes a backlog row." | landed docs/constitution/requests/{opener,decider,writer,course-correction}.md#handover-first; contract.md C8 | |
| 25 | 2026-09-24 | "Our own development process on this repo. We run each piece of work as a "request" (ADR 0209, docs/constitution/requests/). The question is whether the request templates, and the prompts that turn them into real files, give a model enough to do each step without drifting. Where they don't, fix them." | landed docs/constitution/requests/02-request-process/request.md#objective | |
| 26 | 2026-09-24 | "No code, no commit (K8), no branch (N18), no new tests (K7), no new ADR, never edit docs/constitution/00–99 or coding-tool-prompt.md (N14). CLAUDE.md edits are Ask-First: show the diff in chat and apply only after I say yes." | landed docs/status/agent-context.md (2026-09-24 entry, honoured this session) | |
| 27 | 2026-09-24 | "yes" — answer to the CLAUDE.md §2.2 / §2.3 step 8 / §2.3.1 diff shown in chat | landed CLAUDE.md#22-mode-a, #23 step 8, #231 | |
| 28 | 2026-09-24 | "what is this non sense where to watch will not always be ther in that case what we will do just think\" | landed docs/constitution/requests/02-request-process/contract.md#decisions C5 (amended) | |
| 29 | 2026-09-24 | "yes do it" — answer to "Shown on optional at Open; decider proposes, owner ticks at read-back; command output when nothing is watchable. Apply?" | landed docs/constitution/requests/README.md#how-to-run-one-request-what-you-type-where-with-which-model; decider.md#writes; 02-request-process/contract.md C5 | |
