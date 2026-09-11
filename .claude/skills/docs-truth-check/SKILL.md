---
name: docs-truth-check
description: Check that the docs state what is true today and that every fact has exactly one authored home — stale build/status claims, copies that drifted from their source, hand-edited generated blocks, vision written as built, broken links, relative dates, superseded tables left live. Fixes pointer-level drift, reports the rest. Use for "docs update check", "are the docs current", "single source of truth", "check the status docs", or as step 3 of the maintenance loop.
---

# Docs truth check — is it true, and is it said once?

**First:** read the *Ground rules* and *Scope argument* in [../README.md](../README.md). Default scope
`today`: the docs changed today, plus the docs that describe code changed today.

## 1. Mechanical signals (before any judgment)

```bash
python3 scripts/spec_status_rollup.py --check          # generated build-status + ADR-index blocks vs their sources
python3 scripts/render_agent_rules.py --check          # generated SKILL.md rule blocks vs SHARED_RULES
python3 .claude/skills/_shared/repo_audit.py links dupes
```

If the rollup check fails, run it with `--write` and check again. Never fix a generated block by hand.

## 2. One fact, one home

A fact written in two places drifts, and then both copies are suspect. This table is the truth map:

| Fact | Its one authored home | Everywhere else |
|---|---|---|
| A spec's build status | the spec-plan `**Status:**` line | generated: `specs/README.md`, `status/not-built.md`, `roadmap/unit-catalog.md`, CLAUDE.md §8 |
| ADR index | each ADR's heading + `**Status:**` | generated: `architecture/09` |
| Why a design is the way it is | the ADR | link it, never re-argue it |
| What to pick up next | `docs/roadmap/unit-catalog.md` | link |
| Question → document routing | CLAUDE.md §6 | `docs/README.md` and `knowledge-architecture.md` §4 point at it |
| Guardrail rules | `guardrails.md`. Its summary in `product-rules.md` §6 is parsed by code and must agree with it. | cite by ID |
| Code wiring: files, edges, flows, contracts, surfaces | `docs/constitution/product/map/` | link |
| What one agent does | `docs/architecture/blocks/<agent>.md` | link |
| What is true today on a topic | the `docs/status/` sub-page that owns the topic | link |
| Progress on a spec | `docs/status/<phase>-implementation-log.md` | not repeated in the stream ledger |
| Test baseline | the highest `N passed` in the implementation logs | generated into CLAUDE.md §8 |
| Native-skill agent rules | `agent_core/agents/<agent>.py::SHARED_RULES` | generated into `claude_plugin/skills/*/SKILL.md` |

**Known multi-copy fact: the seam list.** It lives in `.claude/skills/tech-change/SKILL.md`,
`scripts/hooks/docs_sync_nudge.py` (`SEAMS`) and `product-rules.md` §7. Check that all three name
the same files. Report any mismatch; do not pick a winner.

For each doc in scope, ask: *does it restate a fact from this table instead of linking to it?* If
yes, replace the copy with a one-line link to the home. This is mandatory when the copy is already
stale.

## 3. Truth checks — each needs evidence

| # | Check | How |
|---|---|---|
| a | "Not built / planned / ⬜ / will" said about something that is built, or the reverse | `grep -n '^\*\*Status:' docs/constitution/specs/<phase>/<NN>-*/spec-plan.md`. The Status line wins. |
| b | Vision written as built (N15); arc42 inlining build status | `grep -rnE '✅\|is built\|shipped' docs/vision docs/architecture/0*.md`. Architecture links to `status/`, it does not state it. |
| c | Numbers in prose: counts, sizes, `N passed`, "~12k nodes", "90 of 93" | Re-run whatever produces the number. If nothing generates it and no reader needs it, replace it with a pointer. |
| d | Paths and symbols that no longer exist | `repo_audit.py refs` |
| e | Relative time: "currently", "recently", "new", "last week", "today" | Make it an absolute date, or drop it. An "as of <date>" older than ~30 days on a live page must be re-verified. |
| f | Superseded material left in a live page ("superseded", "used to", "retired", "moved") | Delete it (ADR 0066 §2; git keeps history). Leave a one-line `Moved → [x](…)` only if inbound links arrive there. Banners in review-baseline specs stay. |
| g | Status legend (✅ runnable · ⚠️ needs a live env · ⬜ not started) | ⚠️ is never promoted to ✅ without a live check on record. |
| h | Ledger discipline | `git diff $BASE -- docs/status/ \| grep '^-[^-]'` must show nothing outside GENERATED blocks (N12). `direction-wedge.md` gets only changes of direction. One session is never diarised in both an implementation log and a stream ledger. |

## 4. Principles you judge against

- **Single source of truth:** each fact is written once, and everything else links to it.
- **Layered by volatility** (ADR 0004): fast-changing facts don't sit in slow docs (architecture,
  CLAUDE.md prose). Those docs link to a ledger or to a generated block.
- **Present tense for current-truth pages.** History belongs in ledgers, ADRs or git, not in
  "this used to say" paragraphs.
- **Every claim is checkable:** it names the file, command or ADR that proves it.
- **Append-only history:** ledger entries and ADRs are never edited to become retroactively
  correct. A newer entry supersedes them.
- **Fail loud:** a doc you could not verify is reported as *unverified*, never assumed fine.

## 5. Fix, or report

**Fix directly.** These are pointer-level edits with no decision content:
- broken links
- a stale copy replaced with a link to its home
- generated drift fixed with `--write`
- relative dates made absolute
- a stale number corrected from its command's output, or removed
- a superseded table in a live page deleted

**Report only:**
- two authored sources disagree. Which one is right is a decision → `/product-change`.
- a doc claims behaviour the code lacks → `code-docs-align` or `/tech-change`.
- anything in ledger entries, ADRs, the core constitution, `docs/archive/`, or `product-rules.md` §6.

Afterwards, re-run §1. Every count must be ≤ its starting value, and `git diff --name-only` must list
docs only.

## 6. Report

```
## docs-truth-check — YYYY-MM-DD — scope: <scope>
Signals: rollup --check <exit> · render --check <exit> · links <before→after> · dupes <before→after>
| # | File:line | Problem | Truth source | Action (fixed / reported → lane) |
Unverified: <item — why>
### Hand-off
changed: <files> · open: <# reported items>
```
