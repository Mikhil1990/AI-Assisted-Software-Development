---
name: prompt-budget-review
description: Review each agent's token budget against what its prompt actually asks the model to produce, what happens when a call is truncated, and whether the input caps that feed the prompt still fit real repos. Periodic, not diff-driven — run weekly or after any change under agent_core/agents/, agent_core/prompts/, agent_core/models/ or config/. Analysis only — writes a report and a one-line-per-area ledger to .audit-reports/, never edits a prompt, a config file, or code. Use for "prompt budget review", "will this truncate", "check max_tokens", "ADR 0122 audit", "did the budget check keep up", or as the periodic step outside the daily maintenance loop.
---

# Prompt budget review — will the ceiling run out before the model says anything

**First:** read the *Ground rules* and *Scope argument* in [../README.md](../README.md) — rule 2
(analysis only), rule 11 (CONFIRMED / PLAUSIBLE) bind this run. Output is one report at
`.audit-reports/prompt-budget-review/<date>-<scope>.md` plus one appended line per reviewed area to
`.audit-reports/prompt-budget-review/ledger.md`. Applying a finding — raising a `max_tokens`,
widening a cap, moving a hard-coded model into config — is a later `/tech-change` session; **never
this one** (K6 pins model defaults to config, K9 pins prompts as Ask First — this skill only names
which one is wrong).

This is not `architecture-review` or `code-simplify`. Those ask about shape and size. This one asks
one narrow, expensive question: **can this agent's call come back empty or truncated, and would
anything downstream notice if it did.** [ADR 0122](../../../docs/decisions/0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md)
is the founding incident — read it in full before starting. It is not open debt (the client-side
raise it added is live, widened by [ADR 0132](../../../docs/decisions/0132-any-reply-the-provider-marks-as-cut-off-raises-at-the-client.md)),
but the mechanism it fixed is a *class* of failure, not a one-time bug: a new agent, a new prompt
section, or a cheaper model swapped in later can reopen it at any call site, old or new.

## 0. Scope

Default scope is **`since-last-review`**: `BASE` = the commit on the newest line of
`.audit-reports/prompt-budget-review/ledger.md`; if absent or empty, review every agent key once
(effectively `full`, scoped to the areas table below — there are few enough that a first run costs
nothing to make complete). `since:<ref-or-date>` and `path:<dir>` work as the README defines them,
but scoping this skill by file diff is usually wrong: a budget goes wrong by the prompt and the
model drifting apart over several unrelated changes, not by the edit in front of you. Prefer
`since-last-review` even when invoked ad hoc.

```bash
tail -5 .audit-reports/prompt-budget-review/ledger.md 2>/dev/null
git log -1 --format=%h -- agent_core/agents/ agent_core/prompts/ agent_core/models/ config/
```

## 1. Read the real wiring before checking anything

- [`agent_core/models/client.py`](../../../agent_core/models/client.py) — the `LLMClient` protocol,
  `_guard_truncated_empty`, `LLMTruncatedReplyError`/`LLMEmptyContentError`, and all three adapters
  (Fireworks, OpenAI, Anthropic). This is where exhaustion behaviour actually lives.
- [`agent_core/cli_config.py`](../../../agent_core/cli_config.py) — `load_config`'s per-agent
  override resolution order (env var → `agents.<agent>` in config → process-wide default) and
  `truncate_diff`'s 50k-char default.
- [`config/config.example.json`](../../../config/config.example.json)`.llm` — the workload-class
  table. Its own `_comment` and per-class keys are the authored source of which agent gets which
  model and ceiling; read them as documentation, not just data.
- `agent_core/agents/*.py::SHARED_RULES` for every agent (`grep -n "^SHARED_RULES"
  agent_core/agents/*.py`) and each agent's user/system prompt template.
- `agent_core/agents/registry.py::get_agent_registry` for the authoritative agent key list — use
  this, not any list written in a doc or in this file, since a module can be added or removed at any
  time and the registry derives from the filesystem.
- `docs/architecture/blocks/*.md` — one per agent, the documented behaviour to check prompts against.
- [ADR 0116](../../../docs/decisions/0116-the-workload-class-table-is-repinned-onto-live-fireworks-slugs-qwen3p7-plus-does-not-exist.md)
  (superseded in turn by 0118/0119/0122/0132, read the chain forward from 0116) — the class table's
  reasoning, so a finding cites the ADR that actually governs the row rather than guessing at intent.
