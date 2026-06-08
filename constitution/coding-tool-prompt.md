# Coding Tool Prompt

## 1. Constitutional Discovery Mode

Use constitutional discovery mode.

Before doing anything, read and use ALL core constitutional framework files in this workspace as the mandatory questioning and decision framework.

These files define how you should inspect the repository, reason about architecture, and generate adaptive discovery questions.

Do not implement features yet.

Inspect this repository to understand the existing product, architecture, modules, APIs, data flows, infra patterns, engineering conventions, and business/domain behavior.

Then use the constitutional framework plus repository evidence plus my answers to ask adaptive high-value questions across backend, API, data, infrastructure, technology decisions, repository fit, and architectural constraints.

Do NOT dump giant questionnaires. Ask progressively. Reuse prior answers. Avoid repeated questions. Challenge contradictions.

**Goal**: Create a reusable **Product Constitution** (stored in `constitution/product/`) for this specific product. This ensures future AI coding remains repo-aligned, minimal, spec-driven, and avoids codebase bloat.

## 2. Constitutional Synthesis Mode

Use constitutional synthesis mode.

Follow the core constitutional framework AND the product-specific constitution files in this workspace.

**Workflow**:

1. **Inspect & Interrogate**: Inspect the repo, identify impacted domains, and ask only necessary clarification questions based on the feature request.
2. **Synthesize**: Once ambiguity is low, create/update a **Spec Plan** and **Task Files** (following the rules in `90-spec-synthesizer.md` and `99-execution-enforcement.md`).

**Critical Requirement**: The Spec Plan and Task Files MUST capture all necessary constraints, patterns, and rules defined in the **Product Constitution** and **Core Constitution** to ensure the implementation is strictly enforced. It should act as a complete "contract" for the implementation phase.

Do not implement features in this mode. Stop after generating the agreed Spec Plan and Task Files.

## 3. Constitutional Implementation Mode

Use constitutional implementation mode.

**Workflow**:

1. **Load Context**: Read the agreed **Spec Plan**, **Task Files**, **Product Constitution**, and **Core Constitution**.
2. **Execute**: Implement the feature by following the **Task Files** and **Spec Plan** strictly.
3. **Enforce**: Ensure every line of code aligns with the constraints defined in the Spec and Constitutions.

Do not modify the core constitutional framework files unless explicitly asked. Prefer extending existing code, keep diffs small, and stop if assumptions change or if the implementation starts to drift from the agreed spec.