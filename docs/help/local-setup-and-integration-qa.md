# Using Claude Code with VyomGrid

*Last updated: 4 October 2026.*

> **How to use this page.** Save it as a file in your own repository — for example
> `docs/vyomgrid-local-setup.md` — and tell Claude Code: *"follow the setup path in
> docs/vyomgrid-local-setup.md"*. Each question below is **symptom → check (a command) → fix**, so
> the session runs the checks itself and only asks you for what is yours: creating a token in the
> browser, and answering open questions.
>
> **Keep your copy current.** Your saved copy does not update itself. After each plugin update,
> compare the *Last updated* date above with this page in the app, and save it again if it changed.
>
> **The golden rule:** never trust a claim that something was received or sent — show the real
> command output, and confirm on the request page in the web app.

---

## What your machine does — nothing more

Everything is decided and approved in the web app (`https://app.vyomgrid.com`) — how that works is
in [Working on a request](roles-and-reviews.md). Your machine does three things:

1. **Receive** — pick up the approved work from the web app.
2. **Build** — make the change in your own repo and **raise the pull request yourself** with your own
   git.
3. **Report** — send a run report back, so the request page shows the result.

Your token (`AGENT_PLATFORM_PAT`) lets your machine read, report back and post updates. **It can
never approve, sign or decide anything** — that happens only in a signed-in browser.

**One token, one org.** The token is bound for good to the org you were in when you created it, and
every read and send is limited to that org. The only way to get it wrong is to create it while inside
the wrong org — see Q2.

---

## Q1 — "New machine. How do I set up?"

You need Python 3.10 or newer with [`uv`](https://docs.astral.sh/uv/), and Claude Code.

1. **Install the plugin first:**
   ```bash
   claude plugin marketplace add Mikhil1990/sdlc-agent-loop-marketplace
   claude plugin install sdlc-agent-loop@sdlc-agent-loop-marketplace
   ```
   The marketplace is public; you don't need a copy of our code.
2. **Install the command-line tool** with the `uv tool install` line the plugin's README shows. Don't
   pick a version by hand: the plugin and the tool are released as a matched pair, and the README
   names the right one. The code-map engine the tool uses comes bundled with it — nothing else to
   install. Check with `agent-cli --version`.
   Installed it before version 0.7.2? Run `uv tool uninstall agent-platform` first. The tool has a new
   name, and both names provide `agent-cli`.

   **To take the newest release later**, run these two lines, then start a new session:
   `uv tool install --upgrade vyomgrid-agent-platform --find-links https://github.com/Mikhil1990/sdlc-agent-loop-marketplace/releases/expanded_assets/latest`
   and `claude plugin update sdlc-agent-loop@sdlc-agent-loop-marketplace`. Update both: the plugin and the
   tool are released as a pair. `agent-cli doctor` tells you when the tool is behind (Q3).
3. Create and save the token — Q2.
4. **The session then runs `agent-cli doctor` and the receive and send checks itself (Q3) and shows
   you the output.** Setup is done only when all of them pass.

To open pull requests, `gh` must be signed in for your repository.

### What do I get?

Eight skills, each invoked as `/sdlc-agent-loop:<name>`:

- **For code:** `product-understanding`, `incident-learning`, `change-impact`, `code-correction`,
  `feature-build`.
- **For your cloud** (read and propose only — they never change anything): `infrastructure`,
  `devops`, `sre`.

### Do I have to use Claude Code?

Yes. The local work runs as a Claude Code skill (`feature-build`), and other coding tools are not
supported. The skill follows your repo's `CLAUDE.md`. Design (the spec plan, the task file and the
evidence page) is written in the web app only — there is no local planning skill. The commands on
this page can still be run by hand in a terminal to check your setup.

## Q2 — "Where does the token live, and who creates it?"

- **Only you create it.** In the web app: **Settings → Advanced → API tokens → Create a
  token**. It is shown once.
- **Order matters:** switch to the correct org in the web app **first**, and note the org
  name in the header — Q3 checks the token against it.
- **Where it lives:** `.claude/settings.local.json` in your repo. You paste the value
  yourself — never into a chat:
  ```json
  { "env": { "AGENT_PLATFORM_PAT": "<paste-your-token-here>" } }
  ```
  Claude Code loads it at session start, so **restart the session** after editing.
- **Keep it out of git — check, don't assume.** The session runs
  `git check-ignore -q .claude/settings.local.json`. If it is not ignored, the session
  adds `.claude/*.local.*` to `.git/info/exclude` (this machine only; nothing to commit)
  and re-checks. The same rule covers the pull request log in Q5.
- **Keep generated files out of git too.** A build regenerates the repo map
  (`codebase-map.json`, `.sdlc-agent/`). The session adds both to `.git/info/exclude`
  the same way and checks with `git check-ignore -q codebase-map.json .sdlc-agent`.
