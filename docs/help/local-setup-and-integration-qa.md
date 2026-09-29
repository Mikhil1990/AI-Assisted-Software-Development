# Local setup & integration Q&A — for Claude Code sessions

> **What this file is:** the agent-readable counterpart to
> [onboarding.md](onboarding.md). A new user hands this file to Claude Code on a fresh
> machine and says *"follow the setup path in this file"*. Every Q&A below is written as
> **symptom → check (a command) → fix**, so a coding-agent session can run the checks
> itself, diagnose from live output, and only involve the human for steps that are
> physically theirs (creating a token in the browser).
>
> **Audience:** any developer on any repo connected to the VyomGrid web app
> (`https://app.vyomgrid.com`). **Security classification:** public / customer-facing.
> **The golden rule this file enforces:** never trust a session's claim that the
> integration works — verify with real command output, and when it matters, with the
> hosted app's own telemetry.

---

## The mental model — what talks to what

One local machine talks to the hosted web app over HTTPS with one credential:

| Direction | What travels | How |
|---|---|---|
| **Web app → local** (receive) | approved specs, packets, request state | `agent-cli ready-work`, `GET /api/dossiers/<id>`, `admit-packet` — all reads with the PAT |
| **Local → web app** (send) | run reports, build outcomes | `agent-cli report-run` → `POST /api/runs`; the PR itself lives on the git host |
| **Auth** | which org you are | `AGENT_PLATFORM_PAT` (created in the web app, per user); `AGENT_PLATFORM_API_URL` defaults to the hosted app |

The PAT is **read-and-report** by design: it can never approve, sign, or decide
anything — human decisions happen only in the web app, in the browser.

**The token is also the org binding — one token, one org, both directions locked.**
The token is bound to whichever org you were in when you created it, and that binding
is permanent (a PAT has no "switch org"; only browser sessions do). Every read is
filtered by that org server-side — another org's data is not in the result set, not
merely hidden — and everything you send is stamped with the same org, server-side.
From a local session you cannot read from or send to the wrong org, even by accident.
The only failure mode left is creating a token *while inside the wrong org* — which is
why the setup order in Q2 matters, and why Q4's read-back exists.

---

## Q1 — "New machine. How do I set everything up from scratch?"

Give Claude Code this checklist; it runs each step, skipping what exists:

1. Plugin (Claude Code users):
   ```bash
   claude plugin marketplace add Mikhil1990/sdlc-agent-loop-marketplace
   claude plugin install sdlc-agent-loop@sdlc-agent-loop-marketplace
   ```
