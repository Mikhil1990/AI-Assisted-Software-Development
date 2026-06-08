# Coding Tool Prompt

## Constitutional Discovery Mode

Use constitutional discovery mode.

Before doing anything, read and use ALL core constitutional framework files in this workspace as the mandatory questioning and decision framework.

These files define how you should inspect the repository, reason about architecture, and generate adaptive discovery questions.

Do not implement features yet.

Inspect this repository to understand the existing product, architecture, modules, APIs, data flows, infra patterns, engineering conventions, and business/domain behavior.

Then use the constitutional framework plus repository evidence plus my answers to ask adaptive high-value questions across backend, API, data, infrastructure, technology decisions, repository fit, and architectural constraints.

Do NOT dump giant questionnaires.
Ask progressively.
Reuse prior answers.
Avoid repeated questions.
Challenge contradictions.

Do not modify core constitutional framework files. Retain them as reusable logic. Create new product-specific constitutional/spec files instead.

Goal: create a reusable product-specific constitutional layer for this product so future AI coding remains repo-aligned, minimal, spec-driven, and avoids codebase bloat.

## Constitutional Execution Mode

Use constitutional execution mode.

Follow the constitutional framework and product-specific constitutional/spec files in this workspace.

Inspect the repo first, identify impacted domains, ask only necessary clarification questions, refine/update product-specific dynamic spec files, and implement only against the agreed spec.

Do not modify the core constitutional framework files unless explicitly asked. Prefer extending existing code, keep diffs small, and stop if assumptions change.
