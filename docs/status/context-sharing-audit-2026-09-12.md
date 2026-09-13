# Context-Sharing Audit — all agent workflows (2026-09-12)

**Scope:** review-only audit of what context is shared between agents/personas in every workflow
(`ContextBus` population/consumption in `agent_core/`), the gaps found, and which gaps are
implementable. **No code was changed.** Written so a follow-up Claude Code session can pick
items from §4 directly.

**Sources reviewed:** `agent_core/context/context_bus.py`, `agent_core/pipeline.py`,
`agent_core/agents/*.py` (all 18), `agent_core/cli/{correct,impact,plan_build,infra,audit,
review,dossier,native,onboard,docs_ops}.py`, `agent_core/integrations/observability/`,
`agent_core/agents/session_digest.py`, `docs/decisions/0099`.

**Correction (2026-09-12, third pass — re-checked against the code, not the audit's own wording):**
**three entries below were wrong and are struck through in place.** G5.1 and G7.1 claimed dead-ends
that are not dead ends, and G10.1 claimed a missing flow that mechanically exists. Two of the three
would have sent a follow-up session to "fix" something that already works. Corrections are marked
**[CORRECTED 2026-09-12]** at each site and in §3's table; the original wording is kept struck
through rather than deleted, since this is a dated ledger. See [ADR 0122](../decisions/0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md)
for what the follow-up session actually did.

**Re-verified (2026-09-13, fourth pass):** G3.1 and G3.2's fixes **have landed in the code** —
spec [phase-3/08](../constitution/specs/phase-3/08-postmortem-observability-enrichment/spec-plan.md)
(unit A8, `built`, pytest 660) and
spec [phase-3/09](../constitution/specs/phase-3/09-graph-assisted-incident-correlation/spec-plan.md)
(unit A9, `built`, pytest 669) are both closed, and their code is verified in
`agents/incident_learning.py` (enrichment call at `:146`, `graph_neighbor` match basis at `:131`).
The §3 rows and W3/W4 verdicts were still describing them as open; they are updated below.
Baseline is now `669 passed, 12 skipped`.

**Update (2026-09-12, later):** revised after the payload-cut + model-routing session
(−78% Change Impact prompt, ADR 0121). W1's payload description, W2's model routing,
and the gap table were updated; findings from that session were folded in as G1.4–G1.6
and CX.1.

---

## 1. Per-workflow findings

### W1. Feature lifecycle (Product Understanding → Change Impact → Feature Planning → Feature Build)
*Entry points: `cli/native.py`, `cli/plan_build.py`, `pipeline.py::run_change_impact_pipeline`*

**What is shared:** diff + modified files; graph slices (`edges`, `endpoints`, `entities` from
`codebase-map.json`) — **since the payload-cut session, the payload is the one-hop neighbourhood,
nearest-first, capped at 400 edges** (previously a depth-2 walk that attached up to 96% of the map;
−78% on a real Change Impact prompt, PU block −89%, ADR 0121). `blast_radius_score` still comes
from the unchanged depth-2 walk (verified byte-identical on five diff shapes), so the
`--require-patch-approval-if-blast-radius-exceeds` gate, RICE and stored scores are untouched.
`edges`/`endpoints` render as tab-separated tables via `render_for_prompt()`; `synced_docs`
(human/mirrored docs); `session_digests` (agent-generated, separate provenance per D5); business
`rules`; `required_personas` (document-derived, D10/ADR 0100); clarifying questions routed to a
named persona (D16/ADR 0108, options per ADR 0114); plain summary + rejected alternatives on
plans; self-check re-runs CIA on the build's own diff (feature_build.py `_self_check` passes
`product_understanding` + `past_incidents` through).

**Verdict: GOOD — the strongest workflow.** Provenance tracked in `metadata.produced_by`; honest
truncation; deterministic scoring. Model routing at this workflow's sub-agent call sites was also
fixed in the payload-cut session (feature-build self-check's `change_impact` sub-agent had been
running on the wrong model — now resolved at the caller per ADR 0005).

**Gaps (re-verified 2026-09-13):**
- ~~**G1.1** Feature Planning consumes only `product_understanding` + `rules` + clarifying answers
  (`feature_planning.py::execute`) — it never runs Incident Learning and never sees
  `past_incidents`. A plan for code with a recent incident history is made blind to it.~~
  **CLOSED** — ADR 0122 §5: Incident Learning runs on the `plan`/`level-2`/`build` callers and the
  planning prompt has a `{{PAST_INCIDENTS}}` slot.
