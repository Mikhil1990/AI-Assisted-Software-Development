# Session brief — context sharing between agents: wiring, silent failures, and three wrong premises

**Companion to** [`context-sharing-audit-2026-09-12.md`](context-sharing-audit-2026-09-12.md) (the
audit; read §1 W1–W4, §2b, §3 and §4 before anything) and
[ADR 0121](../decisions/0121-the-prompt-payload-is-the-one-hop-neighbourhood-the-blast-radius-score-stays-two-hop.md)
(the payload-cut + routing session of 2026-09-12).

Code lane: `/tech-change`, docs → code → docs. Stream: `agent-context`.
Baseline: **653 passed, 12 skipped**. Nothing in the tree is committed.

This session is about **how context actually flows between the agents** — what one agent computes and
the next never sees, and where a failure to produce context is indistinguishable from "nothing to
report". It is not about prompt size; that was the last session.

---

## 0. Read this first — three of the audit's premises are wrong

The audit was written before the payload-cut session and revised after it. I re-checked its claims
against the code on 2026-09-12. Most hold. **Three do not, and two of them would have you "fix"
something that already works.** Do not act on the audit's wording for these:

| Audit says | Actually |
|---|---|
| **G5.1** — the architecture-audit narrative "lands as an `audit_reports` row and stops" | **False.** `agent_core/sre_digest.py` reads the latest `kind="compliance"` row into the SRE `SignalBundle` — its own module docstring says *"consumed, not re-run"*, and `db_sqlite.py:1270` / `db_postgres.py:1228` are that read. The compliance audit **does** feed forward. |
| **G7.1** — the SRE reliability digest "reaches no other agent's context" / "reaches nobody" | **Half false.** `agent_monitoring/api/_app.py:2407` attaches the latest repo-scoped `kind="reliability"` digest when a gate opens on arc42 §11 (unit D4, [ADR 0073](../decisions/0073-release-evidence-attaches-to-a-ratification-gate-it-never-merges-into-the-sections-text.md)). It reaches **a human at release sign-off**. The true, narrower gap is that it reaches no other *agent*. |
| **G10.1** — "no recall of past digests into Planning or Build prompts" | **Mechanically false.** `product_understanding.py:377` loads `session_digests` into `ProductUnderstandingContext`, and Planning/Build carry that whole object in `{{PU_CONTEXT}}`. The digests **do** flow. What is true: `docs_relevant_to_files(repo, set())` returns `set()`, so on the `plan-context` path — which calls PU with `modified_files=args.files or []`, often empty — the filter yields nothing; and this repo has **no `session-digests/` directory at all**, so the path has never run with real data. |

**So the real chain is `compliance audit → SRE bundle → reliability digest → §11 sign-off gate`, and
the dead-end claim in the audit is about agent-to-agent reuse specifically.** Correct these three
entries in the audit file as part of this session's close-out — an audit that overstates a gap sends
the session after this one down the same hole.

**Verified TRUE, do not re-derive:**

- **G3.1** — `query_observability` has **zero production callers**. Every hit outside
  `tests/agent_core/test_observability_readonly.py` is the package's own definition, `__init__`
  re-export, or a comment. The A6 family is built, tested, and unwired.
- **G1.1** — `past_incidents` and `IncidentLearning` appear **nowhere** in
  `agent_core/agents/feature_planning.py` or `agent_core/cli/plan_build.py`. Feature Planning is blind
  to incident history.
- **G2.2** — same for `agent_core/agents/pr_review.py` and `agent_core/cli/review.py`. PR review cites
  no incidents.
- **G3.2** — `incident_learning.py:100–103` is exactly `f in candidate_files or Path(f).name in
  candidate_basenames`. Exact path or basename, no graph.
- **G1.3** — `feature_build.py::_self_check` catches `Exception`, logs a warning, returns `""`.
  Indistinguishable from a clean self-check.
- **G2.1** — `pr_review.py::_merge_recommendation` string-matches `"🔴 High"`, `"breaking"`,
  `"🟡 Medium"`, `"🟢 Low"` in the LLM's markdown.

---

## 1. What the last session established — do not re-derive any of this

- **Change Impact's prompt was cut 78%** (153,805 → 33,999 tokens); the PU block −89%. The payload is
  now the **one-hop** neighbourhood, nearest-first, capped at `PAYLOAD_EDGE_LIMIT = 400`
  (`agent_core/agents/product_understanding.py`), rendered by
  `ProductUnderstandingContext.render_for_prompt()` (edges + endpoints as tab-separated tables).
- **`blast_radius` did not move** and must not. It is still the depth-2 walk, verified byte-identical
  on five diff shapes (220, 267, 262, 105, 274). It feeds
  `--require-patch-approval-if-blast-radius-exceeds` (`cli/correct.py:84–91`),
  `derive_impact_from_blast_radius` → RICE (`agent_monitoring/feature_score.py:125`), and the dossier
  payloads (`cli/dossier.py`). **Changing it changes product behaviour, not just cost.**
- **`edges_omitted`** is a new `ProductUnderstandingContext` field; `render_for_prompt` says in the
  section header when the list is truncated. Anything you add to the payload should keep that honesty
  property.
