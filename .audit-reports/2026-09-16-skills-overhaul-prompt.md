# Overhaul the maintenance skills under `.claude/skills/`

Refer to CLAUDE.md. This is a **docs/process lane** session, stream `agent-context`. It changes only
files under `.claude/skills/` and closes with one dated ledger entry.

Everything below comes from a completed review of the six maintenance skills as they stand on
2026-09-16. **The findings are already verified — do not re-derive them, and do not re-audit the
skills to confirm them.** Read the file, make the change, verify, move on.

---

## 0. Before anything

Read, in this order:

1. `CLAUDE.md` §1 (lane), §3 (guardrails, load order), §9 (session close).
2. `.claude/skills/README.md` **in full** — it is the shared contract every skill defers to.
3. The *Never Do* and *Ask First* tables in `docs/constitution/product/guardrails.md`.

**Boundaries that bind this session:**

- `.claude/skills/` holds **this repo's own development skills**. They are NOT the shipped plugin.
  K4 and K5 govern `claude_plugin/skills/*/SKILL.md` and `plugin.json` — **never touch those in this
  session.**
- Do not touch `agent_core/`, `agent_monitoring/`, `cloud_deployment/`, `vscode_extension/` or
  `scripts/`. If a change seems to need one, stop and say so.
- Never create a branch (N18). Never commit or push without being asked (K8).
- Do not add tests (K7).
- `.claude/skills/tech-change/SKILL.md` and `product-change/SKILL.md` are **work lanes, not
  maintenance skills**. They are out of scope except where a finding names them explicitly (none do).

**Session sizing.** There are three sessions below. Run them separately. Do not take more than one
in a sitting — session 1 touches seven files, and the two new skills in sessions 2 and 3 each need
real reading of the repo before they can be written honestly.

---

## 1. The findings this work is based on

Each is verified. `file:line` refs are as of 2026-09-16; re-locate by text if a line moved.

| # | Sev | Where | Finding |
|---|---|---|---|
| F1 | high | `code-simplify`, `code-docs-align`, `docs-truth-check`, `architecture-review` | No critic pass. `eod-review` §6 makes every finding CONFIRMED or PLAUSIBLE and drops the rest; `docs-simplify` §4 has a weak version. The other four have none. This is backwards: `code-simplify`'s `delete` tag is the most dangerous output any of these produce, its evidence bar is a grep (`code-simplify` §3), and these skills are run on cheap models that emit confident false positives on exactly that check. |
| F2 | high | `eod-review/SKILL.md:94` and `:99` | eod-review re-runs steps 1 and 2 of its own loop. §4 applies `code-simplify` to today's diff; §5 runs `code-docs-align` §1. On the daily cadence (`1 → 2 → 3 → 5`) both already ran minutes earlier against the same diff. It should read their reports from `.audit-reports/` — which it already does for the diary block — not re-derive them. Paying twice for one analysis. |
| F3 | medium | `eod-review/SKILL.md:94` | Cites `code-simplify` "in `review` mode". That mode does not exist; `code-simplify` has no modes at all ("It has no `apply` mode"). A weak model will invent the mode or stall. |
| F4 | medium | `code-simplify`, `code-docs-align`, `docs-truth-check` | No per-run work cap. `docs-simplify` caps at three files; `architecture-review` at eight areas. The other three on scope `full`, or a large `today`, have no stopping rule — a small-context model silently half-finishes and reports as if complete. |
| F5 | medium | `README.md` *Shared checker* + every skill | `repo_audit.py` has no baseline concept, and the repo carries 33 pre-existing `links` findings today. README says judge a run by "no new findings in scope", but nothing records the prior count, so every run re-reports the same 33 and the reader must remember which are old. The ledger's `findings` column is the natural home and no skill is told to use it that way. |
| F6 | low | `README.md` loop order + `architecture-review` §0 | Step 0 uses a different `BASE` than steps 1–5: `architecture-review` defaults `since-last-review`, everything else `today`. In a chained run the reports cover different file sets, so the step-0 → step-1 hand-off is mismatched. |
| F7 | low | `README.md:218-220` | Cadence table is internally inconsistent: the loop diagram puts `architecture-review` at step 0, but the **Daily** row still reads `1 → 2 → 3 → 5`. It is deliberate (daily does not need the backward walk) but reads as an oversight. |
| F8 | low | `docs-simplify/SKILL.md:23` | Hard-codes "CLAUDE.md (~46 KB ≈ 11k tokens)". Accurate today (46,302 bytes) but it is an ungenerated number in a tier-1 file — precisely what `docs-truth-check` §3 check (c) exists to flag. Self-inconsistent. |
| F9 | low | `docs-truth-check` §3h and `eod-review` §2 rule N12 | Both run the same "no deletions in `docs/status/`" grep. Same duplication the skills tell you not to leave in the docs. |

