# Task 04 — the ordered first import that populates the roster

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D8 · **Governing ADRs:** [0095](../../../../../decisions/0095-the-onboarding-interview-learns-repository-roles-and-per-repo-build-and-test.md) §2 · [0093](../../../../../decisions/0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md) · **Migration:** none

## ⚠️ Before you start

- Read ADR 0095 §2 (the order is **derived and suggested, never hard-coded**), ADR 0093 §2 (grain is a
  rule of thumb, never enforced) and §5 (unknown, never "none"), and the spec's Review Notes **4** and
  **9**.
- **Tasks 02 and 03 must be done first** — this task needs the `repositories` answer and the four
  tables.
- Record `uv run pytest` before your first edit. Expected **≥558 passed**.
- Read: `agent_core/agents/onboarding.py::RepoOnboarder.run` end to end (this task **sequences** it,
  it does not replace it); `agent_core/cli/onboard.py::cmd_onboard_repo`; the order helper from
  `tasks/02`; the roster store functions from `tasks/03`.
- **The target case is several repos connected at once** — an existing PoC going to MVP. "Repo two
  joins later" is the same code path with a one-item list, not a separate flow.
- **No auto-matching.** Whatever similarity heuristic suggests itself here, the answer is: render the
  existing block list beside the proposal and let a human pick. A silent merge of two blocks is
  unrecoverable (Review Note 4).

## Steps

1. **Import entry point.** `POST /api/products/{product_id}/import` and a matching
   `agent-cli` subcommand. Input: nothing but the product — the repository list comes from the
   `repositories` answer on the org's profile. Output: the **suggested** order (from `tasks/02`'s
   helper), the per-repo status, and any conflicts awaiting a human.
2. **The order is a suggestion.** The response presents the derived order and accepts an explicit
   caller-supplied order that overrides it. **Record the order actually used** on the import record so
   a later reader can tell a derived order from a chosen one. Never reject a caller's order.
3. **Per repository, in order:** run the existing `RepoOnboarder.run` unchanged, then derive a
   **proposal** for that repo: which `product_blocks` it appears to realize, which `product_seams` it
   provides, which it consumes, and the `block_realizations` paths. Derivation reads **only that
   repo's** code index (Review Note 9). Seams derived from evidence get
   `seam_consumers.evidence = 'derived'`; anything a human stated is `'declared'`; anything the
   proposal could not determine is `'unknown'` — **never omitted, and never recorded as an empty
   known list.**
4. **A conflict stops the import.** A conflict is: a proposed `block_key` that already exists with a
   different `kind`, `name` or `owner_persona`; a proposed seam whose `provider_block_key` differs
   from the stored one; or a proposed realization contradicting an existing one. On conflict, **halt
   before writing** and return **generated options** — keep existing / take proposed / merge under a
   named key / treat as a new block — **with the full existing block list rendered beside the
   proposal**. Resume takes the human's picks and continues from the repository that stopped.
5. **Nothing auto-merges.** No similarity scoring, no fuzzy key match, no "obviously the same block"
   shortcut. The only automatic behaviour is exact-key identity.
6. **§05 is derived after the import completes**, not per repository — one derivation over the final
   roster (`tasks/05` owns the deriver; this task calls it once at the end and tolerates its absence
   until then).
7. **Idempotence.** Re-running the import over an unchanged product produces no roster writes and no
   conflicts. Re-running after a repo changed produces a proposal for that repo only.
8. **Docs.** `docs/help/onboarding.md` gains the multi-repo import walk-through, including what a
   conflict looks like and that the human resolves it. `map/03-runtime-flows.md` gains the import flow.

## Evaluation Criteria

- A fixture product with four `repositories` answers (`backend`, `backend`, `database`, `frontend`)
  returns a suggested order with both backends first, the database second, the frontend last, and
  imports in that order.
- A caller-supplied order is honoured verbatim and the import record shows the used order differing
  from the suggested one.
- Importing repo B whose proposal names an existing `block_key` with a different `kind` **halts**: no
  `product_blocks` row is modified, the response carries ≥2 named options **and** the full existing
  block list, and resuming with a chosen option writes exactly that choice.
- A proposal that cannot determine a seam's consumers writes a `seam_consumers` row with
  `evidence='unknown'` — verified by `SELECT` — and the import summary contains
  `unknown consumers — human check` and not the string `no consumers`.
- `grep -rniE "difflib|fuzz|similarity|levenshtein" ` over the import module returns nothing.
- Re-running the import unchanged produces zero roster writes (assert row `updated_at` values are
  untouched) and zero conflicts.
- The import derives from one repo's index at a time — no code path reads a second connection's
  codebase map inside a single repo's proposal step.
- `uv run pytest` at or above the recorded baseline.

## Out of scope

§05's prompt and input document (`tasks/05`). The level-1 gate (`tasks/07`). Any change to
`RepoOnboarder.run`'s own behaviour — if it needs one, stop and raise it rather than editing through
(guardrail K1). Private-repo clone auth is unit **X3** and still blocks onboarding a private
repository; do not solve it here.

## Close the loop

One dated entry in `docs/status/phase-d-implementation-log.md`, stream `agent-context` named in it —
Steps, criteria and signals, pytest before/after, files touched, `map/03` updated, and where
`tasks/05` starts. No stream-ledger entry, no `direction-wedge.md` line.
