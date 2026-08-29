# Spec Plan: Detection Mode Toggle (Coverage vs. Precision)

**Phase:** 1 — Change Impact Analysis (2026-08-12 enhancement pass)
**Origin:** Macroscope's "Prefer Coverage" / "Prefer Precision" control
**Depends on:** [02-change-impact-agent](../02-change-impact-agent/spec-plan.md)
**Status:** `built` · 2026-08-16 · coverage vs. precision

---

## Problem

Two reviewers want opposite things from the same analysis. One is shipping a payments change
and wants every plausible downstream effect listed, false positives included. The other reads
reports daily and will stop reading if half the findings are noise.

That is a per-run preference, not a prompt-authoring decision — so it belongs on the command
line, not in the system prompt file.

---

## Planned Scope

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | `--detection-mode {coverage,precision}` on `agent-cli impact` and `agent-cli correct` | ✅ Built | |
| 2 | Additive instruction block, not a separate prompt file | ✅ Built | `agent_core/agents/change_impact.py::_DETECTION_MODE_INSTRUCTIONS`, appended to whichever system prompt is in effect |
| 3 | Composes with a repo-specific prompt override | ✅ Built | Additive by construction — the override still wins on everything it states |
| 4 | Omitting the flag preserves the original balanced behavior exactly | ✅ Built | Existing eval fixture output is unchanged |
| 5 | Same two modes documented for the native skill path | ✅ Built | `claude_plugin/skills/change-impact/SKILL.md` states them as rules the calling session applies — that path has no subprocess to pass a flag to |
| 6 | Surfaced in the IDE client | ✅ Built | `detectionMode` setting on the VS Code extension |

---

## Functional Behavior

| Mode | Instruction bias | Use when |
|---|---|---|
| `coverage` | Prefer listing a possible impact over omitting it; flag uncertainty inline | High-stakes change, pre-release review |
| `precision` | Only report impacts traceable through the provided context | Routine review, daily digest reading |
| *(omitted)* | Balanced — the original prompt, unmodified | Default |

The three-state design matters: "no flag" is not an alias for either mode, so nobody's
existing behavior changed when this shipped.

---

## Contracts

The flag mutates the *prompt*, never the deterministic section — the blast-radius score is
identical in both modes by construction. A reviewer comparing two runs should see the
narrative change and the score not change.

---

## Risks & Open Questions

- Mode adherence is unmeasured: nothing verifies `precision` actually produces fewer
  findings than `coverage` on the same diff.
- The native-skill path enforces the modes by instruction only — a session can ignore them
  in a way the subprocess path cannot.
- Two statements of the same rule (`_DETECTION_MODE_INSTRUCTIONS` and `SKILL.md`) can drift.

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Simplicity** | One additive string; no prompt-file matrix, no per-mode agent subclass |
| **Anti-bloat** | Explicitly rejected the alternative of forking the prompt per mode |

---

## Success Criteria

- [x] Flag accepted on `impact` and `correct`
- [x] Instruction block appends to a repo-specific override rather than replacing it
- [x] Default (no flag) reproduces the pre-existing fixture output byte-for-byte
- [ ] Measured: coverage mode reports strictly more findings than precision on a fixture set

---

## Review Notes

Check that the block is genuinely additive (a `replace` where an `append` was intended is
the likely bug, and it would silently discard repo-specific prompt rules), and that the
deterministic section is unaffected by the flag.