- **Model routing is now resolved at the caller, per agent key** (ADR 0121 §4). `PRReviewAgent`,
  `run_change_impact_pipeline` and `FeatureBuildAgent` take optional per-sub-agent clients;
  `cli/review.py`, `cli/plan_build.py` and `pipeline.py` resolve them.
  **[ADR 0005](../decisions/0005-llmclient-protocol-as-model-agnostic-seam.md) is intact: no agent
  reaches for config.** If you wire a new agent into an existing flow, resolve its client the same
  way — at the caller, with `load_config(repo_root, agent="<key>")`.
- **`pr_review` is not a workload** and has no class row; it makes no model call of its own.
- **Caching cannot help `change_impact`** — settled three times (ADR 0117 §4, ADR 0120 §3, ADR 0121).
  Do not reopen ordering or caching for it.
- **Never transcribe a model slug.** `GET /v1/models` with the configured key is the instrument; four
  briefed slugs across four sessions have been wrong.

---

## 2. Objective 1 — CX.1, the silent empty-content failure (do this first)

**The finding, measured last session and not acted on:** at Change Impact's configured
`max_tokens: 4000`, *both* a 153k-token and a 34k-token prompt returned `finish_reason: "length"`.
GLM 5.3 Flash is a reasoning model and spent ~2,900 completion tokens on `reasoning_content`; **one
run returned 4,000 completion tokens and an empty `content` string.**

This is the same class of failure as ADR 0119 §2's class-D guard and as G1.3. It is cross-cutting:
every workflow that reads an agent's narrative (W1–W7, W11–W13) can receive `""` and treat it as
"nothing to report".

**Steps:**

1. **Measure before deciding.** Across the live agent keys, record `finish_reason`,
   `completion_tokens`, `completion_tokens_details.reasoning_tokens` and `len(content)` on real
   prompts. Establish how often content comes back empty and at what ceiling it stops. A single
   sample is not evidence — the last session's one empty response did not reproduce on the retry.
2. **Decide where the guard belongs.** The candidates are `UnifiedLLMClient` (one place, every
   caller inherits it — but it is the ADR 0005 seam, so it needs an ADR) versus per-agent parsing.
   **Raise this; do not pick it silently.** A client that raises on `finish_reason == "length"` with
   empty content changes failure behaviour for twenty call sites at once.
3. **Check `max_tokens` per class against measured output.** ADR 0119 §2 established the principle
   that a ceiling is *insurance, not spend* — output is billed on tokens emitted, so raising a
   ceiling that is never reached costs nothing. Apply the same arithmetic here rather than guessing.

**Hazard:** `LLMUsage` already carries `cached_input_tokens` (ADR 0117 §5) and deliberately does not
persist it. If you add a reasoning-token or truncation field, the same argument applies — a bus field
plus a `runs` column plus a migration mirrored across both backends (ADR 0007) for a number nothing
reads. Say so rather than adding it by reflex.

---

## 3. Objective 2 — the two silent failures that need no new seam

**G1.3 — `feature_build._self_check` swallows its own failure.** On exception it logs a warning and
returns `""`, so `FeatureBuildResult.self_check_report` is empty and reads exactly like "self-check
found nothing". Give the failure a distinguishable marker on `FeatureBuildResult`. Note that
`self_check_report` is already a field on the result model — check `map/04-data-contracts.md`'s rule
that **new fields must have a default and an existing field must never become required**.

**G2.1 — `PRReviewAgent._merge_recommendation` classifies by string-matching emoji** in the LLM's
markdown. Reword the report and the merge recommendation silently degrades to "Review required".
`context.product_understanding.blast_radius_score` carries `severity_label` and `blast_radius` as
structured data and is already on the bus at that point. Use it; keep the text match as a fallback so
an absent score does not become a hard failure.

**Both of these are pure wiring fixes with no new seam. Do them, and say plainly in the log what the
new behaviour is on each branch.**

---

## 4. Objective 3 — the real information-flow gap: Planning and PR review are blind to incidents

**G1.1 and G2.2 are the same bug in two places.** `IncidentLearningAgent` is already run by `impact`,
`correct`, `native`, `eval_harness` and `dossier`. It is **not** run by `plan` / `plan_build` or by
`review`. So a feature plan for code with a live incident history, and a PR review of a
previously-incident-prone file, are both made blind to it — while the identical diff through
`agent-cli impact` gets the citations.

**Steps:**

1. Run `IncidentLearningAgent` on those two paths, at the caller, before the consuming agent —
   the same shape as the model-routing fix in ADR 0121 §4. `IncidentLearningAgent()` takes no client
   (it is deterministic), so this adds no routing decision.
2. `feature_planning.DEFAULT_USER_TEMPLATE` needs an incident slot. **Put it where ADR 0117 §3 says**
   — stable content first, volatile last. That template was deliberately reordered to
   `product rules → PU context → feature request → clarifying answers` so that each clarifying round
   reuses the previous round's cached prefix, and `feature_planning` is class A on DeepSeek where
   caching genuinely fires (measured 96%). **Incidents are fixed for the feature, so they belong in
   the stable half — ahead of the feature request, not appended at the end.** Getting this backwards
   silently destroys a real cache hit.
