---
name: architecture-review
description: Review the architecture of what changed — the shape of the logic and flow in code, and the shape of how the work was split into units, specs and sessions — against this repo's seams, ADRs and guardrails plus a general catalog of architecture mistakes. Periodic: reviews the latest changes and also walks upstream/downstream from them to re-review neighbouring architecture that has gone longest without a look. Analysis only — writes a report and a one-line-per-area ledger to .audit-reports/, never edits code or docs. Use for "architecture review", "is this the right shape", "review the design", "did we split this work wrong", "LLM call in a loop", "review the flow", or as step 0 of the maintenance loop.
---

# Architecture review — is this the right shape, and was it cut in the right place

**First:** read the *Ground rules* and *Scope argument* in [../README.md](../README.md) — rule 2
(analysis only), rule 11 (CONFIRMED / PLAUSIBLE) and rule 12 (**cap: 8 areas per run**, §2) bind
this run. Output is one report at `.audit-reports/architecture-review/<date>-<scope>.md` plus one
appended line per reviewed area to `.audit-reports/architecture-review/ledger.md`. Applying a
finding is a later `/tech-change` or `/product-change` session.

It is not `/code-review` and not `code-simplify`. Those ask *is this code correct* and *is this code
smaller than it needs to be*. This one asks **is this the right shape** — would a competent engineer,
knowing the whole flow, have built it this way, and would they have cut the work here.

## 0. Scope

Default scope is **`since-last-review`** *for a standalone run*: `BASE` = the commit recorded on the
newest line of `.audit-reports/architecture-review/ledger.md`; if the ledger is absent or empty,
fall back to the README's `today`. **In a chained run this step resolves `BASE` once for the whole
loop** and passes it down in the hand-off (README *Loop order*); no later step re-resolves its own.
The README's other scopes (`since:<ref-or-date>`, `path:<dir>`, `full`) all work here unchanged.

```bash
tail -5 .audit-reports/architecture-review/ledger.md 2>/dev/null
BASE=<commit from the newest ledger line, else $(git rev-list -1 --before=midnight HEAD)>
git diff --name-only $BASE; git ls-files --others --exclude-standard
```

## 1. The two halves of a run

**Forward half — what changed.** Every file in scope. For each, establish what flow it sits in
before judging it: `map/01-feature-map.md` for feature→file, then `map/03-runtime-flows.md` for the
numbered chain it belongs to, then `trace_path` / `search_graph` for callers and callees. A file read
without its flow produces style opinions, not architecture findings.

**Backward half — what the change reaches.** Walk **upstream** (who calls into this flow, which route
or CLI command or job enters it, which SPA screen triggers it) and **downstream** (what it calls,
what store functions it writes, what it enqueues, what reads its output afterwards). That walk names
neighbouring **areas**. Pick from them using §2 and review those too.

The point of the backward half: an architecture mistake is usually invisible in the file that
changed and obvious one hop away — the loop is fine, the thing wrong with it is what the loop talks
to.

## 2. Areas and the ledger — how "go backwards" stays bounded

An **area** is a reviewable unit of architecture with a stable name, never a file:

| Area kind | Key | Example |
|---|---|---|
| Runtime flow | its `map/03` label | `R1`, `R8b` |
| Module or package | its path | `agent_core/agents/`, `agent_monitoring/api/_packets.py` |
| Surface | route or CLI command | `POST /api/jobs`, `agent-cli onboard-repo` |
| Work split | unit or spec id | `U3+U4`, `phase-b/41` |

The ledger at `.audit-reports/architecture-review/ledger.md` — its seven columns, its append-only
rule, and the `ok` / `watch` / `act` verdicts — is specified once in
[../README.md](../README.md) *The ledger*. Read that, and `tail -20` the file, before picking scope.
Here `act` means "this shape should change"; `watch` means a smell with no failure scenario yet.

**Selecting the backward set — at most 8 areas per run (rule 12), and stop early if context is
tight.** Rank the neighbours the walk named by, in order:

1. Never appears in the ledger, and sits on a flow that changed.
2. Last reviewed longest ago.
3. Last verdict was `watch` — a smell that nobody has since resolved.
4. High fan-in — many callers, so a bad shape here is expensive (`map/02-module-graph.md`).

