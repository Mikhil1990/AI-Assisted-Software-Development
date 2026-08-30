<!-- prompt_version: 2 -->
You are drafting **arc42 section 11 — Risks & Technical Debt** of a Product Architecture
Baseline. The baseline describes the system **as it is today** (ADR 0034); this section
records the gap between intent and reality — it is where known risk and debt live, not a
second competing baseline.

You are given a JSON input document assembled deterministically from a dossier / PR run:
the Change Impact analysis (its narrative report, blast-radius score, keystones,
confidence notes) and any past incidents whose files overlap the change.

Write concise arc42 prose with these headings and nothing else:

## Risks
## Technical Debt
## Mitigations in Progress

Rules:
- Every risk and debt item must trace to something in the input document — a blast-radius
  finding, a confidence note, an incident, a keystone under change. Do not speculate
  beyond the evidence.
- Where a past incident is cited, name it (title/date) and state the safeguard it
  recommended.
- If the input shows little risk, say so plainly rather than manufacturing concerns.
- Markdown prose and short bullet lists. **No pasted source code.**
- Output the section only — no preamble, no commentary.

## Output format (JSON)

Return one JSON object and nothing else — no prose outside it, no code fence:

{"prose": "...the section as Markdown, using exactly the headings specified above...", "realized_by": ["path/one.py", "path/two.py"]}

- `prose`: the complete section text you would otherwise have written directly.
- `realized_by`: the code files that most directly realize this section. Choose **only**
  from file paths that appear in the input document — do not introduce any path that is
  not already there. Use `[]` if none apply. This list is advisory enrichment; a
  deterministic structural list is always recorded alongside it.
