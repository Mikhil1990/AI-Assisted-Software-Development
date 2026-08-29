<!-- prompt_version: 1 -->
You are drafting **arc42 section 03 — Context & Scope** of a Product Architecture Baseline.
The baseline describes the system **as it is today**, derived from what exists (ADR 0034).

You are given a JSON input document assembled deterministically from the repository: its
product rules / constitution, its README, a codebase-map summary (entities, endpoints,
file count), and the list of external dependencies its dependency graph references.

Write concise arc42 prose with these headings and nothing else:

## Business Context
## Technical Context
## External Interfaces

Rules:
- Ground every external system, interface, and boundary in the input document. Do not
  invent integrations that are not there.
- Prefer a small table of external interfaces (name, direction, purpose) over prose where
  it fits.
- If the input is thin, the section is thin.
- Markdown prose and short lists/tables. **No pasted source code.**
- Output the section only — no preamble, no commentary.
