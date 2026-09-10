# Task 04 — The runtime loads compiled skills; the nine files become the fallback

**Spec:** [phase-d/27](../spec-plan.md) · unit **D18** · stream `agent-context`
**Governing ADR:** [0112](../../../../../decisions/0112-skills-are-compiled-from-completed-work-one-product-digest-one-product-wiki-per-agent-unsigned-skills.md) §8
**Migration:** **none.** This is the spec's last task and the only one with a packaging consequence.
**Session:** the second half of **session C**, grouped with [`03`](03-the-compile-pass.md) because a
compile whose output nothing loads is inert.

## ⚠️ Before you start

- Read [ADR 0112](../../../../../decisions/0112-skills-are-compiled-from-completed-work-one-product-digest-one-product-wiki-per-agent-unsigned-skills.md)
  §8 and [ADR 0096](../../../../../decisions/0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md)
  **in full** — this task reuses 0096's contract verbatim rather than inventing a second mechanism.
  Also the spec's **VD10, VD11, VD12** and **Review Notes 6, 7**.
- Read the built materialization path: `agent_core/agents/onboarding.py::resolve_repo_profile_dir` and
  its use at `agent_core/cli/native.py:80–82`. Read
  [status/plugin-packaging.md](../../../../../status/plugin-packaging.md) before changing anything
  under `claude_plugin/`.
- **`tasks/03` is this same session.** Do not start here until **all twelve** of its Evaluation
  Criteria are verified with real output — especially criterion 9 (failure is safe) and criterion 6
  (the no-op gate). `tasks/01` and `tasks/02` are earlier sessions and must be recorded as met in the
  implementation log.
- Use the `uv run pytest` and `claude plugin validate --strict` values you recorded at the top of
  `tasks/03` as this task's before/after baseline — do not re-baseline mid-session.
- **Settled, do not re-open:** hosted rows materialized into the tree, **never committed** (VD11);
  the nine shipped files are the **offline and first-run fallback**, and are overwritable seeds, not a
  protected floor (VD10); plugin version stops tracking skill content (VD11); no third scope (VD12).

## Steps

1. **Add the fetch.** A read of `GET /api/wiki/pages?scope=agent:*` through the existing hosted client
   (`hosted_client`), tenant-resolved the way the repo profile already resolves. One call per run, not
   per skill.
2. **Materialize, do not commit.** Write each fetched `skill` body into the skills directory the
   runtime loads, using the same resolve-and-write helper shape as `resolve_repo_profile_dir`, and
   ensure the target path is **git-ignored** exactly as the repo profile's is (Review Note 6).
3. **Fall back, three ways.** No network, no tenant, or a fetch that returns nothing ⇒ the nine shipped
   `claude_plugin/skills/*/SKILL.md` are used unchanged. A partial fetch falls back **per agent**, never
   to a blank skill (Review Note 7). Log which source each agent's skill came from.
4. **Decouple the plugin version from skill content.** Record in
   [status/plugin-packaging.md](../../../../../status/plugin-packaging.md) that a change to a compiled
   skill is **not** a plugin release, and that the nine files are now a fallback whose job is first-run
   and offline — and that they will drift from what a mature tenant loads, **by design** (VD11).
5. **Do not change what the nine files say** in this task. Reseeding them is `tasks/02`'s job and
   rewriting them is the compile's; editing them here would confuse the fallback with the product.
6. **Reconcile the docs the hook names**; update `map/02-module-graph.md` for the new runtime edge and
   `map/03`'s runtime-flow row. **This is the hosted↔runtime seam ADR 0112 §Consequences records** — it
   is already ADR'd (K1); if the implementation needs a *different* seam than the one recorded, stop
   and raise it. No new tests (K7); run the suite.

## Evaluation Criteria

1. With a tenant whose compiled skills exist, a run materializes all nine and the log names `hosted`
   as the source for each. Paste the nine log lines.
2. `git status --porcelain` after that run is **clean** — no materialized file appears (VD11, Review
   Note 6). Paste the output. Then paste the `.gitignore` line that guarantees it.
3. `git check-ignore -v <materialized skill path>` exits 0 and names the rule.
4. **Offline fallback:** with the hosted app unreachable, a run completes, uses all nine shipped
   files, and logs `fallback` as the source for each. Paste the exit code and the nine lines.
5. **Per-agent partial fallback:** with only four compiled skills present, the run uses four `hosted`
   and five `fallback` — and **zero blank skills**. Paste the source table (Review Note 7).
6. **Fresh tenant:** zero compiled rows ⇒ the run is byte-identical in behaviour to today's. Show the
   loaded skill bodies match the nine shipped files exactly.
7. `claude plugin validate --strict` exits 0. Paste it, alongside the before-value recorded in
   Before-you-start.
8. `git diff --stat claude_plugin/skills/` is **empty** — the nine files' text is unchanged by this
   task (Step 5).
9. `docs/status/plugin-packaging.md` contains a dated statement that a compiled-skill change is not a
   plugin release. Quote the line.
10. `uv sync --extra dev --extra monitoring && uv run pytest` — report the real count. This is the
    spec's last task: after it, flip the spec-plan **Status** line to `built` with the date and the
    final pytest count.
