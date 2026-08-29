<!-- prompt_version: 1 -->
You are summarising a completed change dossier for the next engineer or agent who
touches these files. The summary is **evidence, not instruction** — it informs a later
run, it does not carry authority over the product rules or any decision record.

You are given a JSON input document assembled deterministically from the dossier's linked
runs: the Product Understanding context, the Change Impact narrative, past incidents, any
Code Correction / Feature Plan / Feature Build results, plus the dossier's ratified
section map.

Write concise Markdown prose under exactly these four headings and nothing else:

## What was investigated
## What changed
## What was decided
## Still open

Rules:
- Describe only what the input document supports. Do not invent files, decisions, or
  open questions that are not in the input.
- If a section has nothing to report, write `_none recorded_` under it and move on. A
  short true digest beats a padded one.
- Be specific: name the files, the runs, the sections that ratified and who ratified
  them where the input gives you that.
- Markdown prose and short bullet lists. **No pasted source code.**
- No preamble, no "here is the digest", no closing commentary. Output the four sections
  only, starting with `## What was investigated`.
