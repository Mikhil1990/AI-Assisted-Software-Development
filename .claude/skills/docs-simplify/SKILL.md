---
name: docs-simplify
description: Propose cuts to the token cost of live docs without losing information — replace restated facts with links, delete superseded tables and history narration from current-truth pages, drop stale ungenerated numbers, tighten verbose prose; files loaded every session first. Analysis only — writes a report and a ledger line per area to .audit-reports/, never edits a doc. Never proposes trimming ledger entries, ADRs, the core constitution, generated blocks or parsed formats. Use for "simplify docs", "docs too verbose", "reduce token usage", "trim CLAUDE.md", or as step 6 of the maintenance loop.
---

# Docs simplify — same information, fewer tokens

**First:** read the *Ground rules* in [../README.md](../README.md) — rule 2 (analysis only), rule 11
(CONFIRMED / PLAUSIBLE) and rule 12 (**cap: three files, or one tier-1 file**, §1) bind this run.
Proposals go to `.audit-reports/docs-simplify/<date>-<scope>.md`; a later `/product-change` or
`/tech-change` session, or a human, applies whichever it agrees with.

Done means three things, checked against the *proposal*, not against an edited file: every fact
would still be reachable in one hop, the byte count would go down, and the checks would be no worse
than before.

## 1. Pick targets by cost

Cost ≈ size × how often a session loads the file.

| Tier | Files | Why |
|---|---|---|
| 1 — loaded every session or every run | `CLAUDE.md` (size: `wc -c CLAUDE.md`, ≈ bytes/4 tokens, paid every session), `.claude/skills/*/SKILL.md` (body per invocation; `description` every session), `guardrails.md`, `product-rules.md` | paid on every run |
| 2 — routing pages | `docs/README.md`, `docs/constitution/product/*.md`, `map/README.md`, `architecture/blocks/README.md`, `roadmap/unit-catalog.md` | read to find other docs |
| 3 — big live pages | `python3 .claude/skills/_shared/repo_audit.py size` | read in slabs |

**Never trim these:**
- ledger entries in `docs/status/`. They are indexed, not trimmed (N12, ADR 0051).
- ADR bodies (N13).
- the core constitution: `00`–`99` and `coding-tool-prompt.md` (N14).
- `docs/archive/`.
- anything between `<!-- BEGIN/END GENERATED -->` markers. Shorten the generator's source through
  `/tech-change` instead.
- phase 0/1/B/C spec-plans. They are review baselines, which means history.
- any spec's *Verified Decisions*.

**One run proposes cuts to at most three files, or one tier-1 file.** Large rewrites are how
information silently disappears — keeping the proposal small keeps it reviewable.

## 2. The ladder — safest technique first, propose each as a diff (before → after) in the report

1. **Delete the duplicate.** A paragraph that restates another doc becomes a one-line link
   (`repo_audit.py dupes` finds the verbatim ones).
2. **Delete superseded material from a live page.** This means "superseded", "retired", "used to" and
   "moved" tables or paragraphs (ADR 0066 §2; git keeps them). Propose `Moved → [x](…)` only if old
   links still land there.
3. **Delete history narration from current-truth pages.** For example: "On 2026-08-29 this said X and
   drifted, so…". Keep the rule plus a link to its ADR; the story belongs in the ADR.
4. **Delete numbers nobody generates and nobody needs.** Counts, sizes, "as of" snapshots.
5. **Reshape.** Three or more parallel items become a table. Two become one sentence.
6. **Tighten sentences.** Cut hedges, intensifiers, "Note that", "It is important to", restated
   headings and second examples.
7. **Last resort: propose merging two small pages that cover one topic.** Run
   `grep -rn '<old-file>' docs CLAUDE.md .claude` first and list every hit that would need
   repointing, so the follow-up session knows the full blast radius before it acts.

## 3. Invariants for each proposal

- **Nothing true is lost.** Every rule, decision, ID (A1, K7, N12, ADR numbers), command, path and
  still-true number must survive in place, moved, or behind a link in the *proposed* text. Before
  proposing a cut, write down where its information would live; that goes in the report.
- **Never propose cutting anything never trimmed** (§1 list) — ledger entries, ADRs, the core
  constitution, generated blocks, or a spec's *Verified Decisions*.
- **Anchors must stay stable in the proposal.** Files link to `file.md#anchor` and to
  `CLAUDE.md §N`, and the graph routes by heading text.
  - Never propose renumbering CLAUDE.md sections.
  - Before proposing a heading rename, run `grep -rn '<file>#<anchor>' docs CLAUDE.md .claude` and
    list every hit that would need repointing.
- **Parsed formats must stay byte-identical in the proposal:**
  - `product-rules.md` is parsed by `agent_core/context/codebase_map.py::ProductRules` — flag any
    proposed change to it as needing a full `uv run pytest -q` after it's applied.
  - spec-plan `**Status:**` lines are parsed by the rollup — never propose reshaping one.
  - `SKILL.md` frontmatter `description` is the skill's trigger contract (K5). Never propose
    touching it.
- **Keep the voice.** English, the repo's terms, and no new words for existing concepts.

## 4. Signals to include in the report

```bash
wc -c <files>                                            # current size, to estimate the saving
python3 .claude/skills/_shared/repo_audit.py links       # baseline broken-link count
python3 scripts/spec_status_rollup.py --check && python3 scripts/render_agent_rules.py --check
```

These are read-only. Then re-read each proposal as a critic: for every line you propose cutting,
confirm the "lives at" pointer you gave actually resolves today. Drop any proposal whose
information would have no other home.

## Ledger

Before picking scope, `tail -20 .audit-reports/docs-simplify/ledger.md`. After writing the report, append
one line per area reviewed. The seven columns, the append-only rule and the `ok` / `watch` / `act`
verdicts are specified once in [../README.md](../README.md) *The ledger* — here an **area** is
**a doc file path**, and `act` means a cut is proposed for it.

The ledger is history, not a to-do list: a page already trimmed in an earlier run and unchanged since will not have grown — skip it and
spend the run's cap on pages the ledger has never seen. That is what keeps repeat runs from
re-proposing the same cuts.

## 5. Report

Write this to `.audit-reports/docs-simplify/<YYYY-MM-DD>-<scope-slug>.md` (create the folder if needed) and
print it to chat:

```
## docs-simplify — YYYY-MM-DD
| File | Bytes now → proposed | ≈tokens saved | Techniques (ladder #) | Information moves to | CONFIRMED/PLAUSIBLE |
Total if applied: -<bytes> (≈ -<bytes/4> tokens per load)
Left unexamined (out of this run's cap, rule 12): <file — biggest win — why it was left>
### Ledger lines appended
<the exact lines written to .audit-reports/docs-simplify/ledger.md>
### Hand-off
would change: <files, once a follow-up session applies this report>
```
