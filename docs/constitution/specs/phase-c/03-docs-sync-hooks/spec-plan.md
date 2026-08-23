# Spec Plan: Docs Sync Hooks (this repo's own loop)

**Phase:** C — Docs↔Code Bridge
**Status:** ✅ Built — `scripts/hooks/`; applies to this repo, not to onboarded target repos
**Depends on:** [01-docs-bridge-index](../01-docs-bridge-index/spec-plan.md)

---

## Problem

Phase C's index is used two ways. [Spec 02](../02-relevance-filtered-context/spec-plan.md) is
the agent-facing consumer; this is the **builder-facing** one, and it is the platform pointed
at its own development.

The problem it solves is the one this whole product exists to solve, in miniature: someone
edits a file and doesn't know which docs now describe the system inaccurately. The bridge
already knows.

---

## Planned Scope

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | Name the doc sections bound to each edited file | ✅ Built | `scripts/hooks/docs_sync_nudge.py`, a `PostToolUse` hook, sourced from the bridge index |
| 2 | Rebuild the bridge index automatically | ✅ Built | `scripts/hooks/docs_bridge_refresh.py`, on `Stop` |
| 3 | The nudge is the reconcile set, not a suggestion | ✅ Built | Stated as a convention in `CLAUDE.md` |
| 4 | Paired with the docs→code→docs workflow | ✅ Built | The `/tech-change` skill: read the governing doc slab, check the seam list, close with a dated `docs/status/` entry |
| 5 | Enforcement that docs were actually updated | ❌ Not built | Advisory only — nothing blocks a commit that ignores the nudge |
| 6 | Available to onboarded target repos | ❌ Not built | This is dogfooding infrastructure; the customer-facing equivalent would be a different deliverable |

---

## Functional Behavior

```
edit a file  → PostToolUse hook → bridge lookup → "these doc sections cover this file"
end session  → Stop hook       → rebuild .agent-docs-bridge.db
```

The index that Phase C built for agents to consume is here consumed by the humans and agents
working *on* the platform — which is also the honest test of whether the index is any good.

---

## Contracts

Hooks are advisory. They must never block or fail a tool call — a hook that errors on a large
edit would make the whole harness feel broken, which is a much worse outcome than a missed
doc update.

---

## Risks & Open Questions

- Advisory-only means it's ignorable, and it is sometimes ignored.
- Nudge quality inherits the bridge's substring-match precision; noisy nudges get tuned out.
- Rebuilding on `Stop` means the index lags within a session.
- Applies to this repo only — the capability a customer would want is unbuilt.

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Docs layered by volatility** | [ADR 0004](../../../../decisions/0004-docs-layered-by-volatility-and-audience.md) |
| **Simplicity** | Two small scripts on existing harness events; no daemon, no watcher |

---

## Success Criteria

- [x] Editing a file names the doc sections that cover it
- [x] The index refreshes without a manual command
- [x] A hook failure never breaks a tool call
- [ ] Reconciliation is verifiable rather than trusted

---

## Review Notes

Check that both hooks still fail soft. A hook that raises is worse than a hook that misses,
because it degrades every interaction rather than one doc.
