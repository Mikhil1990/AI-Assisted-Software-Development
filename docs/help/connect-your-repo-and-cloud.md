# Getting started: connect your code and your cloud

Everything a new team needs, in one page and in plain language. Five steps, and only one of them
needs somebody technical.

> **The whole thing in a minute.** You sign in, point us at your code, optionally give us
> **read-only** access to your cloud, confirm that what we detected about your product is right,
> and say who on your team signs off on what. That's it. **Nothing in your systems is changed,
> moved or deployed** — we read, describe and suggest. Every cloud connection is read-only, and
> nothing we write about your architecture counts until one of your people signs it.

Think of it like a new senior engineer's first week: they get a copy of the code, read your
architecture notes, are given read-only access to your cloud console, and learn who on your team
signs off on what. Setup is the written-down version of exactly that.

Looking for security and compliance detail, exact permission lists, or audit-log checks? That's the
[Security & cloud reference](onboarding.md). Writing code with Claude Code? See
[Using Claude Code](local-setup-and-integration-qa.md).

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

Whoever knows the product. Steps 1, 2, 4 and 5 need no engineering — they're sign-in, paste-a-URL,
review-and-confirm, and picking people. Only Step 3 (cloud) needs someone with access to your cloud
console, and you can hand that one step to them without giving them an account.

---

## Step 2 — Connect your code

Go to **Product → Repositories**, say where the repository is hosted (GitHub, GitLab, Azure
DevOps or Bitbucket), and paste its URL. An org admin does this. Once one repository is connected,
the form is tucked behind a **Connect a repository** button.

### How is my repo read?

The same way for every provider: VyomGrid clones it into a temporary sandbox, indexes it, then wipes
the clone. Nothing is installed on your computer, and there's nothing to run yourself.

**The providers differ only in how that access is granted.** GitHub has an app you install in a
couple of clicks, offered right in the form. GitLab, Azure DevOps and Bitbucket have no app to
install: those need a read-only access token stored in your org's own secret store — under the name
`gitlab-token`, `ado-pat` or `bitbucket-token` — which we never hold.

### What does connecting a GitHub repo involve?

Choose **Connect and install GitHub App**. GitHub shows you two screens of its own:

1. **Install** — tick only the repositories VyomGrid may read. The app can read repository contents
   and metadata, and nothing else: no write access, no issues, no pull requests, no webhooks.
2. **Authorize** — used once, to confirm the installation really belongs to you, then thrown away.

You're returned to **Product → Repositories**, which confirms *GitHub App installed*. If you closed
GitHub before finishing, the repository shows *Install not finished* — click **Finish installing**
to pick up where you left off.

### What actually gets stored?

Our draft description of your product, your answers, and a word-for-word copy of your existing
documentation files. **Never your source code or your secrets** — the clone is wiped straight after
each read. The exact list is in the [Security & cloud reference](onboarding.md).

### What if our product spans several repositories?

That's normal and supported. An admin first answers **How many repositories make up your product?**
on the Repositories tab — no cap, editable any time — then connects them one at a time; progress
reads "*N* of *M* connected". A single-repo product just answers `1`.

### What happens after I connect?

