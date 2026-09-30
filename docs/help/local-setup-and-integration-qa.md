# Local setup Q&A — for Claude Code sessions

> **What this file is:** a customer hands this file to Claude Code and says *"follow the
> setup path in this file"*. Each Q&A is **symptom → check (a command) → fix**, so the
> session runs the checks itself and only asks the human for what is theirs (creating a
> token in the browser, answering open questions).
>
> **The golden rule:** never trust a claim that something was received or sent — show the
> real command output, and confirm the send on the request page in the web app.

---

## What your machine does — nothing more

Everything is decided and approved in the web app (`https://app.vyomgrid.com`). Your
machine does three things:

1. **Receive** — get the approved packet from the web app.
2. **Build** — make the change in your own repo and **raise the PR yourself** with your own git.
3. **Report** — send a run report back, so the request page shows the result.

Your token (`AGENT_PLATFORM_PAT`) can only read and report. It can never approve, sign
or decide anything — that happens only in the browser.

**One token, one org.** The token is bound for good to the org you were in when you
created it, and every read and send is limited to that org. The only way to get it
wrong is to create it while inside the wrong org — see Q2.

---

## Q1 — "New machine. How do I set up?"

1. Install the CLI (needs `uv`; v0.6.13 or newer works):
   ```bash
   uv tool install "agent-platform @ https://github.com/Mikhil1990/sdlc-agent-loop-marketplace/releases/download/v0.6.15/agent_platform-0.6.15-py3-none-any.whl"
   ```
2. Create and save the token — Q2.
3. **The session then runs the receive and send checks itself (Q3) and shows you the
   output.** Setup is done only when all three pass.

## Q2 — "Where does the token live, and who creates it?"

- **Only you create it.** In the web app: **Settings → Advanced → API tokens → Create a
  token**. It is shown once.
- **Order matters:** switch to the correct org in the web app **first**, and note the org
  name in the header — Q3 checks the token against it.
- **Where it lives:** `.claude/settings.local.json` in your repo (git-ignored). You paste
  the value yourself — never into a chat:
  ```json
  { "env": { "AGENT_PLATFORM_PAT": "<paste-your-token-here>" } }
  ```
  Claude Code loads it at session start, so **restart the session** after editing.
- **Other coding tools:** `export AGENT_PLATFORM_PAT=…` in the shell works too.

## Q3 — "How do I prove I can RECEIVE and SEND?"

The session runs all three and shows the real output:

```bash
# Receive: who am I, and which org is this token bound to?
curl -s -H "Authorization: Bearer $AGENT_PLATFORM_PAT" https://app.vyomgrid.com/api/me

# Receive: what approved work is waiting?
agent-cli ready-work

# Send: can this token write? (stores nothing)
curl -s -X POST -H "Authorization: Bearer $AGENT_PLATFORM_PAT" https://app.vyomgrid.com/api/ping
# {"org_id": "...", "org_name": "<your org>", "user_email": "...", "auth_source": "bearer"}
```

- `/api/me` returns your user and org. **The session reads the org back and asks you
  once:** *"This token is bound to `<your org>`. Is that the org this repo's work lives
  in?"* If several orgs are listed, it asks which — it never assumes.
- `ready-work` lists approved packets waiting for a build. **Empty is a valid answer** —
  see Q7.
- `/api/ping` returning your org proves the send direction works.

## Q4 — "How does a build receive its packet?"

1. Take the `packet_id` and `dossier_id` from the `ready` bucket of `agent-cli ready-work`.
2. **Record the real start time now** (ISO 8601, e.g. `date -u +%Y-%m-%dT%H:%M:%SZ`). The
   report needs it and it must never be invented.
3. Admit the packet — it refuses anything not signed, and there is no way to skip it:
   ```bash
   agent-cli admit-packet --packet-id <packet-id> --expected-type feature_spec
   ```
   If it refuses, show the human the message as-is; it names what is missing.
4. Read the packet itself:
   ```bash
   curl -s -H "Authorization: Bearer $AGENT_PLATFORM_PAT" https://app.vyomgrid.com/api/packets/<packet-id>
   ```
5. **If the packet has open questions or TBDs, stop and ask the human** before any edit.

## Q5 — "How do I report back, and how do I know it landed?"

After you raise the PR on your git host:

```bash
agent-cli report-run --action feature-build --status succeeded \
  --started-at <recorded start time> --pr <PR number> \
  --dossier-id <dossier-id> --packet-id <packet-id>
```

Use `--status failed --error "<what went wrong>"` if the build failed.

- **It landed** only if it prints `AGENT_PLATFORM_RUN_ID:<id>`.
- **It did not land** if it prints `run not reported … will retry` — it still exits 0,
  so read the output, not the exit code. Fix the cause (Q6/Q7) and run `report-run` again.
- **The proof on the web app:** the request page shows *"Build succeeded for PR #N"*.
  This line only appears when `--action feature-build` and the dossier or packet id are
  given.

## Q6 — "Everything returns 401"

The token is missing, expired or revoked in this environment. In order:

1. `printenv AGENT_PLATFORM_PAT` — empty means the session started before the token was
   saved. Fix per Q2, **then restart the session**.
2. Set but still 401 — the token was revoked or re-created; create a new one (Q2).
3. 401 on a single call — that action needs a signed-in browser (approving, signing); do
   it in the web app.

## Q7 — "403 or 404 with a fresh token"

Org mismatch: the token is bound to an org that cannot see this request, and a token
can never be moved. Check the org in `/api/me` (Q3). Sign in to the web app under the
right org and create a new token there.

## Q8 — "`ready-work` is empty but the web app shows everything signed off"

Empty just means no signed packet is waiting for a build. Check, in order:

1. **No build packet yet** — the request page's Activity shows whether the planning step
   ran. If it says it succeeded but no packet exists, report it to VyomGrid with the
   request URL.
2. The packet was **sent back** by a reviewer — the `sent_back` bucket names the reason;
   fix it in the web app.
3. The build already ran — `ready-work` only lists packets with no successful build yet.
4. Wrong org — Q7.

## Q9 — "`agent-cli` says `invalid choice` for a command in this file"

Your CLI is older than v0.6.13. Check with `uv tool list`, then reinstall from Q1 with
`uv tool install --force …`.

---

## The verification habit

Symptom → run the check → read the real output → fix the named thing → re-run. When a
session *says* it received or sent something, show the output or the request page — or
the claim is unproven.
