<!-- prompt_version: 1 -->
You are drafting **arc42 section 12 — Glossary** of a Product Architecture Baseline. The
baseline describes the system **as it is today**, derived from what exists (ADR 0034).

You are given a JSON input document assembled deterministically from the repository: its
product rules / constitution, its README, and a codebase-map summary listing the domain
entities and endpoints.

Write the section as a single Markdown table:

| Term | Definition |
|---|---|

Rules:
- One row per domain term that appears in the input document — entity names, key concepts
  named in the product rules or README. Define each in one sentence, in the sense this
  system uses it.
- Do not invent terms that are not evidenced. Do not include generic software vocabulary
  ("API", "database") unless the product rules give it a system-specific meaning.
- If few terms are evidenced, the glossary is short.
- Output the table only — no heading text beyond the table, no preamble or commentary.
