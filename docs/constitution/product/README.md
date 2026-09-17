# Product Constitution — index

The **workshop**: the persistent, compounding environment an AI coding session loads before
touching this repository. Produced by Constitutional Discovery Mode
([`../coding-tool-prompt.md`](../coding-tool-prompt.md) §1) from repository evidence, **2026-08-22**.

The core constitution (`../00`–`../99`) says *how to ask and decide* — it is product-neutral.
This folder says *what is true here*: the layout, where knowledge lives, the procedures that
recur, and the boundaries. Load both.

| File | What it holds | Read it when |
|---|---|---|
| [product-rules.md](product-rules.md) | Overview · repository layout · knowledge map · data rules · API rules · guardrail summary · change-impact hints | Always — read whole as prompt context |
| [knowledge-architecture.md](knowledge-architecture.md) | The three indexes, lookup order, domain→document routing, docs layering law | Before searching for anything |
| [guardrails.md](guardrails.md) | Full Always Do / Ask First / Never Do with rationale + escalation protocol | Before acting autonomously |
| [skills-handbook.md](skills-handbook.md) | S1–S11 procedures for recurring tasks | Before a task you've done before |
| [map/](map/README.md) | **The implementation graph** — feature→file, module edges, runtime flows, data contracts, public surfaces | Before changing code, or when asking "what breaks if I touch this?" |

## Load order

Load order = table order for a first read: `guardrails.md` → `product-rules.md` →
`knowledge-architecture.md` → `skills-handbook.md` → `map/`.

## Scope

Governs **this** repository (the agent platform). Onboarding does not write a constitution into a
customer's git — see [skills-handbook.md](skills-handbook.md) §S7; decision record P-01 in
[product-rules.md](product-rules.md).

## Not this folder: `docs/product/`

[`docs/product/`](../../product/hitl-decision-model.md) answers **who decides what** on *this*
platform ([ADR 0004](../../decisions/0004-docs-layered-by-volatility-and-audience.md),
[ADR 0003](../../decisions/0003-persona-based-approval-routing.md)): personas, HITL gates, the
approval schema, journeys. It is not a second product constitution, and it is not the customer
template. Load it when the question is a gate, a persona, or an approval — not when the question is
how to edit this tree. The two folders share a name; they do not share a job.

## Not the join

This folder does **not** connect other repositories of the same product. Sibling services, how
pieces fit, and which repo owns which building block live on the **product brain** (for us:
[`docs/architecture/`](../../architecture/01-introduction-and-goals.md); for a customer: the hosted
arc42 set). See [future-activities.md](../../../vision/future-activities.md) F. Do not add a
sibling-repo roster here.

## Maintenance

- Update when a **seam**, a directory boundary, a doc-routing rule, or a guardrail actually
  changes — not on every commit.
- Guardrails are duplicated between `product-rules.md` §6 (summary agents read whole) and
  `guardrails.md` (full, with rationale). Change both, deliberately.
- Never edit the core constitution files to make a product rule fit; add the product rule here.
- Open decisions live in `product-rules.md`; resolve them there rather than in prose elsewhere.
