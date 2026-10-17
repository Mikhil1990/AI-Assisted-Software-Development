# Statements — request 13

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
| 1 | 2026-10-17 | "i think first thing we should do is display repo docs first i think its nothing but a folder structure so can we create a tab in product page where we show the repo docs as file structure on left side with a drop down to select the repo for which repo docs are created and on the right the file viewer which views the selected file and folder structure is just a file tree which you find in a document management system." | landed request.md#Objective; contract.md#C1; ADR 0270 §1 | ✓ 2026-10-18 |
| 2 | 2026-10-18 | "i assumed repo docs would have its own folder structure or some file structure like confluence pages if not then lets discuss what it currently is and what is needed" | landed contract.md#C2 (no stored hierarchy, evidence Update 2026-10-18); ADR 0270 Problem | ✓ 2026-10-18 |
| 3 | 2026-10-18 | "lets go with option2" — pick to "What is needed to get a Confluence-like tree" (options: 1 pages tree from the keys; 2 pages under their code folders, with each page's linked source files as links below; 3 real file tree with stored file text); option text: "Each page sits under the folder it describes. Under each folder page, the source files it links to show as GitHub links. The loose pages stay at the top." | landed contract.md#C2, #C8, #C9; ADR 0270 §3–§4; phase-b/100 VD8–VD10 | ✓ 2026-10-18 |
| 4 | 2026-10-18 | "new tab called repo docs for multiple repos i mean you keep drop down the ones selected you show the tree for that and along with fileviewer to view that md file or whatever what button you are saying i dont understand" | landed contract.md#C1; ADR 0270 §1; phase-b/100 VD1, VD3 | ✓ 2026-10-18 |
| 5 | 2026-10-18 | "A" — pick to "what happens to that button?" (the "Repo docs" button on each repo card in Product → Repositories); option text: "The button stays. Clicking it opens the new Repo docs tab with that repo already picked. You keep only one reader." | landed contract.md#C1; ADR 0270 §2; phase-b/100 VD2 | ✓ 2026-10-18 |
| 6 | 2026-10-18 | "A" — pick to "a repo that was never read"; option text: "List the repo in the dropdown with a short state, for example \"personalAgent — not read yet\". When you pick it, the right side shows the message you already see today, such as \"Repo docs appear after this repository is read\" or the failure reason." | landed contract.md#C3; phase-b/100 VD3 | ✓ 2026-10-18 |
| 7 | 2026-10-18 | "A" — pick to "sharing a link to a page"; option text: "The address holds the repo and the page. Your colleague lands on the same page, and a browser refresh keeps your place. Switching to another tab and back drops the repo and page, as other Product tabs already do." | landed contract.md#C4; phase-b/100 VD4 | ✓ 2026-10-18 |
| 8 | 2026-10-18 | "A" — pick to "a line that points to another repo's docs"; option text: "Keep it as a label you cannot click." | landed contract.md#C9; phase-b/100 VD10 | ✓ 2026-10-18 |
| 9 | 2026-10-18 | "A" — pick to "the loose pages at the top"; option text: "Overview, Entry points and Contracts are pinned first in that order. The workflows are grouped under a \"Workflows\" folder you can collapse. The request pages sit under \"Decisions\". The code folders follow, A to Z." | landed contract.md#C6; phase-b/100 VD7 | ✓ 2026-10-18 |
| 10 | 2026-10-18 | "A" — pick to "folders with no page of their own"; option text: "Join the empty folders into one row, as VS Code does (▾ app / ▾ src/main / ▸ java/com/personalagent). You need fewer clicks, and each row you see has a page." | landed contract.md#C7; phase-b/100 VD8 | ✓ 2026-10-18 |
| 11 | 2026-10-18 | "A" — pick to "which source files show under a page"; option text: "Under each folder page, list every file that page links to, once per page, even when the file lives elsewhere. The same file can then appear under two pages. Workflow and other loose pages list no files; their files show as links inside the page text." | landed contract.md#C8; phase-b/100 VD9 | ✓ 2026-10-18 |
| 12 | 2026-10-18 | "A" — pick to "links to a class, a name or a route"; option text: "The tree lists files only. Class, name and route links stay as chips inside the page text, as they are today. The tree stays short and readable." (same message proposed for read-back: Profile stays first and editable; out-of-date and failed pages keep today's mark on the tree row and the page; no search box) | landed contract.md#C8, #C10, #C13; phase-b/100 VD9, VD11, VD13 | ✓ 2026-10-18 |
| 13 | 2026-10-18 | "A" — pick to the read-back of request 13 (#1–#12, plus the proposed Shown on, Walk, defaults, loading and no new tests); option text: "All tick" | landed request.md#Scenario (Shown on, Walk ticked); contract.md (all rows confirmed); phase-b/100 Status | ✓ 2026-10-18 |