**Two capability gaps, evidenced:**

| # | Gap | Evidence |
|---|---|---|
| G1 | **Nothing reviews the test suite — in either direction.** `eod-review` checks pytest *passes* and flags tests nobody asked for (K7), but nothing asks what changed that now has no assertion behind it, and **nothing asks whether the tests that do exist are worth their weight**. Both halves are one skill's job: the suite is 77 files / 576 test functions / 14,363 lines against 53,868 lines of source, and the user's standing concern (2026-09-16) is that it is already too large and that some of it is there for name's sake — green, but asserting nothing that would ever fail. | Four recent units closed with "tests owed by the user": phase-b/40 tasks 01-03, phase-b/40 tasks 04-05, phase-b/41 tasks/01, and phase-b/42 (whole spec). Reporting a gap does not violate K7 — K7 bans *adding* tests unasked, and the report is the artifact that lets the user say yes. The same holds in reverse: the skill proposes removals, never makes them. |
| G2 | **Nothing reviews the LLM-call layer** — token budgets, truncation caps, exhaustion behaviour, prompt↔behaviour agreement. | ADR 0122: `change_impact` returned an **empty report on 3/3 runs** because a reasoning model consumed the whole 4000-token budget before emitting output. The fix raised the ceiling to 12000 and made the client raise instead of returning empty. No existing skill would have caught it: `code-simplify` is barred from `agent_core/prompts/` (K9), `code-docs-align` only checks the generated `SHARED_RULES` block renders, `architecture-review` catches `loop-call` but not a budget ceiling. |

**Explicitly rejected — do not build these:** a security skill (`eod-review` §1 secrets grep plus §3.2/§3.3 tenancy and auth cover it, and a built-in `/security-review` exists); a dependency skill (K2 bans new deps and `eod-review` N9/N10/K2 already greps `pyproject.toml` and `package.json`); a frontend skill (`architecture-review`'s `absent-vs-empty` and `layer-leak` tags plus `eod-review` §3.10 cover the real failure classes — the U4 bug was `absent-vs-empty`).

**Note:** `.audit-reports/` is currently empty. No ledger exists yet; the first run of each skill
bootstraps its own. Do not write example ledger files.

---

## SESSION 1 — standardize the shared contract, then fix the six

Touches `.claude/skills/README.md` and the six maintenance SKILL.md files. No new skills.

### 1A. README — add two ground rules

The numbered *Ground rules* list in `README.md` is the one copy every skill defers to. Add two rules
to it, in the existing voice, and make them apply to **all** maintenance skills:

**A new critic-pass rule (fixes F1).** Every finding, in every maintenance skill, is marked
`CONFIRMED` (traced end to end) or `PLAUSIBLE` (could not fully trace — say what is missing), and
anything that is neither is dropped. Lift the wording from `eod-review` §6, which is the existing
good version. State why it is a shared rule and not an eod-review one: a `delete` proposal from
`code-simplify` is the most destructive output these skills produce and currently has the weakest
verification. Once this rule exists in the README, **delete `eod-review` §6's own copy** and replace
it with a one-line pointer — one home, not two.

**A new per-run cap rule (fixes F4).** Every maintenance skill stops at a stated cap and says in its
report what it left unexamined and why. Put the default cap in the README and let a skill override
it in its own file. Suggested defaults, but use judgment: ~12 source files or one package for
`code-simplify` and `code-docs-align`, ~10 docs for `docs-truth-check`, the existing 3 files for
`docs-simplify`, the existing 8 areas for `architecture-review`, no cap for `eod-review` (its §0
already says to split a >3,000-line diff into passes). The rule that matters is not the number — it
is that a run **names what it skipped** rather than silently half-finishing.

### 1B. README — baseline counts in the ledger (fixes F5)

In the *The ledger* section, extend the `findings` column's definition: for skills that run
`repo_audit.py`, the column also carries the check counts that run saw (e.g. `links:33 dupes:4`), so
the next run can subtract the prior line's counts and report **new** findings rather than the
standing debt. Add a matching line to the *Shared checker* section saying the same thing from that
side: the repo carries debt against these checks, the ledger is where the prior count lives, and a
run reports the delta.

### 1C. README — pin one BASE for a chained loop (fixes F6, F7)

In *Loop order*, state that a chained run pins **one** `BASE` for every step, and that step 0's
`since-last-review` default applies to a standalone run of `architecture-review`, not to a chained
one. In the *Cadence* table, make the Daily row's omission of step 0 explicit rather than
apparently accidental — one clause saying the daily pass skips the architecture walk deliberately
because the backward half only pays off over a longer interval.

### 1D. README — register the new skills

Add rows for `test-review` and `prompt-budget-review` to: the skill table at the top, the per-skill
*What an area is* table in *The ledger*, the loop-order diagram, and the cadence table. Their
placement in the loop:

```
0 architecture-review → 1 code-simplify → 2 test-review → 3 code-docs-align → 4 docs-truth-check → 5 docs-simplify → 6 eod-review
```

with `prompt-budget-review` **outside the daily loop** — it is periodic (weekly or after any change
under `agent_core/agents/`, `agent_core/prompts/`, `agent_core/models/` or `config/`), not
diff-driven. Renumber the existing steps' references wherever the README or a SKILL.md description
names a step number ("step 1 of the maintenance loop" etc.) — `grep -rn "step [0-9] of the
maintenance loop" .claude/skills/` and fix every hit, including the frontmatter `description` lines.

Justify `test-review`'s position: after `code-simplify` (so a gap is not reported for code about to be
deleted) and before `code-docs-align`.