- [ADR 0121](../../../docs/decisions/0121-the-prompt-payload-is-the-one-hop-neighbourhood-the-blast-radius-score-stays-two-hop.md)
  — the one-hop projection, `PAYLOAD_EDGE_LIMIT = 400` (`agent_core/agents/product_understanding.py`),
  and why `endpoints`/`entities` are capped the way they are.

## 2. Checks

Run every check against every agent key from `get_agent_registry`, not just the ones that changed —
this is the point of `since-last-review` scope (§0).

### A. Budget vs demand — the ADR 0122 shape, critical when found

For each agent key: read its resolved `max_tokens` (`cli_config.load_config(repo_root,
agent=<key>)`, or by hand from `config.example.json` + any env override) and its prompt template.
Estimate what the prompt actually asks the model to produce — a structured JSON shape with N fields,
a narrative of roughly what length, a fixed small answer (yes/no, a label). A reasoning model
(anything routed through Fireworks in this repo) spends completion tokens on `reasoning_content`
*before* `content`; a ceiling sized for the visible answer alone, with no headroom for reasoning, is
the exact ADR 0122 failure and returns empty before this skill can be run again to notice.

You do not need a live API call to flag this — the arithmetic in ADR 0122's table (a reasoning model
that spent 100% of a 4,000-token ceiling on reasoning and returned 0 characters of content, and the
same prompt needing ~6,300–6,700 completion tokens once the ceiling allowed it) is the reference
shape. Flag any agent whose `max_tokens` sits at or below what a comparable prompt on the same model
needed elsewhere in this repo, with no stated margin. If you can run a real call cheaply (a small
fixture prompt, not a full repo diff) do so and report the observed `finish_reason` /
`completion_tokens_details.reasoning_tokens` / `len(content)` — real numbers outrank estimates, same
as ADR 0122's own table.

### B. Exhaustion behaviour — check every call site, not just the client

`_guard_truncated_empty` raises at the client, but confirm nothing downstream defeats it:

- `grep -rn "except.*LLM\(Empty\|Truncated\)" agent_core/ agent_monitoring/` — any `except` that
  catches the client's raise and substitutes a placeholder string, a default score, or silently
  continues is a **critical** finding: it re-creates the exact "empty result read as a real answer"
  failure one layer up, in a place `_guard_truncated_empty` cannot see.
  `feature_build.py`'s `_self_check` is the one place today that deliberately swallows a failure by
  design (ADR 0122 §4 — non-fatal, but surfaced as `self_check_error`, never silent) — check that
  it still surfaces the error rather than swallowing it, don't flag the pattern itself as new.
- Any `call()` site not going through `UnifiedLLMClient` or `ClaudeAgentSDKClient` (a raw `requests`
  call, a second HTTP client) bypasses the guard entirely — critical if found, since the whole ADR
  0122 fix is centralized in the shared adapters.
