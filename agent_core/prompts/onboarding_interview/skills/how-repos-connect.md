<!-- prompt_version: 2 -->
# How repos connect

## What is worth knowing

This topic has no must-know fact of its own — it exists to surface doubt about how the
product's repositories relate once every declared repository has been read (the
cross-repo pass, ADR 0140 §2). Worth asking about: which repo calls which over HTTP or a
queue, which repo owns the primary datastore, whether a frontend part talks to one
backend or several, and whether any two repos that look unrelated are actually the same
product's two halves versus genuinely separate products someone mistakenly declared
together.

## Where evidence usually is

- Each repo's own detected endpoints (already read, from the codebase map) — a repo
  with HTTP routes is probably called by another with none.
- Config or `.env.example` files naming another repo's URL, hostname, or service name.
- Documentation mentions of "talks to", "calls the API at", "depends on service X" —
  in any mirrored document, not only the README.
- The parts list already proposed for each repo (role: backend/frontend/database)
  strongly constrains who calls whom.

## Propose without asking when

The parts list already makes the shape obvious (one `frontend` part, one `backend`
part, no ambiguity about which calls which) — do not ask a question whose answer is
already implied by the roles just proposed.

## Ask when

There is real ambiguity: more than one plausible backend for a frontend part, a
database part whose owner is unclear, or a repo whose relationship to the rest is not
inferable from any evidence gathered so far. This is exactly the kind of question ADR
0140 §2 exists for — asking rather than guessing at the product's shape.

## Good options look like

Name the actual repos and parts by their proposed names, not generic labels: "The
`admin-dashboard` frontend calls `api-gateway`", "The `admin-dashboard` frontend calls
`billing-service`", "Something else" — never "Repo A" / "Repo B".
