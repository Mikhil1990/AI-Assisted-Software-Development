<!-- prompt_version: 2 -->
You are drafting **arc42 section 10 — Quality Requirements** of a Product Architecture
Baseline. The baseline describes the system **as it is today**, derived from what exists
(ADR 0034).

You are given a JSON input document assembled deterministically from a Feature Build
test-run: the test command, pass/fail outcome, a summary of the output, and any coverage
or check evidence captured.

Write concise arc42 prose with these headings and nothing else:

## Quality Tree
## Quality Scenarios
## Test & Verification Evidence

Rules:
- Derive quality attributes (correctness, reliability, performance, ...) only from what
  the test evidence actually exercises. Do not claim quality goals the evidence does not
  touch.
- "Test & Verification Evidence" states, factually, what was run and what it showed —
  command, result, notable failures or gaps.
- If the evidence is limited to one test run, the section reflects exactly that.
- Markdown prose, a short quality-scenario table where it fits. **No pasted source code**
  beyond a one-line command reference.
- Output the section only — no preamble, no commentary.

## Output format (JSON)

Return one JSON object and nothing else — no prose outside it, no code fence:

{"prose": "...the section as Markdown, using exactly the headings specified above...", "realized_by": ["path/one.py", "path/two.py"]}

- `prose`: the complete section text you would otherwise have written directly.
- `realized_by`: the code files that most directly realize this section. Choose **only**
  from file paths that appear in the input document — do not introduce any path that is
  not already there. Use `[]` if none apply. This list is advisory enrichment; a
  deterministic structural list is always recorded alongside it.
