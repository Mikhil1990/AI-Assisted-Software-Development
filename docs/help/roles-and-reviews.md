# Working on a request

Your team's guide to working in the web app. It covers how a request moves from idea to close, where
you make each decision, what each role is asked to sign off on, what you are *not* expected to judge,
and the handful of things everyone should watch for.

> **The short version.** Someone raises a request. The agents read your code and write a plan; a
> developer's Claude Code writes the code, and it all lands back in the app. At a few points they stop and ask a person. This page is about
> those points: who gets asked, what they're deciding, and what happens after they click.

New here? Start with [connecting your code and your cloud](connect-your-repo-and-cloud.md).

---

## How work flows

### What actually happens between "raise a request" and "done"?

You describe what you want in **New request**. The agents read your code and write a plan; a
developer writes the code with Claude Code, and the result comes back into the app for review. Along
the way they pause and put a decision in front of the right person — never a generic queue. Work
waits until a person acts; nothing merges or deploys on its own.

### What are the stages?

Every request moves through the same seven stages, shown as a strip at the top of the request page:

| Stage | The question it answers |
|---|---|
| **Intake** | Is the request captured? |
| **Triage** | Do we know what this is and which path it takes? |
| **Analysis** | Do we know what must change and why? |
| **Design** | Is there an acceptable approach? |
| **Implementation** | Is the change built? — this needs an actual pull request |
| **Verification** | Does it meet its acceptance criteria? |
| **Release readiness** | Is it ready to close? |

A request does not always need every stage. When a request comes in, the app suggests which stages it
needs. At Triage, the person who approves the scope sees that list with the suggested stages ticked.
They can tick or untick any stage. Intake, Triage and Release readiness are always on. A stage that is
off shows as *skipped*, and nobody is asked to sign it.

### Why can I only click one thing?

Sign-offs happen **one at a time**. Only the item whose turn it is can be acted on; everything after
it shows **Waiting for …** — for example *Waiting for the Design stage* — with no buttons. When that
item is signed, the next one opens. This keeps each person deciding on finished work rather than on
something an earlier step may still change.

### Where do I actually decide?

**Inside the request.** When something is waiting on you, the request page lists it in a small **list in
the corner**. Click an item and a **large panel** opens with the full question (and, for a choice, a
diagram of each option) or the document to sign, and the decision buttons (see *Making a decision*
below). Close it with *Later* or Esc — your draft answers stay while the page is open. You can
minimize the corner list while you read the rest of the page.

When an option changes how the work flows, the question shows a small diagram of the workflow if
you pick it, with one line on what changes for the people who use it and one on what it costs. A
question that the plan needs settled before it can be built also says why it blocks the build.

The **Inbox** shows one row per request, marked **Waiting on you** when it is your turn, with who it
waits on and for how long. A request that is open but has nothing to decide right now stays in
**Pending** too, marked **In progress** with its stage. Click the row to open the request and decide there. The only action on
the row itself is an admin's **Close for good**. An org admin can also close a request from the
bottom of its page — **Close this request**, with a reason.

### Where is the pull request?

Once a developer's build is reported, the request links its pull request — **PR #N** — on the
Implementation stage. This happens automatically for GitHub repositories. A request can have as many
pull requests as the work needs (one per repository, or a new one after QA sends the work back); each
reported build adds its own, and nothing asks how many there must be. If the request still says
**No pull request linked yet**, the request's Tech Lead or an admin can click **Add the link** and
paste it; **Add another link**, **Change** and **Remove** manage the rest. Only GitHub pull request
links are accepted. Verification shows each pull request's latest build and its full report.

### Who merges the pull request?

**People, in GitHub** — never the app. There is no merge sign-off in the app. Once Verification has
passed, the app **reviews each pull request against the original request** and its acceptance
criteria: for each criterion it says *Met*, *Partly met*, *Not met* or *Can't tell*, with the file
or lines that show it, then what it would change, and ends with **Ready to merge** or **Not ready —
fix these first**. You see this on the **Release readiness** stage, and the same review is posted
as one comment on the pull request in GitHub. It is advice: merge or improve the pull request in
GitHub as you see fit.

If you push a fix, click **Review again** next to that pull request's link on the Implementation
stage — the link stays as it is, and the review and its GitHub comment are updated. The request's
Tech Lead or an admin can do this. If the acceptance criteria were never signed, the review says it
checked against the draft.

### How does a request close?

With one person's **go / no-go** at Release readiness — the Business stakeholder's, or the Product
manager's when there is none (an admin can stand in). It opens as soon as Verification has passed,
shows the app's review of each pull request beside it, and is never held up by that review: a
**Not ready** review, or one that failed, is advice, not a block.

### What are "Updates from the local session"?

While a developer works on a request in Claude Code, their session can post short updates —
progress, a **Blocked** note, or a plain note — which appear on the request page under **Updates
from the local session**. They are for reading only: an update never approves, signs or decides
anything.

### What kinds of request can I raise?

