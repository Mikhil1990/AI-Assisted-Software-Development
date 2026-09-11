---
name: docs-simplify
description: Cut the token cost of live docs without losing information — replace restated facts with links, delete superseded tables and history narration from current-truth pages, drop stale ungenerated numbers, tighten verbose prose; files loaded every session first. Never trims ledger entries, ADRs, the core constitution, generated blocks or parsed formats. Use for "simplify docs", "docs too verbose", "reduce token usage", "trim CLAUDE.md", or as step 4 of the maintenance loop.
---

# Docs simplify — same information, fewer tokens

**First:** read the *Ground rules* in [../README.md](../README.md).

Done means three things. Every fact is still reachable in one hop. The byte count went down. The
checks are no worse than before.

## 1. Pick targets by cost

Cost ≈ size × how often a session loads the file.

| Tier | Files | Why |
|---|---|---|
| 1 — loaded every session or every run | `CLAUDE.md` (~46 KB ≈ 11k tokens, every session), `.claude/skills/*/SKILL.md` (body per invocation; `description` every session), `guardrails.md`, `product-rules.md` | paid on every run |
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

**One run is at most three files, or one tier-1 file.** Large model rewrites are how information
silently disappears.

## 2. The ladder — safest technique first

1. **Delete the duplicate.** A paragraph that restates another doc becomes a one-line link
   (`repo_audit.py dupes` finds the verbatim ones).
2. **Delete superseded material from a live page.** This means "superseded", "retired", "used to" and
   "moved" tables or paragraphs (ADR 0066 §2; git keeps them). Leave `Moved → [x](…)` only if old
   links still land there.
3. **Delete history narration from current-truth pages.** For example: "On 2026-08-29 this said X and
   drifted, so…". Keep the rule plus a link to its ADR; the story belongs in the ADR.
4. **Delete numbers nobody generates and nobody needs.** Counts, sizes, "as of" snapshots.
5. **Reshape.** Three or more parallel items become a table. Two become one sentence.
6. **Tighten sentences.** Cut hedges, intensifiers, "Note that", "It is important to", restated
   headings and second examples.
7. **Last resort: merge two small pages that cover one topic.** First run
   `grep -rn '<old-file>' docs CLAUDE.md .claude` and repoint every hit.

## 3. Invariants

- **Nothing true is lost.** Every rule, decision, ID (A1, K7, N12, ADR numbers), command, path and
  still-true number survives in place, moved, or behind a link. Before you delete a sentence, write
  down where its information lives; that goes in the report.
- **Anchors stay stable.** Files link to `file.md#anchor` and to `CLAUDE.md §N`, and the graph routes
  by heading text.
  - Never renumber CLAUDE.md sections.
  - Before you rename a heading, run `grep -rn '<file>#<anchor>' docs CLAUDE.md .claude` and fix
    every hit.
- **Parsed formats stay byte-identical:**
  - `product-rules.md` is parsed by `agent_core/context/codebase_map.py::ProductRules`. After
    touching it, run the full `uv run pytest -q`.
  - spec-plan `**Status:**` lines are parsed by the rollup.
  - `SKILL.md` frontmatter `description` is the skill's trigger contract (K5). Leave it alone.
- **Keep the voice.** English, the repo's terms, and no new words for existing concepts.

## 4. Measure and verify

```bash
wc -c <files>                                            # before and after
python3 .claude/skills/_shared/repo_audit.py links       # no new broken links vs. before
python3 scripts/spec_status_rollup.py --check && python3 scripts/render_agent_rules.py --check
git diff --stat                                          # .md only
```

Then re-read your diff as a critic. For every deleted line, confirm the "lives at" pointer you gave
resolves. Restore anything whose information has no other home.

## 5. Report

```
## docs-simplify — YYYY-MM-DD
| File | Bytes before → after | ≈tokens saved | Techniques (ladder #) | Information moved to |
Total: -<bytes> (≈ -<bytes/4> tokens per load)
Left for later (out of this run's cap): <file — biggest win>
### Hand-off
changed: <files>
```
