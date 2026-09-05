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
├── hooks/                            # ✅ first hook added 2026-09-06 (unit D9, ADR 0096 §7)
│   ├── hooks.json                    #    registers a SessionStart hook, no matcher
│   └── session_start_repo_profile.py #    points a session at .sdlc-agent*/AGENTS.md if present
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

**Status (2026-08-30) — released `v0.6.1`; unit R2 `built`.** `v0.6.0` shipped the release + install half. The remaining done-condition — the plugin *runs* from published source on a machine with no checkout — was closed by **unit R4 / spec [phase-b/18](../constitution/specs/phase-b/18-onboarding-is-job-a-only/spec-plan.md)** ([ADR 0056](../decisions/0056-onboarding-is-job-a-only-the-deploy-demo-scaffolding-is-retired.md)): `agent-cli deploy` (which shells to `scripts/bootstrap_repo.py`, never in the wheel, and carries the eShop fork / synthetic-breaking-change demo scaffolding) is **deleted**; the onboarding command is **`agent-cli onboard-repo`** (Job A: plain clone + isolated index + `product-rules.md`, no fork, no mutation). The codebase-map projector moved from `scripts/codebase_memory_to_codebase_map.py` (now a thin shim) into **`agent_core/context/codebase_map_project.py`** with an in-process `generate_map_file()`, so `onboard-repo` needs no `scripts/` path at runtime; `pyproject.toml` `packages.find` is unchanged — `scripts/` is still **not** packaged.

Locked pair re-cut as **`v0.6.1`** (commit `2fc98fe`; `plugin.json` / `pyproject.toml` / `agent_core.__version__` all `0.6.1`; marketplace `source.ref` `v0.6.1`, `source.sha` `2fc98fe…`). Verified **green on a clean no-checkout `python:3.12-slim-trixie` container** (bookworm's glibc 2.36 is too old for the `codebase-memory-mcp` binary) against the published tag + marketplace: marketplace add/install (→ plugin `0.6.1`, enabled), `pip install "agent-platform @ git+…@v0.6.1"` (→ `agent_core` `0.6.1`, `agent-cli --help` has **no `deploy`**), `agent-cli doctor` (per-prereq FAIL without creds / all-OK with), **`agent-cli onboard-repo --repo-url github.com/benjaminp/six --scan-root .` → exit 0 + map summary JSON** (`files 6, edges 3, entities 23`), one `change-impact` run (`agent-cli context` + impact report) → `agent-cli report-run` → the run in `GET /api/runs` with `initiated_by` (backend = host `agent-cli serve` + minted PAT). Container recipe: `scratchpad/Dockerfile.r2`.

The `name`/`version`/`description`/`author`/`repository`/`license` list above stands; `license` is now `LicenseRef-Proprietary` (SPDX-valid proprietary), not `UNLICENSED`.

**`v0.6.2` (2026-09-06, unit D9, phase-d/18 `tasks/05`, ADR 0096 §7) — first plugin hook.** `claude_plugin/hooks/hooks.json` registers one `SessionStart` hook (no matcher — fires every session) running `session_start_repo_profile.py`: it looks for a resolved `.sdlc-agent*/AGENTS.md` in the session's working tree and, if found, points the session at it via `hookSpecificOutput.additionalContext`; if absent it exits `0` with no stdout, so a tree this runtime never materialized into is never interrupted. `claude plugin validate --strict` passes. This is an affordance on top of the tool-neutral base path (materialization), never a capability of its own — all nine `claude_plugin/skills/*/SKILL.md` carry the same precedence line in prose (VD15 / ADR 0031), so the hook is not required for any behavior to work. Not yet re-cut as a locked-pair release (that release step is unit R2's, separate from this unit).

