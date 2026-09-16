# Audit brief — how does the Claude plugin actually work with our app? (trace, explain, prove)

**Hand this file to the coding tool in a NEW session. Scope: explanation + code-verified trace —
no code changes.** Output: `plugin-app-integration-audit-report.md` (format in §5).

## 0. What the owner is asking

The owner knows the pieces exist (hosted web app, Claude Code plugin, VS Code extension,
`agent-cli`), but has never seen the **whole user workflow in one place**: what actually happens,
in what order, who talks to what, and where each step's evidence lives in the code. Past reviews
kept finding broken *joins* between units — so this session's job is to make the joins visible
and prove each one, not to summarize docs.

**Deliverable: a narrated walkthrough of concrete user stories as numbered sequences of events,
where every step is backed by code (file:line) and, where cheap, real executed output.**

## 1. Ground rules

- **Code backs every claim.** Every step in every sequence names the surface, the function, and
  `file:line`. If a step is only true in a doc and not in code, mark it `doc-only` — that is a
  finding, not a footnote.
- **Real signals where cheap.** Running `uv run agent-cli --help`, the plugin's
  `claude plugin validate --strict`, listing the plugin's commands/skills, and dry-running
  read-only CLI helpers against a scratch org are encouraged and their output pasted. Never
  fabricate output; anything not run goes under **Unverified** with the reason.
- **Read first, then trace:** `CLAUDE.md` §1 and §7; `docs/constitution/product/map/01-feature-map.md`,
  `02-module-graph.md`, `05-surface-map.md` (the route and contract tables); ADRs **0030, 0031,
  0044, 0065, 0070, 0078/0079**; `docs/status/plugin-packaging.md`; the plugin's
  `claude_plugin/` tree (skills, hooks, commands) and `vscode_extension/src/types.ts` for what
  the extension assumes.
- **Two operating modes color everything** (`org_runtime_config.deployment_model`):
  **A — customer's infra**: personas work in Claude Code, their tokens, results sync to the app.
  **B — VyomGrid-hosted**: personas press buttons in the app (often on a phone); hosted infra
  executes. Each sequence must state, per step, which mode's side of the line it sits on.
- **Never read answers from `docs/archive/`.** Follow the repo's session rules (`CLAUDE.md` §1).

## 2. The sequences to produce (all five, none skipped)

For each: a numbered **sequence of events** — actor (Developer / PM on phone / Claude Code /
plugin / agent-cli / hosted app / hosted worker / LLM), what happens, the exact code path, what
is stored, what the user sees next, and the failure mode if that step fails.

1. **"A developer connects the first repo"** — org created → plugin installed / `agent-cli`
   auth → repo connected (local vs hosted execution mode, ADR 0070) → first read/map build →
   AI-led understanding (whose tokens in each mode?) → questions asked → answers → baseline
   sections drafted. Show where `deployment_model` is decided along the way and what the
   checklist shows while waiting on the runtime.
2. **"A developer pushes a PR"** (Mode A org) — GitHub webhook arrives at the hosted app → what
   the skip-if-`A` logic does (`azure_functions.py`) → what, if anything, tells the developer's
   Claude Code to review locally → how the local review's result gets back into the app
   (`report-run` / spool flush) → where it becomes visible (Activity, PR comment).
3. **"A PM requests a feature from the app on their phone"** (Mode B org) — work request →
   dossier opens → level-1 decision gate → per-repo hand-off → hosted worker executes via the
   six agents (LLMClient/Fireworks) → approvals needed mid-flight → close: predicted-vs-actual,
   drift question to the signer. Mark every human touchpoint and every gate.
4. **"The same feature, but the org is Mode A"** — what changes? Which steps the plugin's skills
   execute in Claude Code instead, how the hand-off document/packet reaches the developer's
   machine, and how results return. Call out anything that **only** works hosted (a step with
   no plugin-side equivalent is a finding).
5. **"An incident arrives"** — observability connector notifies (push-triggered, ADR 0068) →
   bounded enrichment → incident-learning agent → what lands in the app and what (if anything)
   a Mode A developer is asked to do locally.

## 3. Cross-cutting questions the sequences must answer

- **Install → auth → org binding:** the exact chain from "customer installs our plugin" to
  "this Claude Code session is bound to an org" — token/PAT, Auth0, org scoping (ADR 0032:
  all surfaces authenticate through the hosted app). Include the unpublished-plugin status
  (`direction-wedge.md`: the plugin exists but is unpublished) as a deployment-reality note.
- **Context provisioning:** when Claude Code runs a skill, where does its context come from?
  (`agent-cli context`/`plan-context`, packets ADR 0099–0104, repo profile materialized to
  `.sdlc-agent/AGENTS.md`, how-to/brain subscription per ADR 0096.) List anything a
  plugin-side skill needs that it cannot fetch from the customer's machine.
- **Return path:** every channel results flow back through (`POST /api/runs`, spool, packet
  writes, PR comments) and each one's offline behavior (spool → flush).
- **The mode switch:** at which steps does code read `deployment_model`, and where does the
  sequence silently assume Mode B? (Cross-check against
  `deployment-model-workflow-audit-brief.md` findings if that audit has already run.)

## 4. Report format

1. **The five sequences** — numbered event lists as specified in §2, each ending with a small
   "who executes what, whose tokens" summary line per mode.
2. **One ASCII diagram** — the whole loop: customer machine (Claude Code + plugin) ↔ hosted app
   ↔ hosted worker ↔ LLM providers ↔ customer cloud, with the A/B split marked on the arrows.
3. **Findings** — anything `doc-only`, broken, mode-assuming, or unreachable, each with
   file:line evidence and severity (`breaks-silently` / `context-gap` / `doc-only` / `cosmetic`).
4. **Unverified** — what could not be executed or confirmed, and why.
5. **One-paragraph plain-language answer** to §0, written so the owner can quote it.

## 5. Constraints

- Review/explain only: no code changes, no commits, no branches (repo rules: K7/K8/N18).
- Do not re-open settled decisions in `deployment-model-fix-brief.md` §3; explain the system
  as it is, flag the gaps.
- Honesty over completeness: a sequence step you cannot prove is worth more marked `doc-only`
  than proven by vibes.
