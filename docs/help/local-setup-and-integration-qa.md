# Local setup & integration Q&A — for Claude Code sessions

> **What this file is:** the agent-readable counterpart to
> [onboarding.md](onboarding.md). A customer hands this file to Claude Code on their
> machine and says *"follow the setup path in this file"*. Each Q&A is
> **symptom → check (a command) → fix**, so the session can run the checks itself and
> only involve the human for what is physically theirs (creating a token in the browser).
>
> **Audience:** a customer developer using the VyomGrid web app
> (`https://app.vyomgrid.com`). **The golden rule:** never trust a session's claim that
> the integration works — verify with real command output, and confirm sends on the
> request page in the web app.

---

## The mental model — your part is small

Everything is decided and approved in the **web app**. Your machine does three things:

1. **Receive** — get the approved packet (the spec and tasks) from the web app.
2. **Build** — make the changes in your own repo and **raise the PR yourself**, with your own git access.
3. **Report** — send the result back so the request page shows what happened.

| Direction | What travels | How |
|---|---|---|
| **Web app → you** | approved packets, request state | `agent-cli ready-work`, `agent-cli admit-packet` |
| **You → web app** | build report, progress or blockers | `agent-cli report-run`; notes to the request (Q4) |
| **Your git host** | the code and the PR | your normal `git push` / PR — VyomGrid never touches your repo from this machine |

Your token (`AGENT_PLATFORM_PAT`) is **read-and-report only**: it can never approve,
sign or decide anything. Those happen only in the web app, in the browser.

**One token, one org.** The token is bound for good to the org you were in when you
created it, and every read and send is limited to that org by the server. The only way
to get it wrong is to create the token while inside the wrong org — see Q2.

---

## Q1 — "New machine. How do I set up from scratch?"

Give Claude Code this checklist; it skips what already exists:

1. Plugin:
   ```bash
   claude plugin marketplace add Mikhil1990/sdlc-agent-loop-marketplace
   claude plugin install sdlc-agent-loop@sdlc-agent-loop-marketplace
   ```
