# 0244. Understanding reads every ticked folder in full, writes routes as seams, and folds nested parts

**Status:** Accepted — decided 2026-10-02, code built (open demo: see its spec Status line) (spec phase-b/91, unit U48)
**Date:** 2026-10-02
**Unit:** **U48** ([unit-catalog.md](../roadmap/unit-catalog.md)) · stream `agent-context`
**Request:** [05-product-brain-and-repo-docs-from-code](../constitution/requests/05-product-brain-and-repo-docs-from-code/request.md) — statements #70–#88
**Scopes:** spec [phase-b/91](../constitution/specs/phase-b/91-understanding-reads-every-ticked-folder/spec-plan.md)
**Supersedes:** [ADR 0159](0159-a-block-is-a-ticked-part-at-folder-grain-and-understand-product-writes-the-roster.md) §3
(`understand-product` writes no seams) and its Rejected item "Write `unknown` seams", for routes the repo docs found in code.
**Amends:** [ADR 0141](0141-product-shows-a-parts-tree-understanding-re-runs-on-a-click-or-a-new-repo-never-on-a-push.md) §1
("Labels never change what is read") · [ADR 0142](0142-the-parts-tree-is-a-real-tree-breadth-first-folders-to-depth-3-per-node-confirmation-and-an-honest-empty-state.md) §5 copy ·
[ADR 0231](0231-repo-docs-are-a-hosted-per-repo-document-set-about-the-code-separate-from-the-product-brain.md) amendment
(folder pages at the tree's top two levels) · [ADR 0233](0233-repo-docs-are-written-by-ai-and-verified-by-code-through-a-link-index-and-part-descriptions-come-from-them.md)
§1 (what a link is checked against) and §2 (the per-repository cap) ·
[ADR 0236](0236-a-brain-claim-is-checked-by-code-for-names-and-by-ai-citing-repo-docs-lines-for-where-and-how-flagged-signatures-return-on-the-next-understanding-run.md) §2
(the evidence a name claim is checked against).
**Narrows:** ADR 0159 §1 (one block per *outermost* ticked part) and §4 (a person's edit wins — except on the new Start fresh button, §5).
**Keeps:** [ADR 0093](0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md) §1/§5,
[ADR 0232](0232-repo-docs-are-a-named-exception-to-adr-0015-described-to-customers-as-a-read-only-mirror.md) §2 (what may be stored),
ADR 0231 §2 (repo docs stay separate from the brain), [ADR 0122](0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md),
[ADR 0158](0158-the-product-description-reads-the-whole-mirrored-corpus-under-a-budget-not-the-readme-alone.md) §1, ADR 0039, ADR 0035/0047.

## Context

On 2026-10-01 the owner re-ran "understand product" on personalAgent (job `cf0c7c78`, two repos). The read-only
investigation recorded in request 05's ledger entry found, among others:

- **A duplicate android part.** The owner labelled both `android` and `android/app`; `sync_roster_from_parts`
  writes one block per label with no nesting rule (the parts tree says the precedence is "a product decision
  nobody has made", `PartsTree.tsx:203-206`).
- **Empty `docs/` folder pages and a template purpose.** The repo-docs pass reads only code and build files
  (spec 84 VD9), so a folder of written docs is skipped and its block falls back to the template sentence.
- **Most of the selected code is never read.** 12 files per page, the first 8,000 characters of each, folder pages
  only to depth 2, at most 40 folders, 150,000 characters per repo. On personalAgent `android` has 11 unseen
  readable files, `android/app` 9, `backend` 3; `deploy/f14-cloud-run.sh` is cut at 8,000 of 9,471 characters.
- **False "not found" claim flags that sent unchanged signatures back** (16 not_found, ~11 false): route links
  never verified because the code map has no handler file for a route; config values (the GCP project name)
  that the repo docs are forbidden to store; doc paths never linked.
- **No seams.** ADR 0159 §3 kept seam writing in `import-product` because "no codebase map is stored hosted-side".
  ADRs 0232/0233 changed that premise: the repo docs now store route identifiers from a per-run clone.

The owner's rulings are statements #70–#88 of request 05. Product understanding is rare and important:
"dont worry about llm cost its not something we do frquently so its okay" (#87).

## Decision

### 1. A ticked folder is read in full, after an AI skip check

For every folder the owner ticked as a part, re-understanding (and a first read) lists the whole tree under it,
every subfolder, with file sizes. Files on the never-open list (spec 84 VD4: `.env*`, `*secret*`, keys,
keystores, `.properties`, over 1 MiB) are never listed, offered or opened.

One cheap model call per repo sees paths, sizes and the first lines of each file. It marks only clearly useless
files "skip" — lockfiles, generated output, vendored copies, binary-like data — each with a one-line reason.
**Everything not skipped is read in full:** no per-page file cap, no per-file character cut, no per-repo
character cap, and a page for every subfolder that directly holds a file, at every depth. A folder too big for
one call is split across several calls; it is never sampled.

- **Default is READ.** An unsure verdict, a verdict for a path that wasn't offered, a cut-off reply, an empty
  reply or an unparseable one reads the file (ADR 0122: a broken reply is never a decision).
- **Nothing silently gone** (ADR 0158 §1). Every skip shows on its folder page with its reason.
- **Stable marks.** A file whose content is unchanged keeps its earlier read/skip mark on the next run; only new
  or changed files are offered to the skip check.
- **Unticked folders keep today's lighter read** (spec 84 VD9's limits).

This amends ADR 0141 §1 and ADR 0142 §5's copy: a label now decides **how deeply** a folder is read. It still
never decides **whether** the repo is read — the whole repo is read as before, so 0141's Rejected item ("ticks
that skip folders") stands. It amends ADR 0233 §2: a ticked part has no per-repository cap; every call stays
bounded by splitting. It amends ADR 0231's folder-page grain: ticked parts get pages at every depth.

**Why a model choosing files is acceptable here when ADR 0158 §2 / 0161 removed model ranking.** Those removed
a model *choosing which customer documents feed the brain*, whose non-determinism redrafted signed sections.
Here the model only removes junk, defaults to reading, shows every skip, and keeps its mark for an unchanged
file, so a re-run with no change produces the same read.

### 2. A folder of written docs is read and linked

A folder with no code files (e.g. `docs/`) lists and reads its markdown (`.md .mdx .txt .rst`, from the doc mirror
or the clone), gets a "what it does" line, and its part gets a real purpose (spec 84 VD14's rule, unchanged).
Each markdown file gets a `file` link, so a claim naming a doc path becomes checkable. This extends ADR 0233 §1:
a link to a markdown file is checked against the clone's file list, since the code map has no markdown.
Storage is unchanged (ADR 0232 §2): paths and our own text, never copied content; `assert_storable` guards
every body. The summary does not restate what the brain's sections say (ADR 0231 §2).

### 3. Re-understanding writes the backend's routes as seams; callers are confirmed by a person

Every route the repo docs found becomes a seam whose provider is the (folded, §4) ticked part holding its
handler file, with **one `unknown` consumer row** ("unknown consumers — human check", ADR 0093 §5 — never zero
rows). No consumer is guessed, not from the other repo's docs nor from anywhere else. An admin confirms a caller
on Product → Connections with a small dropdown that records it through the existing
`POST /api/products/{id}/seams/{seam_key}/consumers` as evidence `declared`.

Seam keys use the part's block key (`{block_key}:{METHOD}:{route}`), the format `import-product` uses at repo
grain; the two grains never collide and are surfaced, not merged (ADR 0159 Consequences). A route outside any
ticked part writes no seam and is named in the job output. This supersedes ADR 0159 §3.

### 4. A labelled folder inside another labelled folder folds into the outer part

Within one repo, a labelled folder whose ancestor is also labelled produces no block of its own: it folds into
the outermost labelled ancestor, which with §1 already reads everything inside it. The inner label stays stored
in the parts answer. The parts tree shows a hint while labelling ("folds into `android` — remove that label to
make two parts"). To get two parts the owner removes the outer label. This narrows ADR 0159 §1 and settles the
open precedence named in `PartsTree.tsx`.

### 5. Two buttons: Re-run understanding keeps everything; Start fresh rebuilds

- **Re-run understanding** (today's button) deletes nothing. A block for a part that is now folded stays and is
  shown on Product as "folded into `<outer>`". A person's edits win (ADR 0159 §4, spec 84 VD14).
- **Start fresh** (new, admin only, with a confirm box naming what will be lost — "3 descriptions you edited,
  2 callers you confirmed") deletes the product's blocks, realizations, seams and consumers, then rebuilds them
  from the current labels, and rewrites every repo's docs as on a first read (skip marks redone).
  It **never** deletes or edits brain sections, their versions, signatures or approvals (ADR 0047/0035), nor the
  `decisions/request-*` pages a shipped close wrote (spec 86 VD8). Sections redraft only if their inputs changed,
  and a changed section's signature returns through the existing stale path (ADR 0039: surfaced).

This is the one place a person's roster edit can be discarded, and only by that person's explicit click.

### 6. A name the repo docs never link is searched for in the code

When no verified repo-docs link backs a name claim, the claim check searches the repo's code at the commit the
repo docs were read from, for the exact whole-word name, read-only, through a per-run clone (ADR 0015/0149, the
24-hour cache of ADR 0193). A hit in a code, build, script or config file → **found**, "text match in
`<path>:<line>`". Hits in written docs (`.md .mdx .txt .rst`) never count, so a name that lives only in a plan
stays **not found**. Never-open files are never searched. Nothing but the mark and its path:line reason is
stored. Code decides the mark (ADR 0236 §2's rule, ADR 0006). This amends ADR 0236 §2's evidence set.

### 7. Understanding is not cost-cut

Understanding runs at a handful of moments (ADR 0141 §3 / 0233 §4), so reading completeness wins over call
count. The skip check shares the `repo_docs` model key (no new key). `repo_docs` and `brain_claims` move from
low effort / 8000 tokens to high effort / 32000 tokens — the `baseline_deriver` row (K6, owner-approved #88).
The model is unchanged, so both keys stay in class B of the ADR 0116 table.

## Rejected alternatives

- **Keep the per-page/per-file caps and raise them.** Any cap re-creates "we skipped things" (#75–#76).
- **Read every file of a ticked folder with no skip check.** `backend/uv.lock` alone is ~94k characters of noise.
- **Guess seam consumers from the other repo's docs.** Invented consumers are what ADR 0093 §5 forbids.
- **Leave seams to `import-product`.** No hosted run calls it on a product built from parts.
- **Delete a folded part automatically.** The owner: "i think we should not risk it" (#84) — Start fresh is the
  explicit path instead.
- **Mark every unlinked name "not checked"** — hides real plan-only names (Q1 option B). **Keep "not found"** —
  false flags keep returning signatures (Q1 option C).
- **A new kind for role "other".** No neutral kind exists; the mapping stays `service` and nesting removes the
  case that caused the confusion (#82).

## Consequences

- The first understanding run after this ships changes part purposes, adds seams and drops the folded block from
  new rosters, so §01/§03/§05/§12 inputs move once: those sections redraft once and their signatures return for
  re-signing once — intended, and surfaced (ADR 0039; spec 84 Review Note 1 precedent).
- A re-run after that reads the same files, keeps the same marks and writes no new seams, so it re-opens nothing.
- Deleting a repo connection still leaves its blocks and seams (an existing gap); Start fresh clears them.
- More model calls and longer replies per understanding run, accepted by the owner (#87).