### 1E. Fix the six

| Skill | Change |
|---|---|
| `eod-review` §4 and §5 (`:94`, `:99`) | **F2 + F3.** Stop re-deriving. §4 reads `code-simplify`'s report from `.audit-reports/code-simplify/` for the same BASE and records its findings as low-severity lines; §5 reads `code-docs-align`'s. Say what to do when the report is absent (the loop was not run, or was run at a different BASE): fall back to running that skill's §1 mechanical signals only, never its full judgment pass, and mark the finding PLAUSIBLE. Delete the phrase "in `review` mode" — that mode does not exist. |
| `eod-review` §6 | Replace with a pointer to the new README critic rule (per 1A). |
| `docs-simplify` §1, tier-1 row (`:23`) | **F8.** Replace the literal `~46 KB ≈ 11k tokens` with the command that produces it (`wc -c CLAUDE.md`), so the skill stops carrying an ungenerated number its sibling skill is built to flag. |
| `docs-truth-check` §3h **or** `eod-review` §2 N12 row | **F9.** Pick one home for the "no deletions in `docs/status/`" grep and have the other cite it. Recommended: keep the check in `docs-truth-check` §3h (docs are its subject) and have `eod-review`'s N12 row point at it. State which you chose and why. |
| all six | Delete anything that now merely restates a README ground rule — especially the per-skill "this skill never edits a file" paragraphs, which can shrink to one sentence plus a pointer now that the ground rules carry the critic and cap rules too. Do **not** delete a skill's own domain content to save space. |

### 1F. Verify session 1

```bash
python3 .claude/skills/_shared/repo_audit.py links     # expect 33; a different number means you changed a doc link
grep -rn "review\` mode" .claude/skills/                # expect no hits
grep -rn "step [0-9] of the maintenance loop" .claude/skills/   # every hit matches the new numbering
grep -c "CONFIRMED" .claude/skills/README.md            # the critic rule landed
```

Read each of the seven changed files end to end once before finishing. Report anything you could
not verify.

---

## SESSION 2 — build `/test-review`

Creates `.claude/skills/test-review/SKILL.md`. Highest-value of the two new skills — build it first.
It is registered in `README.md` already (session 1); this session writes the file itself and changes
nothing else.

**The name is deliberate and the scope is two-sided.** This is not a coverage-gap skill. It is
`code-simplify`'s counterpart over `tests/`, asking the same two questions of the suite that
code-simplify asks of the source:

1. **What behaviour has no assertion behind it?** (the gap half)
2. **Which existing tests do not earn their keep?** (the weight half — the user's standing concern:
   the suite already feels too large, and a test that is green but could never fail is worse than no
   test, because it buys false confidence and has to be maintained forever.)

