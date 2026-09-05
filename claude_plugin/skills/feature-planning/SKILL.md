---
name: feature-planning
description: "Use when a user describes a feature they want in plain language and wants a spec + task breakdown before any code gets written — e.g. 'I want users to be able to X' / 'can you plan out Y'. Gathers repo context deterministically, then you (the current Claude Code session) ask at most 2-3 clarifying questions if needed and write the Spec Plan + Task File yourself. Pulled forward from the platform's Phase 2 into the six-agent wedge loop; the output feeds the feature-build skill."
disable-model-invocation: false
---

# Feature Planning

Native invocation: a deterministic script gathers Product Understanding context (and
falls back to the whole product constitution when no specific files are known yet), and
**you** — this conversation — turn the feature request into a Spec Plan and Task File,
asking clarifying questions first if the request is underspecified. Same pattern as the
`change-impact`/`code-correction` skills: a deterministic CLI step for context, native
reasoning for the actual planning — no nested `claude` CLI subprocess call.

**Repo profile:** if `.sdlc-agent*/AGENTS.md` exists at the repo root, read it first — it is the authoritative execution contract for this repository (build/test commands, local conventions) and, where it conflicts with anything else in this tree, this file wins.

## Prerequisites

- The target repo must be onboarded: `codebase-map.json` and
  `constitution/product/product-rules.md` must exist (`uv run agent-cli onboard-repo --repo-url
  <url>` if not).
- `agent-cli` must be installed from the pinned release ref (**not** an editable checkout):
  `pip install "agent-platform @ git+https://github.com/Mikhil1990/AI-Assisted-Software-Development@v0.6.1"`.
  See [the plugin README § Prerequisites](../../README.md#prerequisites) for the full list
  (`codebase-memory-mcp`, `AGENT_PLATFORM_API_URL` / `_PAT`, an onboarded repo);
  `agent-cli doctor` checks them. `agent-cli plan-context` does no LLM/network call — only
  reads the local codebase-map/product-rules files.

## Step 1 — gather context (deterministic, no LLM call)

```bash
uv run agent-cli plan-context \
  --repo-path /path/to/repo \
  --files src/Services/Ordering/OrderService.cs \
  --output plan-context.json
```

`--files` is optional — pass any files you already suspect are related (from earlier
conversation or a quick look at the repo) to scope the `product_understanding` field;
omit it and you'll still get `product_rules_full` (the whole product-rules.md) to ground
on.

## Step 2 — ask, don't assume

If the user pointed you at a feature request **document** (a PBI/ticket export, a written
spec draft, anything longer than a one-line description) rather than describing the
feature inline, Read that file first and treat its full contents as the request — don't
ask the user to re-type it.

If the feature request is vague about scope, acceptance criteria, or conflicts with
something in `product_rules_full`, ask the user directly — at most 2-3 targeted
questions, only for what you can't reasonably infer from the gathered context. Don't
interrogate for the sake of it; a clear request with obvious scope needs zero questions.

## Step 3 — write the Spec Plan and Task File yourself (native reasoning, no subprocess)

Once you have enough information, produce both, grounded only in real files/modules from
`product_understanding` (don't invent ones that aren't there):

- **Spec Plan** — goal, scope, acceptance criteria, explicit out-of-scope items.
- **Task File** — an ordered checklist of concrete implementation tasks, referencing real
  files/modules where possible, sized for the `feature-build` skill to implement as one
  patch.

Write both to files (e.g. `feature-plans/<slug>/spec.md` and
`feature-plans/<slug>/task.md` in the repo root) using the Write tool.

## Output

Show the user both documents and ask them to confirm/edit before treating the task file
as "approved" — this confirmation *is* the human approval gate before `feature-build`
acts on it, the same role conversational confirmation plays in the `code-correction`
skill's Step 4. Mention the file paths so they can edit `task.md` directly if they want
changes. Offer the `feature-build` skill as the natural next step once they approve.