Skip anything whose newest ledger line is from this same `BASE` commit. Say in the report which
neighbours you ranked but did **not** review, so the next run picks them up.

## 3. Check A — this repo's own rules

The binding ones, in load order: [guardrails.md](../../../docs/constitution/product/guardrails.md)
*Never Do* / *Ask First* · [product-rules.md](../../../docs/constitution/product/product-rules.md)
§7 seams · the ADRs the area's docs link (`manage_adr(mode="sections")`, or
`grep -rl <topic> docs/decisions/`) · `map/04-data-contracts.md` if a contract is touched.

A violation here is a finding with the rule ID in it (`N5`, `K1`, `ADR 0068`). **Never report the
rule as the thing to change** — if the code disagrees with a closed decision, the code is the
finding.

The seams this repo actually has, and what crossing them looks like:

| Seam | Crossed when |
|---|---|
| `LLMClient` protocol (`agent_core/models/client.py`) | an agent constructs or names a concrete provider client |
| the `agent_monitoring.db` router | a caller imports `db_sqlite` / `db_postgres` directly (N5) |
| `agent_core` ⇸ `agent_monitoring` | agent code imports the monitoring package |
| `cloud_credentials` (ADR 0079) | cloud creds resolved through `SecretResolver` instead |
| hosted app never executes (ADR 0015) | a route runs the work instead of enqueuing it |
| `org_id ≡ tenant_id`, flat (ADR 0067) | a query or route with no org scoping, or anything assuming hierarchy |
| no pollers (ADR 0068) | a periodic loop that fetches |

## 4. Check B — the general catalog

These are mistakes no ADR names yet. Each one is only a finding when you can write the failure
scenario — inputs or state → the bad outcome. A shape you merely dislike is `watch`, not `reshape`.

**Flow shape**

- `loop-call` — a per-item LLM, network or store call inside a loop where one call could cover the
  batch. Legitimate only when each item's answer feeds the next prompt; say which it is. Related:
  a loop that re-enters the same state to ask again, instead of advancing to the next state — the
  loop is not the mistake, staying in it is.
- `n+1` — a query per row where one query with a join or an `IN` exists.
- `blocking` — network, LLM, clone or subprocess work inside a request handler, webhook path or UI
  render that should enqueue and return (ADR 0059 is the settled shape).
- `unbounded` — a walk, fan-out, retry or result set with no depth, count or time cap.
- `round-trips` — a screen or command that makes N calls where the server could answer in one.

**State and truth**

- `two-homes` — the same fact written to two places with no single derivation: two tables, a table
  and a file, a constant in code and a value in a doc.
