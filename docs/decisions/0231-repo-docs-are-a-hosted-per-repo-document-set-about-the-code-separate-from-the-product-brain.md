# 0231. Repo docs are a hosted, per-repo document set about the code, separate from the product brain

**Status:** Accepted — owner rulings 2026-09-30 (discovery session, docs lane, stream `agent-context`); code built — unit U41 (spec phase-b/84; owner demo pending, see its Status line); §6 answered by the 2026-09-30 amendment (the structure of the set); folder-page grain amended by [ADR 0244](0244-understanding-reads-every-ticked-folder-in-full-writes-routes-as-seams-and-folds-nested-parts.md) (2026-10-02: ticked parts get pages at every depth)
**Date:** 2026-09-30
**Request:** [05](../constitution/requests/05-product-brain-and-repo-docs-from-code/request.md)
**Amends:** [ADR 0096](0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md)
§1 (the repo profile becomes one file of the repo docs set; §2–§7 stand unchanged).
**Relates to:** [ADR 0154](0154-the-architects-sections-are-captured-from-real-records-section-09-from-the-customers-own-decision-records-02-04-06-08-from-closed-features.md) §1
(§09 lists decision records; the repo docs hold them — see §4).

## Context

Everything product setup writes today is drafted from the customer's mirrored docs and interview
answers, never from the code ([findings](../status/product-brain-and-repo-docs-correction.md) A1, A4).
The customer's docs describe the plan, not the code: request `422e003c`'s signed §12 glossary carried
"EventSink — the single interface into which all collectors emit…", copied from the product brief,
and false in the code. The only per-repo document we keep, the repo profile (ADR 0096), deliberately
excludes folder layout and "what the code does". There is no per-repo record of what the code is.

## Decision

### 1. The repo docs are a set of files and subfolders per repo connection, hosted, and ours

One set per `repo_connection`, kept on our servers. The format and content are the platform's own
documentation of the customer's repository ("our IP"). The focus is **the code**: its structure, what
each part does, and the decisions (ADRs) that shaped it. It is **not** written into the customer's git.

### 2. Separate from the product brain, and never a copy of it

Both are produced during product setup; they stay separate objects. The brain says what the product
is and is ratified by people (ADR 0035). The repo docs say what this repository's code is; they are
never signed. Anything the brain already states is not repeated in the repo docs — the repo docs link
to it instead.

### 3. The repo profile is one file of the set

The existing repo profile (ADR 0096) becomes one file inside the repo docs. It keeps every rule it has
today: five short sections, edited freely with no gate, never signed, and the only file materialized
into the working tree as `.sdlc-agent/AGENTS.md`.

### 4. ADRs in the repo docs come from real decisions only

Two sources, nothing else:
- every decision record the customer already has in the repository (read from the doc mirror);
- every code-level decision our own flow makes for a request (design and spec), written as a repo
  ADR that **links to the product-level decision in the brain** it serves.

The AI does **not** reconstruct "why the code is this way" ADRs from code or git history — that
guesses at intent, the same failure as EventSink. Brain §09 (ADR 0154 §1) lists decision records with
a link; the record's content lives in the repo docs, so the two do not duplicate.

### 5. The developer's Claude Code gets the repo docs as context

Beyond the materialized profile, the rest of the set reaches the developer's Claude Code through our
runtime as context — for implementing a request and for answering its questions. How it is delivered
(which command or bundle, which slice) is a Section B decision and is not fixed here.

### 6. The structure is decided in its own session

The exact file and folder layout, and what each file holds, are the first Mode A session of unit U41.
This ADR fixes the object, its boundary with the brain, and its sources — not its layout.

## Rejected

- *Widen the repo profile to hold the code facts* (superseding ADR 0096 §2): a document regenerated
  on every read would overwrite the owner's free edits, and ADR 0096 records that long generated
  overviews in a coding tool's context measured slightly negative.
- *Docs are enough, no code reading*: the EventSink claim was in the docs and false in the code.
- *AI-reconstructed ADRs from history*: invents intent.

## Consequences

- Storage needs its own exception to ADR 0015 — [ADR 0232](0232-repo-docs-are-a-named-exception-to-adr-0015-described-to-customers-as-a-read-only-mirror.md).
- How the set is written and kept correct — [ADR 0233](0233-repo-docs-are-written-by-ai-and-verified-by-code-through-a-link-index-and-part-descriptions-come-from-them.md).
- Section B (brief, questions, design) decides which later steps read the repo docs.

