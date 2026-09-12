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
through rather than deleted, since this is a dated ledger. Everything else in this audit was
re-verified and stands. See [ADR 0122](../decisions/0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md)
for what the follow-up session actually did.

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

**Gaps:**
- **G1.1** Feature Planning consumes only `product_understanding` + `rules` + clarifying answers
  (`feature_planning.py::execute`) — it never runs Incident Learning and never sees
  `past_incidents`. A plan for code with a recent incident history is made blind to it.
- **G1.2** Infra/CI context (Track C fields) is never present in a feature-lifecycle run — a
  feature changing deployment config sees no drift/pipeline context.
- **G1.3** `feature_build._self_check` swallows a failed self-check: on exception it logs a
  warning and returns `""`, so `FeatureBuildResult.self_check_report` is empty and reads the same
  as "no findings". The failure is not distinguishable downstream.
- **G1.4** *(new, from the payload-cut session)* The `endpoints` list was never diff-scoped at any
  depth: 227/228 rows have an empty `handler_file`, so the substring filter matched every file —
  the graph genuinely lacks `file_path` on 291/292 Route nodes, so the projector is faithful and
  **no projection rule can fix scoping; only table rendering (−79%) contains the bloat**. The
  payload still carries unscoped endpoints.
- **G1.5** *(new)* The 400-edge cap is calibrated on this repo's 2,956-edge map; the session itself
  flags that a much larger repo will hit the cap on every run. `edges_omitted` keeps it honest,
  but prompt quality on big repos is unmeasured.
- **G1.6** *(new, observational)* `rules` / `synced_docs` / `session_digests` are **empty on this
  repo** — the doc half of the payload currently contributes nothing in practice; the doc-sync
  side of context sharing is untested against a repo that actually has them populated.

### W2. PR review (local `PRReviewAgent`; hosted Model B `impact-pr` / `impact-pr-publish`)
*Entry points: `cli/review.py`, `pipeline.py::run_model_b_pr_pipeline` (ADR 0064 gate)*

**What is shared:** diff + files + PR metadata → PU + CIA → report; hosted path adds tenant
artifact fetch (`prepare_tenant_artifacts`), GitHub App token exchange, human `pr_review` gate
before anything is posted.

**Verdict: ADEQUATE.** *(Update: the payload-cut session found and fixed two model-routing bugs on
this workflow's paths — `agent-cli review`'s `change_impact` sub-agent and the hosted
`impact-pr`'s `product_understanding` sub-agent had each been running on the wrong model
(ADR 0069 classes); fixed at the caller, ADR 0005 untouched. That resolves what would otherwise
have been a third gap here.)*

**Gaps:**
- **G2.1** `PRReviewAgent._merge_recommendation` (`agents/pr_review.py:60`) classifies severity by
  **string-matching emoji/text** ("🔴 High", "breaking") in the LLM's markdown report. Brittle and
  silent-failing: reword the report and the recommendation degrades to "Review required" with no
  signal. The structured `blast_radius_score` already exists in context but is unused here.
- **G2.2** PR review never runs Incident Learning — a PR touching previously-incident-prone files
  gets no incident citations, unlike `impact`/`correct`.

### W3. Incident learning (postmortem correlation)
*Entry point: runs inside `correct`, `impact`, `native`, `eval_harness`, `dossier`*

**What is shared:** reads postmortems from local `<repo>/incidents/*.md` (YAML frontmatter),
resolves files via frontmatter or fix-commit `git show`, correlates against modified/related
files, writes `past_incidents` with `matched_files` and blind-spot notes.

**Verdict: WEAK LINK — two gaps, both implementable.**

**Gaps:**
- **G3.1** `query_observability` (A6: Azure Monitor, CloudWatch, GCP Errors, Supabase) is fully
  built and tested but has **zero production callers** (grep: only `tests/agent_core/
  test_observability_readonly.py`). The push-alert → enrich → learn path is not connected;
  incidents enter only as hand-written markdown.
- **G3.2** Correlation is exact-path **or basename** matching (`incident_learning.py:100-103`).
  A renamed/moved file breaks the link. The dependency graph (`ProductRules` /
  `codebase-map.json` edges) is not consulted — a graph-neighborhood match would survive renames.
- (Context: spec phase-3/03 incident alert ingestion is deferred — consistent with G3.1's
  missing callers, but A6 enrichment could be wired independently.)

### W4. Bug / code correction (`agent-cli correct`)
**What is shared:** full closed loop PU → Incident Learning → CIA → Code Correction; incident
JSON in the correction prompt; refuses to act when no incident matches (safety-first, by design);
`profile_command_uninvokable` distinguishes stale-repo-profile failures from test failures (D9/ADR 0098).

**Verdict: GOOD but capped by postmortem coverage** (see G3.1/G3.2 — correction quality is
bounded by manually authored postmortems).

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