- **Other coding tools:** `export AGENT_PLATFORM_PAT=…` in the shell works too.
- `AGENT_PLATFORM_API_URL` defaults to `https://app.vyomgrid.com`; set it only for a self-hosted
  deployment.

## Q3 — "How do I prove I can RECEIVE and SEND?"

First, `agent-cli doctor --repo-path .` — every line should start `[OK  ]`. It checks that the
code-map engine resolves and answers, that `AGENT_PLATFORM_PAT` is set, that the hosted app is
reachable and accepts your token, that `agent-cli` is the newest version the app knows, and that this
repo has a code map. If the version line fails, run the two update lines from Q1. The first line that isn't
`[OK  ]` names what to fix.

Then the session runs all three and shows the real output:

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
- `ready-work` lists approved work waiting for a build. **Empty is a valid answer** — see Q8.
- `/api/ping` returning your org proves the send direction works.

## Q4 — "How does a build receive its approved work?"

1. Take the two ids from the `ready` bucket of `agent-cli ready-work` — the work's id (used as
   `--packet-id` below) and the request's id (`--dossier-id`).
2. **Record the real start time now** (ISO 8601, e.g. `date -u +%Y-%m-%dT%H:%M:%SZ`). The
   report needs it and it must never be invented.
3. Admit it — this refuses anything not signed, and there is no way to skip it:
   ```bash
   agent-cli admit-packet --packet-id <id> --expected-type feature_spec
   ```
   If it refuses, show the human the message as-is; it names what is missing.
4. Read the approved work itself:
   ```bash
   curl -s -H "Authorization: Bearer $AGENT_PLATFORM_PAT" https://app.vyomgrid.com/api/packets/<id>
   ```
5. **If it has open questions or TBDs, stop and ask the human** before any edit.

### Your repo docs in Claude Code

When you build a request in Claude Code, pass the two ids to `plan-context` so your session reads the request's repo docs. `plan-context` gives the repo docs under the old size limit. The hosted Analysis and Design runs read only the pages chosen for the request, and the request page lists them under "What this run read":

```bash
agent-cli plan-context --repo-path . --repo-connection-id <repo-connection-id> --dossier-id <request-id>
```

