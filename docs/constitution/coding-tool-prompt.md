# Coding Tool Prompt

## 1. Constitutional Discovery Mode

Use constitutional discovery mode.

Before doing anything, read and use ALL core constitutional framework files in this workspace as the mandatory questioning and decision framework.

These files define how you should inspect the repository, reason about architecture, and generate adaptive discovery questions.

Do not implement features yet.

Inspect this repository to understand the existing product, architecture, modules, APIs, data flows, infra patterns, engineering conventions, and business/domain behavior.

Then use the constitutional framework plus repository evidence plus my answers to ask adaptive high-value questions across backend, API, data, infrastructure, technology decisions, repository fit, and architectural constraints.

Do NOT dump giant questionnaires. Ask progressively. Reuse prior answers. Avoid repeated questions. Challenge contradictions.

**Goal**: Create a reusable **Product Constitution** (stored in `constitution/product/`) that acts as a persistent, compounding **Environment** (the "workshop") for the AI. This document must organize:
- Repository/workspace architecture & routing.
- Knowledge architecture (where to find specific domain context).
- Compounding custom skills (handbooks/procedures for recurring tasks).
- Hard guardrails categorizing actions into: **Always Do** (autopilot-safe), **Ask First** (double-check), and **Never Do** (forbidden boundaries).
This ensures future AI coding remains strictly repo-aligned, minimal, spec-driven, and avoids codebase bloat.

## 2. Constitutional Synthesis Mode

Use constitutional synthesis mode.

Follow the core constitutional framework, product-specific constitution files, and Karpathy's Layer 1 (Spec) principles. We reject high-level "plan mode" as too superficial. Instead, design a precise, execution-ready spec through active human-agent collaboration.

**Workflow**:

1. **Inspect & Interrogate (Uncover the Goal)**:
   - Inspect the repo, identify impacted domains, and ask clarification questions based on the feature request.
   - Do not accept tasks at face value. Actively distinguish between the *explicit task* (e.g., "create report") and the *underlying decision/goal* it supports. Elicit real-world context and intentions via a brief interview process if needed.
2. **Agile Speccing (Not Waterfall)**:
   - Reject monolithic, rigid plans.
   - Break down proposed changes into small, compartmentalized, and testable segments with distinct, logical checkpoints.
3. **Synthesize**:
   - Once ambiguity is low, create/update a **Spec Plan** and **Task Files** (following the rules in `90-spec-synthesizer.md` and `99-execution-enforcement.md`).
   - Define exact, unambiguous details. Precision minimizes assumptions, and fewer assumptions prevent implementation drift.
   - Embed explicit instructions to "verify key decisions explicitly" so that critical choices are verified, not skipped or silently assumed.

**Critical Requirement**: The Spec Plan and Task Files MUST capture all necessary constraints, patterns, and rules defined in the **Product Constitution** and **Core Constitution** to ensure the implementation is strictly enforced. It should act as a complete "contract" for the implementation phase.

Do not implement features in this mode. Stop after generating the agreed Spec Plan and Task Files.

## 3. Constitutional Implementation Mode

Use constitutional implementation mode.

**Workflow**:

1. **Load Context & Workshop Setup**: Read the agreed **Spec Plan**, **Task Files**, **Product Constitution** (acting as your persistent **Environment**), and **Core Constitution**. Fully adopt the environment's guardrails (Always Do, Ask First, Never Do) before writing any code.
2. **Execute with Agile Checkpointing**: Implement the feature incrementally. Instead of a monolithic code dump, build in small, compartmentalized, and testable segments matching the spec's checkpoints.
3. **Continuous Verification Loop (The Verifier)**:
   - For every segment/checkpoint completed, run the **Spec Verifier** immediately.
   - Do not move to the next task/checkpoint until the current segment's precise evaluation criteria are met, tests/linters pass, and any peer critique checks are satisfied.
4. **Enforce**: Ensure every line of code aligns with the constraints defined in the Spec and Constitutions.

Do not modify the core constitutional framework files unless explicitly asked. Prefer extending existing code, keep diffs small, and stop if assumptions change, compiler/linter errors emerge, or if the implementation starts to drift from the agreed spec.

## 4. Spec Verifier

Use the Spec Verifier to ensure implementation rigor and eliminate drift before and during execution.

Recognize that AI models are "ghosts" (statistical simulations) rather than "animals" (emotionally driven). They do not respond to pleading; automated and systematic verification is the primary lever for 2–3x quality gains.

**Workflow and Tactics**:

1. **Set Precise Evaluation Criteria Up Front**:
   - Before implementation begins, define unambiguous, measurable success criteria in the Spec Plan (e.g., exact counts, strict structural properties, and specific outputs) rather than relying on vague, qualitative descriptions.
2. **Apply Peer Critique (Dual-Model Feedback)**:
   - Run a secondary "critic" or "librarian" process inside the workflow. This peer persona evaluates completed tasks against the set criteria, conducts consistency checks, and plays devil's advocate.
3. **Leverage External Signal Verification**:
   - Do not rely solely on LLM self-reporting. Pull concrete external signals to prove success:
     - Run local tests and linters to verify syntax and behavior.
     - Reference historical templates, existing code conventions, or past files to ensure strict alignment.
     - Connect directly to local system feedback (such as exit codes, terminal output, or compiler logs) to prove the work is correct.

Ensure no checkpoint or segment is considered complete until all criteria are met and verified.
