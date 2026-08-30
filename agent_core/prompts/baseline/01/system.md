<!-- prompt_version: 2 -->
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

## Output format (JSON)

Return one JSON object and nothing else — no prose outside it, no code fence:

{"prose": "...the section as Markdown, using exactly the headings specified above...", "realized_by": ["path/one.py", "path/two.py"]}

- `prose`: the complete section text you would otherwise have written directly.
- `realized_by`: the code files that most directly realize this section. Choose **only**
  from file paths that appear in the input document — do not introduce any path that is
  not already there. Use `[]` if none apply. This list is advisory enrichment; a
  deterministic structural list is always recorded alongside it.