Feature, Enhancement, Bug, Incident, Security, Tech debt, Hotfix, Compliance, or Other. Pick the
closest — the kind affects who gets asked to review and how urgently it moves, so it's worth a
moment's thought rather than defaulting everything to Feature.

### Where is everything in the app?

In the left sidebar:

| Where | What it's for |
|---|---|
| **New request** | Start a new piece of work |
| **Home** | Where you land: what needs you, which agents are working now, and what just finished |
| **Inbox** | One row per open request — marked when it needs you; click it to open the request, where you decide |
| **Activity** | Everything the agents have done, with filters |
| **Product** | What we know about your product, your repositories, and the steps to build that picture |
| **Agents** | What each agent does, whether it is running (an admin can turn one off), and its recent results |
| **Sessions** | What was learned in each piece of work, for you to read |
| **Settings** | Team and roles, cloud connections, notifications, and advanced settings |
| **Help** | These guides, in the app — open to everyone, no role needed |

If you belong to more than one organization, the switcher at the bottom moves between them. Search
finds work by name.

---

## How roles work

### Do I pick my own role?

No — an **org admin assigns roles**. This is deliberate: sign-off means something only if nobody can
grant themselves the right to give it. If you think you should hold a role, ask your admin.

### Does every role get asked on every piece of work?

No. Each piece of work names only the roles it actually needs. A dependency bump may need almost
nobody; a change to a payment flow may need several. So an empty Inbox usually means nothing needs
you, not that something is broken.

### One person wears several hats on our team. Is that a problem?

Not at all — a role is a *responsibility*, not a headcount. Small teams routinely have one person
holding several, and the app is fine with that. You'll simply see several kinds of decision in your
Inbox.

### Is any role assigned differently?

Yes. **SRE / ops** is assigned once for the whole organization and applies to everything, since
operability doesn't change from feature to feature. **Tech lead**, **Product manager** and
**Architect** can also be assigned for the whole organization (**Settings → Team → Roles**); that
person handles work that isn't part of a request, such as signing off a part of your product
description. On a request, the person assigned on that request comes first.

---

## The nine roles

What you're asked, and what you can safely leave to someone else:

| Role | You sign off on | You're not expected to judge |
|---|---|---|
| **Business stakeholder** | Is this worth building? — and, at the end, the final go / no-go | Technical feasibility; test adequacy |
| **Product manager** | Does the plan match the intent? | Architecture; look and behaviour |
| **Domain expert** | The business terms and edge cases | Scope and priority; architecture |
| **Tech lead** | The plan and its risks; the pull request links (and **Review again**) | Architecture decisions; deployment; merging (done in GitHub) |
| **QA / test owner** | Are the tests good enough? | Scope and priority; architecture |
| **Architect** | The parts of your product description about its building blocks and how they fit — not individual requests | Deployment; the non-negotiable rules |
| **UX designer** | The intended look and behaviour — and, when asked, the change that was produced | Whether the plan matches intent; tests |
| **SRE / ops** | How it is deployed and whether it will run well; any proposed cloud change | Feature scope; test adequacy |
| **Security / compliance** | The rules this work must not break | Feature scope; architecture |

These are the normal boundaries, not hard walls — every team has exceptions, and nothing stops you
from raising a concern outside your row. Say it in a note rather than staying silent.

### What each role should look out for

- **Business stakeholder** — you decide *whether this is worth doing*, first, and you give the final
  go / no-go at the end. The cheapest place to stop unnecessary work is the first one, before
  anything is built.
- **Product manager** — check the plan against what was actually asked for, not against what you'd
  have written. You may also get clarifying questions mid-planning; answering quickly unblocks the
  run immediately.
- **Domain expert** — you're the last line on business rules and awkward edge cases. If a term is
  used loosely, fix the wording now; it propagates into everything downstream.
- **Tech lead** — you sign the plan in Design and keep the request's pull request links right; the
  app's review of each pull request helps you decide, in GitHub, when to merge.
  Look at what else touches the same code, not just the change itself.
  The plan card ends with an **Evidence page**: every product-description and repo-docs statement the
  plan relies on, quoted word for word, each marked *not checked against code*. Nothing on it has been
  tested against the code yet. Read it as a list of claims to trust or doubt, not as proof. If the page
  could not be written, the card says so and you can still sign. If only part of the sources could be
  read, the card lists the statements it found and names the parts that were not read.
- **QA / test owner** — judge the *evidence*, not the intent. Thin tests that pass are the thing to
  send back.
- **Architect** — you sign off the parts of your product description that describe its shape. Watch
  for a change that quietly introduces a new dependency between parts that were separate.
- **UX designer** — you can get **two** distinct asks: the intended look and behaviour *before* the
  build, and the actual change *after* it. Sending the second back leaves the change unmerged as a
  draft; approving it moves the request on to Verification.
- **SRE / ops** — you gate every proposed cloud change. The agents only ever *propose* commands;
  nothing runs against your cloud without a person running it.
- **Security / compliance** — you're asked when a piece of work names security rules it must not
  break. You're signing the constraints, not reviewing the architecture.

---

## Making a decision

### What do the buttons actually do?

Six choices, in the panel that opens from the corner list on the request page, and the app tells you the consequence
beside each one:

| Button | What happens |
|---|---|
| **Approve** | Goes ahead now. |
| **Approve with a note** | Goes ahead. Your note travels with the work for the next person to read — nothing checks it. |
| **Send back** | Stops here. Your reason is recorded and the work is returned. |
| **Not right now** | Stays in your Inbox and keeps counting days. Nothing is decided. |
| **Ask for another attempt** | Runs the work again using your reason. Uses one more AI run — so be specific about what was wrong. |
| **Close for good** | Not now and not later. Nothing will be regenerated. **This cannot be undone.** |

### When should I send something back rather than approve with a note?

**Send back** if the work is wrong and should not proceed as it stands. **Approve with a note** if
it's acceptable and you simply want the next person to know something. A note is advice that nothing
enforces — if it must be acted on, send it back instead.

### What's the difference between "Not right now" and "Close for good"?

"Not right now" parks it — it stays in your Inbox and keeps ageing, so it will come back to you.
"Close for good" ends it permanently and nothing will be regenerated, so use it only when you're
certain.

### Do I have to explain myself?

When something is wrong, yes — a reason is required, and it's what the next person reads. Raising
urgency also requires a reason. Otherwise a plain approval needs no justification.

### Can I approve my own request?

No. Whoever raised a piece of work cannot make the first decision on it, even an admin. One other
pair of eyes is the whole point.

---

## Things everyone should take care of

### How do I know what's been waiting too long?

Each item shows how long it's waited: **new**, **waiting a few days**, or **overdue**. Overdue items
are the ones to clear first — every day an item sits, the work behind it sits too.

### What does "Urgent" mean, and can I set it?

On an Inbox item that isn't part of a request — a product sign-off, for example — the **⋯** menu
offers **Raise urgency**. You must say why, and you can't raise it on your own item. It's a signal to
colleagues, not an automatic escalation. Request rows don't offer it.

### What if I genuinely can't judge something?

Say so rather than approving to clear the queue — use **Send back** with your reason, or ask your
admin to assign the role to someone better placed. A sign-off nobody understood is worse than a
delay.

### What does "Out of date" or "Needs re-signing" mean?

Something it depended on changed after it was signed, so the earlier sign-off no longer covers what
is there now. The Inbox calls it **Out of date**; the Product page calls it **Needs re-signing**. It's shown so a person can look again — **nothing is blocked automatically, and
nothing is un-signed behind your back.** Open it, check what moved, and sign again if it's still
fine.

### Why did a sign-off card appear after a request shipped?

When a request ships, we read what it decided and can propose a change to a product write-up. The proposal waits on its own sign-off card, showing the text before and after. **The write-up changes only when you sign.** Rejecting it changes nothing. A request closed without shipping proposes nothing.

The repo docs update by themselves: only the pages for the files the request's merged pull requests changed are rewritten, and the request gets a Decisions page listing what it decided.

### Can I see what a decision depends on?

Yes — **What depends on it** shows what's downstream of the item in front of you, and you can expand
the exact technical detail of a change if you want it. Non-technical reviewers can stay on the plain
summary; it's the same decision either way.

### Do I need to supply documents?

Only if your team wants to. Each request's page has an **Evidence** section listing the documents
recorded for it so far — who or what wrote each one, and whether it is signed.

- **Say a document won't be produced** — if your team does that step outside the platform, or
  doesn't do it, pick the document and give a short reason (a blank one is rejected). **Nothing fails
  or blocks**: the request simply carries a visible note with your reason, for whoever reviews it
  later. It clears on its own if the document is supplied and signed later.
- **Upload a document you wrote** — the upload takes the document as JSON, so it is usually done by
  someone technical; keep it under about 256 KB. A quick check marks it usable or thin, but that
  check is advice only and **uploading never signs it**. The document counts only once a person
  signs it.

---

## For org admins

### What's mine to do?

Assigning roles, connecting repositories and clouds, and managing who's in the organization. Admin
rights gate *configuration* — they don't make you the reviewer for everything.

### Someone's away and work is stuck. What are my options?

You can act as a substitute approver, and for one role — business stakeholder — you can turn on
automatic cover for a single piece of work. Automatic cover is
recorded as *your* decision, because you authorised it. Use it to keep things moving, not as the
normal way of working.

### Which roles can't be covered automatically?

QA / test owner, product manager, architect, tech lead, domain expert, UX designer, SRE / ops and
security / compliance. QA is always a person: a test plan is never signed off automatically. Those need a
named person, since the judgement they bring is the reason the decision point exists.

### How do I keep the queue healthy?

Check for **overdue** items weekly, make sure each role someone relies on actually has a person
assigned, and watch for one person accumulating every role — that's usually where a team's work
starts backing up.

---

## Going deeper

- Setting up your code and cloud: [Getting started](connect-your-repo-and-cloud.md).
- How a developer's Claude Code picks up approved work and reports back:
  [Using Claude Code](local-setup-and-integration-qa.md).
- Security, compliance, permission detail and audit logs:
  [Security & cloud reference](onboarding.md).
