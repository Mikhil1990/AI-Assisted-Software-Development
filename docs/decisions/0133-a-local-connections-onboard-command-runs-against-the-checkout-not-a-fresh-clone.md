# 0133. A local connection's onboard command runs against the checkout, not a fresh clone

**Status:** Superseded by [0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md)
**Date:** 2026-09-15
**Unit:** gap M1 (catalogued in [unit-catalog.md](../roadmap/unit-catalog.md) § *Cross-cutting gaps still open*) · stream `stakeholder-sync`
**Applies:** [ADR 0070](0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md) §4 (local-first) to the command the product hands out. Supersedes nothing.

## Context

Two surfaces give a customer two different commands for the same step, onboarding a `local`
connection:

- `docs/help/onboarding.md` (fast track and §3.4) says run, inside the project directory,
  `agent-cli onboard --repo-path . --org-id … --connection-id …`, and §3.4 adds a note that the
  dashboard's copy uses `--repo-url` instead.
- `agent_monitoring/api/_helpers.py::local_onboard_command` — what `POST …/onboard` returns and the
  checklist renders — emits `agent-cli onboard --repo-url <remote_url> …`. So does the short guide
  `docs/help/connect-your-repo-and-cloud.md`.

They do not do the same thing:

1. **Credentials.** On the customer runtime (`AGENT_PLATFORM_PAT` set, reporting over HTTP) no stored
   credential is resolved, so `--repo-url` is a plain `git clone` on the customer's ambient git auth.
   For a private repo that fails unless the person happens to have it configured for that host.
   `--repo-path .` needs no git credential at all.
2. **Where the map ends up.** `--repo-url` clones into a temporary directory, indexes it as a
   throwaway graph project and deletes both (`_generate_map(throwaway=True)`, ADR 0111). `--repo-path`
   writes `codebase-map.json` into the checkout and keeps its graph project. The help page's custody
   matrix (corrected 2026-09-15, gap G3) says the map is "kept in your checkout" in local mode — true
   only for `--repo-path`.
3. **The preflight disagrees with the URL form.** `agent-cli doctor --repo-path .`, which both help
   pages tell the customer to run first, checks `target repo onboarded (.) codebase-map.json present`.
   After a `--repo-url` onboard that row can never pass, because the map was written to a deleted
   temporary directory.
4. **Round trip.** The person reading the checklist already has the repository checked out — that is
   what "on your own machine or CI" means. Cloning a second copy re-downloads what is already there.

ADR 0070 §4 names the default as the runtime on the customer's machine "against a checkout it already
has or clones with the developer's own git credentials". Both readings are allowed; the question is
which one the product hands out by default.

## Decision

1. **For a `local` connection the canonical command is the checkout form:**
   `agent-cli onboard --repo-path . --org-id <org> --connection-id <connection>`, preceded by the
   existing `export AGENT_PLATFORM_PAT=…` line, run from the repository root. This is what the help
   pages already describe and what `doctor` checks.
2. **`local_onboard_command` changes to emit that form.** The connection id already tells the CLI
   which remote the run belongs to (the repo profile seeding reads `remote_url` from the stored
   connection), so nothing is lost by dropping `--repo-url` from the handed-out string.
3. **`--repo-url` stays a supported CLI flag**, documented as the alternative for a machine with no
   checkout (e.g. a CI job that has not cloned), with the caveat that it clones using that machine's
   own git credentials. It is not the default.
4. **This is a code change and is not made in this session** (docs lane, N17). It is a follow-up
   code-lane unit — see Consequences. Until it lands, `onboarding.md` §3.4's note ("The dashboard's
   copy uses `--repo-url`…") is the true description and stays.

## Consequences

- **Follow-up code unit (candidate, not scheduled):** change `local_onboard_command`'s string; then,
  docs → code → docs, update `connect-your-repo-and-cloud.md` *What does local mode involve?* to the
  checkout form, drop `onboarding.md` §3.4's "dashboard's copy uses `--repo-url`" note (replace it with
  the no-checkout alternative from Decision 3), re-render with `scripts/render_help_docs.py`, and
  update `map/05-surface-map.md` if it quotes the returned command. Listed in
  [unit-catalog.md](../roadmap/unit-catalog.md) § Cross-cutting gaps still open. One route string, no
  migration, no API field change — `command` / `local_onboard_command` stay strings.
- The SPA renders the string verbatim, so no frontend change is needed beyond what the string says.
- Until the follow-up lands, the doc and the generated command still disagree for a local connection;
  the doc says so openly.

## Rejected alternatives

- **Switch the docs to the URL form with an ambient-credentials caveat.** Keeps the API unchanged, but
  hands every private-repo customer a command that depends on git auth they may not have, silently
  contradicts the custody matrix ("kept in your checkout"), and leaves `doctor`'s
  `codebase-map.json present` row permanently failing after a successful onboard.
- **Show both commands in the checklist.** Two commands for one step is the confusion this decision
  removes; the URL form is kept as a documented fallback, not a second primary.
