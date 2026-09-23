# Task 02 — The App permission and the one-time "make it required" step

**Spec:** [phase-b/70](../spec-plan.md) · **ADR:** [0207](../../../../../decisions/0207-a-pr-built-in-claude-code-carries-a-qa-sign-off-github-check-that-passes-only-when-the-test-plan-is-signed.md) §2–§4 · **Session:** A (second of two) · **Depends on:** `tasks/01` criteria all verified · **Migration:** none · **Docs only**

## ⚠️ Before you start

1. **`tasks/01`'s Evaluation Criteria are all verified.**
2. These points are decided and not open for a build session:
   - **The App asks for Checks: write, and nothing more.** ADR 0153 §4–§5 stand: we never merge,
     never push, and never run customer code.
   - **Making the check required is the customer's step.** We document it; we never set branch
     protection.
   - **ADR 0153 is not edited** (ADRs are append-only). ADR 0207 already amends it by name; the
     docs point at both.
3. Read `docs/architecture/07-deployment-view.md` (the GitHub App row), `docs/help/onboarding.md`
   (the repo-connection section), and `map/03` / `map/05` as `tasks/01` left them.

## Steps

1. **The App row.** In `docs/architecture/07-deployment-view.md`, add **Checks: write** to the
   GitHub App's permission list, citing ADR 0207, and note that installation `161611809` must
   accept it (`tasks/03`).
2. **The permission list reference.** Wherever the App's permissions are listed in `docs/`
   (search for `Pull requests: write` or `Contents: read`), add Checks: write and link ADR 0207
   beside ADR 0153.
3. **The help page.** Add a short section to `docs/help/onboarding.md`, "Make QA's sign-off block
   the merge", in plain language:
   - what the check is: *"VyomGrid · QA sign-off"* appears on a PR built through VyomGrid once QA
     is part of the feature, and it passes when QA signs the test plan;
   - the one-time step: in the repo's branch protection (or ruleset) for the main branch, add
     *VyomGrid · QA sign-off* as a required status check;
   - the warning, word for word: *"Make the check required only on repos where every feature goes
     through QA. A feature without QA never gets the check, and a required check that never arrives
     blocks the merge."*;
   - what a push after signing does: the check must be signed again.
4. **Status.** Add one line to the `deployment` stream's current-truth page (the `docs/status/`
   page that owns connectors or deployment) naming the new permission as pending acceptance until
   `tasks/03`.

## Evaluation Criteria

1. **Every permission list agrees.** `grep -rn "Checks: write" docs/ | grep -v decisions/` lists
   `07-deployment-view.md`, the help page, and every other file that lists the App's permissions.
   `grep -rln "Pull requests: write" docs/ | grep -v decisions/` returns no file that lacks
   `Checks: write` (paste both).
2. **The warning is there.** `grep -n "Make the check required only on repos where every feature
   goes through QA" docs/help/onboarding.md` returns 1 match.
3. **Links resolve.** Every relative link added in this task resolves to an existing file (a small
   link check; paste its output).
4. **No code moved.** `git diff --stat` for this task shows only files under `docs/`.
