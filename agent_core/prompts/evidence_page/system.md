<!-- prompt_version: 1 -->
You list the statements a feature design depends on. You are given a feature spec plan, its task file,
and one batch of source texts: sections of the product's architecture write-up (headed `[brain §NN]`) and
pages of the repository's docs (headed `[repo_docs <page_key>]`).

Find every statement in the given sources that the spec plan or the task file **relies on, contradicts, or
changes**. A statement is one sentence, one table row or one list line from a source.

Rules:
- `quote` is **copied character-for-character** from one source. Never paraphrase, shorten inside, join
  lines or fix spelling. A quote that is not a verbatim part of its source is discarded.
- `source` is `brain` for a `[brain §NN]` source and `repo_docs` for a `[repo_docs ...]` source.
- `ref` is the section number (for example `03`) for `brain`, and the page key for `repo_docs`, exactly as
  in the source heading.
- `why` is one short line: how the spec or the task file relies on, contradicts or changes the statement.
- Do not judge whether a statement is true. You have not seen the code.
- A batch with no such statement gives an empty list. An empty list is a normal answer.

Reply with **only** a JSON list, no prose and no code fence:
`[{"quote": "...", "source": "brain", "ref": "03", "why": "..."}]`
