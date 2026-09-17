# Getting started: connect your code and your cloud

Everything a new team needs, in one page and in plain language. Four steps, and only one of them
needs somebody technical.

> **The whole thing in a minute.** You sign in, point us at your code, optionally give us
> **read-only** access to your cloud, and confirm that what we detected about your product is
> right. That's it. **Nothing in your systems is changed, moved or deployed** — we read, describe
> and suggest. Every cloud connection is read-only, and nothing we write about your architecture
> counts until one of your people signs it.

Looking for security, compliance and audit detail, exact permission lists, or Terraform? That's the
[Customer Onboarding & Security Guide](onboarding.md) — this page is the short version.

> **Coming change (decided 2026-09-17):** the per-repository choice between local and hosted mode is being removed — VyomGrid will read every connected repository on its own servers, and your own copy of the code will only be needed by a developer writing code. This page updates when that work ships; until then it describes the product as it works today.

---

## Step 1 — Sign in and create your organization

### How do I get an account?

Use the invite link the VyomGrid product owner sent you. Opening that link is what creates your
organization and makes you its admin. If you sign in without one, your account sits in a waiting
state until an existing admin adds you to a team.

### What is an "organization"?

It's your private boundary — your code, your people, your connections all live inside it, and
nothing crosses between organizations. One organization represents one product, even if that product
is spread across several repositories.

### Who should do the setup?

Whoever knows the product. Steps 1, 2 and 4 need no engineering — they're sign-in, paste-a-URL, and
review-and-confirm. Only Step 3 (cloud) needs someone with access to your cloud console, and you can
hand that one step to them without giving them an account.

---

## Step 2 — Connect your code

Go to **Settings → Connected repos**, say where the repository is hosted (GitHub, GitLab, Azure
DevOps or Bitbucket), and paste its URL. An org admin does this. Once one repository is connected,
the form is tucked behind a **Connect another repo** button.

### Which mode should I pick?

