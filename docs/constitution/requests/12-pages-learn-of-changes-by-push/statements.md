# Statements — request 12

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
| 1 | 2026-10-12 | reconstructed — confirm: the owner believed moving the web app from pull to push is one `/tech-change` session (`claude-code-prompt-push-not-pull-review-and-evidence.md:10`–`:11`, repo root, untracked) | landed evidence.md (the review's verdict: more than one session) and [ADR 0266](../../../decisions/0266-a-change-record-written-by-database-triggers-tells-the-web-app-what-changed.md)#problem | ✓ 2026-10-12 |
| 2 | 2026-10-12 | reconstructed — confirm: the owner chose "2 sessions" — this Mode A session writes the request, decisions, spec and tasks; the next session (Mode B) implements all tasks (`claude-code-prompt-push-not-pull-mode-a.md` §1, repo root, untracked) | landed [phase-b/99](../../specs/phase-b/99-pages-learn-of-changes-by-push/spec-plan.md)#start-here | ✓ 2026-10-12 |
| 3 | 2026-10-12 | "Yes, use it (Recommended)" — pick to "Done-scenario for the request: 'I start a repo connection on the Product page and the checklist updates without me waiting on a timer; I open a request and see a teammate's decision appear without refreshing.' Is this your scenario?"; option text: "The request.md records this sentence as your done-scenario." | landed request.md#scenario--the-done-condition | ✓ 2026-10-12 |
| 4 | 2026-10-12 | "Tier 2, client first (Recommended)" — pick to "Scope of the Mode B build. Analogy: Tier 1 = a doorbell wired to a clock that checks the mailbox; Tier 2 = the mailbox itself rings when a letter lands. The pages see the same signal in both tiers."; option text: "One build: the event contract and page switch-over come first, then the database change record. Real push for every writer, including job subprocesses." | landed contract.md C1; [phase-b/99](../../specs/phase-b/99-pages-learn-of-changes-by-push/spec-plan.md) VD1 | ✓ 2026-10-12 |
| 5 | 2026-10-12 | "Database triggers (Recommended)" — pick to "Who writes the change record when a request, repo or job row changes?"; option text: "The database writes it on every insert/update, from any process. No edits to ~318 call sites. Cost: two dialects (SQLite + Postgres) in one migration." | landed [ADR 0266](../../../decisions/0266-a-change-record-written-by-database-triggers-tells-the-web-app-what-changed.md)#decision | ✓ 2026-10-12 |
| 6 | 2026-10-12 | "No new tests (Recommended)" — pick to "Tests (K7): may the Mode B session add new tests for the change record and the stream?"; option text: "Proof is a scratch DB, a subprocess write, a real uvicorn and Playwright. Existing related tests run once at the end." | landed [phase-b/99](../../specs/phase-b/99-pages-learn-of-changes-by-push/spec-plan.md) VD10 | ✓ 2026-10-12 |
| 7 | 2026-10-12 | "A and create a detailed prompt for both sessions so that they can run independently in their respective sessions" | landed [phase-b/99](../../specs/phase-b/99-pages-learn-of-changes-by-push/spec-plan.md)#start-here (two sessions A → B; Status `decisions-closed`) and the two hand-off prompts `claude-code-prompt-push-not-pull-mode-b-session-a.md` / `-session-b.md` (repo root, untracked) | ✓ 2026-10-12 |
| 8 | 2026-10-12 | "Move both to stream (Recommended)" — pick to "VD6 says to delete the Product page's own repo poller (Product.tsx:319) and keep only the checklist's poller. But the Product page's five-step journey and parts tree read that poller's data. The checklist poller lives only on the Repositories tab. If I delete it as written, the Overview steps stop moving during a repo read until the person reloads the page. What should I do?"; option text: "Keep the Product page's reader, but switch it to the stream (repo frames, 2 s fallback). Overview and the checklist both update live, and neither polls while the stream is up. I record the change as a dated note in VD6 and Review Note 1." | landed [phase-b/99](../../specs/phase-b/99-pages-learn-of-changes-by-push/spec-plan.md) VD6 and Review Note 1 (dated amendment 2026-10-12) and `tasks/03` Step 3 | ✓ 2026-10-12 |
| 9 | 2026-10-12 | "Skip it (Recommended)" — pick to "Some run sessions are not tied to any request (their request id is empty). When such a session changes, what should the change record do?"; option text: "No row is written. No request page re-reads for a session that belongs to no request." | landed [phase-b/99](../../specs/phase-b/99-pages-learn-of-changes-by-push/spec-plan.md) VD12; `0074_change_log.py` (`sessions` triggers `WHEN … dossier_id IS NOT NULL`) | ✓ 2026-10-12 |
| 10 | 2026-10-12 | "Postgres not used ignore that just test with docker and sql" — answer to "Postgres is not used in production, but Docker is installed here. Should I run the new migration and triggers against a throwaway Postgres container?" | read as: test the migration in a throwaway Postgres container with plain SQL; done in session B (phase-b log 2026-10-12, `tasks/04`) | ✓ 2026-10-12 |
