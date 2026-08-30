> Part of [status/current-implementation.md](current-implementation.md) — split out 2026-08-22 so an agent can read one section instead of the whole ledger.

# Claude Code plugin structure

The wedge ships as **one plugin containing six skills** (one per agent), not six separate plugins — they share context (Product Understanding feeds the other five) and should install/version together. `feature-planning` and `feature-build` were added 2026-08-16 (see "six-agent closed loop" above) and are now built.

```
claude_plugin/                        # new top-level dir, sibling to agent_core/
├── .claude-plugin/
│   └── plugin.json                   # ONLY file in this folder — no skills/agents/hooks here
├── skills/
│   ├── product-understanding/
│   │   └── SKILL.md
│   ├── change-impact/
│   │   └── SKILL.md
│   ├── incident-learning/
│   │   └── SKILL.md
│   ├── code-correction/
│   │   └── SKILL.md
│   ├── feature-planning/             # ✅ built 2026-08-16
│   │   └── SKILL.md
│   └── feature-build/                # ✅ built 2026-08-16
│       └── SKILL.md
├── agents/                           # optional — dedicated subagents, if needed later
├── hooks/                            # optional — not needed for the wedge
├── .mcp.json                         # optional — only if agents are exposed as an MCP server; not required to start
└── README.md                         # public docs: prerequisites, commands, usage examples
```

**Rules that are easy to get wrong** (per Anthropic's plugin spec — enforce these during build, they're a common mistake):
- Only `plugin.json` goes inside `.claude-plugin/`. `skills/`, `agents/`, `hooks/` all live at the plugin root, *not* nested inside `.claude-plugin/`.
- `plugin.json` needs `name`, `version`, `description`, `author`, `repository`, `license` — this is marketplace metadata, not agent config.
- Each skill is `skills/<skill-name>/SKILL.md` with YAML frontmatter (`description`, `disable-model-invocation`) — the agent's actual prompt/instructions are the markdown body, not the frontmatter.

**Local dev/test loop:**
1. `claude --plugin-dir /path/to/claude_plugin` — fastest iteration; invoke skills as `/claude_plugin:change-impact` etc.
2. `/plugin marketplace add /path/to/claude_plugin` then `/plugin install <name>` — tests real install behavior; `/reload-plugins` after live edits.
3. `claude plugin validate /path/to/claude_plugin` — run before every publish; catches schema errors, misplaced files, missing manifest fields.

**Publish path — private, org-scoped marketplace** ([ADR 0052](../decisions/0052-runtime-distribution-is-a-private-org-scoped-marketplace.md), unit R2 / spec [phase-b/16](../constitution/specs/phase-b/16-publish-runtime-distribution/spec-plan.md)):

- **Not** a public GitHub repo, **not** a `claude-community` submission, **not** PyPI, **not** open-sourcing — each re-exposes platform source ahead of [ADR 0033](../decisions/0033-wedge-proven-threshold-is-one-external-org-connected-and-running.md)'s unmet threshold.
- Distribution is a **separate private repo `Mikhil1990/sdlc-agent-loop-marketplace`** carrying only `.claude-plugin/marketplace.json` + a pinned release reference. A connected org is granted read access to it — and, because the plugin's `git-subdir` source and the `agent-platform` package both live in this monorepo, **read access to the monorepo itself** ([ADR 0054](../decisions/0054-connected-orgs-get-read-access-to-the-monorepo-for-runtime-resolution.md), amends ADR 0052 §1).
- Install: `claude plugin marketplace add Mikhil1990/sdlc-agent-loop-marketplace` → `claude plugin install sdlc-agent-loop@sdlc-agent-loop-marketplace`.
- Runtime package: `pip install "agent-platform @ git+https://github.com/Mikhil1990/AI-Assisted-Software-Development@<release-tag>"` (pinned Git ref, resolved over the same org-scoped git credential). `pyproject.toml` fixed to package all `agent_core` subpackages + `prompts/**/*.md` (was a flat `packages` list that broke non-editable installs).
- **Locked-pair release:** one git tag `v<version>` fixes `plugin.json` `version`, the `agent-platform` version the SKILL prerequisites pin, and `marketplace.json`'s `source.ref`/`source.sha` (ADR 0052 §3). **`build/` and `*.egg-info/` must stay out of git** — a stale committed `build/lib/` tree makes setuptools ship old sources in the wheel built from a tag (caught 2026-08-30; `.gitignore` now excludes them).
- Preflight: `agent-cli doctor --repo-path <repo>` reports missing prerequisites (`codebase-memory-mcp` on `PATH`, `AGENT_PLATFORM_API_URL`/`_PAT`, onboarded repo).

**Status (2026-08-30) — released `v0.6.0`.** Tasks 01–02 built and verified. Task 03's **release + install half is done**: tag `v0.6.0` (commit `5624be9`) cut and pushed; private marketplace repo `Mikhil1990/sdlc-agent-loop-marketplace` published; on a clean `python:3.12-slim` container with **no repo checkout** — `claude plugin marketplace add`/`install` (→ plugin `0.6.0`, enabled), `pip install "agent-platform @ git+…@v0.6.0"` (→ `agent_core` `0.6.0`, all subpackages + `prompts/` import), `agent-cli doctor` (FAILs per missing prereq without creds, all-OK with), and `agent-cli report-run` → the run appears in `GET /api/runs` with `initiated_by` populated (backend = a local `agent-cli serve` + minted PAT). Task 03's **onboard + real skill-run half is deferred** to a new unit: `agent-cli deploy` cannot run from a no-checkout install (it shells out to `scripts/bootstrap_repo.py`, which the wheel never contains) and still carries the fork / synthetic-breaking-change demo scaffolding — the connected-org path is `agent-cli onboard-repo` (Job A only), and retiring the demo tool needs an ADR. Spec stays `partial`.

The `name`/`version`/`description`/`author`/`repository`/`license` list above stands; `license` is now `LicenseRef-Proprietary` (SPDX-valid proprietary), not `UNLICENSED`.