- `ClaudeAgentSDKClient` exposes no finish reason (ADR 0132's own consequence) — confirm this is
  still true and no caller assumes it raises on truncation the same way the legacy engine does.

### C. Truncation caps vs real inputs

Check each cap against what a real repo — not this repo's own small diffs — actually produces:

- `truncate_diff`'s 50,000-char default (`cli_config.py`) at each of its call sites
  (`pipeline.py`, `cli/correct.py`, `cli/review.py`, `cli/dossier.py` at two limits, `cli/native.py`,
  `cli/impact.py`) — a diff cut mid-hunk silently drops the second half of a large change from every
  one of these paths.
- `PAYLOAD_EDGE_LIMIT = 400` and the one-hop projection (ADR 0121) — re-check its own measured table
  (2,834 edges at two-hop vs 470 at one-hop on this repo's own diff) against whether a *hub file*
  change (the `context_bus.py`-degree-51 case ADR 0121 already measured) still gets a useful subset
  after the cap, or effectively random truncation.
- Any other `[:N]` slice, `.head(N)`, or `limit=` constant found while reading agent prompts in §1 —
  a cap silently dropping the part of the input the prompt's own instructions depend on (e.g. asking
  for "the affected endpoints" while `endpoints` truncates before the affected ones appear) is
  **high**; a cap with slack is a `watch` line, not a finding.

### D. Model defaults per agent — N3 outside config/

`grep -rn "glm-5p3-flash\|deepseek-v4p1-flash\|gpt-4\|claude-3\|claude-sonnet\|claude-opus" agent_core/
agent_monitoring/ --include=*.py | grep -v /tests/` — any hard-coded model id living outside
`config/` (or outside a documented, deliberate in-code pin — `shape_review` and `skill_compile` pin
their model in code on purpose per the config file's own `_comment`; confirm against that comment
before flagging) is an **N3** finding, medium severity unless it also disagrees with the class table.

### E. Prompt ↔ documented behaviour

For each agent, diff what `SHARED_RULES` plus the user/system template actually instructs against
`docs/architecture/blocks/<agent>.md`. A prompt asking for a field, a section, or a behaviour
(e.g. the `{{PAST_INCIDENTS}}` slot ADR 0122 added) the block doc never mentions, or a doc describing
behaviour the prompt no longer asks for, is **medium** drift — name the file and the missing/extra
piece precisely enough that `/code-docs-align` or `/tech-change` can act without re-deriving it.

### F. SHARED_RULES ↔ generated SKILL.md blocks

```bash
python3 scripts/render_agent_rules.py --check
```
Report the exit code and its output verbatim. Nonzero is a finding (medium — the two execution paths
ADR 0106 unified have drifted again), never something this skill fixes by running `--write` (rule 7,
README).

### G. Deterministic/narrative split — no score fed by a prompt

Per [ADR 0006](../../../docs/decisions/0006-deterministic-scoring-split-from-llm-narrative.md) and
A8: confirm no code path reads a number (a severity, a score, a priority) by parsing it out of an
LLM's prose rather than from a deterministically computed field. `PRReviewAgent._merge_recommendation`
reading `blast_radius_score.severity_label` with an emoji-text-match fallback (ADR 0122 §4) is the
existing, intended shape — check that the deterministic field is read *first* and the text match
stays a fallback, not the other way round. A new agent or prompt that introduces a fresh case of
scraping a number from narrative is a **high** finding — it is exactly the class of bug ADR 0006 was
written to prevent, and it fails silently on a reworded report.

## 3. What this skill never does

Same boundary as every maintenance skill (README rule 2), restated because the temptation here is
specific: **never** edit a prompt under `agent_core/prompts/` or a `SHARED_RULES` string (K9 — Ask
First), **never** edit `config/config.example.json` or `config/local.json`, **never** change a model
default (K6), **never** run `render_agent_rules.py --write`. Name the problem and the shape of the
fix (agent key, current value, proposed value, and why) precisely enough that a `/tech-change`
session with an explicit ask can apply it.

## 4. Ledger

Before picking scope, `tail -20 .audit-reports/prompt-budget-review/ledger.md`. Here an **area** is
a prompt surface: an agent key (`change_impact`, `feature_planning`, …), a shared prompt template
under `agent_core/prompts/`, or a config key that sets a budget (`llm.agents.<key>.max_tokens`, a
truncation constant). The seven columns, the append-only rule and the `ok`/`watch`/`act` verdicts
are specified once in [../README.md](../README.md) *The ledger* — `act` here means at least one
budget, cap, or drift finding for that area.

**Cap: one pass over every agent key from `get_agent_registry`, plus every constant named in §2C, per
run.** That is a small, fixed set (single digits of agents, a handful of caps) — there is no need to
sub-scope further. If a live-call verification (§2A) would need many calls, cap those at 3 and name
which agent keys were checked by arithmetic only in *Left unexamined*.

## 5. Report

Write to `.audit-reports/prompt-budget-review/<YYYY-MM-DD>-<scope-slug>.md` (create the folder if
needed) and print it to chat:

```
## prompt-budget-review — YYYY-MM-DD — scope: <scope>
Agent keys covered: <list, from get_agent_registry>
### A. Budget vs demand
<per agent: max_tokens, estimated/observed demand, verdict — CONFIRMED/PLAUSIBLE>
### B. Exhaustion behaviour
<swallowed-raise sites if any; else "no bypass found">
### C. Truncation caps vs real inputs
<cap, current value, what it drops, CONFIRMED/PLAUSIBLE>
### D. Model defaults outside config/
<hits, or "none found">
### E. Prompt ↔ doc drift
<per agent with drift>
### F. render_agent_rules.py --check
<exit code + output>
### G. Deterministic/narrative split
<any scraped-number case, or "none found">
Left unexamined: <agent keys or caps not checked this run — why>
### Ledger lines appended
<the exact lines written to .audit-reports/prompt-budget-review/ledger.md>
### Hand-off
would change: <config key / prompt file / call site, once a follow-up /tech-change session applies
this, with an explicit ask for each K6/K9 item> · open: <#>
```
