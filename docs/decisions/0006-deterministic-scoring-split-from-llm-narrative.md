# 0006. Scores are computed deterministically and never blended into LLM prose

**Status:** Accepted (retrofitted 2026-08-22)
**Date:** 2026-08-22

## Context

A persona is asked to trust a risk assessment enough to gate a merge on it. Two properties are
needed and they pull against each other: the assessment must **explain itself** (which LLMs are good
at) and it must be **reproducible** (which they are not). An LLM asked to score a diff will produce
a different number on the same diff across runs, which makes the score unusable as a routing input
and makes drift detection impossible — every eval failure would be ambiguous between "the prompt
regressed" and "the number moved."

## Decision

Every number a human sees is computed deterministically from `codebase-map.json`
(`agent_core/context/codebase_map.py`): blast radius, severity score and label, keystones, and
`confidence_notes`. The LLM produces narrative only. The two are **assembled, never blended** — the
deterministic block is appended after the narrative under a stable marker
(`DETERMINISTIC_SECTION_MARKER`), and the eval harness splits it back off before comparing.

Any future score shown on the dashboard follows this same split rather than being folded into
free-form prose.

## Consequences

- Two runs on the same diff always agree on the numbers; a reviewer sees a reproducible figure.
- Eval drift detection catches only prompt/model drift, never reproducible-by-construction data.
- Blast radius is usable as a **routing input** — escalating an approval from Developer to Tech Lead
  is defensible because the threshold is deterministic.
- The score is only as good as `codebase-map.json`, which has no freshness check — a stale map
  produces confidently wrong numbers. Tracked in
  [../architecture/11-risks-and-technical-debt.md](../architecture/11-risks-and-technical-debt.md).
- `confidence_notes` (files the graph has no data for) is part of the contract, not a nicety: a
  deterministic score with unstated blind spots is more dangerous than no score.
- Severity thresholds are global module constants, not per-repo calibrated.
