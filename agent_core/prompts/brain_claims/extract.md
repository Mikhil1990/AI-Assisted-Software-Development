Below is one section of a product description, split into units. Each unit is a glossary term or a
`##` subsection. Pick out every statement that is about the CODE.

Kinds:
- `name` — a class, interface, function, command or environment-variable identifier. `target` is the identifier exactly as written.
- `route` — an HTTP path, with its method if written (`POST /api/events`). `target` is that route.
- `where` — a statement of where or how behaviour lives or flows: "in one place", "all X go through Y", "only Y does Z", "X is persisted by Y". `target` is empty.
- `table` — a database table. `target` is the table name.

Do NOT return: goals, personas, who approves, business rules, or any statement that is not about the
code. Do NOT return a line already worded as a plan (starts with `Planned:` or is in the future tense: "will", "is going to", "planned").

Each claim carries `unit_key` (the unit's term or heading, exactly as given) and `quote` (the exact
words from that unit's text that make the claim; verbatim, one sentence or shorter). One statement
can yield a `name` claim and a `where` claim.

Section {{SECTION}} units:
{{UNITS}}

Reply with:
{"claims": [{"kind": "name|route|where|table", "unit_key": "<unit>", "quote": "<verbatim>", "target": "<identifier, route, table, or empty>"}]}
Reply {"claims": []} when there are none.