## Amendment — 2026-09-30: §6 answered, the structure of the set

Owner ruling in U41's structure session (docs lane, stream `agent-context`): "i agree with your
recommendations", with the direction to anchor the structure on this repo's own `docs/` and the
open-dossier history rather than on personalAgent. §1–§5 are unchanged; this section fills in §6.

### Why this shape

This repo's docs drifted wherever facts were hand-typed (counts, links by title, status prose) and
held wherever a view was generated from one source (ADR 0051). The request/dossier flow took about
40 ADRs (0182–0229), four of them replaced within days (0185→0220, 0186→0211, 0187→0213,
0197→0205), because each decided one slice of a workflow that was written down nowhere as a whole —
ADR 0216: "There is no single table saying, per step, what document goes in and what comes out."
The step-by-step workflow references were written only afterwards, for drift control.

### The pages of one repo's set

| Page | Grain | Holds | Filled by |
|---|---|---|---|
| **Overview** | one per repo | what each page answers, the commit last read, the out-of-date pages, the folder tree | code only |
| **Profile** | one per repo | ADR 0096's five sections, unchanged; the only page materialized into the working tree | as ADR 0096 |
| **Entry points** | one per repo | one row per route, command, job, listener or env var → its handler (link), its folder, one line of what it does | code fills rows; AI writes the one line |
| **Contracts** | one per repo; one page per contract past ~300 lines | each data shape that crosses a boundary (payload, event, table, shared enum): fields, who writes and who reads each, allowed values, identity and idempotency rules. The **providing** repo holds a contract; a consuming repo links to it | AI, every field linked |
| **Folder pages** | one per folder at the parts tree's top two levels, ticked or not | what it does (this line is the part's `purpose`, ADR 0233 §3); what each file owns; entry points; contracts it reads or writes; depends on / used by; tests; not found in code | AI; edges and tests by code |
| **Workflow pages** | one per user-triggered flow that crosses folders; none in a repo with no such flow | the trigger; one table *step · what happens · function · goes in · comes out · state after*; branches (reject, failure, retry); where the flow leaves the repo (→ contract); the one function that owns any ordering rule, flagged by code if a second copy exists | AI traced from the entry points; each function linked through its file |
| **Decisions** | one entry per decision; index generated | the customer's records as links into the mirror (never copied); our flow's code-level decisions in full (§4), each linking to the brain decision it serves. Every entry carries a **Changes:** line naming the workflow steps, contracts and folder pages it touches, as checked links | mirror; design and spec; the close pass (ADR 0235) |

A small repo gets the overview, profile, entry points, contracts and its folder pages; workflow and
decision pages appear only when a flow crosses folders or a record exists.

### Rules on every page

- Current state only: no counts in prose, no dates, no history or status narration. ADRs are linked
  by number, never by title.
- Every line carries a checked link or is marked unverified (ADR 0233 §1); nothing is signed (§2).
- Output caps: overview ~40 lines, folder page ~120, workflow ~40 steps, entry points one line per
  row, contracts ~300 lines before splitting.

### One home, the brain on the other side

| Fact | Lives in | The other side |
|---|---|---|
| Goals, scope, stakeholders, glossary, quality | brain §01, §03, §10, §12 | not in the repo docs |
| Parts: name, one line, owner | brain §05 roster | the folder page holds everything below the one line; the one line is taken from it |
| Seams | brain §05 (provider, consumers, identifier) | fields and rules on the providing repo's contracts page |
| Runtime | brain §06 tells the story (ADR 0154 §3) | step → function on workflow pages; §06 links to them and never restates them |
| External interfaces | brain §03 names them | handlers on the entry-points page |
| Decisions | brain §09 lists them with a link | content in the decisions pages (§4) |
| Deployment, risks | brain §07, §11 | not in the repo docs |
| Commands, preconditions, local rules, do-not-touch | the profile | not repeated elsewhere in the set |

### Rejected

- *Pages per ticked part only*: the set would be empty on a repo's first read, before anyone ticks.
- *One long page*: a changed file marks most of it out of date.
- *Carrying over this repo's arc42 01–12, guardrails, status ledgers, specs, help pages*: product,
  process or diary material — the brain's or ours, not a document about one repository's code.
