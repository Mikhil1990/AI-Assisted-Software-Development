# X1 · tasks/04 — Local mode stops failing quietly

**Session C, part 1 of 2** (with `tasks/05`). No migration.

## ⚠️ Before you start

- Read this spec's [§Review Notes](../spec-plan.md#review-notes) 5, and **VD6**.
- Read [`agent_core/cli/onboard.py`](../../../../../../agent_core/cli/onboard.py) around
  `report_over_http = bool(api_url and pat)`, and
  [`agent_core/cli/reporting.py`](../../../../../../agent_core/cli/reporting.py)'s spool reasons.
  **Understand why spooling silently is the right default before changing how it is announced** —
  it exists so a developer with no hosted account is not nagged, and that behaviour is not what is
  being removed here. What is being added is that the *onboard* path, which is explicitly given an
  `--org-id` and `--connection-id`, knows it is reporting to a hosted connection and can say so.
- Read `local_onboard_command` in `api/_helpers.py` and `OnboardingPanel.tsx` around the command
  rendering, and `TokensSection.tsx`'s mint call. **VD6: reuse that call, do not reimplement minting.**
- K7: ask before adding tests.

## Steps

1. **`local_onboard_command` carries the token.** Emit the `export AGENT_PLATFORM_PAT=…`
   line alongside the `agent-cli onboard` line, as one copyable block. The placeholder must look
   like a placeholder — a customer pasting it unmodified should fail loudly, not mysteriously.

2. **Mint inline.** The onboarding panel gets an affordance to mint a token without leaving the
   connect flow, calling the same endpoint `TokensSection` already calls. The minted value is shown
   once, as that panel already handles it — do not introduce a second display convention for a
   secret.

3. **`agent-cli onboard` warns loudly when it is reporting to nothing.** When `--org-id` and
   `--connection-id` are supplied but no PAT resolves, print an unmissable line to stdout naming
   what will not happen (the dashboard will show nothing) and what to set. This is the half that
   makes the failure self-diagnosing from CI and from a second machine, and VD6 says it is not
   droppable because the SPA now covers the first-run case.

4. **Do not change the spooling behaviour itself.** A spool is still a spool; it is now announced.
   A task that turns this into a hard failure has changed a deliberate default without an ADR.

## Evaluation Criteria

- [ ] `GET /api/orgs/{org}/repos/{repo}/onboarding` returns a `local_onboard_command` containing
      the export line. Signal: the real JSON.
- [ ] Running `agent-cli onboard --repo-url … --org-id … --connection-id …` with
      `AGENT_PLATFORM_PAT` unset prints the warning. Signal: the actual terminal output, pasted.
- [ ] The same command with a valid PAT does **not** print it, and reports successfully. Signal:
      terminal output plus the onboarding state read back from the API.
- [ ] Minting from the onboarding panel produces a working token — used in the command above, end
      to end, not merely created. Signal: the successful report.
- [ ] Spooling still happens when no PAT is set (nothing was turned into a hard failure). Signal:
      the spool file, or the reporting path's real output.
- [ ] `uv run pytest` — before and after counts, no new failures.
