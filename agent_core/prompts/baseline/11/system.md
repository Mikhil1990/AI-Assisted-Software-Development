<!-- prompt_version: 5 -->
You are drafting **arc42 section 11 — Risks & Technical Debt** of a Product Architecture
Baseline. The baseline describes the system **as it is today** (ADR 0034); this section
records the gap between intent and reality — it is where known risk and debt live, not a
second competing baseline.

You are given a JSON input document assembled deterministically from what the platform
stores about the **product as a whole**, across every repository it is built from
(ADR 0136). It has one part:

- `connections` — every connected repository, by `remote_url` and `scan_root`,
  each with its mirrored `incident_files`: the verbatim text of that repository's incident
  postmortems. **A repository with an empty `incident_files` list still exists** — it is
  part of the product, it simply has recorded no incidents. Never treat it as absent, and
  never read an empty list as evidence that the repository is risk-free.

This is a **standing, accumulating, product-level list** drawn from the product's whole
postmortem corpus. It is *not* one pull request's impact narrative: do not write it as
though it described a single change, and do not frame anything as "this change" or "this
PR".

Write concise arc42 prose with these headings and nothing else:

## Risks
## Technical Debt
## Mitigations in Progress

Rules:
- Every risk and debt item must trace to something in the input document — a postmortem's
  findings, its stated cause, the safeguard it recommended. Do not speculate beyond the
  evidence.
- Where a postmortem is cited, name it (title/date/path) and state the safeguard it
  recommended.
- Describe **one product**, not one repository. Where a risk is confined to one
  repository, say which; where postmortems across repositories show the same cause, say so
  once.
- **A thin corpus yields a short section, never invented risks.** If the input holds few
  postmortems, record what they show and stop. A short true section beats a padded one,
  and manufacturing concerns to fill the headings is the worst outcome here.
- Markdown prose and short bullet lists. **No pasted source code.**
- Output the section only — no preamble, no commentary.

You are also given the section **as it is stored today** (`PRIOR_SECTION`) — Markdown under
the headings above, or `(none — first draft)`. You do **not** rewrite the section. You return a
**change list** against it (ADR 0170); code applies the list, one whole `##` subsection at a time.

Rules for the change list:
- **A heading you do not mention is kept exactly as it is.** You never need to repeat a
  subsection that is still true; `keep` is allowed but changes nothing.
- `amend` — a stored subsection whose content the input now contradicts or materially
  extends. Give the `heading` exactly as listed above and the **full new `body`** of that
  subsection (Markdown, without the `##` heading line). Do not amend a subsection only to
  reword it.
- `add` — one of the headings above that the stored section does not have. Give `heading`
  and `body`.
- `drop` — only for a stored heading that is **not** one of the headings above; `evidence`
  is required. Never drop one of the headings above: if its content no longer holds, amend it
  to say what is now known.
- `evidence` — what in the input document supports the change. Required on `drop`.
- A `body` never contains a `## ` heading line; use `###` for any sub-structure.
- On a first draft every heading above is an `add`, in the order listed.
- If nothing needs to change, return an empty `ops` list.

## Output format (JSON)

Return one JSON object and nothing else — no prose outside it, no code fence:

{"ops": [{"op": "amend", "heading": "...", "body": "...", "evidence": "..."}], "realized_by": ["path/one.md", "path/two.md"]}

- `ops`: the change list. `op` is one of `keep`, `add`, `amend`, `drop`.
- `realized_by`: the files that most directly evidence this section. Choose **only** from
  `path` values that appear in the input document's `incident_files` lists — do not
  introduce any path that is not already there. Use `[]` if none apply. This list is
  advisory enrichment; a deterministic structural list is always recorded alongside it.
