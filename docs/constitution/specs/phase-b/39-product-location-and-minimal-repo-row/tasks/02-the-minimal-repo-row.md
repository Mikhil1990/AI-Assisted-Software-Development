# U1 · tasks/02 — The repo row shows only what one repository needs

**Session B, first task.** `tasks/03` follows in the same session only after every criterion here is
verified.

## ⚠️ Before you start

- `tasks/01` must be complete, with its criteria verified in the log.
- Read this spec's VD4, VD5, VD7 and [§Review Notes](../spec-plan.md#review-notes) 1, 2, 3, 9.
- **Review Note 1 is the one that will bite.** Before editing, open Settings on a connection with an
  unfinished install and on a local connection, and capture both (screenshot). Those two captures are
  the "before" for the no-regression criteria.
- **VD4 is closed.** Needed = `repo_reachable`, `map_built`, `derive_baseline`. Re-read
  [onboarding.py](../../../../../../agent_core/agents/onboarding.py) `run` / `materialize` / `_finish`
  to confirm those three still raise; if that changed, stop and say so (Review Note 9). Do not add a
  fourth by judgment.
- Read `pages/Settings/{ReposSection,OnboardingPanel,ConnectRepoForm}.tsx` and `_onboarding_prerequisites`
  in `agent_monitoring/api/_app.py`.
- **A frozen checklist during a hosted run is known, not yours to fix** (added 2026-09-14, no scope
  change): the server saves clone/index progress only when the sandboxed step exits — a separate
  code-lane candidate in the [unit catalog](../../../../../roadmap/unit-catalog.md) U2 entry. When
  capturing screenshots of a running hosted onboard, expect no step change until the end; do not add
  polling or server logic for it here.
  - *2026-09-15:* fixed in code — the parent now relays progress every 2 s while the sandboxed step
    runs, and a container restart now ends the checklist `failed` (with a Re-scan hint) instead of
    `running` forever; verified locally, **not yet on production** until deployed.

## Steps

1. **Row columns.** Repository (remote), Access (existing badge + detail + unfinished-install hint),
   Setup (the overall onboarding status label, or "not set up yet"), actions. Drop the Provider and
   Branch columns; show the provider as a small prefix on the remote.
2. **Actions.** Admin: *Finish installing* (primary, when unfinished) else *Set up* / *Re-scan*
   (primary — move the existing button and `handleStart` into the row); *Disconnect*. Remove *Open
   Dossier* and *Vision Sections* from the row.
3. **Checklist, two groups** (VD4). "Needed" lists the three steps always once a run exists, with the
   existing icons and details; add labels for `derive_baseline` ("Your architecture description was
   drafted"). "Extras — never block setup" lists only extras present in `checklist.steps`, grey, with
   plain labels for `interview`, `mirror_docs`, `draft_repo_profile`, `compiled_skills` and the notes
   checks. Before any run: one line "Set up reads your repository and drafts a first description of
   your product. It takes a few minutes."
4. **"Why did this fail?"** `<details>` holding the existing prerequisites list, rendered only when a
   Needed step has `status === "error"` or `checklist.status === "failed"`.
5. **Keep in the row, always visible:** the stale-push notice, `credential_in_url` warning, the local
   command and `LocalTokenMint` (Review Note 2).
6. **Project notes.** Wrap the repo-profile template/skip prompt and `RepoProfileEditor` in a
   `<details>` summary "Project notes (AGENTS.md)" with a state word ("none yet" / "saved"). Behavior
   inside is unchanged.
7. **Connect form** (VD7). `repos.length > 0` → render a "Connect another repo" button that reveals
   `ConnectRepoForm`; zero repos → the form open, as today.
8. **Server copy.** In `_onboarding_prerequisites`, replace "deployment model B, no cloud" with
   "default settings, no cloud connected"; the configured branch's `deployment model X` detail becomes
   "custom settings". Text only — keys, statuses and the function signature are unchanged.

## Evaluation Criteria

- [ ] `npm run build` exits 0; `uv run pytest` count unchanged from the session start.
- [ ] **No regression, phase-b/38** (Review Note 1): with the same two connections as the "before"
      captures, the unfinished install still shows *install not finished* + *Finish installing*, and the
      local connection still shows the command and *Mint a token for this command*. Signal: after
      screenshots beside the before ones.
- [ ] Hitting `/app/orgs/{org}/settings?github_install=connected&repo={id}` with the form collapsed still
      renders the "GitHub App installed" banner. Signal: screenshot.
- [ ] The row renders for the author's hosted connection with **exactly one primary button**. Signal:
      `document.querySelectorAll` count of `.btn-primary` inside that row → 1, pasted.
- [ ] `grep -n "Open Dossier\|Vision Sections" agent_monitoring/frontend/src/pages/Settings/*.tsx` → 0.
- [ ] Needed-group keys in code equal `["repo_reachable","map_built","derive_baseline"]` exactly.
      Signal: the constant, pasted.
- [ ] With a `succeeded` onboarding the prerequisites list is **not** in the DOM; with a `failed` one it
      is, inside a closed `<details>`. Signal: two DOM snippets (a real or a locally stubbed
      `onboarding_state`; say which).
- [ ] With one or more repos, `ConnectRepoForm` is not mounted until the button is clicked; with zero it
      is. Signal: React devtools or DOM check, both states.
- [ ] `grep -rn "deployment model B" agent_monitoring/api` → 0; `git diff agent_monitoring/api/_app.py`
      shows string changes only.
- [ ] No per-provider flow component added (ADR 0127 §5): `git diff --stat` lists no new file under
      `pages/Settings/` or `components/`.