2. The CLI (the wheel on the plugin's own release — the plugin and CLI are a matched pair; never mix versions):
   ```bash
   uv tool install "agent-platform[monitoring] @ https://github.com/Mikhil1990/sdlc-agent-loop-marketplace/releases/download/v0.6.15/agent_platform-0.6.15-py3-none-any.whl"
   agent-cli --version
   ```
   Machine-wide, works in every repo, no venv needed. The plugin's README names the exact version.
3. The credential — see Q2.
4. Health check + repo map:
   ```bash
   agent-cli doctor --repo-path .
   agent-cli onboard-repo --repo-path .
   ```
5. Prove both directions of the integration — Q4 (receive) and Q5 (send).

## Q2 — "Where does the PAT live, and who creates it?"

- **Who creates it: only the user.** In the web app: **Settings → Advanced → API
  tokens → Create a token**. It is org-scoped and shown once.
- **⚠️ Order matters: the token binds to whichever org you are in when you create
  it, permanently.** So switch to the correct org in the web app **first**, and note
  the org name shown in the header while the creation screen is open — that name is
  the ground truth the setup verification reads back against (Q4).
- **Where it lives: `.claude/settings.local.json` in the repo** (git-ignored by
  default — the token never lands in git). A session may prepare the file but the user
  fills in the value themselves; the token is never pasted into a chat:
  ```json
  { "env": { "AGENT_PLATFORM_PAT": "<paste-your-token-here>" } }
  ```
  Claude Code injects `env` keys into every session — after a session restart, the
  token is simply there. (Self-hosted deployments also set
  `"AGENT_PLATFORM_API_URL"` here.)
- **Fallback:** `export AGENT_PLATFORM_PAT=…` in the shell works anywhere (CI, other
  coding tools). The settings file is the ergonomic default for Claude Code.

## Q3 — "`agent-cli doctor` reports something. How do I read it?"

`doctor` is the single source of truth for setup state — run
`agent-cli doctor --repo-path .` and fix exactly what it names:

| Doctor says | Meaning | Fix |
|---|---|---|
| `AGENT_PLATFORM_PAT` not set | No credential in this environment | Q2 — check `.claude/settings.local.json`; after editing it, **start a new session** (env is injected at session start) |
| `codebase-memory-mcp` not on PATH | The graph engine is missing | Install per the plugin README's pinned command (a Python tool — **not** npm) |
| target repo not onboarded / no `codebase-map.json` | This checkout isn't indexed | `agent-cli onboard-repo --repo-path .` |
| wrong API URL | Pointing somewhere unexpected | `AGENT_PLATFORM_API_URL` defaults to `https://app.vyomgrid.com`; set it only for self-hosted |

Setup is done only when doctor is fully green. Everything else below assumes it.

## Q4 — "How do I PROVE the local setup can RECEIVE from the web app?"

Run these with real output — a 200 is the proof, not a feeling:

```bash
# Who am I, which org does this token see? (auth + org binding in one call)
curl -s -H "Authorization: Bearer $AGENT_PLATFORM_PAT" https://app.vyomgrid.com/api/me

# Can I read an approved request? (the receive path every build starts from)
curl -s -H "Authorization: Bearer $AGENT_PLATFORM_PAT" \
  https://app.vyomgrid.com/api/dossiers/<dossier-id-from-request-page-url>

# What work is waiting for this machine?
agent-cli ready-work

# Can I WRITE, and to which org? (see Q5)
curl -s -X POST -H "Authorization: Bearer $AGENT_PLATFORM_PAT" https://app.vyomgrid.com/api/ping
```

Expected: `/api/me` returns your user + org; the dossier call returns the request JSON;
`ready-work` lists buckets (possibly empty — empty is a valid answer, see Q8).

**The org-binding read-back (do this once at setup):** `/api/me` returns the token's
bound org in human terms. The session should read it back and confirm:

> "This token is bound to org **PocketGrid**, user **shetty.mik@gmail.com**. Is that
> the org this repo's work lives in?"

- **One org** in the response's `orgs[]` → bind silently, nothing to ask.
- **Multiple orgs** → the session lists them and asks which one this repo belongs to.
  Never assume.
- Once confirmed, record it so future sessions verify automatically instead of asking:
  ```json
  { "env": { "AGENT_PLATFORM_PAT": "…" },
    "vyomgrid": { "expected_org_id": "<org id from /api/me>" } }
  ```

## Q4b — "How do I know my token talks to the RIGHT org?"

Three layers, in order of strength:

| When | What verifies the org | Ground truth |
|---|---|---|
| Setup, first time | `/api/me` read-back + one human yes/no (above) | The org name you saw in the browser while creating the token (Q2) |
| Setup, every later session | `/api/me` vs. the recorded `expected_org_id` | Your own recorded confirmation |
| Per request | Fetching the dossier from the request URL — **a 200 is the org proof by definition** | The request URL itself (org-scoped query: wrong org gets 404/403, never the wrong data) |

`POST /api/ping` gives the same read-back on the write path (org name + user, not a UUID).

After setup, the per-request check needs no human at all: if the session can read the
request it was told to build, the org question is already answered.

## Q5 — "How do I PROVE it can SEND to the web app?"

Sending is the reporting leg. After any real work (a build, a review), the session reports:

```bash
agent-cli report-run --help   # then report with the request/packet id
```

The external proof that the send landed — the hosted app's own telemetry, read with
your own cloud sign-in:

```bash
uv run --with azure-monitor-query agent-cli logdigest --provider azure \
  --workspace-id e51f3f6d-c61b-45a2-9b1c-3bc4bb857e3d --window 60m --all \
  --out /tmp/logdigest.jsonl
```

Read the printed `.md` first. **If it says `App Insights was NOT read`, report that
line and its fix (usually `az login`) before anything else** — never reason from a
file-only digest as if it were complete. The send is proven when `POST /api/runs`
appears with `ResultCode 200`.

**Before any real work — the write-path ping** ([ADR 0227](../decisions/0227-the-send-direction-gets-a-stateless-ping-and-append-only-session-notes-a-report-channel-never-a-decision-channel.md)):

```bash
curl -s -X POST -H "Authorization: Bearer $AGENT_PLATFORM_PAT" https://app.vyomgrid.com/api/ping
# {"org_id": "...", "org_name": "PocketGrid", "user_email": "...", "auth_source": "bearer"}
```

A 200 proves the token's write path works and names the org it is bound to. It stores nothing.

**Mid-run progress** — a session posts what it is doing, or what blocks it, and the request
page shows it under "Updates from the local session":

```bash
curl -s -X POST -H "Authorization: Bearer $AGENT_PLATFORM_PAT" -H "Content-Type: application/json" \
  -d '{"kind": "progress", "text": "Tests written, running the suite"}' \
  https://app.vyomgrid.com/api/dossiers/<dossier-id>/notes
```

`kind` is `progress`, `blocker` or `note` (default). Notes are append-only, oldest-first on
`GET` of the same path, and display-only — they never approve, sign or unblock anything.

## Q6 — "Everything returns 401. What's wrong?"

The token is missing, expired, or revoked in this environment. In order:

1. `printenv AGENT_PLATFORM_PAT` — unset ⇒ the session predates the settings edit or
   the file lacks the key. Fix per Q2, **then restart the session**.
2. Set but still 401 ⇒ the token was revoked or re-created — mint a fresh one (Q2).
3. 401 only on one call ⇒ that route needs more than the PAT (approvals and packet
   signing need a browser session — that's by design, see the mental-model table).

A burst of 401s on `GET /api/dossiers/…` in the log digest is the signature of a
session that ran before the token existed — create the token, re-run.

## Q7 — "403 on everything, but the token is fresh"

Org mismatch: the token is bound to an org that can't see this content (it can never
be re-pointed — see the mental-model note and Q4b). Check `/api/me` (Q4): the
`org_id`/`orgs[]` there must be the org the request lives in.
Sign in to the web app with the right account, or re-create the token under it.
(A 403 on a single config-change route with a fresh token is the admin-role gate —
org role is binary admin｜member, and config mutation is admin-only.)

## Q8 — "`ready-work` is empty but the web app shows every sign-off Done"

Empty buckets are a *valid* state — it means no signed packet is waiting for a build.
The common causes, checked in order:

1. **`GET /api/packets` has no `feature_spec` packet** (only `repo_handoff`) ⇒ the
   planning stage between sign-offs and the build never produced its packet. Check the
   request page's Activity for the level-2/planning job; if jobs there report
   `succeeded` while no packet exists, that is a platform bug — report it with the job
   id (known instance: level-2 jobs reporting `succeeded` with ~45s durations, no
   packet minted, and their `run_id` unfetchable — 2026-09-25).
2. The packet was **sent back** by a reviewer — `ready-work`'s `sent_back` bucket names
   the reason; revise and resubmit rather than rebuilding.
3. The build already ran — `ready` only lists packets with no successful build yet.
4. Org mismatch — Q7.

## Q9 — "`agent-cli` says `invalid choice` for a command the docs mention"

The installed CLI is older than the release the docs describe (e.g. `ready-work`,
`admit-packet`, `logdigest` are newer). Upgrade = install the new release wheel
(Q1, step 2, with `uv tool install --force`) and re-run. Don't hand-pick versions — the plugin and CLI move
as a matched pair.

## Q10 — "Private repo: clone or onboard fails"

`agent-cli onboard-repo --repo-url …` clones with whatever git sign-in the machine
already has — a private repo fails unless this machine can already `git clone` it.
Fix the machine's git credentials first, or run onboard against a local checkout
(`--repo-path .`). The hosted reading path (Section 2 of onboarding.md) needs nothing
on your machine — this Q is only about the local map.

## Q11 — "I don't use Claude Code. Does any of this still apply?"

The credential and CLI are tool-agnostic (env vars + HTTP). `.claude/settings.local.json`
is a Claude Code convenience; any other coding tool takes the same two exports:
`AGENT_PLATFORM_PAT` (and `AGENT_PLATFORM_API_URL` if self-hosted). Everything in
Q3–Q11 runs the same. By product decision, nothing in the platform may be reachable
through one vendor's plugin only.

---

## The verification habit this file exists to teach

Symptom → run the check → read the real output → fix the named thing → re-run the
check. And for anything that matters end-to-end: the web app's own telemetry (Q5) is
the neutral witness between your machine and the platform — when a session *says* it
exchanged data, the digest either shows the 200s or the claim is unproven.