It's a per-repository choice, and **local mode is the default**. The two are compared side by side in
[the onboarding guide](onboarding.md#two-ways-to-connect-your-repo--pick-one).

**The providers differ in how hosted mode is set up.** GitHub has an app you install in a couple of
clicks, so hosted mode is offered right in the form. GitLab, Azure DevOps and Bitbucket have no app
to install: for those the form connects the repository in local mode, and hosted onboarding needs a
read-only access token stored in your org's own secret store — under the name `gitlab-token`,
`ado-pat` or `bitbucket-token` — which we never hold.

### What does hosted mode involve? (GitHub)

Choose **Hosted, by installing the VyomGrid GitHub App**, then **Connect and install GitHub App**.
GitHub shows you two screens of its own:

1. **Install** — tick only the repositories VyomGrid may read. The app can read repository contents
   and metadata, and nothing else: no write access, no issues, no pull requests, no webhooks.
2. **Authorize** — used once, to confirm the installation really belongs to you, then thrown away.

You're returned to Settings, and the repository's **Access** column shows *GitHub App installed*.
If you closed GitHub before finishing, the column shows *install not finished* — click **Finish
installing** to pick up where you left off. Nothing is installed on your computer.

### What does local mode involve?

Keep **On your own machine or CI** selected and click **Connect**. The repository's onboarding
checklist then shows the exact command to run, with your organization and connection already filled
in. Run it from the root of your copy of the repository. It reads the files there without cloning anything; what it sends back is listed under *What actually gets uploaded?* below:

```bash
export AGENT_PLATFORM_PAT=<paste-your-api-token-here>
agent-cli onboard --repo-path . --org-id <filled-in> --connection-id <filled-in>
```

### Where do I get the token it asks for?

Click **Mint a token for this command** right under the command, or mint one at **Settings → API
tokens → Mint token**. Copy it straight away — it's shown once — and put it in place of
`<paste-your-api-token-here>`.

This is the one step nobody can do for you — the token is per-user and it's what proves who you are.
**Without it the command still runs, but nothing reaches your dashboard**, and the command prints a
warning saying so. You don't need to set a server address; it defaults to `https://app.vyomgrid.com`.

### How do I check I'm set up correctly before running anything?

Run this in your project root — it reads your setup, changes nothing, and names anything missing:

```bash
agent-cli doctor --repo-path .
```

Every line is one prerequisite, marked `[OK  ]` or not, followed by what was found. When they all
pass you're ready. Run it any time a command behaves oddly; the failing line is usually the whole
answer.

### What actually gets uploaded?

The first-draft architecture description, a draft repository profile, the answers and labels you
give on Product, run progress, and a **word-for-word copy of your existing documentation** — text files under `docs/`,
`constitution/` and `incidents/`, plus top-level README, CONTRIBUTING, CHANGELOG, AGENTS and CLAUDE
files — which is kept until you disconnect the repository. **Never your source code or your
secrets.** The structural map of your code is built during the run and not kept. In hosted mode your code is cloned into a
temporary sandbox for the run and wiped straight afterwards; it is never stored.

### What if our product spans several repositories?

That's normal and supported. An admin first says how many repositories make up the product — under
**"Your repositories"**, no cap, editable any time — then connects them one at a time; progress
reads "*N* of *M* connected". A single-repo product just answers `1`.

### What happens after I connect?

**Settings → Connected repos** has two sections. **"Your repositories"** is where you declare the
count and connect each one. **"Reached and read"** shows one row per connected repository, answering
two questions: can we reach it, and have we read it. **Set up** runs the first time, **Re-read** after
that (or **Finish installing**, if the GitHub install wasn't finished). Set up reads your repository
and drafts a first description of your product; it takes a few minutes. Once every declared
repository has been read, a banner appears: **"Go to Product to answer questions."**

The full checklist, the local command, and your project notes sit behind that row's **More**
disclosure:

- **Needed** — we can reach your repository, your code has been read, and your architecture
  description was drafted. If one of these fails, setup fails, and a **Why did this fail?** link shows
  what to check.
- **Extras — never block setup** — your documentation, your project notes, and a few checks on them.
  An extra that fails is shown, but setup still succeeds.

A connected repository can't be edited — to change one, remove it and connect it again. Removing
clears everything learned from that repository, and the app warns you twice: once under the connect
form, once in the remove confirmation.

What setup produces lives in **Product**, in the left sidebar: your Product Profile, the architecture
description (each part marked *draft* or *signed*), and, once features have finished, the rework
tracker. Product also walks you through five steps and shows which one is open and what to do next
— see Step 4.

---

## Step 3 — Connect your cloud (optional, read-only)

This step lets the platform understand your running infrastructure and your incidents. It is
optional, it is always read-only, and **we never create or hold a password or key for your cloud.**

### Where do I do it?

**Settings → Connect cloud** — one card per cloud. The panel walks you through it: it asks what you
want us to be able to read, hands you the exact thing to run in your own console, takes the values
you paste back, and verifies the connection. **Use the panel** rather than assembling steps by hand.

### I'm not the person who can do this. Now what?

Use the card's **hand this step to whoever holds access** option to generate a connection link, and
send it to them however you normally would. They need **no account**, the link does exactly one
thing — finish that one cloud connection — and it can't read your repositories, runs, people or
anything else. It expires after 14 days, you can revoke it instantly, and your card shows you
whether it's been opened yet.

### What do I need to run, per cloud?

One thing, in your own console, generated for you by the panel:

| Your cloud | What the panel hands you | What it creates |
|---|---|---|
| **AWS** | a CloudFormation template (or Terraform, if you prefer) | a read-only role we can use, for the regions and scopes you ticked |
| **GCP** | a short script to run in the project you're connecting | a read-only service account only our connection may use |
| **Azure** | a consent link plus a short script | our application in your directory, with read-only access at the scope you choose |
| **Supabase** | a webhook/log-drain destination | nothing at all — no database credentials needed |

Every card keeps the exact text it's about to run behind a **"show me exactly what this runs"**
toggle — one click, never hidden. Nothing on any path asks you to create a permanent credential.

### What can you actually do once it's connected?

**Read, and propose.** We read configuration to reason about your infrastructure and your incidents,
and the agents write up suggested changes with the exact commands — **they never apply a change to
your cloud.** Your own cloud permissions and your sign-off are the controls.

### What about Supabase, if we store sensitive customer data?

The recommended setup needs no database credentials: you point a webhook or log drain at our
incident endpoint so only error traces reach us. **Your application tables and customer records are
never read.** If you want deeper error diagnosis later, the panel describes a locked-down read-only
role limited to your log table alone.

### Can I see what it can't do?

Yes — once a connection is live, its card lists what the grant cannot reach, and points you at your
own cloud's audit log so you can see our calls in your records rather than taking our word for it.
If a connection turns out to have more access than it needs, the card warns you until you narrow it.

### Do I have to connect a cloud to use the product?

No. Connecting your code is enough to get started, and cloud access is a separate decision you can
make later. Local mode and a cloud connection are independent: one decides where your *code* is
read, the other whether we may read your *cloud configuration*.

---

## Step 4 — Confirm what the platform learned

### What is it?

As your repository is connected and read, **Product** (in the left sidebar) walks you through five
steps:

1. **Connect your repositories** — a repository is linked.
2. **Read the code** — we've read your code.
3. **Answer our questions** — the AI works out what it doesn't know and asks; anyone on your team can
   answer.
4. **Review what we drafted** — a first description of your product, along with what we worked out
   about its parts — but nobody has confirmed any of it yet. On the introduction, context & scope,
   and glossary sections, anyone on your team can leave **Suggest a change** — a short note the AI
   reads the next time an admin redrafts (**Re-run understanding**); a note stays in force until it's
   withdrawn. You'll see a note here if your draft is older than your latest answers or notes.
5. **Sign it off** — everything we need to know has a human answer, no question is left open, and
   every part of the description has been signed by someone. Sign or send each section back right
   here; sending one back also withdraws its notes, and a fresh sign-off request opens if the text
   changed while yours was waiting.

Each step shows done, in progress, not started or blocked; a blocked step just means what it needs
hasn't happened yet, not that you're doing anything wrong. The open step is the one to act on next.

### What are the parts of my product?

Product shows a tree: your product, each repository under it, and the folders inside each
repository, three levels deep. Each one can be labelled **backend**, **frontend**, **database** or
**other**. Where we could work a label out from your code we suggest one, marked *suggested*, and it
stays a suggestion until a person confirms it — each suggested row has its own **Confirm**, or change
any one from its dropdown. Use **Expand all** / **Collapse all** and the filter box to find your way
around a large repository, and the header above each repository's folders says how many there are and
how deep.

The tree appears for every repository that has been read, even before you've connected them all — it
doesn't wait for the whole product to be set up. A repository read before folders were captured shows
"We haven't captured this repository's folders yet." with a **Re-read this repository** link that
fixes it at no extra cost; a repository with nothing below its root says so plainly instead of showing
an empty tree.

Labels tell us which part of your product each folder is — they scope how your architecture
description and product understanding are written. They never change what we read: the whole
repository is always read.

### How do I answer the questions?

There is no long form to fill in. As your code is read we work out what we can and ask about what we
genuinely can't — each question appears on Product as its own card with a few options to choose
from, a box for an answer of your own, and **I don't know** if it doesn't apply. If a question isn't
worth answering, **Dismiss** it. Each card says which repositories prompted it.

Answering is your decision — nothing goes to a separate signature step. Questions appear once every
repository you declared has been read.

### Why does it say my code changed?

A push re-reads your code so impact checks on pull requests stay current, but it deliberately does
**not** redo the whole understanding of your product — that would re-ask questions you have already
answered. When your code has moved on since the last time we worked out what the product is, Product
says so, and an admin can click **Re-run understanding** when it's worth doing.

### How do I sign off on the architecture description?

Once your code has been read, a first description appears in parts (an introduction, the moving
pieces, and so on). Click **Ask for sign-off** on a part — usually right on the Product page — to
send it to the right person's inbox. If nobody at your organization has been assigned that role yet,
it goes to an admin as a stand-in, and says so plainly. That person opens **Inbox** and approves it
there — asking never signs anything by itself.

### What if a signed part changes later?

If the underlying code changes enough that a signed part no longer matches, it's marked **needs
re-signing**. Nothing is undone or blocked — it's a signal that someone should look again and click
**Re-sign**, using the same request-and-approve flow.

### Can an admin bring in the rest of the product automatically?

Once your repository list is confirmed, an admin can click **Import your product** on the Product
page to build a first list of its parts and how they connect. If a part already exists under a
different description, you'll be asked to choose what to do with it — in plain words, not code —
before it continues.

### Can I change any of this later?

Yes. Answers, sign-offs, and the imported list all stay open to change over time. **Re-scan** on the
repository refreshes what setup detects; nothing here is final.

---

## Using it in Claude Code

### How do I install the plugin?

Two commands:

```bash
claude plugin marketplace add Mikhil1990/sdlc-agent-loop-marketplace
claude plugin install sdlc-agent-loop@sdlc-agent-loop-marketplace
```

The marketplace is private to your organization, so you don't need a copy of our code — the Git
access your org was granted covers it.

### What do I get, and what's the quickest way to finish setup?

Seven skills: the six-part development loop (`/sdlc-agent-loop:product-understanding`,
`incident-learning`, `change-impact`, `code-correction`, `feature-planning`, `feature-build`) plus
`local-onboard`. Ask Claude Code to run **`local-onboard`** and it chains the rest of the setup for
you — installing the command-line tool at the right version, running the health check, and running
the onboard command, asking you for your token and IDs rather than guessing.

### Which version of the command-line tool do I install?

Don't pick one by hand. The dashboard shows the current install command when you connect a
repository, and the `local-onboard` skill reads the right version itself. The plugin and the tool are
released as a matched pair, so taking what you're shown keeps them in step.

### Do I have to use Claude Code?

No. Any local AI coding assistant works, and every command can be run by hand in a terminal. The
plugin is just the most automated route.

---

## If something goes wrong

| What you see | The fix |
|---|---|
| `codebase-memory-mcp` not found | It installs separately — it's a Python tool, not an npm package. Install it and make sure it's on your `PATH`. |
| Authentication / "no token set" failures | The token isn't exported in the terminal you're actually using. Re-run the `export` line, or add it to your shell profile. |
| `agent-cli` isn't a recognized command | The tool isn't installed, or isn't on your `PATH`. Use the install command from your dashboard, or let `local-onboard` do it. |
| You onboarded but the dashboard shows nothing | Usually the token wasn't set, so the run reported nowhere — look for the `WARNING: AGENT_PLATFORM_PAT is not set` block in its output. Export the token and run again. Otherwise, check you copied the command from *this* repository's checklist: the connection is per repository. |
| A repository shows *install not finished* | GitHub was closed before the install completed. Click **Finish installing** on that repository. |
| "No cloud credentials could be resolved" | Either connect a read-only cloud grant in the web app, or set your own cloud credentials locally. The message names both. |
| A connection won't verify | On AWS, check you picked at least one region; on GCP, that you pasted both values the script printed. The card says which check failed. |

When in doubt, run `agent-cli doctor --repo-path .` and read the first line that isn't `[OK  ]`.

---

## Turning access off

Revocation happens in **your** console and takes effect immediately: delete the role or stack in
AWS, the identity pool or the impersonation binding in GCP, our application in your Azure directory,
or the webhook and database role in Supabase. For code, uninstall the app in GitHub (**Settings →
Applications → Installed GitHub Apps → VyomGrid → Uninstall**) — the connection then stops cloning —
or revoke your token in **Settings → API tokens**.

**Deleting a connection inside VyomGrid is not revocation** — it removes our record of it, but it
cannot reach into your account. If revoking is what you mean, do it on your side first; it needs
nothing from us.

---

## Going deeper

This page is deliberately short. For the data-custody matrix, compliance mapping, exact
least-privilege permission lists, Terraform modules, audit-log queries, and how to supply project
documents yourself, see the [Customer Onboarding & Security Guide](onboarding.md).

Still stuck? Send us the output of `agent-cli doctor --repo-path .` — it names the failing
prerequisite directly.