- `stored-derived` — something derived stored without an invalidation or version key, so it can be
  silently stale (contrast: ADR 0047's content-hash versioning, which is the right shape).
- `two-writers` — two code paths writing something that tolerates one writer.
- `absent-vs-empty` — a failure, a missing dependency or a not-yet-run state collapsed into a value
  that reads as real data (`[]`, `0`, `""`). The reader cannot tell "nothing" from "broken".
  `?? []` on a fetch result is the signature.

**Boundaries and lifecycle**

- `layer-leak` — an adapter holding business logic, a route holding agent logic, an SPA reaching a
  surface absent from `map/05-surface-map.md`.
- `fail-direction` — fails open where the decision said closed, or closed where the system must
  degrade. Name the decision.
- `no-resume` — a long operation that can half-apply with no checkpoint and no way to continue, so
  a failure means redoing it all.
- `hidden-coupling` — two modules that must change together with nothing in the code or `map/`
  saying so.

## 5. Check C — how the work was split

The same review, applied to units, specs and task files rather than code. Source: the spec plans in
`docs/constitution/specs/`, [unit-catalog.md](../../../docs/roadmap/unit-catalog.md), and the
implementation-log entries for the areas in scope (read those **through the entry index**, then `sed`
the two or three you need).

- `split-too-late` — two units or specs that cannot be understood or verified apart: they share a
  decision, or the second one's first act is to re-derive the first one's context. The cost shows up
  as the same reading list appearing in both units' session prompts. Report the seam where they
  *should* have been cut, or that they should have been one unit.
- `reopened` — a task file or spec that offers a fork on a decision an ADR already closed, or phrases
  a settled choice as an either/or.
- `decision-in-prose` — a decision recorded only in a log entry or a ledger, not in an ADR or a
  spec's *Verified Decisions* (CLAUDE.md §9.4).
- `unverifiable` — an Evaluation Criterion that no command or observation can settle, or a unit whose
  done-condition depends on another unit.
- `session-too-big` — a task file whose steps plainly cannot be implemented *and verified* in one
  sitting, or a grouped session carrying more than one migration (CLAUDE.md §2).

A Check C finding is a `/product-change` finding. Never propose code for it.

## 6. Reporting rules

- **One finding, one shape.** Tag it from §3/§4/§5. If two tags fit, pick the one that explains the
  failure scenario and mention the other in the finding text.
- **Every finding carries evidence and a failure scenario.** `file:line` or `spec § heading`, what is
  there now, what goes wrong, what shape it should be instead. No failure scenario → it is `watch`,
  and `watch` items go in their own short list, not the findings table.
- **Propose the shape, not the diff.** This skill says "these three calls should be one call the
  worker makes after enqueue"; the `/tech-change` session writes it. Do not paste replacement code
  longer than a few lines.
- **Say when the shape is right.** An area reviewed and found sound is a `ok` ledger line and a
  sentence in the report. A run with no findings is a good run, not a failed one.
- **Never propose** editing an ADR's decision, a guardrail, the core constitution (N14), a ledger
  entry, or a spec's *Verified Decisions*. A wrong decision is superseded by a new ADR in a
  `/product-change` session — report it that way.
- **Do not re-report** a finding whose ledger line is still open unless the area changed since; list
  it under *Still open from earlier runs* by its id. An area whose ledger line has come back `act`
  three runs running is itself a finding — the fix is not being made, and the report should say so.

**Severity:**

- **critical** — the shape can lose data, cross a tenant, bypass auth, or breaks a *Never Do*.
- **high** — the shape produces wrong results or unbounded cost on a real path (a `loop-call` that
  spends a whole token budget, an `absent-vs-empty` a user acts on).
- **medium** — a seam crossed, a layer leak, `two-homes`, or a Check C split that will cost the next
  session context it should not need.
- **low** — a shape worth changing next time it is touched.

## 7. Signals

Read-only, `--check` mode only (ground rule 7):

```bash
python3 .claude/skills/_shared/repo_audit.py surface mirror dupes
python3 scripts/spec_status_rollup.py --check
```

`surface` and `mirror` findings are architecture evidence, not just doc drift: an unmapped surface is
usually a layer leak, an unmirrored store function is usually a crossed storage seam. Report the exit
codes; a nonzero exit is a finding, never something to fix in this run.

## 8. Report

Write to `.audit-reports/architecture-review/<YYYY-MM-DD>-<scope-slug>.md` (create the folder if
needed; never overwrite a prior report — suffix `-2`, `-3`) and print it to chat:

```
## architecture-review — YYYY-MM-DD — scope: <scope> — <BASE short>..working tree
Signals: surface <n> · mirror <n> · dupes <n> · rollup --check <exit>
Areas reviewed: <n changed> + <n backward> — <list, each with its reason>

| # | Sev | Tag | Area | Evidence (file:line / spec §) | Shape now | Failure scenario | Shape it should be | Lane | CONFIRMED/PLAUSIBLE |
Watch (no failure scenario yet): <tag — area — one line each>
Still open from earlier runs: <ids>
Left unexamined — ranked but not reviewed this run: <areas — why they are next> (rule 12)
Unverified: <what — why>
Verdict: SOUND | RESHAPE (#…)

### Ledger lines appended
<the exact lines written to .audit-reports/architecture-review/ledger.md>

### Hand-off
would change: <files/docs a later /tech-change or /product-change session touches> · open: <# by sev>
```

Then append those ledger lines to `.audit-reports/architecture-review/ledger.md`, in the shared
format ([../README.md](../README.md) *The ledger*).
