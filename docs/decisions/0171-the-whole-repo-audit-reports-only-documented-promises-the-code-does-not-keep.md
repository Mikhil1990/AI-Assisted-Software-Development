# 0171. The whole-repo audit reports only documented promises the code does not keep — a human reads it and raises work by hand

**Status:** Accepted — §9 narrowed by [ADR 0234](0234-a-brain-claim-about-the-code-is-checked-against-the-repo-docs-before-sign-off-and-signed-sections-are-re-checked-once.md) and [ADR 0236](0236-a-brain-claim-is-checked-by-code-for-names-and-by-ai-citing-repo-docs-lines-for-where-and-how-flagged-signatures-return-on-the-next-understanding-run.md) (2026-09-30: its checker's method also runs on drafted brain sections; the manual Run audit and its report are unchanged)
**Date:** 2026-09-19
**Stream:** `agent-context`
**Raised by:** the U7 Mode A session for the whole-repo audit (temp-backlog item 2, decided 2026-09-19).
**Narrows:** the whole-repo-audit backlog item's two-kind definition of "critical" to one kind in v1 (that backlog file was deleted 2026-09-20; its item 2 is [phase-b/46](../constitution/specs/phase-b/46-whole-repo-audit-critical-promises/spec-plan.md)).
**Extends:** [ADR 0006](0006-deterministic-scoring-split-from-llm-narrative.md) (deterministic computes, LLM narrates), [ADR 0122](0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md) (a truncated call raises), [ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) (the server reads a per-run clone, never the worker's own tree), [ADR 0163](0163-home-is-the-landing-location-what-needs-you-what-is-running-what-was-found.md) (Home shows what was found), [ADR 0166](0166-turning-an-agent-on-or-off-is-org-configuration-so-it-is-admin-only.md).

## Context

`agent-cli audit` checks exactly one thing — files whose dependency-graph degree is ≥ 8, capped at 20 — and narrates that list. That is not a whole-repo audit, and the work here is spec-driven: ADRs, specs, `product-rules.md` and the baseline sections say what must be true, and nothing checks the code against them. Hosted, the command also reads the worker's own filesystem (`/app`) instead of the customer's clone — workflow doc 01 row 4.8 is this exact defect. The owner wants one run that works out what the product is from the product brain and reports only the **critical** gaps, in a readable report a person reads and turns into work requests **by hand** — no trigger, no schedule, no auto-created work request (a loop is the risk they named).

## Decision

1. **"Critical" in v1 means one thing only: a documented promise the code does not keep.** The candidate builder starts from the product brain's stored documents, pulls out *checkable* promises (a route, a table, a guard, a "never"/"always" rule, an env var) and asks the code map — then the per-run checkout — whether the code has them. **Exposure risks are out of v1**, deliberately narrowed from the backlog's two-kind definition: every exposure check anyone proposed ("secrets in code", "unauthenticated routes", "tenant-scoping gaps", "wide CORS") either needs judgment that lets the LLM invent findings, or a check list someone must own before it is true. Extending the audit to exposure risks is a future unit with its own ADR.

2. **Promises are extracted by a bounded LLM pass that only extracts — it never judges.** Deterministic patterns alone miss most ADR prose, so one low-effort extraction call runs per document set and may only output promises that name their source document and the checkable claim; any output without both is dropped in code. The extracted list is **cached by document content hash** (the same idea as the baseline's `input_digest`, [ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)), so the same documents yield the same promise list — and the same candidates yield the same fingerprint run to run. Document scope for v1: ADRs whose own `**Status:**` line reads Accepted (superseded ADRs are excluded by parsing that line — deterministic), spec-plan Verified Decisions tables, `product-rules.md`, and the drafted baseline sections (01, 03, 05, 10, 11, 12 — `BASELINE_SECTIONS`).

3. **"Does the code keep it?" is answered deterministically per promise type** — a route promise against the code map's endpoints, a table promise against the migration files, a guard/never-always/env-var promise against the per-run checkout. A promise no rule can check is **named in the limits line**, never reported as a finding — the same honesty rule as the empty brain sections.

4. **A finding must cite its evidence, and code enforces it, not the prompt.** Each finding names the document (path plus section/line) and the code anchor (file path, endpoint, or migration) it failed against; a finding whose citation does not resolve is dropped before the report is written.

5. **The report is hard-capped and opens with a limits line.** Default 10 findings, ranked, each with a one-line "why it is critical"; candidate set ≤ 20. The first line names which brain sections were empty, so a thin brain is never hidden — empty sections are named there, never reported as findings.

6. **The run reads the customer's per-run clone** through the shared per-run checkout helper (`agent_core/cli/_clone.py::per_run_checkout`) — never `/app` or the worker's working directory. This is the row-4.8 fix for the audit command specifically; the other three row-4.8 commands wait for their own treatment.

7. **The report is stored in the existing `audit_reports` table — no migration.** A new `kind` (the table's `kind` is free text and already distinguishes four kinds), the fingerprint hashed over the deterministic results only, and the delta diffed against the previous row of the same kind, exactly as the compliance audit's delta view does today.

8. **Who runs and reads it:** an admin presses **Run audit** on the Product page (configuration is admin-gated, [ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)); the run is enqueued as a hosted job the same way the re-read button is — never through the HTTP job allow-list. Any org member may read a report (reading is not configuration); the audit's switch on the Agents page follows [ADR 0166](0166-turning-an-agent-on-or-off-is-org-configuration-so-it-is-admin-only.md). Home's "what was found" is where a finished report surfaces ([ADR 0163](0163-home-is-the-landing-location-what-needs-you-what-is-running-what-was-found.md)), with a markdown download for the human who takes findings into work requests by hand.

9. **Nothing is automated.** No trigger, no schedule, no auto-created work request, nothing queued or fired by the report. The audit is view-only by construction — read-only against the clone, view-only on screen.

## Consequences

- The LLM touches the audit twice, both bounded: extraction (cached, extract-only) and narration (ranks and explains the capped set code already built). Neither invents a candidate. Both calls stay on the cheap narration class and **raise on truncation** rather than returning an empty or partial report ([ADR 0122](0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md), [ADR 0160](0160-every-high-or-max-reasoning-effort-agent-gets-a-32000-token-ceiling-and-no-agent-runs-at-max.md)).
- A thin brain limits the audit honestly (the limits line) rather than quietly. The six drafted sections are the v1 base; sections 02/04/06/07/08/09 have no drafting agent and are named in the limits line when empty.
- Exposure risks remain unseen by v1. That is accepted scope, recorded here so it is not rediscovered as a defect.
- Spec: [phase-b/46](../constitution/specs/phase-b/46-whole-repo-audit-critical-promises/spec-plan.md).
