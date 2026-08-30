# Agent Platform: Change Impact (VS Code extension)

Case 2's IDE path (`docs/roadmap/implementation-plan.md` § Phase 1, "Bold Team / Anti-Bot
(On-Demand IDE Check)") — a thin client, not a reimplementation: it shells out to the
same `agent-cli` used from a terminal, and only handles rendering.

## What it does

Command **"Agent Platform: Run Change Impact Analysis"**:

1. Runs `agent-cli context --local` (deterministic, no LLM call) to get the diff and
   Product Understanding context, then gutter-decorates exactly the lines the diff
   touches — parsed from the real unified-diff hunks in that JSON's `git_diff` field
   (`src/diffHunks.ts`), not guessed from report prose. Decoration color follows the
   diff's deterministic blast-radius severity (`product_understanding.blast_radius_score
   .severity_label` — see `docs/roadmap/implementation-plan.md` § Phase 1 planned enhancements):
   red/yellow/green for 🔴/🟡/🟢.
2. Runs `agent-cli impact --local` (the real LLM-calling report) and renders the
   resulting Markdown in a side-by-side Webview panel, via a small hand-rolled
   Markdown->HTML converter (`src/markdown.ts` — no bundled markdown-it dependency,
   same "good enough, no external dep" choice as
   `agent_core/integrations/html_markdown.py`'s HTML->Markdown converter for synced
   docs, just the other direction).

Command **"Agent Platform: Clear Change Impact Decorations"** removes the gutter
highlights without needing to re-run analysis.

## Settings

| Setting | Default | Purpose |
|---|---|---|
| `agentPlatform.agentCliCommand` | `agent-cli` | Override to e.g. `uv run agent-cli` if running from an `agent-platform` checkout instead of a global install. |
| `agentPlatform.repoPath` | `""` (uses the open workspace folder) | The onboarded target repo — needs `codebase-map.json` + `constitution/product/product-rules.md` (`agent-cli onboard-repo` first if not onboarded yet). |
| `agentPlatform.detectionMode` | `""` (balanced) | Optional `coverage`/`precision` passed to `agent-cli impact --detection-mode`. |

Credentials for the LLM call are resolved exactly the way they are for `agent-cli`
itself from a terminal (env vars / `config/local.json`) — this extension doesn't add or
change any credential handling.

## Dev loop

```bash
npm install
npm run compile      # or `npm run watch` for incremental rebuilds
```

Then press `F5` in VS Code (with this folder open) to launch an Extension Development
Host with the extension loaded — no packaging step needed for local iteration.

To build a shareable `.vsix`:

```bash
npx vsce package
```

## Known gaps

- No status bar indicator or CodeLens — only the command palette entry point.
- Decoration granularity is per-diff, not per-file: the whole diff gets one severity
  color (from the deterministic blast-radius score, which is diff-wide), not a
  different color per touched file even though some files may be more central to the
  blast radius than others (`blast_radius_score.keystones_touched` has that
  file-level detail but isn't used for per-file coloring yet).
- Not published to the VS Code Marketplace — install via `F5` (dev) or a manually built
  `.vsix` (`code --install-extension agent-platform-change-impact-0.1.0.vsix`) for now.
