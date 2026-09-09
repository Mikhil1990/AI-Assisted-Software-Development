# 0051. Derived doc views are generated from one source; append-only ledgers are indexed, never trimmed

**Status:** Accepted
**Date:** 2026-08-30
**Builds on:** [0004](0004-docs-layered-by-volatility-and-audience.md) (docs layered by volatility
and audience — this ADR adds *derivability* as a second axis inside the `status/` and
`constitution/specs/` layers), [0041](0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md)
(the unit catalog, one of the views that was drifting).
**Constrained by:** guardrail **N12** — *never rewrite or re-order history in `docs/status/*`*.

## Context

The build status of a single spec was asserted by hand in nine authoritative-sounding places:
`constitution/specs/README.md`, `roadmap/unit-catalog.md`, `status/not-built.md`,
`status/current-implementation.md`, `status/backend-ui.md`, the per-phase roadmaps, each
spec-plan's own `Status:` line, the phase implementation logs, and `CLAUDE.md` §8 and §2.4.

They drifted, and the drift was not cosmetic:

- 26 occurrences of "reconciled" / "stale-listed" / "row corrected" in
  [phase-d-implementation-log.md](../status/phase-d-implementation-log.md) alone, and 9 more in
  `CLAUDE.md` — each one a session that spent its time reconciling documents instead of building.
- On 2026-08-29 units P3, P4 and P5 were listed as unbuilt or Mode A in several ledgers after they
  had shipped; an entire docs-lane session went to reconciling them.
- On 2026-08-30, `CLAUDE.md` §2.4 and §8 — the first thing every session reads — still said
  `phase-d/10 tasks/02` was the next thing to build and the baseline was `144 passed`, while the
  implementation log recorded that task built and verified at `145 passed`. A session starting from
  `CLAUDE.md` would have rebuilt finished work.

The common cause is not verbosity. The docs are ~40k lines against ~32k lines of code, and most of
that bulk — 51 ADRs, 54 spec plans, the vision slabs — is irreducible and carries its content
exactly once. The cause is that **state which is derivable was being restated by hand**, in more
places than any session could keep in step.

A second, separate cost: the append-only ledgers only grow. `phase-d-implementation-log.md` is 2,827
lines across 30 entries, and `direction-wedge.md` 1,586 across 57. A session looking for where to
start had no cheap way in.

## Decision

**1. Build status has exactly one source: the spec-plan's `**Status:**` line.**

It is machine-readable, and a Mode B session already updates it as its closing step because it sits
beside the work:

```
**Status:** `built` · 2026-08-29 · unit D1 · tests 145 — <prose>
```

`state` is required and is one of `built｜partial｜decisions-closed｜on-hold｜not-built`; `date`,
`unit` and `tests` are optional. Relative links in the prose are normalised to repo-root-relative
and re-relativised per target, because the prose is rendered into files at four different depths.

**2. Every other view of build status is generated from it,** by
`scripts/spec_status_rollup.py`, between `<!-- BEGIN/END GENERATED: spec-status -->` markers:
`specs/README.md`'s status columns, `status/not-built.md`, `roadmap/unit-catalog.md`'s unit table,
and `CLAUDE.md` §8. The Stop hook runs `--write`, so a derived view cannot stay stale for longer
than one session; `--check` exits non-zero on drift.

**Hand-editing a generated block is now a defect, not an update.** Edit the spec-plan Status line.

**3. Append-only ledgers are indexed, not trimmed.** N12 stands: no entry is deleted, moved, or
re-ordered. Instead each dated ledger carries a generated, newest-first **entry index** between
`<!-- BEGIN/END GENERATED: log-index -->` markers, giving the date, the entry title, and its
**line range**, so a session reads a ~35-line table and then `sed -n '<start>,<end>p'` for the one
entry it needs. Line numbers are stable under appending, and regenerated on Stop regardless.

**4. `direction-wedge.md` narrows going forward.** It has been carrying two jobs — direction
changes *and* per-session build narration, the latter duplicating the implementation logs. From now
on it records **only changes of direction**: what we decided to pursue or stop pursuing, and why.
Per-session build narration goes to `docs/status/<phase>-implementation-log.md` and the stream
ledgers. **Its 57 existing entries are untouched.**

## Consequences

- The nine-place assertion collapses to one authored place plus generated views. The class of
  session that existed only to reconcile ledgers should stop occurring.
- `CLAUDE.md` loses its two hand-written status caches (§2.4 and §8's build table), 540 → 470 lines.
  What is *not* derivable from spec status — the settled product decisions, the seams — stays in §8
  as prose, because generating it would be inventing a source it does not have.
- A spec-plan Status line is now load-bearing in a way it was not: a wrong one propagates to four
  documents on the next Stop. This is the intended trade — one wrong place beats nine, and
  `--check` names the disagreement.
- The generator is deliberately not wired into `pytest`. It is a docs tool; a failing docs
  generation must not read as a failing build.
- **Not addressed here:** `status/current-implementation.md` and `status/backend-ui.md` still carry
  hand-written build claims that are now redundant with the generated views. They are dated
  ledgers, so N12 governs them; narrowing them is a separate decision.

## Correction, 2026-08-30 (same day, appended — the decision above is unchanged)

The last Consequences bullet was wrong, and is corrected here rather than edited (N13).

It said `status/current-implementation.md` and `status/backend-ui.md` "still carry hand-written build
claims that are now redundant with the generated views." On being asked to remove them, both were
read properly, and neither claim holds:

- **`current-implementation.md`** was already reduced to a pointer index on 2026-08-22. It restates
  almost nothing; its headings are deliberately preserved so existing deep links resolve.
- **`backend-ui.md`** is not a stale narrative but a **working append-only ledger of 11 dated
  entries**, each explicitly superseding the ones above it ("the *binds `127.0.0.1` only, no auth*
  line above is now stale"). That is N12 functioning exactly as intended. Deleting the early entries
  would destroy history, not redundancy.

The real defect was narrower: **a reader going top-down hits ~40 lines of statements that were true
on 2026-08-10 and false since 2026-08-23** — no auth, no migration framework, 50 tests — before the
corrections arrive. Fixed additively, with no entry deleted or moved:

1. The `log-index` block now covers **every** dated ledger in `docs/status/` with four or more
   entries, not only `*-implementation-log.md` — adding `backend-ui.md`, `agent-context.md`,
   `stakeholder-sync.md` and `deployment.md`. Entry detection also handles the bold-led
   `**YYYY-MM-DD — …**` shape those files use, not only headings.
2. `backend-ui.md` opens with a standing note: read newest-first from the index, the early entries
   are preserved though false, and **for what is true today read the generated views and `map/`
   instead** — a pointer, not a restatement, so it cannot itself go stale.
3. The index block now **keeps its existing position** instead of being re-anchored under the H1 on
   every run, which had been pushing hand-written intros below it.

**The general lesson, which is the part worth keeping:** "redundant" and "superseded in place" look
alike from outside a file. An append-only ledger that corrects itself is doing its job, and the fix
for it is navigational, not editorial. Read the file before proposing to cut it.

## Amendment (2026-09-08) — §4's narration routing narrowed by ADR 0066

[ADR 0066](0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md) narrowed this ADR's
"ledgers are indexed, not trimmed" with the one-diary rule: a session's build narration goes to **one**
ledger (the implementation log in the spec lane, else the stream ledger) — never both — and
`direction-wedge.md` records direction changes only.