3. For PR review, decide whether incidents go into the CIA prompt (which already has a
   `{{PAST_INCIDENTS}}` slot) or only into the formatted report. The slot already exists and is filled
   with `"(none)"` today on this path — prefer the existing seam.

**Hazard:** `effective_prompt_hash` moves for `feature_planning` (ADR 0046 §3). Expected; say so. Do
**not** touch `agent_core/prompts/baseline/*/system.md` — its `<!-- prompt_version: N -->` marker
feeds `input_digest` and bumping it forces re-derivation and **human re-ratification of every baseline
section**. Cost lands on people, not tokens.

---

## 5. Objective 4 — G3.2, graph-assisted incident correlation (if room remains)

Correlation is exact-path or basename only, so a renamed or moved file silently breaks the link to its
own postmortem. The dependency graph is already loaded in the same run — `CodebaseMap` with the new
`get_relevant_edges(files, nearest=, limit=)` signature — so a graph-neighbourhood match is available
without a second index.

**Keep basename matching as a fallback, and keep the blind-spot note honest:** `IncidentRecord` already
carries `matched_files`, and `_compute_blast_radius_score` already emits a confidence note when the
graph has no edges for a file. A graph-assisted match that cannot say *how* it matched is worse than
the exact match it replaces. Consider recording the match basis per record.

**This one changes which incidents a correction agent acts on, so it is behaviour, not plumbing.**
If the match widens, `agent-cli correct`'s "refuses to act when no incident matches" safety property
(W4) starts firing on different inputs. Raise that before landing it.

---

## 6. Explicitly NOT this session

- **G3.1 — wiring `query_observability`.** It is the audit's #1 by value, and it is a **new seam**:
  an enrichment call into the incident path. K1 says a seam requires an ADR, and
  [ADR 0068](../decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
  binds it — **push-triggered, pull-enriched, and nothing here may run a periodic poller**.
  [ADR 0072](../decisions/0072-a6-ships-no-inbound-receiver-the-first-alert-route-is-a2.md) says A6
  ships no inbound receiver and the first alert route is A2's. **Start it as a Mode A decision
  session, not here.**
- **G7.1 / G5.1 / G6.1 dead-ends** — see §0; two of the three are not what the audit says they are.
  Once corrected, whatever remains is a design question ("which agent should consume a reliability
  digest, and at what gate?") and deserves Mode A.
- **G7.2** — deployment failures becoming incident records. Auto-drafting a postmortem touches
  [ADR 0035](../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)'s
  "only human decisions ratify". Decision first.
- **G1.5 — recalibrating the 400-edge cap.** Needs a repo an order of magnitude larger than this one
  to calibrate against. Do not retune it on this repo's 2,956-edge map.
- **CX.2 — a controlled narrowed-vs-full payload comparison.** Worth doing, but it is a measurement
  session, not a correction session. If you touch the payload again, do it first.
- Re-opening prompt ordering or caching for `change_impact`; any shared or padded prefix block
  (ADR 0120 §1 closed it with arithmetic); moving `packet_shape_review.SHAPE_REVIEW_MODEL` /
  `skill_compiler.SKILL_COMPILE_MODEL` onto config (ADR 0116 §Consequences — a knowing exception with
  its own future ADR).

---

## 7. Hazards that apply to the whole session

- **`blast_radius` is load-bearing** — see §1. If anything you do changes it, name every downstream
  number that moves and why it is worth it.
- **Both storage backends or neither** ([ADR 0007](../decisions/0007-storage-backend-router.md)).
  A store function added to `db_sqlite.py` and not `db_postgres.py` passes the suite and breaks in
  production.
- **`agent_monitoring/history.py`** ([ADR 0009](../decisions/0009-jsonl-as-source-of-truth-audit-log.md)):
  the JSONL write must succeed; a DB failure is logged and swallowed. Do not invert that.
- **No agent logic may assume the `claude` CLI is present.** Provider choice stays config-only.
- **Do not run `index_repository` from the CLI** while a session is live (N2) — MCP tool only.
  `auto_index` is false and stays false.
- **Check the suite for what you are about to change** before changing it:
  `uv run pytest -k "incident or self_check or review or merge"` so you know which failures are yours.

---

## 8. Close-out

`uv sync --extra dev --extra monitoring && uv run pytest`, reported against **653 passed, 12 skipped**.
**One** dated entry in `docs/status/agent-context.md` — not two, not `direction-wedge.md`. An ADR for
each decision raised (§2 step 2 and §5 are both seam-shaped; expect at least one). Correct the three
wrong entries in the audit file (§0) and mark them corrected with the date. Update `map/` only if a
surface, contract, module edge or env var actually moved. Regenerate with
`uv run python scripts/spec_status_rollup.py --write` — `--check` alone does not write.

Don't add tests (K7), don't commit or push (K8), don't branch (N18). **State plainly anything you
could not verify** — and if you wire an agent into a flow without running that flow end to end, say
so, the way ADR 0121 says the three rewired entry points were verified by resolution and not by
execution.
