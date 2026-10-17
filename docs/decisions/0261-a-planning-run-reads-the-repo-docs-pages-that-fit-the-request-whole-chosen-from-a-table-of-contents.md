# 0261. A planning run reads the repo-docs pages that fit the request, whole, chosen from a table of contents

**Status:** Accepted — decided 2026-10-11, code built (open demo: see its spec Status line)
**Date:** 2026-10-11
**Stream:** `agent-context`
**Builds on:** [ADR 0244](0244-understanding-reads-every-ticked-folder-in-full-writes-routes-as-seams-and-folds-nested-parts.md) §7 (not cost-cut), [ADR 0231](0231-repo-docs-are-a-hosted-per-repo-document-set-about-the-code-separate-from-the-product-brain.md) (the repo docs set), [ADR 0238](0238-every-planning-run-reads-the-runtime-context-bundle-which-gains-repo-docs-session-digests-answers-and-learnings.md) VD8.
**Supersedes in part:** [ADR 0247](0247-design-reads-the-gate-conditions-and-the-repos-build-commands-writes-its-own-risks-and-reads-what-the-caps-leave-out.md) §4 — for **repo-docs pages only**. The "split, never cut" rule for the brief, answers, learnings, digests and build-command pages stands.

## Problem
Prod data, request `baa206d2-…`, 2026-10-10 (read from `AppTraces`): the repo docs of one repo are 31 pages, 137,183 characters. Every planning run reads all of them. The caps keep 24,000 characters. The other 115,228 are read in 20,000-character parts, one model call per part, and come back as free-form notes.

- A reading call writes 18–22k characters of notes for 20k characters read. The notes are close to a copy of the text.
- The notes are not stored, not shown and not checked. They live for one plan call.
- The notes go into the plan prompt with no size limit, so the slot cap is bypassed.
- The level-2 run made 6 reading calls and 1 plan call (851 s, 69,635 output tokens). The Design run made 7 reading calls, 1 design call and at least 5 evidence calls, and repeated the same read.
- The saved spec is about 6,300 characters. The same docs were read in full about three times for one feature.

ADR 0244 §7 ("read everything selected, split, never cut") was decided for **Understanding**, which builds the repo docs from code. ADR 0247 §4 carried it into feature-time planning. The repo docs exist so a feature run does not have to read the whole repo again. A feature run now reads all of the docs instead.

## Decision (owner-closed 2026-10-11)
1. **Pick pages, read them whole.** A planning run (Analysis, level-2, Design) does not read every repo-docs page. It reads the pages that fit the request. A chosen page is read **whole** and goes into the plan prompt as it is. No page is trimmed and no page is turned into notes.
2. **The table of contents is always in the prompt.** For every page of every connected repo: key, kind, title, folder path, and the folder page's short summary. The planner sees the name of each page it was not given.
3. **How pages are chosen — two steps.**
   - *By rule:* the overview, `contracts`, `entry_points` and `decisions` pages; the folder pages whose folder path matches the repos and blocks the brief names; and the pages those pages link to, one step out.
   - *By one small model call:* it sees the brief and the table of contents. It returns page keys to add or remove. It returns keys only. Same model key, low effort, short output. The call is told to include a page when in doubt. It is not a tool loop.
   - A failed pick call fails the run (ADR 0238 VD8), like any other call of the run.
4. **Fetch one more.** The plan reply may name page keys it still needs. The run then reads those pages and calls the plan once more. At most one repeat.
5. **One choice per request.** The Analysis run saves its choice for the request. Level-2 and Design start from it and may add pages by §4. They do not pick again from nothing. The request page records the chosen and the skipped keys.
6. **A pass stays only when the chosen pages do not fit.** If the chosen pages are over the prompt slot, the old reading pass runs on the **surplus** only, and each part's notes are capped at 3,000 characters. Notes may keep only facts that bear on the request. This is the same rule as before for text that does not fit, with a cap on the output.
7. **What does not change.** Understanding, and the repo-docs update at the close of a feature or a bug, still read in full (ADR 0244 §7 stands there). Claude Code planning (`plan-context`) is unchanged (ADR 0248 §3/§4). The evidence page step is **not** changed here — narrowing it to the pages the Design cites is a separate follow-up.