**Neither half is optional, and a run that reports only gaps has done half the job.** Say this in the
skill, in the opening paragraph, so a model that pattern-matches on the word "test" does not default
to listing missing coverage and stopping.

**Before writing a line, read the repo's actual test layout** and write the skill against what is
there, not against what you assume. These numbers are as of 2026-09-16 — re-run them, do not trust
them:

```bash
ls tests/                                            # agent_core/ agent_monitoring/ cloud_deployment/ fixtures/
find tests -name 'test_*.py' | wc -l                 # 77
grep -rh 'def test_' tests --include='*.py' | wc -l  # 576 (pytest reports 669 — parametrize)
git ls-files 'tests/**' | grep '\.py$' | xargs wc -l | tail -1   # 14,363 lines
grep -rl 'MagicMock\|monkeypatch' tests --include='*.py' | wc -l  # 46 of 77 files mock something
ls agent_monitoring/frontend/src/**/*.test.tsx       # vitest, co-located: Nav.test.tsx, Approvals.test.tsx, Dossier.test.tsx
grep -n '"test"' agent_monitoring/frontend/package.json          # "vitest run"
```

Also read, for real, before writing the rules: how a both-backend store test is written, how a route
test authenticates and sets up an org, and what `tests/fixtures/` provides. A skill that names test
files or fixtures that do not exist is worse than no skill.

**What it is.** Analysis only, maintenance kind, same shape as the other six. It reads the ground
rules in `../README.md` — including **rule 11** (CONFIRMED / PLAUSIBLE) and **rule 12** (state your
cap; propose one and put it in the skill, ~12 source files or one package is the sibling default) —
analyzes, writes one report to `.audit-reports/test-review/<date>-<scope>.md` and one ledger line per
area. It **never writes, edits or deletes a test.** K7 bans adding tests unasked; deleting one is an
even bigger call. Say both explicitly in the skill, with the rule ID, because a model will otherwise
"helpfully" do one or the other.

### Half 1 — what is not covered

For every behaviour that changed in scope, name the assertion that does not exist:

- a new or changed **store function** — is it tested against both `db_sqlite` and `db_postgres`
  (S5, ADR 0007)? A test that exercises only one backend is a gap, not coverage.
- a new or changed **`/api/*` route** — is there a test for the unauthenticated case, and one for a
  **different org's** id (tenant isolation, ADR 0067)? A route with a happy-path test only is a gap.
- a new **migration** — is there a test that writes and reads back the new column or table?
- a new **guard or branch** — does any existing test actually enter it? A guard nobody's test
  reaches is untested regardless of the suite's green.
- a new **CLI subcommand or flag** — does any test invoke it?
- a changed **SPA component or `api.ts` type** — is there a vitest, and does the type match the
  route's real JSON?
- a **fail-closed path** (`require_admitted_packet`, approval gates, `TenantRegistryError`) — is the
  refusal asserted, not just the success?

**The evidence rule.** A behaviour counts as covered only when you can **name the test file and the
test function** that covers it. "Probably covered by the integration tests" is a gap. Conversely,
before reporting a gap, grep for a test that reaches the behaviour indirectly and name it if you
find one.

### Half 2 — which tests do not earn their keep

Same ladder discipline as `code-simplify`: stop at the first rung that holds, and **every proposal
names the file, the test function, and what would still fail if that test were gone.** If nothing
would — that is the finding.

Tags, one per line, `<test-file>::<test_fn> <tag> <why>`:

| Tag | Meaning |
|---|---|
| `tautology` | asserts something that cannot fail — a constant equals itself, a dict literal round-trips, a getter returns what the line above set |
| `mock-only` | asserts the mock, not the code: patches the thing under test, or every meaningful call, so it passes whatever the real code does. 46 of 77 files mock something, so this is the one to look hardest at |
| `duplicate` | a second test whose failure conditions are a subset of another test's. Name both; propose keeping the stronger one |
| `impl-detail` | asserts a private name, call order, or log text that no caller depends on — it fails on refactors and never on bugs |
| `trivial` | tests generated code, a dataclass, a re-export, or a one-line pass-through |
| `merge` | three near-identical tests that should be one `@pytest.mark.parametrize` — a shrink, not a deletion |

