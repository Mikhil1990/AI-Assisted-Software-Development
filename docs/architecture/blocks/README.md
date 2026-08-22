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

**Not covered here:** the long-term specs for these same agents live in
[../../vision/components/](../../vision/components/README.md) and describe capabilities well beyond
what is built. When the two disagree, this folder is what the code does.
