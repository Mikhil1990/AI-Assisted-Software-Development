# Spec Plan: On-Demand IDE Check (Case 2)

**Phase:** 1 — Change Impact Analysis
**Case:** 2 — Bold Team / Anti-Bot (On-Demand IDE Check)
**Depends on:** [02-change-impact-agent](../02-change-impact-agent/spec-plan.md)
**Status:** `built` · 2026-08-17 · `vscode_extension/`; not published to the Marketplace

---

## Problem

Case 1's reader is the reviewer; Case 2's is the author, *before* pushing. The team that
doesn't want a bot commenting on its PRs still wants the analysis — on demand, locally, with
no code leaving the machine beyond the model call it already makes.

The design constraint that follows: the IDE client must be **thin**. Any agent logic
reimplemented in TypeScript is logic that will drift from the Python that CI runs.

---

## Planned Scope

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | Local pre-push check against uncommitted + committed work | ✅ Built | `agent-cli impact --local` |
| 2 | VS Code extension as a thin client over the CLI | ✅ Built | `vscode_extension/`, TypeScript; no reimplemented agent logic |
| 3 | Render the Markdown report in a sidebar Webview | ✅ Built | Hand-rolled Markdown→HTML (`src/markdown.ts`) — no external dependency, same choice as `agent_core/integrations/html_markdown.py` |
| 4 | Gutter decorations on high-impact lines | ✅ Built | `agent-cli context --local` (deterministic) → real unified-diff hunks parsed in `src/diffHunks.ts`, colored by the deterministic severity label |
| 5 | Local credential protection — no new credential handling | ✅ Built | Credentials resolve exactly as they do for `agent-cli` in a terminal |
| 6 | Fast context retrieval | ✅ Built | Gutter pass is the no-LLM `context` call; only the report pass spends tokens |
| 7 | Configurable CLI path / repo path / detection mode | ✅ Built | Extension settings |
| 8 | Marketplace publication | ❌ Not built | `F5` dev host or a manually built `.vsix` |
| 9 | Status bar / CodeLens entry points | ❌ Not built | Command palette only |

---

## Functional Behavior

```
developer runs "Run Change Impact"
  → agent-cli context --local   (deterministic, no model call)
      → gutter decorations on exactly the lines the diff touches
  → agent-cli impact --local    (model call)
      → report rendered in a side Webview
```

Two calls rather than one, deliberately: the cheap deterministic pass paints the editor
immediately, and the expensive pass fills the panel when it returns.

---

## Contracts

The extension's only contract with the platform is the `agent-cli` command surface and its
stdout. It parses `context`'s JSON and `impact`'s Markdown — so a change to either output
shape is a breaking change for the IDE client even though no TypeScript imports any Python.

---

## Risks & Open Questions

- Unversioned CLI-output coupling: nothing fails loudly if `agent-cli context`'s JSON keys
  change under the extension.
- Not published, so there is no upgrade path for a user who installs a `.vsix` by hand.
- No telemetry on whether the gutter decorations are actually used.

---

## Constitutional Alignment

| Constitution | Alignment |
|---|---|
| **Anti-bloat** | Thin client — the extension adds a surface, not a second implementation |
| **Simplicity** | No bundler-heavy toolchain, no external Markdown library |

---

## Success Criteria

- [x] Command runs from the palette against the open workspace
- [x] Gutter marks match the real diff hunks, not a heuristic
- [x] Report renders in a Webview
- [x] Compiles clean (`tsc`)
- [ ] Installable from the Marketplace

---

## Review Notes

Verify no agent reasoning has crept into TypeScript, and that `src/diffHunks.ts` still
parses real unified-diff hunks (a regression to "highlight every changed file" would be
invisible in a screenshot but wrong).
