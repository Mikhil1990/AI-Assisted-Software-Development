# The tiered harness — model tiers and token budget for our SDLC loop

Vision, 2026-09-23. **Not built. Not an ADR. Not Mode A.** Captures a session's conclusions on
running our six-agent loop on our own harness with tiered models. Becomes an ADR + specs when
scheduled.

**The one rule everything below follows:** *cheap where errors are loud, expensive where errors
are silent.* "Loud" = a test, checker, or script fails when the model is wrong. "Silent" = a wrong
output looks plausible and propagates.

---

## Why not copy Uber/Spotify's "cheap for discovery, big for code"

Their cheap discovery work is extraction/classification — verifiable, so cheap is safe. Our Mode A
is **closing decisions with a human** — a cheap model there writes plausible-but-wrong closed
decisions that get encoded into specs and poison every Mode B session after. Same stage, different
error economics. Copy the principle, not the stage split.

## The pipeline — four tiers

| Tier | Model | Work | Why safe/unsafe |
|---|---|---|---|
| 1. Gather & compress | cheap (flash) | Retrieval, section pointers, digests, ledger summaries, decision triage | Wrong output is loud (pointer doesn't resolve, count mismatches) |
| 2. Decide | big, human in loop | Close decisions, challenge contradictions, write the **decision contract** | Wrong output is silent and multiplies — never economize here |
| 3. Expand & write | cheap | Full ADR prose, `tasks/` files, ledger entries from the contract; Mode B code from task files | Fixed structure, no open questions, external verification (pytest, exit codes) |
| 4. Critic pass | cheap, *different* model | Check the expansion against a checklist before code is written | Nearly free; catches most drift before it becomes rework |

**The decision contract (tier 2's only output).** The big model never writes full specs or task
files. It writes a dense ~1–2 page brief: each closed decision + why + the **rejected alternative**;
a per-task **acceptance criteria sketch** (what must be true, which command proves it); all
judgment-shaped wording (e.g. never phrase a settled decision as a fork).

**The handoff rule.** The brief must be a **closed contract** — every decision struck, no
either/or left. A thin brief makes the cheap tier fill gaps with guesses; a guess is cheap to
generate, expensive to debug.

**Why the criteria sketch stays with the big model.** The task file's Evaluation Criteria are the
guardrail that makes flash execution safe. Vague criteria written cheap = the whole cheap-execution
tier loses its net.

## Token optimizations on the harness

1. **Measure first.** Log tokens per agent per phase for a week before optimizing anything.
   Optimizing guesses is the waste we're avoiding.
2. **Lane-scoped context loading.** `CLAUDE.md` is ~47 KB (~12k tokens) loaded every session,
   every agent, only for routing. A tailored harness serves each agent only its lane's slice.
   Biggest fixed-overhead win: ~60–80% before any cleverness.
3. **Graph pointers over raw grep.** `codebase-memory-mcp` already proves the pattern (Section
   nodes = heading + line number, not body). Extend it: serve ranked pointers tuned to what our
   agents actually search (specs, status ledgers, `map/` rows), not raw matching lines.
4. **Compress tier 2's input.** The big model reads the cheap tier's 2-page distillation (open
   rows, contradictions, candidate answers + evidence), never raw documents. Its bill stays small
   because the cheap tier did the reading.
5. **Triage before deciding.** A decision carried by an ADR is closed — never re-asked (existing
   rule). A cheap pre-pass resolves everything re-derivable from repo evidence; only genuinely-open
   rows escalate. Often that's zero or one per spec.
6. **Don't over-fit retrieval** to today's doc structure — it will drift.

## Cost reasoning, in one paragraph

Tier 2 is expensive per token but tiny in volume: Mode A runs once per spec; Mode B runs every
session, agent, and retry, forever. If decisions are ~5% of token spend, a 20x multiplier there is
~1x on the whole — noise. A wrong closed decision costs more Mode B rework than the entire decision
session spent. **Signal of a bug, not a pricing problem:** if Mode A tokens rival Mode B tokens,
triage is broken (closed decisions re-opened, or raw docs reaching the big model). Fix the funnel,
keep the big model.

## What this is not

- Not a fork of the harness for its own sake — a self-hosted tailored harness means owning upstream
  tracking forever. Justified only because the loop runs constantly.
- Not a downgrade of Mode A. The big model shrinks to judgment; it does not disappear.
- Not built anywhere. Tier boundaries, the checklist critic, and lane-scoped loading all need Mode A
  (ADRs) before any Mode B work.
