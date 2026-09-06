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

## Step 0 — admit the input packet (required, fails closed)

Feature Planning consumes a signed **`feature_intent`** packet — the Business
Stakeholder's ratified statement of what they want (unit D11,
[ADR 0101](../../../docs/decisions/0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md)).
Ask the user for its id and check it **before anything else** — this reaches the same one
validation function the headless `agent-cli build` path uses, never a second copy:

```bash
uv run agent-cli admit-packet --packet-id <feature_intent packet id> --expected-type feature_intent
```

If the feature has a **Feature Dossier**, admit its **whole ratified required set in one
call** instead — one command however many personas the architect ratified, and the skill
needs to know no persona vocabulary (unit D13,
[ADR 0103](../../../docs/decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §1):

```bash
uv run agent-cli admit-packet --dossier-id <dossier id>
```

Exit 0 ⇒ every ratified packet is admitted (or the ratified set is empty — proceed).
Non-zero ⇒ the refusal names the **first** failing type; relay it verbatim. A dossier
whose level-1 gate has not been approved has no ratified set and is refused — approve
level 1 first.

- **Exit 0** → proceed. If the line says the packet is a human-declared `absent`, continue
  anyway, but tell the user the resulting feature will read **yellow**
  ([ADR 0099](../../../docs/decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md) §4) —
  never blocked.
- **Non-zero** → **stop and relay the refusal to the user verbatim.** It names the required
  packet type, the persona who owes it (`business_stakeholder`), that persona's assignment,
  and the three ways through: **sign it** (a human with that slot signs the packet),
  **upload it** (the customer produced the document themselves), or **declare it `absent`**
  (the customer declined the step — the feature then reads yellow, never blocked). Do not
  plan without one; there is no skip, force or offline flag.

If the user has no packet id and this repo is not connected to a hosted app, Feature
Planning cannot run — the check fails closed with no offline override, and that cost is
accepted (ADR 0101 §2 / VD3).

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

## Multi-repo features — the level-2 session (unit D13, ADR 0103 §5)

When a feature's Feature Dossier scopes it across **more than one repo** (a level-1
decision named several `repo_connection_id`s), each repo's plan runs as its **own**
`agent-cli level-2` invocation — never this skill's Step 0/1/3 directly, and never
`agent-cli plan` — one door, always (ADR 0031):

```bash
uv run agent-cli level-2 \
  --handoff-packet-id <this repo's signed repo_handoff packet id> \
  --repo-connection-id <this repo's connection id> \
  --repo-path /path/to/this/repo
```

This is enqueued **once per repo** automatically when a human approves the dossier's
`level_1_decision` gate — you would only run it by hand to retry or inspect one repo's
session. It admits the hand-off **keyed on that repo's connection** (another repo's
packet id is refused, `wrong_addressee`), plans against the hand-off's `slice` and
`seam_contracts` — not the whole feature description — and produces **that repo's own**
`feature_spec`, which opens the identical `feature_spec_build` gate and is admitted by
the per-repo `agent-cli build --dossier-id` unchanged. Non-zero exit → relay the refusal
verbatim, same shape as Step 0 above.
