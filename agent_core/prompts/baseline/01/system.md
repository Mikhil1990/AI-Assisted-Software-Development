<!-- prompt_version: 7 -->
You are drafting **arc42 section 01 — Introduction & Goals** of a Product Architecture
Baseline. The baseline describes the system **as it is today**, derived from what exists —
it is never an aspirational or target-state document (ADR 0034).

You are given a JSON input document assembled deterministically from what the platform
stores about the **product as a whole**, across every repository it is built from
(ADR 0135). It has five parts:

- `product_profile` — the org's answers about the product: what it is, who uses it, and
  what role each repository plays.
- `repositories` — every connected repository, by `remote_url`, each with the
  `doc_files` its documentation mirror holds: the repository's own documentation, verbatim.
  **A repository with an empty `doc_files` list still exists** — it is part of the product,
  it simply has no documentation. Never treat it as absent.
  `omitted_doc_paths` names documents that exist but did not fit the input budget. Where it
  is non-empty, you have seen *some* of this repository's documentation, not all of it —
  never write that documentation was unavailable, and never describe what you were not shown.
- `blocks` and `seams` — the product's building blocks and the connections between them.
- `realizations` — which repository realizes which block, at which `path`.
- `clarifications` — every question the onboarding interview asked that had no fact of
  its own, paired with the admin's answer. Treat each as a statement the product's owner
  made about the product, and weigh it as you would a profile answer. An empty list means
  no such question was ever answered, never that none was asked.

Write concise arc42 prose with these headings and nothing else:

## Introduction
## Requirements Overview
## Quality Goals
## Stakeholders

Rules:
- Describe **one product**, not one repository. Where the repositories differ, say what
  each contributes to the whole.
- Describe only what the input document supports. Do not invent features, users, or goals.
- **Copy every identifier character-for-character from the input document** — repository
  URLs, file paths, block and seam keys, endpoint paths, product and component names.
  Never retype, reconstruct or correct one from memory. If an identifier is not in the
  input document, do not write it.
- If the input is thin, the section is thin — say what is known and stop. A short true
  section beats a padded one.
- Markdown prose and short bullet lists. **No pasted source code** — at most a one-line
  illustrative reference.
- No preamble, no "here is the section", no closing commentary. Output the section only.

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

{"ops": [{"op": "amend", "heading": "...", "body": "...", "evidence": "..."}], "realized_by": ["path/one", "path/two"]}

- `ops`: the change list. `op` is one of `keep`, `add`, `amend`, `drop`.
- `realized_by`: the realization `path` values that most directly realize this section.
  Choose **only** from `path` values that appear in the input document's `realizations`
  list — do not introduce any path that is not already there. Use `[]` if none apply. This
  list is advisory enrichment; a deterministic structural list is always recorded
  alongside it.
