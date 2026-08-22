> Part of [roadmap/implementation-plan.md](implementation-plan.md) — split out 2026-08-22 so an agent can read one section instead of the whole ledger.

# Phase 1: "Change Impact Analysis" SKUs (Cases 1 & 2)
**Goal:** Deliver deep blast-radius prediction before merging. Focuses on read-only access to code diffs backed by Product Understanding context.

### Case 1: Skeptical Eng Lead (The Automated PR Report)
*   **Workflow:** Developer opens PR -> **offline** `agent-cli review --pr-url` locally OR CI runs composite action with `pr_url` -> **PR Review Agent** (PU + CIA) -> markdown report -> posted as sticky PR comment.
*   **Colleague Focus:** 
    - Build the **Product Understanding Agent** sub-module to index, query, and deliver scoped architectural metadata based on modified file paths.
    - Write prompt instructions for the **Change Impact Agent** to trace database/API dependencies using the PU context.
*   **User Focus:** Set up the custom GitHub Action workflow and format the final markdown report to look highly readable and actionable.

### Case 2: Bold Team / Anti-Bot (On-Demand IDE Check)
*   **Workflow:** Developer runs `uv run agent-cli review --pr-url ...` or `agent-cli impact --local` before pushing.
*   **Colleague Focus:** Ensure local credentials protection and fast context-retrieval performance.
*   **User Focus:** Package the VS Code plugin (thin client) to call the local script, render the markdown in a sidebar Webview, and add gutter decorations highlighting high-impact lines of code based on PU dependency results.

### Planned enhancements (informed by Spiderbrain/Macroscope review, 2026-08-12) — ✅ built 2026-08-16

Competitive review of [Spiderbrain](https://spiderbrain.ai/) and [Macroscope](https://macroscope.com/) surfaced techniques worth folding into Change Impact Analysis. Excluded from this list on purpose: Macroscope's iterate-until-tests-pass fix loop and its auto-approve-without-human behavior — both considered and explicitly not adopted for now.

*   **Deterministic blast-radius/severity score alongside the LLM narrative — ✅ built.** `agent_core/context/codebase_map.py::CodebaseMap.compute_degrees()`/`get_keystones()` compute in+out degree per file straight from `codebase-map.json`'s edges (whole-map, not just the diff's relevant subset — no dependency on `codebase-memory-mcp`, since that indexes this repo's own code, not an arbitrary onboarded target repo). `agent_core/agents/product_understanding.py::_compute_blast_radius_score()` derives a `BlastRadiusScore` (`agent_core/context/context_bus.py`) — `blast_radius` (related-file count), `severity_score`/`severity_label` (🔴/🟡/🟢 bucketed off the most-connected modified file's whole-map degree), attached as `ProductUnderstandingContext.blast_radius_score`. `ChangeImpactAnalysisAgent.execute()` appends it as a fixed `## Deterministic Blast-Radius Score` Markdown section after the LLM narrative (`format_deterministic_section()`) — never LLM-generated, so it can't drift between runs on the same diff; `agent_core/eval_harness.py` splits it back off before comparing against saved-good fixtures so the harness still only catches LLM/prompt drift, not this deterministic reproducible-by-construction data. The `--require-patch-approval-if-blast-radius-exceeds N` flag on `agent-cli correct` gates the pre-apply HITL approval automatically once `blast_radius` crosses N, alongside (not replacing) the existing all-or-nothing `--require-patch-approval` flag.
*   **Keystone/hub flagging in the report — ✅ built.** `CodebaseMap.get_keystones(min_degree=8, limit=10)` returns the whole-map's highest-degree files; `BlastRadiusScore.keystones_touched` filters that down to ones the current diff's modified/related files actually intersect, rendered in the same deterministic report section.
*   **Blind-spot / confidence self-reporting — ✅ built.** `BlastRadiusScore.confidence_notes` flags when `codebase-map.json` is missing/empty or a modified file has zero edges in it (blast radius likely undercounted). `agent_core/agents/incident_learning.py::IncidentLearningAgent.execute()` now also records postmortems with neither `files:` frontmatter nor a resolvable `commit:` as `context.metadata["incident_blind_spots"]` (they were silently dropped before) — both surfaced in the same report section and in `agent-cli context`'s JSON output (`incident_blind_spots` key) for the native `change-impact` skill path.
*   **Detection Mode toggle — ✅ built** (Macroscope: "Prefer Coverage" vs. "Prefer Precision"). `--detection-mode {coverage,precision}` on `agent-cli impact`/`agent-cli correct` appends an extra instruction block to whichever system prompt is in effect (`agent_core/agents/change_impact.py::_DETECTION_MODE_INSTRUCTIONS`) — additive to any repo-specific prompt override, not a separate prompt file. Omitting the flag preserves the original balanced behavior exactly (existing eval fixture output is unchanged). The native `change-impact` Claude Code skill (`claude_plugin/skills/change-impact/SKILL.md`) documents the same two modes as a rule the calling session applies itself, since that path has no LLM subprocess call to pass a flag to.