**Never propose removing:** a test that covers a trust boundary, a fail-closed guard, tenant
isolation, both-backend parity (ADR 0007 — the pair *is* the contract, never "dedupe" it), a
migration, or a regression test that names a bug, an ADR or a spec in its name or docstring. A
regression test looking trivial is exactly what a regression test looks like; that is the point.
Put this list in the skill as its own **"Never propose cutting"** section, the way `code-simplify` §2
does — and say plainly that a `tautology` or `mock-only` call on a security or fail-closed test is a
**gap finding** (the assertion is weak and should be strengthened), never a removal.

**The bar for the weight half is CONFIRMED-only.** A removal proposal that is merely PLAUSIBLE goes
in the `watch` list, not the findings table. Rule 11 already says how to mark; this skill adds that
`act` on a removal requires the traced answer to "what would still fail without it".

### Scope — and why the weight half needs its own

The gap half is diff-driven and `today` is the right default. **The weight half is not**: today's
diff touches almost none of the 14,363 existing test lines, so a chained daily run would report gaps
forever and never once look at the suite's accumulated weight — which is the half the user actually
asked for.

So: on scope `today` or `since:<ref>`, the weight half covers the test files that cover the source
in scope, **plus** the next un-reviewed test area from the ledger (README's *The ledger* ranking:
never seen first, then longest ago) so every run chips at the backlog. `path:tests/<subdir>` and
`full` run the weight half alone over that subtree, one package per run, at the same cap. State this
in the skill's `## 0. Scope` section, and say which half a given run covered in the report header.

### What it never does

Write or modify a test; propose a test for code `code-simplify` has proposed deleting (read that
report for the same `BASE` first, if it exists); propose tests for generated blocks,
migrations-as-history, or prompt files; report a missing test for unchanged code outside scope;
propose a coverage *percentage* target — this repo has no coverage tool wired and a number is not a
finding.

### Report shape

Two tables, one per half, plus the shared blocks:

```
## test-review — YYYY-MM-DD — scope: <scope>
Signals: pytest <N passed> (baseline <B>) · suite <files>/<test fns>/<lines>
### Gaps — behaviour with no assertion
| # | Area | Behaviour | What would go undetected | Test file that should hold it | Assertion, one line | CONFIRMED/PLAUSIBLE |
### Weight — tests that do not earn their keep
| # | Test file::test_fn | Tag | What would still fail without it | Proposal (delete / merge / strengthen) | CONFIRMED |
Covered, verified: <n behaviours in scope, each with the covering test named>
Watch (removal not fully traced): <one line each>
Left unexamined: <what — why> (rule 12)
### Ledger lines appended
### Hand-off
```

The **Covered, verified** count is what makes the report trustworthy — a report that lists only
problems has not shown it looked. Keep it.

