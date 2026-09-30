# Level 3 — Built agent blackboxes

*arc42 section 5, level 3. One page per agent **as built today**, decomposing
[../05-building-block-view.md](../05-building-block-view.md) § Level 2a.*

Each page uses the same shape: purpose · trigger · inputs · outputs · algorithm · HITL · gaps.

| Agent | Page | Deterministic? | Creates an approval? |
|---|---|---|---|
| Product Understanding | [product-understanding.md](product-understanding.md) | fully — no LLM call | no |
| Change Impact Analysis | [change-impact-analysis.md](change-impact-analysis.md) | score yes, narrative no | no (may trigger one) |
| Incident Learning | [incident-learning.md](incident-learning.md) | fully — no LLM call | no |
| Code Correction | [code-correction.md](code-correction.md) | no | **yes** — patch + PR |
| Feature Planning | [feature-planning.md](feature-planning.md) | context yes, plan no | ⬜ should, doesn't |
| Feature Build | [feature-build.md](feature-build.md) | no | **yes** — PR (via Code Correction's path) |
| Infrastructure (Track C) | [infrastructure.md](infrastructure.md) | read yes, narration no | R7 propose — **yes** (`cloud_change` gate) |
| DevOps (Track C) | [devops.md](devops.md) | read + re-run proposal yes, narration no | re-run / author — **yes** (`cloud_change` gate) |
| SRE (Track C) | [sre.md](sre.md) | collector yes, digest no | **no** — problem-finder, opens no gate |
| QE (unit U17) | [qa-engineering.md](qa-engineering.md) | no | **no** — drafts the existing `test_plan` gate, opens none of its own |
| PR goal review (ADR 0230) | [pr-goal-review.md](pr-goal-review.md) | diff cut + recommendation yes, verdicts no | **no** — advisory; posts one PR comment, never holds the close |

**Not covered here:** the long-term specs for these same agents live in
[../../vision/components/](../../vision/components/README.md) and describe capabilities well beyond
what is built. When the two disagree, this folder is what the code does.