**Product → Repositories** opens with a summary line — how many repositories you've declared, how
many are connected, how many are read — and one card per repository, showing whether we can reach
it and whether we have read it. **Set up** runs the first time, **Re-read** after that (or **Finish
installing**, if the GitHub install wasn't finished). Set up reads your repository and drafts a first
description of your product; it takes a few minutes. Once every declared repository has been read,
the questions on **Setup** open up.

Each card shows its setup checklist, and your project notes sit behind **Project notes**:

- **Needed** — we can reach your repository, your code has been read, and your architecture
  description was drafted. If one of these fails, setup fails, and a **Why did this fail?** link shows
  what to check.
- **Extras — never block setup** — your documentation, your project notes, and a few checks on them.
  An extra that fails is shown, but setup still succeeds.

A connected repository can't be edited — to change one, remove it and connect it again. Removing
clears everything learned from that repository, and the app warns you twice: once under the connect
form, once in the remove confirmation.

What setup produces lives in **Product**, in the left sidebar, across seven tabs:

- **Overview** — what we know about your product, each part marked *Drafted*, *Signed* or *Needs
  re-signing*, and the next step to take.
- **Setup** — the five steps in Step 4 below.
- **Repositories** — the cards described above.
- **Repo docs** — pick a repository and read what we wrote about its code: a tree of
  pages under the folders they describe, with the files each page links to.
- **Full write-up** — all twelve sections of the description.
- **Features** — finished features, and how often they came back for rework.
- **Connections** — how the parts of your product connect.

---

## Step 3 — Connect your cloud (optional, read-only)

This step lets the platform understand your running infrastructure. It is optional, it is always
read-only, and **we never create or hold a password or key for your cloud.**

### Where do I do it?

**Settings → Cloud** — one card per cloud. The panel walks you through it: it asks what you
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
| **AWS** | a CloudFormation template | a read-only role we can use, for the regions and scopes you ticked |
| **GCP** | a short script to run in the project you're connecting (or the Terraform equivalent) | a read-only service account only our connection may use |
| **Azure** | a short script to run as a Global Administrator of your directory | our application in your directory, with read-only access at the scope you choose |

Every card keeps the exact text it's about to run behind a **"show me exactly what this runs"**
toggle — one click, never hidden. Nothing on any path asks you to create a permanent credential.

**Supabase and other log sources** are not yet connectable from the app.

### What can you actually do once it's connected?

**Read, and propose.** We read configuration to reason about your infrastructure, and the agents
write up suggested changes with the exact commands — **they never apply a change to your cloud.**
Your own cloud permissions and your sign-off are the controls.

### Can I see what it can't do?

Yes — once a connection is live, its card lists what the grant cannot reach, and points you at your
own cloud's audit log so you can see our calls in your records rather than taking our word for it.
If a connection turns out to have more access than it needs, the card warns you until you narrow it.

### Do I have to connect a cloud to use the product?

No. Connecting your code is enough to get started, and cloud access is a separate decision you can
make later.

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
repository, three levels deep. Each one can be labelled **backend**, **frontend**, **database**,
**deploy/infra**, **docs**, **tests**, **config**, or **other**. Where we could work a label out from
your code we suggest one, marked *suggested*, and it stays a suggestion until a person confirms it —
each suggested row has its own **Confirm**, or change any one from its dropdown. Use **Expand all** /
**Collapse all** and the filter box to find your way around a large repository.

The tree appears for every repository that has been read, even before you've connected them all. If
a repository shows no folders yet, its **Re-read this repository** link fixes it at no extra cost.

Labels tell us which part of your product each folder is — they scope how your architecture
description and product understanding are written. Labels also decide which folders are read in
full; the rest of the repository is still read. If you label a folder inside a folder that already has
a label, the row says it *folds into* the outer one — the two stay one part; remove the inner label
to make them two.

Product → **Connections** lists how the parts of your product connect. Where we found a route but
couldn't tell who calls it, it says some users may be missing; an admin can pick the calling part
and click **Add caller**. An admin can also click **Start fresh** there: it forgets the parts and
connections found so far, reads every repository again and rebuilds them (it first tells you how many
parts, edited descriptions and confirmed callers it would forget, and waits for your yes). Your write-up,
sign-offs and answers are kept. The first **Re-run understanding** after this change redrafts some
sections once, so a few signed sections ask for re-signing one time.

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
says so, and an admin can click **Re-run understanding** when it's worth doing. The click re-reads only
the repos whose repo docs are out of date. A repo connected before repo docs existed has none yet, so the
first click reads it in full and writes all of them; this takes longer than a normal re-run.

### How do I sign off on the architecture description?

Once your code has been read, a first description appears in parts (an introduction, the moving
pieces, and so on). Click **Ask for sign-off** on a part — usually right on the Product page — to
send it to the right person's inbox. If nobody at your organization has been assigned that role yet,
it goes to an admin as a stand-in, and says so plainly. That person opens **Inbox** and approves it
there — asking never signs anything by itself.

### What if a signed part changes later?

If the underlying code changes enough that a signed part no longer matches, it's marked **Needs
re-signing**. Nothing is undone or blocked — it's a signal that someone should look again and click
**Re-sign**, using the same request-and-approve flow.

### What does "Not checked against code since …" mean?

Each part of the description shows when it was last tested against your code. When a request ships,
its developer's Claude Code has tested statements of the description against the code and sent the
results back. The close then dates every part that had at least one statement tested — whether the
statement turned out right or wrong. A part nobody has tested shows **Never checked against code**.
The date is a label only: it never changes the text of the part, its version or its signature.

### Can I change any of this later?

Yes. Answers and sign-offs stay open to change over time. **Re-read** on a repository refreshes what
we learned from it; nothing here is final.

---

## Step 5 — Say who signs off on what

Sign-offs only reach real people once roles are assigned. An org admin does this in two places:

- **Settings → Team** — **Members** is where you invite people and make someone an admin.
  **Roles** names who holds the Tech lead, Product manager, Architect and SRE / ops roles for the
  whole organization; work that isn't part of a request goes to them.
- **On each request** — every sign-off shows who it is **Assigned to**, and an admin can change it
  there.

Nobody assigned yet? An admin stands in, and the app says so. What each role is asked is in
[Working on a request](roles-and-reviews.md).

---

## If something goes wrong

| What you see | The fix |
|---|---|
| A repository shows *install not finished* | GitHub was closed before the install completed. Click **Finish installing** on that repository. |
| A connection won't verify | On AWS, check you picked at least one region; on GCP, that you pasted both values the script printed. The card says which check failed. |
| GCP fails to connect right after you ran the script | Permission changes take a minute or two to spread in Google Cloud. Wait a minute and try again. |
| Nobody gets asked to sign anything | No one holds that role yet, so it went to an admin. Assign roles in **Settings → Team** (Step 5). |

Problems on a developer's machine — the command-line tool, tokens, Claude Code — are covered in
[Using Claude Code](local-setup-and-integration-qa.md).

---

## Turning access off

Revocation happens in **your** console or on GitHub, takes effect immediately, and needs nothing from
us. **Deleting a connection inside VyomGrid is not revocation** — it removes our record of it, but it
cannot reach into your account. The exact steps for each cloud and each code host are in the
[Security & cloud reference](onboarding.md#how-do-we-revoke-access).

---

## Going deeper

- [Working on a request](roles-and-reviews.md) — how requests move, who decides what, and where.
- [Using Claude Code](local-setup-and-integration-qa.md) — installing the plugin and the
  command-line tool, and how work comes back from a developer's machine.
- [Security & cloud reference](onboarding.md) — the data-custody matrix, exact permission lists,
  audit-log checks and revocation.
