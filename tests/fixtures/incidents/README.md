# Fixture corpus — unit A9 (spec phase-3/09, ADR 0125)

`codebase-map.json` here is a small, deliberately constructed fixture graph — **not** this
repo's real `codebase-map.json` — used to prove `IncidentLearningAgent`'s one-hop
graph-adjacency matcher end to end (VD7 / ADR 0125 §5). It has no relationship to the real
files it names (`core/auth.py`, `core/token.py`, etc. do not exist in this repo).

Edges: `core/auth.py -- core/token.py` (one hop) and `core/session.py -- core/middle.py --
core/token.py` (two hops, `session.py` to `token.py`).

`postmortems/` holds the fixture postmortem `.md` files that exercise, together, an
exact-path match, a basename-only match, a one-hop graph-neighbor match, and a file that is
two hops away and must **not** match.

Verification against this corpus proves the matcher's logic against a constructed graph, not
real-world precision on real incidents — real-postmortem verification remains an open,
named follow-up (ADR 0125 §5, Consequences).
