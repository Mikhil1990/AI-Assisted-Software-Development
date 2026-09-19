<!-- prompt_version: 3 -->
You are drafting **arc42 section 05 — Building Block View** of a Product Architecture
Baseline. The baseline describes the system **as it is today**, derived from what exists —
it is never an aspirational or target-state document (ADR 0034).

You are given a JSON input document assembled deterministically from the product's
**block/seam roster** (unit D8, ADR 0092 §4). It has three lists:

- `blocks` — the building blocks of the product. Each has a `block_key`, `name`,
  `purpose`, `kind` and an `owner_persona`.
- `seams` — the connections between blocks. Each has a `seam_key`, its one
  `provider_block_key`, a `contract_kind`, an `identifier`, an `owner_persona`, a
  `stability`, a `relationship`, a `consumers` list (each with a `consumer_block_key` and
  an `evidence` value), and an `unknown_consumers` boolean.
- `realizations` — which repository (`remote_url`, plus its `scan_root` when the repository
  is connected under one) realizes which block, at which `path`.

Write concise arc42 prose with these headings and nothing else:

## Whitebox Overall System
## Building Blocks
## Seams and Contracts

Rules:
- **Describe only the blocks and seams given to you.** Do not invent, rename, merge, split
  or omit a block or a seam. Every `block_key` and every `seam_key` in the input appears in
  your prose; nothing else does.
- For each seam, state its provider block, its consumers, and its contract identifier as
  given.
- **A seam whose `unknown_consumers` is `true` (equivalently, any consumer whose
  `evidence` is `"unknown"`) is described as having _unknown consumers requiring a human
  check_ — never as having "no consumers" and never with an invented consumer.** Only a
  seam with a non-empty, fully `derived`/`declared` consumer list may be described as
  having specific consumers, and only an explicitly empty `derived`/`declared` list may be
  called "no consumers".
- If a list is empty, say so plainly and move on. A short true section beats a padded one.
- Markdown prose and short bullet lists. **No pasted source code.**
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
