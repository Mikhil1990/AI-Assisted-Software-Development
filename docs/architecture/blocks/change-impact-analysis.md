# Block: Change Impact Analysis Agent

*Level 3 of [../05-building-block-view.md](../05-building-block-view.md). Code:
`agent_core/agents/change_impact.py`.*

## Purpose

Judge how risky a diff is, and say why in language a reviewer can act on — citing past incidents
when the diff touches code that has burned this team before.

## Trigger

`agent-cli impact`, the `change-impact` Claude Code skill, the PR webhook path, and Feature Build's
self-check on its own diff.

## Inputs

`ContextBus.git_diff`, `.product_understanding` (including `blast_radius_score`), `.past_incidents`.

## Output — `ContextBus.change_impact_report`

A Markdown report: an **LLM narrative**, then a fixed deterministic section appended after the
marker `DETERMINISTIC_SECTION_MARKER` (`"\n\n## Deterministic Blast-Radius Score"`).

## Algorithm

1. Build the prompt from diff + graph context + incident records.
2. Apply the **Detection Mode** instruction — `coverage` ("when in doubt, flag it; false positives
   are cheaper than a missed breaking change") or `precision` ("only flag on clear evidence").
   Appended to whichever system prompt is in effect, so a repo's own prompt override still applies.
3. Call the `LLMClient` for the narrative.
4. `format_deterministic_section()` renders the score and incident blind spots verbatim from
   `BlastRadiusScore` — no LLM involvement — and appends it under the stable marker.

The marker exists so the eval harness can split the deterministic half back off before comparing
runs; drift detection then only ever catches prompt/model drift, never reproducible-by-construction
numbers.

## HITL

Creates no approval itself, but its score is the **routing input**: a blast radius above the
configured threshold is what escalates a downstream approval from Developer to Tech Lead
([../../product/hitl-decision-model.md](../../product/hitl-decision-model.md) row 7) and what can
auto-trigger Code Correction's pre-apply gate.

## Known gaps

- Detection Mode is a process-wide setting, not per-repo or per-persona.
- The escalation threshold routes but does not *label* — the dashboard still shows one
  undifferentiated queue, so "this is a Tech Lead decision" is implicit.
- Eval replay covers this agent only; Code Correction and Feature Build have no fixture coverage.
