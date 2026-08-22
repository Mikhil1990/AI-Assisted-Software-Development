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

**Publish path (once the wedge works end-to-end):** push to a public GitHub repo → users install via `claude plugin add github:<user>/<repo>`, or submit to the `claude-community` marketplace (platform.claude.com/plugins/submit) for `/plugin install` discoverability. Not needed until local testing (`claude --plugin-dir`) proves the loop works — don't build for publish before that.

