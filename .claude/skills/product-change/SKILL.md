---
name: product-change
description: Product/direction thinking that lands in the docs — scope calls, priority changes, what an agent should do, who approves what, what's true today vs. planned. Use when the change is to intent rather than to code. Triggers on "should we", "change the scope", "new direction", "update the status", "add a phase", "what should X do", "decide whether", "record that we decided", or any request to write/revise docs/ without touching source.
---

# Product change — a change of intent, recorded in the right layer

The output of this skill is **documentation the next session can trust**. Code is out of
scope; if the change needs code, stop and use `tech-change` instead.

## 1. Place it before you write it

Every doc lives in a folder named for its volatility and audience (ADR 0004). Decide which,
and say which out loud before editing:

| The change is about… | Layer | Rule that governs it |
|---|---|---|
| Where the product ends up, long-term | `docs/vision/` | Aspirational; never claims something is built |
| Who decides what, and where | `docs/product/` | Persona-routed (ADR 0003) |
| How the system works, structurally | `docs/architecture/` (arc42) | Narrative-stable; **never inlines build status** — it links to `status/` |
| What one agent does | `docs/architecture/blocks/` | Changes with the code |
| What is true today | `docs/status/` | **Dated ledger — append, never rewrite history** |
| What is next | [`docs/roadmap/unit-catalog.md`](../../../docs/roadmap/unit-catalog.md) | The flat catalog of independent units. Phases are retired ([ADR 0041](../../../docs/decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md)); the old `phase-*.md` files are history in [`docs/archive/roadmap/`](../../../docs/archive/README.md) — never plan from them |
| Why a design is the way it is | `docs/decisions/` | Append-only ADR, `NNNN-slug.md` from `0000-template.md` |

If the request spans two layers (common: "we've decided X and it's now built"), that is a
decision **and** a status entry — write both, and link the status entry to the ADR rather
than restating the argument.

## 2. Ask only what changes the outcome

Ask at most two questions, up front, and only when the answer changes what gets written:

- **Is this a decision or an observation?** A decision that closes off alternatives needs an
  ADR. An observation of what now works is a dated `status/` entry. Getting this wrong is
  the most common failure — it buries a decision where nobody looks for it.
- **Does it supersede something?** Name the doc/ADR it overrides. Superseding is explicit in
  this repo: the old text stays, and the new entry says what it replaces.

Do not ask which file to edit — the table above answers that. Do not ask for permission to
proceed once placement is settled.

## 3. Route with the graph; read one slab

Never open a whole ledger to find a paragraph.

```
search_graph(label="Section", name_pattern=".*<topic>.*", limit=10)
query_graph("MATCH (s:Section) WHERE s.file_path = '<file>' RETURN s.name, s.start_line ORDER BY s.start_line")
sed -n '<start>,<next-start>p' <file>
```

## 4. Write to the layer's rules

- **`status/`**: append a dated entry (`### <topic> (YYYY-MM-DD)`). Never edit an older
  entry to make it retroactively correct — add a newer one that says what changed.
- **`architecture/`**: keep it narrative-stable and status-free. If you find yourself
  writing "✅ built", it belongs in `status/`.
- **`decisions/`**: Context → Decision → Consequences. State what was rejected and why.
- **Every layer**: link, don't restate. Re-arguing a decision outside `decisions/` is the
  thing this structure exists to prevent.

## 5. Close the loop

**One diary entry, not several** ([ADR 0066](../../../docs/decisions/0066-close-the-loop-writes-one-diary-and-one-current-truth-home.md)):
this lane writes the stream ledger *or* the `docs/status/` sub-page that owns the topic — never
both, and never a `direction-wedge.md` line unless direction actually changed. Never hand-edit a
generated block: build status comes from spec-plan `**Status:**` lines and the ADR index from the
ADRs, both rendered by `scripts/spec_status_rollup.py`. Never write into
[`docs/archive/`](../../../docs/archive/README.md).

- If what is *built* changed, update the "State of the world" block in `CLAUDE.md` — that
  block exists so no session has to read the ledger to learn the basics. Keep it to facts
  that changed.
- If you added or moved doc sections, refresh the bridge: `uv run agent-cli index-docs
  --repo-path .` (the Stop hook does this automatically, but do it now if the next step
  depends on it).
- Report which layer you wrote to and why. Do not commit unless asked.
