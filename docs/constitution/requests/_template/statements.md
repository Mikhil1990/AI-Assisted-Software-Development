# Statements — request NN

Every statement the owner makes about this request is recorded here, prompted or not, in their exact
words, in the same session. Capture is not filtering: the owner strikes noise at read-back.

**Row format (the gate `scripts/hooks/request_gate.py` parses it):**

- `#`: a sequential integer. Never renumber rows.
- `verbatim`: the owner's exact words. Where the words were rebuilt from memory or a ledger
  paraphrase, start with `reconstructed — confirm:`.
- `outcome`: one of
  - `landed <file#section>`
  - `deferred <why>`
  - `rejected <why>`
  - `struck` (the owner called it noise)
  - left empty until dispositioned
- `read-back`: `✓ YYYY-MM-DD` once the owner has confirmed the row in the read-back message.
  Left empty until then.

A spec under this request may not be `decisions-closed` or `built` while any row lacks an outcome
or a ✓.

## Read-back message (one per request, before any spec flips)

For each row, send the verbatim text, where it landed (`file#section`), and the sentence as
recorded there. The owner confirms or corrects every row in one reply.

| # | date | verbatim | outcome | read-back |
|---|---|---|---|---|
| 1 | YYYY-MM-DD | "<exact words>" | | |