**Ledger.** Area = a source file path; a test file is keyed by the source file it covers, not by its
own path (this is already in `README.md`'s area table). `act` = at least one uncovered behaviour
**or** one proposed removal. Add the short `## Ledger` section in the same form the other six use,
pointing at README *The ledger*, plus one sentence on what the history is good for here: a file that
comes back `act` for gaps run after run is accumulating untested behaviour; a file that comes back
`act` for weight is accumulating tests nobody trusts — say which of the two, since the fix is
opposite.

**Frontmatter `description`** is the trigger contract — same style as the existing six, naming both
halves and their concrete triggers ("test coverage", "what isn't tested", "tests owed", "did we test
this", "too many tests", "are these tests useful", "delete tests", "test bloat"), plus `step 2 of the
maintenance loop`.

---

## SESSION 3 — build `/prompt-budget-review`, and offer `/spec-readiness`

### 3A. `/prompt-budget-review`

Creates `.claude/skills/prompt-budget-review/SKILL.md`. Analysis only, maintenance kind, same
shape. **Not part of the daily diff loop** — it is periodic and scope-driven, and its default scope
should be `since-last-review` like `architecture-review`, because the things it checks change
rarely and matter enormously when they do.

**Before writing it, read the real wiring**: `agent_core/models/client.py` (the `LLMClient`
protocol and what it does on exhaustion), `agent_core/cli_config.py::load_config` and
`truncate_diff`, `config/config.example.json`, the per-agent config keys, `agent_core/prompts/`,
and `agent_core/agents/*.py::SHARED_RULES`. Read ADR 0122 in full — it is the founding incident.

**What it checks:**

- **Budget vs demand.** Each agent's `max_tokens` against what its prompt actually asks the model to
  produce. A ceiling that a reasoning model can exhaust **before emitting any output** is the ADR
  0122 failure and is `critical`.
- **Exhaustion behaviour.** What the client does when the budget runs out. It must **raise**, never
  return an empty or truncated result that a caller treats as a real answer (this is the
  `absent-vs-empty` class from `architecture-review`, in its most expensive form). Check every
  call site, not just the client.
- **Truncation caps vs real inputs.** `truncate_diff`'s 50k default, context payload caps, the
  one-hop-neighbourhood payload (ADR 0121), the 400-edge cap — against the sizes real repos
  actually produce. A cap that silently drops the part of the input the prompt depends on is `high`.
- **Model defaults per agent** in `config/config.example.json` — a hard-coded model id anywhere
  outside `config/` is an N3 finding.
- **Prompt ↔ documented behaviour.** Each agent's prompt against
  `docs/architecture/blocks/<agent>.md`. A prompt that asks for something the block doc does not
  describe, or vice versa, is drift.
- **`SHARED_RULES` ↔ generated SKILL.md blocks** — `python3 scripts/render_agent_rules.py --check`,
  exit code reported.
- **The deterministic/narrative split** (ADR 0006, A8) — no number that a prompt produces feeds a
  score.

**What it never does:** edit a prompt (K9 — prompts under `agent_core/prompts/` are Ask First),
edit config, change a model default (K6), or propose a prompt rewrite as a diff. It names the
problem and the shape of the fix; `/tech-change` plus an ask does the rest.

**Ledger.** Area = the agent key (`product_understanding`, `change_impact`, `code_correction`,
`feature_planning`, `feature_build`, `incident_learning`, `shape_review`, …) — read
`agent_core/agents/registry.py` for the real list rather than trusting this one. `act` = at least
one budget, cap or drift finding.

**Severity:** `critical` = a budget or exhaustion path that can return an empty result a caller
trusts (ADR 0122's exact failure). `high` = a truncation cap that drops load-bearing input.
`medium` = prompt↔doc drift, a model default in the wrong place. `low` = wording.

### 3B. `/spec-readiness` — ask before building

This one is **optional and lower value** — offer it, do not build it unasked. Put the proposal to
the user in one short paragraph and build it only on a yes.

The case for it: `architecture-review` Check C diagnoses a bad work split *after* the tokens are
spent. A pre-flight gate run once at the start of a Mode B session would catch it before. It would
check one spec and one task file: does the task file's reading list duplicate a sibling task's
(the U3/U4 signal — the same reading list appearing in two sessions is the cost made visible), does
the session carry more than one migration (CLAUDE.md §2), is every Evaluation Criterion settleable
by a named command or observation, and does any step fork a decision an ADR already closed.

If the user says yes: ~40 lines, analysis only, no ledger (it is per-session, not periodic), output
to chat plus a report only if it finds something. If no: say so in the close-out entry and drop it.

---

## Verification, all sessions

```bash
python3 .claude/skills/_shared/repo_audit.py links          # 33 is the standing baseline; report any change
python3 scripts/spec_status_rollup.py --check               # exit 0
python3 scripts/render_agent_rules.py --check               # exit 0
git status --short                                          # only .claude/skills/ paths
git diff --stat                                             # no file outside .claude/skills/
```

Do **not** run `--write` on any script. Do not run the codebase-memory CLI indexer (N2).

A new SKILL.md is verified by reading it once end to end as if you were a cheap model with no
context: every command it names must exist, every file path must resolve, every rule ID must be
real, and nothing may depend on knowledge this prompt did not give it.

## Close the loop

- One dated entry in `docs/status/agent-context.md` (stream `agent-context`) — **not** an
  implementation log, not `direction-wedge.md` (no direction changed). Name which sessions ran, the
  findings addressed by id (F1–F9, G1–G2), the skills created, and anything left open.
- Update `CLAUDE.md` §4's maintenance row if the skill list changed (it will — two new names).
- Reconcile every doc section the `docs_sync` hook names.
- No ADR: none of this is a seam change or a product decision. If you think one is needed, stop and
  say why rather than writing it.
- State plainly what you could not verify.

## Do not

- Do not touch `claude_plugin/skills/` — different thing, governed by K4/K5.
- Do not touch source, tests, or `scripts/`.
- Do not add a dependency, a helper script, or a shared Python module for the skills. `_shared/repo_audit.py`
  is the only code these skills get, and this session does not change it.
- Do not build a security, dependency, or frontend skill — each was considered and rejected above,
  with reasons.
- Do not commit, push, or branch.
