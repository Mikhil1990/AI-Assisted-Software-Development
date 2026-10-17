# 0048. Baseline section text is drafted by an input-gated LLM pass in the runtime

**Status:** Accepted — extended by [ADR 0236](0236-a-brain-claim-is-checked-by-code-for-names-and-by-ai-citing-repo-docs-lines-for-where-and-how-flagged-signatures-return-on-the-next-understanding-run.md) §4 (2026-09-30: a signer's keep-as-a-plan or remove on a flagged claim is the one human edit of section text, applied through the change-list applier) **Changed 2026-10-18 (owner review):** §1's "never hosted-side" no longer holds: [ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) runs drafting on our servers. The input-gate and anchored-change-list rules stand.
**Date:** 2026-08-29
**Amends:** [ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
§3 — its assumption that "the drafting agents already produce prose" is false; this ADR names the
mechanism that produces it.
**Builds on:** [ADR 0006](0006-deterministic-scoring-split-from-llm-narrative.md) (narrative is the
LLM's job; deterministic scoring is not), [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md)
(derivation runs in the runtime, the backend receives and stores),
[ADR 0044](0044-native-skill-runs-report-through-an-authenticated-ingest-endpoint.md) (the
PAT-authenticated, fail-open ingest shape).
**Scopes:** unit **D1** / spec [phase-d/10](../constitution/specs/phase-d/10-baseline-object-and-section-entity/spec-plan.md)
— `tasks/03` (new) and the step-6 callers in `tasks/01`/`tasks/02`.

## Context

Unit D1's `tasks/01` steps 1–5 shipped 2026-08-29: the `baseline_sections` table (Alembic `0017`),
the normalized-text content-hash rule, the store functions, `POST /api/baseline/sections`, and
`agent-cli report-baseline`. All verified. **They have no caller** — and the reason surfaced only at
implementation time:

> The spec's *Existing System Fit* and `tasks/01` step 6 both state "Product Understanding drafts
> sections 01/03/12". It does not. `ProductUnderstandingAgent.execute` builds a structured
> `ProductUnderstandingContext` (edges, endpoints, entities, product rules, a deterministic
> blast-radius score) with **no LLM call and no prose**. Change Impact emits one free-form narrative
> `report`; Incident Learning emits `IncidentRecord` objects; Feature Build emits a patch plus a test
> run. **Nothing in the codebase produces text keyed to an arc42 section.**

So `baseline_sections.text` — a built column with a working ingest path — has no producer. ADR 0047
closed the *what is stored* and *when does a version bump* questions; it left *what writes the text*
resting on a premise that turned out to be wrong. This ADR answers it.

A second finding from the same review, recorded here because it is adjacent and currently unowned:
**the hosted onboarding path (`RepoOnboarder.run`) makes no LLM call at all.** It clones, generates
the codebase map (deterministic), and *checks* for a `product-rules.md` — writing one only if the org
supplied an override. The LLM-backed product-constitution generator (`generate_product_constitution`)
lives in `scripts/bootstrap_repo.py`, the Phase 0 guinea-pig pipeline, and is **not wired into hosted
onboarding**. A real customer org that onboards today gets a deterministic map and nothing generated.
See *Consequences* for what this ADR does about it and what it leaves open.

## Decision

### 1. Baseline section prose is drafted by an LLM, in the execution runtime

Each covered arc42 section (01, 03, 12 at onboarding; 11, 10 on the first dossier/PR run) has its
text produced by an **LLM drafting pass** that runs inside `agent-cli`, never hosted-side (ADR 0015).
This is consistent with [ADR 0006](0006-deterministic-scoring-split-from-llm-narrative.md): narrative
prose is exactly what the LLM is for; the deterministic half (the version-bump decision) stays a
content hash and is unchanged by this ADR.

The backend's role is unchanged: `POST /api/baseline/sections` receives finished prose and stores it.
It does not draft, and it does not judge materiality.

### 2. The drafting pass is *input-gated* — identical inputs cost no LLM call and bump no version

The churn risk is real and was named in [ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
§2 ("every re-derivation bumps the version" → "every re-index staled every ratification" → rejected).
An LLM writing free prose on every onboard/re-index would walk straight into it. The gate:

1. **A deterministic input document per section.** `assemble_input_document(section, …)` builds a
   structured dict — canonical-JSON-serialised — from the artifacts the drafting agents already
   produce:

   | Section | Input document is assembled from |
   |---|---|
   | 01 Introduction & Goals | `product-rules.md` (Product Overview + guardrails), repo `README`, codebase-map entity/endpoint counts |
   | 03 Context & Scope | codebase-map external endpoints, entities, dependency list, synced-doc titles |
   | 12 Glossary | codebase-map entity names + their files |
   | 11 Risks & Technical Debt | Change Impact `report` + `blast_radius_score`, Incident Learning `IncidentRecord[]` + blind spots |
   | 10 Quality Requirements | Feature Build test-run evidence (command, pass/fail, output summary) |

2. **An input digest.** `input_digest = "sha256:" + sha256(canonical_json(input_document) + "\n" +
   prompt_version)`. `prompt_version` is a version string in the section's prompt template — bumping
   a prompt is a deliberate re-derivation of every section that uses it.

3. **The gate, two layers:**
   - *Correctness (backend).* `upsert_baseline_section` gains a nullable `input_digest` column. On
     ingest: an existing row whose stored `input_digest` **equals** the incoming one is a **no-op**
     — the row is returned untouched, no version bump, regardless of the submitted text bytes. Only
     when the digest differs (or either side is null) does the existing content-hash rule from
     ADR 0047 §2 decide whether `version` increments.
   - *Cost (runtime).* Before drafting, `agent-cli report-baseline` calls
     `GET /api/baseline/sections/digest` for that section. If the stored digest matches the
     locally-computed one, **the LLM pass is skipped entirely.** If the GET fails, the runtime
     proceeds to draft (fail-open) and the backend's correctness layer still prevents churn.

A re-onboard of an unchanged repo therefore makes zero LLM calls for the baseline and bumps no
version. A real change to the code moves the input document, which re-drafts the section, which — if
the prose actually changed — bumps the version by the ADR 0047 §2 rule.

### 3. The drafter is a thin `agent_core` helper, not a seventh SDLC agent

`agent_core/baseline_deriver.py` — a `BaselineDeriver` that takes an `LLMClient` and, per section,
turns an input document into arc42 prose using a prompt template under
`agent_core/prompts/baseline/<section>/{system,user}.md`. Model and provider resolve through the
existing per-agent config seam (`load_config(repo_root, agent="baseline_deriver")`), so the
`LLMClient` protocol (`agent_core/models/client.py`) is the only coupling — no agent may assume a
concrete client.

It is **not** registered in the agent catalog, has **no** capability card (phase-d/02), and is
**not** a step in the six-agent loop: it does not take a diff and propose a change. It is a
derivation utility that consumes the loop agents' outputs. The catalog stays at six.

### 4. Onboarding legitimately requires an LLM; the derive step hard-fails without one

Sections 01/03/12 are derived during `agent-cli onboard-repo`. `cmd_onboard_repo` gains an LLM config
load; if no credentials are configured, **onboarding fails** (exit 1), the same way `cmd_open_dossier`
already fails when section 11 has no model. This is a deliberate change to a path that is
LLM-free today: hosted onboarding is *expected* to run a good model for real derivation work, and a
silent skip that leaves a "successful" onboarding with an empty baseline is the worse outcome. The
onboarding-state checklist surfaces the failure on the `product_rules` / new `baseline` step.

ADR 0047 §4's coverage table is unchanged: 01/03/12 at onboarding, 11/10 on the first dossier/PR run.

## Rejected alternatives

- **Deterministic template-fill, no LLM.** Assemble every section by string template from the
  structured artifacts. Perfectly hash-stable, nothing on the LLM trust path. Rejected: sections 01
  and 03 ("Introduction & Goals", "Context & Scope") read as mechanical field dumps, not architecture
  prose — the baseline is meant to be something a persona reads and signs, and
  [spec-ontology.md](../vision/spec-ontology.md) is explicit that "agents draft". Kept as the
  fallback if input-gating proves insufficient; sections 11/10/12 are close to deterministic already
  and a later unit may split them off.
- **Plain LLM pass every derivation, no gate.** Simplest wiring. Rejected — it is exactly the "queue
  that only fills" outcome ADR 0047 §2 rejected: LLM output varies run-to-run, so every re-index
  bumps every version and D3 would later see the whole baseline as perpetually stale.
- **A seventh SDLC agent with a capability card.** Rejected as ceremony out of proportion to the job
  (§3) — the six-agent loop is deliberately closed, and this thing is not a loop stage.
- **Extend `ProductUnderstandingAgent` with an LLM prose mode.** Rejected: it is deterministic and
  no-LLM today, a property worth keeping, and it does not run for sections 11/10 at all — the
  mechanism would fragment across three agents instead of living in one helper.
- **Fold the whole drafter into a new unit that phase-d/10 depends on.** Rejected: the schema, ingest
  and CLI half of D1 is already built and verified; finishing it in the same spec keeps D1 one
  coherent unit rather than leaving built infrastructure stranded behind a new Mode A close-out.
- **Onboarding fail-open (skip derivation when no model).** Rejected (§4) — a "successful" onboard
  with a silently empty baseline is a confusing state, and "partial" would then mean two different
  things (no agent for a section vs. no model configured).

## Consequences

- **Unit D1 is buildable again.** `tasks/03` (the `BaselineDeriver`, the prompt templates, the
  `input_digest` column + migration, the digest GET endpoint, the runtime gate) is written against
  this ADR; `tasks/01` step 6 and `tasks/02` step 6 become the callers.
- **A new migration** (next free revision after `0017`, verify at task start) adds
  `baseline_sections.input_digest` (nullable text). Additive, no backfill — a null digest means
  "derived before gating existed" and falls through to the content-hash rule.
- **A new read endpoint** `GET /api/baseline/sections/digest` (PAT auth), and `report-baseline` gains
  a pre-draft digest check. `upsert_baseline_section` gains an `input_digest` parameter and the
  short-circuit.
- **`agent-cli onboard-repo` now requires LLM credentials.** Recorded in the onboarding docs and the
  checklist; standalone CLI use without `--org-id` still skips persistence, but the derive step
  itself is not org-gated and will fail without a model. This is a behaviour change to a previously
  deterministic path.
- **Hosted onboarding's missing LLM steps are now a named gap.** This ADR wires the *baseline*
  derivation into onboarding. It does **not** wire `generate_product_constitution` (LLM
  product-constitution generation) out of the Phase 0 script and into `RepoOnboarder` — that stays a
  recorded gap in [status/not-built.md](../status/not-built.md) for a follow-on unit, along with any
  other LLM-backed derivation hosted onboarding should perform (glossary enrichment, section 02/04
  drafts once those agents exist).
- **`observed` vs `ratified` is untouched.** The drafter only ever produces `observed` text; the
  ratification path (ADR 0047 §5, `tasks/02`) is the only writer of `ratified`.
- **D3 (staleness) still inherits its trigger from ADR 0047**, not this ADR — a `version` past a
  `ratified_against_version`. Input-gating just makes that trigger fire on real change instead of on
  every re-index.
- **[spec-ontology.md](../vision/spec-ontology.md) § Section ownership** — the "Drafting agent"
  column for 01/03/11/10/12 now means "via the `BaselineDeriver`, from that agent's output", not
  "that agent emits the section". A note is added.