- ~~**G1.2** Infra/CI context (Track C fields) is never present in a feature-lifecycle run — a
  feature changing deployment config sees no drift/pipeline context.~~ **CLOSED as a settled
  decision** — ADR 0123: no agent consumes the reliability/drift digests *by design* (scoped cloud
  reads per ADR 0057; SRE's reach was always D4 alone per ADR 0061; ADR 0073's attach-to-gate is
  the contract if a consumer is ever evidenced). The audit's framing of this as an open gap was
  wrong.
- ~~**G1.3** `feature_build._self_check` swallows a failed self-check: on exception it logs a
  warning and returns `""`, so `FeatureBuildResult.self_check_report` is empty and reads the same
  as "no findings". The failure is not distinguishable downstream.~~ **CLOSED** — ADR 0122 §4:
  `_self_check` returns `(report, error)`, `FeatureBuildResult.self_check_error` is set, and the
  detail reads "(self-check FAILED: …)".
- ~~**G1.4** *(new, from the payload-cut session)* The `endpoints` list was never diff-scoped at
  any depth: 227/228 rows have an empty `handler_file`, so the substring filter matched every
  file — the graph genuinely lacks `file_path` on 291/292 Route nodes, so the projector is faithful
  and no projection rule can fix scoping; only table rendering (−79%) contains the bloat. The
  payload still carries unscoped endpoints.~~ **[CORRECTED 2026-09-13 — the
  original diagnosis was half right.** The graph does genuinely lack `file_path` on 291/292 Route
  nodes (that half stands, and no projection rule can recover the missing source location — the
  fix belongs in the `codebase-memory-mcp` indexer). But the "matched every file" bloat was not the
  indexer's fault: `CodebaseMap.get_relevant_endpoints`
  (`agent_core/context/codebase_map.py:98-105`) matched with `handler in f or f in handler`, and
  Python's `"" in f` is `True` for any non-empty `f` — so every endpoint with an empty
  `handler_file` false-matched every diff, regardless of relevance. **CLOSED 2026-09-13** — guarded
  the empty-handler case (`if handler and any(...)`), so unscoped endpoints are now correctly
  dropped from the diff-scoped payload instead of being force-included. Verified: a diff touching
  an unrelated file now returns 0 matched endpoints (previously would have returned all 228);
  `uv run pytest` 669 passed, 12 skipped, no regression. Recovering the *true* handler file per
  endpoint (the indexer half) remains open — that's a `codebase-memory-mcp` fix, out of scope here.
- **G1.5 — OPEN** The 400-edge cap is calibrated on this repo's 2,956-edge map; the session itself
  flags that a much larger repo will hit the cap on every run. `edges_omitted` keeps it honest,
  but prompt quality on big repos is unmeasured.
- **G1.6 — OPEN** *(observational)* `rules` / `synced_docs` / `session_digests` are **empty on this
  repo** — the doc half of the payload currently contributes nothing in practice; the doc-sync
  side of context sharing is untested against a repo that actually has them populated.

### W2. PR review (local `PRReviewAgent`; hosted Model B `impact-pr` / `impact-pr-publish`)
*Entry points: `cli/review.py`, `pipeline.py::run_model_b_pr_pipeline` (ADR 0064 gate)*

**What is shared:** diff + files + PR metadata → PU + CIA → report; hosted path adds tenant
artifact fetch (`prepare_tenant_artifacts`), GitHub App token exchange, human `pr_review` gate
before anything is posted.

**Verdict: GOOD (upgraded from adequate).** The payload-cut session fixed two model-routing bugs on
this workflow's paths — `agent-cli review`'s `change_impact` sub-agent and the hosted
`impact-pr`'s `product_understanding` sub-agent had each been running on the wrong model
(ADR 0069 classes); fixed at the caller, ADR 0005 untouched.

**Gaps (re-verified 2026-09-13):**
- ~~**G2.1** `PRReviewAgent._merge_recommendation` (`agents/pr_review.py:60`) classifies severity by
  **string-matching emoji/text** ("🔴 High", "breaking") in the LLM's markdown report. Brittle and
  silent-failing: reword the report and the recommendation degrades to "Review required" with no
  signal. The structured `blast_radius_score` already exists in context but is unused here.~~
  **CLOSED** — ADR 0122 §4: `_merge_recommendation` reads the deterministic
  `blast_radius_score.severity_label` via `_RECOMMENDATION_BY_LABEL`; the text match is only a
  fallback for an absent score.
- ~~**G2.2** PR review never runs Incident Learning — a PR touching previously-incident-prone files
  gets no incident citations, unlike `impact`/`correct`.~~ **CLOSED** — ADR 0122 §5: Incident
  Learning runs inside `PRReviewAgent.execute` between PU and CIA, filling CIA's existing
  `{{PAST_INCIDENTS}}` slot.

### W3. Incident learning (postmortem correlation)
*Entry point: runs inside `correct`, `impact`, `native`, `eval_harness`, `dossier`*

**What is shared:** reads postmortems from local `<repo>/incidents/*.md` (YAML frontmatter),
resolves files via frontmatter or fix-commit `git show`, correlates against modified/related
files, writes `past_incidents` with `matched_files` and blind-spot notes.

**Verdict (re-verified 2026-09-13): GOOD — upgraded from weakest link; both gaps below are now closed in code.**

**Gaps (closed):**
- ~~**G3.1** `query_observability` (A6: Azure Monitor, CloudWatch, GCP Errors, Supabase) is fully
  built and tested but has **zero production callers**. The push-alert → enrich → learn path is not
  connected; incidents enter only as hand-written markdown.~~
  **CLOSED 2026-09-13** — spec [phase-3/08](../constitution/specs/phase-3/08-postmortem-observability-enrichment/spec-plan.md)
  (unit A8, `built`, pytest 660) per [ADR 0124](../decisions/0124-a8-enriches-postmortems-in-place-it-does-not-wait-on-a2.md):
  a postmortem naming `observability_provider`/`observability_ref` frontmatter gets a bounded live
  enrichment pull (`incident_learning.py:141-152` — the production caller that was missing), with
  enrichment failures recorded as blind spots, never fatal. Deliberately does **not** wait on A2 —
  spec phase-3/03 live alert ingestion stays deferred.
- ~~**G3.2** Correlation is exact-path **or basename** matching (`incident_learning.py:100-103`).
  A renamed/moved file breaks the link. The dependency graph is not consulted.~~
  **CLOSED 2026-09-13** — spec [phase-3/09](../constitution/specs/phase-3/09-graph-assisted-incident-correlation/spec-plan.md)
  (unit A9, `built`, pytest 669) per [ADR 0125](../decisions/0125-incident-correlation-widens-to-one-hop-graph-adjacency-with-a-per-file-match-basis.md):
  matching widens to exact-path → basename → **one-hop graph adjacency**, with a per-file
  `match_basis` recorded (`incident_learning.py:125-133`) and a missing/edge-less map degrading
  the graph path without erroring (VD8). Additive only: the two original bases stay first, and
  `correct`'s "refuses to act when no incident matches" gate is untouched; verified against a
  fixture corpus in `tasks/02`.

### W4. Bug / code correction (`agent-cli correct`)
**What is shared:** full closed loop PU → Incident Learning → CIA → Code Correction; incident
JSON in the correction prompt; refuses to act when no incident matches (safety-first, by design);
`profile_command_uninvokable` distinguishes stale-repo-profile failures from test failures (D9/ADR 0098).

**Verdict: GOOD.** Correction quality was capped by postmortem coverage; enrichment (A8) and
graph-adjacency matching (ADR 0125) now widen what the corpus catches, without touching the
refusal gate.

### W5. Architecture compliance audit
*Entry point: `cli/audit.py`; deterministic pass `agent_core/audit.py` + `ArchitectureAuditAgent`*

**What is shared:** LLM sees only the capped, ranked keystone candidate list (file + degree) —
never the repo, map, or rules text (cost-bounded by construction, ADR 0006).

**Verdict: GOOD.** Grounding discipline is exemplary.
~~**Gap: G5.1** — `InfrastructureAgent.propose_change` / downstream agents don't consume the audit
narrative; it lands as an `audit_reports` row and stops (same dead-end pattern as W7).~~

**[CORRECTED 2026-09-12] G5.1 was false — the compliance audit does feed forward.**
`agent_core/sre_digest.py` reads the latest `kind="compliance"` `audit_reports` row into the SRE
`SignalBundle`; its module docstring says so in as many words (*"the latest architecture-compliance
`audit_reports` row (phase-4/01 — consumed, not re-run)"*), and
`monitoring_db.get_latest_audit_report(conn, kind="compliance")` at `sre_digest.py:132` is that read,
with an explicit absent-source note at `:138` when no audit has run. Not a dead end.

### W6. Infra drift audit (`InfraDigestAgent`)
**What is shared:** presence/absence drift lists only (never resource properties); deterministic
detection + LLM narration.

**Verdict: GOOD.** **Gap: G6.1** — same dead-end as G5.1; drift digest is not fed to DevOps/SRE
or feature planning.

### W7. Deployment / pipelines / reliability (Track C: Infrastructure, DevOps, SRE)
*Entry points: `cli/infra.py`; ADR 0061 seam; propose-only enforced (grep-tested)*

**What is shared:** structured read-only bundles — DevOps: `pipelines` + `pipeline_runs`;
Infrastructure: `infra_inventory`, `infra_drift`, change intent + IaC flag; SRE: combined
`sre_signal_bundle` (inventory, drift, recent runs, latest architecture audit, recent incidents).
Structured-only rule (no raw cloud JSON) held everywhere.

**Verdict: GOOD inputs, DISCONNECTED outputs.**
**Gaps:**
- ~~**G7.1** Agents run one-shot; each assembles its own bundle. SRE's reliability digest is written
  to `audit_reports` and reaches no other agent's context.~~
  **[CORRECTED 2026-09-12] Half false.** `agent_monitoring/api/_app.py:2407` attaches the latest
  repo-scoped `kind="reliability"` digest when a ratification gate opens on arc42 §11 (unit D4,
  [ADR 0073](../decisions/0073-release-evidence-attaches-to-a-ratification-gate-it-never-merges-into-the-sections-text.md)).
  It reaches **a human, at release sign-off** — which is where the product intends release evidence
  to land. The true gap is narrower and should be stated as such: *the reliability digest reaches no
  other **agent***. Whether one should is a design question (which agent, at what gate?), not a
  wiring omission — Mode A, not a code-lane fix.
- **G7.2** A deployment failure never writes back into the incident corpus — the only bridge to
  W3/W4 is a human writing a postmortem.

### W8. Onboarding (`RepoOnboarder.run`)
**What is shared:** clone → graph map (counts reported: files/edges/endpoints/entities) → docs
bridge → repo profile folder; step-level progress notifications with redacted errors.

**Verdict: GOOD.** No context-sharing gaps found (it *produces* the shared substrate).

### W9. Product import (multi-repo roster, unit D8/ADR 0095)
**What is shared:** in-memory map reuse (no second read), conflict-stopping block identity checks,
`UNKNOWN_CONSUMER_KEY` sentinel for unseen consumers, stateless + idempotent by design.

**Verdict: GOOD.** No gaps found.

### W10. Session digest (cross-run memory, D6/D5)
**What is shared:** deterministic render of persisted `ContextBus` snapshots into markdown with
`files:` frontmatter matching postmortem format (so the docs bridge indexes both identically);
`reviewed: false` until a human edits; 6-month expiry.

**Verdict: GOOD.**
~~**Gap: G10.1** — digests feed back only via `synced_docs`-style retrieval into PU; there is no
recall of *past digests about the same files* into Planning or Build prompts.~~

**[CORRECTED 2026-09-12] Mechanically false — the digests do flow.**
`product_understanding.py:377` loads `session_digests` into `ProductUnderstandingContext` via
`_load_session_digests`, and Planning and Build both carry that whole object into their prompts as
`{{PU_CONTEXT}}`. The path exists end to end.

What is true is narrower, and is an **observation, not a wiring gap**: the relevance filter is
`docs_bridge.docs_relevant_to_files`, so on the `plan-context` path — which calls PU with
`modified_files=args.files or []`, frequently empty — it has nothing to match against and yields
nothing; **and this repo has no `session-digests/` directory at all**, so the path has never run
against real data. Same root as G1.6. Fixing it means populating digests and testing against a repo
that has them, not adding a flow.

### W11. Dossier flow (`cli/dossier.py`)
**What is shared:** PU + Incident Learning run; `incident_records` cut into the dossier section;
`dossier_handoffs` → typed packet `repo_handoff` (ADR 0099 §3); admission check reads
`feature_spec_packet_id` before build (D11/ADR 0101).

**Verdict: GOOD** — the packet seam works as designed here.

### W12. Connector remediation / escalation (A5)
**What is shared:** curated knowledge base + cache + guarded model proposal; `provenance` field on
every answer (`knowledge_base` vs `model_proposal`); shared module edge with escalation
(`map/02`); fail-open documented.

**Verdict: GOOD.** No gaps found.

### W13. Guardrail policy approval (`cli/docs_ops.py`)
**What is shared:** `PolicyGuardrailCandidate` payload — self-contained for the approve handler
with no live ContextBus (phase-3/05 payload shape); ADR 0097 routed the write to the hosted repo
profile (legacy fields kept, unused, documented).

**Verdict: GOOD.** No gaps found.

---

## 2. Cross-cutting strengths (do not regress these)

1. Provenance everywhere: `metadata.produced_by` per field; packet `producer` triple (ADR 0099 §4).
2. Honesty signals: `edges_omitted`, `confidence_notes` blind spots, absent-source reporting in SRE.
3. Deterministic structure / LLM judgment split (`blast_radius_score`, keystone detection, drift check).
4. Structured-only cloud context (never raw API JSON) and propose-only Track C (grep-enforced).
5. Bounded prompts (ADR 0121 caps) with truncation made visible — and now actually enforced:
   the payload-cut session reduced the Change Impact prompt 78% with `blast_radius` verified
   unchanged.

## 2b. New cross-cutting finding from the payload-cut session

- **CX.1** ~~At the configured `max_tokens: 4000`, LLM calls hit `finish_reason: length` — GLM 5.3
  (a reasoning model) spent ~2,900 tokens reasoning and one run returned 4,000 tokens of reasoning
  with **empty content**.~~ **CLOSED** (ADR 0122): reproduced 3/3 on `change_impact` — every run
  returned an empty report, not intermittent — and the client now raises `LLMEmptyContentError`
  instead of silently continuing; Change Impact's ceiling rose to 12,000.
- **CX.2** The quality of the narrowed (one-hop, ≤400-edge) context is **not measured** — the
  session's own check was two diffs, one sample each: same severity verdict, same core findings,
  each variant surfacing one finding the other missed. ADR 0121 records this honestly rather than
  claiming evaluation. Any change that further cuts the payload should re-open this question.

## 3. Consolidated gap list

| ID | Workflow | Gap | Type |
|---|---|---|---|
| G1.1 | W1 Feature | ~~Planning never sees `past_incidents`~~ **CLOSED 2026-09-12** — Incident Learning runs on `plan`/`level-2`/`build`; `{{PAST_INCIDENTS}}` in the planning prompt's stable half ([ADR 0122](../decisions/0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md) §5) | missing context |
| G1.2 | W1 Feature | no Track C context in feature runs | missing context |
| G1.3 | W1 Feature | ~~self-check failure indistinguishable from "clean"~~ **CLOSED 2026-09-12** — `FeatureBuildResult.self_check_error` ([ADR 0122](../decisions/0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md) §4) | silent failure |
| G1.4 | W1 Feature | ~~`endpoints` payload never diff-scoped~~ **PARTLY CLOSED 2026-09-13** — the false-match bug (empty `handler_file` matched every diff) is fixed in `codebase_map.py::get_relevant_endpoints`; the indexer-side cause (Route nodes lack `file_path`) is a `codebase-memory-mcp` fix, stays open | payload quality |
| G1.5 | W1 Feature | 400-edge cap calibrated on a 2,956-edge map; big repos hit it every run | calibration |
| G1.6 | W1 Feature | `rules`/`synced_docs`/`session_digests` empty on this repo — doc context untested in practice | observation |
| G2.1 | W2 PR review | ~~emoji string-matching for merge recommendation~~ **CLOSED 2026-09-12** — reads `blast_radius_score.severity_label`, text match kept as fallback ([ADR 0122](../decisions/0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md) §4) | brittleness |
| G2.2 | W2 PR review | ~~no incident citations in PR review~~ **CLOSED 2026-09-12** — Incident Learning runs in `PRReviewAgent.execute` between PU and CIA; fills CIA's existing `{{PAST_INCIDENTS}}` slot ([ADR 0122](../decisions/0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md) §5) | missing context |
| G3.1 | W3 Incident | ~~`query_observability` built but unwired (no production caller)~~ **CLOSED 2026-09-13** — spec [phase-3/08](../constitution/specs/phase-3/08-postmortem-observability-enrichment/spec-plan.md) `built` (unit A8, pytest 660), [ADR 0124](../decisions/0124-a8-enriches-postmortems-in-place-it-does-not-wait-on-a2.md); enrichment call verified at `incident_learning.py:141-152`, failures degrade to blind spots | built-but-unwired → fixed |
| G3.2 | W3 Incident | ~~basename-only correlation; graph unused~~ **CLOSED 2026-09-13** — spec [phase-3/09](../constitution/specs/phase-3/09-graph-assisted-incident-correlation/spec-plan.md) `built` (unit A9, pytest 669), [ADR 0125](../decisions/0125-incident-correlation-widens-to-one-hop-graph-adjacency-with-a-per-file-match-basis.md); one-hop `graph_neighbor` match basis verified at `incident_learning.py:125-133`, additive over path/basename | weak logic → fixed |
| ~~G5.1~~ / ~~G6.1~~ | W5/W6 Audits | **G5.1 WITHDRAWN 2026-09-12 — it was false:** `sre_digest.py:132` reads the latest `kind="compliance"` row into the SRE bundle. **G6.1 NARROWED 2026-09-12 (A10 session) — "reaches nobody" was also false:** `agent-cli infra-audit --report-baseline` (built, D4) posts the drift narrative into arc42 §07 as the section's own `observed` text — a human ratifying §07 sees it. **A10 closed both G6.1 and the rest of this row as "no agent consumer, by design"** ([ADR 0123](../decisions/0123-no-agent-consumes-the-reliability-or-drift-digest-both-already-reach-a-human.md)) | closed |
| ~~G7.1~~ | W7 Track C | **NARROWED 2026-09-12 — "reaches nobody" was false:** it reaches a human at the arc42 §11 sign-off gate (`_app.py:2407`, unit D4). **CLOSED 2026-09-12 (A10 session)** — the agent-reuse half is decided "no agent," per [ADR 0123](../decisions/0123-no-agent-consumes-the-reliability-or-drift-digest-both-already-reach-a-human.md) | closed |
| G7.2 | W7 Track C | deployment failures never become incident records. **Deliberately split out of A10 2026-09-12** — named as unit **A11** ([roadmap/unit-catalog.md](../roadmap/unit-catalog.md)), not queued | missing write-back |
| ~~G10.1~~ | W10 Digests | **WITHDRAWN 2026-09-12 — mechanically false:** `product_understanding.py:377` loads `session_digests` and Planning/Build carry them in `{{PU_CONTEXT}}`. What remains is G1.6's observation — this repo has no `session-digests/` directory, so the path is untested with real data | observation |
| CX.1 | cross-cutting | ~~`finish_reason: length` at `max_tokens: 4000` returns empty content silently~~ **CLOSED 2026-09-12** — reproduced 3/3 on `change_impact` (not intermittent: *every* run returned an empty report); client now raises `LLMEmptyContentError`, class A′ ceiling → 12000 ([ADR 0122](../decisions/0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md)) | silent failure |
| CX.2 | cross-cutting | narrowed payload quality unmeasured (2 diffs, 1 sample each) | unverified |

## 4. Recommended implementation order (for the follow-up session)

1. ~~**G3.1 — wire `query_observability` into the incident path.**~~ **DONE 2026-09-13** —
   phase-3/08 `built` (A8, ADR 0124).
2. ~~**G3.2 — graph-assisted incident correlation.**~~ **DONE 2026-09-13** — phase-3/09 `built`
   (A9, ADR 0125).
3. **G1.1 — give Feature Planning `past_incidents`.** Run `IncidentLearningAgent` in
   `cmd_plan`/`cmd_plan_build` before Feature Planning and inject a summary slot in its prompt.
4. **G2.1 — use `blast_radius_score` in `PRReviewAgent._merge_recommendation`** instead of emoji
   string-matching (keep text match as fallback). Small, low-risk.
5. **G1.3 — surface self-check failure.** Set a status/detail marker on `FeatureBuildResult` when
   `_self_check` raises, instead of returning `""`.
6. **G7.1/G5.1/G6.1 — dead-ends.** Larger design work (who consumes SRE/audit digests?) — likely
   needs a Mode A decision before implementation (K1: new seams need an ADR).
7. **G7.2, G1.2, G2.2, G10.1 — larger scope**; queue behind 1–5, most also deserve a decision
   first (postmortem auto-drafting touches the "only humans ratify" rule — ADR 0035).

**Suggested lane:** items 1–5 are `/tech-change` Code-lane tasks (docs → code → docs each);
items 6–7 should start as Mode A decision sessions.

**Additions after the payload-cut session (2026-09-12):**
8. **CX.1 — measure and fix the `max_tokens`/reasoning-model silent empty-content failure.**
   The session flagged it as pre-existing and its own measurement follow-up; it silently degrades
   every workflow, so it is the cheapest high-leverage item after G3.1.
9. **CX.2 — run a controlled comparison of narrowed vs. full payload** (more diffs, both variants)
   before anyone makes further prompt-cutting changes — the current evidence is two one-off samples.
10. **G1.4 — decide whether `endpoints` scoping is fixable at the source** (Route-node `file_path`
    in the indexer) or whether unscoped endpoints should be dropped from the payload rather than
    carried; the session established no projection rule can fix it.
11. **G1.5 — recalibrate the 400-edge cap** against a larger repo (or make it map-size-aware)
    before onboarding a big customer repo.

**What the follow-up session did (2026-09-12, [ADR 0122](../decisions/0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md)):** items 3, 4, 5 and 8 are **done**
(G1.1, G2.1, G1.3, G2.2, CX.1), and items 6 and 7's G5.1/G7.1/G10.1 halves are **withdrawn or
narrowed** per the correction at the head of this file. **Item 1 (G3.1) and item 2 (G3.2) are the
top of the queue and both were deliberately not started** — G3.1 is a new seam bound by
[ADR 0068](../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)/[0072](../decisions/0072-a6-ships-no-inbound-receiver-the-first-alert-route-is-a2.md)
and needs Mode A; G3.2 widens which incidents `agent-cli correct` acts on, which changes the "refuses
to act when no incident matches" safety property, and this repo has no `incidents/` directory to
verify a widened match against. Items 9 (CX.2), 10 and 11 are untouched.

**Status as of 2026-09-13:** items 1 and 2 are **done** — Mode A ran (ADR 0124 for G3.1, ADR 0125
for G3.2) and both specs are `built` (phase-3/08, pytest 660; phase-3/09, pytest 669), verified in
source above. **G1.4's false-match half is also done** (2026-09-13, no ADR — bug fix, not a seam):
`agent_core/context/codebase_map.py::get_relevant_endpoints` now requires a non-empty `handler_file`
before matching, so an endpoint with an unknown handler is dropped from the diff-scoped payload
instead of false-matching every diff. Verified: an unrelated file now returns 0 matched endpoints
(previously all 228); `uv run pytest` 669 passed, 12 skipped, no regression. The indexer half
(recovering the true handler file for the 291/292 Route nodes missing `file_path`) is out of scope
for this repo and stays open. **The remaining queue, in order:**

1. **CX.2 — controlled payload-quality comparison** (more diffs, narrowed vs full) before any
   further prompt-cutting changes. Still just two one-off samples.
2. **G1.4 (indexer half only) — recover `file_path` on Route nodes** in `codebase-memory-mcp`
   itself; this repo's projector is faithful to what the graph gives it, so nothing more is
   fixable here.
3. **G1.5 — recalibrate the 400-edge cap** against a larger repo (or make it map-size-aware)
   before onboarding a big customer repo.
4. **G7.2 — deployment-failure → incident record:** unit **A11** in the catalog, deliberately
   **not queued**; its own Mode A (ratification design per ADR 0035) when evidence asks for it.
5. **G1.6 / G10.1 (merged observation) — exercise the doc half of the payload** on a repo with
   populated `rules`/`synced_docs`/`session_digests`; the flow exists end to end but has never run
   against real data.
