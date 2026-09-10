# 0112. Agent skills are compiled from the experience of completed work: one digest and one wiki per product, one gated skill per agent, and a compiled skill is never signed

**Status:** Accepted
**Date:** 2026-09-10
**Builds on:** [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
(only a human decision ratifies; agent-derived material is `observed` and can never be stale — this
is what makes a compiled skill unsignable), [ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
(the input-gated LLM drafting pass, run in the runtime, gated on an input digest),
[ADR 0049](0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md)
(the session digest, bound 1:1 to a dossier and written at dossier close — **this ADR does not build a
second one, it promotes that one**), [ADR 0067](0067-each-team-is-its-own-org-there-are-no-sub-orgs.md)
(`org_id ≡ tenant_id`; there is no third scope for a product artefact),
[ADR 0083](0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md)
(the bounded class-C pass shape, built as `agent_core/packet_shape_review.py`),
[ADR 0096](0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md)
(a hosted document materialized into the working tree and never committed — the packaging shape §6
reuses verbatim), [ADR 0102](0102-decision-verbs-expand-recycle-regenerates-from-the-reason-and-value-is-advisory-rice.md)
(the decision verb table that makes "a completed execution" precise),
[ADR 0104](0104-work-is-a-human-written-request-with-a-kind-label-and-the-level-1-gate-is-its-single-intake-decision.md)
(`dossiers.work_kind` — **the work-type taxonomy this ADR fires on; no second taxonomy is minted**),
[ADR 0105](0105-no-refactor-cleaner-and-no-doc-updater-agent-the-functions-are-already-placed.md)
(the standing refusal to make a drafting helper into an agent).
**Supersedes nothing.** It schedules, as a build, what
[future-activities.md](../vision/future-activities.md) §B2 recorded as vision on 2026-09-04.
**Scopes:** unit **D18**; spec [phase-d/27](../constitution/specs/phase-d/27-skills-compiled-from-completed-work/spec-plan.md).

## Context

On 2026-09-04 we adopted WikiSkill (raw digest → curated how-to wiki → gated skills the agent actually
loads) as the storage method for **one** of the three knowledge piles — the product constitution and
skills. That split is settled and is not reopened here:

| Pile | Method | Why not WikiSkill |
|---|---|---|
| **Brain** — ratifiable arc42 pages + a thin typed link map, product-scoped ([ADR 0092](0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md)) | signed pages | A human signature needs a stable object to sign ([ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)); a continuously recompiled page cannot carry one |
| **Constitution + skills** | **WikiSkill** — this unit | — |
| **Code** — the codebase-memory graph | the existing index | Already precise; a prose layer over it is the redundancy the AGENTS.md evidence measures as harmful |

**The gap.** We have the skill files — nine `claude_plugin/skills/*/SKILL.md` — and none of the
experience. Nothing feeds a completed piece of work back into what an agent loads next time. The
paper's measured gain comes from *experience → distilled procedure*, not from the existence of skill
files, so today we have the container and not the content.

**What already exists, and is the reason this unit is small.** Three mechanisms landed for other
reasons and together constitute the raw layer:

- **[ADR 0049](0049-session-context-memory-binds-to-the-feature-dossier-with-a-two-stage-digest.md)**
  binds a `session` 1:1 to a Feature Dossier, and writes its digest **at dossier close** — Stage 1
  deterministic and synchronous, Stage 2 an input-gated LLM job in the runtime. That is already a
  per-completed-execution record written at exactly the trigger this unit needs.
- **`approvals.decision`** ([migration 0045](../../agent_monitoring/migrations/versions/0045_approval_decision.py),
  ADR 0102 §1) records the verb a reviewer actually invoked — `approve`,
  `approve_with_conditions`, `reject`, `kill`, `hold`, `recycle` — with a mandatory reason on
  `reject`/`kill`/`recycle`. The refusals are already rows.
- **`runs.dossier_id` / `runs.packet_id`** ([migration 0048](../../agent_monitoring/migrations/versions/0048_run_provenance.py),
  ADR 0107) join every run to the work request it was admitted against, and D8's callback benchmark
  already classifies predicted-vs-actual drift at the same close.

So the evidence is present and joinable. What is absent is everything above it: nothing distils it,
nothing curates it, and nothing reaches a context window.

## Decision

### 1. Three layers, and only the third is per agent

**Digest (raw) — one per product. Wiki (curated) — one per product. Skill (gated) — one per agent.**

Evidence is cross-agent by nature: a rejection during a Code Correction run is a fact about Feature
Planning too. Per-agent digests would record that fact twice and let the two copies disagree, and
per-agent wikis are precisely the redundancy the AGENTS.md research measured as harmful — generated
context files showed **no significant task-success gain at >20% inference cost**, and the mechanism
identified was redundancy with material the agent could already reach.

**The agent is the gate, not a separate wiki.** The skill layer is the only one of the three that ever
enters a context window, so it is the only one worth splitting. Each agent's skill is a distinct
*compiled view* of the one product wiki — a projection, never a fork.

### 2. There is no second digest: the session digest is promoted

`sessions` + the ADR 0049 digest **is** the raw layer. This unit does not create a parallel record
type, and it explicitly does **not** mint a seventh packet type — the six are frozen (ADR 0099 §3),
and phase-d/23 already refused a seventh for the work kind on the same grounds.

What the digest gains is the **outcome half** it never carried, all of it derived from rows that exist:
the work kind, the terminal decision verb and its reason, every `recycle` reason in order, the
conditions attached by `approve_with_conditions`, and the drift classifications the callback benchmark
wrote. It gains no new free-text field for a human to fill in.

### 3. A completed execution is a terminal dossier, and every recycle en route

The trigger fires on `dossiers.work_kind` — the ADR 0104 vocabulary (`feature · enhancement · bug ·
incident · security · tech_debt · hotfix · compliance · other`). **No second work-type taxonomy is
created**, and no unit may introduce one.

Using ADR 0102's verb table rather than the word "rejection":

| Event | Feeds the digest | Why |
|---|---|---|
| Closing gate **approve** (`db.close_dossier`) | ✅ | The execution completed |
| **`kill`** | ✅ | Terminal, and a refusal — the highest-signal entry we can record |
| **`recycle`** | ✅ **at the moment it fires** | A human said "go again, knowing this", with a mandatory reason, and the following re-run's outcome is that reason's label. Captured in order, because flattening a sequence of recycles at close time loses what was tried and refused in what order |
| **`hold`** | ❌ | Not terminal; the item stays in the queue and keeps aging |
| Abandoned / crashed, never reaching a terminal state | ❌ | No outcome to learn from; an incomplete run teaches an incomplete lesson |

A recycle writing an entry when it fires is **not** a compile trigger. §4 stands unqualified.

### 4. The compile runs at terminal close only — never per agent step, never continuously

One compile per terminal dossier close. Not on each agent step, not on a timer, not on a queue depth.
This is the same discipline ADR 0049 §3 applies to the digest itself and for the same reason: a layer
recompiled continuously is a layer no one can reason about the state of.

### 5. The compile is a bounded input-gated pass, not an agent

It is the shape of [ADR 0083](0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md)
and [ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md),
not a new role. [ADR 0105](0105-no-refactor-cleaner-and-no-doc-updater-agent-the-functions-are-already-placed.md)
already refused to make a doc-drafting helper into an agent and named the `BaselineDeriver` pattern as
the correct answer; this is that pattern again.

Concretely: a closed enumerated input (the digest set for one work kind, the current wiki page, the
declared page shape) — **no database handle, no repository access, no tool loop, no fan-out**; one
`LLMClient` call, size-capped, timed out; workload **class C** under
[ADR 0069](0069-agent-llm-routing-is-per-workload-class-fireworks-serves-everything-but-code-generation.md);
gated on an `input_digest` exactly as ADR 0049 §3 gates Stage 2, so a compile over unchanged inputs is
a no-op costing nothing. It runs **in the runtime**, not in the hosted backend
([ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md)).

**Fail-open, like the digest and unlike onboarding.** If the model is unreachable or the pass fails,
the previous wiki page and the previously compiled skills stand and every agent keeps working. A
compile failure is never allowed to reach a user action.

### 6. The wiki is six kinds of page: five authored, one compiled

The hosted product how-to ([future-activities.md](../vision/future-activities.md) §B2, whose page list
that file records as *still open* — this ADR closes it):

| Page | Origin | Content |
|---|---|---|
| 1. **Who must sign** | authored / seeded | The gates that apply in every repo of this product |
| 2. **Always / Ask / Never that apply everywhere** | authored / seeded | The product-wide boundaries |
| 3. **How a feature opens and closes** | authored / seeded | Intake to terminal close |
| 4. **Recurring skills that apply everywhere** | authored / seeded | Procedures independent of work kind |
| 5. **Where the brain lives** | authored / seeded | A pointer, never a copy (§B2's standing prohibition) |
| 6. **What executing `<kind>` work has taught us** | **compiled** | One page per work kind actually observed. Created on the first terminal close of that kind; a kind never seen has no page |

**The compile writes page 6 and only page 6.** Pages 1–5 are authored; a compiled pass may not edit
the prose that states who signs and what is forbidden. This boundary is the whole reason the split
exists, and it is enforced structurally — the compile is not given pages 1–5 as a write target.

### 7. A compiled skill is never signed, and never a gate

Compiled skills are the same class as agent-derived brain sections: **`observed`** under
[ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md). They can never be
stale, they carry no signature, and **no approval anywhere blocks on one**. Therefore the compile
never touches a persona's decision queue, and **no signature column is added anywhere by this unit**.

The nine shipped `SKILL.md` are the **seed**, and they are **overwritable by the compile** — a starting
point, not a protected floor. An implementer never has to guess whether a compile may change a seeded
line: it may.

VyomGrid runs a periodic review of the skill layer, which is why an unsigned layer is nonetheless
supervised. **That review is a quality process over our own product — not a tenancy object, not an
approval object, and out of scope for this unit and this ADR.** Nothing here models it.

### 8. Storage is hosted and product-scoped; runtime materialization follows ADR 0096

Everything lives hosted, scoped by `tenant_id`, `org_id ≡ tenant_id`
([ADR 0067](0067-each-team-is-its-own-org-there-are-no-sub-orgs.md)). There is no third scope: not
per repo, not per agent-installation.

At runtime, **a compiled skill is a hosted document materialized into the working tree and never
committed** — the exact shape [ADR 0096](0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md)
established for the repo profile, reusing its materialization path rather than inventing a second one.
The nine `SKILL.md` continue to ship in the plugin as the **offline and first-run fallback**. The
consequence that decides this: **plugin version stops tracking skill content**, so learning never
requires a marketplace release, and per-tenant learning becomes possible at all — a shipped-file model
serves one compiled text to every org, which is the opposite of the thing being built.

## Rejected alternatives

- **A digest per agent.** Rejected: evidence is cross-agent, so per-agent pools record the same fact
  twice and the copies drift. §1.
- **A wiki per agent.** Rejected: exactly the redundancy measured as harmful (no significant success
  gain, >20% inference cost). §1.
- **A new `experience` record type, or a seventh packet type as the carrier.** Rejected: ADR 0049's
  session digest is already a per-completed-execution record written at the exact trigger, and the six
  packet types are frozen (ADR 0099 §3). Building beside it would create two records of one event —
  the failure mode §1 rejects at a different altitude.
- **Compiling on every agent step, or continuously.** Rejected by D-8: a continuously recompiled layer
  has no reasonable-about state, and it multiplies cost by the number of steps for no measured gain.
- **Making the compile an agent.** Rejected: ADR 0105 already refused this shape once, and an agent
  brings a tool loop and repository reach that a distillation pass has no use for.
- **`hold` as a trigger.** Rejected: not terminal. The item is still in the queue and its lesson is not
  yet written.
- **Capturing abandoned or crashed runs.** Rejected: an incomplete execution teaches an incomplete
  lesson, and the digest cannot distinguish "we stopped because it was wrong" from "the process died".
- **Recycles read back at close time instead of captured when they fire.** Rejected: recoverable but
  flattened — the ordering of what was tried and refused is the substance of the lesson. §3.
- **The compile editing pages 1–5.** Rejected: it would let a model rewrite who must sign and what is
  forbidden. §6.
- **Signing compiled skills.** Rejected: it makes every compile a queue item, and ADR 0035's class for
  agent-derived material is already `observed`. §7.
- **Shipping compiled skills in the plugin (each compile becomes a publish).** Rejected: it makes
  learning gated on a marketplace release and makes per-tenant learning impossible. §8.
- **Injecting compiled text as run context instead of as a skill.** Rejected: it turns the compiled
  layer into a context blob, which is the placement the AGENTS.md evidence identifies as the one that
  does not pay.
- **Applying WikiSkill to the brain, the code graph, or repo-level `AGENTS.md`.** Each was ruled out
  for a specific recorded reason (§Context table; and for `AGENTS.md`, the redundancy finding that
  keeps the five-section file disjoint from the hosted layers). Not reopened.

## Consequences

- **The digest layer is nearly free** — it is ADR 0049's, extended with rows that already exist. The
  cost of this unit is concentrated in the wiki, the compile, and the runtime fetch.
- **A recycle now writes an entry when it fires**, which means a code path that previously only
  re-ran an agent now also records. It must stay best-effort: a recording failure may never block a
  recycle.
- **A new hosted↔runtime seam** — the runtime fetches compiled skills from the hosted app. It reuses
  ADR 0096's materialization rather than adding a second mechanism, and it is recorded here as the
  ADR that K1 requires.
- **Plugin releases decouple from skill content.** `claude_plugin` version no longer moves when a
  skill's text changes. The nine files become a fallback whose job is first-run and offline, and they
  will drift from what a mature tenant actually loads — by design.
- **A tenant with no completed work loads exactly what ships today.** The loop's value starts at zero
  and accrues; nothing regresses on day one.
- **Nothing here is a gate.** No approval blocks on a compiled skill, so the whole unit can fail
  closed-loop-wise without stopping any human's work.
