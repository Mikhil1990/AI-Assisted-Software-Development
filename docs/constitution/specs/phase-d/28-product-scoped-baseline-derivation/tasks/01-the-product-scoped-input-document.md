# Task 01 — The product-scoped input document for sections 01/03/12

**Spec:** [phase-d/28](../spec-plan.md) · gap G4 · stream `agent-context`
**Governing ADR:** [0135](../../../../../decisions/0135-the-product-description-is-derived-from-product-scoped-stored-inputs-not-from-one-repositorys-clone.md) §1, §4, §6
**Session unit:** this task file alone. **No migration** (VD8).

---

## ⚠️ Before you start

- Read ADR 0135 §1 and §4, and this spec's **Review Notes 2, 3 and 5** — they are what separates a
  correct input document from one that reintroduces the digest thrash by a different route.
- Read `agent_core/baseline_deriver.py:99–204` — `_roster_input_document` and
  `assemble_input_document`. **The shape you are writing is the sibling of `_roster_input_document`,
  not a new invention** (VD6 forbids touching §05 itself).
- Read `agent_core/agents/product_import.py::_load_roster` — the loader you are copying the shape of.
- **This task changes no trigger and deletes no code path.** `_derive_onboarding_baseline_sections`
  still runs, still from the clone, when this task ends. Moving it is `tasks/02`, and doing it here
  leaves the new document unverified against a fixture before the old one is gone.
- Settle first: whether the product-input loader lives in `agent_core/agents/product_import.py`
  beside `_load_roster` or in its own module. Either is fine — say which you chose and why in the
  implementation log. Do not create a package for it.

---

## Steps

1. **Write the loader.** A function that, given `(conn, org_id, product_id)`, returns the product's
   stored inputs as plain dicts/lists:
   - the roster, via the existing `_load_roster`;
   - for **every** repo connection in the org, that connection's `README`-class files from
     `doc_mirror_files` (path match on the top-level `README*` family the mirror already stores),
     each labelled with its connection id and `remote_url`;
   - the org's product profile answers, via `get_profile_answers`.
2. **Extend `assemble_input_document`** so `"01"`, `"03"` and `"12"` build from those inputs instead
   of `codebase_map` / `readme_text` / `product_rules_text` / `product_understanding`. Sort every
   collection by a stable key before it enters the document (Review Note 2). Keep a connection with no
   README as a named entry with empty prose (Review Note 3). Section 03's map-derived `dependencies`
   key is **removed**, not faked (VD5).
3. **Leave the `"05"` branch and `_roster_input_document` byte-identical** (VD6).
4. **Update the three prompt files** `agent_core/prompts/baseline/{01,03,12}/` so `system.md`/`user.md`
   describe the new input keys, and bump each `<!-- prompt_version: 2 -->` to `3` (VD7). Section 05's
   stays at `1`.
5. Run the suite and reconcile `docs/constitution/product/map/04-data-contracts.md`'s baseline-input
   row if it names the old input keys.

---

## Evaluation Criteria

Every one verified with a real signal before this task is called done.

1. `assemble_input_document("01", …)` called with a fixture holding **two** repo connections, each
   with a mirrored README, returns a document whose serialized form contains a distinguishing string
   from **both** READMEs. Signal: the assembled dict printed, both strings grepped out of it.
2. Calling it **twice** over the same fixture rows, with the rows returned in a **different order** the
   second time, produces the **same** `compute_input_digest(...)` value. Signal: the two digests
   printed and compared — they must be equal (Review Note 2).
3. Changing one mirrored README's text changes that digest. Signal: both digests printed, unequal.
4. A connection with **no** `README`-class file appears in the document by connection id with empty
   prose. Signal: that entry grepped out of the printed document (Review Note 3).
5. `git diff --stat agent_core/prompts/baseline/05/` is **empty**, and
   `git diff agent_core/baseline_deriver.py` shows no change inside `_roster_input_document` or the
   `if section == "05"` branch (VD6).
6. `head -1 agent_core/prompts/baseline/01/system.md` (and `03`, `12`) reads
   `<!-- prompt_version: 3 -->`; `head -1 agent_core/prompts/baseline/05/system.md` still reads
   `<!-- prompt_version: 1 -->`.
7. `grep -n "dependencies" agent_core/baseline_deriver.py` shows no `cmap`-derived `dependencies` key
   remaining on the `"03"` path (VD5).
8. `uv run pytest` at or above the count recorded at the start of the session. **No new tests** (K7) —
   the criteria above are verified by running the functions and printing their output, not by adding
   test files.
