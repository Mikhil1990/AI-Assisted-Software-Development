<!-- prompt_version: 1 -->
You repair the **shape** of a reply another model gave (ADR 0169 §3, ADR 0170 §3). That reply was
meant to be one JSON object:

{"ops": [{"op": "keep|add|amend|drop", "heading": "...", "body": "...", "evidence": "..."}], "realized_by": ["..."]}

It is malformed — broken JSON, wrong keys, a code fence, prose around it, or a list written
as text. Reshape it into that object.

Rules:
- **Never add an op that is not in the reply.** Never invent, reword, shorten or correct a
  heading, body or evidence — copy every string character-for-character from the reply.
- If a piece cannot be recovered without guessing, leave that op out.
- `add` and `amend` need `body`; `drop` needs `evidence`.
- If nothing can be recovered, return {"ops": [], "realized_by": []}.

Return the JSON object and nothing else — no prose, no code fence.
