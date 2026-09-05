# Task 03 — the five-section template and the drafting pass that subtracts against the mirror

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D9 · **Governing ADR:** [0096](../../../../../decisions/0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md) §2/§3 · **Migration:** none

## ⚠️ Before you start

- Read ADR 0096 §2 and §3 **in full**, and the spec's Review Note 3 — deriving *from* the mirror
  instead of subtracting *against* it produces something that looks like a working feature and
  maximises the one thing the evidence names as harmful.
- Read [ADR 0048](../../../../../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)
  **in full** and the built pass that implements it. **You are reusing that pattern, not writing a
  second one.** The pass runs in the execution runtime, never hosted
  ([ADR 0015](../../../../../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)).
- Read [ADR 0095](../../../../../decisions/0095-the-onboarding-interview-learns-repository-roles-and-per-repo-build-and-test.md)
  §2/§3. **Per-repo `build_command` / `test_command` are an inherited input.** Read
  `repositories[i]` matched by URL, fall back to the product-level field only when the item's is
  absent. **Do not re-derive, re-ask or re-shape those fields** — D8 `tasks/02` owns them.
- Record `uv run pytest` before your first edit.
- `tasks/01` and `tasks/02` must be done: this task needs the retargeted write path and the mirrored
  `AGENTS.md`.

## Steps

1. **Author the five-section template**, replacing `STARTER_PRODUCT_RULES_TEMPLATE`'s contents (keep
   the constant, rename it `STARTER_REPO_PROFILE_TEMPLATE`). Exactly the five headings of ADR 0096 §2
   — Header · Commands · Before those work · Only true here · Do not touch · Verify — and **no
   `BEGIN/END GENERATED` markers**. The header's precedence paragraph is drafted in `tasks/05`; leave
   a single-line placeholder here so the heading set is final now and `tasks/06`'s heading check has
   something stable to match.
2. **Seed section 1 deterministically, before any model runs.** Per-repo `build_command` and
   `test_command` from ontology v2, matched to this connection by repository URL. If the interview
   answered them, they are the section's content and the model only formats them. **A deterministic
   answer is never overwritten by a generated one.**
3. **The input gate.** Build the pass's inputs as: the seeded commands, the codebase map, and — as an
   explicit **exclusion list** — the mirrored documents' paths and text. One instruction, stated in
   the prompt in these terms: *anything already stated in a mirrored file is excluded from the output
   and replaced by a one-line pointer to that file's path.* The mirror is the **subtraction set**;
   the pass never copies from it.
4. **Refuse to invent.** A section for which the pass has neither a seeded answer nor evidence emits
   the heading with an explicit one-line "not known — please fill this in" rather than a plausible
   guess. A wrong test command that looks right is the failure mode this whole unit exists to prevent.
5. **Hard constraints in the prompt and checked after generation**, not left to the model: no block
   key, no seam identifier, no consumer name, no folder-layout listing, no `file:line` inventory,
   ≤150 lines. A generated body that violates one is regenerated once, then truncated to the seeded
   deterministic content with the violation recorded.
6. **Store, do not write.** The result lands on `repo_connections.repo_profile` through the store
   function from `tasks/01`. It is materialized into the tree by the existing path — this task
   produces a body, it does not touch the working tree.
7. **Drafted once.** The pass runs at onboarding. It does **not** re-run on later runs, and it does
   **not** run at feature close — a redraft would overwrite the customer's edits, which are the whole
   point of `tasks/04`. Guard it on the profile being empty.
8. Reconcile whatever the `docs_sync` hook names; add the `map/` row for the new drafting pass.

## Evaluation Criteria

- Against a scratch repo whose `README.md` states its build command, the drafted profile does **not**
  repeat that sentence and **does** contain a one-line pointer to `README.md`. Paste both the README
  line and the corresponding profile line.
- The drafted body contains exactly the five template headings, in order, and ≤150 lines
  (`grep -c '^#' ` and `wc -l`).
- With ontology v2 answers present for this repository's URL, section 1's commands are **byte-identical**
  to the answered `build_command` / `test_command`. Show both.
- With no answer and no evidence, section 1 contains the explicit "not known" line and **no invented
  command**.
- Running onboarding twice does not change a profile edited in between (the empty-guard holds).
- `uv run pytest` at or above the recorded baseline.

## Out of scope

Editing the stored profile (`tasks/04`). Precedence wording and the plugin (`tasks/05`). The staleness
and growth checks (`tasks/06`). The hosted product how-to — artifact 2, a later unit; the guardrails
half of today's `product-rules.md` starter goes there, **not** into this template.

## Close the loop

One dated entry in `docs/status/phase-d-implementation-log.md` — as `tasks/01`, plus where `tasks/04`
starts. Stream `agent-context`. No stream-ledger entry, no `direction-wedge.md` line.
