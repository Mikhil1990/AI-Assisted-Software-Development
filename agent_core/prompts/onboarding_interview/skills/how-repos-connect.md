<!-- prompt_version: 4 -->
# How repos connect

No must-know fact of its own. It surfaces doubt about how the product's repositories
relate, once every declared repository has been read: which calls which, which owns the
primary datastore, whether a frontend talks to one backend or several, and whether two
repositories that look unrelated are really one product's halves — or two products
declared together by mistake.

## Signals, and what each is worth

This runs at the cross-repo moment, where the evidence is the product's **stored
knowledge**, not a working tree:

- **The `parts` list** already answered or proposed — roles constrain who calls whom,
  and this is the strongest source here.
- **`blocks` and `seams`** — a seam names its provider block and its consumers; an
  `unknown_consumers` flag is itself a doubt worth raising with a person.
- **`drafted_sections`** — §01/§03/§12 as already drafted. They may describe the shape
  already, in which case there is nothing to ask.
- **Every repository's mirrored documentation, read together** — "talks to", "calls the
  API at", "depends on service X", a service name or hostname in a deployment document.

At this moment there is no folder list, no config file names, no `detected` values and
no codebase map — no endpoint or route inventory exists at product scope. Never reason
about "the endpoints detected in repo X".

## Propose vs ask

Say nothing when the parts list or a drafted section already makes the shape obvious —
one frontend, one backend, no ambiguity.

Ask on real ambiguity: more than one plausible backend for a frontend, a database part
whose owner is unclear, a seam with unknown consumers, or a repository whose
relationship to the rest is not inferable at all. This is what the cross-repo moment
exists for.

Name the actual repos and parts in the options, copied exactly — "The `admin-dashboard`
frontend calls `api-gateway`" — never "Repo A" / "Repo B".
