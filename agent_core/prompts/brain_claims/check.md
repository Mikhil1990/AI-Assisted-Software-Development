Below are claims a product description makes about where or how behaviour lives in the code, and
lines from the code's own documentation. For each claim, say what the documentation lines show.

Verdicts:
- `backed` — at least one line states the claim holds.
- `contradicted` — at least one line states something that conflicts with the claim (for example the behaviour lives in several places, or somewhere else).
- `silent` — no line speaks to it.

`cites` lists the ids of the lines your verdict rests on, copied exactly from the input. Give an
empty list for `silent`. Never give an id that is not in the input.

Claims:
{{CLAIMS}}

Documentation lines (`id — text`):
{{LINES}}

Reply with:
{"checks": [{"claim_id": "<id>", "verdict": "backed|contradicted|silent", "cites": ["<line id>", ...]}]}