The request id is in the request page's address; the repo connection id is on the repo's row in Settings → Repos. With your token set, the output includes `repo_docs` (the pages), `repo_docs_pages` (their keys) and `context_manifest` (what was kept, trimmed or left out). It also includes `build_commands` (your repo's build and test commands), `gate_conditions` (the security and UX conditions signed on the request) and `not_in_slots` (any text too long for the other keys, in full). Without the ids or the token it prints exactly what it did before.

## Q5 — "How do I report back, and how do I know it landed?"

After you raise the pull request on your git host:

```bash
agent-cli report-run --action feature-build --status succeeded \
  --started-at <recorded start time> --pr <PR number> \
  --dossier-id <request id> --packet-id <id>
```

Use `--status failed --error "<what went wrong>"` if the build failed.

- **It landed** only if it prints `AGENT_PLATFORM_RUN_ID:<id>`.
- **It did not land** if it prints `run not reported … will retry` — it still exits 0,
  so read the output, not the exit code. Fix the cause (Q6/Q7) and run `report-run` again.
- **The proof on the web app:** the request page records *"Build succeeded for PR #N."*, and — for a
  GitHub repository — its Implementation stage shows **View pull request**. Both need
  `--action feature-build` and the request or work id.
- **If the request still says "No pull request linked yet"** (the link couldn't be worked out, or
  the repository isn't on GitHub), ask the request's Tech Lead or an admin to click **Add the link**
  on the request page. Only GitHub pull request links are accepted.
- **Record the pull request locally.** Append one row to `.claude/pr-log.local.md` (create it if
  missing): date, pull request link, branch, request id, run id, and whether the report landed.
  This file stays on your machine — confirm with `git check-ignore -q` (Q2) before
  writing, and never commit it.

### Posting progress while you work

A session can post a short update to the request — progress, a blocker, or a note — which appears
on the request page under **Updates from the local session**. There is no `agent-cli` command for
this; post it directly:

```bash
curl -s -X POST -H "Authorization: Bearer $AGENT_PLATFORM_PAT" -H "Content-Type: application/json" \
  -d '{"kind": "progress", "text": "Tests written; implementing the API change next."}' \
  https://app.vyomgrid.com/api/dossiers/<request id>/notes
```

`kind` is `progress`, `blocker` or `note`; text is up to 4,000 characters. An update is for people
to read — it never decides anything.

## Q6 — "Everything returns 401"

The token is missing, expired or revoked in this environment. In order:

1. `printenv AGENT_PLATFORM_PAT` — empty means the session started before the token was
   saved. Fix per Q2, **then restart the session**.
2. Set but still 401 — the token was revoked or re-created; create a new one (Q2).

Approving, signing or deciding with a token returns **403** by design — do those in the web app.

## Q7 — "403 or 404 with a fresh token"

Org mismatch: the token is bound to an org that cannot see this request, and a token
can never be moved. Check the org in `/api/me` (Q3). Sign in to the web app under the
right org and create a new token there.

## Q8 — "`ready-work` is empty but the web app shows everything signed off"

Empty just means no approved work is waiting for a build. Check, in order:

1. **Nothing to build yet** — the request page's Activity shows whether the planning step ran. If
   it says it succeeded but nothing is waiting, tell us, with the request's URL.
2. It was **sent back** by a reviewer — the `sent_back` bucket names the reason; fix it in the web
   app.
3. The build already ran — `ready-work` only lists work with no successful build yet.
4. Wrong org — Q7.

## Q9 — "`agent-cli` says `invalid choice` for a command on this page"

Your command-line tool is older than your plugin. Check with `uv tool list`, then reinstall with the
line from the plugin's README, adding `--force` after `uv tool install`.

## Q10 — "No cloud credentials could be resolved"

The cloud skills (`infrastructure`, `devops`, `sre`) need read access to your cloud. Either connect a
read-only cloud grant in the web app (**Settings → Cloud**, see
[Getting started](connect-your-repo-and-cloud.md)), or use your own credentials on this machine. The message names both. The variables the tool reads — note the `AGENT_` prefix:

| Cloud | Your own sign-in | Variables read |
|---|---|---|
| **AWS** | your own keys | `AGENT_AWS_REGION`, `AGENT_AWS_ACCESS_KEY_ID`, `AGENT_AWS_SECRET_ACCESS_KEY`, `AGENT_AWS_SESSION_TOKEN` (optional) |
| **GCP** | `gcloud auth application-default login` | `AGENT_GCP_PROJECT_ID` |
| **Azure** | `az login`, or a client secret | `AGENT_AZURE_TENANT_ID`, `AGENT_AZURE_CLIENT_ID`, `AGENT_AZURE_CLIENT_SECRET` |

Each value may instead live in the secret store your org uses, under the matching lower-case name
(`aws-region`, `aws-access-key-id`, and so on). The environment variable is checked first.

## Q11 — "How do I build the code map on this machine?"

From the root of your project:

```bash
agent-cli onboard-repo --repo-path .
```

No copy of the repository on that machine (say, a CI job)? Use `--repo-url <your repository's
address>` instead; it clones with whatever git sign-in that machine already has. This is a local
build only — it never changes the connection you made in the web app, and reports nothing to it.

## Q12 — "The app I'm testing just misbehaved. Can the agent see the logs?"

Run one log digest (it reads, writes one file, and exits — it never keeps watching):

```bash
az login   # once; the digest reads with your own Azure account
agent-cli logdigest --file ./logs/app.log \
  --provider azure --workspace-id <log-analytics-workspace-id> --window 30m
```

It merges your log file(s) with the last 30 minutes of cloud-side problems into one
`logdigest-<timestamp>.jsonl` and a short `.md` summary beside it — the agent reads the summary
first. `--provider` also takes `aws` or `gcp`; leave it out for a file-only digest. For Azure, the
tool needs the Azure query library: install the tool with `uv tool install --with
azure-monitor-query …` (the same line from the README). If the cloud half could not be read, the
summary opens by saying so and naming the fix.

---

## Q13 — "How do I build approved work in Claude Code?"

Run the `feature-build` skill: `/sdlc-agent-loop:feature-build`, or say "what is ready for me?".
It checks this machine first (Q3's `agent-cli doctor`), then works in two modes.

1. **Find the work.** It reads `agent-cli ready-work` once, at the start. If a question you asked
   earlier is still open, it names the question and who has it, then stops. Run the skill again
   after the web app shows the answer. Nothing runs in the background.
2. **Mode A — test the claims.** It admits the signed Design and writes one local file,
   `.sdlc-agent/work/<packet-id>.md`, with the spec plan, the evidence page and the task file. It
   tests each evidence statement against your code and marks it confirmed, wrong (with
   `file:line`) or not testable. You confirm each *wrong*. A request that was designed before
   evidence pages existed says "No claims to check" and goes straight on. If part of the page could
   not be written, it tests what is there and tells you which parts were not checked.
3. **Questions.** A simple tech question goes to you, in the session. A complex tech or
   architecture question goes to the web app, to the tech lead or architect. A product or
   business question goes to its owner there. After any routed question the skill stops.
4. **Mode B — build.** It writes the code and tests, self-checks the change, and — after you
   confirm and the tests pass — opens a **draft** pull request.
5. **Report back, one way.** It sends one build record to the web app (your answers, each claim's
   result, what changed). It shows in the request's digest. Nothing comes back to the session.

If the Tech Lead sent the Design back, the skill tells you the reason. Revising happens in the web
app.

---

## The verification habit

Symptom → run the check → read the real output → fix the named thing → re-run. When a
session *says* it received or sent something, show the output or the request page — or
the claim is unproven.
