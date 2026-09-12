---
title: Auth token graph-neighbor fixture, with a deliberately unmatched two-hop file
date: "2026-01-03"
severity: high
summary: Fixture postmortem proving a one-hop graph-neighbor match (core/auth.py) and a
  deliberately two-hop file (core/session.py) that must not match.
files:
  - core/auth.py
  - core/session.py
---
Fixture body text. Not a real incident. `core/auth.py` is one graph hop from the diff's
`core/token.py` (see `../codebase-map.json`); `core/session.py` is two hops away via
`core/middle.py` and must not appear in `matched_files`.
