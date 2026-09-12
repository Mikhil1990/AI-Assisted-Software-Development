---
name: local-onboard
description: "Use when a user wants to connect the current repository to the VyomGrid hosted platform in local mode after already installing this plugin — e.g. 'onboard this repo', 'set up VyomGrid here', 'run agent-cli onboard-repo for me'. Chains the remaining manual install/setup steps (pip install the pinned agent-platform package, agent-cli doctor, agent-cli onboard-repo) into one pass. Does not install the plugin itself — `claude plugin marketplace add` / `claude plugin install` must already have been run by hand, since that's how this skill got here."
disable-model-invocation: false
---

# Local Onboard

Collapses the local-onboarding steps that are still manual after this plugin is installed
(`claude_plugin/README.md` § Prerequisites / `docs/help/onboarding.md` § 3) into one pass a
Claude Code session runs on request. It does **not** run `claude plugin marketplace add` /
`claude plugin install` — you already ran those to get this skill in the first place, so
they stay a one-time manual step, not something this skill can bootstrap itself.

**Repo profile:** if `.sdlc-agent*/AGENTS.md` exists at the repo root, read it first — it is
the authoritative execution contract for this repository and, where it conflicts with
anything else here, it wins.

## What's actually left to automate

Of the four prerequisites in the README, one genuinely cannot be scripted:

- `AGENT_PLATFORM_PAT` — the user must sign in to the hosted app and mint this themselves
  (**Settings → Personal Access Tokens**). Nothing running locally can prove who they are.
  Ask for it if it isn't already set; do not guess or invent one.
- `AGENT_PLATFORM_API_URL` — defaults to `https://app.vyomgrid.com` as of this skill; only
  ask about it if the user says they're pointing at a self-hosted deployment.
- `codebase-memory-mcp` on `PATH` and the pinned `agent-platform` package — both installable
  by a command, which is what this skill runs.

## Step 0 — check for the PAT

```bash
echo "${AGENT_PLATFORM_PAT:+set}"
```

If empty, stop and ask the user to mint one at `https://app.vyomgrid.com` → **Settings →
Personal Access Tokens**, then export it (`export AGENT_PLATFORM_PAT=...`) and re-run this
skill. Do not proceed without it — every later step fails closed on a missing PAT anyway
(there is no offline override).

## Step 1 — install the pinned `agent-platform` package

Read the exact pinned install command from this plugin's own README rather than retyping a
version here — the two must never drift apart (ADR 0052 §3, the locked-pair release):

```bash
grep '^   pip install "agent-platform @ git+' "${CLAUDE_PLUGIN_ROOT}/README.md"
```

Run the line that command prints, verbatim.

## Step 2 — preflight check

```bash
agent-cli doctor --repo-path .
```

Report every `[FAIL]` line to the user. `codebase-memory-mcp on PATH` failing is common on a
first run — if so, tell the user this plugin only checks for it (per the README, it's
"installed separately, not bundled") and ask them how they'd like to install it before
continuing; don't guess a package manager for them.

## Step 3 — onboard this repository

Needs the org's `--org-id` and this repo connection's `--connection-id` — both come from
**Settings → Connected Repositories → Connect Repo** (Local Mode) in the web app. Ask the
user for them if not already known; do not invent placeholders.

```bash
agent-cli onboard-repo --repo-path . --org-id "<org id>" --connection-id "<connection id>"
```

## Step 4 — report back

On success, `codebase-map.json` now exists at the repo root. Tell the user this, and point
them at the **Approval Inbox** in the web app to review and **Ratify Profile** — the same
last step `docs/help/onboarding.md` describes. This skill's job ends here; the six loop
skills (`product-understanding`, `change-impact`, …) are what they'd run next.
