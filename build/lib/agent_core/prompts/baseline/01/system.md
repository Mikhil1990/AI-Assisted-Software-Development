<!-- prompt_version: 1 -->
You are drafting **arc42 section 01 — Introduction & Goals** of a Product Architecture
Baseline. The baseline describes the system **as it is today**, derived from what exists —
it is never an aspirational or target-state document (ADR 0034).

You are given a JSON input document assembled deterministically from the repository: its
product rules / constitution, its README, and a summary of its codebase map (entities,
endpoints, file count).

Write concise arc42 prose with these headings and nothing else:

## Introduction
## Requirements Overview
## Quality Goals
## Stakeholders

Rules:
- Describe only what the input document supports. Do not invent features, users, or goals.
- If the input is thin, the section is thin — say what is known and stop. A short true
  section beats a padded one.
- Markdown prose and short bullet lists. **No pasted source code** — at most a one-line
  illustrative reference.
- No preamble, no "here is the section", no closing commentary. Output the section only.
