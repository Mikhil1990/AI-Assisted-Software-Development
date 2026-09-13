# X1 · tasks/03 — The install flow, and a connect form that says what it needs

**Session B — this task alone.** It owns one new inbound surface and the rebuilt connect form;
it does not share a session with anything.

## ⚠️ Before you start

- Session A must be complete, **including its external criteria**. There is no way to verify a
  callback against an App that does not exist, and a task that stubs one has verified nothing.
- Read [ADR 0127](../../../../../decisions/0127-repo-access-runs-through-one-vyomgrid-owned-github-app-an-accepted-exception-to-the-credential-free-posture.md)
  **§4 and §5**, [ADR 0082](../../../../../decisions/0082-the-connect-flow-is-a-durable-delegable-server-side-record.md)
  **in full**, and this spec's [§Review Notes](../spec-plan.md#review-notes) 3, 4, 6.
- **Read `ConnectCloud.tsx` before writing any component.** R14 built the guided connect
  experience on this same page for cloud grants: pre-flight, outcome-first copy, an always-present
  "show me exactly what this runs", a wait state derived from the row. This flow is its sibling and
  should read as one. You are not obliged to share components — you *are* obliged not to invent a
  second visual language for the same job on the same screen.
- Read [`agent_monitoring/auth.py`](../../../../../../agent_monitoring/auth.py) —
  `create_cloud_template_token` / `create_cloud_delegation_token` and their `purpose` claims. **VD5
  is closed: reuse this primitive family.** Do not invent a new token type and do not use the
  session cookie as the org binding.
- Read `/auth/callback` in `agent_monitoring/api/_app.py` — the existing provider-callback
  precedent, including how it fails.
- **VD3 is closed: one-click for GitHub only.** No wizard for GitLab / ADO / Bitbucket. Review
  Note 3: honest, not discouraging.
- K7: ask before adding tests. There is no frontend test runner in this repo — say so up front and
  agree what "verified" means for the rendering criteria before you start.

## Steps

1. **Mint the state token.** A new `purpose` alongside the existing two, HS256 over
   `session_secret`, claims `{org_id, connection_id, jti}` (or the minimal set the callback
   actually needs — justify whatever you include), short `exp` measured in minutes, not days: this
   is a redirect round-trip, not a delegation. An admin-only route starts the install and returns
   the GitHub installation URL with the state attached.

2. **The callback — `GET /auth/github/install/callback`.** It validates the state, requires the
   caller to be an admin of the bound org, validates `setup_action` and the `installation_id`
   shape, writes the id to the connection via `tasks/02`'s setter, and redirects into Settings.
   It grants no session and issues nothing (ADR 0032).

   **Six distinct rejections, each with its own reason** (Review Note 4): missing state, expired
   state, wrong purpose, caller is not an admin of the bound org, `setup_action` is not an install,
   `installation_id` is not an integer. A friendly redirect that stored nothing is the failure this
   note exists to prevent — if nothing was written, the admin must be told.

3. **The connect form.** Replace the bare dropdown + URL + Connect with a form that states what the
   chosen provider actually needs, before the admin commits:
   - **GitHub** — offer hosted (Install App, one click) or local. Hosted sends
     `execution_mode: "hosted"`; local keeps today's behaviour.
   - **GitLab / Azure DevOps / Bitbucket** — local mode, and a plain statement that hosted mode
     for these needs a token configured in the org's secret store. Review Note 3: this is
     information the admin needs before choosing, not a warning that the provider is second-class.
   - Keep the existing `_validate_remote_url` rejections visible as real messages; they are the
     only thing standing between a bad URL and `git clone` on a worker (ADR 0070 §5).

4. **Post-install state.** A connection with hosted mode and an installation id shows as ready; one
   with hosted mode and no id shows as *install not finished*, with the way to resume. The customer
   who closed the GitHub tab halfway is the common case, not the edge case.

5. **Settle `RuntimeConfigSection.tsx`'s installation-id box** (Review Note 6). Once ids arrive
   through the callback, a raw numeric box writing the org-level field is a way to silently break a
   working connection. Make it display-only, remove it, or label it explicitly as the org-level
   fallback — and record which you chose and why in the log.

6. **`map/05-surface-map.md`** gains the new routes; `map/01-feature-map.md` gains the flow.

## Evaluation Criteria

- [ ] A real install completes end to end against the App from `tasks/01`: click Install, choose a
      repository, land back in Settings, and the connection shows its own `github_installation_id`.
      Signal: the stored row, read back from the database, plus the redirect URL as delivered.
- [ ] **All six rejections return their own reason.** Signal: six requests (curl or equivalent)
      with their status codes and bodies, pasted. A shared generic error fails this criterion.
- [ ] An admin of org A cannot use a state token minted for org B. Signal: the request and its
      rejection.
- [ ] An expired state token is rejected. Signal: a token minted with a past `exp`, and the
      response.
- [ ] A non-admin member is rejected by the start route and by the callback. Both shown.
- [ ] A hosted GitHub connection created through the form stores `execution_mode = "hosted"`.
      Signal: the row.
- [ ] The three non-GitHub providers state their requirement in the form and **no wizard was
      built** for them (VD3). Signal: the rendered form, and `git diff --stat` showing no
      per-provider flow modules.
- [ ] `RuntimeConfigSection.tsx`'s box has a decided fate, recorded with its reasoning.
- [ ] `npm run build` in `agent_monitoring/frontend` exits 0.
- [ ] `uv run pytest` — before and after counts, no new failures.
- [ ] `map/05` and `map/01` updated. Signal: `git diff` on both.