- **CX.1** At the configured `max_tokens: 4000`, LLM calls hit `finish_reason: length` — GLM 5.3
  (a reasoning model) spent ~2,900 tokens reasoning and one run returned 4,000 tokens of reasoning
  with **empty content**. Pre-existing (not caused by the payload cut), and the same silent-failure
  class as G1.3 and ADR 0119 §2's guard for class D. Every workflow that reads an agent's output
  (all of W1–W7, W11–W13) is exposed to this. Deserves its own measurement per the session.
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
| G1.4 | W1 Feature | `endpoints` payload never diff-scoped (Route nodes lack `file_path`); only table rendering contains it | payload quality |
| G1.5 | W1 Feature | 400-edge cap calibrated on a 2,956-edge map; big repos hit it every run | calibration |
| G1.6 | W1 Feature | `rules`/`synced_docs`/`session_digests` empty on this repo — doc context untested in practice | observation |
| G2.1 | W2 PR review | ~~emoji string-matching for merge recommendation~~ **CLOSED 2026-09-12** — reads `blast_radius_score.severity_label`, text match kept as fallback ([ADR 0122](../decisions/0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md) §4) | brittleness |
| G2.2 | W2 PR review | ~~no incident citations in PR review~~ **CLOSED 2026-09-12** — Incident Learning runs in `PRReviewAgent.execute` between PU and CIA; fills CIA's existing `{{PAST_INCIDENTS}}` slot ([ADR 0122](../decisions/0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md) §5) | missing context |
| G3.1 | W3 Incident | `query_observability` built but unwired (no production caller). **Mode A closed 2026-09-13** ([ADR 0124](../decisions/0124-a8-enriches-postmortems-in-place-it-does-not-wait-on-a2.md), spec [phase-3/08](../constitution/specs/phase-3/08-postmortem-observability-enrichment/spec-plan.md)) — postmortem-triggered bounded enrichment, not gated on A2; `tasks/01`–`02` written, Mode B not yet run. Row stays open until the code lands | built-but-unwired |
| G3.2 | W3 Incident | basename-only correlation; graph unused | weak logic |
| ~~G5.1~~ / ~~G6.1~~ | W5/W6 Audits | **G5.1 WITHDRAWN 2026-09-12 — it was false:** `sre_digest.py:132` reads the latest `kind="compliance"` row into the SRE bundle. **G6.1 NARROWED 2026-09-12 (A10 session) — "reaches nobody" was also false:** `agent-cli infra-audit --report-baseline` (built, D4) posts the drift narrative into arc42 §07 as the section's own `observed` text — a human ratifying §07 sees it. **A10 closed both G6.1 and the rest of this row as "no agent consumer, by design"** ([ADR 0123](../decisions/0123-no-agent-consumes-the-reliability-or-drift-digest-both-already-reach-a-human.md)) | closed |
| ~~G7.1~~ | W7 Track C | **NARROWED 2026-09-12 — "reaches nobody" was false:** it reaches a human at the arc42 §11 sign-off gate (`_app.py:2407`, unit D4). **CLOSED 2026-09-12 (A10 session)** — the agent-reuse half is decided "no agent," per [ADR 0123](../decisions/0123-no-agent-consumes-the-reliability-or-drift-digest-both-already-reach-a-human.md) | closed |
| G7.2 | W7 Track C | deployment failures never become incident records. **Deliberately split out of A10 2026-09-12** — named as unit **A11** ([roadmap/unit-catalog.md](../roadmap/unit-catalog.md)), not queued | missing write-back |
| ~~G10.1~~ | W10 Digests | **WITHDRAWN 2026-09-12 — mechanically false:** `product_understanding.py:377` loads `session_digests` and Planning/Build carry them in `{{PU_CONTEXT}}`. What remains is G1.6's observation — this repo has no `session-digests/` directory, so the path is untested with real data | observation |
| CX.1 | cross-cutting | ~~`finish_reason: length` at `max_tokens: 4000` returns empty content silently~~ **CLOSED 2026-09-12** — reproduced 3/3 on `change_impact` (not intermittent: *every* run returned an empty report); client now raises `LLMEmptyContentError`, class A′ ceiling → 12000 ([ADR 0122](../decisions/0122-a-truncated-empty-reply-raises-at-the-client-and-change-impacts-ceiling-rises-to-12000.md)) | silent failure |
| CX.2 | cross-cutting | narrowed payload quality unmeasured (2 diffs, 1 sample each) | unverified |

## 4. Recommended implementation order (for the follow-up session)

1. **G3.1 — wire `query_observability` into the incident path.** Plumbing exists and is
   fixture-tested; needs a caller (e.g. an enrichment step in `IncidentLearningAgent` or the
   alert-receive path per ADR 0068/0072's push-triggered, pull-enriched pattern — *no poller*).
   Highest value per unit of work.
2. **G3.2 — graph-assisted incident correlation.** In `incident_learning.py`, extend matching with
   graph-neighborhood lookup via `ProductRules`/`codebase-map.json` edges (files already loaded in
   PU). Keeps basename match as fallback.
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
