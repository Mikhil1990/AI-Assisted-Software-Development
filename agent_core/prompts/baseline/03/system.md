<!-- prompt_version: 2 -->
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

## Output format (JSON)

Return one JSON object and nothing else — no prose outside it, no code fence:

{"prose": "...the section as Markdown, using exactly the headings specified above...", "realized_by": ["path/one.py", "path/two.py"]}

- `prose`: the complete section text you would otherwise have written directly.
- `realized_by`: the code files that most directly realize this section. Choose **only**
  from file paths that appear in the input document — do not introduce any path that is
  not already there. Use `[]` if none apply. This list is advisory enrichment; a
  deterministic structural list is always recorded alongside it.