2. The CLI (the plugin and CLI are a matched pair — never mix versions; the plugin's README names the exact version):
   ```bash
   uv tool install "agent-platform[monitoring] @ https://github.com/Mikhil1990/sdlc-agent-loop-marketplace/releases/download/v0.6.15/agent_platform-0.6.15-py3-none-any.whl"
   agent-cli --version
   ```
3. The token — Q2.
4. Health check: `agent-cli doctor`
5. Prove receive and send — Q3 and Q4.

## Q2 — "Where does the token live, and who creates it?"

- **Only you create it.** In the web app: **Settings → Advanced → API tokens →
  Create a token**. It is shown once.
- **Order matters:** switch to the correct org in the web app **first**, and note the
  org name in the header — Q3 checks the token against it.
- **Where it lives:** `.claude/settings.local.json` in your repo (git-ignored, so it
  never reaches git). You paste the value yourself — never into a chat:
  ```json
  { "env": { "AGENT_PLATFORM_PAT": "<paste-your-token-here>" } }
  ```
  Claude Code loads it at session start, so **restart the session** after editing.
- **Other coding tools:** `export AGENT_PLATFORM_PAT=…` in the shell works anywhere.

## Q3 — "How do I prove I can RECEIVE?"

Run these and read the real output — a 200 is the proof:

```bash
# Who am I, and which org is this token bound to?
curl -s -H "Authorization: Bearer $AGENT_PLATFORM_PAT" https://app.vyomgrid.com/api/me

# What work is waiting for me?
agent-cli ready-work

# Can I read the request I was told to build? (id is in the request page URL)
curl -s -H "Authorization: Bearer $AGENT_PLATFORM_PAT" \
  https://app.vyomgrid.com/api/dossiers/<dossier-id>
```

- `/api/me` returns your user and org. **The session reads it back and asks you once:**
  *"This token is bound to org X. Is that the org this repo's work lives in?"* If
  several orgs are listed, it asks which — it never assumes.
- `ready-work` lists packets waiting for a build. **Empty is a valid answer** — see Q7.
- Being able to read the request is itself the org proof: a wrong org gets 403/404,
  never someone else's data.

## Q4 — "How do I prove I can SEND back, and how do I report?"

**Before real work** — the write check (stores nothing):

```bash
curl -s -X POST -H "Authorization: Bearer $AGENT_PLATFORM_PAT" https://app.vyomgrid.com/api/ping
# {"org_id": "...", "org_name": "<your org>", "user_email": "...", "auth_source": "bearer"}
```

**Mid-run** — post progress or a blocker; the request page shows it under
"Updates from the local session":

```bash
curl -s -X POST -H "Authorization: Bearer $AGENT_PLATFORM_PAT" -H "Content-Type: application/json" \
  -d '{"kind": "progress", "text": "Tests written, running the suite"}' \
  https://app.vyomgrid.com/api/dossiers/<dossier-id>/notes
```

`kind` is `progress`, `blocker` or `note`. Notes are display-only — they never approve
or unblock anything.

**When the work is done** — raise the PR on your git host yourself, then report:

```bash
agent-cli report-run --help   # report with --dossier-id / --packet-id, --pr <number>, --status
```

**The proof the send landed is the web app:** the run and its PR number appear on the
request page and Activity feed. If they are not there, the send did not land.

## Q5 — "Everything returns 401"

The token is missing, expired or revoked in this environment. In order:

1. `printenv AGENT_PLATFORM_PAT` — empty means the session started before the token was
   saved. Fix per Q2, **then restart the session**.
2. Set but still 401 — the token was revoked or re-created; create a new one (Q2).
3. 401 on a single call — that action needs a signed-in browser (approving, signing);
   do it in the web app.

## Q6 — "403 with a fresh token"

Org mismatch: the token is bound to an org that cannot see this request, and a token
can never be moved. Check `/api/me` (Q3). Sign in to the web app under the right org
and create a new token there. (A 403 on a single settings route is the admin-only gate.)

## Q7 — "`ready-work` is empty but the web app shows everything signed off"

Empty just means no signed packet is waiting for a build. Check, in order:

1. **No build packet yet** — the request page's Activity shows whether the planning
   step ran. If it says it succeeded but no packet exists, report it to VyomGrid with
   the request URL.
2. The packet was **sent back** by a reviewer — the `sent_back` bucket in `ready-work`
   names the reason; revise and resubmit.
3. The build already ran — `ready-work` only lists packets with no successful build yet.
4. Wrong org — Q6.

## Q8 — "`agent-cli` says `invalid choice` for a command the docs mention"

Your CLI is older than the release the docs describe. Reinstall the release wheel from
Q1 step 2 with `uv tool install --force`, and keep plugin and CLI on the same version.

## Q9 — "What should a build session do, and not do?"

1. **Prove a send only through the request page** (Q4): the run and its PR number appear
   there. Don't run cloud-login or log-reading commands, or install extra packages, to
   prove it.
2. **Don't change the machine's tooling without asking** (installing packages, changing
   global config, reinstalling the CLI). Say what is needed and wait for a yes.
3. **Record the real start time when the build begins**, and pass it to
   `report-run --started-at`. Never invent one.
4. **A signed packet can still hold open questions.** Stop and ask the human before any
   edit, then post the questions as a `blocker` note and the answers as a `note` (Q4).
5. **Check the packet's "no change needed" claims against the repo before planning.**
   Put every deviation in the PR description and in a `note`, and keep it as small as possible.
6. **Check the physical setup before the baseline** (for example a phone's `adb devices`
   must show `device`, and build tooling must work). Say up front what cannot be verified.
7. **Commit only the files this work touched.** Check `git status` first; leave unrelated
   local edits and `.claude/` out.
8. **Report what was not verified**, in the PR and in the run report, never as a footnote.
9. **Send progress notes at the milestones**: plan approved, blocker hit, PR raised.

---

## The verification habit

Symptom → run the check → read the real output → fix the named thing → re-run. When a
session *says* it received or sent something, show the 200 or the request page — or the
claim is unproven.