## Rejected
- **Keep reading every page, only make the notes shorter.** Still 6–7 calls per run and still the same read three times.
- **Raise the caps and put every page into the prompt.** Costs the most input, and the planner gets 137k characters of mostly unrelated text. ADR 0247 also rejected it: it still cuts on a bigger repo.
- **Pick by rule only.** A rule cannot see a page that is related by meaning but not by path or link.
- **A tool loop where the model browses files** (a full harness). Input is small (700–5,000 tokens per call). Output is the cost. A harness adds calls and a new failure mode. Revisit only if inputs grow far past the model window.
- **A proof run before building** (replay of request `baa206d2-…`, side-by-side plans). The owner chose to build and test in the next real feature cycle. See Consequences for what that cycle must check.

## Consequences
- A typical run reads about 15 of 31 pages, an estimate (about 40k of 137k characters for `baa206d2-…`). It makes 1 small pick call instead of 6–7 reading calls. Level-2 and Design reuse the choice.
- **Quality risk, accepted by the owner:** the picker can miss a page the feature needs. The plan then misses a fact, and nothing in the plan says so. The table of contents, the "when in doubt" instruction, the fixed always-included pages, link neighbours and the §4 fetch make this smaller. They do not remove it.
- **The next feature cycle is the test.** The chosen and skipped keys on the request let the owner judge it. A page that the plan needed and the picker skipped is a defect of this decision. The first such miss reopens §3.
- The manifest row `repo_docs` records the chosen keys, the skipped keys and `pass_chars` for the surplus (§6).
- No migration is decided here. Where the per-request choice is stored is the spec's call. A migration is allowed if the spec needs one.
- Spec and unit: not written. Next is a Mode A session on the spec (it must say where the choice lives, the exact rule for "matches the brief", and the slot size for chosen pages), then Mode B.
- ADR 0247 §4's "about 7 extra calls on the SMS repo" no longer holds for repo-docs pages once built.

## Owner statements (verbatim, 2026-10-11 — no request folder exists for this topic: the ADR 0209 §1 exception, owner-directed)
- "We do product understanding and create repo docs so that when a new feature comes we do all parts of the PDLC properly. Heavy reading is fine during understanding, and when repo docs are updated after a feature or bug is closed — but not during the feature. Something is wrong. We might not need a full agent harness, but some tools to optimize input and output text."
- "we need search tools to get right context and also does repo docs have same structure across repos even for future products which onboard on our app can we build a expected map which a search tool can use to fetch right tokens do we need a claude like glob tool or llm itself can do that"
- "is reading pass like evidence session can we use cheaper LLM and smaller output or what should be idea lets dicsuss all that"
- "Lets do A but will it degrade quality"
- "lets not do any prove test lets implement and anyways when we implement few things we will test it later when we run feature developement cycle so write adr now and point B do we need discussion or should i trust your recommendation if any doubts please ask"

## Addendum 2026-10-11 — Mode A session for spec phase-b/96 (statements and one correction; no decision above changes)
Spec: [phase-b/96](../constitution/specs/phase-b/96-a-planning-run-reads-the-repo-docs-pages-that-fit-the-request/spec-plan.md), unit U53. Evidence: its `evidence.md`.

**Correction of a Consequences estimate (evidence, not a decision).** On the 2026-10-11 prod snapshot, the §3 rule alone chooses 22 of the 41 pages of the product's two repos for `baa206d2` (73,079 characters), not "about 15 of 31 … about 40k". The brief's blocks are top-level folders, so 17 of 19 folder pages match.

**Owner statements this session (verbatim; each is the owner's reply to the question named):**
| # | Question | Statement | Where it landed |
|---|---|---|---|
| S1 | End of evidence: start the decisions or correct the evidence | "A" | Phase 2 started |
| S2 | Slot for chosen pages | "A" | spec VD5 — 100,000 characters |
| S3 | Which repos the table of contents lists | "A" | spec VD2 — every repo of the request's product |
| S4 | Where the choice is stored | "A" | spec VD9 — new table `repo_docs_choices`, migration 0073 |
| S5 | `decisions/request-*` pages and the link step | "A" | spec VD3 — index fixed; request pages picked; links never followed from or to them |
| S6 | What the owner sees | "A" | spec VD12 — chosen with reasons and skipped, in the "What this run read" panel |
| S7 | The proposal table, rows 6–15 | "A" | spec VD1, VD4, VD6–VD8, VD10, VD11, VD13–VD15 |

Read-back: ✓ 2026-10-11 — the owner confirmed the S1–S7 table in one reply: "A" (S8).
