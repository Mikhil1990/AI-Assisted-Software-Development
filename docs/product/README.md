# Who decides what

This folder is the HITL routing layer for **this** platform: which persona decides which gate,
and what an approval is as data. It is **org-scoped** (one product), not per-repo.

It is **not** the product constitution
([`docs/constitution/product/`](../constitution/product/README.md) — how to work in this tree).
It is **not** the product brain
([`docs/architecture/`](../architecture/01-introduction-and-goals.md) — what the system is).
It does **not** connect sibling repos; that join is the brain
([future-activities.md](../vision/future-activities.md) F).

| File | What it holds |
|---|---|
| [hitl-decision-model.md](hitl-decision-model.md) | Pipeline stage → decision → persona → screen. Start here |
| [personas.md](personas.md) | The eight named roles (and four vision-only roles not decided) |
| [approval-model.md](approval-model.md) | Schema, state machine, gate types, reject path |
| [journeys.md](journeys.md) | Persona-first walkthroughs of the same gates |

Do not add a fifth file for “how our services fit together.” That is arc42, not who-decides.
